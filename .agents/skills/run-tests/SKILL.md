---
name: run-tests
description: Runs and writes tests (sanity, unit, integration) for the ansible.mariadb Ansible collection using ansible-test. Use when asked to run, check, or write tests for a module or utility. Do not use for PR reviews or questions unrelated to testing.
---

# Skill: run-tests

## Purpose

Run and write tests for the `ansible.mariadb` Ansible collection. Covers sanity, unit, and integration tests using `ansible-test`.

## When to Invoke

TRIGGER when:
- A user asks to run tests, check tests, or verify changes with tests
- A user asks how to test a module or utility
- A user asks to write tests for new or modified code

DO NOT TRIGGER when:
- Reviewing a PR for overall quality (use `.agents/skills/pr-review/SKILL.md` instead)
- The question is about module logic unrelated to testing

## Test Infrastructure

CI uses two independent ansible-core matrices:

- `.github/workflows/nox.yml` runs antsibull-nox sessions for ansible-core `2.18` to `2.22` and `devel`, as configured by `antsibull-nox.toml`.
- `.github/workflows/certification.yml` runs the Red Hat partner certification workflow. It auto-detects the minimum version from `requires_ansible` in `meta/runtime.yml`. Because this collection declares `requires_ansible: '>=2.16.0'`, certification also runs sanity with `stable-2.16`. This version is not part of the nox matrix.

Do not use the host's `ansible-test --version` as proof that a CI matrix passes. The host package validates only the ansible-core version that is installed.

### Local prerequisites

The recommended local workflow is antsibull-nox, which installs each tool and ansible-core version in isolated nox environments. You do not need to install a specific `ansible-test` or `ansible-lint` version on the workstation.

The `noxfile.py` metadata declares `nox[pbs]`, so nox downloads a standalone Python under `~/.local/share/nox/pythons` when no compatible interpreter is installed. Do not install a versioned system Python such as `python3.12` for these tests.

Fedora:

```bash
sudo dnf install make pipx podman python3
```

Debian/Ubuntu:

```bash
sudo apt update
sudo apt install make pipx podman python3
```

macOS with Homebrew:

```bash
brew install make pipx podman
```

Then:

```bash
pipx ensurepath
# Open a new shell after ensurepath
export ANSIBLE_TEST_PREFER_PODMAN=true
podman info
```

The collection must be installed at `ansible_collections/ansible/mariadb/` (relative to a directory on `ANSIBLE_COLLECTIONS_PATHS`) for imports to resolve correctly. See `TESTING.md` for the complete setup, including the certification `stable-2.16` reproduction.

If nox reports `uv binary not found` and then installs a managed Python, this is normal: the `pbs` extra is handling the download. If it reports that nox was installed without the `[pbs]` extra, use `pipx run --refresh noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-sanity-2.18` to rebuild a stale script environment.

---

## Test Commands

### Sanity

Run the CI nox matrix from the collection root. Options after `noxfile.py` are passed to nox; pipx options such as `--refresh` must appear before the script. The examples use the long form of nox's `-R` (`--reuse-existing-virtualenvs --no-install`) and nox's `-e` (`--session`):

```bash
pipx run noxfile.py --list
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-sanity-2.18
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-sanity-2.19
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-sanity-2.20
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-sanity-2.21
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-sanity-2.22
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-sanity-devel
```

To reproduce the certification `stable-2.16` run without uv or a versioned system Python, use pipx's standalone Python support:

```bash
pipx run --python 3.12 --fetch-python=missing --spec 'ansible-core==2.16.19' ansible-test --version
pipx run --python 3.12 --fetch-python=missing --spec 'ansible-core==2.16.19' ansible-test sanity --docker default -v
```

A direct `ansible-test sanity ...` command is valid, but it validates only the ansible-core version installed in the active environment. Do not use it to claim compatibility with a different CI matrix entry.

### Unit

Run the CI nox matrix:

```bash
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-units-2.18
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-units-2.19
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-units-2.20
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-units-2.21
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-units-2.22
pipx run noxfile.py --reuse-existing-virtualenvs --no-install --session ansible-test-units-devel
```

Or, from a matching ansible-core environment:

```bash
ansible-test units tests/unit/plugins/modules/test_mariadb_info.py --docker default -v
ansible-test units tests/unit/plugins/module_utils/test_connect.py --docker default -v
```

Unit tests live under `tests/unit/plugins/` and use the **PyTest** framework. Every new function or class method MUST have a corresponding unit test.

### Integration

Runs integration tests against a live MariaDB instance (started by Docker):

```bash
ansible-test integration test_mariadb_db --docker default -vvv
ansible-test integration test_mariadb_user --docker default -vvv
```

Integration tests live under `tests/integration/targets/<module_name>/`. Each target declares `setup_controller` as a dependency in `tests/integration/targets/<name>/meta/main.yml` — this target installs Python dependencies and configures the test environment.

### Integration via Makefile

The project provides a Makefile (documented in `TESTING.md`) that handles spinning up a primary database and two replicas in Podman containers. This is the recommended way to run integration tests locally:

```bash
# Run all targets against MariaDB 11.8.7 with pymysql 1.1.1
make ansible="stable-2.17" db_engine_version="11.8.7" connector_name="pymysql" connector_version="1.1.1"

# MariaDB example
make ansible="stable-2.17" db_engine_version="11.8.7" connector_name="pymysql" connector_version="1.1.1"
```

Key Makefile options: `db_engine_version`, `connector_name` (pymysql), `connector_version`, `target` (single test target), `keep_containers_alive=1` (for debugging), `continue_on_errors=1`. See `TESTING.md` for the full list of supported versions and options.

---

## When Tests Are Required

| Change type | Sanity | Unit | Integration |
|---|---|---|---|
| New module | yes | yes | yes |
| New parameter | yes | if logic changed | yes |
| Bug fix | yes | yes | yes |
| Refactoring | yes | yes | no |
| Documentation only | yes | no | no |

---

## Integration Test Pattern

Every integration test target must follow this sequence:

1. Call the module under test → `register: result`
2. Assert on `result` using `ansible.builtin.assert`
3. Verify the resulting database state by querying via `ansible.mariadb.mariadb_query` → `register: result` → `ansible.builtin.assert`
4. This must be done in `check_mode: true` as well

```yaml
- name: Create database in check mode
  check_mode: true
  ansible.mariadb.mariadb_db:
    name: testdb
    state: present
  register: result

- name: Assert changed
  ansible.builtin.assert:
    that:
      - result is changed

- name: Verify DB does not exist yet
  ansible.mariadb.mariadb_query:
    query: "SHOW DATABASES LIKE 'testdb'"
  register: result

- name: Assert DB is not present
  ansible.builtin.assert:
    that:
      - result.query_result[0] | length == 0

- name: Create database in real mode
  ansible.mariadb.mariadb_db:
    name: testdb
    state: present
  register: result

- name: Assert changed
  ansible.builtin.assert:
    that:
      - result is changed

- name: Verify DB exists
  ansible.mariadb.mariadb_query:
    query: "SHOW DATABASES LIKE 'testdb'"
  register: result

- name: Assert DB is present
  ansible.builtin.assert:
    that:
      - result.query_result[0] | length == 1
```

Tests must also cover:
- **Idempotency**: run the same task a second time and assert `result is not changed`.
- **`state: absent`**: where applicable, remove the resource and assert it is gone.
