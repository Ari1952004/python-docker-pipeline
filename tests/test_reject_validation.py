
from reject_validator import validate_record


def valid_record():
    return {
        "REQ_NO": "REQ001",
        "RAISED_ON": "2026-12-01 10:30:00",
        "COMPLETED_ON": "2026-12-02 11:00:00",
        "CATEGORY": "Road Maintenance",
        "SITE": "Chennai",
        "STATUS": "Completed",
        "SOURCE": "Mobile App"
    }


def test_missing_req_no():
    record = valid_record()
    record["REQ_NO"] = ""

    assert validate_record(record) == "MISSING_REQ_NO"


def test_invalid_raised_on():
    record = valid_record()
    record["RAISED_ON"] = "invalid-date"

    assert validate_record(record) == "INVALID_RAISED_ON"


def test_invalid_completed_on():
    record = valid_record()
    record["COMPLETED_ON"] = "invalid-date"

    assert validate_record(record) == "INVALID_COMPLETED_ON"


def test_completed_before_raised():
    record = valid_record()
    record["COMPLETED_ON"] = "2026-11-30 09:00:00"

    assert validate_record(record) == "COMPLETED_BEFORE_RAISED"


def test_blank_completed_on_is_accepted():
    record = valid_record()
    record["COMPLETED_ON"] = ""

    assert validate_record(record) is None


def test_valid_record_is_accepted():
    record = valid_record()

    assert validate_record(record) is None
