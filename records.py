"""Local persistence and report generation. No cloud services required."""

import threading

report_lock = threading.Lock()
import json, sqlite3
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "output"


def database():
    ROOT.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(ROOT / "missions.sqlite")
    db.execute(
        "CREATE TABLE IF NOT EXISTS runs (id INTEGER PRIMARY KEY, stamp TEXT, data TEXT)"
    )
    return db


def save(m):
    with database() as db:
        idx = db.execute(
            "INSERT INTO runs(stamp,data) VALUES (?,?)",
            (datetime.now().strftime("%Y-%m-%d %H:%M"), json.dumps(m.metrics())),
        ).lastrowid
    import csv

    with (ROOT / f"run-{idx}-camera.csv").open("w", newline="") as file:
        out = csv.writer(file)
        out.writerow(
            [
                "x",
                "y",
                "unit",
                "tick",
                "scene_id",
                "boxes",
                "best_confidence",
                "fresh_inference",
            ]
        )
        for (x, y), unit, tick, tile, count, score, fresh in m.camera.audit:
            out.writerow([x, y, unit, tick, tile, count, score, fresh])
    return idx


def history():
    with database() as db:
        return [
            (stamp, json.loads(data))
            for stamp, data in db.execute(
                "SELECT stamp,data FROM runs ORDER BY id DESC LIMIT 10"
            )
        ]


def report(m, rows=(), run_id=None):
    with report_lock:
        return _write(m, rows, run_id)


def _write(m, rows, run_id):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.utils import ImageReader
    import numpy as np
    from matplotlib.figure import Figure
    from io import BytesIO

    ROOT.mkdir(exist_ok=True, parents=True)
    tag = (
        f"run-{run_id}"
        if run_id
        else datetime.now().strftime("snapshot-%Y%m%d-%H%M%S-%f")
    )
    path = ROOT / f"{tag}.pdf"
    c = Canvas(str(path), pagesize=(595, 842))
    c.setTitle("RescueBot AI | Mission report")

    def line(y, s, size=11, bold=False, color="#132643", x=38):
        c.setFillColor(color)
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(x, y, str(s))

    d = m.metrics()
    line(
        794,
        "RESCUEBOT AI     /     OPERATIONS REPORT                                     v4.0",
        11,
        True,
        "#087E79",
    )
    line(747, d["scene"], 26, True)
    state = "Complete" if m.done else "In progress"
    line(
        723,
        f"{state}    |    Seed {m.seed}    |    {m.method}    |    {d['team']} unit(s)    |    {d['ticks']} ticks",
    )
    for i, (label, value) in enumerate(
        [
            ("ASSISTED", str(d["rescued"])),
            ("DETECTED", str(d["found"])),
            ("COVERAGE", str(d["coverage"]) + "%"),
            ("ENERGY", d["energy"]),
        ]
    ):
        line(675, label, 10, True, "#467087", 38 + i * 130)
        line(647, value, 21, True, "#087E79", 38 + i * 130)
    line(
        615,
        f"{d['steps']} moves    /    {d['nodes']} nodes expanded    /    {d['ms']} ms planning    /    {d['charges']} recharges",
    )
    if m.done:
        line(
            597,
            f"Reachable floor scanned: {len(m.free & m.known)}/{len(m.free)}    |    Critical: {len(m.seen & m.critical)}    Injured: {len(m.seen & m.injured)}    Stable: {len(m.seen-m.critical-m.injured)}",
            10,
        )
    else:
        line(597, "Search in progress. Total population unknown.", 10)
    fig = Figure(figsize=(7.4, 2.6), tight_layout=True)
    ax = fig.subplots()
    t, cov, res, power = np.asarray(m.chart).T
    for data, name, col in [
        (cov, "Mapped", "#0e9488"),
        (power, "Lowest battery", "#4763bf"),
        (res, "Assisted / detected", "#d37b12"),
    ]:
        ax.step(t, data, where="post", label=name, color=col)
    ax.set(xlabel="Simulation tick", ylabel="Percent", ylim=(-3, 105))
    ax.grid(alpha=0.2)
    ax.legend(ncol=3, fontsize=8)
    buf = BytesIO()
    fig.savefig(buf, format="png", dpi=125)
    buf.seek(0)
    c.drawImage(ImageReader(buf), 35, 403, 525, 185)
    if rows:
        line(374, "Planner comparison  /  autonomous replays", 14, True)
        for j, row in enumerate(
            [
                dict(
                    zip(
                        [
                            "method",
                            "ticks",
                            "steps",
                            "nodes",
                            "ms",
                            "energy",
                            "rescued",
                            "coverage",
                        ],
                        [
                            "Planner",
                            "Ticks",
                            "Moves",
                            "Nodes",
                            "ms",
                            "Energy",
                            "Saved",
                            "Map %",
                        ],
                    )
                )
            ]
            + list(rows)
        ):
            for k, key in enumerate(
                [
                    "method",
                    "ticks",
                    "steps",
                    "nodes",
                    "ms",
                    "energy",
                    "rescued",
                    "coverage",
                ]
            ):
                line(350 - 19 * j, row[key], 10, j == 0, x=38 + 66 * k)
        line(265, "Same seed and team. Replays exclude manually added debris.", 10)
    line(
        246,
        f"YOLOX-Tiny   /   {m.camera.shots} views   /   {m.camera.forwards} model runs   /   {m.camera.shots-m.camera.forwards} reused results",
        10,
    )
    line(224, "Latest mission events", 14, True)
    for i, (t, msg) in enumerate(m.events[-7:]):
        line(206 - i * 18, f"T+{t:03}     {msg}", 10)
    line(
        43,
        "Software simulation only   /   Energy and distance use grid units   /   Planning times vary by device.",
        9,
        False,
        "#467087",
    )
    c.save()
    return path
