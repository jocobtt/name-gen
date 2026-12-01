"""
Lazy-loading singleton for the jbrazzy/baby_names HuggingFace dataset.

Provides year-level popularity trend data that is NOT stored in OpenSearch
(the seed script aggregates away the Year column). This module loads the raw
dataset once on first use and caches a grouped DataFrame in memory (~few MB).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import pandas as pd

# Per-name usage before 1970 (SSA national counts); built by scripts/build_pre1970.py
PRE1970_PATH = Path(os.getenv("PRE1970_PATH", Path(__file__).parent / "data" / "pre1970.csv"))
PRE1970_COLUMNS = ["pre_total", "pre_peak_year", "pre_peak_count", "c_early", "c_mid"]


class NameDataset:
    """Per-name popularity statistics, precomputed once from the raw year-level data.

    The raw dataset is ~1M rows, but every consumer only needs a handful of numbers per
    (name, sex). Computing them at load time and discarding the raw frame keeps the
    resident set small (important in a memory-capped container) and makes lookups O(1).
    """

    def __init__(self) -> None:
        self._stats: Optional[pd.DataFrame] = None  # indexed by (Names, Sex); loaded lazily
        self._trend_cache: dict[tuple, dict] = {}
        self._totals: Optional[dict[tuple, int]] = None  # (Name, SEX) -> lifetime count
        self._by_sex: dict[str, dict[str, dict]] = {}    # SEX -> name -> stats row

    def _frame(self) -> pd.DataFrame:
        self._ensure_loaded()
        assert self._stats is not None
        return self._stats

    def _ensure_loaded(self) -> None:
        if self._stats is not None:
            return
        from datasets import load_dataset

        raw = load_dataset("jbrazzy/baby_names", split="train").to_pandas()
        raw["Names"] = raw["Names"].str.title()
        raw["Sex"] = raw["Sex"].str.upper()
        yearly = (
            raw.groupby(["Names", "Sex", "Year"], as_index=False)["Count"].sum()
            .rename(columns={"Count": "count"})
        )
        del raw
        self._stats = self._add_pre1970(self._build_stats(yearly))

    @staticmethod
    def _add_pre1970(stats: pd.DataFrame) -> pd.DataFrame:
        """Join pre-1970 history (the HF data starts in 1970). Names it has no record of get zeros."""
        if PRE1970_PATH.exists():
            pre = pd.read_csv(PRE1970_PATH).set_index(["Names", "Sex"])
            stats = stats.join(pre[PRE1970_COLUMNS])
        else:
            for col in PRE1970_COLUMNS:
                stats[col] = 0.0
        stats[["pre_total", "pre_peak_count", "c_early", "c_mid"]] = (
            stats[["pre_total", "pre_peak_count", "c_early", "c_mid"]].fillna(0.0))
        stats["pre_peak_year"] = stats["pre_peak_year"].fillna(0).astype(int)
        return stats

    @staticmethod
    def _build_stats(yearly: pd.DataFrame) -> pd.DataFrame:
        """One row per (Names, Sex): total/peak/recent counts, years active, and trend."""
        keys = ["Names", "Sex"]
        g = yearly.sort_values(keys + ["Year"]).reset_index(drop=True)
        grp = g.groupby(keys, sort=True)

        out = grp.agg(total_count=("count", "sum"), n_years=("Year", "nunique"))
        # First row holding each group's max count (earliest year wins ties)
        peak = g.loc[grp["count"].idxmax().to_numpy(), keys + ["Year", "count"]].set_index(keys)
        out["peak_year"] = peak["Year"]
        out["peak_count"] = peak["count"]
        # "Recent" = the name's last five recorded years
        out["recent_count"] = g.groupby(keys).tail(5).groupby(keys)["count"].sum()

        # Trend: mean annual count 2015–2019 vs 2010–2014 (each needs ≥ 2 recorded years)
        def window(lo: int, hi: int, tag: str) -> pd.DataFrame:
            w = g[g["Year"].between(lo, hi)].groupby(keys)["count"].agg(["mean", "size"])
            return w.rename(columns={"mean": f"{tag}_avg", "size": f"{tag}_n"})

        out = out.join(window(2015, 2019, "recent")).join(window(2010, 2014, "earlier"))
        known = (out["recent_n"] >= 2) & (out["earlier_n"] >= 2) & (out["earlier_avg"] > 0)
        trend = pd.Series("unknown", index=out.index)
        trend[known & (out["recent_avg"] > out["earlier_avg"] * 1.1)] = "rising"
        trend[known & (out["recent_avg"] < out["earlier_avg"] * 0.9)] = "falling"
        trend[known & (trend == "unknown")] = "stable"
        out["trend"] = trend

        # Shape of the usage curve: first year seen, and mean annual count in three eras
        # (1970s, 1990s, 2015+). Missing years count as zero, so rare names score ~0.
        out["first_year"] = g.groupby(keys)["Year"].min()
        for lo, hi, tag in ((1970, 1979, "c70"), (1990, 1999, "c90"), (2015, 2021, "c20")):
            w = g[g["Year"].between(lo, hi)].groupby(keys)["count"].sum() / (hi - lo + 1)
            out[tag] = w
        out[["c70", "c90", "c20"]] = out[["c70", "c90", "c20"]].fillna(0.0)

        return out[["total_count", "n_years", "peak_year", "peak_count", "recent_count", "trend",
                    "first_year", "c70", "c90", "c20"]]

    def _ensure_totals(self) -> dict[tuple, int]:
        if self._totals is None:
            self._ensure_loaded()
            self._totals = {k: int(v) for k, v in self._frame()["total_count"].items()}
        return self._totals

    def sex_stats(self, sex: str) -> dict[str, dict]:
        """name -> stats row (total_count, peak_year, trend, ...) for one sex, built once."""
        sex_upper = sex.strip().upper()
        if sex_upper not in self._by_sex:
            self._ensure_loaded()
            rows = self._frame().xs(sex_upper, level="Sex")
            self._by_sex[sex_upper] = rows.to_dict("index")
        return self._by_sex[sex_upper]

    def best_stats(self, name: str) -> Optional[dict]:
        """Stats row for whichever sex uses this name more (None if it never appears)."""
        key = name.strip().title()
        found = [r for r in (self.sex_stats(s).get(key) for s in ("F", "M")) if r]
        return max(found, key=lambda r: r["total_count"]) if found else None

    def known_count(self, name: str, sex: str) -> int:
        """Lifetime usage count for name+sex (0 if the name never appears in the data)."""
        return self._ensure_totals().get((name.strip().title(), sex.strip().upper()), 0)

    def names_for(self, sex: str, min_count: int = 0) -> list[tuple[str, int]]:
        """All (name, lifetime_count) for a sex with at least min_count uses, most used first."""
        sex_upper = sex.strip().upper()
        rows = [(n, c) for (n, s), c in self._ensure_totals().items() if s == sex_upper and c >= min_count]
        rows.sort(key=lambda r: r[1], reverse=True)
        return rows

    def get_popular_names(self, sex: str, top_n: int = 30) -> list[str]:
        """Return the top N most-used names for the given sex, by total historical count."""
        return [n for n, _ in self.names_for(sex)[:top_n]]

    def get_trend(self, name: str, sex: str) -> dict:
        """Return popularity trend data for a given name and sex.

        Compares average annual count in 2015–2019 vs 2010–2014 to classify
        the trend as rising, falling, stable, or unknown.

        Args:
            name: The baby name (case-insensitive).
            sex: "M" or "F".

        Returns:
            Dict with keys: name, sex, total_count, peak_year, peak_count,
            trend ("rising"|"falling"|"stable"|"unknown"), recent_count, n_years.
        """
        self._ensure_loaded()

        name_title = name.strip().title()
        sex_upper = sex.strip().upper()

        cache_key = (name_title, sex_upper)
        if cache_key in self._trend_cache:
            return self._trend_cache[cache_key]

        try:
            row = self._frame().loc[(name_title, sex_upper)]
        except KeyError:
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

        result = {
            "name": name_title,
            "sex": sex_upper,
            "total_count": int(row["total_count"]),
            "peak_year": int(row["peak_year"]),
            "peak_count": int(row["peak_count"]),
            "trend": str(row["trend"]),
            "recent_count": int(row["recent_count"]),
            "n_years": int(row["n_years"]),
            "first_year": int(row["first_year"]),
            "c70": float(row["c70"]),
            "c90": float(row["c90"]),
            "c20": float(row["c20"]),
            "pre_total": int(row["pre_total"]),
            "pre_peak_year": int(row["pre_peak_year"]),
            "c_early": float(row["c_early"]),
            "c_mid": float(row["c_mid"]),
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
