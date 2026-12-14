# -*- coding: utf-8 -*-

from __future__ import absolute_import, division, print_function

__metaclass__ = type

import json
import sys
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

try:
    from unittest.mock import MagicMock
except ImportError:
    from mock import MagicMock  # pyright: ignore[reportMissingImports]

from ansible.module_utils import basic
from ansible.module_utils.basic import AnsibleModule
from ansible.module_utils.common.text.converters import to_bytes

try:
    from ansible.module_utils.testing import patch_module_args  # pyright: ignore[reportMissingImports]
except ImportError:
    patch_module_args = None

from ansible_collections.ansible.mariadb.plugins.modules import mariadb_variables


class AnsibleExitJson(Exception):
    pass


class AnsibleFailJson(Exception):
    pass


class DummyDriver:
    Warning = Warning


def exit_json(*args, **kwargs):
    raise AnsibleExitJson(kwargs)


def fail_json(*args, **kwargs):
    kwargs['failed'] = True
    raise AnsibleFailJson(kwargs)


@contextmanager
def set_module_args(args):
    module_args = dict(args)

    original_argv = sys.argv[:]
    sys.argv = ['ansible_unittest']

    try:
        if patch_module_args is not None:
            with patch_module_args(module_args):
                yield
            return

        original_args = getattr(basic, '_ANSIBLE_ARGS', None)
        original_profile = getattr(basic, '_ANSIBLE_PROFILE', None)
        had_profile = hasattr(basic, '_ANSIBLE_PROFILE')

        basic._ANSIBLE_ARGS = to_bytes(json.dumps({'ANSIBLE_MODULE_ARGS': module_args}))
        basic._ANSIBLE_PROFILE = 'legacy'

        try:
            yield
        finally:
            basic._ANSIBLE_ARGS = original_args
            if had_profile:
                basic._ANSIBLE_PROFILE = original_profile
            else:
                delattr(basic, '_ANSIBLE_PROFILE')
    finally:
        sys.argv = original_argv


@pytest.fixture
def module_mocks(monkeypatch):
    monkeypatch.setattr(AnsibleModule, 'exit_json', exit_json)
    monkeypatch.setattr(AnsibleModule, 'fail_json', fail_json)

    cursor = MagicMock()
    mocks = SimpleNamespace(
        warn=MagicMock(),
        connect_cursor=MagicMock(return_value=cursor),
        cursor=cursor,
        get_variable=MagicMock(return_value='300'),
        set_variable=MagicMock(),
    )

    monkeypatch.setattr(AnsibleModule, 'warn', mocks.warn)
    monkeypatch.setattr(mariadb_variables, 'driver', DummyDriver)
    monkeypatch.setattr(mariadb_variables, 'connect_cursor', mocks.connect_cursor)
    monkeypatch.setattr(mariadb_variables, 'get_variable', mocks.get_variable)
    monkeypatch.setattr(mariadb_variables, 'set_variable', mocks.set_variable)
    monkeypatch.setattr(mariadb_variables, 'executed_queries', [])

    return mocks


def run_main(**options):
    arguments = {'variable': 'wait_timeout'}
    arguments.update(options)

    with set_module_args(arguments):
        mariadb_variables.main()


def test_read_returns_current_value(module_mocks):
    with pytest.raises(AnsibleExitJson) as exc_info:
        run_main()

    assert exc_info.value.args[0] == {'msg': '300'}
    module_mocks.connect_cursor.assert_called_once()
    module_mocks.get_variable.assert_called_once_with(module_mocks.cursor, 'wait_timeout')
    module_mocks.set_variable.assert_not_called()
    module_mocks.warn.assert_not_called()


def test_idempotent_value_does_not_execute_update(module_mocks):
    with pytest.raises(AnsibleExitJson) as exc_info:
        run_main(value='300')

    assert exc_info.value.args[0] == {
        'msg': 'Variable is already set to requested value.',
        'changed': False,
    }
    module_mocks.set_variable.assert_not_called()
    module_mocks.cursor.fetchall.assert_not_called()


def test_update_converts_numeric_value(module_mocks):
    with pytest.raises(AnsibleExitJson) as exc_info:
        run_main(value='301')

    assert exc_info.value.args[0] == {
        'msg': 'Variable change succeeded prev_value=300',
        'changed': True,
        'queries': ['SET GLOBAL `wait_timeout` = 301'],
    }
    module_mocks.set_variable.assert_called_once_with(module_mocks.cursor, 'wait_timeout', 301)
    module_mocks.cursor.fetchall.assert_called_once()


def test_update_converts_boolean_to_server_representation(module_mocks):
    module_mocks.get_variable.return_value = 'OFF'

    with pytest.raises(AnsibleExitJson) as exc_info:
        run_main(variable='log_slow_replica_statements', value='1')

    assert exc_info.value.args[0] == {
        'msg': 'Variable change succeeded prev_value=OFF',
        'changed': True,
        'queries': ['SET GLOBAL `log_slow_replica_statements` = ON'],
    }
    module_mocks.set_variable.assert_called_once_with(
        module_mocks.cursor,
        'log_slow_replica_statements',
        'ON',
    )


def test_unavailable_variable_fails_without_update(module_mocks):
    module_mocks.get_variable.return_value = None

    with pytest.raises(AnsibleFailJson) as exc_info:
        run_main(value='301')

    assert exc_info.value.args[0] == {
        'msg': 'Variable not available "wait_timeout"',
        'changed': False,
        'failed': True,
    }
    module_mocks.set_variable.assert_not_called()


def test_invalid_variable_name_fails_before_connecting(module_mocks):
    with pytest.raises(AnsibleFailJson) as exc_info:
        run_main(variable='wait_timeout; DROP TABLE mysql.user')

    assert exc_info.value.args[0] == {
        'msg': 'invalid variable name "wait_timeout; DROP TABLE mysql.user"',
        'failed': True,
    }
    module_mocks.connect_cursor.assert_not_called()
    module_mocks.get_variable.assert_not_called()
    module_mocks.set_variable.assert_not_called()


def test_update_failure_is_returned(module_mocks):
    module_mocks.set_variable.side_effect = Exception('read only variable')

    with pytest.raises(AnsibleFailJson) as exc_info:
        run_main(value='301')

    assert exc_info.value.args[0] == {
        'msg': 'read only variable',
        'changed': False,
        'failed': True,
    }
    module_mocks.cursor.fetchall.assert_not_called()


@pytest.mark.parametrize('mode', ['global', 'persist', 'persist_only'])
def test_explicit_mode_warns_and_is_ignored(module_mocks, mode):
    with pytest.raises(AnsibleExitJson) as exc_info:
        run_main(value='301', mode=mode)

    module_mocks.warn.assert_called_once_with(
        "The 'mode' parameter is deprecated and has no effect; variables are always set globally. "
        "It will be removed in collection version 8.0.0."
    )
    module_mocks.set_variable.assert_called_once_with(module_mocks.cursor, 'wait_timeout', 301)
    assert exc_info.value.args[0]['changed'] is True
    assert exc_info.value.args[0]['queries'] == ['SET GLOBAL `wait_timeout` = 301']
