---
name: pwc-snooze
description: Snooze a PWC task and its T3 thread until a chosen date.
---

# Snooze a task

1. Resolve the task with `pwc detail --task <id>`. If no ID was given, use the current T3 thread ID with `pwc find-session --session-id t3:<thread-id>`. Ask for the task if it cannot be resolved.
2. Ask for the wake date if it was not supplied. Convert the start of that date in the user's local time to an ISO 8601 UTC timestamp. Reject a past timestamp.
3. Find the T3 thread in the task's `session_id` (`t3:<thread-id>`). If the task has no T3 thread, tell the user and stop. Do not select a different thread by guessing.
4. Read the thread with T3 `t3_thread_read`. Save its existing snooze state and date. Use T3 `t3_thread_organize` with `action: snooze`, the thread ID and `snoozedUntil` set to the timestamp. If this fails, stop and report the error.
5. Run `pwc update-task --task <id> --status snoozed --snoozed-until <timestamp>`. If this fails, restore the prior T3 snooze date, or use `action: unsnooze` if it was not snoozed. Report any failure to undo it.
6. Confirm the task and date. `pwc summary` returns expired snoozes to pending when the board is read. Existing blocked tasks do not change.
