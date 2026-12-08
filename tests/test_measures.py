
import pandas as pd
import pytest

from measures import (
    request_volume,
    median_time_to_close,
    p90_time_to_close,
    open_backlog,
    share_closed_within_allowed_time
)


@pytest.fixture
def sample_requests():

    return pd.DataFrame({
        "REQ_NO": ["R1", "R2", "R3", "R4"],
        "SITE": [
            "ARAVALI HEIGHTS",
            "ARAVALI HEIGHTS",
            "THE GROVE",
            "PALM COURT"
        ],
        "PRIORITY": ["P1", "P2", "P3", "P1"],
        "RAISED_ON": pd.to_datetime([
            "2025-11-01 08:00",
            "2025-11-01 08:00",
            "2025-11-01 08:00",
            "2025-11-01 08:00"
        ]),
        "COMPLETED_ON": pd.to_datetime([
            "2025-11-01 09:00",
            "2025-11-01 16:00",
            "2025-11-03 08:00",
            None
        ])
    })


def test_request_volume(sample_requests):

    assert request_volume(sample_requests) == 4


def test_median_time_to_close(sample_requests):

    # Closure times: 1, 8, 48 hours
    assert median_time_to_close(sample_requests) == 8.0


def test_p90_time_to_close(sample_requests):

    # 90th percentile of [1, 8, 48] = 40 hours
    assert p90_time_to_close(sample_requests) == 40.0


def test_open_backlog(sample_requests):

    assert open_backlog(sample_requests) == 1


def test_share_closed_within_allowed_time(sample_requests):

    targets = pd.DataFrame({
        "SITE": [
            "ARAVALI HEIGHTS",
            "THE GROVE",
            "PALM COURT"
        ],
        "P1_HRS": [2, 4, 2],
        "P2_HRS": [8, 24, 12],
        "P3_HRS": [48, 96, 72],
        "HOURS_BASIS": [
            "CLOCK",
            "CLOCK",
            "WORKING"
        ]
    })

    # Eligible CLOCK requests:
    # R1: 1 hour <= 2 hours (Pass)
    # R2: 8 hours <= 8 hours (Pass)
    # R3: 48 hours <= 96 hours (Pass)
    # R4: Pending (Excluded)
    #
    # Expected SLA compliance = 3/3 * 100 = 100%

    result = share_closed_within_allowed_time(
        sample_requests,
        targets
    )

    assert result == 100.0


def test_empty_dataframe():

    empty_df = pd.DataFrame({
        "RAISED_ON": pd.to_datetime([]),
        "COMPLETED_ON": pd.to_datetime([])
    })

    assert request_volume(empty_df) == 0
    assert median_time_to_close(empty_df) == 0.0
    assert p90_time_to_close(empty_df) == 0.0
    assert open_backlog(empty_df) == 0
