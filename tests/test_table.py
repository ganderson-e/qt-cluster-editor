import numpy as np
import pytest
from conftest import LABELS, move
from PySide6 import QtCore, QtTest

pd = pytest.importorskip("pandas")
Qt = QtCore.Qt


@pytest.fixture
def frame():
    return pd.DataFrame({
        "speed": [3.0, 1.0, 2.0, 5.123456, np.nan, 4.0], "kind": ["b", "a", None, "Ca", "b", "a"],
        "count": [10, 7, 7, 9, 8, 3],
        "day": pd.to_datetime(["2026-01-03", "2026-01-01", "2026-01-02", None, "2026-02-01",
                               "2026-02-02"])})


@pytest.fixture
def hands(make_hands, frame):
    return make_hands(frame, LABELS, views=[["speed", "count"]])


def order(hands):
    return hands.window.rows.model.order.tolist()


def cell(hands, place, column):
    model = hands.window.rows.model
    return model.data(model.index(place, column))


def search(hands, text):
    hands.window.rows.search.setText(text)
    hands.window.rows._on_search()
    return order(hands)


def click_row(hands, place, held=None):
    view = hands.window.rows.view
    at = view.visualRect(view.model().index(place, 0)).center()
    QtTest.QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, hands.keys[held], at)
    hands.rest()


def test_starts_sorted_by_cluster(hands):
    assert order(hands) == [0, 1, 2, 3, 4, 5]   # noise last
    assert [cell(hands, 0, c) for c in range(6)] == ["0", "0", "3", "b", "10", "2026-01-03"]
    assert cell(hands, 5, 1) == "noise" and cell(hands, 4, 2) == ""


def test_sort_within_clusters(hands):
    rows = hands.window.rows
    rows.sort_by(2)
    assert order(hands) == [1, 2, 0, 3, 4, 5]
    rows.sort_by(2)   # reversed, with missing values still last
    assert order(hands) == [0, 2, 1, 3, 4, 5]
    rows.sort_by(1)   # the clusters from high to low
    assert order(hands) == [3, 4, 0, 2, 1, 5]


def test_sort_by_several_columns(hands):
    rows = hands.window.rows
    rows.sort_by(4)
    rows.sort_by(3, add=True)
    assert order(hands)[:3] == [1, 2, 0]
    assert rows.model.headerData(3, Qt.Orientation.Horizontal).endswith("2")
    rows.group.setChecked(False)
    assert order(hands) == [5, 1, 2, 4, 3, 0]
    rows.sort_by(5)
    assert order(hands) == [1, 2, 0, 4, 5, 3]


@pytest.mark.parametrize("text, rows", [
    ("cluster = 1", [3, 4]), ("cluster = noise", [5]), ("cluster != 0", [3, 4, 5]),
    ("speed > 2", [0, 3, 5]), ("speed>=2 and count < 10", [2, 3, 5]), ("speed = 5.12", [3]),
    ("kind = CA", [3]), ("ca", [3]), ("b", [0, 4]), ("7", [1, 2]), ("5.1235", [3]),
    ("row = 4", [4]), ("day >= 2026-02-01", [4, 5]), ("day = 2026-01-02", [2]),
    ("2026-02", [4, 5]), ("a, cluster = 0", [1]), ("", [0, 1, 2, 3, 4, 5]), ("nothing", [])])
def test_search(hands, text, rows):
    assert sorted(search(hands, text)) == rows


@pytest.mark.parametrize("text, message", [
    ("weight > 3", "no column called 'weight'"), ("speed > fast", "is not one"),
    ("speed >", "Type a value"), ("day > soon", "Write a date")])
def test_search_explains_mistakes(hands, text, message):
    assert search(hands, text) == []
    assert message in hands.window.rows.problem.text()
    assert search(hands, "") == [0, 1, 2, 3, 4, 5] and hands.window.rows.problem.isHidden()


def test_rows_select_points(hands):
    editor = hands.editor
    click_row(hands, 1)
    assert list(editor.selected) == [1]
    assert len(hands.window.graphs[0].rings) == 1
    click_row(hands, 3, held="shift")
    assert list(editor.selected) == [1, 2, 3]
    click_row(hands, 2, held="ctrl")
    assert list(editor.selected) == [1, 3]
    QtTest.QTest.keyClick(hands.window.rows.view, Qt.Key.Key_Down)
    assert list(editor.selected) == [3]
    QtTest.QTest.keyClick(hands.window.rows.view, Qt.Key.Key_E)   # still a key of the window
    assert editor.mode == "edit"
    QtTest.QTest.keyClick(hands.window.rows.view, Qt.Key.Key_X)
    assert editor.labels[3] == -1


def test_points_select_rows(hands):
    hands.click((4.0, 3))
    model = hands.window.rows.model
    colours = [model.data(model.index(place, 0), Qt.ItemDataRole.BackgroundRole) is not None
               for place in range(6)]
    assert colours == [False] * 5 + [True]
    hands.window.rows.set_show(1)
    assert order(hands) == [5]
    hands.legend(0)
    assert order(hands) == [0, 1, 2]


def test_scrolls_to_the_selected_point(make_hands):
    rng = np.random.default_rng(0)
    hands = make_hands(rng.random((5000, 3)), np.arange(5000) % 10)
    hands.editor.select([4321])
    view = hands.window.rows.view
    place = view.rowAt(view.viewport().height() // 2)
    near = hands.window.rows.model.order[max(0, place - 3):place + 4]
    assert 4321 in near


def test_follows_edits(hands):
    editor = hands.editor
    editor.select([0])
    editor.assign(1)
    assert order(hands) == [1, 2, 0, 3, 4, 5]
    assert cell(hands, 2, 1) == "1  (was 0)"
    hands.window.rows.set_show(2)
    assert order(hands) == [0]
    editor.undo()
    assert order(hands) == []


def test_hide_and_show(hands):
    assert hands.window.rows_part.dock.isVisible()
    hands.press("table")
    assert not hands.window.rows_part.dock.isVisible()
    hands.type("t")
    assert hands.window.rows_part.dock.isVisible()


def test_other_dataset_starts_over(hands):
    hands.editor.add_dataset("other", np.random.default_rng(0).random((8, 2)), np.zeros(8, int),
                             views=[[0, 1]])
    search(hands, "speed > 3")
    hands.editor.show_dataset("other")
    assert order(hands) == list(range(8)) and hands.window.rows.search.text() == ""
    assert hands.window.rows.model.name(2) == "column 0"


def press_in_table(hands, key):
    QtTest.QTest.keyClick(hands.window.rows.view, key)
    hands.rest()


def test_pop_out_and_put_back(hands):
    window, rows = hands.window, hands.window.rows
    search(hands, "cluster = 0")
    rows.sort_by(2)
    QtTest.QTest.mouseClick(window.rows_part.out_button, Qt.MouseButton.LeftButton)
    hands.rest()
    out = window.rows_part.window
    assert rows.window() is out and out.isVisible() and rows.view.isVisible()
    assert out.parent() is None and out.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint
    assert not window.rows_part.dock.isVisible() and window.buttons["table"].property("state") == "on"
    assert rows.search.text() == "cluster = 0" and order(hands) == [1, 2, 0]

    out.close()
    hands.rest()
    assert rows.window() is window and rows.view.isVisible() and window.rows_part.dock.isVisible()
    assert order(hands) == [1, 2, 0]
    out.move(40, 30)
    hands.type("T")
    assert window.rows_part.window is out and out.isVisible() and out.pos() == QtCore.QPoint(40, 30)
    QtTest.QTest.mouseClick(out.back, Qt.MouseButton.LeftButton)
    hands.rest()
    assert not out.isVisible() and window.rows_part.dock.isVisible()


def test_popped_out_table_stays_linked(hands):
    editor, rows = hands.editor, hands.window.rows
    hands.type("T")
    click_row(hands, 1)
    assert list(editor.selected) == [1] and len(hands.window.graphs[0].rings) == 1
    hands.click((4.0, 3))
    assert rows.model.data(rows.model.index(5, 0), Qt.ItemDataRole.BackgroundRole) is not None
    press_in_table(hands, Qt.Key.Key_E)
    press_in_table(hands, Qt.Key.Key_N)
    assert editor.labels[5] == 2 and cell(hands, 5, 1) == "2  (was noise)"
    QtTest.QTest.mouseClick(rows.show_button, Qt.MouseButton.LeftButton)
    assert hands.window._popup.parent() is hands.window.rows_part.window
    hands.pick("Changed points")
    assert order(hands) == [5]
    rows.search.setFocus()
    QtTest.QTest.keyClick(rows.search, Qt.Key.Key_Escape)
    assert not rows.search.hasFocus() and not len(editor.selected)


def test_popped_out_table_names_its_dataset(hands):
    hands.type("T")
    hands.editor.add_dataset("other", np.zeros((3, 2)), np.zeros(3, int), views=[[0, 1]])
    hands.editor.show_dataset("other")
    assert hands.window.rows_part.window.windowTitle() == "Data: other"


def test_table_button_closes_the_popped_out_table(hands):
    window = hands.window
    hands.type("T")
    hands.press("table")
    assert not window.rows_part.window.isVisible() and not window.rows_part.dock.isVisible()
    assert window.buttons["table"].property("state") != "on"
    hands.press("table")
    assert window.rows_part.dock.isVisible() and window.rows.view.isVisible()


def test_closing_the_editor_closes_the_popped_out_table(hands):
    hands.type("T")
    hands.editor.close()
    hands.rest()
    assert not hands.window.rows_part.window.isVisible() and not hands.window.isVisible()
    hands.editor._open()
    hands.rest()
    assert hands.window.rows.view.isVisible() and hands.window.rows_part.dock.isVisible()


def test_put_back_keeps_the_selected_row_in_sight(make_hands):
    hands = make_hands(np.random.default_rng(0).random((3000, 3)), np.arange(3000) % 10)
    view = hands.window.rows.view
    hands.type("T")
    hands.window.rows_part.window.resize(900, 700)
    hands.rest()
    hands.editor.select([1234])
    hands.window.rows_part.window.close()
    hands.rest()
    place = int(np.flatnonzero(hands.window.rows.model.order == 1234)[0])
    assert view.rowAt(0) <= place <= view.rowAt(view.viewport().height() - 1)


def fits(hands):
    """Whether the data section is as wide as its table, and the graphs start right after it."""
    window = hands.window
    window.repaint()
    hands.rest()
    gap = window.area.mapTo(window, QtCore.QPoint(0, 0)).x() - window.rows_part.dock.width()
    return (abs(window.rows_part.dock.width() - window.rows.full_width()) <= 1 and gap <= 10
            and not window.rows.view.horizontalScrollBar().maximum())


@pytest.fixture
def three_columns(make_hands):
    hands = make_hands(np.random.default_rng(0).random((400, 3)), np.arange(400) % 5)
    hands.window.resize(1400, 800)
    hands.rest()
    return hands


def test_as_wide_as_its_columns(three_columns):
    window = three_columns.window
    assert fits(three_columns)
    window.resize(1700, 900)
    three_columns.rest()
    assert fits(three_columns)
    three_columns.editor.add_dataset("two", np.zeros((9, 2)), np.zeros(9, int))
    three_columns.editor.show_dataset("two")
    three_columns.rest()
    assert fits(three_columns)


def test_wide_tables_leave_room_for_the_graphs(make_hands):
    hands = make_hands(np.zeros((9, 30)), np.zeros(9, int))
    hands.window.resize(1500, 800)
    hands.rest()
    assert abs(hands.window.rows_part.dock.width() - 675) <= 1
    assert hands.window.rows.view.horizontalScrollBar().maximum() > 0


def test_dragging_the_border_of_the_table(three_columns):
    window = three_columns.window
    before = window.rows_part.dock.width()
    at = QtCore.QPoint(before + 3, window.rows_part.dock.geometry().center().y())
    QtTest.QTest.mouseMove(window, at)
    QtTest.QTest.mousePress(window, Qt.MouseButton.LeftButton, three_columns.keys[None], at)
    for step in (40, 80, 120):
        move(window, QtCore.QPointF(at - QtCore.QPoint(step, 0)), Qt.MouseButton.LeftButton,
             three_columns.keys[None])
        three_columns.rest()
    QtTest.QTest.mouseRelease(window, Qt.MouseButton.LeftButton, three_columns.keys[None],
                              at - QtCore.QPoint(120, 0))
    three_columns.rest()
    after = window.rows_part.dock.width()
    assert abs(before - 120 - after) <= 3
    window.resize(1500, 850)   # it stays as the user made it
    three_columns.rest()
    assert abs(window.rows_part.dock.width() - after) <= 3


def test_fits_a_dataset_that_came_while_popped_out(three_columns):
    three_columns.type("T")
    three_columns.editor.add_dataset("two", np.zeros((9, 2)), np.zeros(9, int))
    three_columns.editor.show_dataset("two")
    three_columns.type("T")
    assert fits(three_columns)


def test_pop_the_clusters_out_and_put_them_back(hands):
    part, legend = hands.window.legend_part, hands.window.legend
    QtTest.QTest.mouseClick(part.out_button, Qt.MouseButton.LeftButton)
    hands.rest()
    assert legend.window() is part.window and legend.view.isVisible() and part.dock.isHidden()
    hands.legend(1)
    assert list(hands.editor.selected) == [3, 4]
    QtTest.QTest.keyClick(part.window, Qt.Key.Key_E)
    hands.legend(0)
    assert list(hands.editor.labels[3:5]) == [0, 0]
    QtTest.QTest.mouseClick(part.window.back, Qt.MouseButton.LeftButton)
    hands.rest()
    assert legend.window() is hands.window and legend.view.isVisible()
    assert not part.window.isVisible()


def test_table_at_another_side(three_columns):
    window = three_columns.window
    for side, fitted in [(Qt.DockWidgetArea.RightDockWidgetArea, True),
                         (Qt.DockWidgetArea.BottomDockWidgetArea, False),
                         (Qt.DockWidgetArea.LeftDockWidgetArea, True)]:
        window.addDockWidget(side, window.rows_part.dock)
        three_columns.rest()
        same = window.rows_part.dock.width() == window.rows.full_width()
        assert same == fitted
        assert window.rows.view.width() <= window.rows.view.full_width()
        three_columns.type("T")
        three_columns.type("T")   # it goes back to the same side
        assert window.dockWidgetArea(window.rows_part.dock) == side
