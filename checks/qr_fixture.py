"""Run with the packaged interpreter in a temporary Windows installation."""

import secrets
from pathlib import Path
from types import SimpleNamespace

import agent
import tray

for i, host in enumerate(
    [
        "pc.home.ts.net",
        "studio-workstation.example-tailnet.ts.net",
        "tower-" + "x" * 52 + ".example.ts.net",
    ]
):
    agent.config = SimpleNamespace(host=host)
    agent.control_key = secrets.token_urlsafe(32)
    tray.make_qr()
    Path(f"sample{i}.png").write_bytes(agent.pairing)
    Path(f"sample{i}.png.txt").write_text(
        "https://" + host + "/#" + agent.control_key, encoding="ascii"
    )
