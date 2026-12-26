# pwc interrupt

Stop the running turn of a T3 Code thread. `t3 thread send` only queues a
message for the next turn. `pwc interrupt` does what the Stop button does.

## Usage

```sh
pwc interrupt <thread id> [--reason TEXT] [--timeout SECONDS]
```

The thread id may have the `t3:` prefix that PWC records as a session id.

To redirect a busy worker, queue the new instruction first, then interrupt.
The queued message runs as the next turn.

```sh
t3 thread send <thread id> "Stop that. Do this instead: ..."
pwc interrupt <thread id>
```

## Output

One JSON line on stdout. Errors go to stderr.

```json
{"threadId": "mcp:1234", "runId": "run:...", "status": "interrupted"}
```

| Exit code | Meaning |
|---|---|
| 0 | The turn stopped. `status` is the final status of the run. |
| 1 | Failed: T3 server not reachable, request refused, or API changed. |
| 2 | Usage error. |
| 3 | No turn was running (`status`: `no_active_run`). Nothing was sent. |
| 4 | Thread not found. |
| 5 | T3 accepted the request, but the turn still ran after the timeout (default 30 s). |

## What it relies on

Checked with **T3 Code 0.1.13**. These are internal interfaces of T3, so an
update can change them.

- `~/.t3/userdata/server-runtime.json` (or under `T3CODE_HOME`): server origin.
- `t3 auth session issue` / `revoke`: local bearer session.
- `GET /api/orchestration/threads/<id>/bounded`: the runs of the thread.
- `POST /api/auth/websocket-ticket`, then `GET /ws?wsTicket=…&orchestrationProtocol=2`.
- WebSocket RPC `orchestration.dispatchCommand` with a `run.interrupt` command.

The MCP tool `t3_thread_interrupt` is not used. A locally issued session can
only interrupt threads in the approval-required mode through `/mcp`.

## Access

Each call issues a session with the scopes `orchestration:read` and
`orchestration:operate` and a lifetime of 5 minutes, and revokes it at the end.
The token stays in memory. Nothing is stored. The command refuses a server
origin that is not loopback.
