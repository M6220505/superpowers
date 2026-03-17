"""
Undervalued property detector.

Compares each listing's price-per-sqft against the area average.
Flags listings where the gap exceeds threshold as investment opportunities.

Reads:
  data/processed/area_metrics.json       — computed by compute_area_metrics.py
  data/processed/listings_cleaned_*.jsonl  OR  data/processed/listings_enriched.json

Writes:
  data/processed/undervalued_alerts.json

Signal thresholds:
  gap >= 25% → Strong Buy
  gap >= 15% → Buy

Run:
    python3 analysis/compute_area_metrics.py   # first
    python3 analysis/find_undervalued.py
"""

import json
import glob
from datetime import date
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROCESSED = PROJECT_ROOT / "data" / "processed"

# Seed listings used when no real scraped data exists yet.
# Intentionally includes some below-market entries to demonstrate alerts.
SEED_LISTINGS = [
    # Dubai Marina — mix of fair and undervalued
    {"area": "Dubai Marina", "title": "1BR Marina View", "price": 1_550_000, "price_per_sqft": 1_410, "bedrooms": 1, "size_sqft": 1_099, "source": "PropertyFinder", "url": "https://example.com/1"},
    {"area": "Dubai Marina", "title": "2BR Waterfront",  "price": 2_100_000, "price_per_sqft": 1_850, "bedrooms": 2, "size_sqft": 1_135, "source": "Bayut",          "url": "https://example.com/2"},
    {"area": "Dubai Marina", "title": "Studio Marina",   "price":   900_000, "price_per_sqft": 1_530, "bedrooms": 0, "size_sqft":   588, "source": "Dubizzle",       "url": "https://example.com/3"},
    # Downtown Dubai — one clear undervalued
    {"area": "Downtown Dubai", "title": "1BR Burj View",   "price": 2_850_000, "price_per_sqft": 1_900, "bedrooms": 1, "size_sqft": 1_500, "source": "PropertyFinder", "url": "https://example.com/4"},
    {"area": "Downtown Dubai", "title": "2BR Opera Dist.", "price": 5_200_000, "price_per_sqft": 2_600, "bedrooms": 2, "size_sqft": 2_000, "source": "Bayut",          "url": "https://example.com/5"},
    {"area": "Downtown Dubai", "title": "Studio Address",  "price": 1_400_000, "price_per_sqft": 1_750, "bedrooms": 0, "size_sqft":   800, "source": "Dubizzle",       "url": "https://example.com/6"},
    # Palm Jumeirah — premium, mostly fair
    {"area": "Palm Jumeirah", "title": "2BR Frond Villa",  "price": 6_200_000, "price_per_sqft": 2_300, "bedrooms": 2, "size_sqft": 2_696, "source": "PropertyFinder", "url": "https://example.com/7"},
    {"area": "Palm Jumeirah", "title": "4BR Signature",    "price":14_000_000, "price_per_sqft": 3_100, "bedrooms": 4, "size_sqft": 4_516, "source": "Bayut",          "url": "https://example.com/8"},
    {"area": "Palm Jumeirah", "title": "3BR Sea View",     "price": 7_200_000, "price_per_sqft": 2_250, "bedrooms": 3, "size_sqft": 3_200, "source": "Dubizzle",       "url": "https://example.com/9"},
    # Business Bay — strong undervalued signal
    {"area": "Business Bay", "title": "1BR Canal View",    "price": 1_050_000, "price_per_sqft": 1_312, "bedrooms": 1, "size_sqft":   800, "source": "PropertyFinder", "url": "https://example.com/10"},
    {"area": "Business Bay", "title": "2BR Executive",     "price": 2_100_000, "price_per_sqft": 1_700, "bedrooms": 2, "size_sqft": 1_235, "source": "Bayut",          "url": "https://example.com/11"},
    {"area": "Business Bay", "title": "Studio Bay Central","price":   700_000, "price_per_sqft": 1_360, "bedrooms": 0, "size_sqft":   515, "source": "Dubizzle",       "url": "https://example.com/12"},
    # JBR — mix
    {"area": "Jumeirah Beach Residence", "title": "2BR Beachfront",  "price": 2_800_000, "price_per_sqft": 2_100, "bedrooms": 2, "size_sqft": 1_333, "source": "PropertyFinder", "url": "https://example.com/13"},
    {"area": "Jumeirah Beach Residence", "title": "1BR JBR Walk",    "price": 1_650_000, "price_per_sqft": 1_680, "bedrooms": 1, "size_sqft":   982, "source": "Bayut",          "url": "https://example.com/14"},
    {"area": "Jumeirah Beach Residence", "title": "3BR Sea View",    "price": 4_100_000, "price_per_sqft": 2_200, "bedrooms": 3, "size_sqft": 1_864, "source": "Dubizzle",       "url": "https://example.com/15"},
]


def _load_listings(processed_dir: Path) -> pd.DataFrame:
    # Prefer enriched JSON
    enriched = processed_dir / "listings_enriched.json"
    if enriched.exists() and enriched.stat().st_size > 10:
        print(f"  Loading {enriched.name}")
        return pd.read_json(enriched)

    # Fall back to cleaned JSONL files
    jsonl_files = sorted(processed_dir.glob("listings_cleaned_*.jsonl"))
    if jsonl_files:
        frames = []
        for f in jsonl_files:
            records = [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
            if records:
                frames.append(pd.DataFrame(records))
        if frames:
            df = pd.concat(frames, ignore_index=True)
            print(f"  Loaded {len(df)} listings from {len(jsonl_files)} JSONL file(s)")
            return df

    print("  No listings data found — using seed listings")
    return pd.DataFrame(SEED_LISTINGS)


def _load_area_metrics(processed_dir: Path) -> pd.DataFrame:
    metrics_path = processed_dir / "area_metrics.json"
    if not metrics_path.exists():
        raise FileNotFoundError(
            "area_metrics.json not found. "
            "Run: python3 analysis/compute_area_metrics.py first."
        )
    data = json.loads(metrics_path.read_text())
    return pd.DataFrame(data["areas"])


def find_undervalued(processed_dir: Path = PROCESSED) -> list[dict]:
    processed_dir.mkdir(parents=True, exist_ok=True)

    listings = _load_listings(processed_dir)
    areas = _load_area_metrics(processed_dir)

    # Merge area average PSF into listings
    df = listings.merge(
        areas[["area", "avg_sale_psf"]],
        on="area",
        how="left",
    )

    # Drop listings without PSF data
    df = df.dropna(subset=["price_per_sqft", "avg_sale_psf"])
    df = df[df["price_per_sqft"] > 0]

    # Compute gap: how much cheaper vs area average
    df["price_gap_pct"] = (
        (df["avg_sale_psf"] - df["price_per_sqft"]) / df["avg_sale_psf"] * 100
    ).round(1)

    # Filter to undervalued only
    alerts = df[df["price_gap_pct"] >= 15].copy()
    alerts = alerts.sort_values("price_gap_pct", ascending=False)

    def signal(gap: float) -> str:
        if gap >= 25:  return "Strong Buy"
        return "Buy"

    alerts["signal"] = alerts["price_gap_pct"].apply(signal)
    alerts["generated"] = date.today().isoformat()

    # Select output columns (handle optional fields gracefully)
    keep = ["area", "title", "price", "price_per_sqft", "avg_sale_psf",
            "price_gap_pct", "signal", "bedrooms", "size_sqft", "source",
            "url", "generated"]
    keep = [c for c in keep if c in alerts.columns]
    alerts = alerts[keep]

    records = alerts.to_dict(orient="records")

    out_path = processed_dir / "undervalued_alerts.json"
    with open(out_path, "w") as f:
        json.dump(
            {"generated": date.today().isoformat(), "count": len(records), "alerts": records},
            f, indent=2
        )
    print(f"  Saved {out_path}  ({len(records)} alerts)")
    return records


if __name__ == "__main__":
    print("Finding undervalued opportunities...")
    alerts = find_undervalued()
    if alerts:
        print(f"\n{len(alerts)} undervalued listing(s) found:\n")
        for a in alerts:
            gap = a["price_gap_pct"]
            print(f"  [{a['signal']}] {a['area']} — {a.get('title', 'N/A')}")
            print(f"    Price/sqft: AED {a['price_per_sqft']:,.0f}  |  Area avg: AED {a['avg_sale_psf']:,.0f}  |  Gap: {gap:.1f}%\n")
    else:
        print("No undervalued listings found with current data.")
    print("Done.")
