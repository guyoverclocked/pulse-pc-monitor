"""Sample slow hardware providers separately from the one-second process loop."""

import json
import math
import os
import platform
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

import psutil as ps

machine = {
    "cpu": platform.processor() or platform.machine(),
    "os": platform.system() + " " + platform.release(),
    "cores": ps.cpu_count(logical=False),
    "threads": ps.cpu_count(),
    "disks": [],
}
hw = {}
nv = []
fallback = []
events = deque(maxlen=80)
lock = threading.Lock()
hot = {}
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def valid(n):
    return type(n) in (int, float) and math.isfinite(n)


def reading(raw):
    try:
        n = float(raw)
        return round(n, 1) if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None


def check_alerts(values, now):
    # Sustained readings, hysteresis and a cooldown keep bursts out of notifications.
    for name, limit, unit in [
        ("CPU load", 95, "%"),
        ("Memory use", 90, "%"),
        ("CPU temperature", 90, "°C"),
        ("GPU temperature", 85, "°C"),
    ]:
        value = values.get(name)
        state = hot.setdefault(name, dict(start=None, active=False, last=-1e20))
        if not valid(value) or value < limit - 3:
            state.update(start=None, active=False)
        elif value >= limit:
            if state["start"] is None:
                state["start"] = now
            if (
                now - state["start"] >= 20
                and not state["active"]
                and now - state["last"] > 300
            ):
                state.update(active=True, last=now)
                with lock:
                    events.appendleft(
                        dict(
                            at=int(time.time() * 1000),
                            text=f"{name} reached {value:g}{unit}",
                        )
                    )
        elif not state["active"]:
            state["start"] = None


def recent():
    with lock:
        return list(events)


def inventory():
    global machine
    if os.name == "nt":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                machine["cpu"] = winreg.QueryValueEx(key, "ProcessorNameString")[
                    0
                ].strip()
        except OSError:
            pass
    while True:
        try:
            disks = []
            for d in ps.disk_partitions():
                if "cdrom" in d.opts or "remote" in d.opts or "removable" in d.opts:
                    continue
                try:
                    u = ps.disk_usage(d.mountpoint)
                    disks.append(
                        [
                            d.mountpoint,
                            round(u.free / 2**30, 1),
                            round(u.total / 2**30, 1),
                        ]
                    )
                except OSError:
                    pass
            battery = ps.sensors_battery()
            clock = ps.cpu_freq()
            machine = dict(
                machine,
                disks=disks,
                battery=[battery.percent, battery.power_plugged] if battery else None,
                mhz=round(clock.current) if clock else None,
                boot=ps.boot_time(),
            )
        except (OSError, ps.Error, RuntimeError, AttributeError):
            pass
        time.sleep(15)


def nvidia():
    global nv
    cli = "nvidia-smi"
    if os.name == "nt":
        options = [
            Path(os.environ["SystemRoot"]) / "System32/nvidia-smi.exe",
            Path(os.environ["ProgramFiles"])
            / "NVIDIA Corporation/NVSMI/nvidia-smi.exe",
        ]
        cli = next((p for p in options if p.is_file()), None)
        if not cli:
            return
    while True:
        try:
            raw = subprocess.check_output(
                [
                    cli,
                    "--query-gpu=name,utilization.gpu,power.draw,temperature.gpu,memory.used,memory.total,fan.speed",
                    "--format=csv,noheader,nounits",
                ],
                text=True,
                timeout=2,
                creationflags=NO_WINDOW,
                stderr=subprocess.DEVNULL,
            )
            cards = []
            for line in raw.splitlines():
                fields = line.split(",")
                if len(fields) == 7:
                    cards.append([fields[0].strip(), *map(reading, fields[1:])])
            nv = [time.monotonic(), cards]
        except FileNotFoundError:
            return
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
        time.sleep(2)


def wmi():
    global hw
    if os.name != "nt":
        return
    shell = (
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    # A single reader stays open while the hardware monitor is active. Pipe closes on exit.
    script = r"""
    $ErrorActionPreference='Stop'
    [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
    while ($true) {
      $data = Get-CimInstance -Namespace root\LibreHardwareMonitor -ClassName Sensor |
        Where-Object { $_.SensorType -in 'Power','Temperature','Fan','Voltage','Load','Clock' } |
        Select-Object -First 160 -Property Identifier,Name,Value,SensorType
      ConvertTo-Json -Compress -InputObject @($data)
      Start-Sleep -Seconds 2
    }
    """
    while True:
        try:
            if any(
                (p.info["name"] or "").lower() == "librehardwaremonitor.exe"
                for p in ps.process_iter(["name"])
            ):
                with subprocess.Popen(
                    [shell, "-NoProfile", "-NonInteractive", "-Command", script],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    encoding="utf-8-sig",
                    creationflags=NO_WINDOW,
                ) as proc:
                    try:
                        for line in proc.stdout:
                            rows = json.loads(line)
                            if isinstance(rows, list):
                                hw = {
                                    "stamp": time.monotonic(),
                                    "rows": [
                                        (
                                            str(r["Identifier"]),
                                            str(r["Name"]),
                                            r["SensorType"],
                                            reading(r["Value"]),
                                        )
                                        for r in rows
                                        if isinstance(r, dict) and valid(r.get("Value"))
                                    ],
                                }
                    finally:
                        proc.terminate()
        except (OSError, KeyError, ValueError, ps.Error, subprocess.SubprocessError):
            pass
        time.sleep(8)


def windows_gpu():
    """Fallback utilization for a single WDDM adapter, without extra drivers."""
    global fallback
    if os.name != "nt":
        return
    shell = (
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    script = r"""
    $ErrorActionPreference='Stop'
    [Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
    $adapters = @(Get-CimInstance Win32_VideoController | Select-Object -ExpandProperty Name)
    if ($adapters.Count -ne 1) { exit }
    while ($true) {
        $groups = Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine |
            Group-Object -Property { $_.Name -replace '^pid_[0-9]+_', '' }
        $max = $null
        foreach ($group in $groups) {
            $sum = ($group.Group | Measure-Object UtilizationPercentage -Sum).Sum
            if ($null -eq $max -or $sum -gt $max) { $max = $sum }
        }
        ConvertTo-Json -Compress -InputObject @($adapters[0], $max)
        Start-Sleep -Seconds 3
    }
    """
    while True:
        time.sleep(5)
        if nv or hw:
            continue
        try:
            with subprocess.Popen(
                [shell, "-NoProfile", "-NonInteractive", "-Command", script],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                encoding="utf-8-sig",
                creationflags=NO_WINDOW,
            ) as proc:
                try:
                    for line in proc.stdout:
                        name, load = json.loads(line)
                        if isinstance(name, str) and valid(load):
                            fallback = [time.monotonic(), name, min(100, max(0, load))]
                        if nv or hw:
                            break
                finally:
                    proc.terminate()
        except (OSError, TypeError, ValueError, subprocess.SubprocessError):
            pass
        time.sleep(120)


def sensors(now):
    info, graphics = hw, nv
    rows = info["rows"] if info and now - info["stamp"] < 4 else []
    cards = graphics[1] if graphics and now - graphics[0] < 4 else []

    def get(device, kind, names):
        return next(
            (
                v
                for ident, name, t, v in rows
                if device in ident.lower() and t == kind and name.lower() in names
            ),
            None,
        )

    watts = get("cpu", "Power", {"cpu package", "package", "cpu ppt"})
    temp = get(
        "cpu",
        "Temperature",
        {"cpu package", "core (tctl/tdie)", "cpu (tctl/tdie)", "core (tdie)"},
    )
    if not cards and any("gpu" in r[0] for r in rows):
        cards = [
            [
                "Graphics processor",
                get("gpu", "Load", {"gpu core", "d3d 3d"}),
                get(
                    "gpu",
                    "Power",
                    {"gpu package", "gpu power", "gpu board power", "gpu total"},
                ),
                get("gpu", "Temperature", {"gpu core"}),
                None,
                None,
                None,
            ]
        ]
    fb = fallback
    if not cards and fb and now - fb[0] < 4:
        cards = [[fb[1], fb[2], None, None, None, None, None]]
    return dict(
        machine=machine,
        package=[watts, temp],
        cards=cards,
        gpu=cards[0][1:4] if cards else None,
        sensors=rows,
    )


def start():
    for fn in (inventory, nvidia, wmi, windows_gpu):
        threading.Thread(target=fn, daemon=True).start()
