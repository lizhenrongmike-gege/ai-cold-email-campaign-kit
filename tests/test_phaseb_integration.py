"""Offline: gather_signals' real scrape->web->filter_signals chain (only the Apify/Vertex/Haiku
leaves faked) yields Filter-produced Signals. Zero network."""
import json
from lib.draft import load_worklist
from lib.enrich.posts import Post
from lib.enrich.gather import gather_signals

REC = load_worklist("tests/fixtures/worklist_sample.csv")[0]


class _Block:
    type = "text"
    text = json.dumps([{"source_type": "person_post", "theme": "evals",
                        "signal": "founder says evals are flaky", "implication": "eval gap is the role",
                        "author": "Dana Lee", "cite_quote": "evals are flaky",
                        "cite_url": "https://li/person", "corroboration": 1}])


class _Resp:
    content = [_Block()]


class _Haiku:
    class _M:
        def create(self, **k):
            return _Resp()
    @property
    def messages(self):
        return _Haiku._M()


def test_phaseb_real_filter_path():
    # inject scrape + web leaves; filter_signals runs for real but with a faked Haiku client
    import lib.enrich.filter as F
    real_filter = F.filter_signals

    def filt(role, mandate, themes, posts):        # real filter, faked client
        return real_filter(role, mandate, themes, posts, client=_Haiku())

    def scrape(handle, kind, **k):
        return [Post(text="evals are flaky", author="Dana Lee", url="https://li/person",
                     source=f"{kind}_linkedin")]

    def web(company, themes, **k):
        return [Post(text="raised seed", url="https://w/1", source="web")]

    sigs = gather_signals(REC, "own evals", ["evals"], scrape=scrape, web=web, filt=filt)
    assert sigs and sigs[0].source_type == "person_post"
    assert sigs[0].cite_quote == "evals are flaky"
