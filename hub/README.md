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

Keep your account id, database id and deploy workflow in a private instance repo,
checked out next to this one. Its `wrangler.jsonc` points `main` at
`../pwc/hub/src/index.ts` and `migrations_dir` at `../pwc/hub/migrations`.

```bash
# from the private instance repo:
wrangler d1 create pwc-hub            # put the printed database_id in wrangler.jsonc
wrangler d1 migrations apply pwc-hub --remote
wrangler secret put PWC_TOKEN         # bearer token every caller must send
wrangler deploy
pwc sessions --task <task-id>         # check a real task, in each workspace
```

## Schema changes

`migrations/` is the only source of the hub schema. To change it, add the next
numbered file. Never edit a file that a database already ran.

Deploy in this order:

```bash
wrangler d1 time-travel info pwc-hub            # note the bookmark
wrangler deployments status                     # note the current version
python3 ../pwc/hub/baseline.py --remote         # safe to run every time
wrangler d1 migrations apply pwc-hub --remote
wrangler deploy
PWC_HUB_TOKEN=... python3 ../pwc/hub/smoke.py --url https://<your-hub>
```

`baseline.py` adopts a database that was built by hand, before migrations were
tracked. It records the migrations whose columns already exist. It stops when the
tables do not match a known state.

Roll back:

- Source: `wrangler rollback <version-id>`. Migrations here only add, so older
  source still works with a newer schema.
- Data: `wrangler d1 time-travel restore pwc-hub --bookmark=<bookmark>`. This
  also removes every write made after the bookmark.

## Test

```bash
hub/test_hub.py --wrangler "npx wrangler"
```

It uses only throwaway local databases. It checks a fresh database with
`conformance.py`, an upgrade from a hand-built schema, and an unexpected schema.
Run `conformance.py` against empty or throwaway hub workspaces only, never
against production.

## API surface

`GET /health` needs no auth and returns `{"ok": true}`. Every other route is
`POST /w/:workspace/:op` with `Authorization: Bearer <PWC_TOKEN>` and a JSON
body of that op's fields, where `:op` is one of taskdb.py's subcommands
(`summary`, `detail`, `stale`, `parked-aging`, `events`, `find-refs`,
`find-session`, `add-task`, `update-task`, `add-ref`, `log-event`,
`set-session`, `clear-session`, `archive`, `promote`, `merge`) plus two hub-only
additions, `export` and `import`, for moving a workspace's data in or out.
