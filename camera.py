"""Virtual point-and-scan camera. The map renderer owns texture assignment.
The planner receives only person detections and simulated triage metadata.
"""

from functools import lru_cache
import random
import threading
import cv2 as cv
import numpy as np
from vision import Detector, ROOT, annotated


@lru_cache(maxsize=9)
def frame(tile):
    atlas = atlas_image()
    r, c = divmod(tile, 3)
    h, w = atlas.shape[:2]
    return atlas[
        r * h // 3 + 3 : (r + 1) * h // 3 - 3, c * w // 3 + 3 : (c + 1) * w // 3 - 3
    ].copy()


@lru_cache(maxsize=1)
def atlas_image():
    return cv.imdecode(
        np.fromfile(ROOT / "assets" / "scenes.png", dtype=np.uint8), cv.IMREAD_COLOR
    )


def render_world(floor, targets, seed):
    rng = random.Random(seed + 83)
    return {
        p: rng.randrange(6) if p in targets else rng.randrange(6, 9)
        for p in sorted(floor)
    }


_local = threading.local()


def predict(tile):
    if not hasattr(_local, "net"):
        _local.net = Detector()
    return _local.net.detect(frame(tile), 0.4)


class Camera:
    def __init__(self, world):
        self.world = world
        self.cache = {}
        self.shots = 0
        self.forwards = 0
        self.reuse = True
        self.last = None
        self.latest_hit = None
        self.audit = []

    def capture(self, cell, unit, tick):
        tile = self.world[cell]
        fresh = not self.reuse or tile not in self.cache
        if fresh:
            self.cache[tile] = predict(tile)
            self.forwards += 1
        hits = self.cache[tile]
        self.shots += 1
        self.last = (
            cell,
            unit,
            tick,
            tile,
            len(hits),
            max((box[-1] for box in hits), default=0),
        )
        self.audit.append((*self.last, fresh))
        if hits:
            self.latest_hit = self.last
        return bool(hits)

    def display(self, shot):
        tile = shot[3]
        hits = self.cache[tile]
        return annotated(frame(tile), hits, range(1, len(hits) + 1))
