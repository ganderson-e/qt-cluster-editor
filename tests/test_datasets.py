import numpy as np
import pytest
from conftest import LABELS, POINTS, Hands
from PySide6 import QtTest

from qt_cluster_editor import ClusterEditor, Workspace, clustering_name

OTHER = np.array([0, 0, 1, 1, 2, 2])


@pytest.fixture
def workspace(tmp_path):
    ws = Workspace(tmp_path / "clusterings")
    ws.add("spikes", POINTS, LABELS, "hdbscan", {"min_cluster_size": 15})
    ws.add("spikes", POINTS, OTHER, "optics", {"xi": 0.05})
    ws.add("waves", POINTS * [1, 3], OTHER, columns=["time", "height"])
    return ws


@pytest.fixture
def hands(workspace):
    editor = workspace.edit()
    yield Hands(editor)
    editor.close()


FIRST = "spikes-hdbscan[min_cluster_size=15]"
SECOND = "spikes-optics[xi=0.05]"


def test_switching(hands):
    editor = hands.editor
    assert editor.datasets == [FIRST, SECOND, "waves-original"]
    hands.legend(0)
    hands.press("zoom")
    zoom = hands.window.graphs[0]._now()
    hands.type("d")
    assert editor.dataset == SECOND and list(editor.selected) == [0, 1, 2]
    assert hands.window.graphs[0]._now() == zoom   # the same data keeps its zoom
    hands.press("dataset")
    hands.pick("waves-original")
    assert not len(editor.selected) and not hands.window.graphs[0].is_zoomed
    hands.type("D")
    assert np.allclose(hands.window.graphs[0]._now(), zoom)


def test_save_in_window(hands, workspace):
    editor = hands.editor
    editor.select([0])
    editor.assign_new()
    hands.press("save")
    box = hands.window._save_box
    QtTest.QTest.keyClicks(box.edit, "merged")
    assert box.preview.text().endswith(f"{FIRST}-edited-merged")
    box.accept()
    name = "hdbscan[min_cluster_size=15]-edited-merged"
    assert workspace.labels("spikes", name)[0] == 2
    assert editor.dataset == f"spikes-{name}" and list(editor.saved) == [f"spikes-{name}"]
    assert np.array_equal(editor.all_labels[FIRST], LABELS)
    assert "in the workspace" in hands.status


def test_unsaved_edits_are_kept(hands, workspace, capsys):
    hands.editor.select([0])
    hands.editor.assign(1)
    hands.editor.close()
    hands.editor._open()
    hands.editor.close()   # not a second time
    kept = [name for name in workspace.datasets["spikes"] if "unsaved" in name]
    assert kept == ["hdbscan[min_cluster_size=15]-edited-unsaved"]
    assert workspace.labels("spikes", kept[0])[0] == 1
    assert list(hands.editor.changed) == [0]


def test_save_csv(open_editor, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    editor = open_editor(POINTS, LABELS, name="spikes")
    editor.select([5])
    editor.assign(1)
    path = editor.save("by hand")
    assert path.name == "spikes-by hand.csv" and editor.save("by hand").name == "spikes-by hand-2.csv"
    table = np.loadtxt(path, delimiter=",", skiprows=1, dtype=int)
    assert np.array_equal(table[:, 1], LABELS) and np.array_equal(table[:, 2], editor.labels)


def test_from_datasets(open_editor):
    editor = ClusterEditor.from_datasets({"a": (POINTS, {"x": LABELS, "y": OTHER}),
                                          "b": (POINTS * 2, LABELS)})
    assert editor.datasets == ["a-x", "a-y", "b"]
    with pytest.raises(ValueError):
        editor.add_dataset("b", POINTS, LABELS)
    with pytest.raises(ValueError):
        editor.show_dataset("c")
    editor.close()


def test_workspace_options(workspace):
    editor = workspace.edit("waves", metrics={"n": lambda X, y: len(y)}, views=[["height", "time"]],
                            gpu=False, table=False)
    assert editor.views == [["height", "time"]] and editor.scores == {"n": 6.0}
    editor.close()
    with pytest.raises(ValueError):
        workspace.edit("nothing")


def test_names():
    assert clustering_name("hdbscan", min_samples=5, min_cluster_size=15) == \
        "hdbscan[min_cluster_size=15,min_samples=5]"


def test_frames_come_back(workspace):
    pd = pytest.importorskip("pandas")
    frame = pd.DataFrame({"speed": np.arange(6.0), "kind": list("aabbcc"),
                          "day": pd.date_range("2026-01-01", periods=6)})
    workspace.add("runs", frame, LABELS)
    pd.testing.assert_frame_equal(workspace.data("runs"), frame)
    editor = workspace.edit("runs", views=[["day", "speed"]])
    assert editor._window.rows.model.data(editor._window.rows.model.index(0, 3)) == "a"
    editor.close()
