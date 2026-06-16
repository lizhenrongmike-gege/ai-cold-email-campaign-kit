import csv
from lib.contract import HiringSignal, compute_dedupe_key
from lib import discovery


def _sig(company, source="yc", stype="yc_batch_listing", domain=""):
    s = HiringSignal(source=source, signal_type=stype, company=company,
                     signal_url="u", captured_date="2026-06-16", domain=domain)
    s.dedupe_key = compute_dedupe_key(s)
    return s


def test_filter_new_drops_seen_and_intra_batch_dupes():
    a, b, a2 = _sig("Acme", domain="acme.ai"), _sig("Beta", domain="beta.io"), _sig("Acme", domain="acme.ai")
    new = discovery.filter_new([a, b, a2], seen_keys={"beta.io"})
    assert [s.company for s in new] == ["Acme"]


def test_append_signals_appends_without_clobbering(tmp_path):
    p = tmp_path / "signals.csv"
    discovery.append_signals([_sig("Acme", domain="acme.ai")], path=p)
    discovery.append_signals([_sig("Beta", domain="beta.io")], path=p)
    with open(p) as f:
        rows = list(csv.DictReader(f))
    assert [r["company"] for r in rows] == ["Acme", "Beta"]


def test_run_discovery_writes_only_new(tmp_path, monkeypatch):
    monkeypatch.setattr(discovery, "OUT", tmp_path)
    monkeypatch.setattr(discovery, "SIGNALS", tmp_path / "signals.csv")
    monkeypatch.setattr(discovery, "SEEN", tmp_path / "seen.csv")

    class FakeAdapter:
        name = "fake"
        def __init__(self, sigs): self._sigs = sigs
        def fetch(self, query): return list(self._sigs)

    first = discovery.run_discovery(FakeAdapter([_sig("Acme", domain="acme.ai")]), None, "2026-06-16")
    second = discovery.run_discovery(FakeAdapter([_sig("Acme", domain="acme.ai"),
                                                  _sig("Beta", domain="beta.io")]), None, "2026-06-17")
    assert [s.company for s in first] == ["Acme"]
    assert [s.company for s in second] == ["Beta"]
