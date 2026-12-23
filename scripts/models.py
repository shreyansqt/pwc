#!/usr/bin/env python3
"""The model table — what models exist, what they cost, what they're good at.

The table is GLOBAL (~/.config/pwc/model-table.json), not per-workspace: which
models exist and what they cost is a fact about the world, and how good each is at
what is a fact about this person's taste. Every workspace routes off the same one.
This script is the single read/write/refresh path to it; `route.py` reads it to
decide, `cost.py` reads it to price a session, /pwc-find-work refreshes it.

Three kinds of input, and the split is the whole design:

  OBJECTIVE (fetched, overwritten on every refresh) — cost per Mtok (four of them:
    in, out, cache-read, cache-write), context window, whether the model is
    reachable at all. These come from OpenRouter's free /api/v1/models endpoint
    (no auth) and from probing which harnesses are actually installed + authed.

  SUBJECTIVE (yours, NEVER fetched) — the capability tiers: how good is this model,
    1-5, at each domain (code-review, implementation, research-writing, ops-comms).
    Seeded once as a starting hypothesis, then owned by you. Corrections live in a
    separate top-level `overlay` object keyed by model key, so a refresh CANNOT
    clobber them: `fetch` rewrites `models[]` wholesale and never touches `overlay`.
    Reads deep-merge overlay over the row. That structural separation is what makes
    "your calibration survives refreshes" true by construction rather than by promise.

  PREFERENCE (yours, NEVER fetched) — which qualified model you would rather use
    for each domain. Preferences live in a separate top-level `preferences` object.
    They are taste, not model facts, capability claims, or synthetic prices.

  LAUNCH SETTING (yours, NEVER fetched) — `effort` on the overlay. How hard this
    model should think when a harness starts it. Not a price, not a capability
    tier, and not a preference for which model to pick. `merged_models` copies it
    onto the row so route and spawn can read it. Only Codex consumes it today.

Every model is priced at its API RACK RATE — there is deliberately no
subscription/"it's free, I already pay for it" column. Claude and Codex ride
subscriptions today, but pricing them at zero would make the router maximize the
very spend we want to see, and hide whether the plan is still worth its price. So
the router sorts on real cost, and `pwc cost --report` shows what each harness
actually consumed — which is the number that tells you whether to downgrade a plan.
(Caveat stated where it's shown: for subscription harnesses that figure is
fair-value-at-rack-rate, not an invoice.)

A model is identified by three DIFFERENT strings, and conflating them breaks
dispatch:
  key        — "opencode/glm-5.2"          stable identity, what the overlay keys on
  model      — "openrouter/z-ai/glm-5.2"   EXACT string passed to the harness's --model
  catalog_id — "z-ai/glm-5.2"              what OpenRouter's catalog calls it (join key)
Each harness spells the same model its own way (claude wants `opus`; codex wants
`gpt-5.5`; opencode wants a provider-qualified `openrouter/z-ai/glm-5.2` — note
`z-ai`, not `zai`). Verified live 2026-07-13; do not guess these, read them from
`opencode models` / the harness's own docs.

Usage:
  models.py show [--available]     # the merged table (overlay applied)
  models.py stale [--days 7]       # {"stale": bool, "age_days": N, ...} — the refresh clock
  models.py fetch [--dry-run]      # refresh objective columns from OpenRouter; --dry-run diffs only
  models.py seed [--force]         # write the initial table (the 8 models we start from)
  models.py set-tier --key K --domain D --tier N [--note "..."]   # write an overlay correction
  models.py set-preference --domain D --key K --strength 0-100
                           [--expires-at RFC3339] [--note "..."]
  models.py set-effort --key K --effort LEVEL   # launch setting, overlay

All output is JSON on stdout; diagnostics on stderr; exit 1 on error.
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime

from _common import age_days, emit, fail, model_table_path, now_iso, ssl_context

OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"

# The four token classes that get billed, and what they're called in the table.
# Cache reads DOMINATE real agentic sessions — a live PWC worker showed 32M
# cache-read tokens against 30k input — so pricing on in/out alone is wrong by
# orders of magnitude. All four are carried, all four are fetched.
PRICE_FIELDS = ("cost_in", "cost_out", "cache_read", "cache_write")

DOMAINS = ("code-review", "implementation", "research-writing", "ops-comms")

# Objective columns a refresh is allowed to overwrite. Anything not in here
# (notably `tiers`) is yours and is preserved across a fetch.
_FETCHED_FIELDS = (*PRICE_FIELDS, "context")

_STALE_DAYS = 7.0

# A routing decision off a stale table can pick a model the harness no longer
# supports — happened 07-16: a 2-day-old table listed gpt-5.1-codex-max as available;
# the coordinator routed to it; the worker died on dispatch. Hours, not days.
_STALE_HOURS = 6.0


# ── the seed table ────────────────────────────────────────────────────────────
# Costs/context are filled in by `fetch` from OpenRouter; the values here are a
# reasonable starting point so a fresh table is usable before its first refresh.
# TIERS ARE A HYPOTHESIS, not a measurement — deliberately conservative, and meant
# to be corrected by real outcomes (`set-tier`, written by /pwc-report-status at
# task close). Don't treat them as authoritative; treat them as a starting bet.
#
# `data_ok` — MAY THIS MODEL SEE PRODUCTION CUSTOMER DATA? A separate axis from
# capability, because "is it good enough" and "may it see customer records" are
# different questions; conflating them is a bug we shipped and caught (a prod-data
# task routed to a third-party API purely for being cheap).
#
# The values below are NOT a claim that any provider is contractually safe. Researched
# 2026-07-13 (docs/data-handling.md has the sources), the actual picture is:
#
#   - NO consumer plan carries a Data Processing Agreement. Under GDPR Art. 28,
#     processing a client's customer data needs one with EACH processor. Claude
#     Max/Pro and ChatGPT Plus do not come with one. That gap applies to the
#     "data_ok" providers too — it is the real blocker, not the training toggle.
#   - Codex on ChatGPT Plus TRAINS ON YOUR DATA BY DEFAULT (consumer policy, not the
#     API policy — the API does not train by default). A SECOND Codex-only toggle is
#     claimed by OpenAI's help docs but could NOT be confirmed in the live product;
#     see docs/data-handling.md before relying on it.
#   - Claude Pro/Max: training is a mandatory choice (5y retention if on, 30d if
#     off); safety-flagged conversations are retained up to 2 years and feedback
#     ratings up to 5 years EVEN WITH TRAINING OFF.
#   - OpenRouter models CAN be made zero-retention (`zdr: true` +
#     `data_collection: "deny"` + `allow_fallbacks: false`), which for DeepSeek
#     routes AWAY from its PRC first-party endpoint to a Western ZDR host. Verified:
#     pinning DeepSeek's own endpoint with zdr:true is REFUSED outright.
#
# So `data_ok = false` on the OpenRouter rows is NOT "these are the dodgy ones" —
# it is a conservative default for a freelancer handling a client's German banking
# data with no DPA anywhere. The honest position is that prod data should ideally
# not enter ANY of these prompts (work from schemas, anonymized fixtures, synthetic
# repros). Flip a row in the overlay when you have a documented basis, and put the
# basis in the overlay `note` so the reasoning outlives the decision.
_SEED = [
    # key, harness, dispatch model, catalog id, data_ok, tiers
    ("claude/opus", "claude", "opus", "anthropic/claude-opus-5.6", True,
     {"code-review": 5, "implementation": 5, "research-writing": 5, "ops-comms": 4}),
    ("claude/fable", "claude", "fable", "anthropic/claude-fable-5.2", True,
     {"code-review": 5, "implementation": 5, "research-writing": 5, "ops-comms": 4}),
    ("claude/sonnet", "claude", "sonnet", "anthropic/claude-sonnet-5.6", True,
     {"code-review": 4, "implementation": 4, "research-writing": 4, "ops-comms": 4}),
    ("claude/haiku", "claude", "haiku", "anthropic/claude-haiku-5.5", True,
     {"code-review": 2, "implementation": 2, "research-writing": 2, "ops-comms": 3}),
    # Not a routing target (superseded by newer Sonnets), but real history ran on it and
    # `pwc cost` must be able to PRICE that history — an unpriceable model silently
    # reports $0.00 against millions of real tokens, which is worse than no number.
    # Rows exist to be priced as well as to be picked.
    ("claude/sonnet-4.6", "claude", "claude-sonnet-4-6", "anthropic/claude-sonnet-4.6",
     True,
     {"code-review": 4, "implementation": 4, "research-writing": 4, "ops-comms": 4}),
    # CODEX IS A LADDER, NOT ONE MODEL. The table shipped with only gpt-5.5 — codex's
    # MOST EXPENSIVE model ($11.25/Mtok blended, dearer than opus at $10) — so codex was
    # strictly dominated and could never win a routing decision. It only ever ran because
    # policy force-pinned pr-review to it. That was a table bug masquerading as a
    # capability verdict.
    #
    # Codex here runs on a CHATGPT ACCOUNT, not an API key, and OpenAI restricts which
    # models that allows: `gpt-5.1-codex` is refused outright ("not supported when using
    # Codex with a ChatGPT account"). The rows below were each PROBED LIVE against the
    # real subscription (2026-07-14, `codex exec -m <model>`) — every one completed a
    # turn. Do not add a codex model you have not run.
    ("codex/gpt-5.1-codex-max", "codex", "gpt-5.1-codex-max", "openai/gpt-5.1-codex-max",
     True,
     {"code-review": 5, "implementation": 5, "research-writing": 4, "ops-comms": 3}),
    ("codex/gpt-5.3-codex", "codex", "gpt-5.3-codex", "openai/gpt-5.3-codex", True,
     {"code-review": 5, "implementation": 5, "research-writing": 4, "ops-comms": 3}),
    ("codex/gpt-5.2-codex", "codex", "gpt-5.2-codex", "openai/gpt-5.2-codex", True,
     {"code-review": 4, "implementation": 4, "research-writing": 3, "ops-comms": 3}),
    ("codex/o3", "codex", "o3", "openai/o3", True,
     {"code-review": 4, "implementation": 4, "research-writing": 4, "ops-comms": 3}),
    ("codex/codex-mini", "codex", "codex-mini-latest", "openai/gpt-5.1-codex-mini", True,
     {"code-review": 2, "implementation": 2, "research-writing": 2, "ops-comms": 2}),
    ("codex/gpt-5.5", "codex", "gpt-5.5", "openai/gpt-5.5", True,
     {"code-review": 4, "implementation": 5, "research-writing": 4, "ops-comms": 3}),
    ("opencode/glm-5.2", "opencode", "openrouter/z-ai/glm-5.2", "z-ai/glm-5.2", False,
     {"code-review": 3, "implementation": 4, "research-writing": 3, "ops-comms": 3}),
    ("opencode/kimi-k2.6", "opencode", "openrouter/moonshotai/kimi-k2.6",
     "moonshotai/kimi-k2.6", False,
     {"code-review": 3, "implementation": 3, "research-writing": 4, "ops-comms": 3}),
    ("opencode/deepseek-v4-pro", "opencode", "openrouter/deepseek/deepseek-v4-pro",
     "deepseek/deepseek-v4-pro", False,
     {"code-review": 3, "implementation": 3, "research-writing": 3, "ops-comms": 3}),
]


def _seed_table() -> dict:
    return {
        "version": 1,
        "fetched_at": None,  # never fetched -> stale by definition
        "models": [
            {"key": key, "harness": harness, "model": model, "catalog_id": catalog,
             "context": None, "available": None, "data_ok": data_ok,
             **{f: None for f in PRICE_FIELDS},
             "tiers": dict(tiers)}
            for key, harness, model, catalog, data_ok, tiers in _SEED
        ],
        "overlay": {
            "opencode/glm-5.2": {"cost_weight": 1.5},
        },
        "preferences": {
            "implementation": {
                "key": "codex/gpt-5.6-sol",
                "strength": 80,
                "note": ("Prefer Sol for 80% of qualified implementation tasks so "
                         "the paid Codex subscription carries real work. Preference "
                         "is taste, not a price or capability claim."),
            },
        },
    }


# ── load / save / merge ───────────────────────────────────────────────────────
def load_raw(*, must_exist: bool = True) -> dict:
    """The table exactly as stored — overlay NOT applied. For writers."""
    p = model_table_path()
    if not p.exists():
        if must_exist:
            fail(f"no model table at {p} — run `pwc models seed` to create it")
        return _seed_table()
    try:
        data = json.loads(p.read_text())
    except (ValueError, OSError) as e:
        fail(f"could not read model table at {p}: {e}")
    if not isinstance(data, dict) or not isinstance(data.get("models"), list):
        fail(f"malformed model table at {p}: expected an object with a 'models' list")
    data.setdefault("overlay", {})
    data.setdefault("preferences", {})
    return data


def save(data: dict) -> None:
    p = model_table_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2) + "\n")


def merged_models(data: dict) -> list[dict]:
    """Rows with the overlay applied — what every READER should use.

    The overlay is the user's own calibration (tier corrections + notes), kept in a
    separate object so `fetch` can rewrite the rows wholesale without touching it.
    Merging here (rather than storing corrections inline) is what guarantees a
    refresh can never silently revert a judgment the user made.
    """
    out = []
    for row in data.get("models", []):
        row = copy.deepcopy(row)
        ov = (data.get("overlay") or {}).get(row.get("key")) or {}
        if ov.get("tiers"):
            row.setdefault("tiers", {}).update(ov["tiers"])
        if ov.get("note"):
            row["note"] = ov["note"]
        if ov.get("available") is not None:
            row["available"] = ov["available"]
        if ov.get("data_ok") is not None:
            row["data_ok"] = ov["data_ok"]
        if ov.get("effort"):
            row["effort"] = ov["effort"]
        row["cost_weight"] = float(ov.get("cost_weight", 1.0))
        out.append(row)
    return out


def table(*, must_exist: bool = True) -> dict:
    """The merged table — the reader's entry point (route.py, cost.py)."""
    data = load_raw(must_exist=must_exist)
    return {**data, "models": merged_models(data)}


def table_freshness(data: dict, threshold_hours: float | None = None) -> dict:
    """{stale, age_hours, fetched_at, why} — the staleness clock, no network.

    Put the check here (not route.py) so cost.py and any future reader can reuse it.
    """
    threshold = threshold_hours if threshold_hours is not None else _STALE_HOURS
    fetched = data.get("fetched_at")
    age_days_val = age_days(fetched or "")
    stale = age_days_val is None or age_days_val * 24 > threshold
    age_hours = round(age_days_val * 24, 1) if age_days_val is not None else None
    why = ("never fetched — costs are seed guesses" if fetched is None else
           f"last refreshed {age_hours:.1f}h ago"
           f"{' (over threshold)' if stale else ''}")
    return {"stale": stale, "age_hours": age_hours, "fetched_at": fetched,
            "threshold_hours": threshold, "why": why}


def price_of(row: dict) -> dict:
    """The four USD-per-Mtok prices for a row, with missing ones as 0.0."""
    return {f: float(row.get(f) or 0.0) for f in PRICE_FIELDS}


# ── availability: which harnesses can this machine actually dispatch? ──────────
def _opencode_authed() -> bool:
    """opencode routes to OpenRouter/etc only if a credential is configured.

    Without this check the router would happily pick a model that fails at spawn —
    and the design says a failed dispatch surfaces to the user rather than silently
    falling back, so it must never be ROUTED to in the first place.
    """
    try:
        out = subprocess.run(["opencode", "auth", "list"], capture_output=True,
                             text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "0 credentials" not in out


def _cursor_authed() -> bool:
    """`cursor-agent status` prints `Not logged in` when there is no account."""
    try:
        out = subprocess.run(["cursor-agent", "status"], capture_output=True,
                             text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0 and "Logged in" in out.stdout \
        and "Not logged in" not in out.stdout


def harness_available(harness: str) -> bool:
    """Is this harness installed AND able to reach its provider?"""
    if shutil.which(harness) is None:
        return False
    if harness == "opencode":
        return _opencode_authed()
    if harness == "cursor-agent":
        return _cursor_authed()
    return True  # claude/codex authenticate out-of-band (subscription login)


# Cursor's own `models` command lists every model the account can select. That
# is wider than the plan. On 23.10.2026 X Plus (SuperGrok Lite) included the
# auto-bucket models (Grok, Composer, …) and nothing else. Claude was selectable
# and died on the first message: unifiedSkuLimitKind third_party_model, prepaid
# balance empty. GetCurrentPeriodUsage.autoBucketModels is the included list.
# GetUserPrepaidBilling.availableCents (omitted when zero) pays for the rest.
# Checked against api2.cursor.sh on 23.10.2026.
_CURSOR_API = "https://api2.cursor.sh"


def _cents(value) -> int:
    if value is None or value is False:
        return 0
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _cursor_access_token() -> str | None:
    """The Cursor CLI stores its access token in the macOS keychain."""
    if sys.platform != "darwin":
        return None
    try:
        out = subprocess.run(
            ["security", "find-generic-password", "-s", "cursor-access-token",
             "-a", "cursor-user", "-w"],
            capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    if out.returncode != 0:
        return None
    return out.stdout.strip() or None


def _cursor_rpc(method: str, token: str) -> dict | None:
    req = urllib.request.Request(
        f"{_CURSOR_API}/aiserver.v1.DashboardService/{method}",
        data=b"{}", method="POST",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json",
                 "Connect-Protocol-Version": "1",
                 "User-Agent": "pwc-models"})
    try:
        with urllib.request.urlopen(req, timeout=30, context=ssl_context()) as resp:
            payload = json.loads(resp.read())
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None
    return payload if isinstance(payload, dict) else None


def cursor_inclusion_from(usage: dict | None, prepaid: dict | None) -> dict | None:
    """{models, prepaid_cents} or None when the plan list is missing.

    An empty list is treated as 'could not read', not as 'the plan includes
    nothing'. A failed read must not mark every Cursor model unavailable, and
    must not mark one available either — callers leave the row alone.
    A missing availableCents means 0. Third-party models stay off until the
    balance is actually there.
    """
    if not isinstance(usage, dict) or "autoBucketModels" not in usage:
        return None
    raw = usage.get("autoBucketModels")
    if not isinstance(raw, list):
        return None
    names = {m for m in raw if isinstance(m, str) and m}
    if not names:
        return None
    cents = 0
    if isinstance(prepaid, dict):
        cents = _cents(prepaid.get("availableCents", 0))
    return {"models": names, "prepaid_cents": cents}


def cursor_plan_inclusion() -> dict | None:
    """The plan's included models and the prepaid balance, or None if unread."""
    token = _cursor_access_token()
    if not token:
        return None
    usage = _cursor_rpc("GetCurrentPeriodUsage", token)
    if usage is None:
        return None
    return cursor_inclusion_from(usage, _cursor_rpc("GetUserPrepaidBilling", token))


def cursor_plan_allows(model: str, inclusion: dict | None) -> bool | None:
    """True when the plan or prepaid credit covers `model`.

    None means the plan list could not be read. Callers leave the stored flag
    alone in that case. Treating 'unknown' as available is how a model the
    plan excludes gets a task.
    """
    if inclusion is None:
        return None
    if model in inclusion.get("models", ()):
        return True
    return _cents(inclusion.get("prepaid_cents")) > 0


def apply_cursor_plan(data: dict, inclusion: dict | None, *, authed: bool) -> None:
    """Set `available` on Cursor rows from the plan. Does not touch tiers.

    A logged-out harness is unavailable. A row `pwc maintain` has retired stays
    unavailable. When the plan list could not be read, stored flags stay as
    they are.
    """
    for row in data.get("models", []):
        if row.get("harness") != "cursor-agent":
            continue
        if row.get("retired") or not authed:
            row["available"] = False
            continue
        allowed = cursor_plan_allows(row.get("model") or "", inclusion)
        if allowed is None:
            continue
        row["available"] = allowed


# ── codex model catalog ─────────────────────────────────────────────────────────
def _codex_model_slugs() -> set[str] | None:
    """Query codex for its currently usable model slugs.

    Returns a set of slug names codex lists as runnable, or None if the
    query fails (binary missing, not installed, or unexpected output).
    """
    if shutil.which("codex") is None:
        return None
    try:
        out = subprocess.run(
            ["codex", "debug", "models"],
            capture_output=True, text=True, timeout=30,
        )
        if out.returncode != 0:
            return None
        data = json.loads(out.stdout)
        return {m["slug"] for m in data.get("models", []) if m.get("slug")}
    except (OSError, ValueError, subprocess.SubprocessError, KeyError):
        return None


# ── fetch: refresh the objective columns ──────────────────────────────────────
def catalog_id_for(model: str | None, catalog: dict) -> str | None:
    """The OpenRouter id whose last segment equals the harness model slug.

    One match is the join key `pwc models fetch` prices on. Zero matches, or
    more than one, is no match: guessing would price the wrong model. A row
    `pwc maintain` discovers has no catalog id until this runs.
    """
    if not model or not catalog:
        return None
    hits = [cid for cid in catalog if cid.rsplit("/", 1)[-1] == model]
    if len(hits) == 1:
        return hits[0]
    return None


def _openrouter_catalog() -> dict[str, dict]:
    """{catalog_id: {cost_in, cost_out, cache_read, cache_write, context}} from
    OpenRouter's free, unauthenticated catalog. Prices there are USD PER TOKEN as
    strings; the table stores USD per MILLION tokens, which is the unit humans
    reason in."""
    req = urllib.request.Request(
        OPENROUTER_MODELS_URL,
        headers={"User-Agent": "Mozilla/5.0 (Macintosh) pwc-models/1"})
    try:
        with urllib.request.urlopen(req, timeout=30, context=ssl_context()) as resp:
            payload = json.loads(resp.read())
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as e:
        fail(f"could not fetch the OpenRouter catalog: {type(e).__name__}: {e}")

    def per_mtok(v):
        try:
            return round(float(v) * 1_000_000, 4)
        except (TypeError, ValueError):
            return None

    catalog = {}
    for m in payload.get("data", []):
        pricing = m.get("pricing") or {}
        catalog[m["id"]] = {
            "cost_in": per_mtok(pricing.get("prompt")),
            "cost_out": per_mtok(pricing.get("completion")),
            "cache_read": per_mtok(pricing.get("input_cache_read")),
            "cache_write": per_mtok(pricing.get("input_cache_write")),
            "context": m.get("context_length"),
        }
    return catalog


def newest_claude_id(row: dict, catalog: dict) -> str | None:
    """The newest catalog id of a Claude alias row, if newer than the row's own.

    `claude` lists no models: an alias row (`opus`, `sonnet`, ...) moves to a new
    version on its own, and only the price catalog shows that it moved. A pinned
    row such as `claude-sonnet-4-6` is not an alias and is left alone.
    """
    family = row.get("model")
    if row.get("harness") != "claude" or not re.fullmatch(r"[a-z]+", family or ""):
        return None
    pattern = re.compile(rf"anthropic/claude-{family}-(\d+)(?:\.(\d+))?")

    def version(cid):
        m = pattern.fullmatch(cid or "")
        return (int(m[1]), int(m[2] or 0)) if m else None

    best = max((c for c in catalog if version(c)), key=version, default=None)
    current = version(row.get("catalog_id"))
    if best is None or current is None or version(best) <= current:
        return None
    return best


def compute_fetch(data: dict) -> tuple[dict, list[dict]]:
    """Return (new_table, changes). Pure-ish: does the network read, then diffs.

    `changes` is a list of {key, field, old, new} — what /pwc-find-work PROPOSES to
    the user. Nothing is written here; the caller decides.
    """
    catalog = _openrouter_catalog()
    codex_slugs = _codex_model_slugs()  # None if query failed or codex not installed
    new = copy.deepcopy(data)
    cursor_rows = any(r.get("harness") == "cursor-agent" for r in new["models"])
    cursor_authed = harness_available("cursor-agent") if cursor_rows else False
    # None when the plan list could not be read. Do not then mark Cursor models
    # available just because the CLI is logged in.
    cursor_inclusion = cursor_plan_inclusion() if cursor_authed else None
    changes = []
    for row in new["models"]:
        key = row.get("key")
        harness = row.get("harness", "")

        # A discovered row starts with catalog_id null. Fill a unique OpenRouter
        # match before pricing, or fetch can never price that model.
        if not row.get("catalog_id"):
            matched = catalog_id_for(row.get("model"), catalog)
            if matched:
                changes.append({"key": key, "field": "catalog_id", "old": None,
                                "new": matched})
                row["catalog_id"] = matched

        # A newer Claude version moves the price join. Tiers stay as they are,
        # and `tier_review` stays on the row until `set-tier` clears it.
        newer = newest_claude_id(row, catalog)
        if newer:
            changes.append({"key": key, "field": "catalog_id",
                            "old": row["catalog_id"], "new": newer,
                            "note": "newer Claude version"})
            row["tier_review"] = f"{row['catalog_id']} -> {newer}"
            row["catalog_id"] = newer

        # objective columns from the catalog
        entry = catalog.get(row.get("catalog_id"))
        if entry is None:
            if row.get("catalog_id"):
                changes.append({"key": key, "field": "catalog_id", "old": row["catalog_id"],
                                "new": None, "note": "not found in the OpenRouter catalog"})
        else:
            for field in _FETCHED_FIELDS:
                old, fresh = row.get(field), entry.get(field)
                if fresh is not None and old != fresh:
                    changes.append({"key": key, "field": field, "old": old, "new": fresh})
                    row[field] = fresh

        # availability is probed locally, not fetched.
        # codex: the binary check alone is insufficient — ChatGPT-account codex
        # silently rejects certain models the API-key variant supports. Cross-
        # reference against codex's own model catalog (the authoritative list).
        # cursor-agent: logged-in is not enough either. The CLI lists models the
        # plan does not pay for. Those stay unavailable until the plan includes
        # them or prepaid credit covers them. Tiers live in the overlay, so a
        # later fetch brings the model back without a new tier approval.
        # `retired` is set by `pwc maintain` when the harness stopped listing the
        # model. The binary being installed says nothing about that model.
        if row.get("retired"):
            avail = False
        elif harness == "codex" and codex_slugs is not None:
            avail = (shutil.which("codex") is not None
                     and row.get("model") in codex_slugs)
        elif harness == "cursor-agent":
            if not cursor_authed:
                avail = False
            else:
                avail = cursor_plan_allows(row.get("model") or "", cursor_inclusion)
        else:
            avail = harness_available(harness)
        if avail is None or row.get("available") == avail:
            continue
        change = {"key": key, "field": "available",
                  "old": row.get("available"), "new": avail}
        if harness == "cursor-agent" and avail is False and cursor_authed:
            change["note"] = ("not included in the Cursor plan, and prepaid "
                              "credit is empty")
        changes.append(change)
        row["available"] = avail

    new["fetched_at"] = now_iso()
    return new, changes


# ── commands ──────────────────────────────────────────────────────────────────
def cmd_show(args):
    data = table()
    models = data["models"]
    if args.available:
        models = [m for m in models if m.get("available")]
    emit({"fetched_at": data.get("fetched_at"),
          "age_days": age_days(data.get("fetched_at") or ""),
          "models": models,
          "overlay": data.get("overlay", {}),
          "preferences": data.get("preferences", {})})


def cmd_stale(args):
    """The refresh clock /pwc-find-work checks at step 0.

    A never-fetched table (fetched_at: null) is stale by definition — its costs are
    the seed's guesses, not reality.
    """
    p = model_table_path()
    if not p.exists():
        emit({"stale": True, "exists": False, "age_days": None,
              "threshold_days": args.days,
              "why": f"no model table at {p} — run `pwc models seed`"})
        return
    data = load_raw()
    fetched = data.get("fetched_at")
    age = age_days(fetched or "")
    stale = age is None or age > args.days
    emit({"stale": stale, "exists": True, "fetched_at": fetched, "age_days": age,
          "threshold_days": args.days,
          "why": ("never fetched — costs are seed guesses" if age is None
                  else f"last refreshed {age:.1f}d ago"
                       f"{' (over threshold)' if stale else ''}")})


def cmd_fetch(args):
    """Refresh the objective columns. --dry-run diffs WITHOUT writing.

    /pwc-find-work runs `--dry-run` first and shows the changes as proposals; it
    writes only after the user confirms — the same "surface, never auto-apply" rule
    the skill uses for task candidates.
    """
    data = load_raw(must_exist=False)
    new, changes = compute_fetch(data)
    if not args.dry_run:
        save(new)
    emit({"written": not args.dry_run, "fetched_at": new["fetched_at"],
          "changes": changes, "change_count": len(changes)})


def cmd_seed(args):
    p = model_table_path()
    if p.exists() and not args.force:
        fail(f"model table already exists at {p} — pass --force to overwrite "
             f"(this DISCARDS your overlay/tier calibration)")
    data = _seed_table()
    save(data)
    emit({"written": str(p), "models": [m["key"] for m in data["models"]],
          "note": "objective columns are empty — run `pwc models fetch` to fill them"})


def cmd_set_tier(args):
    """Write a capability correction into the overlay (never into the row).

    This is the feedback path: /pwc-report-status calls it at task close when the
    user says a model was overkill or too weak for a domain. Because it lands in the
    overlay, the next `fetch` cannot revert it.
    """
    if args.domain not in DOMAINS:
        fail(f"unknown domain {args.domain!r} — known: {', '.join(DOMAINS)}")
    if not 1 <= args.tier <= 5:
        fail(f"tier must be 1-5 (got {args.tier})")
    data = load_raw()
    if not any(m.get("key") == args.key for m in data["models"]):
        known = ", ".join(m.get("key", "?") for m in data["models"])
        fail(f"unknown model key {args.key!r} — known: {known}")
    ov = data.setdefault("overlay", {}).setdefault(args.key, {})
    tiers = ov.setdefault("tiers", {})
    old = tiers.get(args.domain)
    tiers[args.domain] = args.tier
    if args.note:
        ov["note"] = args.note
    ov["updated_at"] = now_iso()
    for row in data["models"]:
        if row.get("key") == args.key:
            row.pop("tier_review", None)
    save(data)
    emit({"key": args.key, "domain": args.domain, "old": old, "new": args.tier,
          "note": ov.get("note"), "overlay": ov})


def cmd_set_weight(args):
    """Write a per-model cost_weight into the overlay.

    A cost_weight > 1.0 makes the router rank this model as MORE expensive than its
    list price; < 1.0 makes it cheaper. The tier floor is unaffected — a weighted
    model still wins when it's the only qualified option. This is a cost lever, not a
    capability demotion.
    """
    if args.weight <= 0:
        fail(f"cost_weight must be > 0 (got {args.weight})")
    data = load_raw()
    if not any(m.get("key") == args.key for m in data["models"]):
        known = ", ".join(m.get("key", "?") for m in data["models"])
        fail(f"unknown model key {args.key!r} — known: {known}")
    ov = data.setdefault("overlay", {}).setdefault(args.key, {})
    ov["cost_weight"] = args.weight
    ov["updated_at"] = now_iso()
    save(data)
    emit({"key": args.key, "cost_weight": args.weight, "overlay": ov})


def cmd_clear_weight(args):
    """Remove a cost override instead of recording a neutral synthetic price."""
    data = load_raw()
    if not any(m.get("key") == args.key for m in data["models"]):
        known = ", ".join(m.get("key", "?") for m in data["models"])
        fail(f"unknown model key {args.key!r} — known: {known}")
    ov = data.setdefault("overlay", {}).setdefault(args.key, {})
    old = ov.pop("cost_weight", None)
    ov["updated_at"] = now_iso()
    save(data)
    emit({"key": args.key, "old": old, "cost_weight": None, "overlay": ov})


def cmd_set_effort(args):
    """Store how hard a harness should think when it launches this model.

    Lands in the overlay, so a refresh cannot clear it. The value is a launch
    setting, not a capability tier. Codex reads it as model_reasoning_effort;
    other harnesses can read the same field later.
    """
    effort = (args.effort or "").strip()
    if not effort:
        fail("effort must be a non-empty level, for example medium or high")
    data = load_raw()
    if not any(m.get("key") == args.key for m in data["models"]):
        known = ", ".join(m.get("key", "?") for m in data["models"])
        fail(f"unknown model key {args.key!r} — known: {known}")
    ov = data.setdefault("overlay", {}).setdefault(args.key, {})
    old = ov.get("effort")
    ov["effort"] = effort
    ov["updated_at"] = now_iso()
    save(data)
    emit({"key": args.key, "old": old, "effort": effort, "overlay": ov})


def cmd_set_preference(args):
    """Record user taste separately from model facts and capability calibration."""
    if not 0 <= args.strength <= 100:
        fail(f"strength must be 0-100 (got {args.strength})")
    data = load_raw()
    if not any(m.get("key") == args.key for m in data["models"]):
        known = ", ".join(m.get("key", "?") for m in data["models"])
        fail(f"unknown model key {args.key!r} — known: {known}")
    if args.expires_at:
        try:
            parsed = datetime.fromisoformat(args.expires_at.replace("Z", "+00:00"))
        except ValueError:
            fail("expires_at must be an RFC3339 timestamp, for example "
                 "2026-09-01T00:00:00Z")
        if parsed.tzinfo is None:
            fail("expires_at must include a timezone, for example "
                 "2026-09-01T00:00:00Z")
    pref = {"key": args.key, "strength": args.strength,
            "updated_at": now_iso()}
    if args.expires_at:
        pref["expires_at"] = args.expires_at
    if args.note:
        pref["note"] = args.note
    old = data.setdefault("preferences", {}).get(args.domain)
    data["preferences"][args.domain] = pref
    save(data)
    emit({"domain": args.domain, "old": old, "preference": pref})


def main(argv=None):
    p = argparse.ArgumentParser(prog="models.py", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("show", help="the merged table (overlay applied)")
    s.add_argument("--available", action="store_true",
                   help="only models this machine can actually dispatch")
    s.set_defaults(func=cmd_show)

    s = sub.add_parser("stale", help="is the table due a refresh?")
    s.add_argument("--days", type=float, default=_STALE_DAYS)
    s.set_defaults(func=cmd_stale)

    s = sub.add_parser("fetch", help="refresh objective columns from OpenRouter")
    s.add_argument("--dry-run", action="store_true",
                   help="report the changes WITHOUT writing (for confirmation)")
    s.set_defaults(func=cmd_fetch)

    s = sub.add_parser("seed", help="write the initial model table")
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_seed)

    s = sub.add_parser("set-tier", help="record a capability correction (overlay)")
    s.add_argument("--key", required=True)
    s.add_argument("--domain", required=True, choices=DOMAINS)
    s.add_argument("--tier", required=True, type=int)
    s.add_argument("--note")
    s.set_defaults(func=cmd_set_tier)

    s = sub.add_parser("set-weight", help="write a cost weight into the overlay")
    s.add_argument("--key", required=True)
    s.add_argument("--weight", required=True, type=float)
    s.set_defaults(func=cmd_set_weight)

    s = sub.add_parser("clear-weight", help="remove a cost weight from the overlay")
    s.add_argument("--key", required=True)
    s.set_defaults(func=cmd_clear_weight)

    s = sub.add_parser("set-effort",
                       help="store a launch effort level in the overlay")
    s.add_argument("--key", required=True)
    s.add_argument("--effort", required=True,
                   help="level the harness should think at, e.g. medium or high")
    s.set_defaults(func=cmd_set_effort)

    s = sub.add_parser("set-preference", help="prefer one qualified model for a domain")
    s.add_argument("--domain", required=True, choices=DOMAINS)
    s.add_argument("--key", required=True)
    s.add_argument("--strength", required=True, type=int,
                   help="target share from 0 to 100 percent")
    s.add_argument("--expires-at",
                   help="optional RFC3339 timestamp; ignored after this time")
    s.add_argument("--note")
    s.set_defaults(func=cmd_set_preference)

    args = p.parse_args(argv)
    try:
        args.func(args)
    except Exception as e:  # noqa: BLE001
        fail(f"{type(e).__name__}: {e}")


if __name__ == "__main__":
    main(sys.argv[1:])
