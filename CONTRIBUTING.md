# Lampsible Contributing Guidelines

Thank you for your interest in Lampsible. This document will help to make it easier
for you to contribute code.

## Setting up your development environment

Something like this should work:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --editable .
```

## Branching guidelines

All code changes are made through pull requests via the latest develop branch, currently `dev/v2`.
Though not strictly required, it would be a big help if you name your topic branch
something like `feature/gh-9-some-github-issue` or `bugfix/gh-10-other-github-issue`,
and include that branch name into the header line of your commit message, something like this:
```bash
feature/gh-9-some-github-issue

- Implement the feature like this or that.
```


## Unit tests

When possible, please include unit tests for your changes. The default test
suite is `test/test_lampsible.py` and is safe to run locally: it uses mocked
Ansible Runner/Galaxy calls and asserts the generated config (no remote host,
no system changes).

```bash
python -m unittest test.test_lampsible
```

### Writing a unit test

Add tests to `test/test_lampsible.py`. The helpers handle the mocking/boilerplate;
assert the config Lampsible would pass to Ansible (`playbook`, `extravars`,
`inventory`/properties as relevant).

Normal action/config case:

```python
def test_my_action(self):
    r = self.run_lampsible(action='my-action', database_name='mydb')
    self.assertEqual(r.playbook, 'my-action.yml')
    self.assertEqual(r.extravars['database_name'], 'mydb')
```

When you need to mutate the object before `run()`:

```python
def test_my_case(self):
    lampsible = self.make(action='mysql', database_name='mydb')
    lampsible.set_database_bind_address('0.0.0.0')
    r = self.run_lampsible_obj(lampsible)
    self.assertEqual(r.extravars['database_bind_address'], '0.0.0.0')
```

For CLI wiring, see `test_cli_phpmyadmin_extensions()` (mocks argv + password
prompt + Ansible Runner). For `dump-ansible-facts` / Galaxy install, see the
existing tests that patch `run_command` instead of `runner_interface.run`.

## Integration tests (opt-in, real host)

`test/test_lampsible_integration.py` contains live integration tests. These run
Ansible for real, install/configure services on a real target, and use insecure
test passwords. Only run them against a disposable host.

```bash
export LAMPSIBLE_REMOTE=realuser@your-real-server.com
# Optional: only needed for the Laravel integration case.
export LAMPSIBLE_LARAVEL_NAME=my-laravel-app
export LAMPSIBLE_LARAVEL_PATH=/path/to/my-laravel-app-2.0.tar.gz
python -m unittest test.test_lampsible_integration.TestLampsibleIntegration.test_wordpress
```

Run integration cases one at a time and rebuild/tear down the target between
cases. `python -m unittest` discovers both files, but integration cases skip
unless `LAMPSIBLE_REMOTE` is set.
