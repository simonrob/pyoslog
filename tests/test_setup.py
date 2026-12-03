import gc
import os
import sys
import unittest
from unittest import mock

import packaging.version

try:
    import importlib.metadata as importlib_metadata  # get package version numbers - available in stdlib from python 3.8
except ImportError:
    import importlib_metadata

import pyoslog
import pyoslog_test_globals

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


@unittest.skipUnless(pyoslog.is_supported(), 'pyoslog is not supported on this platform')
class TestSetup(unittest.TestCase):
    def test_constants(self):
        from pyoslog import core as pyoslog_core

        self.assertIsInstance(pyoslog.OS_LOG_DEFAULT, pyoslog_core.os_log_t)
        self.assertEqual(str(pyoslog.OS_LOG_DEFAULT), '<os_log_t (OS_LOG_DEFAULT)>')

        self.assertIsInstance(pyoslog.OS_LOG_DISABLED, pyoslog_core.os_log_t)
        self.assertEqual(str(pyoslog.OS_LOG_DISABLED), '<os_log_t (OS_LOG_DISABLED)>')

        self.assertEqual(pyoslog.OS_LOG_TYPE_DEFAULT, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_DEFAULT.value)
        self.assertEqual(pyoslog.OS_LOG_TYPE_INFO, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_INFO.value)
        self.assertEqual(pyoslog.OS_LOG_TYPE_DEBUG, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_DEBUG.value)
        self.assertEqual(pyoslog.OS_LOG_TYPE_ERROR, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_ERROR.value)
        self.assertEqual(pyoslog.OS_LOG_TYPE_FAULT, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_FAULT.value)

    def test_public_interface(self):
        # our private implementation details should not be exposed at the package level
        for name in ['core', 'handler', 'compatibility', 'os_log_t', 'py_object', 'Any', 'Optional']:
            self.assertFalse(hasattr(pyoslog, name), 'pyoslog.%s should not be visible' % name)

    def test_os_log_create(self):
        from pyoslog import core as pyoslog_core

        subsystem = pyoslog_test_globals.LOG_SUBSYSTEM
        category = pyoslog_test_globals.LOG_CATEGORY
        log = pyoslog.os_log_create(subsystem, category)
        self.assertIsInstance(log, pyoslog_core.os_log_t)
        self.assertEqual(str(log), '<os_log_t (%s:%s)>' % (subsystem, category))

        # PyArg_ParseTuple in _pyoslog.c handles type validation - just ensure a string is required
        for invalid_arguments in [(None, None), (subsystem, None), (None, category), (b'bytes', category), (1, 2)]:
            self.assertRaises(TypeError, pyoslog.os_log_create, *invalid_arguments)
        self.assertRaises(TypeError, pyoslog.os_log_create, subsystem)
        self.assertRaises(ValueError, pyoslog.os_log_create, 'null\0character', category)

        # empty and overly-long values are rejected
        too_long_subsystem = (pyoslog_test_globals.MAX_SUBSYSTEM_LENGTH + 1) * 'p'
        too_long_category = (pyoslog_test_globals.MAX_CATEGORY_LENGTH + 1) * 'p'
        for invalid_arguments in [('', ''), (subsystem, ''), ('', category), (too_long_subsystem, too_long_category),
                                  (subsystem, too_long_category), (too_long_subsystem, category)]:
            self.assertRaises(ValueError, pyoslog.os_log_create, *invalid_arguments)

        # length limits are in UTF-8 bytes rather than characters
        self.assertRaises(ValueError, pyoslog.os_log_create, subsystem, pyoslog_test_globals.MAX_CATEGORY_LENGTH * 'é')

        # values exactly at the limits are accepted
        log = pyoslog.os_log_create(pyoslog_test_globals.MAX_SUBSYSTEM_LENGTH * 'p',
                                    pyoslog_test_globals.MAX_CATEGORY_LENGTH * 'p')
        self.assertIsInstance(log, pyoslog_core.os_log_t)

    def test_os_log_create_release(self):
        # log objects are released when garbage collected - ensure that large-scale creating and discarding works
        for i in range(1000):
            log = pyoslog.os_log_create(pyoslog_test_globals.LOG_SUBSYSTEM, 'category-%d' % i)
            pyoslog.os_log_type_enabled(log, pyoslog.OS_LOG_TYPE_DEFAULT)
            del log
        gc.collect()

        # the shared default log object is never released, so must remain usable after its wrapper is discarded
        import _pyoslog
        default_log = _pyoslog._get_os_log_default()
        del default_log
        gc.collect()
        pyoslog.os_log_type_enabled(pyoslog.OS_LOG_DEFAULT, pyoslog.OS_LOG_TYPE_DEFAULT)


if __name__ == '__main__':
    unittest.main()
