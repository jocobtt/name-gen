import pandas as pd

import name_dataset
from name_dataset import NameDataset


def _stats():
    idx = pd.MultiIndex.from_tuples([("Harold", "M"), ("Saylor", "F")], names=["Names", "Sex"])
    return pd.DataFrame({"total_count": [100, 50]}, index=idx)


def test_pre1970_history_is_joined_and_missing_names_get_zero(tmp_path, monkeypatch):
    csv = tmp_path / "pre.csv"
    csv.write_text("Names,Sex,pre_total,pre_peak_year,pre_peak_count,c_early,c_mid\nHarold,M,511625,1924,14153,8038.98,6034.9\n")
    monkeypatch.setattr(name_dataset, "PRE1970_PATH", csv)
    out = NameDataset._add_pre1970(_stats())
    assert out.loc[("Harold", "M"), "pre_peak_year"] == 1924
    assert out.loc[("Harold", "M"), "c_early"] == 8038.98
    assert out.loc[("Saylor", "F"), "pre_total"] == 0 and out.loc[("Saylor", "F"), "pre_peak_year"] == 0


def test_missing_pre1970_file_degrades_to_zeros(tmp_path, monkeypatch):
    monkeypatch.setattr(name_dataset, "PRE1970_PATH", tmp_path / "absent.csv")
    out = NameDataset._add_pre1970(_stats())
    assert (out["c_early"] == 0).all() and (out["pre_peak_year"] == 0).all()
