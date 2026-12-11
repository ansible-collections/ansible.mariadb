# -*- coding: utf-8 -*-

from __future__ import (absolute_import, division, print_function)
__metaclass__ = type

import pytest

from ansible_collections.ansible.mariadb.plugins.module_utils import user as user_utils
from ansible_collections.ansible.mariadb.plugins.module_utils.hash import (
    mysql_sha256_password_hash,
)


class RecordingCursor(object):
    def __init__(self):
        self.queries = []

    def execute(self, query, args=None):
        self.queries.append((query, args))


class FakeModule(object):
    check_mode = False

    def __init__(self):
        self.warnings = []

    def warn(self, msg):
        self.warnings.append(msg)

    def fail_json(self, **kwargs):
        raise AssertionError(kwargs)


@pytest.mark.parametrize('plugin', ['caching_sha2_password', 'sha256_password'])
def test_user_add_with_salt_uses_quoted_hash(monkeypatch, plugin):
    """MariaDB rejects 'AS 0x...' hex literals (issue #28); the hash must be a string."""
    monkeypatch.setattr(user_utils, 'use_old_user_mgmt', lambda cursor: False)
    monkeypatch.setattr(user_utils, 'get_server_version', lambda cursor: '11.8.4-MariaDB')
    cursor = RecordingCursor()
    salt = 'TDwqdanU82d0yNtvaabb'

    user_utils.user_add(
        cursor, 'u1', '%', False, None, False,
        plugin, None, 'secret', salt, None,
        None, False, FakeModule(), None, None,
    )

    query, args = cursor.queries[0]
    assert '0x' not in query
    assert query == 'CREATE USER %s@%s IDENTIFIED WITH %s AS %s'
    assert args == ('u1', '%', plugin, mysql_sha256_password_hash(password='secret', salt=salt))
    assert args[3].startswith('$A$005$' + salt)


@pytest.mark.parametrize('plugin', ['caching_sha2_password', 'sha256_password'])
def test_plugin_auth_clause_binds_salted_hash(plugin):
    """The salted hash is a bound parameter, never an AS 0x hex literal."""
    salt = 'TDwqdanU82d0yNtvaabb'
    expected, clause, args = user_utils._get_plugin_auth_clause(plugin, None, 'secret', salt)

    assert clause == ' AS %s'
    assert args == (expected,)
    assert expected == mysql_sha256_password_hash(password='secret', salt=salt)


@pytest.mark.parametrize('version, supported', [
    ('10.11.10-MariaDB', False),
    ('11.4.8-MariaDB-log', False),
    ('11.4.9-MariaDB', True),
    ('11.5.2-MariaDB', False),
    ('11.8.3-MariaDB', False),
    ('11.8.4-MariaDB-ubu2404', True),
    ('12.0.2-MariaDB', False),
    ('12.1.0-MariaDB', True),
])
def test_server_supports_caching_sha2_password(monkeypatch, version, supported):
    monkeypatch.setattr(user_utils, 'get_server_version', lambda cursor: version)

    assert user_utils.server_supports_caching_sha2_password(None) is supported


@pytest.mark.parametrize('version, plugin, salt, warned', [
    ('10.11.10-MariaDB', 'caching_sha2_password', 'TDwqdanU82d0yNtvaabb', True),
    ('11.8.4-MariaDB', 'caching_sha2_password', 'TDwqdanU82d0yNtvaabb', False),
    ('10.11.10-MariaDB', 'caching_sha2_password', None, False),
    ('10.11.10-MariaDB', 'sha256_password', 'TDwqdanU82d0yNtvaabb', False),
])
def test_warn_if_salt_unsupported(monkeypatch, version, plugin, salt, warned):
    monkeypatch.setattr(user_utils, 'get_server_version', lambda cursor: version)
    module = FakeModule()

    user_utils.warn_if_salt_unsupported(None, module, plugin, salt)

    assert bool(module.warnings) is warned
    if warned:
        assert version in module.warnings[0]
