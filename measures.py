
import pandas as pd


# ==================================================
# 1. EXISTING DASHBOARD ANALYTICS
# ==================================================

def calculate_kpis(df):
    total_requests = len(df)
    completed_requests = int(df["COMPLETED_ON"].notna().sum())
    pending_requests = total_requests - completed_requests

    completion_rate = (
        completed_requests / total_requests * 100
        if total_requests else 0.0
    )

    return {
        "total_requests": total_requests,
        "completed_requests": completed_requests,
        "pending_requests": pending_requests,
        "completion_rate": completion_rate
    }


def monthly_request_trend(df):
    valid = df.dropna(subset=["RAISED_ON"])

    result = (
        valid.groupby(valid["RAISED_ON"].dt.to_period("M"))
        .size()
        .reset_index(name="Requests")
    )

    result.columns = ["Month", "Requests"]
    result["Month"] = result["Month"].astype(str)

    return result


def monthly_completion_status(df):
    monthly_df = df.dropna(subset=["RAISED_ON"]).copy()

    monthly_df["Month"] = (
        monthly_df["RAISED_ON"].dt.to_period("M").astype(str)
    )

    monthly_df["Completion Status"] = (
        monthly_df["COMPLETED_ON"]
        .notna()
        .map({True: "Completed", False: "Pending"})
    )

    return (
        monthly_df.groupby(["Month", "Completion Status"])
        .size()
        .reset_index(name="Requests")
    )


def site_performance(df):
    site_data = df.copy()

    site_data["SITE"] = (
        site_data["SITE"]
        .fillna("")
        .astype(str)
        .str.strip()
        .replace("", "Unallocated")
    )

    site_ranking = (
        site_data["SITE"]
        .value_counts()
        .rename_axis("Site")
        .reset_index(name="Total Requests")
    )

    site_ranking.insert(
        0, "Rank", range(1, len(site_ranking) + 1)
    )

    return site_ranking


def category_analysis(df):
    return (
        df["CATEGORY"]
        .fillna("Unspecified")
        .value_counts()
        .rename_axis("Category")
        .reset_index(name="Total Requests")
    )


def status_analysis(df):
    return (
        df["STATUS"]
        .fillna("Unspecified")
        .value_counts()
        .rename_axis("Status")
        .reset_index(name="Total Requests")
    )


def priority_analysis(df):
    return (
        df["PRIORITY"]
        .fillna("Unspecified")
        .replace(r"^\s*$", "Unspecified", regex=True)
        .value_counts()
        .rename_axis("Priority")
        .reset_index(name="Total Requests")
    )


# ==================================================
# 2. FIVE REQUIRED SERVICE MEASURES
# ==================================================

# 1. TOTAL REQUEST VOLUME

def request_volume(df):
    """Return total unique service requests."""

    if df.empty:
        return 0

    if "REQ_NO" not in df.columns:
        raise ValueError("REQ_NO column is missing.")

    return int(df["REQ_NO"].nunique())


# 2. MEDIAN TIME TO CLOSE

def median_time_to_close(df):
    """Return median valid closure time in hours."""

    if df.empty:
        return 0.0

    completed = df.dropna(
        subset=["RAISED_ON", "COMPLETED_ON"]
    )

    close_hours = (
        completed["COMPLETED_ON"] - completed["RAISED_ON"]
    ).dt.total_seconds() / 3600

    close_hours = close_hours[close_hours >= 0]

    if close_hours.empty:
        return 0.0

    return float(close_hours.median())


# 3. 90TH PERCENTILE TIME TO CLOSE

def p90_time_to_close(df):
    """Return 90th percentile valid closure time in hours."""

    if df.empty:
        return 0.0

    completed = df.dropna(
        subset=["RAISED_ON", "COMPLETED_ON"]
    )

    close_hours = (
        completed["COMPLETED_ON"] - completed["RAISED_ON"]
    ).dt.total_seconds() / 3600

    close_hours = close_hours[close_hours >= 0]

    if close_hours.empty:
        return 0.0

    return float(close_hours.quantile(0.90))


# 4. OPEN BACKLOG

def open_backlog(df):
    """Return number of requests still open."""

    if df.empty:
        return 0

    return int(df["COMPLETED_ON"].isna().sum())


# 5. SHARE CLOSED WITHIN ALLOWED TIME

def share_closed_within_allowed_time(df, site_targets):
    """
    Calculate percentage of eligible completed requests
    closed within their site-specific SLA.

    CLOCK-based records are calculated.
    WORKING-based records are excluded until an approved
    working-hours calendar is available.

    Only P1, P2 and P3 priorities are supported.
    Unsupported priorities are not assigned assumed SLA values.
    """

    required_request_columns = [
        "SITE",
        "PRIORITY",
        "RAISED_ON",
        "COMPLETED_ON"
    ]

    required_target_columns = [
        "SITE",
        "P1_HRS",
        "P2_HRS",
        "P3_HRS",
        "HOURS_BASIS"
    ]

    for column in required_request_columns:
        if column not in df.columns:
            raise ValueError(
                f"Request data is missing column: {column}"
            )

    for column in required_target_columns:
        if column not in site_targets.columns:
            raise ValueError(
                f"Site targets are missing column: {column}"
            )

    if df.empty:
        return 0.0

    # Keep completed requests with valid timestamps
    completed = df.dropna(
        subset=["RAISED_ON", "COMPLETED_ON"]
    ).copy()

    if completed.empty:
        return 0.0

    # Standardize request fields
    completed["SITE"] = (
        completed["SITE"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
    )

    completed["PRIORITY"] = (
        completed["PRIORITY"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
    )

    # Standardize site targets
    targets = site_targets.copy()

    targets["SITE"] = (
        targets["SITE"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
    )

    targets["HOURS_BASIS"] = (
        targets["HOURS_BASIS"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.upper()
    )

    # Match requests with site-specific SLA targets
    merged = completed.merge(
        targets,
        on="SITE",
        how="inner",
        validate="many_to_one"
    )

    if merged.empty:
        return 0.0

    # Exclude WORKING-based SLA records
    merged = merged[
        merged["HOURS_BASIS"] == "CLOCK"
    ].copy()

    if merged.empty:
        return 0.0

    # Map supported priorities to SLA columns
    priority_columns = {
        "P1": "P1_HRS",
        "P2": "P2_HRS",
        "P3": "P3_HRS"
    }

    merged["ALLOWED_HOURS"] = pd.NA

    for priority, target_column in priority_columns.items():
        mask = merged["PRIORITY"] == priority

        merged.loc[mask, "ALLOWED_HOURS"] = pd.to_numeric(
            merged.loc[mask, target_column],
            errors="coerce"
        )

    merged["ALLOWED_HOURS"] = pd.to_numeric(
        merged["ALLOWED_HOURS"],
        errors="coerce"
    )

    # Exclude unsupported priorities and invalid SLA values
    merged = merged.dropna(
        subset=["ALLOWED_HOURS"]
    )

    merged = merged[
        merged["ALLOWED_HOURS"] > 0
    ].copy()

    if merged.empty:
        return 0.0

    # Calculate closure duration in hours
    merged["CLOSE_HOURS"] = (
        merged["COMPLETED_ON"] - merged["RAISED_ON"]
    ).dt.total_seconds() / 3600

    # Exclude invalid or negative closure durations
    merged = merged[
        merged["CLOSE_HOURS"].notna()
        & (merged["CLOSE_HOURS"] >= 0)
    ].copy()

    if merged.empty:
        return 0.0

    # Calculate percentage of eligible requests meeting SLA
    met_sla = (
        merged["CLOSE_HOURS"] <= merged["ALLOWED_HOURS"]
    ).sum()

    return float(met_sla / len(merged) * 100)
