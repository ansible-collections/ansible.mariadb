#!/usr/bin/python
# -*- coding: utf-8 -*-

# GNU General Public License v3.0+ (see COPYING or https://www.gnu.org/licenses/gpl-3.0.txt)

"""Test-only wrapper for mariadb_role that mocks the server version.

Reads the mocked version from the MARIADB_ROLE_MOCK_SERVER_VERSION environment
variable and delegates to the real mariadb_role module. Integration tests use
this to exercise the server version check without running an old MariaDB
server.
"""

from __future__ import absolute_import, division, print_function
__metaclass__ = type

import os

# AnsiballZ only bundles module_utils that are imported by the module itself.
# Importing basic here ensures the real mariadb_role module, imported at
# runtime, uses the bundled module_utils and sees the module arguments.
from ansible.module_utils.basic import AnsibleModule  # noqa: F401  # pylint: disable=unused-import


def main():
    from ansible_collections.ansible.mariadb.plugins.modules import mariadb_role

    version = os.environ.get('MARIADB_ROLE_MOCK_SERVER_VERSION')
    if version:
        mariadb_role.get_server_version = lambda cursor: version

    mariadb_role.main()


if __name__ == '__main__':
    main()
