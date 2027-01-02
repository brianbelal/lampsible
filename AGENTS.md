# AGENTS.md

## Project snapshot
- Python package (`pyproject.toml`, `src/` layout, Python >=3.9); CLI
  entrypoint: `lampsible = lampsible:cli.main` (`src/lampsible/cli.py`).
- Core flow: `cli.py` parses args -> `ArgValidator` (`arg_validator.py`)
  validates/prompts/defaults -> `Lampsible` (`lampsible.py`) builds Ansible
  Runner inventory/vars and runs a playbook from
  `src/lampsible/project/<action>.yml`.
- `action` names map directly to playbooks in `src/lampsible/project/` (see
  `SUPPORTED_ACTIONS` in `src/lampsible/constants.py`); keep CLI choices,
  constants, and playbook filenames in sync.
- Ansible Galaxy deps are declared in
  `src/lampsible/project/ansible-galaxy-requirements.yml`;
  `helpers.find_package_project_dir()` locates packaged `lampsible/project` at
  runtime.

## Dev/setup commands (verified)
- Editable install (from `CONTRIBUTING.md`):
  ```bash
  python -m venv .venv
  source .venv/bin/activate
  python -m pip install --editable .
  ```
- Run locally/CLI: `lampsible localhost <action> [options]` or
  `lampsible user@host <action> [options]` (see `README.md` for action-specific
  flags).
- Docs build (Sphinx): `make -C docs html` (uses `docs/Makefile`).

## Tests (important)
- Tests are live integration tests (`test/test_lampsible.py`), not
  unit/mocked tests: they run Ansible against a real target and
  install/configure services with insecure test passwords.
- Required env: `LAMPSIBLE_REMOTE=realuser@your-real-server.com` (or use
  localhost/private host; test will prompt for local sudo and disable certbot
  for local/private hosts).
- Optional env for Laravel test only: `LAMPSIBLE_LARAVEL_NAME=...` and
  `LAMPSIBLE_LARAVEL_PATH=/path/to/app.tar.gz`.
- Prefer running one test at a time and rebuilding/tearing down the target
  between cases:
  ```bash
  python -m unittest test.test_lampsible.TestLampsible.test_wordpress
  ```
- Full `python -m unittest` is risky: cases conflict on the same host (and
  README notes known Composer/working-dir edge-case failures when stacking
  installs).

## Repo-specific gotchas
- No CI workflow, lint, or typecheck config is present in the repo; do not
  assume formatter/linter commands.
- When changing behavior, check both layers: Python arg/validation/default
  logic (`cli.py`, `arg_validator.py`, `constants.py`, `lampsible.py`) and
  Ansible playbooks/roles under `src/lampsible/project/`.
- `README.md` is user-facing CLI/library docs; `CONTRIBUTING.md` contains the
  only repo-local dev/test workflow notes—keep AGENTS/README claims aligned
  with code.
- Contribution flow (`CONTRIBUTING.md`): PRs target `dev/v2` (current develop
  branch); branch/commit naming like `feature/gh-9-...` is preferred but not
  required.
