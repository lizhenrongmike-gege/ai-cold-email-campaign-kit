from lib.draft import ContactRecord, load_worklist
from lib.enrich.jd import backfill_jd_text


def test_contactrecord_has_jd_text():
    assert "jd_text" in {f for f in ContactRecord.__dataclass_fields__}


def test_backfill_joins_description_by_dedupe_key(tmp_path):
    out = tmp_path / "contacts_with_jd.csv"
    n = backfill_jd_text(
        "tests/fixtures/contacts_no_jd.csv",
        "tests/fixtures/signals_filtered_sample.csv",
        out,
    )
    assert n == 1
    rows = load_worklist(out)
    assert rows[0].company == "Acme AI"
    assert "eval" in rows[0].jd_text.lower()   # description was joined in
