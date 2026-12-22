import numpy as np
import pytest
from conftest import LABELS, POINTS

from qt_cluster_editor import ClusterEditor

BOX = [(-0.05, -0.2), (1.2, -0.2), (1.2, 0.3), (-0.05, 0.3)]   # around the first two points


def test_lasso_then_number(hands):
    editor = hands.editor
    hands.press("edit")
    hands.drag(BOX)
    assert list(editor.selected) == [0, 1]
    hands.type("12")
    hands.type("Return")
    assert list(editor.labels) == [12, 12, 0, 1, 1, -1]
    assert list(editor.changed) == [0, 1]
    assert list(LABELS) == [0, 0, 0, 1, 1, -1]


def test_click_with_keys_held(hands):
    editor = hands.editor
    hands.click(POINTS[0])
    assert list(editor.selected) == [0]
    hands.click(POINTS[4], held="shift")
    assert list(editor.selected) == [0, 4]
    hands.click(POINTS[0], held="ctrl")
    assert list(editor.selected) == [4]
    hands.click((1, 2.5))
    assert not len(editor.selected)


def test_select_button(hands):
    hands.press("edit")
    hands.click(POINTS[0])
    hands.press("how")
    hands.pick("Add to the selection")
    hands.drag([(1.8, 4.7), (2.1, 4.7), (2.1, 5.2), (1.8, 5.2)])
    assert list(hands.editor.selected) == [0, 5]
    hands.press("how")
    hands.pick("Remove from the selection")
    hands.click(POINTS[0])
    assert list(hands.editor.selected) == [5]


def test_new_noise_undo_redo(hands):
    editor = hands.editor
    hands.type("e")
    hands.drag(BOX)
    hands.type("n")
    assert list(editor.labels[:2]) == [2, 2]
    hands.click(POINTS[2])
    hands.type("x")
    assert editor.labels[2] == -1
    hands.type("u")
    assert editor.labels[2] == 0 and list(editor.selected) == [2]
    hands.press("undo")
    assert np.array_equal(editor.labels, LABELS)
    assert not hands.window.buttons["undo"].isEnabled()
    hands.type("U")
    hands.press("redo")
    assert list(editor.labels) == [2, 2, -1, 1, 1, -1]


def test_viewer_mode_keeps_labels(hands):
    hands.drag(BOX)
    hands.type("nxuU")
    assert np.array_equal(hands.editor.labels, LABELS)
    assert "viewer mode" in hands.status
    hands.legend(1)   # selects, and moves nothing
    assert list(hands.editor.selected) == [3, 4]
    assert not hands.window.buttons["new"].isVisible()


def test_legend_moves_points(hands):
    editor = hands.editor
    hands.press("edit")
    hands.legend(1)
    assert list(editor.selected) == [3, 4]
    hands.legend(0)
    assert list(editor.labels) == [0, 0, 0, 0, 0, -1]
    hands.click(POINTS[0])
    hands.legend("new")
    assert editor.labels[0] == 2
    hands.click(POINTS[1])
    hands.legend(-1)
    assert editor.labels[1] == -1


def test_escape(hands):
    hands.press("edit")
    hands.drag(BOX)
    hands.type("1")
    hands.type("Escape")
    hands.type("Return")
    assert np.array_equal(hands.editor.labels, LABELS) and len(hands.editor.selected) == 2
    hands.type("Escape")
    assert not len(hands.editor.selected)


def test_search_lists_matching_clusters(make_hands):
    rng = np.random.default_rng(0)
    hands = make_hands(rng.random((600, 2)), np.arange(600) % 120)
    hands.type("11")
    assert hands.window.legend.model.rows == [11, *range(110, 120)]
    assert "Enter: zoom to cluster 11" in hands.status
    hands.type("Return")
    assert set(hands.editor.labels[hands.editor.selected]) == {11}
    assert hands.window.graphs[0].is_zoomed and hands.window.typed == ""
    hands.type("999")
    assert "no cluster 999" in hands.status


def test_letters_work_while_typing_in_the_search_box(hands):
    from PySide6 import QtTest
    box = hands.window.legend.search
    box.setFocus()
    QtTest.QTest.keyClicks(box, "1z")
    hands.rest()
    assert box.text() == "1" and hands.window.graphs[0].is_zoomed


def test_from_code(open_editor):
    editor = open_editor()
    editor.select([0, 1])
    editor.assign_new()
    editor.select(np.array([False] * 5 + [True]))
    editor.assign(1)
    assert list(editor.labels) == [2, 2, 0, 1, 1, 1]
    editor.undo()
    editor.undo()
    editor.redo()
    assert list(editor.labels) == [2, 2, 0, 1, 1, -1]
    with pytest.raises(ValueError):
        editor.assign(-2)


@pytest.mark.parametrize("labels", [[0, 0, 0.5, 1, 1, 1], [0, 0, 0], ["a"] * 6, [-2] * 6])
def test_wrong_labels(labels):
    with pytest.raises(ValueError):
        ClusterEditor(POINTS, labels)


def test_wrong_options():
    for options in ({"views": [[0, 7]]}, {"views": [0, 1]}, {"columns": ["a"]},
                    {"color_by": "speed"}, {"shown_metrics": ["DBCV"]}, {"cmap": "no such scale"}):
        with pytest.raises(ValueError):
            ClusterEditor(POINTS, LABELS, **options)


def test_text_columns_are_not_on_an_axis(open_editor):
    pd = pytest.importorskip("pandas")
    frame = pd.DataFrame({"kind": list("aabbcc"), "x": range(6), "y": range(6)})
    assert open_editor(frame, LABELS).views == [["x", "y"]]
    with pytest.raises(ValueError, match="kind"):
        ClusterEditor(frame, LABELS, views=[["kind", "x"]])
