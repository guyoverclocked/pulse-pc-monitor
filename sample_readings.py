"""Deterministic test values for browser QA and the offline preview only."""

import math
import time


def fixture():
    series = []
    for i in range(60):
        a, b, c, d = math.sin(i / 4), math.sin(i / 3), math.sin(i / 5), math.cos(i / 13)
        series.append(
            [
                round(32 + 16 * a + 11 * b * b + 4 * c, 1),
                round(51 + 2 * c + 2 * d, 1),
                round(12 + 10 * a * a + 9 * c + 25 * (i % 13 == 0), 1),
                round(7 + 5 * b + 3 * d * d, 1),
                round(54 + 20 * c + 7 * b, 1),
                round(43 + 8 * a + 3 * b, 1),
                round(142 + 23 * c + 8 * a, 1),
                round(52 + 4 * b),
                round(64 + 5 * c),
            ]
        )
    cpu, ram, disk, net, gpu, watts, board, temp, gt = series[-1]
    rows = [
        [
            name + ".exe",
            101 + i,
            val,
            mb,
            time.time() - 3550,
            False,
            None,
            1.2,
            0.8,
            34,
            4,
        ]
        for i, (name, val, mb) in enumerate(
            [
                ("Blender", 15.2, 3240),
                ("Chrome", 6.3, 731),
                ("Discord", 3.1, 405),
                ("Chrome", 1.3, 325),
                ("Spotify", 1.2, 231),
                ("Explorer", 0.8, 165),
                ("Steam", 0.3, 135),
            ]
        )
    ]
    return dict(
        host="Studio PC",
        version=2,
        age=0.25,
        cpu=cpu,
        ram=ram,
        gb=32,
        rows=rows,
        rates=[net - 1, 1, disk - 5, 5],
        gpu=[gpu, board, gt],
        package=[watts, temp],
        history=series,
        cards=[["NVIDIA GeForce RTX 4070", gpu, board, gt, 4300, 12288, 45]],
        machine=dict(
            cpu="AMD Ryzen 7 7800X3D",
            os="Windows 11",
            cores=8,
            threads=16,
            boot=time.time() - 15500,
            mhz=4200,
            disks=[["C:", 532, 953]],
        ),
        sensors=[
            ["/cpu/0/fan/0", "CPU fan", "Fan", 1350],
            ["/cpu/0/temp/0", "CPU package", "Temperature", temp],
        ],
        alerts=[dict(at=int(time.time() * 1000), text="CPU load reached 96%")],
    )
