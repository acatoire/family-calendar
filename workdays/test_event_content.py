"""
Test date usage
"""

import unittest
from datetime import time

from .workdays import WorkDay


class TestEventUsage(unittest.TestCase):
    """
    This class tests the creatiuon of events in the WorkDay class.
    """
    def test_event_creation(self):
        """
        This method tests the creation of an event in the WorkDay class.
        It checks if the start time, end time, comment, off status, and color of the event are correctly set.
        """

        test_day = WorkDay(start=time(1),
                           end=time(10),
                           comment="comment content",
                           is_off=False,
                           color=1)

        self.assertEqual(time(1), test_day.start)
        self.assertEqual(time(10), test_day.end)
        self.assertEqual("comment content", test_day.comment)
        self.assertEqual(False, test_day.is_off)
        self.assertEqual(1, test_day.color)

    def test_default_color(self):
        """Omitting the color inherits the calendar color."""
        self.assertIsNone(WorkDay(None, None, "day off").color)
        self.assertIsNone(WorkDay(None, None, "day off", color=None).color)

    def test_valid_event_colors(self):
        """Keep each supported event color ID as an integer."""
        for color in range(1, 12):
            with self.subTest(color=color):
                day = WorkDay(None, None, "day off", color=color)
                self.assertEqual(color, day.color)
                self.assertIsInstance(day.color, int)

    def test_invalid_event_colors(self):
        """Reject out-of-range IDs and non-integers, including booleans."""
        for color in (-1, 0, 12, "1", 1.0, 1.5, True, False):
            with self.subTest(color=color):
                with self.assertRaisesRegex(ValueError, "color"):
                    WorkDay(None, None, "day off", color=color)


if __name__ == '__main__':
    unittest.main()
