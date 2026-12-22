import numpy as np
import pytest
from conftest import LABELS, POINTS
from PySide6 import QtCore, QtGui, QtWidgets

RIGHT = QtCore.Qt.MouseButton.RightButton
VIEWS = [[0, 1], [0, 2], [1, 2]]


@pytest.fixture
def blobs(make_hands):
    rng = np.random.default_rng(0)
    labels = np.repeat([0, 1, 2, -1], 100)
    centres = np.array([[0, 0, 0], [10, 0, 5], [0, 10, 9], [5, 5, 5.0]])
    X = centres[labels] + rng.normal(scale=0.5, size=(400, 3))
    return make_hands(X, labels, views=VIEWS, columns=["speed", "force", "angle"])


def inside(graph, rows):
    (x0, x1), (y0, y1) = graph._now()
    x, y = graph.points[rows].T
    return ((x > x0) & (x < x1) & (y > y0) & (y < y1)).mean()


def turn_wheel(hands, graph, point, steps):
    graph = hands.window.graphs[graph]
    at = QtCore.QPointF(hands.at(graph, point))
    widget = graph.plot.viewport()
    for _ in range(abs(steps)):
        event = QtGui.QWheelEvent(at, QtCore.QPointF(widget.mapToGlobal(at)), QtCore.QPoint(),
                                  QtCore.QPoint(0, 120 if steps > 0 else -120),
                                  QtCore.Qt.MouseButton.NoButton,
                                  QtCore.Qt.KeyboardModifier.NoModifier,
                                  QtCore.Qt.ScrollPhase.NoScrollPhase, False)
        QtWidgets.QApplication.sendEvent(widget, event)
    hands.rest()


def test_everything_is_in_view(blobs):
    assert all(inside(graph, slice(None)) == 1 for graph in blobs.window.graphs)
    assert not blobs.window.buttons["out"].isEnabled()


def test_zoom_to_cluster_and_back(blobs):
    graphs = blobs.window.graphs
    blobs.type("1")
    blobs.type("Return")
    ones = np.flatnonzero(blobs.editor.labels == 1)
    assert all(inside(graph, ones) == 1 for graph in graphs)
    assert inside(graphs[0], blobs.editor.labels == 0) == 0
    blobs.type("Z")
    assert not any(graph.is_zoomed for graph in graphs)
    graphs[0].undo_button.click()
    assert graphs[0].is_zoomed and not graphs[1].is_zoomed


def test_zoom_only_one_graph(blobs):
    blobs.press("zooms")
    blobs.pick("Graph 2:  speed, angle")
    blobs.legend(2)
    blobs.press("zoom")
    assert [graph.is_zoomed for graph in blobs.window.graphs] == [False, True, False]


def test_box_zoom_and_undo(blobs):
    graph = blobs.window.graphs[0]
    blobs.press("box")
    blobs.drag([(8, -1), (11, 2)])
    first = graph._now()
    assert np.allclose(first, ((8, 11), (-1, 2)), atol=0.1)
    assert not len(blobs.editor.selected)
    blobs.drag([(9, 0), (10, 1)])
    assert np.allclose(graph._now(), ((9, 10), (0, 1)), atol=0.1)
    blobs.drag([(9.25, 0.25), (9.75, 0.75)], button=RIGHT)   # zooms out again
    assert np.ptp(graph._now(), axis=1) == pytest.approx(2, abs=0.1)
    graph.undo_button.click()
    graph.undo_button.click()
    assert np.allclose(graph._now(), first)
    graph.undo_button.click()
    assert not graph.is_zoomed and not graph.undo_button.isEnabled()
    blobs.type("Escape")
    blobs.drag([(7, -2), (11.6, -2), (11.6, 2), (7, 2)])
    assert len(blobs.editor.selected) == 100   # back to selecting


def test_pan(blobs):
    graph = blobs.window.graphs[0]
    before = np.array(graph._now())
    blobs.type("p")
    blobs.drag([(2, 2), (4, 3)])
    assert np.allclose(np.array(graph._now()) - before, [[-2, -2], [-1, -1]], atol=0.1)
    blobs.type("p")
    assert blobs.window.tool is None


def test_wheel_is_one_action(blobs):
    graph = blobs.window.graphs[1]
    before = graph._now()
    turn_wheel(blobs, 1, (5, 5), 3)
    after = np.ptp(graph._now(), axis=1)
    assert (after < 0.6 * np.ptp(before, axis=1)).all()
    assert len(graph.steps) == 1
    graph.undo_button.click()
    assert np.allclose(graph._now(), before)


def test_hover(blobs):
    graph = blobs.window.graphs[0]
    row = 150
    blobs.point_at(graph.points[row])
    assert graph._tip.isVisible() and "cluster 1" in graph._tip.text()
    blobs.type("z")
    assert inside(graph, blobs.editor.labels == 1) == 1 and graph.is_zoomed
    blobs.editor.zoom_to()
    blobs.point_at((5, -0.2))
    assert not graph._tip.isVisible()


def test_colours(blobs):
    editor = blobs.editor
    blobs.type("c")
    assert editor._data.value[0] == "speed" and "Coloured by speed" in blobs.status
    assert blobs.window.legend.bar.isVisible()
    blobs.press("colour")
    blobs.pick("angle")
    assert editor._data.value[0] == "angle"
    blobs.press("scale")
    blobs.pick("rainbow")
    blobs.press("scale")
    blobs.pick("Reverse")
    assert editor._scale == "rainbow_r"
    editor.cmap = ["navy", "white"]
    assert np.allclose(editor.cmap(0.0)[:3], (0, 0, 0.5), atol=0.01)
    editor.color_by()
    assert not blobs.window.legend.bar.isVisible()


def test_colour_values_with_gaps_and_outliers(open_editor):
    X = np.column_stack([np.arange(300.0), np.arange(300.0), np.arange(300.0)])
    X[0, 2], X[1, 2] = np.nan, 1e9
    editor = open_editor(X, np.zeros(300, dtype=int), color_by=2)
    look, palette, _ = editor._look()
    assert look[0] == 256 and look[1] == 255 and 100 < look[150] < 156
    assert len(palette) == 514


def test_lines_follow_labels(blobs):
    blobs.press("lines")
    lines = blobs.window.graphs[0].lines
    assert len(lines) == 3   # not for noise
    assert all((np.diff(line[:, 0]) >= 0).all() for line in lines._lines)
    blobs.legend(1)
    assert sorted(lines._colors[:, 3]) == [51, 51, 255]
    blobs.type("l")
    assert len(lines) == 0


def test_lines_are_grey_while_points_show_values(blobs):
    blobs.press("lines")
    lines = blobs.window.graphs[0].lines
    grey, before = [140, 140, 140], lines._colors.tolist()
    assert grey not in lines._colors[:, :3].tolist()
    blobs.type("c")
    assert lines._colors[:, :3].tolist() == [grey] * 3
    blobs.legend(1)   # a highlighted cluster keeps its colour
    assert lines._colors[1].tolist() == [*before[1][:3], 255]
    assert lines._colors[[0, 2]].tolist() == [[*grey, 51]] * 2
    blobs.legend(1)
    blobs.type("C")
    assert blobs.editor._data.value is None
    blobs.editor.select([])
    assert lines._colors.tolist() == before


def test_change_graphs(blobs):
    window, editor = blobs.window, blobs.editor
    blobs.legend(2)
    blobs.press("zoom")
    kept = window.graphs[2]._now()
    window.graphs[1].removing.emit()
    assert editor.views == [["speed", "force"], ["force", "angle"]]
    assert np.allclose(window.graphs[1]._now(), kept)
    window.graphs[0].pick_column.emit(1, QtCore.QPoint(5, 5))
    blobs.pick("angle")
    assert editor.views[0] == ["speed", "angle"] and not window.graphs[0].is_zoomed
    blobs.press("add")
    assert editor.views[2] == ["speed", "force"]
    editor.set_views([["angle", "speed"]])
    blobs.rest()
    assert len(window.graphs) == 1 and not window.graphs[0].remove_button.isVisible()


def test_click_an_axis_name(blobs):
    from PySide6 import QtTest
    graph = blobs.window.graphs[0]
    label = graph.axes[0].label
    at = graph.plot.mapFromScene(label.sceneBoundingRect().center())
    QtTest.QTest.mouseClick(graph.plot.viewport(), QtCore.Qt.MouseButton.LeftButton,
                            QtCore.Qt.KeyboardModifier.NoModifier, at)
    blobs.rest()
    blobs.pick("angle")
    assert blobs.editor.views[0] == ["angle", "force"]


def test_dates_and_gaps(make_hands):
    pd = pytest.importorskip("pandas")
    frame = pd.DataFrame({"when": pd.date_range("2026-01-01", periods=6, freq="D"),
                          "speed": [1, 2, np.nan, 4, 5, 6], "kind": list("aabbcc")})
    hands = make_hands(frame, LABELS, views=[["when", "speed"]])
    graph = hands.window.graphs[0]
    assert graph.points[0, 0] == pd.Timestamp("2026-01-01").timestamp()
    assert len(graph.dots) == 5
    assert hands.editor._data.table.plottable == [0, 1]
    graph.plot.grab()   # draws the axis once
    axis = graph.axes[0]
    texts = [text for spacing, values in axis.tickValues(*graph._now()[0], 600)
             for text in axis.tickStrings(values, 1, spacing)]
    assert "Jan" in " ".join(texts) and "03" in " ".join(texts)


def test_metrics(make_hands):
    seen = []

    def count(X, labels):
        seen.append(labels.copy())
        labels[:] = 0   # must not reach the editor
        return X.shape[1]

    def broken(X, labels):
        raise ZeroDivisionError("only one cluster")

    metrics = {"Count": count, "Broken": broken, "a": lambda X, y: 1, "b": lambda X, y: 2.5}
    hands = make_hands(POINTS, LABELS, metrics=metrics)
    editor = hands.editor
    assert editor.scores == {"Count": 2.0, "Broken": None, "a": 1.0}
    assert "only one cluster" in hands.window.scores.text()
    assert np.array_equal(editor.labels, LABELS)
    editor.select([0])
    editor.assign(5)
    assert editor.score == 2 and seen[-1][0] == 5 and len(seen) == 2
    hands.press("metrics")
    hands.pick("b")
    hands.pick("Count")
    assert editor.shown_metrics == ["Broken", "a", "b"]
    hands.window._popup.close()
    editor.assign_new()
    assert len(seen) == 2


def test_picture_and_size_of_dots(open_editor, tmp_path):
    editor = open_editor(POINTS, LABELS, dot_size=12, dark=True)
    path = editor.save_picture(tmp_path / "graphs.png")
    assert not QtGui.QImage(str(path)).isNull()
    assert editor._window.graphs[0].dots.diameter == 12
    with pytest.raises(OSError):
        editor.save_picture(tmp_path / "missing" / "graphs.png")


def test_dots_are_drawn_where_they_belong(make_hands):
    """The same for the processor and the graphics card."""
    X = np.array([[0, 0], [1, 1], [0, 1.0]])
    hands = make_hands(X, [0, 1, -1], dot_size=20, table=False)
    graph = hands.window.graphs[0]
    picture = graph.plot.grab().toImage()

    def color(point, shift=(0, 0)):
        at = hands.at(graph, point) + QtCore.QPoint(*shift)
        ratio = picture.devicePixelRatio()
        return picture.pixelColor(round(at.x() * ratio), round(at.y() * ratio)).name()

    assert color((0, 0)) == "#257de0" and color((1, 1)) == "#f47230"
    assert color((0, 0), (7, 0)) == "#257de0" and color((0, 0), (13, 0)) == "#ffffff"
    assert color((0, 1)) != "#ffffff" and color((0, 1), (6, 0)) == "#ffffff"   # a cross
    assert color((0, 1), (4, 4)) != "#ffffff"


def test_turning_the_card_off(open_editor):
    editor = open_editor(POINTS, LABELS, gpu=False)
    assert editor.drawn_by is None
    assert editor._window._drawn_by.text() == "Drawn by the processor"


def test_card_that_fails(make_hands, monkeypatch):
    from qt_cluster_editor import _marks
    monkeypatch.setattr(_marks, "MARK_FRAGMENT", "this is not a shader")
    monkeypatch.setattr(_marks.Marks, "FRAGMENT", "this is not a shader")
    hands = make_hands()
    hands.window.repaint()
    hands.rest()
    assert hands.editor.drawn_by is None   # fell back
    assert len(hands.window.graphs[0].dots) == 6
    picture = hands.window.graphs[0].plot.grab().toImage()
    at = hands.at(hands.window.graphs[0], POINTS[0])
    assert picture.pixelColor(at).name() == "#257de0"


def test_graphs_go_where_they_have_most_room():
    from qt_cluster_editor._data import grid_for
    assert grid_for(1, 900, 500) == (1, 1)
    assert grid_for(2, 1000, 500) == (1, 2)
    assert grid_for(2, 500, 700) == (2, 1)
    assert grid_for(4, 1000, 700) == (2, 2)
    assert grid_for(2, 640, 480, now=1) == (2, 1) and grid_for(2, 640, 480, now=2) == (1, 2)


def test_graphs_move_when_the_window_changes(make_hands):
    hands = make_hands(views=[[0, 1], [1, 0]])
    first, second = hands.window.graphs
    hands.window.resize(1700, 640)
    hands.rest()
    assert first.y() == second.y() and first.x() < second.x()
    hands.window.resize(1050, 1000)
    hands.rest()
    assert first.x() == second.x() and first.y() < second.y()


def test_zoom_and_its_graphs_are_one_control(make_hands):
    hands = make_hands(views=[[0, 1], [1, 0]])
    zoom, where = hands.window.buttons["zoom"], hands.window.buttons["zooms"]
    assert zoom.parent() is where.parent() and where.x() == zoom.x() + zoom.width()
    assert zoom.property("join") == "left" and where.text().startswith("in: all graphs")
    hands.press("zooms")
    hands.pick("Graph 2:  column 1, column 0")
    assert where.text().startswith("in: graph 2")
    hands.window.remove_graph(hands.window.graphs[1])
    hands.rest()
    assert not where.isVisible() and zoom.property("join") == ""
