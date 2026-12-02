import os
import sys

import setuptools

NAME = 'pyoslog'

about = {}
working_directory = os.path.join(os.path.abspath(os.path.dirname(__file__)), NAME)
with open(os.path.join(working_directory, '__version__.py')) as version_file:
    exec(version_file.read(), about)

with open(os.path.join(os.path.dirname(working_directory), 'README.md')) as readme_file:
    readme = readme_file.read()

# see compatibility.py - allow installation on older versions (or other OSs) but provide is_supported() at runtime
compatibility_module_name = 'compatibility'
compatibility_module_path = os.path.join(working_directory, '%s.py' % compatibility_module_name)
is_old_python_version = sys.version_info < (3, 5,)
try:
    # noinspection PyUnresolvedReferences
    import importlib.util

    if is_old_python_version:  # importlib.util.module_from_spec wasn't always present
        raise ImportError('importlib.util.module_from_spec is not available')
    spec = importlib.util.spec_from_file_location(compatibility_module_name, compatibility_module_path)
    if spec is None or spec.loader is None:  # not expected for a .py file (note: not ImportError; see fallback below)
        raise RuntimeError('Unable to load %s' % compatibility_module_path)
    compatibility = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(compatibility)
except ImportError:
    # noinspection PyUnresolvedReferences
    import imp  # removed in python 3.12, but newer versions will have importlib, so not an issue

    compatibility = imp.load_source(compatibility_module_name, compatibility_module_path)

ext_modules = []
setup_options = {}
if compatibility.is_supported():
    # build against the stable ABI (https://docs.python.org/3/c-api/stable.html) so that a single wheel per architecture
    # works with every version from 3.6 onwards (except free-threaded, where we fall back to version-specific wheels)
    import sysconfig

    extension_name = '_' + NAME
    extension_sources = ['%s/_%s.c' % (NAME, NAME)]
    if sysconfig.get_config_var('Py_GIL_DISABLED'):
        ext_modules.append(setuptools.Extension(extension_name, extension_sources))
    else:
        ext_modules.append(setuptools.Extension(extension_name, extension_sources,
                                                define_macros=[('Py_LIMITED_API', '0x03060000')], py_limited_api=True))
        setup_options['bdist_wheel'] = {'py_limited_api': 'cp36'}

# https://setuptools.pypa.io/en/latest/references/keywords.html or https://docs.python.org/3/distutils/apiref.html
setuptools.setup(
    name=NAME,
    version=about['__version__'],
    description=about['__description__'],
    long_description=readme,
    long_description_content_type='text/markdown',
    author=about['__author__'],
    author_email=about['__author_email__'],
    url=about['__url__'],
    project_urls={
        'Documentation': 'https://pyoslog.readthedocs.io/',
        'Bug Tracker': '%s/issues' % about['__url__'],
        'Source Code': about['__url__'],
    },

    platforms=['darwin'],
    packages=[NAME],
    ext_modules=ext_modules,
    options=setup_options,

    # could do, e.g., 'typing;python_version<"3.5"' but some old versions don't support that syntax...
    install_requires=['typing'] if is_old_python_version else [],

    package_data={'': ['LICENSE']},
    include_package_data=True,

    license=about['__license__'],
    classifiers=[
        'Operating System :: MacOS',
        'Programming Language :: Python',
        'Programming Language :: Python :: 3',
        'Programming Language :: Python :: Implementation :: CPython',
        'Programming Language :: C',
        'Topic :: Software Development',
        'Topic :: System :: Logging',
        'Typing :: Typed',
        'Intended Audience :: Developers',
        'Development Status :: 5 - Production/Stable'
    ]
)
