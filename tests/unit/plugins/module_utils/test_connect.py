from __future__ import (absolute_import, division, print_function)

__metaclass__ = type

from unittest.mock import MagicMock, patch

import pytest

from ansible_collections.ansible.mariadb.plugins.module_utils.connect import (
    connect,
    get_server_version,
)
from ..utils import dummy_cursor_class


CONNECT_RAW_PATH = 'ansible_collections.ansible.mariadb.plugins.module_utils.connect.connect_raw'
GET_CONNECTOR_NAME_PATH = 'ansible_collections.ansible.mariadb.plugins.module_utils.connect.get_connector_name'
GET_CONNECTOR_VERSION_PATH = 'ansible_collections.ansible.mariadb.plugins.module_utils.connect.get_connector_version'


@pytest.mark.parametrize(
    'cursor_return_version',
    [
        '10.5.0-mariadb',
        '10.5.1-mariadb',
    ]
)
def test_get_server_version(cursor_return_version):
    """
    Test that server versions are handled properly by get_server_version().
    """
    cursor = dummy_cursor_class(cursor_return_version)
    assert get_server_version(cursor) == cursor_return_version


def test_connect_returns_connection():
    module = MagicMock()
    module.params = {'check_implicit_admin': False}
    connection = (MagicMock(), MagicMock())

    with patch(CONNECT_RAW_PATH, return_value=connection) as connect_raw:
        assert connect(module, 'user', 'password', connect_timeout=10) == connection

    connect_raw.assert_called_once_with(
        module, 'user', 'password', '', None, None, None, None,
        connect_timeout=10, autocommit=False, config_overrides_defaults=False, check_hostname=None,
    )


def test_connect_reports_canonical_error():
    module = MagicMock()
    module.params = {'check_implicit_admin': False, 'config_file': '~/.my.cnf'}

    with patch(CONNECT_RAW_PATH, side_effect=Exception('access denied')), \
            patch(GET_CONNECTOR_NAME_PATH, return_value='pymysql'), \
            patch(GET_CONNECTOR_VERSION_PATH, return_value='1.1.0'):
        connect(module, 'user', 'password')

    module.fail_json.assert_called_once_with(
        'unable to connect to database using pymysql 1.1.0, check login user '
        'and login_password are correct or ~/.my.cnf has the credentials. '
        'Exception message: access denied'
    )


def test_connect_reuses_implicit_admin_connection():
    module = MagicMock()
    module.params = {'check_implicit_admin': True}
    connection = (MagicMock(), MagicMock())

    with patch(CONNECT_RAW_PATH, return_value=connection) as connect_raw:
        assert connect(module, 'user', 'password') == connection

    connect_raw.assert_called_once()
    assert connect_raw.call_args[0][1:3] == ('root', '')
    assert module.params['check_implicit_admin'] is True


def test_connect_falls_back_without_an_extra_implicit_admin_probe():
    module = MagicMock()
    module.params = {'check_implicit_admin': True}
    connection = (MagicMock(), MagicMock())

    with patch(CONNECT_RAW_PATH, side_effect=[Exception('access denied'), connection]) as connect_raw:
        assert connect(module, 'user', 'password') == connection

    assert connect_raw.call_count == 2
    assert connect_raw.call_args_list[0][0][1:3] == ('root', '')
    assert connect_raw.call_args_list[1][0][1:3] == ('user', 'password')
    assert module.params['check_implicit_admin'] is False


def test_connect_skips_implicit_admin_when_disabled():
    module = MagicMock()
    module.params = {'check_implicit_admin': False}
    connection = (MagicMock(), MagicMock())

    with patch(CONNECT_RAW_PATH, return_value=connection) as connect_raw:
        assert connect(module, 'user', 'password') == connection

    connect_raw.assert_called_once()
    assert connect_raw.call_args[0][1:3] == ('user', 'password')
    assert module.params['check_implicit_admin'] is False
