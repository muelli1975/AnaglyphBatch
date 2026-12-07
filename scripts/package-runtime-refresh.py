"""Assemble and check a refreshed archive from the verified 1.0 package."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

from PIL import Image, ImageChops, ImageStat, JpegImagePlugin


def batch_results(package, script, source, size, methods, expected_count):
    command = f'{os.environ["COMSPEC"]} /d /s /c ""{package / script}" "{source}""'
    answers = source.parent / "batch-answers.txt"
    answers.write_bytes(f"{size}\r\n{methods}\r\n\r\n".encode("ascii"))
    # SET /P can consume the following answer when stdin is a pipe.
    with answers.open("rb") as stream:
        run = subprocess.run(command, stdin=stream, capture_output=True, cwd=package,
                             timeout=180, check=True)
    outputs = {path.name: path for path in (package / "output").rglob("*.jpg")}
    if len(outputs) != expected_count:
        raise RuntimeError(f"Expected {expected_count} outputs, got {len(outputs)}:\n"
                           f"{(run.stdout + run.stderr).decode(errors='replace')}")
    return outputs


def check_exports(original, extracted, source):
    report = []
    for script, size, methods, count in (("AnaglyphBatch_EN.bat", 1, "1-18", 18),
                                         ("AnaglyphBatch_DE.bat", 2, "1,3,16", 3)):
        for package in (original, extracted):
            output = package / "output"
            if output.exists():
                if not output.resolve().is_relative_to(package.resolve()):
                    raise RuntimeError("Unexpected output directory")
                shutil.rmtree(output)
        before = batch_results(original, script, source, size, methods, count)
        after = batch_results(extracted, script, source, size, methods, count)
        if before.keys() != after.keys():
            raise RuntimeError("Output filenames changed")
        for name, result in after.items():
            with Image.open(before[name]) as old, Image.open(result) as new:
                assert old.size == new.size, (name, old.size, new.size)
                assert JpegImagePlugin.get_sampling(new) == 0, name
                diff = ImageChops.difference(old.convert("RGB"), new.convert("RGB"))
                report.append({"batch": script, "file": name, "size": list(new.size),
                               "max_rgb_delta": max(hi for _, hi in diff.getextrema()),
                               "mean_rgb_delta": sum(ImageStat.Stat(diff).mean) / 3})
            exiftool = extracted / "tools/exiftool.exe"
            tags = subprocess.check_output([str(exiftool), "-s3", "-DateTimeOriginal", str(result)],
                                           text=True, timeout=30)
            assert tags.strip() == "2026:12:07 09:00:00", (name, tags)
    return report


def main():
    work = Path("baseline").resolve()
    old_cielab, = (work / "original").rglob("cielab.exe")
    original = old_cielab.parent.parent.parent
    output = Path("candidate").resolve()
    output.mkdir()
    with tempfile.TemporaryDirectory(dir=work) as temporary:
        temp = Path(temporary)
        package = temp / "AnaglyphBatch"
        old_tools = original / "tools"

        def replaced_directories(directory, _names):
            return {"cielab", "exiftool_files"} if Path(directory) == old_tools else set()

        shutil.copytree(original, package, ignore=replaced_directories)
        tools = package / "tools"
        ffmpeg, = (work / "ffmpeg").rglob("ffmpeg.exe")
        cjpeg, = (work / "jpeg").rglob("cjpeg.exe")
        shutil.copy2(ffmpeg, tools / "ffmpeg.exe")
        for name in ("cjpeg.exe", "libjpeg-62.dll"):
            shutil.copy2(cjpeg.with_name(name), tools / name)
        shutil.copytree(Path("native-source/tools/cielab"), tools / "cielab")

        exif_zip = work / "exiftool.zip"
        with zipfile.ZipFile(exif_zip) as archive:
            archive.extractall(temp / "exiftool")
        exif_launcher, = (temp / "exiftool").rglob("exiftool(-k).exe")
        shutil.copy2(exif_launcher, tools / "exiftool.exe")
        shutil.copytree(exif_launcher.parent / "exiftool_files", tools / "exiftool_files")
        version = subprocess.check_output([str(tools / "exiftool.exe"), "-ver"], text=True, timeout=30)
        assert version.strip() == "13.66"

        notices = package / "licenses/runtime-components"
        for label, root in (("ffmpeg", ffmpeg.parent.parent), ("libjpeg-turbo", cjpeg.parent.parent),
                            ("exiftool", exif_launcher.parent)):
            folder = notices / label
            folder.mkdir(parents=True)
            for notice in sorted(root.glob("*")) + sorted((root / "doc").glob("*")):
                if notice.is_file() and notice.name.upper().startswith(("COPYING", "LICEN", "README")):
                    shutil.copy2(notice, folder / notice.name)
        (notices / "SOURCES.txt").write_text(
            "FFmpeg 9.1: https://github.com/GyanD/codexffmpeg/releases/tag/9.1\n"
            "FFmpeg source: https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz\n"
            "libjpeg-turbo 3.2.1: https://github.com/libjpeg-turbo/libjpeg-turbo/releases/tag/3.2.1\n"
            "ExifTool 13.66: https://sourceforge.net/projects/exiftool/files/\n"
            f"Download SHA-256: FFmpeg {os.environ['FFMPEG_SHA']}\n"
            f"Download SHA-256: libjpeg-turbo {os.environ['JPEG_SHA']}\n"
            f"Download SHA-256: ExifTool {os.environ['EXIFTOOL_SHA']}\n",
            encoding="utf-8")
        archive_path = Path(shutil.make_archive(str(output / "AnaglyphBatch_1.0"), "zip", temp, package.name))
        with zipfile.ZipFile(archive_path) as archive:
            archive.extractall(temp / "verified")

        source = temp / "reference SBS.jpg"
        with Image.open("native-source/assets/anachroma.jpg") as reference:
            rgb = reference.convert("RGB")
            rgb.thumbnail((640, 480), Image.Resampling.LANCZOS)
            rgb = rgb.crop((0, 0, rgb.width - rgb.width % 2, rgb.height))
        metadata = Image.Exif()
        metadata[36867] = "2026:12:07 09:00:00"
        rgb.save(source, exif=metadata, quality=95, subsampling=0)
        report = check_exports(original, temp / "verified" / package.name, source)
        with archive_path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        (output / "SHA256SUMS.txt").write_text(f"{checksum}  {archive_path.name}\n", encoding="ascii")
        (output / "verification.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"Verified {len(report)} reference exports. Largest mean RGB delta: "
              f"{max(row['mean_rgb_delta'] for row in report):.3f}/255.")


if __name__ == "__main__":
    main()
