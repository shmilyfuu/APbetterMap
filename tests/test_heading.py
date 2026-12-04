import unittest

from bsm.heading import HeadingTracker, angle_delta


class HeadingTrackerTests(unittest.TestCase):
    def setUp(self):
        self.heading = HeadingTracker()

    def test_intermittent_missing_frames_keep_arrow(self):
        for i, measured in enumerate([90, None, 91, None, 89, None]):
            self.assertEqual(self.heading.update(measured, i / 15, "map"), 90)

    def test_timeout_and_recovery(self):
        self.assertEqual(self.heading.update(90, 0, "map"), 90)
        self.assertEqual(self.heading.update(None, 1.9, "map"), 90)
        self.assertIsNone(self.heading.update(None, 2.1, "map"))
        self.assertEqual(self.heading.update(180, 2.2, "map"), 180)

    def test_single_reversal_is_rejected_and_real_turn_is_accepted(self):
        self.heading.update(10, 0, "map")
        self.assertEqual(self.heading.update(190, .07, "map"), 10)
        self.assertEqual(self.heading.update(11, .14, "map"), 10)
        self.assertEqual(self.heading.update(185, .21, "map"), 10)
        self.assertEqual(self.heading.update(190, .28, "map"), 190)

    def test_angle_wraparound(self):
        self.heading.update(350, 0, "map")
        result = self.heading.update(10, .065, "map")
        self.assertLess(abs(angle_delta(result, 0)), 10)

    def test_location_context_reset(self):
        self.heading.update(45, 0, "map")
        self.assertIsNone(self.heading.update(None, .1, "other"))
        self.heading.update(30, .2, "other")
        self.assertIsNone(self.heading.update(None, .3, None))
        self.assertIsNone(self.heading.update(None, .4, "other"))


if __name__ == "__main__":
    unittest.main()
