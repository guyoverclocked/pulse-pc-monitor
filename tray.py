"""Windows entry point. No administrator rights or permanent proxy configuration."""

import ctypes
import io
import logging
import os
import re
import secrets
import subprocess
import sys
import threading
import webbrowser
import winreg
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
data = Path(os.environ["LOCALAPPDATA"]) / "PulseMonitor"
data.mkdir(exist_ok=True)
logging.basicConfig(filename=data / "pulse.log", level=logging.WARNING)


def report(kind, value, tb):
    logging.error("Windows companion", exc_info=(kind, value, tb))
    ctypes.windll.user32.MessageBoxW(
        None,
        "Pulse could not start. See %LOCALAPPDATA%\\PulseMonitor\\pulse.log",
        "Pulse",
        16,
    )


sys.excepthook = report
threading.excepthook = lambda a: logging.error(
    "Background worker", exc_info=(a.exc_type, a.exc_value, a.exc_traceback)
)
import pystray
import segno
from PIL import Image

import agent

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
stop = threading.Event()
proxy = None


def new_key():
    key = secrets.token_urlsafe(32)
    temp = data / "device.tmp"
    temp.write_text(key, encoding="ascii")
    os.replace(temp, data / "device.key")
    return key


def make_qr():
    if not agent.config.host:
        return
    out = io.BytesIO()
    segno.make_qr(
        "https://" + agent.config.host + "/#" + agent.control_key, error="m"
    ).save(out, kind="png", scale=7)
    agent.pairing = out.getvalue()


def home():
    webbrowser.open("http://" + agent.desktop + "/#" + agent.control_key)


def reset_key():
    if (
        ctypes.windll.user32.MessageBoxW(
            None,
            "Revoke task controls on all paired phones and generate a new QR code?",
            "Pulse",
            0x24,
        )
        != 6
    ):
        return
    agent.config.control = False
    agent.control_key = new_key()
    make_qr()
    home()


def enable():
    if agent.config.control:
        agent.config.control = False
    elif (
        ctypes.windll.user32.MessageBoxW(
            None,
            "Allow paired phones on this Tailscale account to force-close eligible apps until Pulse exits? Unsaved work may be lost.",
            "Pulse",
            0x134,
        )
        == 6
    ):
        agent.config.control = True


def at_login(item):
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            return bool(winreg.QueryValueEx(k, "PulseMonitor")[0])
    except OSError:
        return False


def toggle_login():
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as k:
        if at_login(None):
            winreg.DeleteValue(k, "PulseMonitor")
        else:
            cmd = subprocess.list2cmdline(
                [sys.executable, str(ROOT / "tray.py"), "--background"]
            )
            winreg.SetValueEx(k, "PulseMonitor", 0, winreg.REG_SZ, cmd)


def serve():
    global proxy
    cli = Path(os.environ["ProgramFiles"]) / "Tailscale" / "tailscale.exe"
    while not stop.is_set():
        if not cli.is_file():
            agent.connection = dict(
                message="Install Tailscale, then sign in on both devices.",
                url="https://tailscale.com/download/windows",
            )
            stop.wait(3)
            continue
        agent.connection = dict(
            message="Waiting for Tailscale. Sign in on this PC.", url=""
        )
        try:
            host, login = agent.auto_settings(cli)
            if not re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+\.ts\.net", host):
                raise ValueError()
            if stop.is_set():
                return
            agent.config.host, agent.config.login = host, login
            make_qr()
            agent.connection = dict(message="Starting private HTTPS…", url="")
            with subprocess.Popen(
                [cli, "serve", "--https=443", "http://" + agent.config.upstream],
                creationflags=subprocess.CREATE_NO_WINDOW,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                encoding="utf8",
                errors="replace",
            ) as child:
                proxy = child
                if stop.is_set():
                    child.terminate()
                for line in child.stdout:
                    url = re.search(
                        r"https://(?:login|admin)\.tailscale\.com/[^\s]+", line
                    )
                    if url:
                        agent.connection = dict(
                            message="Enable HTTPS for your private network.",
                            url=url.group(),
                        )
                    elif host in line or "proxy http" in line:
                        agent.connection = dict(
                            message="Scan in Pulse on Android. Keep this code private.",
                            url="",
                            ready=True,
                        )
                child.wait()
        except (OSError, ValueError, SystemExit, subprocess.SubprocessError):
            pass
        proxy = None
        agent.config.host = None
        agent.pairing = None
        agent.connection = dict(
            message="Retrying Tailscale. Check login, HTTPS and availability of Serve port 443.",
            url="",
        )
        stop.wait(6)


def notify_events():
    last = 0
    while not stop.wait(4):
        events = agent.telemetry.recent()
        if events and events[0]["at"] > last and tray.visible:
            last = events[0]["at"]
            if tray.HAS_NOTIFICATION:
                tray.notify(events[0]["text"], "Pulse · Hardware alert")


def quit_app(icon):
    stop.set()
    if proxy and proxy.poll() is None:
        proxy.terminate()
    icon.stop()


if __name__ == "__main__":
    agent.config = SimpleNamespace(host=None, login=None, control=False, local=False)
    file = data / "device.key"
    agent.control_key = file.read_text("ascii") if file.exists() else new_key()
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", agent.control_key):
        agent.control_key = new_key()
    try:
        server = agent.ThreadingHTTPServer(("127.0.0.1", 8765), agent.Handler)
    except OSError:
        # Never send a device key to an unknown process listening on our port.
        ctypes.windll.user32.MessageBoxW(
            None,
            "Pulse is already open or port 8765 is busy. Check the notification area.",
            "Pulse",
            64,
        )
        sys.exit(0)
    agent.desktop = "127.0.0.1:8765"
    server.is_desktop = True
    remote = agent.ThreadingHTTPServer(("127.0.0.1", 0), agent.Handler)
    agent.config.upstream = "127.0.0.1:" + str(remote.server_port)
    threading.Thread(target=remote.serve_forever, daemon=True).start()
    threading.Thread(target=agent.launch, args=(server,), daemon=True).start()
    threading.Thread(target=serve, daemon=True).start()
    item = pystray.MenuItem
    tray = pystray.Icon(
        "Pulse",
        Image.open(ROOT / "web/192.png"),
        "Pulse · PC monitor",
        pystray.Menu(
            item("Dashboard and pairing", home, default=True),
            item("Start at sign-in", toggle_login, checked=at_login),
            item("Allow End Task", enable, checked=lambda i: agent.config.control),
            item("Reset pairing key", reset_key),
            item("Quit Pulse", quit_app),
        ),
    )
    threading.Thread(target=notify_events, daemon=True).start()
    if "--background" not in sys.argv:
        home()
    try:
        tray.run()
    finally:
        stop.set()
        if proxy and proxy.poll() is None:
            proxy.terminate()
