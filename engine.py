"""Deterministic, discrete-time cooperative search simulation."""

from collections import deque
from dataclasses import dataclass, field
from heapq import heappush, heappop
import random
from camera import Camera, render_world
from time import perf_counter

W, H = 30, 20
BASE = (2, 10)
SCENES = ["Earthquake", "Fire emergency", "Collapse", "Industrial", "Random terrain"]
METHODS = ["A*", "BFS", "Dijkstra"]
CELLS = {(x, y) for x in range(W) for y in range(H)}


def dist(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def near(p):
    x, y = p
    return ((x + 1, y), (x, y + 1), (x - 1, y), (x, y - 1))


ADJ = {p: tuple(q for q in near(p) if q in CELLS) for p in CELLS}
SCAN = {
    p: {q for q in CELLS if (q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2 <= 16}
    for p in CELLS
}


def flood(start, free):
    d = {start: 0}
    queue = deque([start])
    while queue:
        u = queue.popleft()
        for v in ADJ[u]:
            if v in free and v not in d:
                d[v] = d[u] + 1
                queue.append(v)
    return d


def route(start, goal, free, risks, method):
    """Return steps excluding start, plus the number of expanded nodes."""
    fifo = method == "BFS"
    queue = deque([(0, 0, start)]) if fifo else [(0, 0, start)]
    costs = {start: 0}
    parent = {start: None}
    expanded = 0
    while queue:
        _, g, u = queue.popleft() if fifo else heappop(queue)
        if g != costs[u]:
            continue
        expanded += 1
        if u == goal:
            path = []
            while u != start:
                path.append(u)
                u = parent[u]
            return path[::-1], expanded
        for v in ADJ[u]:
            if v not in free:
                continue
            cost = g + 1 + (0 if method == "BFS" else risks.get(v, 0))
            if cost < costs.get(v, 10**9):
                costs[v], parent[v] = cost, u
                h = dist(v, goal) if method == "A*" else 0
                if fifo:
                    queue.append((cost, cost, v))
                else:
                    heappush(queue, (cost + h, cost, v))
    return [], expanded


@dataclass
class Bot:
    pos: tuple = BASE
    power: int = 160
    mode: str = "Ready"
    path: list = field(default_factory=list)
    trail: list = field(default_factory=list)
    steps: int = 0
    used: int = 0
    charges: int = 0


class Mission:
    def __init__(self, scene=0, seed=2027, method="A*", team=2, count=None):
        if count is not None and not 1 <= count <= 30:
            raise ValueError("Count must be from 1 to 30")
        self.count = count
        self.scene, self.seed, self.method = scene, seed, method
        r = random.Random(seed + scene * 100000)
        self.bots = [Bot() for _ in range(team)]
        self.tick = self.nodes = self.ms = 0
        self.done = False
        self.events = []
        self.chart = []
        self.blocks = {}
        self.known = set()
        self.seen = set()
        self.saved = set()
        for _ in range(200):
            walls = set()
            for x, y in sorted(CELLS):
                if dist((x, y), BASE) < 4:
                    continue
                if scene == 4:
                    wall = r.random() < 0.23
                elif scene == 3:
                    wall = x % 6 in (3, 4) and y % 8 < 6
                elif scene == 2:
                    wall = r.random() < 0.29
                else:
                    wall = (x % 7 == 0 or y % 6 == 0) and r.random() < 0.74
                if wall:
                    walls.add((x, y))
            fire = set(
                r.sample(
                    sorted(p for p in CELLS - walls if dist(p, BASE) > 6),
                    [6, 21, 4, 9, 8][scene],
                )
            )
            free = set(flood(BASE, CELLS - walls - fire))
            if len(free) > 320 and max(x for x, y in free) > 26:
                break
        self.walls, self.fire, self.free = CELLS - free - fire, fire, free
        self.risk = {p: 3 for f in fire for p in ADJ[f] if p in free}
        self.smoke = set(self.risk)
        self.danger = set(
            r.sample(sorted(free - self.smoke - {BASE}), 22 if scene == 3 else 10)
        )
        self.risk.update(dict.fromkeys(self.danger, 6))
        targets = r.sample(
            sorted(p for p in free if dist(p, BASE) > 5),
            count if count is not None else r.randint(1, 30),
        )
        self.victims = set(targets)
        self.critical = set(targets[::3])
        self.injured = set(targets[1::3])
        self.camera = Camera(render_world(self.free, self.victims, seed))
        self.scan(BASE, 1)
        self.log("Map initialized. Rescue team ready.")
        self.record()

    def log(self, msg):
        self.events.append((self.tick, msg))

    def scan(self, p, unit):
        # Only survey new floor cells. Never inspect the target set here.
        visible = (SCAN[p] & self.free) - self.known
        self.known.update(SCAN[p])
        for q in sorted(visible):
            if self.camera.capture(q, unit, self.tick):
                self.seen.add(q)
                priority = (
                    "Critical"
                    if q in self.critical
                    else "Injured" if q in self.injured else "Stable"
                )
                self.log(f"YOLO {self.camera.last[-1]:.0%} at {q} / {priority}")

    def obstruct(self, p):
        if p not in (self.free & self.known) - self.seen - {BASE} - set(
            b.pos for b in self.bots
        ):
            return
        self.blocks[p] = self.tick + 6
        self.log(f"Debris at {p}. Replanning.")

    def record(self):
        self.chart.append(
            (
                self.tick,
                100 * len(self.known) / len(CELLS),
                100 * len(self.saved) / max(1, len(self.seen)),
                min(b.power for b in self.bots) / 1.6,
            )
        )

    def step(self):
        if self.done:
            return
        self.tick += 1
        self.blocks = {p: t for p, t in self.blocks.items() if t > self.tick}
        if self.tick % 29 == 0:
            for b in self.bots:
                if b.path and b.path[0] not in self.seen | {BASE}:
                    self.obstruct(b.path[0])
                    break
        reserved = set()
        for i, b in enumerate(self.bots):
            b.path = []
            if (
                b.pos == BASE
                and (b.power < 100 or b.mode in ("Returning", "Charging"))
                and b.power < 160
            ):
                if b.mode != "Charging":
                    b.charges += 1
                    self.log(f"Unit {i+1} charging at base.")
                b.mode = "Charging"
                b.power = min(160, b.power + 20)
                continue
            available = (self.free & self.known) - self.blocks.keys()
            reach = flood(b.pos, available)
            home = flood(BASE, self.free & self.known)
            returning = b.mode == "Returning" or b.power <= home[b.pos] + 16
            if returning:
                goal = BASE
                b.mode = "Returning"
            else:
                choices = (self.seen - self.saved - reserved) & reach.keys()
                if choices:
                    goal = min(
                        choices,
                        key=lambda p: (
                            p not in self.critical,
                            p not in self.injured,
                            reach[p],
                            p,
                        ),
                    )
                    b.mode = (
                        "Critical"
                        if goal in self.critical
                        else "Injured" if goal in self.injured else "Assisting"
                    )
                else:
                    edges = [
                        p
                        for p in reach
                        if p not in reserved
                        and any(q not in self.known for q in ADJ[p])
                    ]
                    if not edges:
                        b.mode = "Waiting"
                        continue

                    def score(p):
                        crowd = sum(max(0, 9 - dist(p, q)) for q in reserved)
                        return (
                            reach[p]
                            + self.risk.get(p, 0)
                            + crowd
                            - 0.18 * len(SCAN[p] - self.known),
                            p,
                        )

                    goal = min(edges, key=score)
                    b.mode = "Scanning"
                reserved.add(goal)
            start = perf_counter()
            # Low-power units take a shortest known route home.
            path, n = route(
                b.pos, goal, available, self.risk, "BFS" if returning else self.method
            )
            self.ms += (perf_counter() - start) * 1000
            self.nodes += n
            if path:
                q = path[0]
                cost = 1 if returning else 1 + int(q in self.risk)
                if b.power < cost + home[q]:
                    continue
                b.trail = (b.trail + [b.pos])[-16:]
                b.pos = q
                b.path = path[1:]
                b.steps += 1
                b.used += cost
                b.power -= cost
                self.scan(q, i + 1)
            if b.pos in self.seen - self.saved:
                self.saved.add(b.pos)
                self.log(f"Unit {i+1} assisted victim at {b.pos}.")
        # Only use observations to decide when to stop. Temporary blocks
        # expire, so treat their previously mapped floor as still searchable.
        discovered = flood(BASE, self.known & self.free)
        frontier = any(v not in self.known for u in discovered for v in ADJ[u])
        if not frontier and not (self.seen - self.saved):
            self.done = True
            self.log(f"Search complete. {len(self.saved)} assisted.")
            for b in self.bots:
                b.mode = "Standby"
                b.path = []
        self.record()

    def metrics(self):
        return dict(
            scene=SCENES[self.scene],
            seed=self.seed,
            method=self.method,
            team=len(self.bots),
            ticks=self.tick,
            steps=sum(b.steps for b in self.bots),
            nodes=self.nodes,
            ms=round(self.ms, 2),
            energy=sum(b.used for b in self.bots),
            views=self.camera.shots,
            inferences=self.camera.forwards,
            found=len(self.seen),
            rescued=len(self.saved),
            coverage=round(self.chart[-1][1], 1),
            charges=sum(b.charges for b in self.bots),
        )


def compare(m):
    rows = []
    for method in METHODS:
        run = Mission(m.scene, m.seed, method, len(m.bots), m.count)
        while not run.done and run.tick < 3000:
            run.step()
        if not run.done:
            raise RuntimeError("Comparison exceeded 3000 ticks")
        rows.append(run.metrics())
    return rows
