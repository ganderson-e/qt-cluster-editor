import numpy as np
import pytest
from conftest import LABELS, POINTS, Hands
from PySide6 import QtCore, QtTest

from qt_cluster_editor import ClusterEditor, Workspace, _settings

Qt = QtCore.Qt
OTHER = np.array([0, 0, 1, 1, 2, 2])
X = np.column_stack([POINTS, POINTS[:, 1] * 2 + np.arange(6)])
NAMES = ["speed", "force", "angle"]
FIRST = "hdbscan[min_cluster_size=15]"


@pytest.fixture
def workspace(tmp_path):
    ws = Workspace(tmp_path / "clusterings")
    ws.add("runs", X, LABELS, "hdbscan", {"min_cluster_size": 15}, columns=NAMES)
    ws.add("runs", X, OTHER, "optics", {"xi": 0.05}, columns=NAMES)
    ws.add("waves", X * 3, OTHER)
    return ws


@pytest.fixture
def edit(workspace):
    """Opens the workspace, and closes what it opened after the test."""
    made = []

    def make(*args, **options):
        made.append(workspace.edit(*args, **options))
        return Hands(made[-1])

    yield make
    for editor in made:
        editor.close()


def put(workspace, text, *place):
    path = workspace._settings_path(*place)
    path.write_text(text, encoding="utf-8")
    return path


def colouring(editor):
    return None if editor._data.value is None else editor._data.value[0]


# ------------------------------------------------------------------ files


@pytest.mark.parametrize("value", [
    True, 3, -1, 0.05, 1e-30, 5.0, "noise", 'a "b" \\ c\n\u00e9', [1, [2, "x"]],
    {"min samples": 5, "a": [1.5]}, float("inf")])
def test_values_come_back(value):
    import tomllib
    back = tomllib.loads(f"x = {_settings.to_toml(value)}")["x"]
    assert back == value and type(back) is type(value)


def test_changes_keep_the_rest_of_the_file(workspace):
    path = put(workspace, '# mine\nviews = [\n  ["speed", "force"],  # first\n  ["speed", "angle"],\n'
                          ']\n\n# colours\ncolor_by = "force"\n[later]\nx = 1\n', "runs")
    workspace.configure("runs", views=[["force", "angle"]], cmap="plasma", color_by=None)
    assert path.read_text() == ('# mine\nviews = [["force", "angle"]]\n\n# colours\n'
                                'cmap = "plasma"\n[later]\nx = 1\n')


def test_new_file_explains_itself(workspace):
    path = workspace.configure()
    text = path.read_text()
    assert path == workspace.folder / "settings.toml" and workspace.settings() == {}
    assert all(f"# {name} = " in text for name in _settings.KNOWN["workspace"])
    # Every example is right once the "# " is gone
    lines = [line[2:] for line in text.splitlines() if " = " in line and line.startswith("# ")]
    put(workspace, "\n".join(lines))
    problems = []
    found = workspace._read_settings(problems=problems)
    assert not problems and set(found) == set(_settings.KNOWN["workspace"])


def test_configure_checks_first(workspace):
    for place, settings in [((), {"tabel": False}), ((), {"color_by": "speed"}),
                            ((), {"table": "middle"}), (("runs",), {"color_by": "weight"}),
                            (("runs",), {"views": [["speed"]]}), (("runs", FIRST), {"cmap": "no"}),
                            (("nothing",), {}), (("runs", "nothing"), {})]:
        with pytest.raises(ValueError):
            workspace.configure(*place, **settings)
    assert workspace.settings() == {} and workspace.settings("runs") == {}


def test_add_notes_what_made_the_labels(workspace):
    assert workspace.settings("runs", FIRST) == {"algorithm": "hdbscan",
                                                 "params": {"min_cluster_size": 15}}
    workspace.remove("runs", FIRST)
    assert not list(workspace.folder.glob("runs/labels/hdbscan*"))
    workspace.configure("runs", color_by="angle")
    workspace.remove("runs")
    assert not (workspace.folder / "runs").exists()


# ----------------------------------------------------------- the noise label


@pytest.mark.parametrize("labels, noise_label", [
    ([0, 0, 1, 1, "noise", 2], "noise"), (["0", "0", "1", "1", "noise", "2"], "noise"),
    (np.array(["0", "0", "1", "1", "noise", "2"]), "noise"), ([5, 5, 6, 6, 0, 7], 0),
    ([0, 0, 1, 1, -99, 2], -99), ([0, 0, 1, 1, np.nan, 2], float("nan")),
    (["0", "0", "1", "1", "9", "2"], 9)])
def test_noise_labels(workspace, labels, noise_label):
    workspace.add("other", X, labels, noise_label=noise_label)
    stored = workspace.labels("other", "original")
    assert list(np.flatnonzero(stored == -1)) == [4] and len(np.unique(stored)) == 4
    workspace.add("other", X, labels, noise_label=noise_label)   # the same thing again
    workspace.add("other", X, labels)                            # it is in the settings now
    workspace.add("other", X, stored)


def test_noise_label_from_the_settings(workspace):
    workspace.configure(noise_label="noise")
    workspace.add("other", X, [0, 1, 1, 2, "noise", 0])
    assert workspace.labels("other", "original")[4] == -1
    workspace.configure("runs", noise_label=0)
    workspace.add("runs", X, [1, 1, 2, 2, 0, 0], "dbscan", columns=NAMES)
    assert list(workspace.labels("runs", "dbscan")) == [1, 1, 2, 2, -1, -1]
    assert list(workspace.labels("runs", FIRST)) == list(LABELS)   # what was there stays


def test_noise_label_written_by_hand(workspace, capsys):
    put(workspace, "noise_label = 2\n", "waves", "original")
    assert list(workspace.labels("waves", "original")) == [0, 0, 1, 1, -1, -1]
    workspace.add("waves", X * 3, OTHER)   # the script that added it still works
    put(workspace, "noise_label = 0\n", "runs", FIRST)   # which has -1 already
    assert list(workspace.labels("runs", FIRST)) == list(LABELS)
    assert "already have -1" in capsys.readouterr().out


def test_labels_that_cannot_be(workspace):
    with pytest.raises(ValueError, match="both"):
        workspace.add("other", X, [0, 0, 1, 1, -1, 2], noise_label=0)
    with pytest.raises(ValueError, match="noise_label='noise'"):
        workspace.add("other", X, [0, 0, 1, 1, "noise", 2])
    with pytest.raises(ValueError):
        workspace.add("other", X, ["walk", "run", "walk", "run", "noise", "run"],
                      noise_label="noise")
    with pytest.raises(ValueError):
        workspace.add("other", X, LABELS, noise_label=[1])
    assert "other" not in workspace.datasets


# ---------------------------------------------------------- opening the editor


def test_opens_as_the_files_say(workspace, edit):
    put(workspace, 'table = false\nlegend = "left"\nlegend_size = 200\nwindow_size = [780, 720]\n'
                   'dark = true\ngpu = false\ndot_size = 9\nlines = true\ncmap = "plasma"\n'
                   'shown_metrics = ["b", "gone"]\n')
    put(workspace, 'views = [["speed", "force"], ["speed", "angle"]]\ncolor_by = "angle"\n'
                   'metric_columns = ["speed"]\n', "runs")
    shapes = {"a": lambda X, y: X.shape[1], "b": lambda X, y: X.shape[1]}
    editor = workspace.edit(metrics=shapes)
    window = editor._window
    editor._open()
    assert [window.width(), window.height()] == [780, 720] and not window.rows_part.is_shown
    hands = Hands(editor)
    hands.rest()
    assert window.legend_part.dock.x() == 0 and abs(window.legend_part.dock.width() - 200) <= 1
    assert window.theme["page"] == "#171a1f" and window.dot_size == 9 and editor.lines
    assert editor.views == [["speed", "force"], ["speed", "angle"]] and colouring(editor) == "angle"
    assert editor.scores == {"b": 1.0} and editor.cmap.name == "plasma"
    assert [name for name, _ in editor._data.choices] == NAMES
    editor.show_dataset("waves-original")
    assert colouring(editor) is None and editor.views == [[0, 1]] and editor.scores == {"b": 3.0}
    editor.close()


def test_what_the_code_passes_goes_first(workspace, edit):
    put(workspace, 'table = false\ncmap = "plasma"\n')
    put(workspace, 'views = [["speed", "angle"]]\ncolor_by = "angle"\ncmap = "magma"\n', "runs")
    put(workspace, 'color_by = "force"\ncmap = "gray"\n', "runs", FIRST)
    editor = edit(table=True, cmap="cividis", color_by={"runs": "speed"},
                  views={"runs": [["force", "angle"]]}).editor
    assert editor._window.rows_part.is_shown and editor.cmap.name == "cividis"
    assert colouring(editor) == "speed" and editor.views == [["force", "angle"]]
    assert colouring(edit(color_by="cluster").editor) is None


def test_a_clustering_with_its_own_colouring(workspace, edit):
    put(workspace, 'color_by = "force"\n', "runs")
    put(workspace, 'color_by = "angle"\ncmap = ["navy", "white"]\n', "runs", FIRST)
    workspace.add("runs", X, OTHER[::-1], "dbscan", columns=NAMES)
    editor = edit("runs").editor
    own, others = f"runs-{FIRST}", ["runs-dbscan", "runs-optics[xi=0.05]"]
    editor.show_dataset(own)
    assert colouring(editor) == "angle" and editor.cmap.name == "my colours"
    editor.show_dataset(others[0])
    assert colouring(editor) == "force" and editor.cmap.name == "viridis"
    editor.color_by("speed")
    editor.cmap = "magma"
    editor.show_dataset(own)
    assert colouring(editor) == "angle" and editor.cmap.name == "my colours"
    editor.color_by()
    editor.show_dataset(others[1])   # shared with the other one, across the one between them
    assert colouring(editor) == "speed" and editor.cmap.name == "magma"
    editor.show_dataset(own)
    assert colouring(editor) is None


@pytest.mark.parametrize("place, text, message", [
    ((), "tabel = false", "settings.toml: a workspace has no setting 'tabel'. Did you mean 'table'"),
    ((), 'color_by = "speed"', "It is a setting of a dataset and a clustering"),
    ((), 'table = "under"', "table must be one of"), ((), "dot_size = true", "dot_size must be"),
    ((), "noise_label = noise", "Text needs quotes"), ((), "lines = True", "small letters"),
    (("runs",), 'color_by = "sped"', "runs/settings.toml: color_by: X has no column 'sped'"),
    (("runs",), 'views = [["speed", "sped"]]', "views: X has no column 'sped'"),
    (("runs", FIRST), 'cmap = "blueish"', f"labels/{FIRST}.toml: cmap 'blueish' is not")])
def test_mistakes_do_not_stop_it(workspace, edit, capsys, place, text, message):
    put(workspace, f"{text}\n", *place)
    hands = edit()
    assert message in capsys.readouterr().out
    assert hands.status.startswith("Settings: clusterings/")
    assert hands.window.rows_part.is_shown and colouring(hands.editor) is None


def test_a_good_setting_beside_a_mistake(workspace, edit):
    put(workspace, "\ufefftabel = 1\r\nlines = true\r\n")   # as Notepad may write it
    assert edit().editor.lines


def test_two_names_for_the_same_data(workspace, edit, capsys):
    workspace.add("runs again", X, LABELS, columns=NAMES)
    put(workspace, 'views = [["force", "angle"]]\ncolor_by = "angle"\n', "runs again")
    editor = edit().editor
    assert "has the same data as runs" in capsys.readouterr().out
    editor.show_dataset("runs again-original")
    assert colouring(editor) == "angle"
    editor.show_dataset(f"runs-{FIRST}")
    assert colouring(editor) is None


# ------------------------------------------------------------ save as default


def save(hands, start):
    hands.press("default")
    items = hands.window._popup.list
    hands.pick(next(items.item(i).text() for i in range(items.count())
                    if items.item(i).text().startswith(start)))


def test_save_the_layout(workspace, edit):
    hands = edit(metrics={name: lambda X, y: 1 for name in "abcd"})
    window = hands.window
    window.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, window.rows_part.dock)
    window.legend_part.pop_out()
    window.resize(1000, 700)
    hands.editor.lines = True
    hands.editor.shown_metrics = ["d"]
    hands.rest()
    save(hands, "The layout")
    assert "Saved in clusterings/settings.toml" in hands.status
    assert workspace.settings() == {"table": "bottom", "legend": "window", "lines": True,
                                    "window_size": [1000, window.height()], "shown_metrics": ["d"]}
    again = edit(metrics={name: lambda X, y: 1 for name in "abcd"})
    editor = workspace.edit(metrics={name: lambda X, y: 1 for name in "abcd"})
    editor._open()
    assert editor._window.legend_part.is_out
    assert editor.lines and editor.shown_metrics == ["d"]
    editor.close()
    window = again.window
    assert window.dockWidgetArea(window.rows_part.dock) == Qt.DockWidgetArea.BottomDockWidgetArea


def test_save_the_layout_with_the_table_hidden(workspace, edit):
    hands = edit()
    hands.press("table")
    save(hands, "The layout")
    assert workspace.settings()["table"] is False
    assert not edit().window.rows_part.is_shown


def test_save_the_graphs_and_the_colouring(workspace, edit):
    hands = edit("runs")
    editor = hands.editor
    editor.set_views([["speed", "angle"], ["force", "angle"]])
    editor.color_by("force")
    editor.cmap = ["navy", "white", "red", "black"]
    hands.type("C")
    hands.type("c")
    save(hands, "The graphs and the colouring, for runs")
    colours = ["#000080", "#ffffff", "#ff0000", "#000000"]
    assert workspace.settings("runs") == {"views": [["speed", "angle"], ["force", "angle"]],
                                          "color_by": "force", "cmap": colours}
    again = edit("runs").editor
    assert again.views == editor.views and colouring(again) == "force"
    assert np.allclose(again.cmap(np.linspace(0, 1, 9)), editor.cmap(np.linspace(0, 1, 9)))


def test_save_the_colouring_of_one_clustering(workspace, edit):
    hands = edit("runs")
    editor = hands.editor
    editor.color_by("angle")
    save(hands, "The colouring, only for hdbscan")
    assert workspace.settings("runs", FIRST)["color_by"] == "angle"
    assert workspace.settings("runs", FIRST)["algorithm"] == "hdbscan"
    editor.color_by()
    save(hands, "The graphs and the colouring")   # this goes for this clustering as well
    assert "color_by" not in workspace.settings("runs", FIRST)
    assert workspace.settings("runs")["color_by"] == "cluster"
    assert colouring(edit("runs").editor) is None


def test_edited_versions_keep_the_colouring(workspace, edit):
    put(workspace, 'color_by = "angle"\n', "runs", FIRST)
    editor = edit("runs").editor
    editor.select([0])
    editor.assign_new()
    editor.save("mine")
    assert colouring(editor) == "angle"
    assert workspace.settings("runs", f"{FIRST}-edited-mine") == {"color_by": "angle"}


def test_remove_the_defaults(workspace, edit):
    put(workspace, "dark = true\ntable = false\n")
    put(workspace, 'color_by = "angle"\nmetric_columns = ["speed"]\n', "runs")
    hands = edit("runs")
    save(hands, "Remove")
    assert workspace.settings() == {"dark": True}
    assert workspace.settings("runs") == {"metric_columns": ["speed"]}
    save(hands, "Remove")
    assert "no saved defaults" in hands.status


def test_a_broken_file_is_not_overwritten(workspace, edit):
    path = put(workspace, "table = off\n")
    hands = edit()
    save(hands, "The layout")
    assert "Could not save" in hands.status and path.read_text() == "table = off\n"


def test_only_with_a_workspace(hands):
    assert not hands.window.buttons["default"].isVisible()
    with pytest.raises(ValueError):
        hands.editor.save_as_default("layout")


def test_sizes_from_the_options(open_editor):
    editor = open_editor(table="right", legend="left", table_size=260, legend_size=180)
    hands = Hands(editor)
    window = hands.window
    assert abs(window.rows_part.dock.width() - 260) <= 1
    assert abs(window.legend_part.dock.width() - 180) <= 1 and window.legend_part.dock.x() == 0
    for options in ({"table": "under"}, {"legend": False}, {"window_size": [3]},
                    {"table_size": "big"}):
        with pytest.raises(ValueError):
            ClusterEditor(POINTS, LABELS, **options)


def test_maximized(open_editor):
    editor = open_editor(window_size="maximized")
    editor._open()
    assert editor._window.isMaximized() and editor._window.layout_now()["window_size"] == "maximized"
    QtTest.QTest.qWait(1)
