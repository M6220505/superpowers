"""
Compute per-area investment metrics and scores.

Reads:
  data/processed/sales_data.json   — transaction records
  data/processed/rent_data.json    — rental records

Writes:
  data/processed/area_metrics.json
  data/processed/investment_scores.json

If real data files are absent, seeds with representative Dubai market
baseline data so the dashboard and downstream scripts work immediately.

Run:
    python3 analysis/compute_area_metrics.py
"""

import json
from datetime import date
from pathlib import Path

import pandas as pd

# ---------------------------------------------------------------------------
# Paths (relative to project root — run from real-estate-intelligence/)
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED = PROJECT_ROOT / "data" / "processed"


# ---------------------------------------------------------------------------
# Baseline seed data (representative Dubai market figures, 2025)
# Used only when real data files are not present.
# ---------------------------------------------------------------------------
SEED_SALES = [
    # area, price, price_per_sqft, growth_yoy
    {"area": "Dubai Marina",            "price": 2_100_000, "price_per_sqft": 1_850, "growth_yoy": 12.4},
    {"area": "Dubai Marina",            "price": 3_400_000, "price_per_sqft": 1_920, "growth_yoy": 12.4},
    {"area": "Dubai Marina",            "price": 1_650_000, "price_per_sqft": 1_780, "growth_yoy": 12.4},
    {"area": "Downtown Dubai",          "price": 3_800_000, "price_per_sqft": 2_450, "growth_yoy": 18.1},
    {"area": "Downtown Dubai",          "price": 5_200_000, "price_per_sqft": 2_600, "growth_yoy": 18.1},
    {"area": "Downtown Dubai",          "price": 2_900_000, "price_per_sqft": 2_380, "growth_yoy": 18.1},
    {"area": "Palm Jumeirah",           "price": 8_500_000, "price_per_sqft": 2_900, "growth_yoy": 22.3},
    {"area": "Palm Jumeirah",           "price": 14_000_000,"price_per_sqft": 3_100, "growth_yoy": 22.3},
    {"area": "Palm Jumeirah",           "price": 6_200_000, "price_per_sqft": 2_750, "growth_yoy": 22.3},
    {"area": "Business Bay",            "price": 1_450_000, "price_per_sqft": 1_620, "growth_yoy": 15.7},
    {"area": "Business Bay",            "price": 2_100_000, "price_per_sqft": 1_700, "growth_yoy": 15.7},
    {"area": "Business Bay",            "price": 1_200_000, "price_per_sqft": 1_550, "growth_yoy": 15.7},
    {"area": "Jumeirah Beach Residence","price": 2_800_000, "price_per_sqft": 2_100, "growth_yoy": 10.2},
    {"area": "Jumeirah Beach Residence","price": 4_100_000, "price_per_sqft": 2_200, "growth_yoy": 10.2},
    {"area": "Jumeirah Beach Residence","price": 2_200_000, "price_per_sqft": 2_050, "growth_yoy": 10.2},
]

SEED_RENTS = [
    # area, annual_rent, rent_per_sqft
    {"area": "Dubai Marina",            "annual_rent": 115_000, "rent_per_sqft": 101},
    {"area": "Dubai Marina",            "annual_rent": 185_000, "rent_per_sqft": 108},
    {"area": "Downtown Dubai",          "annual_rent": 200_000, "rent_per_sqft": 130},
    {"area": "Downtown Dubai",          "annual_rent": 280_000, "rent_per_sqft": 140},
    {"area": "Palm Jumeirah",           "annual_rent": 380_000, "rent_per_sqft": 130},
    {"area": "Palm Jumeirah",           "annual_rent": 600_000, "rent_per_sqft": 135},
    {"area": "Business Bay",            "annual_rent": 95_000,  "rent_per_sqft": 106},
    {"area": "Business Bay",            "annual_rent": 140_000, "rent_per_sqft": 112},
    {"area": "Jumeirah Beach Residence","annual_rent": 155_000, "rent_per_sqft": 117},
    {"area": "Jumeirah Beach Residence","annual_rent": 230_000, "rent_per_sqft": 125},
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def normalize_score(series: pd.Series) -> pd.Series:
    lo, hi = series.min(), series.max()
    if hi == lo:
        return pd.Series([50.0] * len(series), index=series.index)
    return ((series - lo) / (hi - lo) * 100).fillna(0)


def load_or_seed(path: Path, seed: list[dict]) -> pd.DataFrame:
    if path.exists() and path.stat().st_size > 10:
        print(f"  Loading {path.name}")
        return pd.read_json(path)
    print(f"  {path.name} not found — using seed data")
    return pd.DataFrame(seed)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def compute(processed_dir: Path = PROCESSED) -> dict:
    processed_dir.mkdir(parents=True, exist_ok=True)

    sales = load_or_seed(processed_dir / "sales_data.json", SEED_SALES)
    rents = load_or_seed(processed_dir / "rent_data.json", SEED_RENTS)

    sales_grouped = (
        sales.groupby("area")
        .agg(
            avg_sale_price=("price", "mean"),
            avg_sale_psf=("price_per_sqft", "mean"),
            transactions=("price", "count"),
            growth_yoy=("growth_yoy", "mean"),
        )
        .reset_index()
    )

    rent_grouped = (
        rents.groupby("area")
        .agg(
            avg_annual_rent=("annual_rent", "mean"),
            avg_rent_psf=("rent_per_sqft", "mean"),
        )
        .reset_index()
    )

    df = sales_grouped.merge(rent_grouped, on="area", how="left")

    df["yield_pct"] = (df["avg_annual_rent"] / df["avg_sale_price"] * 100).round(2)
    df["yield_score"]     = normalize_score(df["yield_pct"])
    df["growth_score"]    = normalize_score(df["growth_yoy"])
    df["liquidity_score"] = normalize_score(df["transactions"])

    df["investment_score"] = (
        df["yield_score"]     * 0.4
        + df["growth_score"]    * 0.4
        + df["liquidity_score"] * 0.2
    ).round(1)

    # Signal labels
    def signal(score: float) -> str:
        if score >= 75:  return "Strong Buy"
        if score >= 55:  return "Buy"
        if score >= 35:  return "Hold"
        return "Avoid"

    df["signal"] = df["investment_score"].apply(signal)
    df = df.sort_values("investment_score", ascending=False).reset_index(drop=True)
    df["rank"] = df.index + 1

    # Round numerics for readability
    for col in ["avg_sale_price", "avg_sale_psf", "avg_annual_rent", "avg_rent_psf",
                "yield_score", "growth_score", "liquidity_score"]:
        df[col] = df[col].round(0)

    records = df.to_dict(orient="records")

    # Write area_metrics.json
    metrics_path = processed_dir / "area_metrics.json"
    with open(metrics_path, "w") as f:
        json.dump({"generated": date.today().isoformat(), "areas": records}, f, indent=2)
    print(f"  Saved {metrics_path}")

    # Write investment_scores.json (compact ranking)
    scores = [
        {
            "rank": r["rank"],
            "area": r["area"],
            "investment_score": r["investment_score"],
            "signal": r["signal"],
            "yield_pct": r["yield_pct"],
            "growth_yoy": r["growth_yoy"],
        }
        for r in records
    ]
    scores_path = processed_dir / "investment_scores.json"
    with open(scores_path, "w") as f:
        json.dump({"generated": date.today().isoformat(), "scores": scores}, f, indent=2)
    print(f"  Saved {scores_path}")

    return {"areas": records, "scores": scores}


if __name__ == "__main__":
    print("Computing area metrics...")
    result = compute()
    print(f"\nTop areas:")
    for s in result["scores"]:
        print(f"  #{s['rank']} {s['area']:<30} score={s['investment_score']:5.1f}  {s['signal']}")
    print("\nDone.")
