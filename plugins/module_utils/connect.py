# This code is part of Ansible, but is an independent component.
# This particular file snippet, and this file snippet only, is BSD licensed.
# Modules you write using this snippet, which is embedded dynamically by Ansible
# still belong to the author of the module, and may assign their own license
# to the complete work.
#
# Copyright (c), Jonathan Mainguy <jon@soh.re>, 2015
# Most of this was originally added by Sven Schliesing @muffl0n in the mysql_user.py module
#
# Simplified BSD License (see simplified_bsd.txt or https://opensource.org/licenses/BSD-2-Clause)

from __future__ import (absolute_import, division, print_function)
__metaclass__ = type

import os
import configparser

from ansible.module_utils.common.text.converters import to_native

try:
    import pymysql as driver
    _cursor_param = 'cursor'
except ImportError:
    try:
        # mysqlclient is called MySQLdb
        import MySQLdb as driver
        import MySQLdb.cursors
        _cursor_param = 'cursorclass'
    except ImportError:
        driver = None

driver_fail_msg = ('A MariaDB module is required: for Python 2.7 either PyMySQL, or '
                   'MySQL-python, or for Python 3.X mysqlclient or PyMySQL. '
                   'Consider setting ansible_python_interpreter to use '
                   'the intended Python version.')

from ansible_collections.ansible.mariadb.plugins.module_utils.database import quote_identifier
from ansible_collections.ansible.mariadb.plugins.module_utils.version import LooseVersion


def get_connector_name(connector):
    """ (class) -> str
    Return the name of the connector (pymysql or mysqlclient (MySQLdb))
    or 'Unknown' if not pymysql or MySQLdb. When adding a
    connector here, also modify get_connector_version.
    """
    if connector is None or not hasattr(connector, '__name__'):
        return 'Unknown'

    return connector.__name__


def get_connector_version(connector):
    """ (class) -> str
    Return the version of pymysql or mysqlclient (MySQLdb).
    Return 'Unknown' if the connector name is unknown.
    """

    if connector is None:
        return 'Unknown'

    connector_name = get_connector_name(connector)

    if connector_name == 'pymysql':
        # pymysql has two methods:
        # - __version__ that returns the string: 0.7.11.None
        # - VERSION that returns the tuple (0, 7, 11, None)
        v = connector.VERSION[:3]
        return '.'.join(map(str, v))
    elif connector_name == 'MySQLdb':
        # version_info returns the tuple (2, 1, 1, 'final', 0)
        v = connector.version_info[:3]
        return '.'.join(map(str, v))
    else:
        return 'Unknown'


def parse_from_config_file(cnf):
    # Default values of comment_prefix is '#' and ';'.
    # '!' added to prevent a parsing error
    # when a config file contains !includedir parameter.
    cp = configparser.ConfigParser(comment_prefixes=('#', ';', '!'))
    cp.read(cnf)
    return cp


def connect(module, db=None, autocommit=False):
    """Connect to the server.

    When the check_implicit_admin option is set, a root/nopassword login is tried first.
    That option is intended for local testing, where using a password is impractical; the
    fallback is only used when the server rejects the root/nopassword login. The option is
    cleared on fallback so callers can select matching credentials for command line clients
    without probing the server again.
    """
    connection_args = {
        'login_user': module.params['login_user'],
        'login_password': module.params['login_password'],
        'config_file': module.params['config_file'],
        'ssl_cert': module.params['client_cert'],
        'ssl_key': module.params['client_key'],
        'ssl_ca': module.params['ca_cert'],
        'db': db,
        'connect_timeout': module.params['connect_timeout'],
        'autocommit': autocommit,
        'config_overrides_defaults': module.params['config_overrides_defaults'],
        'check_hostname': module.params['check_hostname'],
    }

    if module.params['check_implicit_admin']:
        try:
            implicit_admin_args = connection_args.copy()
            implicit_admin_args.update(login_user='root', login_password='')
            return connect_raw(module, **implicit_admin_args)
        except Exception:
            module.params['check_implicit_admin'] = False

    try:
        return connect_raw(module, **connection_args)
    except Exception as e:
        connector_name = get_connector_name(driver)
        connector_version = get_connector_version(driver)
        msg = (f'unable to connect to database using {connector_name} '
               f'{connector_version}, check login user and login_password are '
               f'correct or {module.params["config_file"]} has the credentials. '
               f'Exception message: {to_native(e)}')
        return module.fail_json(msg=msg)


def connect_cursor(module, db=None, autocommit=False):
    """Return a database cursor.

    The db and autocommit arguments are passed through to connect().
    This helper is intended for modules that do not need the database
    connection object. Only mariadb_query needs that object to manage
    transactions explicitly. Returning only the cursor also avoids an
    unused db_connection variable in callers.
    """
    return connect(module, db=db, autocommit=autocommit)[0]


def connect_raw(module, login_user=None, login_password=None, config_file='', ssl_cert=None,
                ssl_key=None, ssl_ca=None, db=None, connect_timeout=30,
                autocommit=False, config_overrides_defaults=False, check_hostname=None):
    if driver is None:
        return module.fail_json(msg=driver_fail_msg)

    config = {}

    if config_file and os.path.exists(config_file):
        config['read_default_file'] = config_file

        if config_overrides_defaults:
            try:
                cp = parse_from_config_file(config_file)
            except Exception as e:
                return module.fail_json(msg=f"Failed to parse {config_file}: {to_native(e)}")

            # Override some commond defaults with values from config file if needed
            if cp and cp.has_section('client'):
                try:
                    module.params['login_host'] = cp.get('client', 'host', fallback=module.params['login_host'])
                    module.params['login_port'] = cp.getint('client', 'port', fallback=module.params['login_port'])
                except Exception as e:
                    if "got an unexpected keyword argument 'fallback'" in e.message:
                        msg = ('To use config_overrides_defaults, it needs '
                               'Python 3.5+ as the default interpreter on a target host')
                        return module.fail_json(msg=msg)

    if ssl_ca is not None or ssl_key is not None or ssl_cert is not None or check_hostname is not None:
        config['ssl'] = {}

    if module.params['login_unix_socket']:
        config['unix_socket'] = module.params['login_unix_socket']
    else:
        config['host'] = module.params['login_host']
        config['port'] = module.params['login_port']

    # If login_user or login_password are given, they should override the
    # config file
    if login_user is not None:
        config['user'] = login_user
    if login_password is not None:
        config['password'] = login_password
    if ssl_cert is not None:
        config['ssl']['cert'] = ssl_cert
    if ssl_key is not None:
        config['ssl']['key'] = ssl_key
    if ssl_ca is not None:
        config['ssl']['ca'] = ssl_ca
    if db is not None:
        config['database'] = db
    if connect_timeout is not None:
        config['connect_timeout'] = connect_timeout
    if check_hostname is not None and get_connector_name(driver) == 'pymysql':
        version = LooseVersion(get_connector_version(driver))
        if version >= LooseVersion('0.7.11'):
            config['ssl']['check_hostname'] = check_hostname
        else:
            return module.fail_json(
                msg='To use check_hostname, pymysql >= 0.7.11 is required on the target host'
            )

    if get_connector_name(driver) == 'pymysql':
        # In case of PyMySQL driver:
        if driver.version_info[0] < 1:
            # for PyMySQL < 1.0.0, use 'db' instead of 'database' and 'passwd' instead of 'password'
            if 'database' in config:
                config['db'] = config['database']
                del config['database']
            if 'password' in config:
                config['passwd'] = config['password']
                del config['password']
        db_connection = driver.connect(autocommit=autocommit, **config)
    else:
        # In case of MySQLdb driver

        # Will be deprecated and dropped
        # https://github.com/ansible-collections/ansible.mysql/issues/654
        module.warn('Support of mysqlcline/MySQLdb connector is deprecated. '
                    'We\'ll stop testing against it in collection version 4.0.0 '
                    'and remove the related code in 5.0.0. Use PyMySQL connector instead.')

        db_connection = driver.connect(**config)
        if autocommit:
            db_connection.autocommit(True)

    # Monkey patch the Connection class to close the connection when garbage collected
    def _conn_patch(conn_self):
        conn_self.close()
    db_connection.__class__.__del__ = _conn_patch
    # Patched

    # Dictionary cursors are used for all internal database access,
    # so rows are accessed by column name instead of position.
    # The driver and its cursor keyword are selected together above; linter
    # cannot narrow either one to the connector chosen at runtime, so add type: ignore.
    return db_connection.cursor(**{_cursor_param: driver.cursors.DictCursor}), db_connection  # type: ignore


def common_argument_spec():
    return {
        'login_user': {'type': 'str', 'default': None},
        'login_password': {'type': 'str', 'no_log': True},
        'login_host': {'type': 'str', 'default': 'localhost'},
        'login_port': {'type': 'int', 'default': 3306},
        'login_unix_socket': {'type': 'str'},
        'config_file': {'type': 'path', 'default': '~/.my.cnf'},
        'connect_timeout': {'type': 'int', 'default': 30},
        'config_overrides_defaults': {'type': 'bool', 'default': False},
        'client_cert': {'type': 'path', 'aliases': ['ssl_cert']},
        'client_key': {'type': 'path', 'aliases': ['ssl_key']},
        'ca_cert': {'type': 'path', 'aliases': ['ssl_ca']},
        'check_hostname': {'type': 'bool', 'default': None},
        'check_implicit_admin': {'type': 'bool', 'default': False},
    }


def get_server_version(cursor):
    """Returns a string representation of the server version."""
    cursor.execute("SELECT VERSION() AS version")
    return cursor.fetchone()['version']


def set_session_vars(module, cursor, session_vars):
    """Set session vars."""
    for var, value in session_vars.items():
        query = "SET SESSION %s = " % quote_identifier(var, 'vars')
        try:
            cursor.execute(query + "%s", (value,))
        except Exception as e:
            module.fail_json(msg='Failed to execute %s%s: %s' % (query, value, e))
