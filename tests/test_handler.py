import logging
import unittest
from unittest import mock

import packaging.version

try:
    import importlib.metadata as importlib_metadata  # get package version numbers - available in stdlib from python 3.8
except ImportError:
    import importlib_metadata

import pyoslog
import pyoslog_test_globals

print('Testing pyoslog', packaging.version.Version(importlib_metadata.version('pyoslog')), 'handler')


class CountingFormatter(logging.Formatter):
    def __init__(self):
        super().__init__()
        self.count = 0

    def format(self, record):
        self.count += 1
        return super().format(record)


@unittest.skipUnless(pyoslog.is_supported(), 'pyoslog is not supported on this platform')
class TestHandlerSetup(unittest.TestCase):
    """Tests that do not need to read back log messages, and so can run without pyobjc's OSLog wrappers."""

    def setUp(self):
        self.handler = pyoslog.Handler()
        self.logger = logging.getLogger('Pyoslog test logger (setup)')
        self.logger.propagate = False
        self.logger.setLevel(logging.DEBUG)
        self.logger.addHandler(self.handler)
        self.addCleanup(self.logger.removeHandler, self.handler)

    def test_init(self):
        from pyoslog import core as pyoslog_core

        subsystem_handler = pyoslog.Handler(subsystem=pyoslog_test_globals.LOG_SUBSYSTEM)
        self.assertIsInstance(subsystem_handler._log_object, pyoslog_core.os_log_t)
        self.assertEqual(str(subsystem_handler._log_object), '<os_log_t (%s:%s)>' % (pyoslog_test_globals.LOG_SUBSYSTEM,
                                                                                     'default'))
        self.assertEqual(subsystem_handler.level, logging.NOTSET)

        category_handler = pyoslog.Handler(subsystem=pyoslog_test_globals.LOG_SUBSYSTEM,
                                           category=pyoslog_test_globals.LOG_CATEGORY)
        self.assertIsInstance(category_handler._log_object, pyoslog_core.os_log_t)
        self.assertEqual(str(category_handler._log_object), '<os_log_t (%s:%s)>' % (pyoslog_test_globals.LOG_SUBSYSTEM,
                                                                                    pyoslog_test_globals.LOG_CATEGORY))
        self.assertEqual(category_handler.level, logging.NOTSET)

        # specifying a category without a subsystem is ignored
        no_subsystem_handler = pyoslog.Handler(category=pyoslog_test_globals.LOG_CATEGORY)
        self.assertEqual(no_subsystem_handler._log_object, pyoslog.OS_LOG_DEFAULT)

        self.assertEqual(self.handler._log_object, pyoslog.OS_LOG_DEFAULT)
        self.assertEqual(self.handler.level, logging.NOTSET)

        # far more thorough testing is in test_setup.py (setSubsystem essentially duplicates os_log_create)
        self.handler.setSubsystem(pyoslog_test_globals.LOG_SUBSYSTEM, pyoslog_test_globals.LOG_CATEGORY)
        self.assertIsInstance(self.handler._log_object, pyoslog_core.os_log_t)
        self.assertEqual(str(self.handler._log_object), '<os_log_t (%s:%s)>' % (pyoslog_test_globals.LOG_SUBSYSTEM,
                                                                                pyoslog_test_globals.LOG_CATEGORY))
        self.assertRaises(ValueError, self.handler.setSubsystem, '')

    def test_get_pyoslog_type(self):
        for level in [logging.NOTSET, 1, logging.DEBUG, 15, logging.INFO, logging.WARNING, 35, logging.ERROR,
                      logging.CRITICAL, 100]:
            self.assertEqual(self.handler._get_pyoslog_type(level), pyoslog_test_globals.logging_level_to_type(level))

    def test_emit_errors_handled(self):
        # check that we don't emit our own errors to the caller
        self.handler._log_object = 'invalid log object'
        # noinspection unresolved-references
        with mock.patch.object(self.handler, 'handleError') as handle_error:
            self.logger.error('Handler message that cannot be sent')
            handle_error.assert_called_once()

        # messages that cannot be passed to os_log directly are escaped, so they do not lead to errors
        self.handler._log_object = pyoslog.OS_LOG_DEFAULT
        # noinspection unresolved-references
        with mock.patch.object(self.handler, 'handleError') as handle_error:
            self.logger.error('Handler message with a null\0character and a lone \ud800 surrogate')
            handle_error.assert_not_called()

    def test_emit_recursion_errors_raised(self):
        # verify that we re-raise RecursionError rather than handling it, to avoid a cascade
        class RecursionFormatter(logging.Formatter):
            def format(self, record):
                raise RecursionError('maximum recursion depth exceeded')

        self.handler.setFormatter(RecursionFormatter())
        # noinspection unresolved-references
        with mock.patch.object(self.handler, 'handleError') as handle_error:
            with self.assertRaises(RecursionError):
                self.logger.error('Handler message that causes a RecursionError')
            handle_error.assert_not_called()

    def test_disabled_messages_not_formatted(self):
        formatter = CountingFormatter()
        self.handler.setFormatter(formatter)

        self.handler._log_object = pyoslog.OS_LOG_DISABLED
        self.logger.critical('Handler message to a disabled log object')
        self.assertEqual(formatter.count, 0)

        self.handler._log_object = pyoslog.OS_LOG_DEFAULT
        self.logger.critical('Handler message to an enabled log object')
        self.assertEqual(formatter.count, 1)


class TestHandler(unittest.TestCase):
    def setUp(self):
        self.log_store = pyoslog_test_globals.get_log_store(self, 'logging Handler')

        self.handler = pyoslog.Handler(pyoslog_test_globals.LOG_SUBSYSTEM, pyoslog_test_globals.LOG_CATEGORY)
        self.logger = logging.getLogger('Pyoslog test logger')
        self.logger.propagate = False
        self.logger.addHandler(self.handler)
        self.addCleanup(self.logger.removeHandler, self.handler)

        # so that we don't receive framework messages (e.g., 'PlugIn CFBundle 0x122f9cf90 </System/Library/Frameworks/
        # OSLog.framework> (framework, loaded) is now unscheduled for unloading')
        self.logger.setLevel(logging.DEBUG)

    def test_emit(self):
        logging_methods = [
            (self.logger.debug, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_DEBUG),
            (self.logger.info, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_INFO),
            (self.logger.warning, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_DEFAULT),
            (self.logger.error, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_ERROR),
            (self.logger.critical, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_FAULT)
        ]
        for log_method, log_type in logging_methods:
            sent_message = 'Handler message via %s / 0x%x (%s)' % (log_method, log_type.value, log_type)
            log_method(sent_message)
            self.assert_latest_message(sent_message, log_type)

        sent_message = 'Handler message via logger.exception()'
        self.logger.exception(sent_message, exc_info=False)  # intended to only be called from an exception
        self.assert_latest_message(sent_message, pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_ERROR)

        logging_levels = [logging.DEBUG, logging.INFO, logging.WARNING, logging.ERROR, logging.CRITICAL]
        for log_level in logging_levels:
            expected_type = pyoslog_test_globals.logging_level_to_type(log_level)
            sent_message = 'Handler message via logger.log() at level %d / 0x%x (%s)' % (
                log_level, expected_type.value, expected_type)
            self.logger.log(log_level, sent_message)
            self.assert_latest_message(sent_message, expected_type)

    def test_emit_special_characters(self):
        self.logger.error('Handler message with a null\0character')
        self.assert_latest_message('Handler message with a null\\x00character',
                                   pyoslog_test_globals.TestLogTypes.OS_LOG_TYPE_ERROR)

    def assert_latest_message(self, sent_message, log_type):
        received_message = pyoslog_test_globals.get_latest_log_message(self.log_store)

        # see test_logging.py for further details about this approach
        if pyoslog.os_log_type_enabled(self.handler._log_object, log_type.value):
            self.assertEqual(pyoslog_test_globals.oslog_level_to_type(received_message.level()), log_type)
            self.assertEqual(received_message.subsystem(), pyoslog_test_globals.LOG_SUBSYSTEM)
            self.assertEqual(received_message.category(), pyoslog_test_globals.LOG_CATEGORY)
            self.assertEqual(received_message.composedMessage(), sent_message)
        else:
            print('Skipped: custom log object Handler tests with disabled type 0x%x (%s)' % (log_type.value, log_type))


if __name__ == '__main__':
    unittest.main()
