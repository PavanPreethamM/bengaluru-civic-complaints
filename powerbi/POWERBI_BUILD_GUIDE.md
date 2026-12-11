# Power BI build guide: Bengaluru Civic Complaints

Build time: about 2 hours. Needs Power BI Desktop (Windows). The CSVs in this folder are created by
`python src/build_data.py`.

## 1. Load the data (Get Data → Text/CSV)

| File | Rows | Role |
|---|---|---|
| `fact_grievance.csv` | 1,315,533 | one row per complaint |
| `dim_date.csv` | 2,501 | calendar, Feb 2020 – Dec 2026 |
| `dim_category.csv` | 208 | category + sub-category |
| `dim_location.csv` | 695 | zone + ward |
| `dim_channel.csv` | 42 | how the complaint was filed |

In Power Query check the types: `date` = Date, `rating` and `open_age_days` = Whole Number,
`generic_closure` = Whole Number (0/1). Then Close & Apply.

## 2. Model (Model view): a star schema

Create these relationships, all **many-to-one, single direction** (dimension filters fact):

- `fact_grievance[date]` → `dim_date[date]`
- `fact_grievance[category_key]` → `dim_category[category_key]`
- `fact_grievance[location_key]` → `dim_location[location_key]`
- `fact_grievance[channel_key]` → `dim_channel[channel_key]`

Mark `dim_date` as the date table (Table tools → Mark as date table → `date`).
Sort `dim_date[month]` by `month_no`. Hide the key columns from report view.

## 3. DAX measures (create a `_Measures` table: Enter data → empty table)

```DAX
Complaints = COUNTROWS ( fact_grievance )

Open Complaints =
CALCULATE ( [Complaints], fact_grievance[status_group] = "Open" )

Open 90+ Days =
CALCULATE ( [Complaints], fact_grievance[status_group] = "Open", fact_grievance[open_age_days] > 90 )

Open Rate = DIVIDE ( [Open Complaints], [Complaints] )

Closed Complaints =
CALCULATE ( [Complaints], fact_grievance[status_group] = "Closed" )

No-Proof Closure % =
DIVIDE (
    CALCULATE ( [Complaints], fact_grievance[status_group] = "Closed", fact_grievance[generic_closure] = 1 ),
    [Closed Complaints]
)

Rated Complaints =
CALCULATE ( [Complaints], NOT ISBLANK ( fact_grievance[rating] ) )

1-Star % =
DIVIDE ( CALCULATE ( [Complaints], fact_grievance[rating] = 1 ), [Rated Complaints] )

Avg Rating = AVERAGE ( fact_grievance[rating] )

Dismissed % =
DIVIDE ( CALCULATE ( [Complaints], fact_grievance[status_group] = "Dismissed" ), [Complaints] )

Complaints PY =
CALCULATE ( [Complaints], SAMEPERIODLASTYEAR ( dim_date[date] ) )

YoY Growth % = DIVIDE ( [Complaints] - [Complaints PY], [Complaints PY] )

Median Open Age (days) =
CALCULATE ( MEDIAN ( fact_grievance[open_age_days] ), fact_grievance[status_group] = "Open" )

-- Ward priority: 60% backlog size rank + 40% open-rate rank, among wards with 300+ complaints
Ward Priority Score =
VAR Wards =
    FILTER ( ALLSELECTED ( dim_location[ward] ), [Complaints] >= 300 )
VAR BacklogRank =
    RANKX ( Wards, [Open Complaints],, ASC, DENSE )
VAR RateRank =
    RANKX ( Wards, [Open Rate],, ASC, DENSE )
VAR N = COUNTROWS ( Wards )
RETURN
    IF (
        [Complaints] >= 300 && N > 1,
        ROUND ( 100 * ( 0.6 * ( BacklogRank - 1 ) / ( N - 1 ) + 0.4 * ( RateRank - 1 ) / ( N - 1 ) ), 0 )
    )
```

Format `Open Rate`, `No-Proof Closure %`, `1-Star %`, `Dismissed %` and `YoY Growth %` as percentages.

## 4. Report pages

**Page 1: Overview**
- 5 cards: Complaints, Open Complaints, Open 90+ Days, No-Proof Closure %, 1-Star %
- Line chart: `dim_date[year_month]` × Complaints (exclude Dec 2026, which is partial)
- Clustered column: `dim_date[month]` × Complaints, legend = `dim_category[category]`, filtered to
  potholes + Trees (Forest Dept), to show the monsoon effect
- Slicers: year, zone, category

**Page 2: Services**
- Bar: category × 1-Star % (filter: Rated Complaints ≥ 100), conditional colour red when ≥ 45%
- Bar: category × No-Proof Closure %
- Table: category, Complaints, Open Rate, 1-Star %, No-Proof Closure %

**Page 3: Backlog**
- Column: open-age bucket × Open Complaints (add a calculated column on fact:
  `Age Bucket = SWITCH(TRUE(), ISBLANK([open_age_days]), BLANK(), [open_age_days] <= 7, "0-7 days",
  [open_age_days] <= 30, "8-30 days", [open_age_days] <= 90, "31-90 days", [open_age_days] <= 365, "91-365 days", "Over 1 year")`)
- Bar: sub_category × Open Complaints (Top N = 10) with tooltip Median Open Age (days)

**Page 4: Ward priority**
- Relative date filter: last 12 months (wards were redrawn in 2026)
- Scatter: x = Complaints, y = Open Rate, size = Open Complaints, details = ward
- Table: ward, zone, Open Complaints, Open Rate, Ward Priority Score, sorted by score

Theme: neutral grey with one accent colour (blue) and red only for problems.

## 5. Publish

Save as `Bengaluru_Civic_Complaints.pbix`. Add screenshots of each page to `../reports/` and
link them from the main README. If you have a Power BI work or school account, Publish → web
gives a public link.
