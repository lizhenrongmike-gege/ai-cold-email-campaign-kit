from lib.draft import run_draft


def _fake_generate(framework, brief, client=None):
    assert "Founding Engineer" in brief  # the brief really reaches the model
    return {"subject": "New-grad AI engineer interested in Founding Engineer @ Acme AI",
            "body": "Hi Dana, quick note about the Founding Engineer role."}


def test_run_draft_writes_one_note_per_contact(tmp_path):
    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        out_dir=tmp_path,
        generate=_fake_generate,
    )
    assert len(paths) == 1
    text = paths[0].read_text()
    assert "Founding Engineer @ Acme AI" in text
    assert "Hi Dana" in text


def test_run_draft_respects_cap(tmp_path):
    paths = run_draft(
        worklist_path="tests/fixtures/worklist_sample.csv",
        profile_path="tests/fixtures/career_profile_sample.yaml",
        framework_path="4-note-framework.md",
        out_dir=tmp_path,
        cap=0,
        generate=_fake_generate,
    )
    assert paths == []
