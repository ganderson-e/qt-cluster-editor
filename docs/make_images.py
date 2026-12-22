"""Take the screenshots for the documentation, without showing a window on the screen."""

import os
import pathlib
import sys

if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from qt_cluster_editor import ClusterEditor, clustering_name
from qt_cluster_editor._widgets import SaveDialog


def make_data():
    """Four waves over time with scattered noise, and two clusterings of them."""
    rng = np.random.default_rng(1)
    wave = np.repeat([0, 1, 2, 3, -1], [110, 110, 110, 110, 40])
    time = rng.uniform(0, 10, len(wave))
    signal = np.sin(time + wave) + 2 * wave + rng.normal(scale=0.12, size=len(wave))
    signal[wave == -1] = rng.uniform(-2, 8, 40)
    angle = np.cos(0.7 * time) + 0.3 * wave
    coarse = np.where(wave > 1, wave - 1, wave)
    return np.column_stack([time, signal, angle]), wave, coarse


def noise_share(X, labels):
    return (labels == -1).mean()


def cluster_count(X, labels):
    return len(set(labels) - {-1})


def largest_cluster(X, labels):
    return np.bincount(labels[labels >= 0]).max()


def spread(X, labels):
    return np.mean([X[labels == label].std() for label in set(labels) - {-1}])


def main(folder):
    folder = pathlib.Path(folder)
    folder.mkdir(exist_ok=True)
    X, fine, coarse = make_data()
    editor = ClusterEditor(
        X, {clustering_name("hdbscan", min_cluster_size=15): fine,
            clustering_name("optics", xi=0.05): coarse},
        [["time", "signal"], ["time", "angle"]], columns=["time", "signal", "angle"],
        name="waves", gpu=False,   # so that the pictures are the same on every computer
        metrics={"Noise share": noise_share, "Clusters": cluster_count,
                 "Largest cluster": largest_cluster, "Spread": spread})
    window = editor._window
    window.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
    window.resize(1240, 800)
    window.show()

    def save(name, over=None, at=None):
        """Save the window, with the list or dialog that is open over it."""
        editor.scores   # wait for them
        for _ in range(5):
            QtWidgets.QApplication.processEvents()
        picture = window.grab()
        if over is not None:
            painter = QtGui.QPainter(picture)
            painter.drawPixmap(at, over.grab())
            painter.end()
            over.close()
        picture.save(str(folder / f"{name}.png"))

    def save_list(name, button, choose):
        choose()
        below = window.buttons[button]
        save(name, window._popup, below.mapTo(window, QtCore.QPoint(0, below.height() + 3)))

    half_wave = np.flatnonzero((X[:, 0] > 5) & (fine == 2))
    save("viewer")
    editor.mode = "edit"
    editor.select(half_wave)
    save("editor")
    editor.mode = "view"
    editor.select([])

    window.rows.sort_by(3)
    window.rows.search.setText("cluster = 2 and time > 6")
    window.rows._on_search()
    editor.select(window.rows.model.order[:3])
    save("table")
    window.rows.search.clear()
    window.rows._on_search()
    editor.select([])

    save_list("metrics", "metrics", window._pick_metrics)
    editor.color_by("angle")
    editor.lines = True
    save("lines")
    editor.save_html(folder / "example.html")
    editor.lines = False
    save_list("scale", "scale", window._pick_scale)
    editor.color_by()

    window.toggle_tool("box")
    window.graphs[1].note_view()
    window.graphs[1]._show(((2, 7), (-1.2, 1)))
    save("zoom")
    window.toggle_tool("box")
    editor.zoom_to()

    editor.mode = "edit"
    editor.select(half_wave)
    editor.assign_new()
    box = SaveDialog(window, editor._preview_name, editor._save_typed)
    box.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
    box.edit.setText("split")
    box.show()
    save("save", box, QtCore.QPoint(390, 280))
    editor.close()


if __name__ == "__main__":
    main(pathlib.Path(__file__).parent / "images")
