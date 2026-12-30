---
name: pwc-setup-workspace
description: Onboard a workspace to PWC — figure out which external sources of work apply here (Jira, GitHub, Slack, email) and how to query each, then write the per-workspace sources config that /pwc-find-work uses. Run this once per workspace, or again to change what /pwc-find-work scans.
---

# /pwc-setup-workspace

Set up (or reconfigure) what work PWC pulls into *this* workspace. Different
workspaces draw work from different places — one is Jira + GitHub + Slack, another
is just GitHub, another only local notes — so the sources `/pwc-find-work` scans are
configured per workspace, not hardcoded. This command figures out what applies
here, with you, and writes the config.

The result is `<workspace>/.pwc/sources.json`. `/pwc-find-work` reads it; nothing else
depends on the exact contents, so it's safe to re-run anytime to adjust.

## Configuration

- **CLI**: `pwc` — on PATH (installed by `install.sh` as `~/.local/bin/pwc`). All task-database access goes through it; never read or write the database directly.
- **Workspace**: the current directory; config written to `<workspace>/.pwc/sources.json`.

## Tools

- `pwc sources show` — current config (empty if none yet).
- `pwc sources set --json -` — write the config (JSON on stdin).
  **Note:** `set` replaces the *whole* config — carry over any existing keys you
  aren't changing.
- **Detection** (read-only, to suggest sensible defaults): `gh auth status` and
  `gh repo list <org>` for GitHub; the Atlassian MCP tools for Jira projects; the
  Slack tools for channels; check whether a Gmail/email integration is connected.

## Steps

1. **Show the current config** with `pwc sources show` so the user sees what's
   already set (if re-running).

2. **Detect what's available** — don't make the user recall everything. Probe
   read-only:
   - GitHub: `gh auth status` (is it authed? as whom?), and the org(s) they work in.
   - Jira: list accessible projects via the Atlassian MCP, and who "currentUser" is.
   - Slack: which channels they're in / care about.
   - Email: is an account connected?

3. **Ask, source by source**, what to enable and the key parameters. Keep it short —
   propose detected defaults, let the user confirm or adjust:
   - **Jira** — which project key? what JQL defines "my work" (default:
     `assignee = currentUser() AND statusCategory != Done`)?
   - **GitHub** — which org? watch for review-requests, assigned issues, or both?
   - **Slack** — which channels to scan for mentions/threads worth tracking?
   - **Email** — enable? which account/labels signal actionable mail?
   Sources the user doesn't want are recorded with `"enabled": false` (so it's
   clear they were considered and declined, and easy to turn on later).

4. **Confirm the id conventions** — how a new task's *id* is derived from each
   source. These are meaningful ids, not numbers. Propose sensible defaults and let
   the user adjust:
   - **Jira** → `"jira-key"` (use the ticket key itself, e.g. `ABC-874`). This is
     almost always what you want for Jira.
   - **GitHub / Slack / email / etc.** → `"<prefix>-slug"` — a prefix plus a slug of
     the title (e.g. `slack-deploy-window`, `email-invoice-priya`). Confirm the
     prefix per source (defaults: the source name).
   - **General fallback** (`id_fallback`, top-level) → for tasks that span multiple
     sources or have none. Default `"task-slug"` (a plain title slug, `task-` prefix
     optional). Confirm one value.
   Store each source's choice as `"id_convention"` on that source, and the fallback
   as a top-level `"id_fallback"`.

5. **Configure skill hints** — which existing skills map to which kinds of task, so
   `/pwc-start-work` can *suggest* the right skill in a worker's seed (instead of the
   user imposing it later). **Scan the available skills first** — list the skill
   directories (e.g. the team-skills repo, or `~/.claude/skills/`) and read each
   `SKILL.md`'s `description` — then propose a `task-type → skill(s)` map and let the
   user confirm/adjust. Map by what the task *is*, e.g.:
   - a PR-review task → `code-review` (+ `request-review` to announce)
   - starting a Jira ticket (build work) → `start-ticket`; needing a new ticket → `create-ticket`
   - a task whose output is a Slack message → `slack-message`
   - investigation / data lookup → `db-query`, `service-cli`
   - and any one-off domain skills present (release, delete-customer, trigger-job, …)
   Store as a top-level `"skill_hints"` object: `{"<task-type-or-signal>": ["<skill>", …]}`.
   A key that is not a task type is a narrower label. When `/pwc-find-work` queues a
   task and that label names the work, it logs the label's skills on the task as a
   `skill` event. `/pwc-start-work` reads that event before this map. Keep it to
   skills that actually exist in the scan. This is optional — skip if the user has
   no skills set up.

6. **Capture the priority model** — how this workspace decides P1/P2/P3. This is
   **workspace policy** (it depends on the workspace's Jira columns, team conventions,
   and single- vs multi-user shape), so it lives in config, NOT hardcoded in find-work /
   pick-work. Ask the user how they want tasks prioritized, in their own terms — what
   makes something top priority (a committed queue? someone blocked on them? a
   deadline?), what's middle (came-up / could-pick-up / non-blocking reviews?), what's
   backlog. Propose the generic default as a starting point and let them refine:
   - **`1`** — someone's actively waiting on the user (review/input/answer), or a
     customer/deadline is at stake.
   - **`2`** — active work that's theirs to drive but blocks no one right now.
   - **`3`** — solo / research with no one waiting.
   Store as a top-level `"priority"` object with a free-text `"model"` (the full prose
   rules, including any literal Jira column names this workspace uses) and an optional
   `"tiers": {"1": "...", "2": "...", "3": "..."}` one-line summary per tier. This is
   optional — skip it and the skills fall back to the generic default above.

6b. **Capture the routing policy (optional)** — which coding agent (harness) and
   model each kind of task's worker should run in. Skip entirely unless the user
   has (or plans) more than one harness/subscription — the default is "everything
   on claude with its default model" and needs no config. When they do want it:
   store as a top-level `"routing"` object —
   `{"default": {"harness": "claude", "model": null}, "rules": [{"match": {"type": "..."}, "harness": "...", "model": "...", "why": "..."}], "notes": "<judgment guidance>"}`.
   `/pwc-find-work` applies it when queueing (first matching rule, else default,
   user-overridable); `/pwc-start-work` dispatches with what the task carries. Like
   the priority model, rules are judgment guidance, not a mechanical matcher — the
   `why` on each rule is what lets the coordinator deviate sensibly.

6c. **Register remote runhosts (optional)** — always-on machines workers can be
   dispatched to over SSH + tmux (they survive the laptop sleeping). Skip unless
   the user has one. Shape, as a top-level `"runhosts"` object:
   `{"<name>": {"ssh": "<ssh-config alias>", "workspace_root": "<remote path of this workspace>", "pre": "<how to bring the connection up, e.g. a Tailscale check>", "notes": "<what it's good for / can't reach>"}}`.
   Confirm key-auth SSH works and the workspace repos exist at `workspace_root`
   on the host; note that remote workers can't reach this machine's MCP
   connectors, VPN-gated databases, or a browser. A task is routed there via its
   `runhost` field (settable by routing rules or per task).

6d. **Set a default owner (optional)** — only for a board that several people share.
   Store the name as a top-level `"default_owner"` string. `pwc add-task` uses it
   when it gets no `--owner`. Skip it for a single-user workspace.

7. **Write the config** by piping the assembled JSON to `pwc sources set --json -`.
   The shape is
   `{"sources": {"<name>": {"enabled": <bool>, "id_convention": "...", ...params}}, "id_fallback": "task-slug", "skill_hints": {...}, "priority": {"model": "...", "tiers": {...}}, "routing": {...}, "runhosts": {...}, "default_owner": "<name>"}`.
   `set` replaces the whole file. On a re-run, start from `pwc sources show` and
   keep every key that the user did not change.
   Heed any validation warnings it prints (e.g. an enabled source missing a required
   field) and fix them with the user before finishing.

8. **Confirm** what was written and tell the user they can now run `/pwc-find-work` to
   scan these sources, and re-run `/pwc-setup-workspace` anytime to change them (incl.
   the skill hints and priority model, as conventions evolve).

## Notes

- This only configures **what to scan** — it doesn't fetch work itself. `/pwc-find-work`
  does the scanning and surfaces candidates (which the user confirms before anything
  is queued). Setup and finding are separate steps.
- Detection is best-effort. If a source can't be auto-detected (e.g. an MCP isn't
  connected this session), just ask the user for the values directly.
- The config is plain JSON in `.pwc/` — it can be hand-edited too, but `pwc sources`
  is the canonical path (it validates the shape).
