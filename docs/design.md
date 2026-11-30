# Aravali Estates – Service Analytics Platform Design Document

**Project:** CivicPulse Phase 1 – Data Foundation and Service Analytics  
**Client:** Aravali Estates Facility Services Private Limited  
**BRD Reference:** LV/DEL/BRD/2026-124 v1.0  
**Document Version:** 1.0.0  
**Status:** Draft – Pending Mentor and Client Approval  
**Data Period:** November 2025 – October 2026

---

## 1. Purpose and Design Principles

The purpose of this document is to define the proposed data architecture and processing design for the Aravali Estates Service Analytics Platform.

The platform will convert the client's service request data into a reliable analytical dataset for operational reporting, SLA monitoring, site performance analysis, and monthly penalty calculations.

The design follows these principles:

- Preserve original source files without modification.
- Maintain data quality and row-level traceability.
- Separate valid records from rejected records.
- Avoid duplicate counting of the same service request.
- Protect resident personal information.
- Make the data pipeline repeatable and auditable.

## 2. Source Data Description

The client has provided:

- 12 monthly service request CSV files covering November 2025 to October 2026.
- One site-targets CSV file.

The monthly request files contain the following columns:

| Column Name | Description |
|---|---|
| REQ_NO | Service request number |
| RAISED_ON | Request creation date and time |
| COMPLETED_ON | Request completion date and time |
| CATEGORY | Service request category |
| SITE | Site or property name |
| STATUS | Current request status |
| SOURCE | Request source or channel |
| RESIDENT | Resident name |
| MOBILE | Resident mobile number |
| FLAT | Flat or unit number |
| PRIORITY | Source priority value |

The site-targets file contains:

| Column Name | Description |
|---|---|
| SITE | Site name |
| P1_HRS | P1 response target hours |
| P2_HRS | P2 response target hours |
| P3_HRS | P3 response target hours |
| HOURS_BASIS | Working-hours basis |
| P1_RATE | P1 penalty rate |
| P2_RATE | P2 penalty rate |
| P3_RATE | P3 penalty rate |
| MONTHLY_CAP_RS | Monthly penalty cap |

**Source data volume:** 31,722 service request rows across 12 monthly files, plus 14 site-target records.

### Observed Data Issues

- Multiple timestamp formats are present.
- June 2026 has a different file structure.
- Some completion timestamps are blank.
- Some completion timestamps appear earlier than raised timestamps.
- Category names have aliases and inconsistent spellings.
- Site names have aliases and some blank values.
- Status values have different letter cases.
- Priority values include P1, P2, P3, Urgent, High, and blanks.
- Some request numbers may appear more than once across different channels.

## 3. Proposed DuckDB Data Model

The proposed data model contains the following ten tables:

- raw_requests
- rejects
- run_log
- dim_site
- dim_category
- dim_calendar
- fact_requests
- fact_daily_site_category
- fact_monthly_site_statement
- weekly_site_summary

All tables described below represent the proposed database design and will be implemented during pipeline development.

### 3.1 Raw Table: raw_requests

Stores original source records along with file-level and row-level lineage.

| Column Name | Data Type |
|---|---|
| raw_id | BIGINT |
| req_no | VARCHAR |
| raised_on | VARCHAR |
| completed_on | VARCHAR |
| category | VARCHAR |
| site | VARCHAR |
| status | VARCHAR |
| source | VARCHAR |
| resident | VARCHAR |
| mobile | VARCHAR |
| flat | VARCHAR |
| priority | VARCHAR |
| source_filename | VARCHAR |
| source_row_number | INTEGER |
| load_timestamp | TIMESTAMP |

### 3.2 Rejects Table: rejects

Stores records that fail validation and their rejection details.

| Column Name | Data Type |
|---|---|
| reject_id | BIGINT |
| raw_id | BIGINT |
| req_no | VARCHAR |
| source_filename | VARCHAR |
| source_row_number | INTEGER |
| reason_code | VARCHAR |
| reason_description | VARCHAR |
| rejected_at | TIMESTAMP |

### 3.3 Run Log Table: run_log

Maintains pipeline execution history and audit information.

| Column Name | Data Type |
|---|---|
| run_id | BIGINT |
| source_filename | VARCHAR |
| file_checksum | VARCHAR |
| start_time | TIMESTAMP |
| end_time | TIMESTAMP |
| total_rows | INTEGER |
| accepted_rows | INTEGER |
| rejected_rows | INTEGER |
| duplicate_rows | INTEGER |
| run_status | VARCHAR |
| error_message | VARCHAR |

### 3.4 Dimension Table: dim_site

Stores standardised site information.

| Column Name | Data Type |
|---|---|
| site_id | INTEGER |
| site_name | VARCHAR |
| site_alias | VARCHAR |
| is_active | BOOLEAN |

### 3.5 Dimension Table: dim_category

Stores standardised request categories and priority mapping.

| Column Name | Data Type |
|---|---|
| category_id | INTEGER |
| category_name | VARCHAR |
| category_alias | VARCHAR |
| reporting_priority | VARCHAR |
| is_excluded | BOOLEAN |

### 3.6 Dimension Table: dim_calendar

Stores calendar and date-related information.

| Column Name | Data Type |
|---|---|
| date_key | INTEGER |
| calendar_date | DATE |
| year | INTEGER |
| month | INTEGER |
| month_name | VARCHAR |
| week_number | INTEGER |
| day_name | VARCHAR |

### 3.7 Fact Table: fact_requests

Stores validated and deduplicated service requests.

| Column Name | Data Type |
|---|---|
| request_id | INTEGER |
| req_no | VARCHAR |
| raised_on | TIMESTAMP |
| completed_on | TIMESTAMP |
| site_id | INTEGER |
| category_id | INTEGER |
| status | VARCHAR |
| source | VARCHAR |
| priority | VARCHAR |
| response_hours | DECIMAL |
| sla_target_hours | DECIMAL |
| is_sla_breached | BOOLEAN |
| penalty_amount | DECIMAL |

Resident names and mobile numbers will not be included in analytical reporting tables.

### 3.8 Daily Table: fact_daily_site_category

Stores daily request metrics by site and category.

| Column Name | Data Type |
|---|---|
| report_date | DATE |
| site_id | INTEGER |
| category_id | INTEGER |
| total_requests | INTEGER |
| completed_requests | INTEGER |
| open_requests | INTEGER |
| breached_requests | INTEGER |

### 3.9 Monthly Table: fact_monthly_site_statement

Stores monthly site-level performance and penalty figures.

| Column Name | Data Type |
|---|---|
| report_month | DATE |
| site_id | INTEGER |
| total_requests | INTEGER |
| completed_requests | INTEGER |
| open_requests | INTEGER |
| breached_requests | INTEGER |
| total_penalty | DECIMAL |
| monthly_cap | DECIMAL |
| final_penalty | DECIMAL |

### 3.10 Weekly Table: weekly_site_summary

Stores weekly site performance and backlog summaries.

| Column Name | Data Type |
|---|---|
| week_start_date | DATE |
| week_end_date | DATE |
| site_id | INTEGER |
| total_requests | INTEGER |
| completed_requests | INTEGER |
| open_requests | INTEGER |
| backlog_count | INTEGER |
| ageing_0_24_hours | INTEGER |
| ageing_24_48_hours | INTEGER |
| ageing_above_48_hours | INTEGER |

## 4. Row Validation Rules

Each incoming record will be checked before being included in the analytical fact table.

| Validation | Proposed Rule |
|---|---|
| Request Number | REQ_NO must not be blank |
| Raised Date | RAISED_ON must be a valid timestamp |
| Completion Date | COMPLETED_ON may be blank for open requests |
| Completion Sequence | COMPLETED_ON earlier than RAISED_ON will be flagged |
| Site | Blank site will be mapped to Unallocated |
| Category | Category aliases will be standardised |
| Status | Status values will be standardised |
| Test Records | TEST records will be excluded from reporting |
| Excluded Categories | AMENITY BOOKING and VISITOR PASS will be excluded |
| Duplicate Requests | Same real request across channels will count once |
| Priority | Reporting priority will be derived from approved category mapping |

## 5. Row-Check Reason Codes

| Reason Code | Description |
|---|---|
| MISSING_REQ_NO | Request number is missing |
| INVALID_RAISED_ON | Raised timestamp is invalid |
| INVALID_COMPLETED_ON | Completion timestamp cannot be parsed |
| COMPLETED_BEFORE_RAISED | Completion time is earlier than raised time |
| DUPLICATE_REQUEST | Duplicate real request |
| TEST_RECORD | Test record excluded from reporting |
| EXCLUDED_CATEGORY | Excluded request category |
| UNKNOWN_CATEGORY | Category mapping requires review |

Blank completion timestamps will not automatically be treated as rejected records.

## 6. Business Measures and Calculations

| Measure | Proposed Calculation |
|---|---|
| Total Requests | Count of unique eligible requests |
| Completed Requests | Count of eligible completed requests |
| Open Requests | Count of eligible requests without completion |
| SLA Breaches | Count of requests exceeding their applicable SLA target |
| SLA Compliance % | Requests within SLA / eligible requests × 100 |
| Average Response Time | Average response duration for eligible completed requests |
| Backlog | Eligible open requests |
| Penalty Amount | Calculated penalty before monthly cap |
| Final Penalty | Lower of calculated penalty and monthly cap |

### Business Rules

- Reporting month will be assigned using the request raised date.
- The SLA clock will start when the request is raised.
- Working-hours calculations will follow the applicable site-level hours basis.
- Reporting priority will be derived from the approved category mapping.
- Amenity bookings and visitor passes will be excluded.
- TEST records will be excluded.
- Blank site values will be mapped to Unallocated.
- Duplicate requests received through different channels will count once.
- Penalties will be calculated in whole rupees.
- Percentages will be displayed to one decimal place.
- Resident names and mobile numbers will not appear in reports.

## 7. Data Processing Flow

The proposed pipeline will follow these steps:

1. Read the monthly source CSV files.
2. Record source filename and file checksum.
3. Load source records into raw_requests.
4. Standardise column names and timestamp formats.
5. Apply data validation rules.
6. Store rejected records in the rejects table with reason codes.
7. Standardise site and category values.
8. Identify and remove duplicate real requests.
9. Derive reporting priority using approved category mapping.
10. Calculate response duration and SLA status.
11. Calculate applicable penalty amounts.
12. Load validated records into fact_requests.
13. Generate daily, weekly, and monthly aggregate tables.
14. Record execution results in run_log.

## 8. Data Quality, Reconciliation and Audit

The pipeline will maintain reconciliation between source, raw, rejected, and accepted records.

The following checks will be performed:

- Source row count will be compared with raw table row count.
- Valid and rejected records will be accounted for.
- Duplicate handling will be recorded.
- Monthly totals will be checked against source totals.
- Selected site and month figures will be traceable to individual requests.
- Penalty calculations will be checked manually for selected examples.
- Each pipeline run will be recorded in run_log.

### 8.1 File Replacement Handling

Each source file will be identified using its filename and checksum.

If a file is loaded again without any change, it should not create duplicate records.

If a source file is replaced, the pipeline will identify the changed checksum and reprocess the affected data in a controlled manner.

### 8.2 Monthly Snapshot

Published monthly statements will be stored as snapshots so that loading later months does not change previously published monthly figures.

## 9. Privacy and Security

- Original source files will remain unchanged.
- Resident names and mobile numbers will be restricted to raw source storage.
- Personal information will not be included in analytical reports.
- Access to raw data will be limited.
- Data processing and reporting will maintain traceability.

## 10. Open Questions and Dependencies

The following points require confirmation from the mentor or client before final implementation:

1. What are the exact working hours and working days for each site?
2. What is the approved category-to-priority mapping?
3. How should completion timestamps outside working hours be handled?
4. Are emergency or P1 response timestamps available separately?
5. Is there any request hold history or pause-duration information?
6. What is the approved mapping for site and category aliases?
7. How should duplicate request numbers across channels be matched?
8. What is the correct interpretation of the different June 2026 file structure?
9. What is the agreed definition of a reporting week?
10. How should open requests be handled in monthly SLA and penalty calculations?

## 11. Acceptance Criteria

The proposed solution will be considered ready for review when:

- All 31,722 source request rows are accounted for.
- Repeated loading of the same file does not create duplicate records.
- Three client-requested figures can be reproduced using SQL.
- Selected site and month SLA breaches can be traced to individual requests.
- Penalty calculations can be manually verified, including monthly cap application.
- April 2026 statement remains unchanged after October 2026 data is loaded.
- Resident names and mobile numbers are not exposed in reporting tables.
- The pipeline can be rebuilt using a single command.
- The findings report answers the client's business question.
- The solution is ready for a mentor and client walkthrough.

## 12. Risks and Limitations

| Risk | Impact | Proposed Handling |
|---|---|---|
| Inconsistent timestamps | Incorrect response-time calculations | Standardise and validate timestamps |
| Missing completion timestamps | Open request reporting | Treat as open requests |
| Duplicate requests | Incorrect request counts | Apply deduplication rules |
| Missing site values | Incomplete site reporting | Map to Unallocated |
| Unconfirmed priority mapping | Incorrect SLA calculations | Obtain client approval |
| Missing hold history | SLA duration may be overstated | Document limitation |
| Different June file structure | Loading errors | Apply a separate parsing rule |
| Missing emergency timestamps | Incomplete emergency analysis | Confirm available source data |

## 13. Approval

This document is a proposed design based on the client BRD and supplied source data.

It is pending mentor and client review.

| Approval Item | Status |
|---|---|
| Document Version | 1.0.0 |
| Reviewer | Pending |
| Client Approval | Pending |
| Mentor Approval | Pending |
| Approval Date | Pending |
| Comments | Pending |

**End of Document**
