"""
Dubai Real Estate Intelligence Dashboard

Run:
    cd real-estate-intelligence/
    python3 analysis/compute_area_metrics.py
    python3 analysis/find_undervalued.py
    python3 -m streamlit run dashboard/dashboard.py
"""

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Dubai RE Intelligence",
    page_icon="🏙️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED = PROJECT_ROOT / "data" / "processed"

SIGNAL_COLORS = {
    "Strong Buy": "#00c853",
    "Buy":        "#64dd17",
    "Hold":       "#ffd600",
    "Avoid":      "#d50000",
}
AREA_COLORS = {
    "Dubai Marina":              "#1565c0",
    "Downtown Dubai":            "#ad1457",
    "Palm Jumeirah":             "#00695c",
    "Business Bay":              "#e65100",
    "Jumeirah Beach Residence":  "#4527a0",
}


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

@st.cache_data(ttl=300)
def load_area_metrics() -> tuple[pd.DataFrame, str]:
    path = PROCESSED / "area_metrics.json"
    if not path.exists():
        return pd.DataFrame(), ""
    data = json.loads(path.read_text())
    return pd.DataFrame(data["areas"]), data.get("generated", "")


@st.cache_data(ttl=300)
def load_undervalued() -> tuple[pd.DataFrame, str]:
    path = PROCESSED / "undervalued_alerts.json"
    if not path.exists():
        return pd.DataFrame(), ""
    data = json.loads(path.read_text())
    return pd.DataFrame(data.get("alerts", [])), data.get("generated", "")


@st.cache_data(ttl=300)
def load_investment_scores() -> pd.DataFrame:
    path = PROCESSED / "investment_scores.json"
    if not path.exists():
        return pd.DataFrame()
    data = json.loads(path.read_text())
    return pd.DataFrame(data.get("scores", []))


def run_pipeline():
    scripts = [
        PROJECT_ROOT / "analysis" / "compute_area_metrics.py",
        PROJECT_ROOT / "analysis" / "find_undervalued.py",
    ]
    for script in scripts:
        subprocess.run([sys.executable, str(script)], check=True)
    st.cache_data.clear()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def fmt_aed(v: float) -> str:
    if v >= 1_000_000:
        return f"AED {v/1_000_000:.2f}M"
    if v >= 1_000:
        return f"AED {v/1_000:.0f}K"
    return f"AED {v:,.0f}"


def signal_badge(signal: str) -> str:
    color = SIGNAL_COLORS.get(signal, "#888")
    return f'<span style="background:{color};color:white;padding:3px 10px;border-radius:12px;font-size:0.8em;font-weight:600">{signal}</span>'


# ---------------------------------------------------------------------------
# Sidebar — refresh
# ---------------------------------------------------------------------------

with st.sidebar:
    st.title("Controls")
    if st.button("Refresh Data", type="primary", use_container_width=True):
        with st.spinner("Running pipeline..."):
            try:
                run_pipeline()
                st.success("Done!")
            except Exception as e:
                st.error(f"Error: {e}")

    st.markdown("---")
    st.caption("Data refreshes every 5 min automatically.")

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------

df_areas, generated_date = load_area_metrics()
df_alerts, _ = load_undervalued()
df_scores = load_investment_scores()

data_ready = not df_areas.empty

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

col_title, col_date = st.columns([3, 1])
with col_title:
    st.title("🏙️ Dubai Real Estate Intelligence")
    st.caption("AI-powered investment intelligence for Dubai property market")
with col_date:
    if generated_date:
        st.metric("Last Updated", generated_date)

if not data_ready:
    st.warning(
        "No data found. Click **Refresh Data** in the sidebar, or run:\n\n"
        "```bash\n"
        "python3 analysis/compute_area_metrics.py\n"
        "python3 analysis/find_undervalued.py\n"
        "```"
    )
    st.stop()

# ---------------------------------------------------------------------------
# Tab layout
# ---------------------------------------------------------------------------

tab_overview, tab_areas, tab_deals, tab_report = st.tabs(
    ["Overview", "Areas", "Deals", "Report"]
)

# ============================================================
# TAB 1 — OVERVIEW
# ============================================================
with tab_overview:

    # KPI row
    top = df_areas.iloc[0] if not df_areas.empty else {}
    kpi1, kpi2, kpi3, kpi4 = st.columns(4)

    with kpi1:
        st.metric("Top Area", top.get("area", "—"))
    with kpi2:
        score = top.get("investment_score", 0)
        st.metric("Top Score", f"{score:.0f} / 100")
    with kpi3:
        n_alerts = len(df_alerts)
        st.metric("Undervalued Alerts", n_alerts)
    with kpi4:
        n_areas = len(df_areas)
        st.metric("Areas Tracked", n_areas)

    st.markdown("---")

    # Investment score ranking bar chart
    if not df_scores.empty:
        st.subheader("Investment Score Ranking")
        fig = go.Figure()
        for _, row in df_scores.iterrows():
            color = SIGNAL_COLORS.get(row["signal"], "#888")
            area_color = AREA_COLORS.get(row["area"], "#555")
            fig.add_trace(go.Bar(
                x=[row["investment_score"]],
                y=[row["area"]],
                orientation="h",
                marker_color=area_color,
                text=f"{row['investment_score']:.0f}  {row['signal']}",
                textposition="inside",
                name=row["area"],
                showlegend=False,
                hovertemplate=(
                    f"<b>{row['area']}</b><br>"
                    f"Score: {row['investment_score']:.0f}<br>"
                    f"Yield: {row['yield_pct']:.1f}%<br>"
                    f"YoY Growth: {row['growth_yoy']:.1f}%<br>"
                    f"Signal: {row['signal']}"
                    "<extra></extra>"
                ),
            ))
        fig.update_layout(
            xaxis=dict(range=[0, 100], title="Investment Score"),
            yaxis=dict(autorange="reversed"),
            height=320,
            margin=dict(l=10, r=10, t=10, b=10),
            plot_bgcolor="#0e1117",
            paper_bgcolor="#0e1117",
            font=dict(color="white"),
        )
        st.plotly_chart(fig, use_container_width=True)

    # Top 3 areas cards
    st.subheader("Top 3 Areas This Week")
    cols = st.columns(min(3, len(df_areas)))
    for i, col in enumerate(cols):
        if i >= len(df_areas):
            break
        row = df_areas.iloc[i]
        with col:
            signal = row.get("signal", "Hold")
            color = SIGNAL_COLORS.get(signal, "#888")
            st.markdown(
                f"""
                <div style="border:1px solid {color};border-radius:10px;padding:16px;background:#1a1a2e">
                  <h4 style="margin:0;color:{color}">#{int(row['rank'])} {row['area']}</h4>
                  <p style="margin:6px 0 0;font-size:1.6em;font-weight:700">{row['investment_score']:.0f}<small style="font-size:0.5em;color:#aaa">/100</small></p>
                  <hr style="border-color:#333;margin:8px 0">
                  <p style="margin:2px 0;color:#ccc">Yield: <b>{row['yield_pct']:.1f}%</b></p>
                  <p style="margin:2px 0;color:#ccc">YoY Growth: <b>+{row['growth_yoy']:.1f}%</b></p>
                  <p style="margin:2px 0;color:#ccc">Avg Price: <b>{fmt_aed(row['avg_sale_price'])}</b></p>
                  <p style="margin:8px 0 0"><span style="background:{color};color:white;padding:3px 12px;border-radius:20px;font-size:0.8em">{signal}</span></p>
                </div>
                """,
                unsafe_allow_html=True,
            )


# ============================================================
# TAB 2 — AREAS
# ============================================================
with tab_areas:
    st.subheader("Area Comparison")

    if not df_areas.empty:
        # Yield vs Growth scatter
        fig_scatter = px.scatter(
            df_areas,
            x="growth_yoy",
            y="yield_pct",
            size="investment_score",
            color="area",
            color_discrete_map=AREA_COLORS,
            text="area",
            labels={"growth_yoy": "YoY Growth (%)", "yield_pct": "Rental Yield (%)"},
            title="Yield vs. Growth — bubble size = investment score",
            size_max=60,
        )
        fig_scatter.update_traces(textposition="top center")
        fig_scatter.update_layout(
            height=420,
            plot_bgcolor="#0e1117",
            paper_bgcolor="#0e1117",
            font=dict(color="white"),
            showlegend=False,
        )
        st.plotly_chart(fig_scatter, use_container_width=True)

        # Radar chart — per-area score breakdown
        st.subheader("Score Breakdown by Area")
        categories = ["Yield Score", "Growth Score", "Liquidity Score"]
        fig_radar = go.Figure()
        for _, row in df_areas.iterrows():
            color = AREA_COLORS.get(row["area"], "#888")
            vals = [row["yield_score"], row["growth_score"], row["liquidity_score"]]
            fig_radar.add_trace(go.Scatterpolar(
                r=vals + [vals[0]],
                theta=categories + [categories[0]],
                fill="toself",
                name=row["area"],
                line=dict(color=color),
            ))
        fig_radar.update_layout(
            polar=dict(
                radialaxis=dict(visible=True, range=[0, 100]),
                bgcolor="#1a1a2e",
            ),
            height=440,
            plot_bgcolor="#0e1117",
            paper_bgcolor="#0e1117",
            font=dict(color="white"),
            legend=dict(orientation="h", y=-0.15),
        )
        st.plotly_chart(fig_radar, use_container_width=True)

        # Detail table
        st.subheader("Full Area Metrics")
        display = df_areas[[
            "rank", "area", "investment_score", "signal",
            "avg_sale_price", "avg_sale_psf", "yield_pct",
            "growth_yoy", "avg_annual_rent", "transactions"
        ]].copy()
        display.columns = [
            "Rank", "Area", "Score", "Signal",
            "Avg Sale Price", "Avg AED/sqft", "Yield %",
            "Growth YoY %", "Avg Annual Rent", "Transactions"
        ]
        display["Avg Sale Price"] = display["Avg Sale Price"].apply(lambda v: fmt_aed(v))
        display["Avg Annual Rent"] = display["Avg Annual Rent"].apply(lambda v: fmt_aed(v))
        display["Avg AED/sqft"]  = display["Avg AED/sqft"].apply(lambda v: f"AED {v:,.0f}")
        display["Yield %"]       = display["Yield %"].apply(lambda v: f"{v:.1f}%")
        display["Growth YoY %"]  = display["Growth YoY %"].apply(lambda v: f"+{v:.1f}%")
        display["Score"]         = display["Score"].apply(lambda v: f"{v:.0f}")
        st.dataframe(display, use_container_width=True, hide_index=True)


# ============================================================
# TAB 3 — DEALS (Undervalued Alerts)
# ============================================================
with tab_deals:
    st.subheader("Undervalued Opportunities")

    if df_alerts.empty:
        st.info(
            "No undervalued alerts found. "
            "Run the pipeline with real listings data to see deal alerts."
        )
    else:
        # Summary metrics
        strong = df_alerts[df_alerts["signal"] == "Strong Buy"]
        buy    = df_alerts[df_alerts["signal"] == "Buy"]
        m1, m2, m3 = st.columns(3)
        m1.metric("Total Alerts",   len(df_alerts))
        m2.metric("Strong Buy",     len(strong))
        m3.metric("Buy",            len(buy))

        st.markdown("---")

        # Alert cards
        for _, row in df_alerts.iterrows():
            signal  = row.get("signal", "Buy")
            color   = SIGNAL_COLORS.get(signal, "#888")
            gap     = row.get("price_gap_pct", 0)
            listing_psf = row.get("price_per_sqft", 0)
            area_psf    = row.get("avg_sale_psf", 0)
            price       = row.get("price", 0)

            with st.container():
                st.markdown(
                    f"""
                    <div style="border-left:4px solid {color};padding:12px 16px;
                                background:#1a1a2e;border-radius:0 8px 8px 0;margin-bottom:12px">
                      <div style="display:flex;justify-content:space-between;align-items:center">
                        <h4 style="margin:0;color:white">{row.get('title','Listing')}</h4>
                        <span style="background:{color};color:white;padding:3px 12px;
                                     border-radius:20px;font-size:0.85em;font-weight:700">{signal}</span>
                      </div>
                      <p style="margin:4px 0 0;color:#aaa">{row.get('area','')} · {row.get('source','')}</p>
                      <div style="display:flex;gap:24px;margin-top:10px">
                        <div><p style="margin:0;color:#aaa;font-size:0.8em">PRICE</p>
                             <p style="margin:0;font-weight:600;color:white">{fmt_aed(price)}</p></div>
                        <div><p style="margin:0;color:#aaa;font-size:0.8em">LISTING AED/SQFT</p>
                             <p style="margin:0;font-weight:600;color:white">AED {listing_psf:,.0f}</p></div>
                        <div><p style="margin:0;color:#aaa;font-size:0.8em">AREA AVG AED/SQFT</p>
                             <p style="margin:0;font-weight:600;color:white">AED {area_psf:,.0f}</p></div>
                        <div><p style="margin:0;color:#aaa;font-size:0.8em">DISCOUNT</p>
                             <p style="margin:0;font-weight:700;color:{color}">-{gap:.1f}%</p></div>
                      </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        # Bar chart: discount by listing
        if "title" in df_alerts.columns:
            fig_bars = px.bar(
                df_alerts.head(10),
                x="price_gap_pct",
                y="title",
                orientation="h",
                color="signal",
                color_discrete_map=SIGNAL_COLORS,
                labels={"price_gap_pct": "Discount vs Area Avg (%)", "title": ""},
                title="Top Undervalued Listings — Discount %",
            )
            fig_bars.update_layout(
                height=350,
                yaxis=dict(autorange="reversed"),
                plot_bgcolor="#0e1117",
                paper_bgcolor="#0e1117",
                font=dict(color="white"),
            )
            st.plotly_chart(fig_bars, use_container_width=True)


# ============================================================
# TAB 4 — REPORT
# ============================================================
with tab_report:
    st.subheader("Weekly Market Report")

    # Check for generated markdown report
    report_files = sorted((PROJECT_ROOT / "reports").glob("*.md"), reverse=True)
    if report_files:
        latest = report_files[0]
        st.caption(f"Report: {latest.name}")
        st.markdown(latest.read_text())
    else:
        # Auto-generate a live summary from loaded data
        if not df_areas.empty:
            top3 = df_areas.head(3)
            lines = [
                "## Dubai Real Estate — Weekly Intelligence Report",
                f"**Date:** {generated_date}\n",
                "### Investment Ranking\n",
                "| Rank | Area | Score | Signal | Yield | YoY Growth |",
                "|------|------|-------|--------|-------|------------|",
            ]
            for _, row in df_areas.iterrows():
                lines.append(
                    f"| #{int(row['rank'])} | {row['area']} | {row['investment_score']:.0f} | "
                    f"{row['signal']} | {row['yield_pct']:.1f}% | +{row['growth_yoy']:.1f}% |"
                )
            lines.append("\n### Top 3 Areas\n")
            for _, row in top3.iterrows():
                lines.append(
                    f"**{row['area']}** — Score {row['investment_score']:.0f}/100 · "
                    f"Yield {row['yield_pct']:.1f}% · Growth +{row['growth_yoy']:.1f}% · "
                    f"Avg {fmt_aed(row['avg_sale_price'])}\n"
                )
            if not df_alerts.empty:
                lines.append(f"\n### Undervalued Alerts ({len(df_alerts)} found)\n")
                for _, row in df_alerts.iterrows():
                    lines.append(
                        f"- **{row.get('area','')}** — {row.get('title','')} — "
                        f"Discount {row.get('price_gap_pct',0):.1f}% — {row.get('signal','')}"
                    )
            report_text = "\n".join(lines)
            st.markdown(report_text)

            # Download button
            st.download_button(
                "Download Report",
                data=report_text,
                file_name=f"dubai_re_report_{generated_date}.md",
                mime="text/markdown",
            )
        else:
            st.info("No data available. Refresh data first.")
