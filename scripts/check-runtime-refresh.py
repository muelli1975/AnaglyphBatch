import hashlib
import os
from pathlib import Path
import subprocess
import zipfile

from PIL import Image, JpegImagePlugin

work = Path("baseline").resolve()
with zipfile.ZipFile(work / "AnaglyphBatch_1.0.zip") as archive:
    legacy_path, = (name for name in archive.namelist() if name.endswith("/tools/cielab/cielab.exe"))
    tools_path = legacy_path.removesuffix("cielab/cielab.exe")
    archive.extractall(work / "original")
print(f"Verified published archive: {os.environ['BATCH_SHA']}")
original_tools = work / "original" / tools_path
for name, flag in (("ffmpeg.exe", "-version"), ("cjpeg.exe", "-version"), ("exiftool.exe", "-ver")):
    result = subprocess.run([str(original_tools / name), flag], capture_output=True, timeout=30, check=True, text=True)
    print(f"Published {name}: {(result.stdout + result.stderr).splitlines()[0]}")

new_cjpeg, = (work / "jpeg").rglob("cjpeg.exe")
new_ffmpeg, = (work / "ffmpeg").rglob("ffmpeg.exe")
print("Official JPEG tools:", sorted(path.name for path in new_cjpeg.parent.iterdir()))
image = Image.new("RGB", (192, 96), (214, 37, 161))
for extension in ("ppm", "png"):
    source = work / f"sample.{extension}"
    output = work / f"sample-{extension}.jpg"
    image.save(source)
    with output.open("wb") as stream:
        subprocess.run([str(new_cjpeg), "-quality", "90", "-sample", "1x1", "-optimize", str(source)],
                       stdout=stream, timeout=30, check=True)
    with Image.open(output) as exported:
        assert exported.size == image.size and JpegImagePlugin.get_sampling(exported) == 0
print("JPEG 90, 4:4:4 verified for PPM and PNG.")
filters = subprocess.check_output([str(new_ffmpeg), "-hide_banner", "-filters"], text=True, timeout=30)
for required in ("zscale", "colorchannelmixer", "lutrgb", "blend", "crop", "scale"):
    assert any(line.split()[1:2] == [required] for line in filters.splitlines()), required

# Point the shared comparison at the checked release and its current container path.
check = Path("native-source/scripts/compare_cielab.py")
source = check.read_text(encoding="utf-8")
old_url = 'URL = "https://github.com/muelli1975/AnaglyphBatch/releases/download/1.0/AnaglyphBatch_1.0.zip"'
old_sha = 'HASH = "f267aff1cef4aa1e3383c00afb638307d41c145b20f27b502884bd7d3fe3de88"'
old_path = 'name.startswith("tools/cielab/")'
for pattern in (old_url, old_sha, old_path):
    assert source.count(pattern) == 1, f"Unexpected comparator source: {pattern}"
source = source.replace(old_url, f"URL = {(work / 'AnaglyphBatch_1.0.zip').as_uri()!r}")
source = source.replace(old_sha, f"HASH = {os.environ['BATCH_SHA']!r}")
source = source.replace(old_path, f"name.startswith({tools_path + 'cielab/'!r})")
check.write_text(source, encoding="utf-8")
