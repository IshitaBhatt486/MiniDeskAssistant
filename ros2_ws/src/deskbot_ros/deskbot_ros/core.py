"""Finds and imports legacy/simplified_code.py, whose classes the nodes run.

It is imported from where it lies, so its settings, calibration, models and saved data (tasks.json, phone.json,
photos/ ...) are the same ones the one-file program uses.
"""

import importlib.util
import os
import sys
from pathlib import Path

NAME = "simplified_code"


def find_core(env=None, starts=None, home=None):
    """The path of simplified_code.py: DESKBOT_CORE, else legacy/ in a parent of this file or of the current
    folder, else the home folder (where it is copied on the Pi)."""
    env = os.environ.get("DESKBOT_CORE", "") if env is None else env
    if env:
        path = Path(env).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"DESKBOT_CORE is set to {path}, which is not a file")
        return path.resolve()
    home = Path.home() if home is None else home
    starts = [Path(__file__).resolve(), Path.cwd()] if starts is None else starts
    tried = [d / "legacy" / f"{NAME}.py" for s in starts for d in (s, *s.parents)]
    tried += [home / f"{NAME}.py", home / "deskbot" / "legacy" / f"{NAME}.py"]
    for path in tried:
        if path.is_file():
            return path.resolve()
    raise FileNotFoundError(f"{NAME}.py not found. Run from the repository, or set DESKBOT_CORE to its full path")


def load_core():
    if NAME not in sys.modules:
        spec = importlib.util.spec_from_file_location(NAME, find_core())
        module = importlib.util.module_from_spec(spec)
        sys.modules[NAME] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            del sys.modules[NAME]
            raise
    return sys.modules[NAME]
