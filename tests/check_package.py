"""Run both BAT entry points on known samples in clean, disposable directories."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

import numpy as np
from PIL import Image, JpegImagePlugin
import tifffile


def check_standard(root):
    path = root / 'docs/standards/Gestaltungs-und-Bedienstandard_0.11.md'
    data = path.read_bytes().replace(b'\r\n', b'\n')
    assert sha256(data).hexdigest() == '1c52e4458b2233248417bc5f0deb50eb2ec61fba889b06a8e04e1b3319d62def'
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
        assert not (root / 'output').exists()
        print('Standard 0.11, both launchers, license and portable guides verified.')
        inputs = temp / 'input'
        inputs.mkdir()
        test(old, root, inputs)
