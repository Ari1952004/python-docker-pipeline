import re
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st


DATABASE_PATH = Path(__file__).resolve().parent / "database" / "analytics.duckdb"
TARGETS_PATH = Path(__file__).resolve().parent.parent / "AEFS_requests_targets.csv"
MONTHLY_SOURCE_PATTERN = re.compile(
    r"^AEFS_requests_month_(\d{2})_(\d{4})_(\d{2})\.csv$",
    re.IGNORECASE,
)
LEGACY_SOURCE_PATTERN = re.compile(
    r"^AEFS_requests_(\d{4})_(\d{2})\.csv$",
    re.IGNORECASE,
)


def get_dataset_month(source_file):
    """Return the dataset sequence and display label encoded in a source filename."""
    month_names = (
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    )

    match = MONTHLY_SOURCE_PATTERN.match(source_file)
    if match:
        sequence, year, month = (int(value) for value in match.groups())
    else:
        match = LEGACY_SOURCE_PATTERN.match(source_file)
        if not match:
            return None, source_file
        year, month = (int(value) for value in match.groups())
        sequence = year * 12 + month - (2025 * 12 + 10)

    calendar_order = year * 12 + month
    return calendar_order, f"{year}-{month:02d} - {month_names[month - 1]} (Month {sequence})"


st.set_page_config(page_title="12-Month Requests Dashboard", layout="wide")
st.title("12-Month Service Requests Dashboard")

if not DATABASE_PATH.exists():
    st.error(f"DuckDB database not found: {DATABASE_PATH}")
    st.stop()

if not TARGETS_PATH.is_file():
    st.error(f"SLA and penalty target file not found: {TARGETS_PATH}")
    st.stop()

site_targets = pd.read_csv(TARGETS_PATH)
required_target_columns = [
    "SITE",
    "P1_HRS",
    "P2_HRS",
    "P3_HRS",
    "HOURS_BASIS",
    "P1_RATE",
    "P2_RATE",
    "P3_RATE",
    "MONTHLY_CAP_RS",
]
missing_target_columns = sorted(set(required_target_columns) - set(site_targets.columns))
if missing_target_columns:
    st.error(
        "The SLA and penalty target file is missing required columns: "
        + ", ".join(missing_target_columns)
    )
    st.stop()

site_targets["SITE"] = site_targets["SITE"].fillna("").astype(str).str.strip().str.upper()
if site_targets["SITE"].eq("").any() or site_targets["SITE"].duplicated().any():
    st.error("The SLA and penalty target file must have one non-empty row per site.")
    st.stop()

numeric_target_columns = [
    "P1_HRS",
    "P2_HRS",
    "P3_HRS",
    "P1_RATE",
    "P2_RATE",
    "P3_RATE",
    "MONTHLY_CAP_RS",
]
for column in numeric_target_columns:
    site_targets[column] = pd.to_numeric(site_targets[column], errors="coerce")

if site_targets[numeric_target_columns].isna().any().any():
    st.error("The SLA and penalty target file contains invalid or empty numeric values.")
    st.stop()

site_targets["HOURS_BASIS"] = (
    site_targets["HOURS_BASIS"].fillna("").astype(str).str.strip().str.upper()
)
if not site_targets["HOURS_BASIS"].isin(["CLOCK", "WORKING"]).all():
    st.error("HOURS_BASIS must contain only CLOCK or WORKING.")
    st.stop()

with duckdb.connect(str(DATABASE_PATH), read_only=True) as connection:
    data = connection.execute("""
        SELECT RAISED_ON, CATEGORY, SITE, STATUS, PRIORITY, source_file
        FROM monthly_data
    """).fetchdf()

if data.empty:
    st.warning("The monthly_data table has no records.")
    st.stop()

data["raised_date"] = pd.to_datetime(
    data["RAISED_ON"].astype("string").str.strip(),
    format="mixed",
    errors="coerce",
    dayfirst=False,
)
data["category"] = (
    data["CATEGORY"].fillna("").astype(str).str.strip().replace("", "Unknown")
)
data["area"] = data["SITE"].fillna("").astype(str).str.strip().replace("", "Unknown")
data["priority"] = (
    data["PRIORITY"].fillna("").astype(str).str.strip().str.upper().replace("", "UNSPECIFIED")
)
data["status"] = (
    data["STATUS"].fillna("").astype(str).str.strip().str.upper().replace("", "UNKNOWN")
)
month_details = data["source_file"].map(get_dataset_month)
data["month_order"] = month_details.map(lambda details: details[0])
data["dataset_month"] = month_details.map(lambda details: details[1])

valid_dates = data["raised_date"].dropna()
if valid_dates.empty:
    st.error("No valid RAISED_ON dates are available for filtering.")
    st.stop()

minimum_date = valid_dates.min().date()
maximum_date = valid_dates.max().date()
st.sidebar.header("Filters")
date_range = st.sidebar.date_input(
    "Raised date range",
    value=(minimum_date, maximum_date),
    min_value=minimum_date,
    max_value=maximum_date,
)
if isinstance(date_range, (tuple, list)):
    start_date = date_range[0] if date_range else minimum_date
    end_date = date_range[-1] if len(date_range) > 1 else start_date
else:
    start_date = end_date = date_range

categories = sorted(data["category"].unique().tolist())
areas = sorted(data["area"].unique().tolist())
selected_categories = st.sidebar.multiselect(
    "Category",
    options=categories,
    default=categories,
)
selected_areas = st.sidebar.multiselect(
    "Area",
    options=areas,
    default=areas,
)

date_mask = data["raised_date"].dt.date.between(start_date, end_date)
filtered = data.loc[
    date_mask
    & data["category"].isin(selected_categories)
    & data["area"].isin(selected_areas)
].copy()

unparsed_dates = int(data["raised_date"].isna().sum())
st.caption(
    "The dashboard displays aggregate counts only; resident names, phone numbers, "
    "and flat numbers are not loaded."
)
if unparsed_dates:
    st.caption(f"{unparsed_dates:,} records with invalid dates are excluded.")

metric_columns = st.columns(3)
metric_columns[0].metric("Requests", f"{len(filtered):,}")
metric_columns[1].metric("Areas", f"{filtered['area'].nunique():,}")
metric_columns[2].metric("Categories", f"{filtered['category'].nunique():,}")

if filtered.empty:
    st.info("No requests match the selected filters.")
else:
    rank_column, monthly_column = st.columns((1, 2))
    with rank_column:
        st.subheader("Ranked areas")
        ranked_areas = (
            filtered.groupby("area")
            .size()
            .reset_index(name="Requests")
            .sort_values(["Requests", "area"], ascending=[False, True])
            .reset_index(drop=True)
        )
        ranked_areas.insert(0, "Rank", range(1, len(ranked_areas) + 1))
        st.dataframe(
            ranked_areas,
            width="stretch",
            hide_index=True,
            alt="Areas ranked by request count",
        )

    with monthly_column:
        st.subheader("Trend by dataset month")
        monthly_trend = (
            filtered.groupby(["month_order", "dataset_month"])
            .size()
            .reset_index(name="Requests")
            .sort_values("month_order")
        )
        monthly_chart = monthly_trend.set_index("dataset_month")[["Requests"]]
        st.bar_chart(
            monthly_chart,
            width="stretch",
            alt="Request volume by dataset month",
        )

    st.subheader("Daily request trend")
    daily_trend = (
        filtered.groupby(filtered["raised_date"].dt.normalize())
        .size()
        .rename("Requests")
        .to_frame()
    )
    st.line_chart(
        daily_trend,
        width="stretch",
        alt="Daily request volume in the selected date range",
    )

st.subheader("Service levels and site reference")
st.caption(
    "Category–priority pairs and site activity are summarized from the selected "
    "12-month records. SLA and penalty values come from the supplied targets file."
)

sla_tab, mapping_tab, penalty_tab, site_tab = st.tabs(
    ["SLA targets", "Category–priority mapping", "Penalty rules", "Site details"]
)

with sla_tab:
    sla_targets = site_targets.melt(
        id_vars=["SITE", "HOURS_BASIS"],
        value_vars=["P1_HRS", "P2_HRS", "P3_HRS"],
        var_name="Priority",
        value_name="Target hours",
    )
    sla_targets["Priority"] = sla_targets["Priority"].str.replace(
        "_HRS", "", regex=False
    )
    sla_targets = sla_targets.rename(
        columns={"SITE": "Site", "HOURS_BASIS": "Hours basis"}
    )
    st.caption(
        "Targets are shown as supplied. WORKING hours are not converted to elapsed "
        "time because no working-hours schedule is defined in the source file."
    )
    st.dataframe(
        sla_targets,
        width="stretch",
        hide_index=True,
        alt="Configured SLA target hours for each site and priority",
    )

with mapping_tab:
    category_priority = (
        filtered.groupby(["category", "priority"])
        .size()
        .reset_index(name="Requests")
    )
    category_priority["Share of category"] = (
        category_priority["Requests"]
        / category_priority.groupby("category")["Requests"].transform("sum")
    )
    category_priority = category_priority.rename(
        columns={"category": "Category", "priority": "Recorded priority"}
    )
    st.caption(
        "This is the historical category/priority distribution, not an enforced "
        "routing rule. Unspecified and non-P1/P2/P3 values are kept as recorded."
    )
    st.dataframe(
        category_priority,
        width="stretch",
        column_config={
            "Share of category": st.column_config.NumberColumn(format="percent"),
        },
        hide_index=True,
        alt="Historical request counts by category and recorded priority",
    )

with penalty_tab:
    penalty_rules = site_targets[
        ["SITE", "P1_RATE", "P2_RATE", "P3_RATE", "MONTHLY_CAP_RS"]
    ].rename(
        columns={
            "SITE": "Site",
            "P1_RATE": "P1 rate (Rs)",
            "P2_RATE": "P2 rate (Rs)",
            "P3_RATE": "P3 rate (Rs)",
            "MONTHLY_CAP_RS": "Monthly cap (Rs)",
        }
    )
    st.caption(
        "Rates and caps are displayed as supplied. The source does not specify "
        "whether rates apply per breach, hour, or another unit, so penalty totals "
        "are not estimated."
    )
    st.dataframe(
        penalty_rules,
        width="stretch",
        hide_index=True,
        alt="Configured P1, P2, and P3 penalty rates and monthly caps by site",
    )

with site_tab:
    site_activity = filtered.assign(
        site_key=filtered["area"].str.strip().str.upper(),
        is_completed=filtered["status"].eq("COMPLETED"),
    )
    site_summary = (
        site_activity.groupby("site_key")
        .agg(
            Site=("area", "first"),
            Requests=("category", "size"),
            Categories=("category", "nunique"),
            Completed=("is_completed", "sum"),
        )
        .reset_index()
    )
    site_summary["Completion rate"] = (
        site_summary["Completed"] / site_summary["Requests"]
    )
    site_summary = site_summary.merge(
        site_targets.assign(site_key=site_targets["SITE"])[
            [
                "site_key",
                "HOURS_BASIS",
                "P1_HRS",
                "P2_HRS",
                "P3_HRS",
                "MONTHLY_CAP_RS",
            ]
        ],
        on="site_key",
        how="left",
        validate="one_to_one",
    ).rename(
        columns={
            "HOURS_BASIS": "SLA hours basis",
            "P1_HRS": "P1 target hours",
            "P2_HRS": "P2 target hours",
            "P3_HRS": "P3 target hours",
            "MONTHLY_CAP_RS": "Monthly cap (Rs)",
        }
    )
    missing_site_targets = int(site_summary["SLA hours basis"].isna().sum())
    if missing_site_targets:
        st.caption(
            f"{missing_site_targets} selected site(s) have no matching row in the "
            "SLA and penalty targets file."
        )
    st.dataframe(
        site_summary.drop(columns="site_key"),
        width="stretch",
        column_config={
            "Completion rate": st.column_config.NumberColumn(format="percent"),
        },
        hide_index=True,
        alt="Request volume, completion rate, categories, and service targets by site",
    )



