from __future__ import (absolute_import, division, print_function)

__metaclass__ = type

import pytest

from ansible_collections.ansible.mariadb.plugins.module_utils.connect import get_server_version
from ..utils import dummy_cursor_class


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
