"""Build Hiko from an explicit list of distribution files, never a user's data."""
import argparse
import hashlib
import io
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import urllib.request
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.1.3"
PYTHON = "3.14.11"
RUNTIME_URL = f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip"
# https://www.python.org/downloads/release/python-31411/ (Windows embeddable x86-64)
RUNTIME_SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
FILES = (
    "LICENSE", "README.md", "README.en.md", "START.bat", "START_RU.txt",
    "CHANGELOG.md", "CONTRIBUTING.md", "docs/TESTING.md", "run.py",
    "bridge/__init__.py", "bridge/app.py", "bridge/engine.py", "bridge/providers.py",
    "bridge/server.py", "bridge/storage.py", "bridge/telegram.py",
    "bridge/static/app.js", "bridge/static/index.html", "bridge/static/mark.svg",
    "bridge/static/style.css",
)


def add(archive, name, data):
    entry = ZipInfo("Hiko/" + name, (2026, 12, 14, 0, 0, 0))
    entry.create_system = 3
    entry.external_attr = 0o100644 << 16
    archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)


def add_runtime(archive, data):
    if hashlib.sha256(data).hexdigest() != RUNTIME_SHA256:
        raise ValueError("Unexpected Python package digest. Aborting build.")
    with ZipFile(io.BytesIO(data)) as runtime:
        names = set(runtime.namelist())
        required = {"python.exe", "python314.dll", "python314.zip", "python314._pth"}
        if not required <= names or not any(f.lower() == "license.txt" for f in names):
            raise ValueError("Incomplete embedded interpreter")
        for name in sorted(names):
            if PurePosixPath(name).is_absolute() or ".." in name.split("/") or "\\" in name:
                raise ValueError("Invalid runtime path")
            if name.endswith("/"):
                continue
            body = runtime.read(name)
            if name == "python314._pth":
                # Keep the isolated runtime, adding only Hiko's own parent directory.
                body = b"python314.zip\r\n.\r\n..\r\n"
            add(archive, "runtime/" + name, body)


def build(outdir, runtime=None):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    suffix = "Windows-x64" if runtime is not None else "Python"
    dest = outdir / f"Hiko-{VERSION}-{suffix}.zip"
    with tempfile.TemporaryDirectory(dir=outdir) as temp:
        stage = Path(temp) / dest.name
        with ZipFile(stage, "w") as archive:
            for name in sorted(FILES):
                path = ROOT / name
                if path.resolve() != path or not path.is_file():
                    raise ValueError(f"Missing or nonregular distribution file {name}")
                body = path.read_bytes().replace(b"\r\n", b"\n")
                if name in {"README.md", "README.en.md"}:
                    # The GitHub download button is unnecessary inside the downloaded app.
                    body = b"\n".join(
                        line.partition(" · ".encode())[2] if b"/releases/download/v" in line else line
                        for line in body.split(b"\n")
                    )
                if name in ("START.bat", "START_RU.txt"):
                    body = body.replace(b"\n", b"\r\n")
                add(archive, name, body)
            if runtime is not None:
                add_runtime(archive, runtime)
        os.replace(stage, dest)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--windows", action="store_true", help="include official Windows x64 Python")
    group.add_argument("--runtime-zip", type=Path, help="use a previously downloaded Python ZIP")
    args = parser.parse_args()
    packages = [build(args.output)]
    if args.windows or args.runtime_zip:
        if args.runtime_zip:
            data = args.runtime_zip.read_bytes()
        else:
            with urllib.request.urlopen(RUNTIME_URL, timeout=60) as response:
                data = response.read(32 * 1024 * 1024)
        packages.append(build(args.output, data))
    lines = []
    for package in packages:
        subprocess.run([sys.executable, str(ROOT / "tools" / "check_package.py"), str(package)],
                       check=True, timeout=100)
        lines.append(hashlib.sha256(package.read_bytes()).hexdigest() + "  " + package.name)
    (args.output / "SHA256SUMS.txt").write_bytes(("\n".join(lines) + "\n").encode("ascii"))
    print(*lines, sep="\n")


if __name__ == "__main__":
    main()
