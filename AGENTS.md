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
- `test/test_lampsible.py` is the safe default: mocked unit/config tests (no
  Ansible run, no remote host, no system changes). Run all with:
  ```bash
  python -m unittest test.test_lampsible
  ```
  Add new config tests there using the existing mocked helpers
  (`make`/`run_lampsible`/`run_lampsible_obj`; assert `playbook`/`extravars`),
  not real Ansible.
- `test/test_lampsible_integration.py` is opt-in live integration tests: they
  run Ansible against a real target and install/configure services with insecure
  test passwords. Do not run against a non-disposable host.
- Integration env: `LAMPSIBLE_REMOTE=realuser@your-real-server.com` (or a
  localhost/private host; local/private targets prompt for local sudo and
  disable certbot). Optional for Laravel case only: `LAMPSIBLE_LARAVEL_NAME=...`
  and `LAMPSIBLE_LARAVEL_PATH=/path/to/app.tar.gz`.
- Run integration cases one at a time and rebuild/tear down the target between
  cases:
  ```bash
  python -m unittest test.test_lampsible_integration.TestLampsibleIntegration.test_wordpress
  ```
- `python -m unittest` discovers both files; integration cases skip unless
  `LAMPSIBLE_REMOTE` is set.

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
