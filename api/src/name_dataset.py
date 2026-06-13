"""
Lazy-loading singleton for the jbrazzy/baby_names HuggingFace dataset.

Provides year-level popularity trend data that is NOT stored in OpenSearch
(the seed script aggregates away the Year column). This module loads the raw
dataset once on first use and caches a grouped DataFrame in memory (~few MB).
"""

from __future__ import annotations

from typing import Optional

import pandas as pd


class NameDataset:
    def __init__(self) -> None:
        self._df: Optional[pd.DataFrame] = None  # loaded lazily
        self._trend_cache: dict[tuple, dict] = {}

    def _ensure_loaded(self) -> None:
        if self._df is not None:
            return
        from datasets import load_dataset

        raw = load_dataset("jbrazzy/baby_names", split="train").to_pandas()
        # Group by name + sex + year, sum count (in case of duplicates within a year)
        self._df = (
            raw.groupby(["Names", "Sex", "Year"], as_index=False)
            .agg(count=("Count", "sum"))
        )

    def get_popular_names(self, sex: str, top_n: int = 30) -> list[str]:
        """Return the top N most-used names for the given sex, by total historical count."""
        self._ensure_loaded()
        sex_upper = sex.strip().upper()
        agg = (
            self._df[self._df["Sex"].str.upper() == sex_upper]
            .groupby("Names", as_index=False)["count"].sum()
            .sort_values("count", ascending=False)
            .head(top_n)
        )
        return agg["Names"].tolist()

    def get_trend(self, name: str, sex: str) -> dict:
        """Return popularity trend data for a given name and sex.

        Compares average annual count in 2015–2019 vs 2010–2014 to classify
        the trend as rising, falling, stable, or unknown.

        Args:
            name: The baby name (case-insensitive).
            sex: "M" or "F".

        Returns:
            Dict with keys: name, sex, total_count, peak_year, peak_count,
            trend ("rising"|"falling"|"stable"|"unknown"), recent_count.
        """
        self._ensure_loaded()

        name_title = name.strip().title()
        sex_upper = sex.strip().upper()

        cache_key = (name_title, sex_upper)
        if cache_key in self._trend_cache:
            return self._trend_cache[cache_key]

        subset = self._df[
            (self._df["Names"].str.title() == name_title)
            & (self._df["Sex"].str.upper() == sex_upper)
        ]

        if subset.empty:
            return {
                "name": name_title,
                "sex": sex_upper,
                "total_count": 0,
                "peak_year": None,
                "peak_count": 0,
                "trend": "unknown",
                "recent_count": 0,
                "note": "Name not found in dataset",
            }

        total_count = int(subset["count"].sum())
        peak_row = subset.loc[subset["count"].idxmax()]
        peak_year = int(peak_row["Year"])
        peak_count = int(peak_row["count"])

        # Last 5 years in the dataset for "recent" (dynamically determined)
        all_years = sorted(subset["Year"].unique())
        recent_years = all_years[-5:] if len(all_years) >= 5 else all_years
        recent_count = int(subset[subset["Year"].isin(recent_years)]["count"].sum())

        # Trend: compare 2015–2019 vs 2010–2014 averages
        recent_window = subset[subset["Year"].between(2015, 2019)]["count"]
        earlier_window = subset[subset["Year"].between(2010, 2014)]["count"]

        if len(recent_window) < 2 or len(earlier_window) < 2:
            trend = "unknown"
        else:
            recent_avg = recent_window.mean()
            earlier_avg = earlier_window.mean()
            if earlier_avg == 0:
                trend = "unknown"
            elif recent_avg > earlier_avg * 1.1:
                trend = "rising"
            elif recent_avg < earlier_avg * 0.9:
                trend = "falling"
            else:
                trend = "stable"

        result = {
            "name": name_title,
            "sex": sex_upper,
            "total_count": total_count,
            "peak_year": peak_year,
            "peak_count": peak_count,
            "trend": trend,
            "recent_count": recent_count,
        }
        self._trend_cache[cache_key] = result
        return result


_instance: Optional[NameDataset] = None


def get_name_dataset() -> NameDataset:
    """Return the module-level NameDataset singleton (lazy-initialized)."""
    global _instance
    if _instance is None:
        _instance = NameDataset()
    return _instance
