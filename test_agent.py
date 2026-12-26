import io
import json
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import agent


class Access(unittest.TestCase):
    def setUp(self):
        agent.config = SimpleNamespace(
            host="test.example.ts.net",
            login="me@example.org",
            local=False,
            control=True,
        )
        agent.control_key = "test-key"
        self.h = object.__new__(agent.Handler)
        self.h.path = "/end"
        self.h.headers = {
            "X-Pulse-Key": "test-key",
            "Host": agent.config.host,
            "Tailscale-User-Login": agent.config.login,
            "Origin": "https://" + agent.config.host,
            "Content-Type": "application/json",
        }
        from http.client import HTTPMessage

        headers = HTTPMessage()
        for k, v in self.h.headers.items():
            headers[k] = v
        self.h.headers = headers
        self.h.reply = Mock()
        self.p = Mock()
        agent.targets = {(21, 100): self.p}
        agent.latest = (time.monotonic(), {})

    def submit(self, code, key=(21, 100)):
        body = json.dumps(key).encode()
        self.h.headers["Content-Length"] = str(len(body))
        self.h.rfile = io.BytesIO(body)
        self.h.do_POST()
        self.h.reply.assert_called_with(code)
        if code != 204:
            self.p.kill.assert_not_called()

    def test_missing_key(self):
        del self.h.headers["X-Pulse-Key"]
        self.submit(403)

    def test_rotated_key(self):
        agent.control_key = "changed"
        self.submit(403)

    def test_bad_payload(self):
        self.submit(400, ["text", 0])

    def test_wrong_origin(self):
        self.h.headers.replace_header("Origin", "https://elsewhere")
        self.submit(403)

    def test_wrong_account(self):
        self.h.headers.replace_header("Tailscale-User-Login", "other")
        self.submit(403)
        self.h.path = "/live"
        self.h.do_GET()
        self.h.reply.assert_called_with(403)

    def test_no_header(self):
        del self.h.headers["Tailscale-User-Login"]
        self.submit(403)

    def test_read_only(self):
        agent.config.control = False
        self.submit(403)

    def test_expired(self):
        agent.latest = (time.monotonic() - 5, {})
        self.submit(409)

    def test_wrong_birth(self):
        self.submit(409, (21, 90))

    def test_exited(self):
        self.p.is_running.return_value = False
        self.submit(409)

    @patch("agent.eligible", return_value=False)
    def test_protected(self, _):
        self.submit(409)

    @patch("agent.eligible", return_value=True)
    def test_eligible_mock_only(self, _):
        self.submit(204)
        self.p.kill.assert_called_once()

    @patch("agent.subprocess.check_output")
    def test_address(self, call):
        call.return_value = json.dumps(
            dict(
                BackendState="Running",
                Self=dict(UserID=32, DNSName="pc.test.ts.net."),
                User={"32": dict(LoginName="alice")},
            )
        )
        self.assertEqual(agent.auto_settings("cli"), ("pc.test.ts.net", "alice"))


class Readings(unittest.TestCase):
    def setUp(self):
        import telemetry

        self.t = telemetry
        self.t.hw = {}
        self.t.nv = []
        self.t.hot.clear()
        self.t.events.clear()

    def test_no_devices(self):
        s = self.t.sensors(90)
        self.assertEqual(s["package"], [None, None])
        self.assertIsNone(s["gpu"])

    def test_sensor_units_and_expiry(self):
        self.t.hw = {
            "stamp": 10,
            "rows": [
                ("/intelcpu/0/power/0", "CPU Package", "Power", 42),
                ("/intelcpu/0/temperature/0", "CPU Package", "Temperature", 57),
                ("/gpu-amd/0/load/0", "GPU Core", "Load", 63),
            ],
        }
        self.assertEqual(self.t.sensors(11)["package"], [42, 57])
        self.assertEqual(self.t.sensors(11)["gpu"], [63, None, None])
        self.assertIsNone(self.t.sensors(16)["gpu"])
        self.assertEqual(self.t.sensors(16)["package"], [None, None])

    def test_alerts(self):
        for t in range(20):
            self.t.check_alerts({"CPU load": 96}, t)
        self.assertEqual(len(self.t.recent()), 0)
        for t in range(20, 100):
            self.t.check_alerts({"CPU load": 96}, t)
        self.assertEqual(len(self.t.recent()), 1)
        self.t.check_alerts({"CPU load": 50}, 100)
        for t in range(101, 150):
            self.t.check_alerts({"CPU load": 96}, t)
        self.assertEqual(len(self.t.recent()), 1)

    def test_missing_samples(self):
        self.assertIsNone(self.t.reading("N/A"))
        self.assertIsNone(self.t.reading("nan"))
        self.assertEqual(self.t.reading(0), 0.0)
