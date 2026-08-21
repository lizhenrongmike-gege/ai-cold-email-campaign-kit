from lib import daily
from lib.exporters import write_xlsx, read_rows

COLS = ["fit_label", "track", "source", "company", "title", "signal_url"]


def _roles(out_root, src, day, rows):
    write_xlsx(rows, out_root / src / f"roles-{day}.xlsx", COLS)


def test_merge_consolidates_present_channels_and_skips_missing(tmp_path):
    day = "2026-07-26"
    _roles(tmp_path, "linkedin", day, [
        {"fit_label": "strong", "track": "gtm_eng", "source": "apify_linkedin",
         "company": "A", "title": "Growth Eng", "signal_url": "https://li/1"}])
    _roles(tmp_path, "yc", day, [
        {"fit_label": "possible", "track": "ai_eng", "source": "yc_waas",
         "company": "B", "title": "AI Eng", "signal_url": "https://yc/2"},
        {"fit_label": "strong", "track": "ai_eng", "source": "yc_waas",
         "company": "C", "title": "Founding Eng", "signal_url": "https://yc/3"}])
    # ashby folder has no roles file for this day -> should be skipped, not error

    out_path, counts = daily.merge_daily(day=day, out_root=tmp_path)

    assert out_path == tmp_path / "daily" / f"roles-{day}.xlsx"
    assert counts == {"linkedin": 1, "ashby": None, "yc": 2}
    merged = read_rows(out_path)
    assert len(merged) == 3
    assert {r["source"] for r in merged} == {"apify_linkedin", "yc_waas"}
    assert list(merged[0].keys()) == COLS          # column order preserved from first channel


def test_merge_returns_none_when_no_channels_ran(tmp_path):
    out_path, counts = daily.merge_daily(day="2026-07-26", out_root=tmp_path)
    assert out_path is None
    assert all(v is None for v in counts.values())
