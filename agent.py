import argparse
import gzip
import json
import os
import secrets
import socket
import subprocess
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil as ps

import icons
import telemetry

WEB = Path(__file__).parent / "web"
latest = None
owner = ps.Process().username()
targets = {}
history = deque(maxlen=60)

desktop = None
control_key = None
pairing = None
connection = dict(message="Starting Tailscale", url="")


def authorize(handler):
    return bool(control_key) and secrets.compare_digest(
        handler.headers.get("X-Pulse-Key", "").encode(), control_key.encode()
    )


def counters():
    net = ps.net_io_counters()
    try:
        disk = ps.disk_io_counters()
    except (OSError, RuntimeError):
        disk = None
    return [
        net.bytes_recv if net else 0,
        net.bytes_sent if net else 0,
        disk.read_bytes if disk else 0,
        disk.write_bytes if disk else 0,
    ]


def eligible(p):
    if p.pid in (0, 4, os.getpid()) or p.username() != owner:
        return False
    if os.name == "nt":
        exe = p.exe()
        if not exe or not os.path.isabs(exe):
            return False
        if os.path.basename(exe).lower() in {
            "tailscale.exe",
            "tailscaled.exe",
            "tailscale-ipn.exe",
            "librehardwaremonitor.exe",
        }:
            return False
        path = os.path.normcase(os.path.realpath(exe))
        return not path.startswith(os.path.normcase(os.environ["SystemRoot"]) + "\\")
    return False


def collector_loop():
    while True:
        try:
            collect()
        except (ps.Error, OSError, RuntimeError, ValueError, AttributeError) as error:
            print("Retrying collection:", error, flush=True)
            time.sleep(0.5)


def collect():
    global latest, targets
    prev, stamp, old = counters(), time.monotonic(), {}
    ps.cpu_percent()
    time.sleep(0.4)
    while True:
        start = time.monotonic()
        dt = start - stamp
        current = counters()
        rates = [round(max(0, a - b) / dt / 1048576, 2) for a, b in zip(current, prev)]
        prev, stamp = current, start
        rows, times, actions = [], {}, {}
        logical = ps.cpu_count() or 1
        for p in ps.process_iter():
            if not p.pid:  # Windows Idle is unused CPU, not a busy application.
                continue
            try:
                with p.oneshot():
                    name = p.name()
                    born = p.create_time()
                    t = p.cpu_times()
                    key = (p.pid, born)
                    total = t.user + t.system
                    cpu = round(
                        max(0, total - old.get(key, (total, 0, 0))[0])
                        * 100
                        / dt
                        / logical,
                        1,
                    )
                    ram = round(p.memory_info().rss / 1048576, 1)
                    io_bytes = (0, 0)
                    try:
                        io_data = p.io_counters()
                        io_bytes = (io_data.read_bytes, io_data.write_bytes)
                    except (ps.Error, OSError, AttributeError):
                        pass
                    times[key] = (total, *io_bytes)
                    io_rate = [
                        round(max(0, val - prev_val) / dt / 1048576, 2)
                        for val, prev_val in zip(io_bytes, old.get(key, times[key])[1:])
                    ]
                    row = [
                        name,
                        p.pid,
                        cpu,
                        ram,
                        born,
                        False,
                        None,
                        *io_rate,
                        p.num_threads(),
                        p.ppid(),
                    ]
                    if os.name == "nt":
                        try:
                            row[6] = icons.register(p.exe())
                        except (ps.Error, OSError):
                            pass
                    rows.append(row)
                    if config.control and eligible(p):
                        actions[key] = p
                        row[5] = True
            except (ps.Error, OSError):
                continue
        old, targets = times, actions
        mem = ps.virtual_memory()
        cpu = ps.cpu_percent()
        info = telemetry.sensors(start)
        gpu, package = info["gpu"] or [None] * 3, info["package"]
        if dt > 4:
            history.clear()
            telemetry.hot.clear()
        telemetry.check_alerts(
            {
                "CPU load": cpu,
                "Memory use": mem.percent,
                "CPU temperature": package[1],
                "GPU temperature": gpu[2],
            },
            start,
        )
        history.append(
            [
                cpu,
                mem.percent,
                round(sum(rates[2:]), 2),
                round(sum(rates[:2]), 2),
                gpu[0],
                package[0],
                gpu[1],
                package[1],
                gpu[2],
            ]
        )
        latest = (
            start,
            dict(
                host=socket.gethostname(),
                cpu=cpu,
                version=2,
                ram=mem.percent,
                gb=round(mem.total / 1073741824, 1),
                rates=rates,
                rows=rows,
                history=list(history),
                alerts=telemetry.recent()[:10],
                **info,
            ),
        )
        time.sleep(max(0.01, 1 - (time.monotonic() - start)))


class Handler(BaseHTTPRequestHandler):
    timeout = 10
    protocol_version = "HTTP/1.1"

    def handle(self):
        try:
            super().handle()
        except (ConnectionError, TimeoutError):
            # Requests can be cancelled when the phone changes networks.
            self.close_connection = True

    def log_message(self, *args):
        pass

    def reply(self, code, body=b"", mime="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        if (
            len(body) > 1024
            and "gzip" in self.headers.get("Accept-Encoding", "")
            and mime == "application/json"
        ):
            body = gzip.compress(body, compresslevel=1)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def on_desktop(self):
        return desktop and getattr(self.server, "is_desktop", False)

    def allowed(self):
        if any(
            len(self.headers.get_all(name, [])) > 1
            for name in (
                "Host",
                "Origin",
                "X-Pulse-Key",
                "Tailscale-User-Login",
                "Content-Type",
            )
        ):
            return False
        if self.on_desktop():
            if self.headers.get("Host") != desktop:
                return False
            return self.path in (
                "/",
                "/app.js",
                "/theme.css",
                "/rig.svg",
                "/sw.js",
                "/manifest.webmanifest",
                "/192.png",
                "/512.png",
            ) or authorize(self)
        if not config.host or self.headers.get("Host") not in (
            config.host,
            config.host + ":443",
            getattr(config, "upstream", ""),
        ):
            return False
        return (
            config.local
            or self.headers.get("Tailscale-User-Login", "").casefold()
            == config.login.casefold()
        )

    def do_GET(self):
        if not self.allowed():
            return self.reply(403)
        local_panel = self.on_desktop()
        if local_panel and self.path == "/pair.png" and pairing:
            return self.reply(200, pairing, "image/png")
        if self.path.startswith("/icon/"):
            data = icons.images.get(self.path[6:])
            return self.reply(200, data, "image/png") if data else self.reply(404)
        if self.path == "/alerts":
            return self.reply(200, json.dumps(telemetry.recent()).encode())
        if self.path == "/live":
            s = latest
            if not s or time.monotonic() - s[0] >= 4:
                return self.reply(503)
            payload = dict(s[1], age=time.monotonic() - s[0])
            payload["control"] = config.control and authorize(self) and not local_panel
            if local_panel:
                payload["desktop"] = dict(
                    connection, host=config.host, enabled=config.control
                )
            return self.reply(
                200,
                json.dumps(payload, separators=(",", ":"), allow_nan=False).encode(),
            )
        files = {
            "/": "text/html; charset=utf-8",
            "/app.js": "text/javascript",
            "/manifest.webmanifest": "application/manifest+json",
            "/sw.js": "text/javascript",
            "/theme.css": "text/css",
            "/rig.svg": "image/svg+xml",
            "/192.png": "image/png",
            "/512.png": "image/png",
        }
        if self.path not in files:
            return self.reply(404)
        return self.reply(
            200, (WEB / (self.path[1:] or "index.html")).read_bytes(), files[self.path]
        )

    def do_POST(self):
        self.close_connection = True
        if (
            not self.allowed()
            or self.on_desktop()
            or not config.control
            or not authorize(self)
            or config.local
            or self.path != "/end"
            or self.headers.get("Origin") != "https://" + config.host
            or self.headers.get("Content-Type") != "application/json"
        ):
            return self.reply(403)
        try:
            if (
                self.headers.get("Transfer-Encoding")
                or len(self.headers.get_all("Content-Length", [])) != 1
            ):
                return self.reply(400)
            n = int(self.headers["Content-Length"])
            if not 0 < n < 256 or not latest or time.monotonic() - latest[0] > 4:
                return self.reply(409)
            args = json.loads(self.rfile.read(n))
            if (
                not isinstance(args, list)
                or len(args) != 2
                or type(args[0]) is not int
                or not telemetry.valid(args[1])
            ):
                return self.reply(400)
            key = tuple(args)
            p = targets.get(key)
            if (
                not p
                or not p.is_running()
                or not eligible(p)
                or not config.control
                or not authorize(self)
            ):
                return self.reply(409)
            p.kill()
            return self.reply(204)
        except (ValueError, TypeError, ps.Error, OSError):
            return self.reply(409)


def auto_settings(cli):
    # Tailscale owns authentication. Only devices belonging to the same login
    # can read the API through Serve. Tagged devices do not carry a user login.
    for attempt in range(20):
        try:
            info = json.loads(
                subprocess.check_output(
                    [cli, "status", "--json"],
                    timeout=4,
                    creationflags=telemetry.NO_WINDOW,
                    stderr=subprocess.DEVNULL,
                )
            )
            if info.get("BackendState") == "Running":
                pc = info["Self"]
                login = info["User"][str(pc["UserID"])]["LoginName"]
                if pc.get("Tags") or not login:
                    break
                return pc["DNSName"].rstrip("."), login
        except (subprocess.SubprocessError, ValueError, KeyError, TypeError):
            pass
        if not attempt:
            print(
                "Waiting for Tailscale. Sign in to your personal network.", flush=True
            )
        time.sleep(2)
    raise SystemExit("Start Tailscale with a personal, untagged device and try again.")


def launch(server):
    icons.start()
    telemetry.start()
    threading.Thread(target=collector_loop, daemon=True).start()
    server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--local", action="store_true")
    parser.set_defaults(control=False)
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--host")
    parser.add_argument("--login")
    config = parser.parse_args()

    if config.auto:
        if config.local:
            parser.error("--local is for testing only")
        cli = (
            Path(os.environ.get("ProgramFiles", "C:/Program Files"))
            / "Tailscale"
            / "tailscale.exe"
        )
        if not cli.exists():
            parser.error(
                "Install Tailscale for Windows from https://tailscale.com/download/windows"
            )
        config.host, config.login = auto_settings(cli)
    if config.local:
        config.host, config.control = "127.0.0.1:8765", False
    elif not config.login or not config.host or not config.host.endswith(".ts.net"):
        parser.error("Supply --host PC.tailnet.ts.net and --login account@example.com")
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)

    print(("http://" if config.local else "https://") + config.host, flush=True)
    if config.auto:
        print("Enter this address in Pulse on your phone. Keep this window open.")
        print("End task enabled" if config.control else "Read-only access", flush=True)
        threading.Thread(target=launch, args=(server,), daemon=True).start()
        # Foreground Serve removes the proxy when the launcher closes.
        raise SystemExit(
            subprocess.call([cli, "serve", "--https=443", "http://127.0.0.1:8765"])
        )
    launch(server)
