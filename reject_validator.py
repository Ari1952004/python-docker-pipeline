from datetime import datetime
import math


DATE_FORMATS = [
    "%d-%m-%Y %H:%M",
    "%d-%m-%y %H:%M",
    "%d/%m/%y %I:%M %p",
    "%d/%m/%y %H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
]


def is_missing(value):
    """Identify None, NaN and blank values."""

    if value is None:
        return True

    try:
        if math.isnan(value):
            return True
    except (TypeError, ValueError):
        pass

    return str(value).strip() == ""


def parse_date(value):
    """Parse supported CivicPulse date formats."""

    if is_missing(value):
        return None

    date_text = str(value).strip()

    try:
        return datetime.fromisoformat(date_text)
    except ValueError:
        pass

    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(date_text, date_format)
        except ValueError:
            continue

    return None


def validate_record(record):
    """
    Validate one request record.
    Returns a reason code if rejected, otherwise None.
    """

    req_no = record.get("REQ_NO")

    if is_missing(req_no):
        return "MISSING_REQ_NO"

    raised_date = parse_date(record.get("RAISED_ON"))

    if raised_date is None:
        return "INVALID_RAISED_ON"

    completed_on = record.get("COMPLETED_ON")

    # Blank or NaN completion date is valid for open requests.
    if is_missing(completed_on):
        return None

    completed_date = parse_date(completed_on)

    if completed_date is None:
        return "INVALID_COMPLETED_ON"

    if completed_date < raised_date:
        return "COMPLETED_BEFORE_RAISED"

    return None
