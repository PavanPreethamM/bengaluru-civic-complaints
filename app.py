"""Bengaluru Civic Complaints: interactive dashboard (Streamlit).

Run:  streamlit run app.py
"""
from pathlib import Path
import duckdb
import plotly.express as px
import streamlit as st

DATA = Path(__file__).parent / "data/processed/grievances.parquet"
SNAPSHOT = "6 Dec 2026"
BLUE, RED, GREY, AMBER = "#2563EB", "#DC2626", "#94A3B8", "#D97706"

st.set_page_config(page_title="Bengaluru Civic Complaints", page_icon="📊", layout="wide")


@st.cache_resource
def db():
    con = duckdb.connect()
    con.execute(f"CREATE VIEW g AS SELECT * FROM '{DATA}'")
    return con


@st.cache_data
def options():
    con = db()
    years = [r[0] for r in con.sql("SELECT DISTINCT year(filed_at) FROM g ORDER BY 1").fetchall()]
    cats = [r[0] for r in con.sql("SELECT category FROM g GROUP BY 1 ORDER BY count(*) DESC").fetchall()]
    zones = [r[0] for r in con.sql("SELECT zone FROM g GROUP BY 1 ORDER BY count(*) DESC").fetchall()]
    return years, cats, zones


@st.cache_data
def q(sql, params=None):
    return db().execute(sql, params or []).df()


years, cats, zones = options()

# ---------------- sidebar filters ----------------
st.sidebar.header("Filters")
yr = st.sidebar.select_slider("Year filed", options=years, value=(years[0], years[-1]))
sel_cats = st.sidebar.multiselect("Service category", cats, placeholder="All categories")
sel_zones = st.sidebar.multiselect("Zone", zones, placeholder="All zones")
st.sidebar.caption(
    "Data: BBMP Sahaaya 2.0 grievances via [Vonter/bbmp-citizen-grievances]"
    "(https://github.com/Vonter/bbmp-citizen-grievances), ODbL. "
    f"Snapshot {SNAPSHOT}. Staff names removed.")

where = ["year(filed_at) BETWEEN ? AND ?"]
params = [yr[0], yr[1]]
if sel_cats:
    where.append(f"category IN ({','.join('?' * len(sel_cats))})"); params += sel_cats
if sel_zones:
    where.append(f"zone IN ({','.join('?' * len(sel_zones))})"); params += sel_zones
W = " AND ".join(where)

# ---------------- header + KPIs ----------------
st.title("Closed isn't fixed: Bengaluru's civic complaints")
st.markdown(
    "1.3 million citizen complaints to BBMP (Feb 2020 to Dec 2026). "
    "**Where is the backlog, which services leave citizens unhappy, and what should be fixed first?**")

k = q(f"""
SELECT count(*) n,
       sum((status_group='Open')::INT) open_n,
       sum((status_group='Open' AND open_age_days > 90)::INT) old_n,
       avg(generic_closure::INT) FILTER (WHERE status_group='Closed') gen,
       avg((rating=1)::INT) FILTER (WHERE rating IS NOT NULL) one,
       count(rating) rated
FROM g WHERE {W}""", params).iloc[0]

# a horizontal container wraps the cards on narrow screens instead of truncating the numbers
c1 = c2 = c3 = c4 = c5 = st.container(horizontal=True)
c1.metric("Complaints", f"{k.n/1e6:.2f}M" if k.n >= 1e6 else f"{int(k.n):,}")
c2.metric("Still open", f"{(k.open_n or 0)/1e3:.1f}k")
c3.metric("Open 90+ days", f"{(k.old_n or 0)/1e3:.1f}k")
c4.metric("No-proof closures", f"{(k.gen or 0):.0%}",
          help="Closed with a remark like 'Attended', 'Clear', '.' or 'Action will be taken' (no detail of the work).")
c5.metric("1-star ratings", f"{(k.one or 0):.0%}", help=f"Share of the {int(k.rated):,} rated complaints (about 3% of all are rated).")

tab1, tab2, tab3, tab4 = st.tabs(["Demand & seasons", "Services", "Backlog", "Ward priority"])

# ---------------- tab 1: demand ----------------
with tab1:
    m = q(f"""SELECT date_trunc('month', filed_at) AS month, count(*) AS complaints
              FROM g WHERE {W} AND filed_at < TIMESTAMP '2026-12-01' GROUP BY 1 ORDER BY 1""", params)
    fig = px.line(m, x="month", y="complaints", title="Complaints per month")
    fig.update_traces(line_color=BLUE)
    st.plotly_chart(fig, use_container_width=True)
    st.caption("Volume jumped about 74% in 2024 and 66% in 2025. December 2026 is left out because the snapshot ends on 6 Dec.")

    a, b = st.columns(2)
    s = q(f"""SELECT month(filed_at) mo, strftime(min(filed_at), '%b') AS month,
                     count(*) FILTER (WHERE sub_category='potholes') AS Potholes,
                     count(*) FILTER (WHERE category='Trees (Forest Dept)') AS "Tree complaints"
              FROM g WHERE {W} GROUP BY 1 ORDER BY 1""", params)
    fig = px.bar(s, x="month", y=["Potholes", "Tree complaints"], barmode="group",
                 title="Seasonality: trees peak May-Jun, potholes Aug-Sep",
                 color_discrete_sequence=[BLUE, AMBER])
    fig.update_layout(legend_title=None, yaxis_title="complaints", xaxis_title=None)
    a.plotly_chart(fig, use_container_width=True)

    ch = q(f"""SELECT channel, count(*) AS complaints FROM g WHERE {W}
               GROUP BY 1 ORDER BY 2 DESC LIMIT 8""", params)
    fig = px.bar(ch, x="complaints", y="channel", orientation="h", title="How citizens complain (top channels)")
    fig.update_traces(marker_color=BLUE)
    fig.update_layout(yaxis={"categoryorder": "total ascending"}, yaxis_title=None)
    b.plotly_chart(fig, use_container_width=True)

# ---------------- tab 2: services ----------------
with tab2:
    sv = q(f"""SELECT category, count(*) AS complaints, count(rating) AS rated,
                      avg((rating=1)::INT) FILTER (WHERE rating IS NOT NULL) AS one_star,
                      avg(generic_closure::INT) FILTER (WHERE status_group='Closed') AS no_evidence,
                      avg((status_group='Open')::INT) AS open_rate
               FROM g WHERE {W} GROUP BY 1 HAVING count(*) >= 500 ORDER BY 2 DESC""", params)
    a, b = st.columns(2)
    top = sv.head(12)  # 12 largest services keep the charts readable
    d = top[top.rated >= 100].sort_values("one_star")
    fig = px.bar(d, x="one_star", y="category", orientation="h",
                 title="Share of ratings that are 1-star (12 largest services)")
    fig.update_traces(marker_color=[RED if v >= 0.45 else GREY for v in d.one_star])
    fig.update_layout(xaxis_tickformat=".0%", yaxis_title=None, xaxis_title=None)
    a.plotly_chart(fig, use_container_width=True)

    d = top.sort_values("no_evidence")
    fig = px.bar(d, x="no_evidence", y="category", orientation="h",
                 title="Closed with no evidence of the work done")
    fig.update_traces(marker_color=[RED if v >= 0.75 else GREY for v in d.no_evidence])
    fig.update_layout(xaxis_tickformat=".0%", yaxis_title=None, xaxis_title=None)
    b.plotly_chart(fig, use_container_width=True)
    st.caption("Roads and stray-animal complaints draw the most 1-star ratings. Street-light and garbage closures "
               "almost never say what was done. Ratings cover about 3% of complaints and skew to the extremes.")
    st.dataframe(sv.style.format({"one_star": "{:.0%}", "no_evidence": "{:.0%}", "open_rate": "{:.1%}",
                                  "complaints": "{:,}", "rated": "{:,}"}),
                 use_container_width=True, hide_index=True)

# ---------------- tab 3: backlog ----------------
with tab3:
    a, b = st.columns(2)
    age = q(f"""SELECT CASE WHEN open_age_days <= 7 THEN '0-7 days' WHEN open_age_days <= 30 THEN '8-30 days'
                       WHEN open_age_days <= 90 THEN '31-90 days' WHEN open_age_days <= 365 THEN '91-365 days'
                       ELSE 'Over 1 year' END AS age, min(open_age_days) o, count(*) AS open_complaints
                FROM g WHERE {W} AND status_group='Open' GROUP BY 1 ORDER BY o""", params)
    fig = px.bar(age, x="age", y="open_complaints", title="How old is the open backlog?")
    fig.update_traces(marker_color=[GREY, GREY, GREY, RED, RED][-len(age):] if len(age) else BLUE)
    fig.update_layout(xaxis_title=None)
    a.plotly_chart(fig, use_container_width=True)

    sub = q(f"""SELECT category || ' / ' || sub_category AS issue, sum((status_group='Open')::INT) AS open_n,
                       median(open_age_days) AS median_age_days
                FROM g WHERE {W} GROUP BY 1 HAVING open_n > 0 ORDER BY open_n DESC LIMIT 10""", params)
    fig = px.bar(sub.sort_values("open_n"), x="open_n", y="issue", orientation="h",
                 hover_data=["median_age_days"], title="Biggest open backlogs by issue")
    fig.update_traces(marker_color=BLUE)
    fig.update_layout(yaxis_title=None, xaxis_title="open complaints")
    b.plotly_chart(fig, use_container_width=True)
    st.info("**Lost in routing:** about 81% of complaints filed as 'Others' are still open, and complaints assigned "
            "to 'Customer Support Representative' (never passed to field staff) are 99% open. "
            "Fallen-tree complaints that are still open have a median age of over 3 years, a safety risk.")

# ---------------- tab 4: wards ----------------
with tab4:
    st.markdown("**Which wards need attention first?** Last 12 months, wards with 300+ complaints. "
                "Score = 60% size of open backlog + 40% open rate (percentile ranks). "
                "Uses the last 12 months only because ward boundaries changed in 2026.")
    wz, wp = [], []
    if sel_cats:
        wz.append(f"category IN ({','.join('?' * len(sel_cats))})"); wp += sel_cats
    if sel_zones:
        wz.append(f"zone IN ({','.join('?' * len(sel_zones))})"); wp += sel_zones
    extra = (" AND " + " AND ".join(wz)) if wz else ""
    wards = q(f"""
      WITH cur AS (
        SELECT zone, ward, count(*) AS complaints, sum((status_group='Open')::INT) AS open_n,
               avg((status_group='Open')::INT) AS open_rate
        FROM g WHERE filed_at >= TIMESTAMP '2025-12-07' AND ward NOT IN ('NON Ward','Unknown') {extra}
        GROUP BY 1, 2 HAVING count(*) >= 300)
      SELECT zone, ward, complaints, open_n, open_rate,
             round(100 * (0.6 * percent_rank() OVER (ORDER BY open_n)
                        + 0.4 * percent_rank() OVER (ORDER BY open_rate))) AS priority_score
      FROM cur ORDER BY priority_score DESC""", wp)
    a, b = st.columns([1, 1])
    fig = px.scatter(wards, x="complaints", y="open_rate", size="open_n", color="priority_score",
                     hover_name="ward", hover_data=["zone", "open_n"], color_continuous_scale="Reds",
                     title="Wards: volume vs share still open (bubble = open complaints)")
    fig.update_layout(yaxis_tickformat=".0%", yaxis_title="still open")
    a.plotly_chart(fig, use_container_width=True)
    top = wards.head(15)[["ward", "zone", "open_n", "open_rate", "priority_score"]]
    b.dataframe(top.style.format({"open_rate": "{:.0%}", "priority_score": "{:.0f}"}),
                use_container_width=True, hide_index=True, height=480)

st.divider()
st.markdown(
    "**Recommendations.** 1) Require a photo or a specific note to close street-light and garbage complaints "
    "(97% and 88% closed with no evidence). 2) Route 'Others' and unmapped ('NON Ward') complaints to a named "
    "triage owner within 48 hours. 3) Clear the 31k complaints open for over 90 days, starting with fallen trees "
    "and road infrastructure. 4) Add pothole crews before August and tree crews before May. "
    "5) Shift field capacity to the top-priority wards, most of them in East Bengaluru (Mahadevapura, K.R. Puram).")
st.caption("Built by Pavan Preetham Mukkunda · SQL (DuckDB) · Python · Streamlit · "
           "[source code](https://github.com/PavanPreethamM/bengaluru-civic-complaints)")
