"""Exercise the command with a fixed clock and in-memory calendar and sheet."""
import unittest
from datetime import date, datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import app
from calendar_service import calendar_service


class TestRemainingMonths(unittest.TestCase):
    def setUp(self):
        self.calendar = MagicMock()
        sheet = MagicMock()
        self.rows = [
            {"Type": "Calendar", "Date": "", "Test": "example@example.invalid"},
            {"Date": "2026-05-31", "Test": "N"},
            {"Date": "2026-06-01", "Test": "CA"},
            {"Date": "2026-12-31", "Test": "N"},
        ]
        self.owner = SimpleNamespace(email="test@example.invalid")
        sheet.get_all_records.return_value = self.rows
        self.enterContext(patch.object(calendar_service, "keyfile_dict_env",
                                       {"client_email": "test@example.invalid"}, create=True))
        sheets = self.enterContext(patch.object(calendar_service.gspread, "service_account_from_dict"))
        sheets.return_value.open.return_value.worksheet.return_value = sheet
        self.enterContext(patch.object(calendar_service.service_account, "Credentials"))
        self.enterContext(patch.object(calendar_service, "GoogleCalendar", return_value=self.calendar))
        clock = self.enterContext(patch.object(app, "datetime"))
        clock.now.return_value = datetime(2026, 6, 14)

    def run_update(self, year="2026"):
        with patch.object(app, "argv", ["app.py", year, "0", "Test", "--from-current-month"]):
            app.main()

    def test_only_replaces_events_starting_this_month_or_later(self):
        night = SimpleNamespace(start=datetime(2026, 5, 31, 21), creator=self.owner)
        # Paris midnight is still the previous day in UTC at both boundaries.
        current = SimpleNamespace(start=datetime(2026, 5, 31, 22, tzinfo=timezone.utc), creator=self.owner)
        next_year = SimpleNamespace(start=datetime(2026, 12, 31, 23, tzinfo=timezone.utc), creator=self.owner)
        other = SimpleNamespace(start=date(2026, 6, 1), creator=SimpleNamespace(email="other@example.invalid"))
        self.calendar.get_events.return_value = iter([night, current, next_year, other])
        self.run_update()

        bounds = self.calendar.get_events.call_args.kwargs
        self.assertEqual(datetime(2026, 6, 1), bounds["time_min"])
        self.assertEqual(datetime(2027, 1, 1), bounds["time_max"])
        self.assertEqual("Europe/Paris", bounds["timezone"])
        self.calendar.delete_event.assert_called_once_with(current)
        added = [call.args[0].start for call in self.calendar.add_event.call_args_list]
        self.assertEqual([date(2026, 6, 1), datetime(2026, 12, 31, 21)], added)

    def test_does_not_recreate_days_already_covered_by_a_previous_off_block(self):
        block = SimpleNamespace(start=date(2026, 5, 31), end=date(2026, 6, 2), summary="OFF", creator=self.owner)
        self.calendar.get_events.return_value = [block]
        self.run_update()
        self.calendar.delete_event.assert_not_called()
        self.calendar.add_event.assert_called_once()
        self.assertEqual(datetime(2026, 12, 31, 21), self.calendar.add_event.call_args.args[0].start)

    def test_conflicting_shift_stops_before_any_changes(self):
        current = SimpleNamespace(start=date(2026, 6, 4), creator=self.owner)
        block = SimpleNamespace(start=date(2026, 5, 31), end=date(2026, 6, 2), summary="OFF", creator=self.owner)
        self.calendar.get_events.return_value = iter([current, block])
        self.rows[2]["Test"] = "N"
        with self.assertRaisesRegex(ValueError, "OFF"):
            self.run_update()
        self.calendar.delete_event.assert_not_called()
        self.calendar.add_event.assert_not_called()

    def test_past_year_is_untouched(self):
        self.run_update("2025")
        self.calendar.get_events.assert_not_called()
        self.calendar.add_event.assert_not_called()
