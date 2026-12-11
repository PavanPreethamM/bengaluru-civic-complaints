"""Download, clean and model the BBMP Sahaaya grievance data.

Outputs
  data/processed/grievances.parquet   clean fact table used by the Streamlit app
  powerbi/*.csv                        star schema (fact + dimensions) for Power BI

Run:  python src/build_data.py
"""
from pathlib import Path
import urllib.request
import duckdb

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/citizen-grievances.csv.gz"
OUT = ROOT / "data/processed"
PBI = ROOT / "powerbi"
SRC_URL = ("https://raw.githubusercontent.com/Vonter/bbmp-citizen-grievances/"
           "main/data/citizen-grievances.csv.gz")

# Data is valid from the portal's start (Feb 2020) to the last snapshot day.
START, SNAPSHOT = "2020-02-01", "2026-12-06"

# A closure remark that says nothing about what was done ("Attended", "Clear", ".", "c",
# typos like "Atteded"/"Resaloved", or promises like "Action will be taken").
# Rule: after keeping letters only, the remark has at most 6 words and every word is filler.
FILLER_WORD = (r"^(at+[a-z]*|ant[a-z]*|res[a-z]*|cle[a-z]*|cla[a-z]*|clo[a-z]*|com[a-z]*|"
               r"sol[a-z]*|don[a-z]*|fin[a-z]*|ok|okay|the|is|has|have|been|be|was|will|"
               r"this|that|it|and|sir|madam|thank|thanks|you|problem|issue|grievance|"
               r"action|taken|take|initiated|work|a|c|na|no|yes|noted)$")


# Job roles seen in the data (AE = Assistant Engineer, JHI = Junior Health Inspector, ...).
ROLES = ["AE", "JHI", "Marshal", "JE", "DYRFO", "VI", "SHI", "ARO", "Customer Support Representative",
         "RFO", "HS", "ADTP", "HIO", "AEE", "Nodel Officer", "ADAH", "CHO", "RI", "RO", "JC", "System Admin",
         "Medical officer", "C RFO", "MOH", "DDTP", "SE", "HI", "SADH", "EE", "DGM", "SVI", "DCF",
         "Education Office", "ERO", "DC"]


def main():
    roles = ", ".join("'" + r.replace("'", "''") + "'" for r in ROLES)
    RAW.parent.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    PBI.mkdir(parents=True, exist_ok=True)
    if not RAW.exists():
        print("downloading", SRC_URL)
        urllib.request.urlretrieve(SRC_URL, RAW)

    con = duckdb.connect()
    con.execute(f"""
    CREATE TABLE raw AS
    SELECT * FROM read_csv_auto('{RAW}', all_varchar = true);
    """)
    n_raw = con.execute("SELECT count(*) FROM raw").fetchone()[0]

    con.execute(f"""
    CREATE TABLE fact AS
    WITH base AS (
      SELECT
        CAST("Complaint ID" AS BIGINT)                                   AS complaint_id,
        regexp_replace(trim(Category), '\\s+', ' ', 'g')                 AS category_raw,
        lower(regexp_replace(trim("Sub Category"), '\\s+', ' ', 'g'))    AS sub_category,
        try_cast("Grievance Date" AS TIMESTAMP)                           AS filed_at,
        coalesce(nullif(trim("Zone Name"), ''), 'Unknown')                AS zone,
        coalesce(nullif(trim("Ward Name"), ''), 'Unknown')                AS ward,
        coalesce(nullif(trim("Grievance Mode"), ''), 'Unknown')           AS channel,
        coalesce("Grievance Status", 'Unknown')                           AS status,
        trim(coalesce("Staff Remarks", ''))                               AS staff_remarks,
        -- keep only the role (AE, JHI, Marshal...), never the staff member's name
        nullif(trim(split_part(coalesce("Staff Designation", "Staff Name"), '/', 2)), '') AS staff_role,
        try_cast(Rating AS INTEGER)                                       AS rating
      FROM raw
    )
    SELECT
      complaint_id,
      CASE category_raw
        WHEN 'veterinary' THEN 'Veterinary (Animals)'
        WHEN 'Storm Water Drain(SWD)' THEN 'Storm Water Drain'
        WHEN 'Road Maintenance(Engg)' THEN 'Road Maintenance'
        WHEN 'Solid Waste (Garbage) Related' THEN 'Garbage (Solid Waste)'
        WHEN 'Forest' THEN 'Trees (Forest Dept)'
        ELSE category_raw END                                            AS category,
      sub_category,
      filed_at,
      CAST(filed_at AS DATE)                                             AS filed_date,
      zone, ward, channel, status,
      CASE
        WHEN status IN ('Registered', 'In Progress', 'ReOpen') THEN 'Open'
        WHEN status = 'Long Term Solution'                     THEN 'Long-term'
        WHEN status IN ('Closed', 'Resolved')                  THEN 'Closed'
        WHEN status IN ('Rejected', 'Non Relevant')            THEN 'Dismissed'
        ELSE 'Unknown' END                                               AS status_group,
      -- whitelist of job roles: some records hold a person's name in the role slot, which must not be published
      CASE WHEN staff_role IS NULL THEN 'Unknown'
           WHEN staff_role IN ({roles}) THEN staff_role
           ELSE 'Other' END                                              AS staff_role,
      rating,
      staff_remarks,
      status IN ('Closed', 'Resolved') AND (
        len(list_filter(
          string_split(trim(regexp_replace(regexp_replace(lower(staff_remarks), '[^a-z ]', ' ', 'g'), '\\s+', ' ', 'g')), ' '),
          lambda w: w <> '' AND NOT regexp_matches(w, '{FILLER_WORD}'))) = 0
        AND len(string_split(trim(staff_remarks), ' ')) <= 6
      )                                                                  AS generic_closure,
      CASE WHEN status IN ('Registered', 'In Progress', 'ReOpen')
           THEN date_diff('day', filed_at, TIMESTAMP '{SNAPSHOT} 23:59:59') END AS open_age_days
    FROM base
    WHERE filed_at >= TIMESTAMP '{START}' AND filed_at < TIMESTAMP '{SNAPSHOT}' + INTERVAL 1 DAY;
    """)

    n = con.execute("SELECT count(*) FROM fact").fetchone()[0]
    print(f"raw rows {n_raw:,} -> clean rows {n:,} (dropped {n_raw - n:,} with placeholder/future dates)")

    # free-text remarks can contain personal details, so they are not published
    con.execute(f"COPY (SELECT * EXCLUDE (staff_remarks) FROM fact) TO '{OUT / 'grievances.parquet'}' (FORMAT parquet, COMPRESSION zstd)")

    # ---------- Power BI star schema ----------
    con.execute("""
    CREATE TABLE dim_category AS
      SELECT row_number() OVER (ORDER BY category, sub_category) AS category_key, category, sub_category
      FROM (SELECT DISTINCT category, sub_category FROM fact);
    CREATE TABLE dim_location AS
      SELECT row_number() OVER (ORDER BY zone, ward) AS location_key, zone, ward
      FROM (SELECT DISTINCT zone, ward FROM fact);
    CREATE TABLE dim_channel AS
      SELECT row_number() OVER (ORDER BY channel) AS channel_key, channel FROM (SELECT DISTINCT channel FROM fact);
    CREATE TABLE dim_date AS
      SELECT d::DATE AS date, year(d) AS year, quarter(d) AS quarter, month(d) AS month_no,
             strftime(d, '%b') AS month, strftime(d, '%Y-%m') AS year_month,
             dayofweek(d) AS weekday_no, strftime(d, '%a') AS weekday,
             CASE WHEN month(d) BETWEEN 6 AND 9 THEN 'Monsoon (Jun-Sep)'
                  WHEN month(d) BETWEEN 3 AND 5 THEN 'Summer (Mar-May)'
                  ELSE 'Winter / Post-monsoon' END AS season
      FROM range(DATE '2020-02-01', DATE '2026-12-07', INTERVAL 1 DAY) t(d);
    CREATE TABLE fact_grievance AS
      SELECT f.complaint_id, f.filed_date AS date, c.category_key, l.location_key, ch.channel_key,
             f.status, f.status_group, f.staff_role, f.rating,
             CAST(f.generic_closure AS INTEGER) AS generic_closure, f.open_age_days
      FROM fact f
      JOIN dim_category c USING (category, sub_category)
      JOIN dim_location l USING (zone, ward)
      JOIN dim_channel ch USING (channel);
    """)
    for t in ["fact_grievance", "dim_category", "dim_location", "dim_channel", "dim_date"]:
        con.execute(f"COPY {t} TO '{PBI / (t + '.csv')}' (HEADER, DELIMITER ',')")
        print(f"powerbi/{t}.csv", con.execute(f"SELECT count(*) FROM {t}").fetchone()[0], "rows")


if __name__ == "__main__":
    main()
