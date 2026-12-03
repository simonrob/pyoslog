#include "Python.h"

#include <os/log.h>
#include <os/object.h>
#include <string.h>

// log objects are passed to Python as capsules that wrap the native os_log_t pointer directly (which is never NULL);
// OS_LOG_DISABLED is represented by None
#define LOG_CAPSULE_NAME "os_log_t"

// subsystem lengths > 249 bytes lead to error messages about read failures and no category value;
// category lengths > 254 bytes lead to overflow and no category value
#define MAX_SUBSYSTEM_LENGTH 249
#define MAX_CATEGORY_LENGTH 254

PyDoc_STRVAR(_pyoslog_doc, "Send messages to the macOS unified logging system. See: "
                           "https://developer.apple.com/documentation/os/os_log");

/* -------------------------------------------------------------------------- */

// PyArg_ParseTuple "O&" converter: returns 1 and sets *result on success, or returns 0 with an exception set on failure
static int convert_log_object(PyObject *py_log, void *result) {
  if (py_log == Py_None) {
    *(os_log_t *)result = OS_LOG_DISABLED;
    return 1;
  }

  // PyCapsule_IsValid also guarantees that the stored pointer is not NULL
  if (PyCapsule_IsValid(py_log, LOG_CAPSULE_NAME)) {
    *(os_log_t *)result = PyCapsule_GetPointer(py_log, LOG_CAPSULE_NAME);
    return 1;
  }

  PyErr_SetString(PyExc_TypeError, "invalid log_object - must be pyoslog.OS_LOG_DEFAULT, pyoslog.OS_LOG_DISABLED, "
                                   "or an object created with pyoslog.os_log_create");
  return 0;
}

// PyArg_ParseTuple "O&" converter: validates the value *before* casting, so that we can detect / reject invalid values
static int convert_log_type(PyObject *py_type, void *result) {
  // reject bools (an int subclass) and non-int values (e.g., floats) rather than truncating them
  if (PyLong_Check(py_type) && !PyBool_Check(py_type)) {
    const long type = PyLong_AsLong(py_type);
    if (type == -1 && PyErr_Occurred()) {
      if (!PyErr_ExceptionMatches(PyExc_OverflowError)) {
        return 0;
      }
      PyErr_Clear(); // don't report errors in converting; clear so that we report the TypeError below
    } else {
      switch (type) {
      case OS_LOG_TYPE_DEFAULT:
      case OS_LOG_TYPE_INFO:
      case OS_LOG_TYPE_DEBUG:
      case OS_LOG_TYPE_ERROR:
      case OS_LOG_TYPE_FAULT:
        *(os_log_type_t *)result = (os_log_type_t)type;
        return 1;
      default:
        break;
      }
    }
  }

  PyErr_SetString(PyExc_TypeError,
                  "invalid log_type - must be one of pyoslog.OS_LOG_TYPE_DEFAULT, pyoslog.OS_LOG_TYPE_INFO, "
                  "pyoslog.OS_LOG_TYPE_DEBUG, pyoslog.OS_LOG_TYPE_ERROR or pyoslog.OS_LOG_TYPE_FAULT");
  return 0;
}

/* -------------------------------------------------------------------------- */

PyDoc_STRVAR(os_log_with_type_doc,
             "Sends a message at a specific logging level, such as default, info, debug, error, or fault, to the "
             "logging system. The message must be a UTF-8 encoded bytes object without null bytes. "
             "See: https://developer.apple.com/documentation/os/os_log_with_type");

static PyObject *py_os_log_with_type(PyObject *Py_UNUSED(self), PyObject *args) {
  os_log_t log;
  os_log_type_t log_type;
  const char *log_message;

  // automatically sets an exception on failure (including for messages that contain null bytes - the Python wrapper
  // escapes these before calling, but we check here as a fallback)
  if (!PyArg_ParseTuple(args, "O&O&y", convert_log_object, &log, convert_log_type, &log_type, &log_message)) {
    return NULL;
  }

  // TODO: can we support custom formats here? (must be constant strings - we could offer `%{public}s`/`%{private}s`
  //  as options? Or even a set of precompiled format options to allow for public/private mixing in the same message?)
  // note: empty string logging is no issue, and the platform automatically truncates messages >= 1024 characters
  os_log_with_type(log, log_type, "%{public}s", log_message);
  Py_RETURN_NONE;
}

PyDoc_STRVAR(os_log_type_enabled_doc,
             "Returns a Boolean value that indicates whether the log can write messages with the specified log type. "
             "See: https://developer.apple.com/documentation/os/1643749-os_log_type_enabled");

static PyObject *py_os_log_type_enabled(PyObject *Py_UNUSED(self), PyObject *args) {
  os_log_t log;
  os_log_type_t log_type;

  // automatically sets an exception on failure
  if (!PyArg_ParseTuple(args, "O&O&", convert_log_object, &log, convert_log_type, &log_type)) {
    return NULL;
  }

  return PyBool_FromLong(os_log_type_enabled(log, log_type));
}

static void os_log_release(PyObject *capsule) {
  const os_log_t log = PyCapsule_GetPointer(capsule, LOG_CAPSULE_NAME);
  if (log != NULL && log != OS_LOG_DEFAULT) {
    os_release(log);
  }
}

PyDoc_STRVAR(os_log_create_doc, "Creates a custom log object. See: "
                                "https://developer.apple.com/documentation/os/1643744-os_log_create");

static PyObject *py_os_log_create(PyObject *Py_UNUSED(self), PyObject *args) {
  const char *subsystem;
  const char *category;

  // automatically sets an exception on failure
  if (!PyArg_ParseTuple(args, "ss", &subsystem, &category)) {
    return NULL;
  }

  const size_t subsystem_length = strlen(subsystem);
  if (subsystem_length == 0) {
    PyErr_SetString(PyExc_ValueError, "subsystem string must not be empty");
    return NULL;
  }
  if (subsystem_length > MAX_SUBSYSTEM_LENGTH) {
    PyErr_SetString(PyExc_ValueError, "subsystem string must be at most 249 bytes in length (when UTF-8 encoded)");
    return NULL;
  }

  const size_t category_length = strlen(category);
  if (category_length == 0) {
    PyErr_SetString(PyExc_ValueError, "category string must not be empty");
    return NULL;
  }
  if (category_length > MAX_CATEGORY_LENGTH) {
    PyErr_SetString(PyExc_ValueError, "category string must be at most 254 bytes in length (when UTF-8 encoded)");
    return NULL;
  }

  const os_log_t log = os_log_create(subsystem, category);
  PyObject *capsule = PyCapsule_New(log, LOG_CAPSULE_NAME, os_log_release);
  if (capsule == NULL && log != NULL) {
    os_release(log); // the capsule now cannot release the log object for us
  }
  return capsule;
}

// allow use of the OS_LOG_DEFAULT object
static PyObject *py__get_os_log_default(PyObject *Py_UNUSED(self), PyObject *Py_UNUSED(ignored)) {
  return PyCapsule_New(OS_LOG_DEFAULT, LOG_CAPSULE_NAME, os_log_release);
}

// TODO: possible additions: signposts (os/signpost.h - names must also be string literals, so would need a fixed set),
//  and constants for the special categories (e.g., OS_LOG_CATEGORY_POINTS_OF_INTEREST)
//  see: // https://github.com/apple-oss-distributions/xnu/blob/main/libkern/os/log.h
//  and (only available locally): $(xcrun --show-sdk-path)/usr/include/os/signpost.h
static PyMethodDef module_methods[] = {
    {.ml_name = "os_log_with_type",
     .ml_meth = (PyCFunction)py_os_log_with_type,
     .ml_flags = METH_VARARGS,
     .ml_doc = os_log_with_type_doc},
    {.ml_name = "os_log_type_enabled",
     .ml_meth = (PyCFunction)py_os_log_type_enabled,
     .ml_flags = METH_VARARGS,
     .ml_doc = os_log_type_enabled_doc},
    {.ml_name = "os_log_create",
     .ml_meth = (PyCFunction)py_os_log_create,
     .ml_flags = METH_VARARGS,
     .ml_doc = os_log_create_doc},
    {.ml_name = "_get_os_log_default",
     .ml_meth = (PyCFunction)py__get_os_log_default,
     .ml_flags = METH_NOARGS,
     .ml_doc = NULL},
    {.ml_name = NULL} /* sentinel */
};

static PyModuleDef module_definition = {.m_base = PyModuleDef_HEAD_INIT,
                                        .m_name = "_pyoslog",
                                        .m_doc = _pyoslog_doc,
                                        .m_size = -1,
                                        .m_methods = module_methods,
                                        .m_slots = NULL,
                                        .m_traverse = NULL,
                                        .m_clear = NULL,
                                        .m_free = NULL};

// must be exported (not static) so that the interpreter can find it when importing the module
PyMODINIT_FUNC PyInit__pyoslog(void) { // NOLINT(misc-use-internal-linkage)
  // automatically sets an exception on failure
  PyObject *module = PyModule_Create(&module_definition);
  if (module == NULL) {
    return NULL;
  }

#if defined(Py_GIL_DISABLED) && !defined(Py_LIMITED_API)
  // we don't hold any mutable state, and os_log is itself thread-safe, so this module is safe to use without the GIL
  PyUnstable_Module_SetGIL(module, Py_MOD_GIL_NOT_USED);
#endif

  // standard log types
  if (PyModule_AddIntConstant(module, "OS_LOG_TYPE_DEFAULT", OS_LOG_TYPE_DEFAULT) < 0 ||
      PyModule_AddIntConstant(module, "OS_LOG_TYPE_INFO", OS_LOG_TYPE_INFO) < 0 ||
      PyModule_AddIntConstant(module, "OS_LOG_TYPE_DEBUG", OS_LOG_TYPE_DEBUG) < 0 ||
      PyModule_AddIntConstant(module, "OS_LOG_TYPE_ERROR", OS_LOG_TYPE_ERROR) < 0 ||
      PyModule_AddIntConstant(module, "OS_LOG_TYPE_FAULT", OS_LOG_TYPE_FAULT) < 0) {
    Py_DECREF(module);
    return NULL;
  }

  return module;
}
