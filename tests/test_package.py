"""Distribution tests. Never download or execute the official runtime in unit tests."""
from hashlib import sha256
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tools import package


def fake_runtime():
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        for name in ("python.exe", "python314.dll", "python314.zip", "python314._pth",
                     "LICENSE.txt", "_sqlite3.pyd"):
            archive.writestr(name, "unit test")
    return stream.getvalue()


class PackageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)

    def test_exact_manifest_and_reproducibility(self):
        path = package.build(self.out)
        digest = sha256(path.read_bytes()).digest()
        with ZipFile(path) as archive:
            names = archive.namelist()
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(set(names), {"Hiko/" + name for name in package.FILES})
            self.assertTrue(all("/data/" not in n and ".sqlite" not in n for n in names))
            for name in ("Hiko/README.md", "Hiko/README.en.md"):
                self.assertIn(b"docs/TESTING.md", archive.read(name))
                self.assertNotIn(b"/releases/download/v", archive.read(name))
            for name in ("Hiko/START.bat", "Hiko/START_RU.txt"):
                content = archive.read(name)
                self.assertEqual(content.count(b"\r\n"), content.count(b"\n"))
        self.assertEqual(sha256(package.build(self.out).read_bytes()).digest(), digest)

    def test_unexpected_runtime_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            package.build(self.out, fake_runtime())
        self.assertFalse(list(self.out.glob("*.zip")))

    def test_embedded_python_can_find_the_application(self):
        data = fake_runtime()
        with patch.object(package, "RUNTIME_SHA256", sha256(data).hexdigest()):
            path = package.build(self.out, data)
        with ZipFile(path) as archive:
            self.assertEqual(archive.read("Hiko/runtime/python314._pth").splitlines(),
                             [b"python314.zip", b".", b".."])
            self.assertIn("Hiko/runtime/LICENSE.txt", archive.namelist())
            self.assertIn(b"runtime\\python.exe", archive.read("Hiko/START.bat"))

    def test_version_consistency(self):
        for file in ("README.md", "README.en.md", "START_RU.txt", "docs/TESTING.md",
                     "docs/RELEASE.md", "CHANGELOG.md"):
            self.assertIn(package.VERSION, (package.ROOT / file).read_text(encoding="utf-8-sig"))
        self.assertRegex(package.VERSION, r"^[0-9]+[.][0-9]+[.][0-9]+$")
