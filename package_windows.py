"""Bundle the embedded interpreter, pinned wheels and resources in a per-user installer."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from shutil import copyfile, copytree
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image

root = Path(__file__).resolve().parent
os.chdir(root)
with tempfile.TemporaryDirectory() as tmp:
    dest = Path(tmp) / "Pulse"
    runtime = dest / "runtime"
    runtime.mkdir(parents=True)
    for name in sys.argv[1:]:
        with ZipFile(name) as src:
            src.extractall(runtime)
    for name in [
        "python.exe",
        "python314.zip",
        "psutil/_psutil_windows.pyd",
        "pystray/__init__.py",
        "segno/__init__.py",
        "PIL/Image.py",
        "six.py",
    ]:
        assert (runtime / name).exists(), name
    (runtime / "python314._pth").write_bytes(b"python314.zip\r\n.\r\n..\r\n")
    for name in ["tray.py", "telemetry.py", "icons.py", "agent.py", "README.md"]:
        copyfile(name, dest / name)
    copytree("web", dest / "web")
    Image.open("web/512.png").save(
        "windows/Pulse.ico", sizes=[(x, x) for x in (16, 24, 32, 48, 64, 128, 256)]
    )
    copyfile("windows/Pulse.ico", dest / "Pulse.ico")
    (dest / "Pulse.cmd").write_bytes(
        b'@echo off\r\ncd /d "%~dp0"\r\nstart "" "runtime\\pythonw.exe" "tray.py"\r\n'
    )
    includes = Path(tmp) / "files.nsh"
    with (
        ZipFile("Pulse-Windows-x64.zip", "w", ZIP_DEFLATED) as z,
        includes.open("w") as f,
    ):
        for path in sorted(dest.rglob("*"), reverse=True):
            rel = str(path.relative_to(dest)).replace("/", "\\")
            if path.is_file():
                z.write(path, "Pulse/" + path.relative_to(dest).as_posix())
                f.write('Delete "$INSTDIR\\' + rel + '"\n')
            else:
                f.write('RMDir "$INSTDIR\\' + rel + '"\n')
    with ZipFile("Pulse-Windows-x64.zip") as result:
        assert result.testzip() is None
    subprocess.run(
        [
            os.environ.get("MAKENSIS", "makensis"),
            "-V2",
            "-NOCD",
            f"-DSTAGE={dest}",
            f"-DFILES={includes}",
            "windows/installer.nsi",
        ],
        check=True,
    )
