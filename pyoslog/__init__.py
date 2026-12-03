from .compatibility import is_supported

if is_supported():
    # noinspection unused-imports
    from .core import *
    # noinspection unused-imports
    from .handler import *

    # remove globals so they are not revealed to importers
    del core  # type: ignore
    del handler  # type: ignore

del compatibility  # type: ignore
