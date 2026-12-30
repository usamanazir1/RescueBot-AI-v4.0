"""CPU person detection with the original YOLOX-Tiny ONNX release."""

from pathlib import Path
import threading
import time
import numpy as np

MODEL = Path(__file__).resolve().parent / "models" / "yolox_tiny.onnx"


class Detector:
    size = 416

    def __init__(self):
        import cv2

        self.cv = cv2
        self.net = cv2.dnn.readNetFromONNX(str(MODEL))
        grids = []
        for stride in (8, 16, 32):
            n = self.size // stride
            y, x = np.mgrid[:n, :n]
            grids.append(
                np.stack([x, y, np.full_like(x, stride)], axis=-1).reshape(-1, 3)
            )
        self.grid = np.concatenate(grids).astype(np.float32)

    def detect(self, frame, threshold=0.4):
        cv = self.cv
        h, w = frame.shape[:2]
        r = self.size / max(h, w)
        # Official non-legacy model uses BGR pixels and top-left alignment.
        inp = np.full((self.size, self.size, 3), 114, np.uint8)
        resized = cv.resize(frame, (max(1, int(w * r)), max(1, int(h * r))))
        inp[: resized.shape[0], : resized.shape[1]] = resized
        self.net.setInput(cv.dnn.blobFromImage(inp))
        out = self.net.forward()[0]
        # COCO index zero = person. Filter before decoding the box coordinates.
        scores = out[:, 4] * out[:, 5]
        mask = (scores >= threshold) & (out[:, 5] >= out[:, 6:].max(axis=1))
        if not mask.any():
            return []
        raw, grid, scores = out[mask], self.grid[mask], scores[mask]
        center = (raw[:, :2] + grid[:, :2]) * grid[:, 2:] / r
        wh = np.exp(raw[:, 2:4]) * grid[:, 2:] / r
        boxes = np.column_stack([center - wh / 2, wh]).round().astype(int)
        keep = cv.dnn.NMSBoxes(boxes.tolist(), scores.tolist(), threshold, 0.45)
        people = []
        for i in np.asarray(keep, dtype=int).reshape(-1):
            x, y, bw, bh = map(int, boxes[i])
            x1, y1, x2, y2 = (
                max(x, 0),
                max(y, 0),
                min(w - 1, x + bw),
                min(h - 1, y + bh),
            )
            if x2 > x1 and y2 > y1:
                people.append((x1, y1, x2, y2, float(scores[i])))
        return people


import cv2 as cv
import csv
from datetime import datetime
from functools import lru_cache

cv.setNumThreads(3)
ROOT = MODEL.parents[1]
OUTPUT = ROOT / "output" / "media"


def folder():
    p = OUTPUT / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    p.mkdir(parents=True)
    return p


def save_jpg(path, frame):
    ok, buf = cv.imencode(".jpg", frame, [cv.IMWRITE_JPEG_QUALITY, 95])
    if not ok:
        raise IOError("Image encoding failed")
    buf.tofile(str(path))


def annotated(raw, hits, ids):
    frame = raw.copy()
    size = max(0.42, min(1.6, frame.shape[1] / 1250))
    thick = max(1, round(size * 3))
    for (x, y, x2, y2, score), idx in zip(hits, ids):
        c = (183, 235, 72)
        label = f"#{idx}  {score:.0%}"
        cv.rectangle(frame, (x, y), (x2, y2), c, thick)
        w, h = cv.getTextSize(label, cv.FONT_HERSHEY_SIMPLEX, size, thick)[0]
        cy = max(y, h + 10)
        cv.rectangle(frame, (x, cy - h - 10), (x + w + 10, cy), c, -1)
        cv.putText(
            frame,
            label,
            (x + 4, cy - 6),
            cv.FONT_HERSHEY_SIMPLEX,
            size,
            (30, 23, 8),
            max(1, thick - 1),
            cv.LINE_AA,
        )
    return frame


def iou(a, b):
    x, y, X, Y = a[:4]
    l, t, r, d = b[:4]
    common = max(0, min(X, r) - max(x, l)) * max(0, min(Y, d) - max(y, t))
    return common / max(1, (X - x) * (Y - y) + (r - l) * (d - t) - common)


class Tracker:
    """Greedy one-to-one overlap tracking, with a short occlusion buffer."""

    def __init__(self):
        self.active = {}
        self.total = 0

    def update(self, hits, k):
        self.active = {i: (b, n) for i, (b, n) in self.active.items() if k - n <= 10}
        pairs = sorted(
            (
                (iou(b, h), i, j)
                for i, (b, n) in self.active.items()
                for j, h in enumerate(hits)
            ),
            reverse=True,
        )
        used = set()
        ids = [0] * len(hits)
        for overlap, i, j in pairs:
            if overlap < 0.27:
                break
            if i not in used and not ids[j]:
                ids[j] = i
                used.add(i)
        for j, h in enumerate(hits):
            if not ids[j]:
                self.total += 1
                ids[j] = self.total
            self.active[ids[j]] = (h, k)
        return ids


class Feed:
    def __init__(self):
        self.thread = None
        self.stop = threading.Event()
        self.status = "Select a source"
        self.threshold = 0.4
        self.paused = False
        self.source = ""
        self.frame = None
        self.photo = None
        self.dest = None
        self.export = False
        self.camera = False
        self.path = None

    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def close(self):
        self.stop.set()
        self.paused = False
        self.frame = self.photo = None
        self.status = "Stopped"

    def start(self, source, single=False, export=False):
        if self.busy():
            return
        self.stop = threading.Event()
        self.paused = False
        self.frame = self.photo = self.dest = None
        self.path = source
        self.camera = isinstance(source, int)
        self.export = export and not self.camera and not single
        self.source = "Camera " + str(source) if self.camera else Path(source).name
        self.status = "Opening source..."
        self.thread = threading.Thread(
            target=self._read, args=(source, single), daemon=self.camera
        )
        self.thread.start()

    def save_photo(self):
        if self.photo is None:
            return
        raw, hits, view = self.photo
        dest = folder()
        save_jpg(dest / "annotated.jpg", view)
        with (dest / "detections.csv").open("w", newline="") as file:
            out = csv.writer(file)
            out.writerow(["person", "left", "top", "right", "bottom", "confidence"])
            for k, (x, y, r, b, score) in enumerate(hits, 1):
                save_jpg(dest / f"person-{k:02d}.jpg", raw[y : b + 1, x : r + 1])
                out.writerow([k, x, y, r, b, score])
        self.dest = dest
        self.status = "Image results saved"

    def _read(self, source, single):
        cap = writer = table = None
        try:
            net = Detector()
            if single:
                raw = cv.imdecode(np.fromfile(source, dtype=np.uint8), cv.IMREAD_COLOR)
                if raw is None:
                    raise ValueError("Image unreadable")
                fps = 1
            else:
                cap = cv.VideoCapture(source)
                if not cap.isOpened():
                    raise ValueError("Source unavailable")
                fps = cap.get(cv.CAP_PROP_FPS)
                if not 1 <= fps <= 240:
                    fps = 25
            tracker = Tracker()
            n = peak = 0
            while not self.stop.is_set():
                if self.paused:
                    self.stop.wait(0.04)
                    continue
                start = time.perf_counter()
                if cap is not None:
                    ok, raw = cap.read()
                    if not ok:
                        self.status = (
                            ("Export complete" if self.export else "Video ended")
                            if n and not self.camera
                            else "Cannot read source"
                        )
                        break
                hits = net.detect(raw, self.threshold)
                n += 1
                ids = tracker.update(hits, n)
                peak = max(peak, len(hits))
                view = annotated(raw, hits, ids)
                h, w = view.shape[:2]
                if self.export:
                    if writer is None:
                        self.dest = folder()
                        writer = cv.VideoWriter(
                            str(self.dest / "tracked.mp4"),
                            cv.VideoWriter_fourcc(*"mp4v"),
                            fps,
                            (w - w % 2, h - h % 2),
                        )
                        if not writer.isOpened():
                            raise IOError("MP4 writer unavailable")
                        table = (self.dest / "tracks.csv").open("w", newline="")
                        log = csv.writer(table)
                        log.writerow(
                            [
                                "frame",
                                "seconds",
                                "current_count",
                                "track_id",
                                "x1",
                                "y1",
                                "x2",
                                "y2",
                                "confidence",
                            ]
                        )
                    writer.write(view[: h - h % 2, : w - w % 2])
                    for idx, box in zip(ids, hits):
                        log.writerow([n, round((n - 1) / fps, 3), len(hits), idx, *box])
                    if not hits:
                        log.writerow(
                            [n, round((n - 1) / fps, 3), 0, "", "", "", "", "", ""]
                        )
                scale = min(826 / w, 510 / h)
                rgb = cv.cvtColor(
                    cv.resize(view, (max(1, int(w * scale)), max(1, int(h * scale)))),
                    cv.COLOR_BGR2RGB,
                )
                if self.stop.is_set():
                    break
                self.frame = (
                    rgb,
                    len(hits),
                    n,
                    tracker.total,
                    peak,
                    max([h[-1] for h in hits], default=0),
                )
                if single:
                    self.photo = (raw, hits, view)
                    self.status = "Photo analyzed"
                    break
                self.status = "Saving video..." if self.export else "Running"
                if not self.camera:
                    self.stop.wait(max(0, 1 / fps - time.perf_counter() + start))
        except Exception as exc:
            self.status = "Source or export error"
            print("Vision:", exc)
        finally:
            if cap is not None:
                cap.release()
            if writer is not None:
                writer.release()
            if table is not None:
                table.close()
            if self.stop.is_set():
                self.frame = self.photo = None
                self.status = "Partial file saved" if self.dest else "Stopped"
