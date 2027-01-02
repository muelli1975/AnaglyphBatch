"""Stage version 1.1 with the verified Windows tools and notices."""
import hashlib
from pathlib import Path, PurePosixPath
import shutil
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DIGEST = 'c9de52bd1af723e8e924c32b6aac3e9c57695e290a3269eb4a68465fa938c17a'


def build(archive, target, reference=None):
    with archive.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != DIGEST:
            raise ValueError('Windows runtime archive differs from the verified package')
    app = target / 'AnaglyphBatch'
    app.mkdir()
    with zipfile.ZipFile(archive) as package:
        for entry in package.infolist():
            parts = PurePosixPath(entry.filename.replace(chr(92), '/')).parts
            if not parts or parts[0] != app.name or '..' in parts or ':' in entry.filename:
                raise ValueError(entry.filename)
            if entry.is_dir():
                continue
            if reference is not None:
                package.extract(entry, reference.parent / 'baseline')
            if parts[1].lower() not in {'tools', 'licenses', 'licences', 'license', 'notices'}:
                if not any(x in parts[1].lower() for x in ('license', 'notice', 'third_party')):
                    continue
            dst = app.joinpath(*parts[1:])
            dst.parent.mkdir(parents=True, exist_ok=True)
            with package.open(entry) as src, dst.open('xb') as f:
                shutil.copyfileobj(src, f)
    if reference is not None:
        (reference.parent / 'baseline' / app.name).rename(reference)
    for name in ('ffmpeg.exe', 'cjpeg.exe', 'exiftool.exe', 'cielab/cielab.exe'):
        if not (app / 'tools' / name).is_file():
            raise FileNotFoundError(name)
    for lang in ('DE', 'EN'):
        shutil.copy2(ROOT / f'AnaglyphBatch_{lang}.bat', app)
        shutil.copy2(ROOT / f'docs/portable/README_{lang}.md', app)
    shutil.copy2(ROOT / 'LICENSE.txt', app)
    shutil.copy2(ROOT / 'assets/AnaglyphBatch.ico', app)
    from package_guard import verify
    verify(app, 'Windows_x64')
    result = Path(shutil.make_archive(str(target / 'AnaglyphBatch_1.1'), 'zip', target, app.name))
    verify(result, 'Windows_x64')
    return result
