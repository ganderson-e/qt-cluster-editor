"""Qt's application, and running it in scripts, consoles and notebooks."""

import os
import sys

from PySide6 import QtCore

import pyqtgraph as pg

_open = set()   # editors with a window, so that Python does not throw them away


def get_app():
    """Start Qt, if it is not running yet."""
    if QtCore.QCoreApplication.instance() is None and sys.platform.startswith("linux") \
            and not any(os.environ.get(name) for name in
                        ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM")):
        # Qt would end the whole Python process
        raise RuntimeError("The editor cannot open a window, because this computer has no "
                           "display. If your notebook runs on a server, run it on your own "
                           "computer instead.")
    return pg.mkQApp("Cluster editor")


def runs_by_itself():
    """Whether windows keep working while the user goes on in a notebook or a console.

    In Jupyter and IPython this first asks IPython to look after Qt's windows.
    """
    shell = None
    if "IPython" in sys.modules:
        shell = sys.modules["IPython"].get_ipython()
    if shell is None:
        return hasattr(sys, "ps1") or bool(sys.flags.interactive)
    try:
        shell.enable_gui("qt")
    except Exception as error:
        print("The editor's window will not respond, because the notebook already runs the "
              f"windows of another toolkit ({error}). Restart the kernel and open the editor "
              "first.", file=sys.stderr)
    return True


def wait_for(window):
    """Run Qt until this window is closed."""
    loop = QtCore.QEventLoop()
    window.closed.connect(loop.quit)
    loop.exec()
