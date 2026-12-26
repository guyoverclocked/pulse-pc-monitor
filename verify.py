"""Integrity checks for the two clients and portable Windows distribution."""

from pathlib import Path
from zipfile import ZipFile

with ZipFile("Pulse.apk") as apk, ZipFile("Pulse-Windows-x64.zip") as win:
    assert apk.testzip() is None and win.testzip() is None
    for asset in Path("web").iterdir():
        expected = asset.read_bytes()
        assert apk.read("assets/" + asset.name) == expected, asset.name
        assert win.read("Pulse/web/" + asset.name) == expected, asset.name
    for f in ("tray.py", "agent.py", "telemetry.py", "icons.py", "README.md"):
        assert win.read("Pulse/" + f) == Path(f).read_bytes()
    for name in ("MainActivity", "AlertJob", "ScanActivity"):
        assert ("Lapp/pulse/pcmonitor/" + name + ";").encode() in apk.read(
            "classes.dex"
        )
    assert not any(
        n.endswith((".p12", "device.key", ".jks"))
        for n in win.namelist() + apk.namelist()
    )
    print(
        "Archive CRCs, shared dashboard assets, Windows sources and Android class names verified."
    )
