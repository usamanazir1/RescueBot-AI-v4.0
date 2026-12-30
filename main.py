"""RescueBot AI v4.0 desktop controller and console."""

import math, random, threading, queue, time, os
from functools import lru_cache
import pygame as pg
import records
from engine import Mission, SCENES, METHODS, BASE, CELLS, compare

BG = "#09121f"
PANEL = "#111f31"
EDGE = "#25384d"
MUTED = "#9ab0c7"
INK = "#f0f6ff"
AQUA = "#4ce5ca"
BLUE = "#74b9ff"
GOLD = "#ffc46a"
RED = "#ff726f"
UNIT = [AQUA, BLUE]
X, Y, C = 32, 152, 26
canvas = pg.Surface((1280, 800))
buttons = []
mouse = (0, 0)


@lru_cache(None)
def font(size, bold):
    return pg.font.SysFont("segoeui,dejavusans,arial", size, bold=bold)


def text(s, x, y, size=15, col=INK, bold=False, anchor="midleft"):
    f = font(size, bold).render(str(s), True, col)
    canvas.blit(f, f.get_rect(**{anchor: (x, y)}))


def box(x, y, w, h, color=PANEL, r=10, border=None):
    rect = pg.Rect(x, y, w, h)
    pg.draw.rect(canvas, color, rect, border_radius=r)
    if border:
        pg.draw.rect(canvas, border, rect, 1, border_radius=r)
    return rect


def dot(p, r, c, width=0):
    pg.draw.circle(canvas, c, p, r, width)


def line(a, b, c, w=1):
    pg.draw.line(canvas, c, a, b, w)


def button(label, x, y, w, action, on=False, primary=False, h=40):
    rect = pg.Rect(x, y, w, h)
    hot = rect.collidepoint(mouse)
    box(
        x,
        y,
        w,
        h,
        AQUA if primary else "#204453" if on else "#253b52" if hot else PANEL,
        8,
        AQUA if on or hot else EDGE,
    )
    text(
        label,
        rect.centerx,
        rect.centery,
        14,
        BG if primary else AQUA if on else INK,
        True,
        "center",
    )
    buttons.append((rect, action))


def bar(x, y, w, ratio, c):
    box(x, y, w, 6, EDGE, 3)
    if ratio:
        box(x, y, int(w * ratio), 6, c, 3)


def xy(p):
    return X + C * p[0] + 13, Y + C * p[1] + 13


def cross(p, c):
    x, y = p
    box(x - 7, y - 2, 14, 4, c, 1)
    box(x - 2, y - 7, 4, 14, c, 1)


class Voice:
    def __init__(self):
        self.enabled = False
        self.failed = False
        self.q = queue.Queue()
        threading.Thread(target=self.work, daemon=True).start()

    def say(self, msg):
        if self.enabled:
            self.q.put(msg)

    def work(self):
        engine = None
        while True:
            msg = self.q.get()
            if not self.enabled:
                continue
            try:
                if engine is None:
                    import pyttsx3

                    engine = pyttsx3.init()
                    engine.setProperty("rate", 175)
                engine.say(msg)
                engine.runAndWait()
            except Exception:
                self.failed = True
                self.enabled = False
                engine = None


class App:
    def __init__(self):
        from vision import Feed

        self.feeds = {3: Feed(), 4: Feed()}
        self.feed = self.feeds[3]
        self.hit_view = True
        self.spoken = False
        self.m = Mission(seed=random.randrange(1000, 10000))
        self.voice = Voice()
        self.page = 0
        self.live = False
        self.speed = 1
        self.rows = []
        self.runs = records.history()
        self.notice = ""
        self.delay = 0
        self.thermal = False
        self.results = queue.Queue()
        self.pending = set()
        self.version = 0
        self.confirm = None

    def job(self, kind, run_id=None):
        if kind in self.pending:
            return
        if kind == "report" and "compare" in self.pending:
            self.notice = "Wait for results, then export again"
            return
        import copy

        self.pending.add(kind)
        m = copy.deepcopy(self.m)
        version = self.version
        rows = self.rows

        def worker():
            try:
                if kind == "compare":
                    result = compare(m)
                else:
                    result = records.report(m, rows, run_id).name
                self.results.put((version, kind, result, None))
            except Exception as e:
                self.results.put((version, kind, None, str(e)))

        threading.Thread(target=worker, daemon=False).start()

    def action(self, a):
        m = self.m
        pages = ["map", "analysis", "history", "image", "video"]
        if a in pages:
            dest = pages.index(a)
            if self.page == 4 and dest != 4 and self.feed.busy():
                if self.feed.camera:
                    self.feed.close()
                else:
                    self.feed.paused = True
            if dest >= 3:
                self.feed = self.feeds[dest]
            self.page = dest
            self.live = False if self.page else self.live
            if self.page == 1 and not self.rows:
                self.job("compare")
            if self.page == 2:
                self.runs = records.history()
            return
        if self.page >= 3 and a != "voice":
            self.media_action(a)
            return
        if a == "toggle_view":
            self.hit_view = not self.hit_view
            return
        if a == "reuse":
            m.camera.reuse = not m.camera.reuse
            self.notice = (
                "Caching identical views"
                if m.camera.reuse
                else "Fresh YOLO per new floor cell (slower)"
            )
            return
        if a in ["down", "up", "random"]:
            if m.tick and not m.done:
                self.notice = "Use Replay before editing victim count"
                return
            count = (
                None
                if a == "random"
                else max(
                    1,
                    min(
                        30,
                        (m.count or (0 if a == "up" else 31))
                        + (1 if a == "up" else -1),
                    ),
                )
            )
            self.live = False
            self.m = Mission(m.scene, m.seed, m.method, len(m.bots), count)
            self.rows = []
            self.version += 1
            self.page = 0
            self.delay = 0
            self.notice = ""
        elif a in ["new", "scene", "method", "team", "replay"]:
            if m.tick and not m.done and self.confirm != a:
                self.live = False
                self.confirm = a
                self.notice = "Press again to discard this run"
                return
            self.version += 1
            self.m = Mission(
                (m.scene + (a == "scene")) % 5,
                random.randrange(1000, 10000) if a == "new" else m.seed,
                METHODS[(METHODS.index(m.method) + (a == "method")) % 3],
                3 - len(m.bots) if a == "team" else len(m.bots),
                m.count,
            )
            self.rows = []
            self.live = False
            self.delay = 0
            self.notice = ""
            self.page = 0
        elif a == "start":
            if m.done:
                self.action("replay")
            self.page = 0
            self.live = not self.live
            if self.live:
                self.voice.say("Rescue team deployed")
            self.notice = ""
        elif a in ("plus", "minus"):
            self.speed = max(0.5, min(8, self.speed * (2 if a == "plus" else 0.5)))
        elif a == "voice":
            self.voice.enabled = not self.voice.enabled
            self.voice.failed = False
            self.voice.say("Voice alerts active")
        elif a == "thermal":
            self.thermal = not self.thermal
        elif a == "report":
            self.job("report")
        if self.confirm:
            self.notice = ""
        self.confirm = None

    def update(self, dt):
        while not self.results.empty():
            version, kind, result, error = self.results.get()
            self.pending.discard(kind)
            if error:
                self.notice = "Error: " + error[:31]
            elif kind in ("report", "auto"):
                self.notice = "Saved output/" + result
            elif version == self.version:
                self.rows = result
                self.notice = "Comparison ready"
            elif self.page == 1:
                self.job("compare")
        if (
            self.page >= 3
            and self.feed.frame is not None
            and self.feed.frame[1]
            and not self.spoken
            and self.voice.enabled
        ):
            self.voice.say("Person detected")
            self.spoken = True
        if not self.live:
            return
        self.delay += dt * self.speed
        while self.delay >= 0.32 and self.live:
            self.delay -= 0.32
            m = self.m
            n = len(m.events)
            m.step()
            for _, msg in m.events[n:]:
                if "YOLO" in msg or "assisted" in msg or "limit" in msg:
                    self.voice.say(msg)
            if m.done:
                self.live = False
                self.job("auto", records.save(m))

    def terrain(self, t):
        m = self.m
        box(X - 5, Y - 5, 790, 530, PANEL, 8, EDGE)
        canvas.set_clip((X, Y, 780, 520))
        for p in CELLS:
            x, y = xy(p)
            known = p in m.known
            color = (
                ("#20374a" if not self.thermal else "#252343") if known else "#0e1b2b"
            )
            box(x - 12, y - 12, 25, 25, color, 2)
            if not known:
                if sum(p) % 4 == 0:
                    dot((x, y), 1, "#25384a")
                continue
            if p in m.walls or p in m.blocks:
                box(x - 11, y - 10, 23, 22, "#364859", 3)
                box(x - 11, y - 12, 22, 20, "#687d90" if p in m.walls else GOLD, 3)
                line((x - 8, y - 9), (x + 7, y - 9), "#91a1ae", 2)
                if m.scene in (0, 2, 4) or p in m.blocks:
                    pg.draw.lines(
                        canvas,
                        "#3d4e60",
                        False,
                        [(x - 5, y - 11), (x + 2, y - 4), (x - 3, y), (x + 2, y + 7)],
                        2,
                    )
            elif p in m.fire:
                box(x - 12, y - 12, 25, 25, "#542c38", 3)
                dot((x, y + 3), 8, RED)
                pg.draw.polygon(
                    canvas,
                    RED,
                    [
                        (x - 8, y + 3),
                        (x + 3, y - 11 + int(2 * math.sin(t * 7 + x))),
                        (x + 7, y + 3),
                    ],
                )
                dot((x, y + 5), 4, GOLD)
            elif p in m.danger:
                box(x - 12, y - 12, 25, 25, "#483a31", 2)
                for i in (-6, 0, 6):
                    line((x + i - 3, y + 6), (x + i + 3, y - 6), "#c59046", 2)
            elif p in m.smoke:
                for a, b in [(-4, 3), (4, 3), (0, -3)]:
                    dot((x + a, y + b), 5, "#69758c")
        for i, b in enumerate(m.bots):
            color = UNIT[i]
            pts = [xy(p) for p in b.trail + [b.pos]]
            if len(pts) > 1:
                pg.draw.lines(canvas, ["#26756f", "#375a89"][i], False, pts, 3)
            for q in b.path:
                dot(xy(q), 3, color)
            x, y = xy(b.pos)
            radar = pg.Surface((212, 212), pg.SRCALPHA)
            rgb = tuple(pg.Color(color))[:3]
            dotcolor = (*rgb, 95)
            pg.draw.circle(radar, (*rgb, 14), (106, 106), 104)
            pg.draw.circle(radar, dotcolor, (106, 106), 104, 1)
            for j in range(24):
                a = t * 2 + i * 3 - j * 0.026
                pg.draw.line(
                    radar,
                    (*rgb, 105 - j * 4),
                    (106, 106),
                    (106 + 104 * math.cos(a), 106 + 104 * math.sin(a)),
                    3,
                )
            canvas.blit(radar, (x - 106, y - 106))
        x, y = xy(BASE)
        box(x - 12, y - 12, 24, 24, "#125650", 5, AQUA)
        pg.draw.polygon(
            canvas,
            AQUA,
            [
                (x + 3, y - 10),
                (x - 7, y + 1),
                (x, y + 1),
                (x - 2, y + 10),
                (x + 8, y - 2),
                (x + 2, y - 2),
            ],
        )
        for p in m.seen:
            q = xy(p)
            c = (
                AQUA
                if p in m.saved
                else RED if p in m.critical else GOLD if p in m.injured else BLUE
            )
            if self.thermal and p not in m.saved:
                for rad, col in [(20, "#733556"), (15, "#da584c"), (11, "#ffa538")]:
                    dot(q, rad, col)
            dot(q, 10, BG)
            dot(q, 10, c, 2)
            cross(q, c)
        for i, b in enumerate(m.bots):
            x, y = xy(b.pos)
            if len(m.bots) == 2 and m.bots[0].pos == m.bots[1].pos:
                x += i * 18 - 9
            if b.trail and self.live:
                px, py = xy(b.trail[-1])
                f = max(0, 1 - self.delay / 0.22)
                x += int((px - x) * f)
                y += int((py - y) * f)
            dot((x, y), 13, BG)
            dot((x, y), 11, UNIT[i])
            text(i + 1, x, y, 14, BG, True, "center")
        if not m.tick and not self.live:
            box(285, 272, 460, 267, "#14273a", 16, "#33526a")
            text(f"MISSION BRIEF     /     0{m.scene+1}", 313, 306, 14, AQUA, True)
            text("Search every reachable area", 312, 347, 23, INK, True)
            text("Total unknown to robots. Reach every", 313, 387, 16)
            text("marked cell to provide assistance.", 313, 410, 16)
            text("Fire blocks movement. Smoke costs energy.", 313, 450, 15, MUTED)
            button("Deploy team    >", 313, 477, 192, "start", primary=True)
            text("or press Space", 526, 497, 14, MUTED)
        canvas.set_clip(None)
        for k, (label, c) in enumerate(
            [
                ("Base", AQUA),
                ("Stable", BLUE),
                ("Injured", GOLD),
                ("Critical", RED),
                ("Assisted", AQUA),
                ("Fire", RED),
                ("Smoke", "#8995ad"),
                ("Risk", GOLD),
                ("Debris", "#91a1ae"),
            ]
        ):
            x = 33 + 87 * k
            if k in [1, 2, 3, 4]:
                cross((x + 6, 698), c)
            else:
                box(x, 692, 12, 12, c, 3)
            text(label, x + 19, 698, 13, MUTED)

    def dashboard(self):
        m = self.m
        box(840, 148, 412, 150, PANEL, 13, EDGE)
        for k, (name, value, col) in enumerate(
            [
                ("ASSISTED", str(len(m.saved)), AQUA),
                ("DETECTED", str(len(m.seen)), GOLD),
                ("MAPPED", f"{m.chart[-1][1]:.0f}%", BLUE),
            ]
        ):
            x = 861 + 132 * k
            text(name, x, 177, 13, MUTED, True)
            text(value, x, 211, 27, col, True)
            if k == 1:
                text("Final count" if m.done else "Total unknown", x, 240, 12, MUTED)
                continue
            bar(
                x,
                239,
                101,
                [
                    len(m.saved) / max(1, len(m.seen)),
                    1 if m.done else 0,
                    len(m.known) / 600,
                ][k],
                col,
            )
        text(
            f"{sum(b.steps for b in m.bots)} moves    /    {m.nodes:,} nodes    /    {m.ms:.1f} ms",
            862,
            272,
            14,
        )
        camera = m.camera
        y = 311
        for i, b in enumerate(m.bots):
            x = 840 + 211 * i
            box(x, y, 201, 73, PANEL, 10, EDGE)
            text(f"U{i+1}  {b.mode}", x + 12, y + 19, 14, UNIT[i], True)
            text(f"{b.steps} moves", x + 12, y + 42, 13, MUTED)
            text(f"{b.power/1.6:.0f}%", x + 186, y + 42, 13, INK, True, "midright")
            bar(x + 12, y + 56, 177, b.power / 160, UNIT[i] if b.power > 40 else GOLD)
        if len(m.bots) == 1:
            box(1051, y, 201, 73, PANEL, 10, EDGE)
            text("Solo deployment", 1152, y + 36, 14, MUTED, False, "center")
        box(840, 396, 412, 209, PANEL, 11, EDGE)
        shot = camera.latest_hit if self.hit_view and camera.latest_hit else camera.last
        rgb = camera.display(shot)[:, :, ::-1].copy()
        view = pg.image.frombuffer(rgb, (rgb.shape[1], rgb.shape[0]), "RGB")
        canvas.blit(pg.transform.smoothscale(view, (179, 179)), (854, 411))
        text("VIRTUAL CAMERA", 1047, 422, 14, AQUA, True)
        text(f"U{shot[1]}  /  {shot[0]}  /  T{shot[2]}", 1047, 449, 13, INK)
        text(
            f"Person  {shot[5]:.0%}" if shot[4] else "No person",
            1047,
            474,
            16,
            GOLD if shot[4] else MUTED,
            True,
        )
        text(f"{camera.shots} views   /   {camera.forwards} runs", 1047, 497, 13, MUTED)
        button(
            "Last hit" if self.hit_view else "Latest view",
            1046,
            513,
            189,
            "toggle_view",
            h=33,
        )
        button(
            "Cache on" if camera.reuse else "Fresh YOLO",
            1046,
            553,
            189,
            "reuse",
            not camera.reuse,
            h=33,
        )
        box(840, 617, 412, 95, PANEL, 11, EDGE)
        text("MISSION LOG", 856, 637, 12, MUTED, True)
        text(f"T+{m.tick:03}", 1234, 637, 13, AQUA, True, "midright")
        for j, (tick, msg) in enumerate(m.events[-2:][::-1]):
            text(f"{tick:03}    {msg}", 856, 662 + j * 24, 13, INK if not j else MUTED)

    def analysis(self):
        text("Planner comparison", 32, 175, 25, INK, True)
        text(
            "Autonomous replays   /   Same seed and team   /   Manual debris excluded",
            32,
            213,
            16,
            MUTED,
        )
        self.table(self.rows, 244)
        if not self.rows:
            text("Running three missions...", 54, 326, 18, AQUA)
        box(32, 458, 1216, 249, PANEL, 12, EDGE)
        text("Current mission", 54, 486, 18, INK, True)
        for j, (label, c) in enumerate(
            [("Mapped", BLUE), ("Of detected", AQUA), ("Lowest battery", GOLD)]
        ):
            dot((770 + 140 * j, 486), 5, c)
            text(label, 782 + 140 * j, 486, 14)
        for n in (0, 25, 50, 75, 100):
            y = 660 - int(n * 1.45)
            line((110, y), (1212, y), EDGE)
            text(f"{n}%", 92, y, 13, MUTED, False, "midright")
        for j, c in enumerate((BLUE, AQUA, GOLD)):
            points = [
                (
                    110 + int(t * 1102 / max(1, self.m.tick)),
                    660 - round([mapped, saved, batt][j] * 1.45),
                )
                for t, mapped, saved, batt in self.m.chart
            ]
            if len(points) > 1:
                pg.draw.lines(canvas, c, False, points, 3)
            dot(points[-1], 4, c)
        text("Tick 0", 110, 684, 13, MUTED)
        text(f"Tick {self.m.tick}", 1210, 684, 13, MUTED, False, "midright")

    def table(self, rows, y, hist=False):
        labels = [
            "Planner",
            "Ticks",
            "Moves",
            "Nodes",
            "Time (ms)",
            "Energy",
            "Detected",
            "Assisted",
            "Map %",
        ]
        keys = [
            "method",
            "ticks",
            "steps",
            "nodes",
            "ms",
            "energy",
            "found",
            "rescued",
            "coverage",
        ]
        xs = [53, 189, 320, 451, 585, 724, 850, 993, 1124]
        if hist:
            labels = [
                "Date / time",
                "Scenario",
                "Seed",
                "Units",
                "Planner",
                "Ticks",
                "Moves",
                "Assisted",
                "Map %",
            ]
            keys = [
                "date",
                "scene",
                "seed",
                "team",
                "method",
                "ticks",
                "steps",
                "rescued",
                "coverage",
            ]
            xs = [53, 250, 436, 538, 640, 764, 885, 998, 1124]
        for j, row in enumerate([dict(zip(keys, labels))] + rows):
            box(32, y + j * 42, 1216, 40, EDGE if not j else PANEL, 6)
            for x, key in zip(xs, keys):
                text(
                    row[key],
                    x,
                    y + j * 42 + 20,
                    15,
                    MUTED if j == 0 else AQUA if key in ("method", "rescued") else INK,
                    j == 0,
                )

    def media_action(self, a):
        from vision import ROOT, OUTPUT

        f = self.feed
        photo = self.page == 3
        try:
            if a == "stop":
                f.close()
                f.source = ""
                return
            if a == "folder":
                OUTPUT.mkdir(exist_ok=True, parents=True)
                if os.name == "nt":
                    os.startfile(str(f.dest or OUTPUT))
                else:
                    print(f.dest or OUTPUT)
                return
            if a in ("start", "pause") and not photo and f.busy():
                f.paused = not f.paused
                return
            if f.busy():
                return
            if a in ("plus", "minus"):
                f.threshold = round(
                    max(0.1, min(0.9, f.threshold + (0.05 if a == "plus" else -0.05))),
                    2,
                )
                if photo and f.photo is not None:
                    f.start(f.path, True)
            elif a == "save":
                f.save_photo()
            elif a == "demo":
                self.spoken = False
                f.start(str(ROOT / "assets" / "scenes.png"), True)
            elif a in ("webcam", "second"):
                self.spoken = False
                f.start(int(a == "second"))
            elif a == "render" and isinstance(f.path, str):
                f.start(f.path, False, True)
            elif a in ("file", "export"):
                import tkinter as tk
                from tkinter import filedialog

                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                try:
                    path = filedialog.askopenfilename(
                        parent=root,
                        title="Choose local media",
                        filetypes=(
                            [("Photos", "*.jpg *.jpeg *.png *.webp *.bmp")]
                            if photo
                            else [("Videos", "*.mp4 *.avi *.mov *.mkv *.m4v")]
                        ),
                    )
                finally:
                    root.destroy()
                if path:
                    self.spoken = False
                    f.start(path, photo, a == "export")
        except Exception as e:
            print(e)
            f.status = "Check file or folder"

    def vision_panel(self):
        f = self.feed
        photo = self.page == 3
        info = f.frame
        busy = f.busy()
        if photo:
            button("Open image", 32, 94, 155, "file", primary=True)
            button("Try sample", 197, 94, 144, "demo")
            button("Save image + crops", 351, 94, 207, "save", bool(f.photo))
            button("Clear", 568, 94, 100, "stop")
        else:
            button("Open video", 32, 94, 144, "file", primary=True)
            button("Open + export", 186, 94, 158, "export")
            button("Resume" if f.paused else "Pause", 354, 94, 109, "pause", f.paused)
            button("Stop", 473, 94, 93, "stop")
            button("Camera 0", 576, 94, 120, "webcam")
            button("Camera 1", 706, 94, 120, "second")
            if not busy and isinstance(f.path, str):
                button(
                    "Export again" if f.export else "Export video",
                    836,
                    94,
                    155,
                    "render",
                )
        button("Open results", 1068, 94, 179, "folder")
        box(32, 156, 844, 542, PANEL, 12, EDGE)
        if info is None:
            for offset in [0, 15, 30]:
                dot((454, 355), 58 - offset, AQUA if not offset else EDGE, 2)
            cross((454, 355), AQUA)
            text(
                "Image analysis" if photo else "Video tracking",
                454,
                455,
                25,
                INK,
                True,
                "center",
            )
            text(
                (
                    "Choose a photo or try the sample scenes."
                    if photo
                    else "Open a local video or select an optional camera."
                ),
                454,
                496,
                16,
                MUTED,
                False,
                "center",
            )
        else:
            rgb = info[0]
            h, w = rgb.shape[:2]
            surf = pg.image.frombuffer(rgb, (w, h), "RGB")
            canvas.blit(surf, surf.get_rect(center=(454, 427)))
        box(897, 156, 351, 542, PANEL, 12, EDGE)
        text(
            "PEOPLE DETECTED" if photo else "PEOPLE IN FRAME", 922, 194, 14, MUTED, True
        )
        text(info[1] if info else "--", 922, 246, 50, AQUA, True)
        text("Paused" if f.paused else f.status, 922, 306, 18, INK, True)
        text(f.source[:31], 922, 333, 14, MUTED)
        line((922, 360), (1222, 360), EDGE)
        for j, (key, val) in enumerate(
            [
                ("Top score", f"{info[5]:.1%}" if info else "--"),
                ("Crops available", info[1] if info else 0),
            ]
            if photo
            else [
                ("Frame", info[2] if info else 0),
                ("Peak people", info[4] if info else 0),
                ("Track IDs (estimate)", info[3] if info else 0),
            ]
        ):
            text(key, 922, 388 + 31 * j, 15, MUTED)
            text(val, 1220, 388 + 31 * j, 16, INK, True, "midright")
        text("CONFIDENCE THRESHOLD", 922, 502, 13, MUTED, True)
        button("-", 922, 529, 56, "minus")
        text(f"{f.threshold:.0%}", 1070, 549, 20, INK, True, "center")
        button("+", 1166, 529, 56, "plus")
        text(
            "Stop to change settings" if busy else "Adjust in 5% steps",
            922,
            601,
            14,
            MUTED,
        )
        text("YOLOX-Tiny   /   Local CPU", 922, 656, 15, AQUA, True)
        text(
            (
                "Save the annotated photo, one crop per detection and a CSV."
                if photo
                else "Open + export writes a silent MP4 and track CSV. Let the video finish before leaving."
            ),
            32,
            740,
            16,
            INK,
            True,
        )
        text(
            (
                "output/media/" + f.dest.name
                if f.dest
                else (
                    "Person detections cannot determine injury."
                    if photo
                    else "IDs may change after occlusion. Camera previews are not recorded."
                )
            ),
            32,
            773,
            15,
            AQUA if f.dest else MUTED,
        )

    def draw(self, t):
        buttons.clear()
        canvas.fill(BG)
        box(0, 0, 1280, 73, "#101e2e", 0)
        dot((50, 37), 20, AQUA, 2)
        cross((50, 37), AQUA)
        text("RescueBot", 84, 36, 25, INK, True)
        text("AI", 222, 36, 25, AQUA, True)
        text("v4.0", 266, 38, 14, MUTED, True)
        for i, (label, key) in enumerate(
            [
                ("Mission", "map"),
                ("Analytics", "analysis"),
                ("History", "history"),
                ("Images", "image"),
                ("Video", "video"),
            ]
        ):
            button(label, 349 + i * 141, 16, 130, key, self.page == i)
        button(
            (
                "Voice unavailable"
                if self.voice.failed
                else "Voice on" if self.voice.enabled else "Voice off"
            ),
            1084,
            16,
            168,
            "voice",
            self.voice.enabled,
        )
        m = self.m
        if self.page >= 3:
            self.vision_panel()
            return
        button(SCENES[m.scene] + "   >", 31, 90, 202, "scene")
        button(m.method + "   >", 244, 90, 133, "method")
        button(
            f"{len(m.bots)} unit" + ("s" if len(m.bots) > 1 else "") + "   >",
            388,
            90,
            121,
            "team",
        )
        button("Thermal", 520, 90, 117, "thermal", self.thermal)
        button("-", 650, 90, 33, "down")
        button(
            (
                "Unknown"
                if m.tick and not m.done
                else "Random 1-30" if m.count is None else f"Victims: {m.count}"
            ),
            687,
            90,
            125,
            "random",
        )
        button("+", 816, 90, 33, "up")
        if not self.page:
            text(f"Seed {m.seed}", 970, 327, 13, MUTED)
            if m.done:
                text(
                    f"Floor: {len(m.known & m.free)}/{len(m.free)} scanned",
                    1248,
                    327,
                    13,
                    AQUA,
                    True,
                    "midright",
                )
        tag = (
            "DONE"
            if m.done
            else "LIVE" if self.live else "PAUSED" if m.tick else "READY"
        )
        dot((877, 110), 5, AQUA if self.live or m.done else GOLD)
        text(tag, 894, 110, 14, INK, True)
        button("Replay", 1000, 90, 110, "replay")
        button("New map", 1121, 90, 131, "new")
        if self.page == 0:
            self.terrain(t)
            self.dashboard()
        elif self.page == 1:
            self.analysis()
        else:
            text("Mission history", 32, 171, 25, INK, True)
            text(
                "Last 10 finished runs on this computer   /   Full history in output/missions.sqlite",
                32,
                207,
                15,
                MUTED,
            )
            self.table([dict(data, date=stamp) for stamp, data in self.runs], 235, True)
            if not self.runs:
                text("Complete a mission to see its results here.", 54, 325, 18, MUTED)
        line((0, 727), (1280, 727), EDGE)
        button(
            (
                "Run again"
                if m.done
                else "Pause" if self.live else "Resume" if m.tick else "Start mission"
            ),
            31,
            742,
            182,
            "start",
            primary=True,
            h=44,
        )
        button("-", 230, 744, 47, "minus")
        text(f"{self.speed:g}x", 316, 764, 18, INK, True, "center")
        button("+", 354, 744, 47, "plus")
        msg = self.notice or (
            "Writing PDF..."
            if self.pending.intersection({"report", "auto"})
            else (
                (
                    "All reachable floor scanned"
                    if m.done
                    else "Click a mapped floor cell to drop temporary debris"
                )
                if not self.page
                else "Return to Mission to resume"
            )
        )
        text(msg, 430, 765, 15, GOLD if self.confirm else MUTED)
        button("Export PDF", 1084, 742, 168, "report", h=44)


def main():
    global mouse
    pg.display.init()
    pg.font.init()
    pg.display.set_caption("RescueBot AI  |  Mission Control  v4.0")
    w, h = pg.display.get_desktop_sizes()[0]
    scale = min(1, w / 1320, (h - 95) / 800)
    screen = pg.display.set_mode((int(1280 * scale), int(800 * scale)), pg.RESIZABLE)
    clock = pg.time.Clock()
    app = App()
    keys = {
        pg.K_SPACE: "start",
        pg.K_r: "new",
        pg.K_s: "scene",
        pg.K_a: "method",
        pg.K_t: "thermal",
        pg.K_v: "voice",
        pg.K_b: "team",
        pg.K_p: "report",
        pg.K_EQUALS: "plus",
        pg.K_PLUS: "plus",
        pg.K_MINUS: "minus",
        pg.K_1: "map",
        pg.K_2: "analysis",
        pg.K_3: "history",
        pg.K_4: "image",
        pg.K_5: "video",
        pg.K_c: "reuse",
    }
    while True:
        dt = min(0.12, clock.tick(45) / 1000)
        w, h = screen.get_size()
        s = min(w / 1280, h / 800)
        dx, dy = int((w - 1280 * s) / 2), int((h - 800 * s) / 2)

        def logical(p):
            return (int((p[0] - dx) / s), int((p[1] - dy) / s))

        mouse = logical(pg.mouse.get_pos())
        for e in pg.event.get():
            if e.type == pg.QUIT or (e.type == pg.KEYDOWN and e.key == pg.K_ESCAPE):
                for feed in app.feeds.values():
                    feed.close()
                pg.quit()
                return
            if e.type == pg.KEYDOWN and e.key in keys:
                app.action(keys[e.key])
            if e.type == pg.MOUSEBUTTONDOWN and e.button == 1:
                x, y = logical(e.pos)
                for rect, a in buttons:
                    if rect.collidepoint(x, y):
                        app.action(a)
                        break
                else:
                    if app.page == 0 and app.m.tick and not app.m.done:
                        app.m.obstruct(((x - X) // C, (y - Y) // C))
        app.update(dt)
        app.draw(time.monotonic())
        screen.fill(BG)
        screen.blit(
            pg.transform.smoothscale(canvas, (int(1280 * s), int(800 * s))), (dx, dy)
        )
        pg.display.flip()


if __name__ == "__main__":
    main()
