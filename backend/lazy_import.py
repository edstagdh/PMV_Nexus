"""A module loaded the first time it's used, not when the file naming it is imported (3.17.13).

    np = lazy("numpy")      # numpy isn't loaded yet
    ...
    np.zeros(3)             # loaded here

OpenCV and numpy are only used by the heavy jobs, which run in the worker process (backend/workers.py):
the modules with that code can be imported by the app itself (for their constants and plain-Python
helpers) without loading OpenCV and numpy into it -- tens of MB that could never be given back.
"""
from __future__ import annotations

import importlib
from typing import Any


class lazy:   # noqa: N801 -- used like a module
    __slots__ = ("_name", "_mod")

    def __init__(self, name: str):
        self._name = name
        self._mod = None

    def __getattr__(self, attr: str) -> Any:
        mod = self._mod
        if mod is None:
            mod = self._mod = importlib.import_module(self._name)
        return getattr(mod, attr)
