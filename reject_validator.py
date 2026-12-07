
from datetime import datetime


def validate_record(record):
    """
    Validate one request record.
    Returns a reason code if rejected, otherwise None.
    """

    req_no = str(record.get("REQ_NO") or "").strip()

    if not req_no:
        return "MISSING_REQ_NO"

    raised_on = record.get("RAISED_ON")

    try:
        raised_date = datetime.fromisoformat(str(raised_on).strip())
    except (ValueError, TypeError):
        return "INVALID_RAISED_ON"

    completed_on = str(record.get("COMPLETED_ON") or "").strip()

    # Blank completion date is allowed for open requests.
    if not completed_on:
        return None

    try:
        completed_date = datetime.fromisoformat(completed_on)
    except (ValueError, TypeError):
        return "INVALID_COMPLETED_ON"

    if completed_date < raised_date:
        return "COMPLETED_BEFORE_RAISED"

    return None
