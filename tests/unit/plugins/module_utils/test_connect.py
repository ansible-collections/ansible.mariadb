from __future__ import (absolute_import, division, print_function)

__metaclass__ = type

from unittest.mock import MagicMock, patch

import pytest

from ansible_collections.ansible.mariadb.plugins.module_utils.connect import (
    common_argument_spec,
    connect,
    connect_cursor,
    get_server_version,
)
from ..utils import dummy_cursor_class


CONNECT_PATH = 'ansible_collections.ansible.mariadb.plugins.module_utils.connect.connect'
CONNECT_RAW_PATH = 'ansible_collections.ansible.mariadb.plugins.module_utils.connect.connect_raw'
GET_CONNECTOR_NAME_PATH = 'ansible_collections.ansible.mariadb.plugins.module_utils.connect.get_connector_name'
GET_CONNECTOR_VERSION_PATH = 'ansible_collections.ansible.mariadb.plugins.module_utils.connect.get_connector_version'


def module_params(**overrides):
    params = dict(
        login_user='user',
        login_password='password',
        config_file='',
        client_cert=None,
        client_key=None,
        ca_cert=None,
        connect_timeout=10,
        config_overrides_defaults=False,
        check_hostname=None,
        check_implicit_admin=False,
    )
    params.update(overrides)
    return params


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


def test_common_argument_spec_includes_config_overrides_defaults():
    assert common_argument_spec()['config_overrides_defaults'] == dict(type='bool', default=False)


def test_connect_returns_connection():
    module = MagicMock()
    module.params = module_params()
    connection = (MagicMock(), MagicMock())

    with patch(CONNECT_RAW_PATH, return_value=connection) as connect_raw:
        assert connect(module, db='mysql', autocommit=True) == connection

    connect_raw.assert_called_once_with(
        module,
        login_user='user',
        login_password='password',
        config_file='',
        ssl_cert=None,
        ssl_key=None,
        ssl_ca=None,
        db='mysql',
        connect_timeout=10,
        autocommit=True,
        config_overrides_defaults=False,
        check_hostname=None,
    )


def test_connect_cursor_returns_cursor():
    module = MagicMock()
    cursor = MagicMock()

    with patch(CONNECT_PATH, return_value=(cursor, MagicMock())) as connect:
        assert connect_cursor(module, db='mysql', autocommit=True) == cursor

    connect.assert_called_once_with(module, db='mysql', autocommit=True)


def test_connect_forwards_config_overrides_defaults():
    module = MagicMock()
    module.params = module_params(config_overrides_defaults=True)

    with patch(CONNECT_RAW_PATH) as connect_raw:
        connect(module)

    assert connect_raw.call_args.kwargs['config_overrides_defaults'] is True


def test_connect_reports_canonical_error():
    module = MagicMock()
    module.params = module_params(config_file='~/.my.cnf')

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
    module.params = module_params(check_implicit_admin=True)
    connection = (MagicMock(), MagicMock())

    with patch(CONNECT_RAW_PATH, return_value=connection) as connect_raw:
        assert connect(module) == connection

    connect_raw.assert_called_once()
    assert connect_raw.call_args.kwargs['login_user'] == 'root'
    assert connect_raw.call_args.kwargs['login_password'] == ''
    assert module.params['check_implicit_admin'] is True


def test_connect_falls_back_without_an_extra_implicit_admin_probe():
    module = MagicMock()
    module.params = module_params(check_implicit_admin=True)
    connection = (MagicMock(), MagicMock())

    with patch(CONNECT_RAW_PATH, side_effect=[Exception('access denied'), connection]) as connect_raw:
        assert connect(module) == connection

    assert connect_raw.call_count == 2
    assert connect_raw.call_args_list[0].kwargs['login_user'] == 'root'
    assert connect_raw.call_args_list[0].kwargs['login_password'] == ''
    assert connect_raw.call_args_list[1].kwargs['login_user'] == 'user'
    assert connect_raw.call_args_list[1].kwargs['login_password'] == 'password'
    assert module.params['check_implicit_admin'] is False


def test_connect_skips_implicit_admin_when_disabled():
    module = MagicMock()
    module.params = module_params()
    connection = (MagicMock(), MagicMock())

    with patch(CONNECT_RAW_PATH, return_value=connection) as connect_raw:
        assert connect(module) == connection

    connect_raw.assert_called_once()
    assert connect_raw.call_args.kwargs['login_user'] == 'user'
    assert connect_raw.call_args.kwargs['login_password'] == 'password'
    assert module.params['check_implicit_admin'] is False
