# Repository workflow

- Work directly on `main` and push completed changes there.
- Never create or merge a pull request for this repository.
- Preserve unrelated working-tree changes when committing or pushing.

## This repository is public

- Never write a personal or client detail here: names of people, clients or
  machines, email addresses, ticket numbers, home folder paths, plan sizes, or
  notes about one user's own work.
- Use made-up examples: `acme`, `ABC-123`, `Sam`, `Robin`, `buildbox`, `/Users/me`.
- Personal settings go in `~/.config/pwc/`. Personal notes go in a private repository.
- `scripts/leak_check.py` blocks the push and checks every push on GitHub. Never
  skip it with `--no-verify`.
