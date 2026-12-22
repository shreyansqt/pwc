# t3-notify: webhook when a T3 thread stops running

`t3-notify` tells a coordinator at once when a T3 Code thread leaves `running`.
The coordinator no longer needs to poll every 5 minutes.

## Why a separate watcher

T3 Code ships as a closed binary with no hook or webhook, and `t3 serve` has no
event output. This tool therefore runs next to T3. It reads T3's local state
database (`~/.t3/userdata/statev2.sqlite`) **read-only** every 2 seconds. It
never writes to T3, never opens a port, and uses only the Python standard
library. Nothing in `t3` or `pwc` changes.

The database layout is an internal detail of T3. If a T3 update changes it,
`t3-notify` logs `database read failed` and keeps retrying. Run
`pytest tests/test_t3_notify.py` and adjust `snapshot()` in
`scripts/t3_notify.py`.

## Statuses

| Status | Meaning |
|---|---|
| `idle` | the thread has no run yet |
| `running` | a run is queued, starting or running |
| `needs-input` | a run waits for an answer or an approval |
| `completed` | the last run finished normally |
| `error` | the last run failed |
| `interrupted` | the last run was stopped, or cancelled after it started |

A webhook fires when the previous status is `running` or `needs-input` and the
new status is another status that is not `running`. Subagent threads are
skipped unless `include_subagents` is true.

## Setup (5 steps)

1. Link the command: `ln -sfn ~/workspaces/side-projects/pwc/scripts/t3_notify.py ~/.local/bin/t3-notify`
   (`install.sh` does this too).
2. Create the config **outside git**, readable only by you:
   ```sh
   mkdir -p ~/.config/t3-notify
   cp ~/workspaces/side-projects/pwc/docs/t3-notify/config.example.json ~/.config/t3-notify/config.json
   chmod 600 ~/.config/t3-notify/config.json
   ```
   Edit it: set `url`, and `secretFile` (path to a file that holds the signing
   secret, mode 600) or `secret`. You can also set `bearer` / `bearerFile`
   (sent as `Authorization: Bearer ...`). To define one target without a file,
   set `T3_NOTIFY_URL` plus `T3_NOTIFY_SECRET_FILE` (or `T3_NOTIFY_SECRET`) and
   `T3_NOTIFY_BEARER`. The tool trims the trailing newline of a secret file and
   never prints the secret.
3. Check the config: `t3-notify status` (secrets are hidden).
4. Send a test event: `t3-notify test`. Each target prints `ok` or `FAIL`. To send your own body instead of the
   synthetic event, use `t3-notify test --body '{"event":"test"}'`.
5. Run it as a service (macOS):
   ```sh
   mkdir -p ~/.local/state/t3-notify
   sed -e "s|__SCRIPT__|$HOME/workspaces/side-projects/pwc/scripts/t3_notify.py|" \
       -e "s|__HOME__|$HOME|g" \
       ~/workspaces/side-projects/pwc/docs/t3-notify/com.t3-notify.plist.template \
       > ~/Library/LaunchAgents/com.t3-notify.plist
   launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.t3-notify.plist
   ```
   Log: `~/.local/state/t3-notify/t3-notify.log`. Stop it with
   `launchctl bootout gui/$(id -u)/com.t3-notify`.

The first start takes a silent baseline. It sends no event for threads that
already exist. After a restart, it compares with the saved state
(`~/.local/state/t3-notify/state.json`), so a thread that finished while the
watcher was down still fires once.

## Config keys

| Key | Default | Meaning |
|---|---|---|
| `targets[].url` | required | `http` or `https` URL that receives the POST |
| `targets[].secretFile` | none | Path to a file holding the HMAC-SHA256 signing secret (preferred) |
| `targets[].secret` | none | The signing secret inline (use `secretFile` instead when you can) |
| `targets[].signatureHeader` | `X-T3-Notify-Signature` | Name of the signature header |
| `targets[].bearer` / `bearerFile` | none | Token sent as `Authorization: Bearer` |
| `targets[].statuses` | all | Send only these new statuses |
| `targets[].timeout` | 10 | Seconds per request |
| `interval` | 2 | Seconds between database reads |
| `snippet_chars` | 600 | Length of the last assistant message. `0` removes it |
| `include_subagents` | false | Also notify for subagent threads |
| `db_path` | `~/.t3/userdata/statev2.sqlite` | T3 state database |
| `state_dir` | `~/.local/state/t3-notify` | State, dead letters |
| `link_base` | `https://app.t3.codes/threads` | Prefix for the thread link |
| `whitelist_path` | `~/.config/t3-notify/whitelist.txt` | Thread whitelist file (env `T3_NOTIFY_WHITELIST`) |

Set the config path with `--config` or `T3_NOTIFY_CONFIG`.

## Thread whitelist

Use the whitelist when only some threads must fire a webhook. For example, only the
threads that a coordinator spawned.

- If the whitelist file exists, only the thread IDs in it fire (default deny).
  An empty file denies every thread.
- If the file does not exist, every thread fires.
- The watcher drops other events and logs `ignored non-whitelisted thread <id>`.
- The watcher reads the file on every poll. Changes need no restart.
- If the file exists but cannot be read, the watcher denies every thread.
- `test` events ignore the whitelist.

The file has one thread ID per line. Text after `#` is a note.

```sh
t3_notify.py whitelist list
t3_notify.py whitelist add mcp:<uuid> --note "Taxes catch-up"
t3_notify.py whitelist remove mcp:<uuid>
```

The commands drop a leading `t3:` (the PWC session prefix), so `t3:mcp:<uuid>`
and `mcp:<uuid>` are the same entry.

`pwc spawn --notify` (t3 launcher only) adds the worker thread after
`t3 thread show` finds it. The note is the task ID. Without `--notify`, spawn
adds nothing. If the whitelist file does not exist, spawn does not create it,
because every thread already fires. A registration failure does not fail the
spawn: the JSON result shows `"notify": "failed"` and `notify_error`.

To turn the whitelist off, delete the file.

## The request

`POST` with `Content-Type: application/json`, and these headers:

| Header | Value |
|---|---|
| `X-T3-Notify-Signature` | `t=<unix seconds>,v1=<hex HMAC-SHA256 of "<t>.<raw body>">`; only with a secret. The name is configurable. |
| `X-T3-Event` | `t3.thread.status_changed` |
| `X-T3-Delivery` | unique id of this event (use it to drop duplicates) |
| `Authorization` | `Bearer <token>`; only with a `bearer` |

Body:

```json
{
  "event": "t3.thread.status_changed",
  "schema": 1,
  "id": "6da1d615-85b2-4325-8467-bbc3c4e02578",
  "timestamp": "2026-12-19T23:54:12.657+00:00",
  "host": "GrumpyOrange.local",
  "previous_status": "running",
  "status": "completed",
  "thread": {
    "id": "mcp:1055cd34-...",
    "title": "Coordinator operating manual ...",
    "link": "https://app.t3.codes/threads/<environment-id>/<thread-id>",
    "parent_thread_id": null,
    "provider": "claudeAgent",
    "model": "claude-sonnet-5-5",
    "branch": "main",
    "workdir": "/Users/grumpyorange/workspaces/home-admin",
    "project": {"id": "...", "title": "home-admin", "root": "/Users/grumpyorange/workspaces/home-admin"}
  },
  "run_id": "run:thread:...:ordinal:1",
  "pending_requests": [],
  "last_assistant_message": {"text": "...", "truncated": true, "at": "2026-12-19T23:53:58Z"}
}
```

`pending_requests` lists the kinds of open requests (for example `user_input`)
when the status is `needs-input`. `workdir` is the worktree when the thread has
one, else the project root. `test` is `true` on events from `t3-notify test`.

## Plug in a receiver

1. Accept `POST`. Answer with any `2xx` status. A `5xx`, `429` or a network
   error is retried after 2, 10 and 30 seconds. Other `4xx` codes are final.
2. Verify the signature: split the header into `t` and `v1`. Compute
   HMAC-SHA256 over `t + "." + raw body` with the shared secret. Compare in
   constant time. Reject a `t` older than 5 minutes. A working example is `docs/t3-notify/receiver_example.py`.
3. Drop duplicates by `X-T3-Delivery`. Delivery is at least once.
4. Act on `status`: for `completed` read the thread and merge; for
   `needs-input` ask the user; for `error` look at the log.

Events that fail all retries go to `~/.local/state/t3-notify/failed.jsonl`.

## Security notes

- The tool only sends outbound requests. It opens no port.
- The message snippet leaves this machine. Set `snippet_chars` to `0` for a
  receiver you do not fully trust.
- Use `https` for any non-local URL. The tool warns when a secret goes over
  plain `http`.
- To reach a receiver on another machine, expose that receiver. That is
  outside this tool, and it needs its own authentication decision.

## Test

```sh
uv run --no-project --with pytest python -m pytest tests/test_t3_notify.py
t3-notify once      # shows how many events would fire since the last saved state
```
