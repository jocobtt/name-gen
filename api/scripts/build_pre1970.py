"""Build src/data/pre1970.csv: per-name usage before 1970, which the HF dataset (1970-2021) lacks.

Source: US Social Security Administration national baby-name counts, 1880 onward. ssa.gov blocks
scripted downloads, so this reads the identical data as republished in the `babynames` R package
(https://github.com/hadley/babynames, data/babynames.rda). On the 1970-2017 overlap its counts
equal the HF dataset's in 96% of name-year cells and differ by at most 1 in the rest.

Usage (from api/):
    uv run --with pyreadr python scripts/build_pre1970.py path/to/babynames.rda
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

OUT = Path(__file__).resolve().parent.parent / "src" / "data" / "pre1970.csv"
MIN_TOTAL = 200      # drop names used < 200 times before 1970: they can't be told apart from noise


def main(path: str) -> None:
    import pyreadr

    df = pyreadr.read_r(path)["babynames"]
    df = df[df["year"] < 1970].copy()
    df["year"] = df["year"].astype(int)
    df["Names"] = df["name"].str.title()
    df["Sex"] = df["sex"].str.upper()
    g = df.groupby(["Names", "Sex", "year"], as_index=False)["n"].sum()
    keys = ["Names", "Sex"]
    grp = g.groupby(keys)

    out = grp.agg(pre_total=("n", "sum"))
    peak = g.loc[grp["n"].idxmax().to_numpy(), keys + ["year", "n"]].set_index(keys)
    out["pre_peak_year"], out["pre_peak_count"] = peak["year"], peak["n"]
    # Mean annual count over eras; years with no records count as zero
    for lo, hi, tag in ((1900, 1939, "c_early"), (1940, 1969, "c_mid")):
        w = g[g["year"].between(lo, hi)].groupby(keys)["n"].sum() / (hi - lo + 1)
        out[tag] = w.round(2)
    out = out.fillna({"c_early": 0.0, "c_mid": 0.0})
    out = out[out["pre_total"] >= MIN_TOTAL].reset_index()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False)
    print(f"wrote {OUT} ({len(out)} names, {OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main(sys.argv[1])
