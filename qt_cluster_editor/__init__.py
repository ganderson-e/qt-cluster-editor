"""Look at clustered data in a window, compare clusterings, and edit their labels by hand.

    from qt_cluster_editor import Workspace

    ws = Workspace("clusterings")
    ws.add("spikes", X, labels, "hdbscan", {"min_cluster_size": 15})
    editor = ws.edit()
    editor.show()       # in a script, waits until you close the window
"""

import os

os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
import pyqtgraph.Qt  # noqa: E402

if pyqtgraph.Qt.QT_LIB != "PySide6":
    raise ImportError(f"pyqtgraph already runs with {pyqtgraph.Qt.QT_LIB}, but the cluster editor "
                      "needs PySide6. Import qt_cluster_editor first.")

from ._data import NOISE, clustering_name  # noqa: E402
from .editor import ClusterEditor  # noqa: E402
from .workspace import Workspace  # noqa: E402

__version__ = "0.1.0"
__all__ = ["ClusterEditor", "Workspace", "clustering_name", "NOISE"]
