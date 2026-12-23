import pytest
import copy
import datetime as _dt
from types import SimpleNamespace
from unittest import mock

import models
from _common import now_iso

SEED_DATA = {
    "version": 1,
    "fetched_at": None,
    "models": [
        {"key": "codex/gpt-5.5", "harness": "codex", "model": "gpt-5.5",
         "catalog_id": "openai/gpt-5.5", "available": True, "context": None,
         "cost_in": None, "cost_out": None, "cache_read": None, "cache_write": None,
         "data_ok": True, "tiers": {}},
        {"key": "codex/gpt-5.3-codex", "harness": "codex", "model": "gpt-5.3-codex",
         "catalog_id": "openai/gpt-5.3-codex", "available": True, "context": None,
         "cost_in": None, "cost_out": None, "cache_read": None, "cache_write": None,
         "data_ok": True, "tiers": {}},
        {"key": "claude/opus-5", "harness": "claude", "model": "claude-opus-5",
         "catalog_id": "anthropic/claude-opus-5", "available": True,
         "context": None, "cost_in": None, "cost_out": None,
         "cache_read": None, "cache_write": None, "data_ok": True, "tiers": {}},
    ],
    "overlay": {},
    "preferences": {
        "implementation": {"key": "codex/gpt-5.5", "strength": 80},
    },
}

EMPTY_CATALOG = {}

CODEX_SLUGS = {"gpt-5.5", "gpt-5.4"}


def _make_patch(target, value):
    return mock.patch(target, return_value=value)


# codex catalog cross-reference marks non-matching models unavailable
def test_codex_catalog_filters_unavailable():
    with mock.patch.object(models, "_openrouter_catalog", return_value=EMPTY_CATALOG), \
         mock.patch.object(models, "_codex_model_slugs", return_value=CODEX_SLUGS), \
         mock.patch("shutil.which", return_value="/usr/bin/codex"):
        new_table, changes = models.compute_fetch(SEED_DATA)

    gpt55 = [m for m in new_table["models"] if m["key"] == "codex/gpt-5.5"][0]
    codex3 = [m for m in new_table["models"] if m["key"] == "codex/gpt-5.3-codex"][0]
    claude = [m for m in new_table["models"] if m["key"] == "claude/opus-5"][0]

    # gpt-5.5 is in the codex catalog -> available
    assert gpt55["available"] is True
    # gpt-5.3-codex is NOT in the codex catalog -> unavailable
    assert codex3["available"] is False
    # claude model is unaffected (uses harness_available)
    assert claude["available"] is True

    avail_changes = [c for c in changes if c["field"] == "available"]
    codex3_change = [c for c in avail_changes if c["key"] == "codex/gpt-5.3-codex"]
    assert len(codex3_change) == 1
    assert codex3_change[0]["old"] is True
    assert codex3_change[0]["new"] is False


# when codex catalog query fails, fall back to binary check
def test_codex_catalog_failure_falls_back_to_binary():
    with mock.patch.object(models, "_openrouter_catalog", return_value=EMPTY_CATALOG), \
         mock.patch.object(models, "_codex_model_slugs", return_value=None), \
         mock.patch("shutil.which", return_value="/usr/bin/codex"):
        new_table, _changes = models.compute_fetch(SEED_DATA)

    gpt55 = [m for m in new_table["models"] if m["key"] == "codex/gpt-5.5"][0]
    codex3 = [m for m in new_table["models"] if m["key"] == "codex/gpt-5.3-codex"][0]

    # both available — fallback to binary check
    assert gpt55["available"] is True
    assert codex3["available"] is True


# when codex binary is not installed, even catalog-matched models are unavailable
def test_codex_not_installed_marks_all_unavailable():
    with mock.patch.object(models, "_openrouter_catalog", return_value=EMPTY_CATALOG), \
         mock.patch.object(models, "_codex_model_slugs", return_value=CODEX_SLUGS), \
         mock.patch("shutil.which", return_value=None):
        new_table, _changes = models.compute_fetch(SEED_DATA)

    gpt55 = [m for m in new_table["models"] if m["key"] == "codex/gpt-5.5"][0]
    codex3 = [m for m in new_table["models"] if m["key"] == "codex/gpt-5.3-codex"][0]

    assert gpt55["available"] is False
    assert codex3["available"] is False


def test_fetch_preserves_preferences_unchanged():
    original = copy.deepcopy(SEED_DATA["preferences"])
    with mock.patch.object(models, "_openrouter_catalog", return_value=EMPTY_CATALOG), \
         mock.patch.object(models, "_codex_model_slugs", return_value=CODEX_SLUGS), \
         mock.patch("shutil.which", return_value="/usr/bin/codex"):
        new_table, _changes = models.compute_fetch(SEED_DATA)
    assert new_table["preferences"] == original


def test_set_preference_writes_top_level_block():
    data = copy.deepcopy(SEED_DATA)
    args = SimpleNamespace(domain="implementation", key="codex/gpt-5.5",
                           strength=80, expires_at=None,
                           note="Prefer Codex for implementation.")
    with mock.patch.object(models, "load_raw", return_value=data), \
         mock.patch.object(models, "save") as save:
        models.cmd_set_preference(args)
    written = save.call_args.args[0]
    assert written["preferences"]["implementation"]["key"] == "codex/gpt-5.5"
    assert written["preferences"]["implementation"]["strength"] == 80
    assert "cost_weight" not in written["preferences"]["implementation"]


def test_set_preference_rejects_expiry_without_timezone():
    args = SimpleNamespace(domain="implementation", key="codex/gpt-5.5",
                           strength=80, expires_at="2026-09-01T00:00:00",
                           note=None)
    with mock.patch.object(models, "load_raw", return_value=copy.deepcopy(SEED_DATA)), \
         pytest.raises(SystemExit):
        models.cmd_set_preference(args)


def test_clear_weight_removes_override():
    data = copy.deepcopy(SEED_DATA)
    data["overlay"] = {"codex/gpt-5.5": {"cost_weight": 0.85}}
    args = SimpleNamespace(key="codex/gpt-5.5")
    with mock.patch.object(models, "load_raw", return_value=data), \
         mock.patch.object(models, "save") as save:
        models.cmd_clear_weight(args)
    written = save.call_args.args[0]
    assert "cost_weight" not in written["overlay"]["codex/gpt-5.5"]


# ── table_freshness ─────────────────────────────────────────────────────────
def _data_with_fetched_at(ts: str | None) -> dict:
    return {"version": 1, "fetched_at": ts, "models": [], "overlay": {},
            "preferences": {}}


def test_freshness_recent_table():
    data = _data_with_fetched_at(now_iso())
    result = models.table_freshness(data)
    assert result["stale"] is False
    assert result["age_hours"] is not None
    assert result["age_hours"] < 1.0


def test_freshness_stale_table():
    stale_ts = (_dt.datetime.now(_dt.timezone.utc)
                - _dt.timedelta(hours=models._STALE_HOURS + 1)
                ).strftime("%Y-%m-%dT%H:%M:%SZ")
    data = _data_with_fetched_at(stale_ts)
    result = models.table_freshness(data)
    assert result["stale"] is True
    assert result["age_hours"] > models._STALE_HOURS


def test_freshness_never_fetched():
    data = _data_with_fetched_at(None)
    result = models.table_freshness(data)
    assert result["stale"] is True
    assert result["age_hours"] is None
    assert "never fetched" in result["why"]


def test_freshness_custom_threshold():
    data = _data_with_fetched_at(now_iso())
    result = models.table_freshness(data, threshold_hours=0.0)
    assert result["stale"] is True
    assert result["threshold_hours"] == 0.0


def _cursor_row(model, *, available=True, tiers=None):
    return {"key": f"cursor-agent/{model}", "harness": "cursor-agent",
            "model": model, "catalog_id": None, "available": available,
            "context": None, "cost_in": None, "cost_out": None,
            "cache_read": None, "cache_write": None, "data_ok": False,
            "tiers": dict(tiers or {})}


def _fetch_cursor(data, inclusion, *, authed=True):
    with mock.patch.object(models, "_openrouter_catalog", return_value=EMPTY_CATALOG), \
         mock.patch.object(models, "_codex_model_slugs", return_value=None), \
         mock.patch.object(models, "harness_available", return_value=authed), \
         mock.patch.object(models, "cursor_plan_inclusion", return_value=inclusion):
        return models.compute_fetch(data)


def test_cursor_plan_excludes_third_party_models():
    """Claude through Cursor stays off while the plan's bucket is Grok-only
    and prepaid credit is empty. The approved tiers stay in the overlay."""
    data = copy.deepcopy(SEED_DATA)
    data["models"].extend([
        _cursor_row("grok-4.7-high"),
        _cursor_row("claude-sonnet-5-5-high"),
        _cursor_row("claude-opus-5-5-high"),
    ])
    data["overlay"]["cursor-agent/claude-sonnet-5-5-high"] = {
        "tiers": {"implementation": 4}, "note": "approved 21.10"}
    data["overlay"]["cursor-agent/claude-opus-5-5-high"] = {
        "tiers": {"implementation": 5}}
    inclusion = {"models": {"grok-4.7-high", "composer-2.5"}, "prepaid_cents": 0}
    new, changes = _fetch_cursor(data, inclusion)
    rows = {m["key"]: m for m in new["models"]}
    assert rows["cursor-agent/grok-4.7-high"]["available"] is True
    assert rows["cursor-agent/claude-sonnet-5-5-high"]["available"] is False
    assert rows["cursor-agent/claude-opus-5-5-high"]["available"] is False
    assert new["overlay"]["cursor-agent/claude-sonnet-5-5-high"]["tiers"] == {
        "implementation": 4}
    assert new["overlay"]["cursor-agent/claude-opus-5-5-high"]["tiers"] == {
        "implementation": 5}
    notes = [c for c in changes if c.get("field") == "available" and c.get("note")]
    assert {c["key"] for c in notes} == {
        "cursor-agent/claude-sonnet-5-5-high",
        "cursor-agent/claude-opus-5-5-high"}


def test_cursor_prepaid_credit_brings_third_party_models_back():
    data = {"models": [_cursor_row("claude-sonnet-5-5-high", available=False)],
            "overlay": {"cursor-agent/claude-sonnet-5-5-high":
                        {"tiers": {"implementation": 4}}},
            "preferences": {}}
    inclusion = {"models": {"grok-4.7-high"}, "prepaid_cents": 500}
    new, _changes = _fetch_cursor(data, inclusion)
    assert new["models"][0]["available"] is True
    assert new["overlay"]["cursor-agent/claude-sonnet-5-5-high"]["tiers"][
        "implementation"] == 4


def test_cursor_plan_read_failure_does_not_mark_models_available():
    data = {"models": [
        _cursor_row("claude-sonnet-5-5-high", available=False),
        _cursor_row("grok-4.7-high", available=True),
    ], "overlay": {}, "preferences": {}}
    new, changes = _fetch_cursor(data, None)
    rows = {m["key"]: m for m in new["models"]}
    assert rows["cursor-agent/claude-sonnet-5-5-high"]["available"] is False
    assert rows["cursor-agent/grok-4.7-high"]["available"] is True
    assert [c for c in changes if c["field"] == "available"] == []


def test_cursor_logged_out_marks_plan_models_unavailable():
    data = {"models": [_cursor_row("grok-4.7-high")], "overlay": {},
            "preferences": {}}
    new, _changes = _fetch_cursor(
        data, {"models": {"grok-4.7-high"}, "prepaid_cents": 0}, authed=False)
    assert new["models"][0]["available"] is False


def test_catalog_id_matches_one_openrouter_id_and_refuses_a_tie():
    catalog = {
        "openai/gpt-6.1-terra": {},
        "openai/gpt-6.1-sol": {},
        "other/gpt-6.1-sol": {},
    }
    assert models.catalog_id_for("gpt-6.1-terra", catalog) == "openai/gpt-6.1-terra"
    assert models.catalog_id_for("gpt-6.1-sol", catalog) is None
    assert models.catalog_id_for("missing", catalog) is None
    assert models.catalog_id_for(None, catalog) is None


def test_fetch_prices_a_row_that_had_no_catalog_id():
    data = {"version": 1, "fetched_at": None, "overlay": {}, "preferences": {},
            "models": [{
                "key": "codex/gpt-6.1-terra", "harness": "codex",
                "model": "gpt-6.1-terra", "catalog_id": None, "available": True,
                "context": None, "cost_in": None, "cost_out": None,
                "cache_read": None, "cache_write": None, "data_ok": False,
                "tiers": {},
            }, {
                "key": "codex/already", "harness": "codex", "model": "already",
                "catalog_id": "openai/already", "available": True, "context": 1,
                "cost_in": 9.0, "cost_out": 9.0, "cache_read": 9.0,
                "cache_write": 9.0, "data_ok": False, "tiers": {},
            }]}
    catalog = {
        "openai/gpt-6.1-terra": {
            "cost_in": 1.0, "cost_out": 5.0, "cache_read": 0.05,
            "cache_write": 1.25, "context": 1_050_000,
        },
        "openai/already": {
            "cost_in": 9.0, "cost_out": 9.0, "cache_read": 9.0,
            "cache_write": 9.0, "context": 1,
        },
        "vendor/ambiguous": {},
        "other/ambiguous": {},
    }
    data["models"].append({
        "key": "codex/ambiguous", "harness": "codex", "model": "ambiguous",
        "catalog_id": None, "available": True, "context": None,
        "cost_in": None, "cost_out": None, "cache_read": None,
        "cache_write": None, "data_ok": False, "tiers": {},
    })
    with mock.patch.object(models, "_openrouter_catalog", return_value=catalog), \
         mock.patch.object(models, "_codex_model_slugs", return_value={"gpt-6.1-terra", "already", "ambiguous"}), \
         mock.patch("shutil.which", return_value="/usr/bin/codex"):
        new, changes = models.compute_fetch(data)
    rows = {m["key"]: m for m in new["models"]}
    assert rows["codex/gpt-6.1-terra"]["catalog_id"] == "openai/gpt-6.1-terra"
    assert rows["codex/gpt-6.1-terra"]["cost_in"] == 1.0
    assert rows["codex/gpt-6.1-terra"]["cost_out"] == 5.0
    assert rows["codex/gpt-6.1-terra"]["context"] == 1_050_000
    assert rows["codex/already"]["catalog_id"] == "openai/already"
    assert rows["codex/ambiguous"]["catalog_id"] is None
    assert rows["codex/ambiguous"]["cost_in"] is None
    filled = [c for c in changes if c["field"] == "catalog_id" and c["new"]]
    assert filled == [{"key": "codex/gpt-6.1-terra", "field": "catalog_id",
                       "old": None, "new": "openai/gpt-6.1-terra"}]


def test_effort_overlay_is_merged_and_fetch_does_not_own_it():
    data = copy.deepcopy(SEED_DATA)
    data["overlay"]["codex/gpt-5.5"] = {"effort": "medium", "note": "kept"}
    merged = {m["key"]: m for m in models.merged_models(data)}
    assert merged["codex/gpt-5.5"]["effort"] == "medium"
    assert "effort" not in merged["claude/opus-5"]
    with mock.patch.object(models, "_openrouter_catalog", return_value=EMPTY_CATALOG), \
         mock.patch.object(models, "_codex_model_slugs", return_value=CODEX_SLUGS), \
         mock.patch("shutil.which", return_value="/usr/bin/codex"):
        new, _ = models.compute_fetch(data)
    raw = next(m for m in new["models"] if m["key"] == "codex/gpt-5.5")
    assert "effort" not in raw
    assert new["overlay"]["codex/gpt-5.5"]["effort"] == "medium"


def test_cursor_inclusion_from_payloads():
    inclusion = models.cursor_inclusion_from(
        {"autoBucketModels": ["grok-4.7-high", "composer-2.5"]},
        {"spentThisMonthCents": "814"})
    assert inclusion == {"models": {"grok-4.7-high", "composer-2.5"},
                         "prepaid_cents": 0}
    assert models.cursor_plan_allows("claude-sonnet-5-5-high", inclusion) is False
    assert models.cursor_plan_allows("grok-4.7-high", inclusion) is True
    paid = models.cursor_inclusion_from(
        {"autoBucketModels": ["grok-4.7-high"]},
        {"availableCents": "500"})
    assert models.cursor_plan_allows("claude-opus-5-5-high", paid) is True
    assert models.cursor_inclusion_from({}, {"availableCents": "500"}) is None
    assert models.cursor_inclusion_from(
        {"autoBucketModels": []}, {"availableCents": "500"}) is None
    assert models.cursor_plan_allows("grok-4.7-high", None) is None


def test_freshness_just_under_threshold():
    ts = (_dt.datetime.now(_dt.timezone.utc)
          - _dt.timedelta(hours=models._STALE_HOURS - 0.5)
          ).strftime("%Y-%m-%dT%H:%M:%SZ")
    data = _data_with_fetched_at(ts)
    result = models.table_freshness(data)
    assert result["stale"] is False


def test_newer_claude_version_moves_alias_rows_only():
    catalog = {"anthropic/claude-opus-5.5": {}, "anthropic/claude-opus-5.6": {},
               "anthropic/claude-opus-5.6:batch": {}, "anthropic/claude-opus-5": {},
               "anthropic/claude-sonnet-5.6": {}}
    row = {"harness": "claude", "model": "opus",
           "catalog_id": "anthropic/claude-opus-5.5"}
    assert models.newest_claude_id(row, catalog) == "anthropic/claude-opus-5.6"
    assert models.newest_claude_id(
        {**row, "catalog_id": "anthropic/claude-opus-5.6"}, catalog) is None
    pinned = {"harness": "claude", "model": "claude-sonnet-4-6",
              "catalog_id": "anthropic/claude-sonnet-4.6"}
    assert models.newest_claude_id(pinned, catalog) is None
