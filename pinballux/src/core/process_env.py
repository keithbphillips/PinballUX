"""
Environment for programs started by PinballUX (tables, custom launchers, VPinball setup).
"""

import os
import sys
from typing import Dict


def clean_child_environment() -> Dict[str, str]:
    """Copy of os.environ without the AppImage's bundle paths.

    When frozen (PyInstaller, AppImage), variables such as LD_LIBRARY_PATH (and any
    QT_*/GST_* plugin paths set at startup) point into the bundle. Children inherit
    them: VPinballX_GL or a launcher's system python3 then load the bundled libraries
    instead of the system ones and fail (e.g. "undefined symbol" importing PyQt6).

    Every variable whose value references the bundle is restored from its *_ORIG
    copy (PyInstaller keeps one when the variable existed before) or removed, and
    PyInstaller's internal _PYI_* markers are dropped. Unfrozen runs are unchanged.
    """
    env = dict(os.environ)
    bundle_dirs = [d for d in (getattr(sys, '_MEIPASS', None), os.environ.get('APPDIR')) if d]
    if not bundle_dirs and not getattr(sys, 'frozen', False):
        return env

    for name, value in list(env.items()):
        if name.startswith('_PYI_') or name.endswith('_ORIG'):
            continue
        if not any(d in value for d in bundle_dirs):
            continue
        orig = env.get(f'{name}_ORIG')
        if orig:
            env[name] = orig
        else:
            del env[name]

    # PyInstaller bookkeeping; meaningless (or harmful) to other programs
    return {k: v for k, v in env.items() if not (k.startswith('_PYI_') or k.endswith('_ORIG'))}
