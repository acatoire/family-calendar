"""
Calendar class management
"""

import base64
import sys
from copy import copy
from datetime import date, datetime, timedelta
from time import sleep
from typing import Optional
from zoneinfo import ZoneInfo

from googleapiclient.errors import HttpError
from google.oauth2 import service_account

import gspread
from gcsa.google_calendar import GoogleCalendar
from gcsa.event import Event
from days_types.chu_nantes import chu_days_types
from workdays.workdays import WorkDays

try:
    from client_secret_local import keyfile_dict_local
    print("Local secrets found.")
except ModuleNotFoundError:
    print("No local secrets found.")

try:
    from client_secret_env import keyfile_dict_env  # facultative file, pylint: disable=import-error
    print("Found ENV secrets.")
except AttributeError:
    print("No ENV secrets found.")


MAX_OFF_DAYS = 30
CALENDAR_TIMEZONE = "Europe/Paris"


class Service:  # pylint: disable=too-many-instance-attributes
    def __init__(self,
                 year: str,
                 month: int,
                 user: str,
                 from_month: Optional[int] = None):
        """

        :param year:
        :param month: The month to read or 0 for the full year
        :param user: The user to read
        :param from_month: First month to replace for a yearly update
        """
        if from_month is not None and (month or not 1 <= from_month <= 12):
            raise ValueError("from_month must be 1 to 12 and requires a yearly update")
        self.use_local = False
        self.keyfile_dict = None

        self._calendar = None
        self._gspread_client = None

        self.looked_month = month
        self.from_month = from_month
        self.year = int(year)
        self.looked_user = user
        self.calendar_id = ''
        self.work_days = WorkDays(chu_days_types)
        self.event_list = []

        self.last_update = 'unknown'

        # Get config secrets (keyfile)
        try:
            # Priority to ENV secrets
            self.keyfile_dict = keyfile_dict_env
            print("Use ENV secrets.")
        except NameError:
            self.keyfile_dict = keyfile_dict_local
            print("Use Local secrets.")
            self.use_local = True

        secret_error_message = """ERROR: client_secret is not defined.
            - On local execution you need to create client_secret_local.py to store google auth secret.
            - On CI you need to replace secrets stored in client_secret_env.py"""

        # Get database content
        try:
            self._gspread_client = gspread.service_account_from_dict(self.keyfile_dict)

        except ValueError as exception:
            print(secret_error_message)
            print(exception)
            sys.exit()

        # TODO #4 spread sheet is user dependent
        # Get the database (spreadsheet)
        self.sheet_obj = self._gspread_client.open(f"CHU_{year}").worksheet(self.looked_user)

        # TODO #5 validate spreadsheet format/content
        self._search_calendar_id()
        self.init_event_list_from_database()

        # Connect to calendar
        try:
            self._calendar = GoogleCalendar(
                self.calendar_id,
                credentials=service_account.Credentials.from_service_account_info(self.keyfile_dict))

        except ValueError as exception:
            print(secret_error_message)
            print(exception)
            sys.exit()

    def need_update(self) -> bool:
        # Check update time
        self.last_update = self.sheet_obj.spreadsheet.get_lastUpdateTime()
        calendar_update = "not detected"  # TODO finish later #11 to manage last edition date
        print(f"Last database change: {self.last_update}")
        print(f"Last calendar update: {calendar_update}")

        return self.last_update != calendar_update

    def delete_events(self, year: int, month: int):
        print("Delete old events")
        # TODO #6 Delete only needed ones.
        start_month, end_month, end_year = calculate_dates(year, month)
        if self.from_month:
            start_month = self.from_month
        print(f"The app will delete events from 01/{start_month}/{year} to 01/{end_month}/{end_year}")
        print(f"In calendar: {self.calendar_id} for user: {self.looked_user}")

        event_list = self._calendar.get_events(time_min=datetime(year, start_month, 1),
                                               time_max=datetime(end_year, end_month, 1),
                                               timezone=CALENDAR_TIMEZONE if self.from_month else None)
        window_start = date(year, start_month, 1)
        window_end = date(end_year, end_month, 1)
        if self.from_month:
            # Check for conflicts before making the first change to the calendar.
            event_list = list(event_list)
            self._keep_previous_days_off(event_list, window_start)
        for event in event_list:
            event_start = self._event_date(event.start)
            if not window_start <= event_start < window_end:
                # Overlapping event starting in the previous period (e.g. night shift on 31/12): keep it
                continue
            if event.creator:
                if event.creator.email == self.keyfile_dict.get('client_email'):
                    try:
                        print(f"Delete : {event}")
                        self._calendar.delete_event(event)
                    except HttpError:
                        # Manage 403 error: Rate limit exceeded
                        print("Http error, wait before retry")
                        sleep(10)
                        print(f"Delete : {event}")
                        self._calendar.delete_event(event)

    def _event_date(self, start):
        if not isinstance(start, datetime):
            return start
        if self.from_month and start.tzinfo:
            start = start.astimezone(ZoneInfo(CALENDAR_TIMEZONE))
        return start.date()

    def _keep_previous_days_off(self, events, window_start):
        """Avoid recreating the tail of an OFF block that began before the update."""
        for event in events:
            if not event.creator or event.creator.email != self.keyfile_dict.get('client_email'):
                continue
            if (isinstance(event.start, datetime) or event.start >= window_start
                    or event.summary != "OFF" or event.end <= window_start):
                continue
            remaining = []
            for item in self.event_list:
                day = self._event_date(item.start)
                if day >= event.end:
                    remaining.append(item)
                elif not self.work_days.is_off(item):
                    raise ValueError(f"Shift on {day} overlaps a previous OFF block. Run a full-year update.")
            self.event_list = remaining

    def print_events(self):
        print("Event list")
        for event in self._calendar:
            # TODO count events
            # TODO use month
            print(event)

    def save_user_days(self):

        # Merge continues day off events
        i = 0
        while (i < len(self.event_list)) and (i < len(self.event_list) - 1):
            if self.work_days.is_off(self.event_list[i]) and self.work_days.is_off(self.event_list[i + 1]):
                self.event_list[i] = add_events(self.event_list[i], self.event_list.pop(i + 1))
            else:
                i += 1

        for event in self.event_list:
            # Add edition datetime to description
            event.description = f"{event.description}\n\nLast update: {datetime.now()}"
            if event:
                try:
                    print(f"{event.start} - {event.summary}")
                    self._calendar.add_event(event)
                except HttpError:
                    # Manage 403 error: Rate limit exceeded
                    print("Http error, wait before retry")
                    sleep(5)
                    print(f"{event.start} - {event.summary}")
                    self._calendar.add_event(event)

    def _search_calendar_id(self):
        """
        Initialize the calendar id from database
        :return:
        """
        print("Get calendars from database (spreadsheet)")

        sheet_dict = self.sheet_obj.get_all_records()

        for element in sheet_dict:
            if element.get('Type') == 'Calendar':
                # Get the calendar id
                self.calendar_id = str(element.get(self.looked_user) or "")
                # Clean return char from data
                self.calendar_id = self.calendar_id.replace("\r", "").replace("\n", "").strip()
                self.calendar_id = decode_calendar_id(self.calendar_id)
                if not self.calendar_id:
                    raise ValueError(
                        f"Calendar id is empty for user {self.looked_user} in the 'Calendar' row of the "
                        f"spreadsheet. Fill it in (e.g. for a new year's sheet).")
                return  # calendar found, done!

        # calendar not found, raise!
        raise FileNotFoundError(f"Calendar id not found for user {self.looked_user}")

    def init_event_list_from_database(self):
        """
        Initialize the event_list content from database
        :return:
        """
        print("Get events from database (spreadsheet)")
        sheet_dict = self.sheet_obj.get_all_records()

        for element in sheet_dict:

            if element.get("Date") != "":  # Event line has a non empty date column value.
                element_date = date.fromisoformat(element.get("Date").replace("/", "-"))

                if element_date.year != self.year:
                    print(f"WARNING: skip {element_date}, not in year {self.year} of the spreadsheet")
                    continue

                if self.from_month and element_date.month < self.from_month:
                    continue

                if self.looked_month:
                    # Update only month
                    if element_date.month == self.looked_month:
                        new_event = self.work_days.get_event(element_date, element.get(self.looked_user))
                        self.event_list.append(new_event)
                else:
                    # Update the whole year
                    new_event = self.work_days.get_event(element_date, element.get(self.looked_user))
                    self.event_list.append(new_event)

def decode_calendar_id(calendar_id: str) -> str:
    """
    Google share links (cid=...) give the calendar id base64 encoded.
    A real calendar id always contains '@', so decode only when it does not.
    """
    if not calendar_id or "@" in calendar_id:
        return calendar_id
    try:
        padded = calendar_id + "=" * (-len(calendar_id) % 4)
        decoded = base64.urlsafe_b64decode(padded).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return calendar_id
    return decoded if "@" in decoded else calendar_id


def calculate_dates(year: int, month: int):
    end_year = year
    if month:
        start_month = month
        if month == 12:
            end_month = 1
            end_year = year + 1
        else:
            end_month = month + 1
    else:
        start_month = 1
        end_month = 1
        end_year = year + 1
    return start_month, end_month, end_year


def add_events(event_1: Event, event_2: Event):

    work_days = WorkDays(chu_days_types)
    new_event = copy(event_1)

    if work_days.is_off(event_1) and work_days.is_off(event_2):

        if event_1.summary == "OFF":
            # Already a merged day
            new_event.description = f"{event_1.description}\n{event_2.start}-{event_2.description}"
        else:
            # First merge
            new_event.summary = "OFF"
            new_event.description = f"{event_1.start}-{event_1.description}\n{event_2.start}-{event_2.description}"
        new_event.start = event_1.start
        new_event.end = event_2.end + timedelta(days=1)
        # Keep only the last MAX_OFF_DAYS days of a long off zone
        earliest_start = new_event.end - timedelta(days=MAX_OFF_DAYS)
        new_event.start = max(new_event.start, earliest_start)
        new_event.color_id = event_1.color_id

        return new_event

    raise NotImplementedError("You can't add days that are not day off together.")
