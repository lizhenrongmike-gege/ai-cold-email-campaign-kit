import pytest
import lib.apollo_client as ac


def test_post_injects_and_parses():
    seen = {}
    def fake(path, payload, token):
        seen["path"], seen["payload"], seen["token"] = path, payload, token
        return {"ok": True}
    out = ac._post("/api/v1/x", {"a": 1}, post=fake)
    assert out == {"ok": True}
    assert seen["path"] == "/api/v1/x" and seen["payload"] == {"a": 1}


def test_post_retries_then_raises(monkeypatch):
    monkeypatch.setattr(ac.time, "sleep", lambda *_: None)
    calls = {"n": 0}
    class Boom(Exception):
        pass
    def flaky(path, payload, token):
        calls["n"] += 1
        raise ac.RateLimited()
    with pytest.raises(ac.RateLimited):
        ac._post("/x", {}, post=flaky)
    assert calls["n"] == 3          # 3 attempts then give up


def test_require_key_errors_when_missing(monkeypatch):
    monkeypatch.delenv("APOLLO_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        ac._require_key()


def test_search_org_and_people_build_payloads():
    seen = []
    def fake(path, payload, token):
        seen.append((path, payload))
        return {"organizations": [{"id": "o1", "primary_domain": "x.ai"}],
                "people": [{"id": "p1", "title": "CTO"}]}
    orgs = ac.search_org("Nooks", post=fake)
    assert orgs[0]["id"] == "o1" and "Nooks" in str(seen[0][1])
    people = ac.search_people("o1", ["vp", "head"], ["engineer"], post=fake)
    assert people[0]["title"] == "CTO"
    payload = seen[1][1]
    assert payload["organization_ids"] == ["o1"]
    assert payload["person_seniorities"] == ["vp", "head"]
    assert payload["person_titles"] == ["engineer"]


def test_enrich_org_returns_org_object():
    def fake_get(path, params, token):
        assert params["domain"] == "x.ai"
        return {"organization": {"estimated_num_employees": 42}}
    assert ac.enrich_org("x.ai", get=fake_get)["estimated_num_employees"] == 42
    assert ac.enrich_org("", get=fake_get) == {}          # no domain -> no call


def test_reveal_by_id_and_name():
    def fake(path, payload, token):
        assert path.endswith("/people/match")
        assert payload.get("reveal_personal_emails") is False   # work email only — never leak personal
        return {"person": {"id": payload.get("id", "byname"), "email": "a@x.ai",
                           "email_status": "verified"}}
    assert ac.reveal_by_id("p1", post=fake)["email"] == "a@x.ai"
    by_name = ac.reveal_by_name("Dana Lee", "x.ai", "Nooks", post=fake)
    assert by_name["email_status"] == "verified"


def _row(**kw):
    base = {"company": "Nooks", "domain": "nooks.ai", "title": "Applied AI Engineer",
            "track": "ai_eng", "fit_label": "strong", "description": "Build agents.",
            "headcount": "", "people": "", "contact_name": "", "contact_role": "",
            "contact_linkedin": "", "raw_notes": "", "source": "ashby_jobs"}
    base.update(kw)
    return base


def test_enrich_named_contact_reveals_directly_no_search():
    calls = []
    def post(path, payload, token):
        calls.append(path)
        return {"person": {"first_name": "Gregor", "last_name": "Z", "email": "g@browseruse.com",
                           "email_status": "verified", "id": "p9", "title": "Founder"}}
    row = _row(company="Browser Use", domain="browser-use.com",
               contact_name="Gregor Zunic", contact_role="founder", people="Gregor Zunic")
    out = ac.enrich_row(row, post=post, reveal=True)
    assert out["_person"]["email"] == "g@browseruse.com"
    assert all("/people/match" in c for c in calls)          # reveal only, ZERO search
    assert out["_person"]["is_founder"] == "yes"


def test_enrich_no_contact_full_path_dry_run(monkeypatch):
    def post(path, payload, token):
        if "mixed_companies" in path:
            return {"organizations": [{"id": "o1", "name": "Nooks", "primary_domain": "nooks.ai",
                                       "estimated_num_employees": 90, "linkedin_url": "li"}]}
        if "mixed_people" in path:
            return {"people": [{"id": "p1", "title": "Head of AI Deployment", "first_name": "Logan"},
                               {"id": "p2", "title": "Director of Sales", "first_name": "Shara"}]}
        raise AssertionError("no reveal in dry-run")
    route = lambda *a, **k: {"target_function": "engineering", "target_titles": [],
                             "seniority_hint": "head_vp", "confidence": "high"}
    out = ac.enrich_row(_row(), post=post, route_fn=route, reveal=False)
    assert out["_person"]["title"] == "Head of AI Deployment"   # function filter + ranking won
    assert out["_revealed"] is False and out["_person"].get("email", "") == ""


def test_enrich_ambiguous_org_returns_none():
    # company "Doss" -> two same-stem orgs (doss.com/doss.io), no row domain, no decisive winner -> skip
    def post(path, payload, token):
        return {"organizations": [{"id": "a", "name": "Doss", "primary_domain": "doss.com",
                                   "estimated_num_employees": 40, "linkedin_url": "li"},
                                  {"id": "b", "name": "Doss", "primary_domain": "doss.io",
                                   "estimated_num_employees": 44, "linkedin_url": "li"}]}
    assert ac.enrich_row(_row(domain="", company="Doss"), post=post, route_fn=ac.route_default) is None


def test_enrich_unavailable_email_returns_none():
    def post(path, payload, token):
        if "mixed_companies" in path:
            return {"organizations": [{"id": "o1", "primary_domain": "nooks.ai",
                                       "estimated_num_employees": 12}]}
        if "mixed_people" in path:
            return {"people": [{"id": "p1", "title": "CEO", "first_name": "A"}]}
        return {"person": {"email": "", "email_status": "Unavailable"}}
    assert ac.enrich_row(_row(), post=post, route_fn=ac.route_default, reveal=True) is None


import csv
from pathlib import Path
from lib.draft import WORKLIST_COLUMNS


def test_to_contact_row_matches_worklist_columns():
    row = _row(dedupe_key="nooks::eng", signal_url="https://apply", description="JD text")
    result = {"_person": {"first_name": "Logan", "last_name": "M", "title": "Head of AI",
                          "email": "logan@nooks.ai", "email_status": "verified", "id": "p1",
                          "linkedin_url": "li", "is_founder": ""},
              "_org": {"primary_domain": "nooks.ai", "estimated_num_employees": 90,
                       "latest_funding_stage": "Series A", "latest_funding_round_date": "2025-03-01"},
              "_bucket": "function", "_revealed": True}
    out = ac.to_contact_row(row, result)
    assert list(out.keys()) == WORKLIST_COLUMNS                # exact 24-col contract
    assert out["email"] == "logan@nooks.ai" and out["role_title"] == "Applied AI Engineer"
    assert out["apply_url"] == "https://apply" and out["jd_text"] == "JD text"
    assert out["latest_funding"] == "Series A" and out["team_size"] == 90


def test_run_enrich_gates_fit_and_writes_csv(tmp_path, monkeypatch):
    rows = [_row(company="Nooks", fit_label="strong"),
            _row(company="Edgy", fit_label="edge")]          # edge must be skipped
    monkeypatch.setattr(ac, "read_rows", lambda p: rows)
    def fake_enrich(row, **kw):
        return {"_person": {"first_name": "A", "last_name": "B", "title": "CTO",
                            "email": "", "email_status": "", "id": "p", "linkedin_url": "",
                            "is_founder": ""},
                "_org": {}, "_bucket": "founder", "_revealed": False}
    monkeypatch.setattr(ac, "enrich_row", fake_enrich)
    out = ac.run_enrich("ignored.csv", str(tmp_path), cap=10, reveal=False)
    assert len(out) == 1 and out[0]["company"] == "Nooks"     # edge gated out
    written = list(csv.DictReader(open(Path(tmp_path) / "contacts.csv")))
    assert written[0]["company"] == "Nooks"
    assert list(written[0].keys()) == WORKLIST_COLUMNS


def test_run_enrich_isolates_failing_row(tmp_path, monkeypatch):
    rows = [_row(company="BadCo", fit_label="strong"), _row(company="GoodCo", fit_label="strong")]
    monkeypatch.setattr(ac, "read_rows", lambda p: rows)
    def flaky(row, **kw):
        if row["company"] == "BadCo":
            raise RuntimeError("boom")
        return {"_person": {"first_name": "G", "last_name": "", "title": "CEO", "email": "",
                            "email_status": "", "id": "p", "linkedin_url": "", "is_founder": "yes"},
                "_org": {}, "_bucket": "founder", "_revealed": False}
    monkeypatch.setattr(ac, "enrich_row", flaky)
    out = ac.run_enrich("x.csv", str(tmp_path), reveal=False)
    assert len(out) == 1 and out[0]["company"] == "GoodCo"     # BadCo isolated, batch survived


def test_run_enrich_end_to_end_real_enrich_row(tmp_path, monkeypatch):
    # Whole pipeline: real run_enrich -> real enrich_row -> real to_contact_row, only HTTP injected.
    # Row 1 = named YC founder (reveals nobody in dry-run, no search). Row 2 = no-contact Ashby
    # slug-only row -> stem-resolve -> function-filter must pick the eng head, NOT the sales director.
    rows = [
        _row(company="Browser Use", domain="browser-use.com", title="Founding Engineer",
             fit_label="strong", headcount="8", people="Gregor Zunic (CEO)",
             contact_name="Gregor Zunic", contact_role="founder", source="yc_waas"),
        _row(company="Nooks", domain="", title="Applied AI Engineer", fit_label="possible",
             raw_notes="nooks | Engineering | Engineering | Hybrid | id", source="ashby_jobs"),
    ]
    monkeypatch.setattr(ac, "read_rows", lambda p: rows)
    searched = []
    def post(path, payload, token):
        if "mixed_companies" in path:
            searched.append(payload.get("q_organization_name"))
            return {"organizations": [{"id": "o1", "name": "Nooks", "primary_domain": "nooks.ai",
                                       "estimated_num_employees": 90, "linkedin_url": "li"}]}
        if "mixed_people" in path:
            return {"people": [{"id": "ph", "title": "Head of Engineering", "first_name": "Cory"},
                               {"id": "ps", "title": "Director of Sales", "first_name": "Shara"}]}
        raise AssertionError("no reveal in dry-run")
    out = ac.run_enrich("x", str(tmp_path), reveal=False, post=post, route_fn=ac.route_default)

    assert searched == ["Nooks"]                               # only the no-contact row searched
    by_co = {r["company"]: r for r in out}
    assert by_co["Browser Use"]["first_name"] == "Gregor" and by_co["Browser Use"]["is_founder"] == "yes"
    assert by_co["Nooks"]["person_title"] == "Head of Engineering"   # function filter beat sales
    assert by_co["Nooks"]["domain"] == "nooks.ai"              # domain filled from the resolved org
