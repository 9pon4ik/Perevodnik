"""Start the extracted app with the interpreter a user would actually run."""
import http.client
import json
import re
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from zipfile import ZipFile


def check(package):
    with tempfile.TemporaryDirectory(prefix="Hiko run ") as directory:
        root = Path(directory) / "Проверка сборки"
        with ZipFile(package) as archive:
            if archive.testzip() is not None:
                raise RuntimeError("Bad ZIP")
            archive.extractall(root)
        app = root / "Hiko"
        if (app / "data").exists():
            raise RuntimeError("Existing user data in package")
        embedded = app / "runtime" / "python.exe"
        if embedded.exists() and sys.platform != "win32":
            raise RuntimeError("Run the Windows smoke test on Windows x64.")
        if embedded.exists():
            result = subprocess.run(["cmd.exe", "/d", "/c", "START.bat", "--help"], cwd=app,
                                    capture_output=True, timeout=20)
            if result.returncode or b"--no-browser" not in result.stdout:
                raise RuntimeError("Windows launcher did not reach run.py")
        interpreter = str(embedded) if embedded.exists() else sys.executable
        with subprocess.Popen([interpreter, "-E", "-s", "-X", "utf8", "run.py",
                               "--port", "0", "--no-browser"], cwd=app, stdout=subprocess.PIPE,
                              encoding="utf-8") as process:
            timer = threading.Timer(45, process.kill)
            timer.start()
            try:
                line = process.stdout.readline()
                match = re.search(r"127[.]0[.]0[.]1:(\d+)", line)
                if not match:
                    raise RuntimeError(f"No startup address. Output {line!r}")
                port = int(match[1])
                client = http.client.HTTPConnection("127.0.0.1", port, timeout=8)
                try:
                    for path in ("/", "/style.css", "/app.js", "/mark.svg"):
                        client.request("GET", path)
                        response = client.getresponse()
                        body = response.read()
                        if response.status != 200 or not body:
                            raise RuntimeError(f"Missing UI asset {path}")
                        if path == "/":
                            key = re.search(r'name="panel-key" content="([^"]+)"', body.decode())[1]
                    client.request("POST", "/api/state", b"{}", {
                        "Origin": f"http://127.0.0.1:{port}", "X-Panel-Key": key,
                        "Content-Type": "application/json",
                    })
                    response = client.getresponse()
                    state = json.loads(response.read())
                    if response.status != 200 or state["has_token"] or state["bot"]["running"]:
                        raise RuntimeError("Unexpected initial state")
                finally:
                    client.close()
            finally:
                timer.cancel()
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=10)
        print(f"Passed startup, assets and blank state checks for {Path(package).name}")


if __name__ == "__main__":
    check(sys.argv[1])
