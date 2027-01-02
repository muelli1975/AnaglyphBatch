"""Run both BAT entry points on known samples in clean, disposable directories."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

import numpy as np
from PIL import Image, JpegImagePlugin
import tifffile


def check_standard(root):
    path = root / 'docs/standards/Gestaltungs-und-Bedienstandard_0.16.md'
    data = path.read_bytes().replace(b'\r\n', b'\n')
    assert sha256(data).hexdigest() == 'cacf425a0774101d85a374838a5f8d0b748fa1768c7279c821bf616f16b3a71a'
    assert list(path.parent.glob('Gestaltungs-und-Bedienstandard_*.md')) == [path]
    assert not (root / 'DESIGN_STANDARD_STEREOTOOLS.txt').exists()
    assert path.relative_to(root).as_posix() in (root / 'AGENTS.md').read_text(encoding='utf-8')


def run(folder, language, image, selections):
    args = ['cmd.exe', '/d', '/c', f'AnaglyphBatch_{language}.bat', str(image)]
    # SET /P consumes CRLF-delimited console lines, a pipe can read ahead.
    with tempfile.TemporaryFile() as answers:
        answers.write((selections+'\n\n').replace('\n', '\r\n').encode('ascii'))
        answers.seek(0)
        log = subprocess.run(args, cwd=folder, stdin=answers, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=360)
    print(language, selections.splitlines(), log.returncode, flush=True)
    if log.returncode:
        raise RuntimeError(log.stdout[-900:].decode('cp850', 'replace'))
    return log.stdout


def outputs(root, ext, count):
    found = sorted((root / 'output').rglob('*.' + ext))
    assert len(found) == count, (ext, count, found)
    return found


def decoded(ffmpeg, path):
    return np.frombuffer(subprocess.check_output([ffmpeg, '-v', 'error', '-i', path,
                         '-frames:v', '1', '-pix_fmt', 'rgb48le', '-f', 'rawvideo', '-']), '<u2')


def check_precision(root, inputs):
    from PIL import ImageCms

    tools = root / 'tools'
    ffmpeg = tools / 'ffmpeg.exe'
    v = np.arange(65536, dtype=np.uint16).reshape(256, 256)
    left = np.stack((v, np.roll(v, 371), 65535 - v), axis=-1)
    right = np.roll(left, 173, axis=1)
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    rgb = np.concatenate((left, right), axis=1)
    photo = inputs / 'full.tif'
    tifffile.imwrite(photo, rgb, photometric='rgb', iccprofile=profile)
    original = photo.read_bytes()
    color = np.dstack((left[:, :, 0], right[:, :, 1:]))
    weights = np.array([0.299, 0.587, 0.114])
    lum_l, lum_r = left @ weights, right @ weights
    reference = {
        'color': color,
        'halfcolor': np.dstack((lum_l, right[:, :, 1:])),
        'grey': np.dstack((lum_l, lum_r, lum_r)),
        'vdp': np.dstack((left @ [0.5, 0.5, 0], right @ [0.4, 0.6, 0], right @ [0.2, 0, 0.8])),
    }
    for lang, choice, ext in (('DE', '3', 'png'), ('EN', '4', 'tif')):
        run(root, lang, photo, '1\n10-12,14\n' + choice)
        files = outputs(root, ext, 4)
        assert {p.stem[5:] for p in files} == reference.keys()
        for p in files:
            method = p.stem[5:]
            pixels = decoded(ffmpeg, p).reshape(color.shape)
            if method == 'color':
                np.testing.assert_array_equal(pixels, color)
                for channel in range(3):
                    assert np.unique(pixels[:, :, channel]).size == 65536
                icc = subprocess.check_output([tools / 'exiftool.exe', '-b', '-ICC_Profile', p])
                assert icc == profile, f'ICC profile changed in {ext}'
            else:
                # The mixer rounds each coefficient contribution separately.
                np.testing.assert_allclose(pixels, reference[method], atol=1.51, rtol=0)
            p.unlink()
        assert photo.read_bytes() == original
    print('All 65536 levels per channel and four reference matrices verified in PNG and TIFF.', flush=True)
    for width in (513, 515):
        view = (width - 1) // 2
        odd = np.zeros((8, width, 3), dtype=np.uint16)
        odd[:, :view, 0] = 10000
        odd[:, view + 1:, 1:] = 40000
        odd[:, 0, 0] = 10001
        odd[:, -1, 1:] = 40001
        src = inputs / f'odd{width}.tif'
        tifffile.imwrite(src, odd, photometric='rgb')
        run(root, 'EN', src, '1\n10\n3')
        result, = outputs(root, 'png', 1)
        data = decoded(ffmpeg, result).reshape(8, -1, 3)
        assert data.shape == (8, view, 3)
        expected = np.dstack((odd[:, :view, 0], odd[:, -view:, 1:]))
        np.testing.assert_array_equal(data, expected)
        run(root, 'DE', src, '1\n10,16\n1')
        for jpeg in outputs(root, 'jpg', 2):
            with Image.open(jpeg) as image:
                assert image.size == (view, 8), (jpeg.name, image.size)
            jpeg.unlink()
        print('Full-SBS', width, 'to', view, 'outer columns retained.', flush=True)
        result.unlink()


def test(old, root, inputs):
    tools = root / 'tools'
    ffmpeg = tools / 'ffmpeg.exe'
    v = np.arange(16384, dtype=np.uint16).reshape(64, 256) * 4
    rgb = np.stack((v, np.roll(v, 901), np.flip(v)), axis=-1)
    photo = inputs / 'ramp.tif'
    tifffile.imwrite(photo, rgb, photometric='rgb')
    small = inputs / 'sample.png'
    Image.fromarray((rgb >> 8).astype(np.uint8)).save(small)
    run(old, 'EN', small, '1\n1-18')
    reference = {p.name: Image.open(p).tobytes() for p in outputs(old, 'jpg', 18)}
    for lang in ('DE', 'EN'):
        run(root, lang, small, '1\n1-18\n')
        for p in outputs(root, 'jpg', 18):
            with Image.open(p) as im:
                assert im.tobytes() == reference[p.name], p.name
                assert JpegImagePlugin.get_sampling(im) == 0
            p.unlink()
        data = run(root, lang, small, '1\n15-17\n3\n4\n2')
        assert data.count(b'CIELab') >= 3, data[-500:]
        assert not outputs(root, 'png', 0) and not outputs(root, 'tif', 0)
        for p in outputs(root, 'jpg', 3):
            with Image.open(p) as im, Image.open(old/'output'/p.name) as baseline:
                assert JpegImagePlugin.get_sampling(im) == 0
                assert sum(im.quantization[0]) < sum(baseline.quantization[0])
            p.unlink()
        png = {}
        for choice, ext in (('3', 'png'), ('4', 'tif')):
            run(root, lang, photo, '1\n1-15,17,18\n'+choice)
            for p in outputs(root, ext, 17):
                values = decoded(ffmpeg, p)
                assert values.size == 128 * 64 * 3 and np.unique(values).size > 256, p.name
                if ext == 'png':
                    assert p.read_bytes()[24:26] == bytes((16, 2))
                    png[p.stem] = values
                else:
                    with tifffile.TiffFile(p) as tif:
                        assert tif.pages[0].bitspersample == 16
                    np.testing.assert_array_equal(values, png[p.stem])
                p.unlink()
        nested = inputs / 'family' / 'day 1'
        nested.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(small, nested / 'photo 1.png')
        temp = root / 'output/tmp'
        temp.mkdir(exist_ok=True)
        marker = temp / 'keep.txt'
        marker.write_text('keep')
        run(root, lang, nested.parent, '4\n10\n3')
        result, = outputs(root, 'png', 1)
        assert result.relative_to(root/'output').as_posix() == 'family/day 1/photo 1_color.png'
        assert Image.open(result).size == (2048, 1024)
        assert marker.read_text() == 'keep'
        result.unlink()
    print('JPEG 90 reference, 4:4:4, JPEG 95, both 16-bit formats, 18 methods, '
          'input folders and CIELab validation verified in both languages.')


if __name__ == '__main__':
    check_standard(Path(__file__).resolve().parents[1])
    from sys import path
    path.insert(0, 'scripts')
    from package_windows import build
    subprocess.run([sys.executable, 'tests/test_package_guard.py'], check=True)
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        old = temp / 'old'
        archive = build(Path('runtime.zip'), temp, old)
        with zipfile.ZipFile(archive) as source:
            source.extractall(temp / 'test folder')
        root = temp / 'test folder/AnaglyphBatch'
        for name in ('AnaglyphBatch_DE.bat', 'AnaglyphBatch_EN.bat', 'LICENSE.txt',
                     'docs/portable/README_DE.md', 'docs/portable/README_EN.md'):
            assert (root / Path(name).name).read_bytes() == Path(name).read_bytes(), name
        icon = root / 'AnaglyphBatch.ico'
        assert icon.read_bytes() == Path('assets/AnaglyphBatch.ico').read_bytes()
        with Image.open(icon) as resource:
            assert resource.format == 'ICO'
            for size in (16, 24, 32, 40, 48, 64, 256):
                assert (size, size) in resource.ico.sizes()
                resource.ico.getimage((size, size)).load()
        assert not (root / '.gitignore').exists()
        print('Standalone shortcut icon verified at all seven sizes.')
        assert not (root / 'output').exists()
        print('Standard 0.16, both launchers, license and portable guides verified.')
        inputs = temp / 'input'
        inputs.mkdir()
        test(old, root, inputs)
        check_precision(root, inputs)
