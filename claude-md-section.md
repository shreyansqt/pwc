<!-- PWC:START (managed by install.sh — edit in the pwc repo, not here) -->
## PWC — work coordination

This workspace uses **PWC** to track in-flight work. Tasks live in a local database
(`.pwc/taskdb.db`); the commands are global skills:

- `/pwc-setup-workspace` — configure which sources of work this workspace draws from (once).
- `/pwc-find-work` — scan those sources for new tasks and queue the ones you confirm.
- `/pwc-show-work` — see where all tracked work stands (the briefing).
- `/pwc-pick-work` — suggest what to do next.
- `/pwc-start-work` — act on a task: spawn a worker (own tab) or handle it inline.
- `/pwc-report-status` — record where a task stands.
- `/pwc-retitle` — restore this session's name and tab title (e.g. after `/restart`). Any session can run it.
- `/pwc-done` — a worker's closing step: log the outcome, close the tracker issue, mark the task done (or `--blocked`), close the tab.

To see where your work stands, run `/pwc-show-work`. If you were spawned as a worker
on a specific task, just do that task — the PWC commands are for coordinating work,
not for a worker to run (except `/pwc-retitle`, which any session may run, and `/pwc-done`, the worker's closing step).

To change the installed PWC skill names, ask the coordinator to run the PWC
installer with the workspace path and either `pwc` or `short` as its second
argument. The installer keeps the last choice when no choice is given. It stops
if another skill occupies a required name. Restart the agent session after switching.
Run the installer again after updating PWC to refresh installed skill copies.
<!-- PWC:END -->
