# Closed isn't fixed: Bengaluru's civic complaints

An end-to-end analytics project on **1.3 million citizen complaints** filed with BBMP (Bengaluru's
city corporation) between February 2020 and December 2026. It answers three questions a city
commissioner would ask:

1. **Where is the backlog, and how old is it?**
2. **Which services leave citizens unhappy, and are complaints really fixed when they are closed?**
3. **Which wards and issues should get attention first?**

**Stack:** SQL (DuckDB) · Python (Pandas) · Streamlit + Plotly dashboard · Power BI star schema + DAX

> **Live dashboard:** https://bengaluru-civic-complaints.streamlit.app

## Key findings

| # | Finding | Evidence |
|---|---|---|
| 1 | **Demand has nearly tripled.** Complaints rose from 119k (2023) to 343k (2025): +74% in 2024 and +66% in 2025. | SQL Q2 |
| 2 | **The backlog is old, not new.** 41.5k complaints are still open; 75% of them are over 90 days old and 48% over a year. | Q1, Q5 |
| 3 | **"Closed" rarely shows proof of work.** 83% of closed complaints have a remark like "Attended", "Clear", "." or even "Action will be taken". Street lights: 97%, garbage: 88%. | Q6 |
| 4 | **Roads and stray animals drive dissatisfaction.** About half of the ratings for road maintenance (51%) and veterinary (51%) complaints are 1-star, vs 26% for electrical. | Q3 |
| 5 | **Complaints without an owner get lost.** 81% of "Others" complaints are still open; 77% of unmapped "NON Ward" complaints are open; complaints left with the customer-support desk (never routed to field staff) are 99% open. | Q4, Q11, Q12 |
| 6 | **The monsoon is predictable.** Tree complaints peak in May–June (nearly 6x January); pothole complaints peak in August–September (4x April). | Q8 |
| 7 | **East Bengaluru needs capacity.** Mahadevapura and K.R. Puram wards (Kadugodi, Horamavu, Whitefield, K Narayanapura, Varthur) dominate the ward priority list, with Kasavanahalli (Bommanahalli) at #1. | Q10 |

Honest limits: only about 3% of complaints are rated, and ratings skew to 1 and 5 stars. No-proof
closures are rated only slightly worse than specific ones (37% vs 35% 1-star), so finding 3 is about
**accountability**, not proof of failed work. The source has no "resolved on" date, so resolution
time cannot be measured; backlog age is measured instead.

## Recommendations

1. **Require evidence to close** a street-light or garbage complaint: a photo or a one-line note of the work done.
2. **Give every unrouted complaint an owner.** "Others", "NON Ward" and customer-support complaints go to a named triage officer within 48 hours.
3. **Run a backlog sprint** on the 31k complaints open for 90+ days, starting with fallen trees (a safety risk; median open age over 3 years) and road infrastructure.
4. **Staff for the seasons:** tree crews before May, pothole crews before August.
5. **Shift field capacity to the top-priority wards**, most of them in East Bengaluru.

## How it works

```
data/raw/citizen-grievances.csv.gz   (downloaded automatically)
        │  src/build_data.py   clean, standardise, flag, remove staff names/remarks
        ▼
data/processed/grievances.parquet ──► app.py            Streamlit dashboard
        │                         └──► sql/analysis.sql  12 business questions
        ▼                                 │  src/run_analysis.py
powerbi/*.csv  (star schema)              ▼
        │                         reports/analysis_results.md
        ▼
powerbi/POWERBI_BUILD_GUIDE.md   model, DAX measures, report pages
```

**Data cleaning**
- Dropped 972 rows with placeholder (1900) or future (2048) dates.
- Standardised category names, and grouped 8 raw statuses into Open / Closed / Dismissed / Long-term.
- Built a **"no-proof closure"** flag: a closed complaint whose remark, after removing punctuation,
  has at most 6 words and only filler words (attended, cleared, resolved, closed, done, "action will
  be taken"…). Typos like "Atteded" and "Resaloved" are caught too.
- Computed each open complaint's age at the snapshot date (6 Dec 2026).
- **Privacy:** staff names and free-text remarks are removed from all published data; only a whitelisted job role
  (AE, JHI, Marshal…) is kept, because some records put a person's name in the role field.

**Ward priority score:** for the last 12 months (ward boundaries changed in 2026), among wards with
300+ complaints, 60% × percentile rank of open-backlog size + 40% × percentile rank of open rate.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python src/build_data.py      # downloads ~31 MB and builds the clean data
python src/run_analysis.py    # writes reports/analysis_results.md
streamlit run app.py
```

## Data source and license

BBMP Sahaaya 2.0 grievances, compiled by
[Vonter/bbmp-citizen-grievances](https://github.com/Vonter/bbmp-citizen-grievances) from the
Bengaluru Smart City Limited website. Made available under the
[Open Database License (ODbL) 1.0](http://opendatacommons.org/licenses/odbl/1.0/); some contents
© BBMP. The cleaned dataset in `data/processed/` is a derived database and is shared under the same
ODbL license.

---
Built by **Pavan Preetham Mukkunda** · [LinkedIn](https://www.linkedin.com/in/pavan-preetham-mukkunda694) · [GitHub](https://github.com/PavanPreethamM)
