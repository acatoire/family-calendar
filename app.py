
"""
Family calendar app

Help from:
https://www.twilio.com/blog/2017/02/an-easy-way-to-read-and-write-to-a-google-spreadsheet-in-python.html
https://stackoverflow.com/a/64509140/14219576
https://github.com/kuzmoyev/google-calendar-simple-api
"""

from datetime import datetime
from sys import argv
from zoneinfo import ZoneInfo
from calendar_service.calendar_service import CALENDAR_TIMEZONE, Service

# TODO #2 use logging


def wait_before_continue(active: bool):
    if active:
        input("Continue?")


def main():

    year = None
    month = None
    user = None
    # config from parameters
    try:
        year = int(argv[1])
        month = int(argv[2])
        user = argv[3]
    except IndexError:
        # Parameters are optionals
        pass

    # Load default values
    if (year or month or user) is None:
        print("Use default time config")
        year = datetime.now().year
        # month = datetime.now().month
        month = 1
        user = 'Aurore'  # Supported values are ['Aurélie', 'Axel', 'Aurore']

    from_month = None
    if argv[4:] or "--from-current-month" in argv:
        if argv[4:] != ["--from-current-month"] or month != 0:
            raise ValueError("Usage: python app.py YEAR 0 USER --from-current-month")
        today = datetime.now(ZoneInfo(CALENDAR_TIMEZONE))
        if year < today.year:
            print(f"No months left to update in {year}")
            return
        from_month = today.month if year == today.year else 1

    sheet_name = f"{year}"

    print(f"Work on {user} calendar with year {year} and month {month}")
    calendar_service = Service(sheet_name,
                               month,
                               user, from_month=from_month)

    if calendar_service.need_update():

        wait_before_continue(calendar_service.use_local)
        calendar_service.delete_events(year, month)

        wait_before_continue(calendar_service.use_local)
        calendar_service.save_user_days()

        wait_before_continue(calendar_service.use_local)
        calendar_service.print_events()

    else:
        print(f"No need to update since {calendar_service.last_update}")


if __name__ == '__main__':
    main()
