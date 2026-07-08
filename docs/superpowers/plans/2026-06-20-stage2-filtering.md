# Stage 2 Filtering Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Build Stage 2 mechanics that convert `outputs/signals.csv` into per-track filtered worklists and a reject file while keeping Layer-2 fit judgment agent-driven.

**Architecture:** Add a focused deterministic Layer-1 filter module for role-level postings, then add `lib/filtering.py` as the file-based Stage 2 runner. The runner reads `HiringSignal` rows, applies deterministic seniority/YOE/early-career handling to `job_posting` rows, bypasses company-only scout rows, and writes CSVs with both deterministic fields and empty agent-judgment fields.

**Tech Stack:** Python standard library `csv`, existing `lib.contract` serializers, `pytest`.

---

### Task 1: Deterministic Layer-1 Role Filter

**Files:**
- Create: `lib/filters/__init__.py`
- Create: `lib/filters/layer1.py`
- Test: `tests/test_layer1_filter.py`

- [x] Write failing tests for senior-title rejects, required-years rejects, preferred-years demotion, early-career boosts, and lead-generation protection.
- [x] Implement `classify_layer1(signal)` returning a small decision object with `action`, `label`, and `reason`.
- [x] Verify `python3 -m pytest tests/test_layer1_filter.py -q`.

### Task 2: Stage-2 Filtering Runner

**Files:**
- Create: `lib/filtering.py`
- Test: `tests/test_filtering.py`

- [x] Write failing tests that use temp CSV files and assert per-track survivors/rejects.
- [x] Implement pure helpers for loading signals, deciding track scope, enriching output rows, sorting survivors, and writing CSVs.
- [x] Add CLI: `python3 -m lib.filtering --track ai_eng`.
- [x] Verify `python3 -m pytest tests/test_filtering.py -q`.

### Task 3: Docs and Full Verification

**Files:**
- Modify: `2-filtering.md`
- Modify: `HANDOFF.md`

- [x] Document the Stage 2 command and output columns.
- [x] Run `python3 -m pytest -q`.
- [x] Run `python3 -m lib.filtering --track ai_eng --help`.
