"""Run the tests with: python -m pytest

They need no display. To test drawing with OpenGL, set TEST_WITH_OPENGL=1 on a computer with
a display. A software driver counts as a graphics card then.
"""

import os

if not os.environ.get("TEST_WITH_OPENGL"):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6 import QtCore, QtTest, QtWidgets

import qt_cluster_editor
from qt_cluster_editor import _marks

Qt = QtCore.Qt

if os.environ.get("TEST_WITH_OPENGL"):
    _marks.SOFTWARE = ()


class Hands:
    """Uses the window as a person would, with the mouse and the keys."""

    keys = {"shift": Qt.KeyboardModifier.ShiftModifier, "ctrl": Qt.KeyboardModifier.ControlModifier,
            None: Qt.KeyboardModifier.NoModifier}

    def __init__(self, editor):
        self.editor, self.window = editor, editor._window
        editor._open()
        self.window.resize(1200, 800)
        self.rest()

    def rest(self):
        for _ in range(4):
            QtWidgets.QApplication.processEvents()

    def at(self, graph, point):
        """Where a point of the data is in a graph's widget."""
        view = graph.view
        scene = view.mapViewToScene(QtCore.QPointF(*map(float, point)))
        return graph.plot.mapFromScene(scene)

    def drag(self, points, graph=0, held=None, button=Qt.MouseButton.LeftButton):
        graph = self.window.graphs[graph]
        widget = graph.plot.viewport()
        places = [self.at(graph, point) for point in points]
        QtTest.QTest.mousePress(widget, button, self.keys[held], places[0])
        for a, b in zip(places, places[1:]):
            for share in (0.3, 0.7, 1):
                QtTest.QTest.qWait(12)   # pyqtgraph skips movements that follow too soon
                at = QtCore.QPointF(a) + (QtCore.QPointF(b) - QtCore.QPointF(a)) * share
                move(widget, at, button, self.keys[held])
        QtTest.QTest.mouseRelease(widget, button, self.keys[held], places[-1])
        self.rest()

    def click(self, point, graph=0, held=None):
        graph = self.window.graphs[graph]
        QtTest.QTest.mouseClick(graph.plot.viewport(), Qt.MouseButton.LeftButton, self.keys[held],
                                self.at(graph, point))
        self.rest()

    def point_at(self, point, graph=0):
        graph = self.window.graphs[graph]
        QtTest.QTest.qWait(12)
        move(graph.plot.viewport(), QtCore.QPointF(self.at(graph, point)), Qt.MouseButton.NoButton,
             self.keys[None])
        self.rest()

    def type(self, text):
        """Type letters, or press a named key such as Return."""
        for key in [text] if hasattr(Qt.Key, f"Key_{text}") and len(text) > 1 else text:
            if len(key) > 1:
                QtTest.QTest.keyClick(self.window, getattr(Qt.Key, f"Key_{key}"))
            else:
                QtTest.QTest.keyClicks(self.window, key)
        self.rest()

    def press(self, name):
        """Click a button at the top."""
        button = self.window.buttons[name]
        assert button.isVisible(), f"{name} is hidden"
        QtTest.QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.rest()

    def legend(self, label):
        """Click a cluster in the legend."""
        view, rows = self.window.legend.view, self.window.legend.model.rows
        place = view.visualRect(view.model().index(rows.index(label), 0)).center()
        QtTest.QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, self.keys[None], place)
        self.rest()

    def pick(self, text):
        """Pick an entry of the list that is open."""
        items = self.window._popup.list
        item = next(items.item(i) for i in range(items.count()) if items.item(i).text() == text)
        items.itemClicked.emit(item)
        self.rest()

    @property
    def status(self):
        return self.window._status.text()


def move(widget, at, button, held):
    from PySide6 import QtGui
    event = QtGui.QMouseEvent(QtCore.QEvent.Type.MouseMove, at,
                              QtCore.QPointF(widget.mapToGlobal(at)), Qt.MouseButton.NoButton,
                              button, held)
    QtWidgets.QApplication.sendEvent(widget, event)


POINTS = np.array([[0, 0], [1, 0], [2, 0], [0, 5], [1, 5], [2, 5.0]])
LABELS = np.array([0, 0, 0, 1, 1, -1])


@pytest.fixture
def open_editor():
    """Opens editors, and closes them after the test."""
    made = []

    def make(*data, **options):
        editor = qt_cluster_editor.ClusterEditor(*(data or (POINTS, LABELS)), **options)
        made.append(editor)
        return editor

    yield make
    for editor in made:
        editor.close()
        editor._window.deleteLater()
    QtWidgets.QApplication.processEvents()


@pytest.fixture
def hands(open_editor):
    return Hands(open_editor())


@pytest.fixture
def make_hands(open_editor):
    return lambda *data, **options: Hands(open_editor(*data, **options))
