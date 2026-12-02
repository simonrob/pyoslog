import os
import packaging.version
import sys
import unittest
from unittest import mock

try:
    import importlib.metadata as importlib_metadata  # get package version numbers - available in stdlib from python 3.8
except ImportError:
    # noinspection PyUnresolvedReferences
    import importlib_metadata

import pyoslog
import pyoslog_test_globals
from pyoslog import core as pyoslog_core

print('Testing pyoslog', packaging.version.Version(importlib_metadata.version('pyoslog')), 'setup')


class TestCompatibility(unittest.TestCase):
    def test_is_supported(self):
        # a little pointless since our platform check and that from is_supported() are equivalent, but no other option
        matching_platform = sys.platform == 'darwin' and pyoslog_test_globals.macos_version() >= (10, 12)
        self.assertEqual(pyoslog.is_supported(), matching_platform)

        # a little contrived, but might as well test the documentation building special case
        with mock.patch.dict(os.environ, {'PYOSLOG_OVERRIDE_IS_SUPPORTED': '1'}):
            self.assertTrue(pyoslog.is_supported())

    def test_is_supported_versions(self):
        versions = [
            ('10.9.5', False),  # would be considered supported if versions were compared as floats (10.9 > 10.12)
            ('10.11.6', False),
            ('10.12', True),
            ('10.12.6', True),
            ('10.16', True),  # see: https://github.com/python/cpython/commit/c0c23ea72b76b06b7db0d09415fa90bab8ded63a
            ('11.0.1', True),
            ('15', True),
            ('26.1', True),
            ('', False),  # unable to get version
        ]
        with mock.patch.dict(os.environ), mock.patch.object(sys, 'platform', 'darwin'):
            # ensure the override is unset so the real version check runs (mock.patch.dict restores it afterwards)
            os.environ.pop('PYOSLOG_OVERRIDE_IS_SUPPORTED', None)
            for version, expected in versions:
                with mock.patch('platform.mac_ver', return_value=(version, ('', '', ''), 'arm64')):
                    self.assertEqual(pyoslog.is_supported(), expected, 'macOS version: %r' % version)

            with mock.patch.object(sys, 'platform', 'linux'):
                self.assertFalse(pyoslog.is_supported())


class TestSetup(unittest.TestCase):
    def test_constants(self):
        self.assertIsInstance(pyoslog.OS_LOG_DEFAULT, pyoslog_core.os_log_t)
        self.assertEqual(str(pyoslog.OS_LOG_DEFAULT), '<os_log_t (OS_LOG_DEFAULT)>')

        self.assertIsInstance(pyoslog.OS_LOG_DISABLED, pyoslog_core.os_log_t)
        self.assertEqual(str(pyoslog.OS_LOG_DISABLED), '<os_log_t (OS_LOG_DISABLED)>')

        self.assertEqual(pyoslog.OS_LOG_TYPE_DEFAULT, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_DEFAULT.value)
        self.assertEqual(pyoslog.OS_LOG_TYPE_INFO, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_INFO.value)
        self.assertEqual(pyoslog.OS_LOG_TYPE_DEBUG, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_DEBUG.value)
        self.assertEqual(pyoslog.OS_LOG_TYPE_ERROR, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_ERROR.value)
        self.assertEqual(pyoslog.OS_LOG_TYPE_FAULT, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_FAULT.value)

    def test_os_log_create(self):
        log = pyoslog.os_log_create(pyoslog_test_globals.LOG_SUBSYSTEM, pyoslog_test_globals.LOG_CATEGORY)
        self.assertIsInstance(log, pyoslog_core.os_log_t)
        self.assertEqual(str(log), '<os_log_t (%s:%s)>' % (pyoslog_test_globals.LOG_SUBSYSTEM,
                                                           pyoslog_test_globals.LOG_CATEGORY))

        # PyArg_ParseTuple in _pyoslog.c handles type validation - just ensure a string is required and test boundaries
        self.assertRaises(TypeError, pyoslog.os_log_create, (None, None))
        self.assertRaises(TypeError, pyoslog.os_log_create, (pyoslog_test_globals.LOG_SUBSYSTEM, None))
        self.assertRaises(TypeError, pyoslog.os_log_create, (None, pyoslog_test_globals.LOG_CATEGORY))

        self.assertRaises(TypeError, pyoslog.os_log_create, ('', ''))
        self.assertRaises(TypeError, pyoslog.os_log_create, (pyoslog_test_globals.LOG_SUBSYSTEM, ''))
        self.assertRaises(TypeError, pyoslog.os_log_create, ('', pyoslog_test_globals.LOG_CATEGORY))

        self.assertRaises(TypeError, pyoslog.os_log_create, (250 * 'p', 255 * 'p'))
        self.assertRaises(TypeError, pyoslog.os_log_create, (pyoslog_test_globals.LOG_SUBSYSTEM, 255 * 'p'))
        self.assertRaises(TypeError, pyoslog.os_log_create, (250 * 'p', pyoslog_test_globals.LOG_CATEGORY))


if __name__ == '__main__':
    unittest.main()
