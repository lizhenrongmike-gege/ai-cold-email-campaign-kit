from lib.draft import load_worklist
from lib.enrich.posts import Post
from lib.enrich.signalcard import Signal
from lib.enrich.gather import gather_signals

REC = load_worklist("tests/fixtures/worklist_sample.csv")[0]


def test_gather_scrapes_then_filters():
    calls = {"scrape": [], "web": 0, "filt": 0}
    def scrape(handle, kind, **k):
        calls["scrape"].append(kind)
        return [Post(text=f"{kind} post", author="Dana Lee", url=f"https://li/{kind}",
                     source=f"{kind}_linkedin")]
    def web(company, themes, **k):
        calls["web"] += 1
        return [Post(text="web hit", url="https://w/1", source="web")]
    def filt(role, mandate, themes, posts, **k):
        calls["filt"] += 1
        assert len(posts) == 3                       # person + company + web merged
        return [Signal(source_type="person_post", theme="evals", signal="s", implication="i")]
    out = gather_signals(REC, "own evals", ["evals"], scrape=scrape, web=web, filt=filt)
    assert [s.source_type for s in out] == ["person_post"]
    assert set(calls["scrape"]) == {"person", "company"} and calls["web"] == 1 and calls["filt"] == 1


def test_gather_empty_haul_falls_back_to_curated():
    out = gather_signals(REC, "own evals", ["evals"],
                         scrape=lambda h, k, **kw: [], web=lambda c, t, **kw: [],
                         filt=lambda *a, **k: [])
    # fixture REC has funding/what_they_build -> fallback_signals yields >=1
    assert out and all(isinstance(s, Signal) for s in out)
