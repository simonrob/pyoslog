import os
import platform
import sys


def is_supported():
    """Unified logging is only present in macOS 10.12 and later, but it is nicer to not have to check OS type or version
    strings when installing or importing pyoslog. Use this method at runtime to check whether the module is supported.

    It is important to note that if :py:func:`is_supported` is ``False`` then none of the module's other methods or
    constants will exist."""
    if os.environ.get('PYOSLOG_OVERRIDE_IS_SUPPORTED', ''):
        print('Warning: overriding pyoslog.is_supported() to return True in all cases - '
              'use only to build documentation and/or run tests')
        return True

    if sys.platform != 'darwin' or sys.version_info < (3, 0,):
        return False

    # compare as integer tuples rather than floats (as a float, '10.9' would be considered newer than '10.12')
    try:
        macos_version = tuple(int(part) for part in platform.mac_ver()[0].split('.')[:2])
    except ValueError:  # e.g., an empty version string if the version cannot be determined
        return False
    return macos_version >= (10, 12,)


is_supported.__annotations__ = {'return': bool}
