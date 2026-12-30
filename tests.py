import unittest
from engine import Mission, route, BASE, METHODS, compare, dist


class Checks(unittest.TestCase):
    def test_no_coordinate_fallback(self):
        from unittest.mock import patch

        with patch("camera.predict", return_value=[]):
            m = Mission(count=12)
            for _ in range(1500):
                m.step()
                if m.done:
                    break
            self.assertTrue(m.done and m.free <= m.known)
            self.assertEqual(m.camera.shots, len(m.free))
            self.assertFalse(m.seen or m.saved)

    def test_tracking(self):
        from vision import Tracker

        tracker = Tracker()
        self.assertEqual(tracker.update([(10, 10, 40, 70, 0.9)], 1), [1])
        self.assertEqual(
            tracker.update([(12, 10, 42, 70, 0.9), (85, 0, 100, 80, 0.8)], 2), [1, 2]
        )

    def test_cost(self):
        free = {(x, y) for x in range(3) for y in range(2)}
        for method in METHODS:
            path, n = route((0, 0), (2, 0), free, {(1, 0): 6}, method)
            self.assertEqual(len(path), 2 if method == "BFS" else 4)
            self.assertTrue(n > 0)

    def test_charging(self):
        m = Mission()
        m.bots[0].power = 12
        m.step()
        self.assertEqual(m.bots[0].mode, "Charging")

    def test_full_sweep(self):
        for count in [1, 30]:
            m = Mission(count=count)
            self.assertEqual(len(m.victims), count)
            self.assertEqual(len(m.seen), 0)
            continued = False
            for _ in range(1800):
                m.step()
                if m.saved == m.victims and not m.done:
                    continued = True
                if m.done:
                    break
            self.assertTrue(m.done)
            self.assertTrue(m.free <= m.known)
            self.assertEqual(m.saved, m.victims)
            if count == 1:
                self.assertTrue(continued)

    def test_detector(self):
        import numpy as np
        from vision import Detector

        self.assertEqual(Detector().detect(np.zeros((480, 640, 3), dtype=np.uint8)), [])

    def test_scenarios(self):
        for s in range(5):
            for team in (1, 2):
                for method in METHODS:
                    m = Mission(s, 2027, method, team)
                    while not m.done:
                        self.assertLess(m.tick, 2000)
                        previous = [b.pos for b in m.bots]
                        m.step()
                        for p, b in zip(previous, m.bots):
                            self.assertIn(b.pos, m.free)
                            self.assertNotIn(b.pos, m.blocks)
                            self.assertLessEqual(dist(p, b.pos), 1)
                            self.assertTrue(0 <= b.power <= 160)
                    self.assertEqual(m.saved, m.victims)
                    self.assertFalse(m.free - m.known)


if __name__ == "__main__":
    unittest.main()
