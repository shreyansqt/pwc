# PWC hub

The cloud control plane for PWC: a single Cloudflare Worker in front of one D1
database, serving any number of workspaces (distinguished by a `workspace`
column on every row). It mirrors `scripts/taskdb.py` operation-for-operation
so a workspace can point its `.pwc/sources.json` at `{"store": "hub", ...}`
instead of `{"store": "local"}` with no change in what the CLI/skills call.
See `docs/hub-design.md` for the full design and the reasoning behind it.

This directory is a **public template** — no real database id, domain, or
secret lives here. Your actual deployment (ids, custom domain, backup wiring)
belongs in a private instance repo; see Decision 3 in the design doc.

## Deploy your own instance

```bash
# 1. Copy hub/ into your private instance repo, then from there:
wrangler d1 create pwc-hub                                    # note the printed database_id
# paste that id into wrangler.jsonc's d1_databases[0].database_id
wrangler d1 execute pwc-hub --remote --file=schema.sql         # apply the schema
# An existing database does not pick up new columns from CREATE IF NOT EXISTS.
# For an existing hub, apply the snooze column once:
#   wrangler d1 execute pwc-hub --remote --file=../pwc/hub/migrations/0001_snoozed_until.sql
# After pulling a task_sessions change:
#   wrangler d1 execute pwc-hub --remote --command "ALTER TABLE task_sessions ADD COLUMN cwd TEXT"
# For task owners, apply once, BEFORE you deploy the new source:
#   wrangler d1 execute pwc-hub --remote --file=../pwc/hub/migrations/0002_task_owner.sql
wrangler secret put PWC_TOKEN                                  # bearer token every caller must send
# Check existing columns before deploying source that uses them:
wrangler d1 execute pwc-hub --remote --command "PRAGMA table_info(task_sessions)"
# Confirm `cwd` is present. Apply the migration above if it is missing.
wrangler deploy
# Check a real task that already exists, in each workspace:
pwc sessions --task <task-id>
```

Run `hub/conformance.py` against an empty hub workspace before releasing a hub
change. It checks `sessions` before and after a session is recorded, including
its working directory. Do not use a workspace with real tasks.

## API surface

`GET /health` needs no auth and returns `{"ok": true}`. Every other route is
`POST /w/:workspace/:op` with `Authorization: Bearer <PWC_TOKEN>` and a JSON
body of that op's fields, where `:op` is one of taskdb.py's subcommands
(`summary`, `detail`, `stale`, `parked-aging`, `events`, `find-refs`,
`find-session`, `add-task`, `update-task`, `add-ref`, `log-event`,
`set-session`, `clear-session`, `archive`, `promote`, `merge`) plus two hub-only
additions, `export` and `import`, for moving a workspace's data in or out.
