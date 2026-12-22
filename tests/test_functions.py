"""Colouring the points by a function of their columns."""

import numpy as np
import pytest
from conftest import Hands

from qt_cluster_editor import ClusterEditor, Workspace

RUNS = np.array([[1, 10], [2, 20], [3, 30], [4, 40.0]])
LABELS = [0, 0, 1, -1]


def power(d):
    return d["speed"] * d["force"]


@pytest.fixture
def runs(open_editor):
    def make(color_by, **options):
        return open_editor(RUNS, LABELS, columns=["speed", "force"], color_by=color_by, **options)
    return make


@pytest.fixture
def workspace(tmp_path):
    made = Workspace(tmp_path / "clusterings")
    made.add("runs", RUNS, LABELS, "a", columns=["speed", "force"])
    made.add("runs", RUNS, [1, 1, 0, 0], "b", columns=["speed", "force"])
    return made


@pytest.fixture
def edit(workspace):
    made = []

    def make(**options):
        made.append(workspace.edit(**options))
        return made[-1]

    yield make
    for editor in made:
        editor.close()


def colouring(editor):
    value = editor._data.value
    return None if value is None else (value[0], value[1].tolist())


def menu(editor):
    return [name for name, _ in editor._data.choices]


def test_forms(runs):
    products = [10, 40, 90, 160]
    editor = runs(power)
    assert colouring(editor) == ("power", products)
    assert menu(editor) == ["power", "speed", "force"]
    assert colouring(runs(lambda d: d["speed"] > 2)) == ("value", [0, 0, 1, 1])

    editor = runs({"product": power, "ratio": lambda d: d["force"] / d["speed"]})
    assert colouring(editor) == ("product", products)
    assert menu(editor) == ["product", "ratio", "speed", "force"]

    editor = runs(["force", {"product": power}, power])   # a list is the whole menu
    assert colouring(editor)[0] == "force" and menu(editor) == ["force", "product", "power"]
    editor = runs(["cluster", power])
    assert colouring(editor) is None and menu(editor) == ["power"]


def test_what_a_function_gets(open_editor):
    X = np.array([[200, 1], [100, 2]], dtype=np.uint8)
    got = []

    def double(d):
        got.append(d)
        d[1][:] = 0   # its own copy
        return d[0] * 2

    editor = open_editor(X, [0, 1], color_by=double)
    assert colouring(editor)[1] == [400, 200]   # not 144, as in uint8
    assert X[:, 1].tolist() == [1, 2] and list(got[0]) == [0, 1] and 1 in got[0] and 2 not in got[0]


def test_dataframe(open_editor):
    pd = pytest.importorskip("pandas")
    frame = pd.DataFrame({"day": pd.to_datetime(["2026-01-01", "2026-01-03"]), "n": [1, 2],
                          "kind": ["a", "b"], "ok": [True, False]})
    editor = open_editor(frame, [0, 1], color_by={
        "days": lambda d: (d["day"] - d["day"].min()) / np.timedelta64(1, "D"),
        "is a": lambda d: d["kind"] == "a",
        "not ok": lambda d: ~d["ok"],
        "series": lambda d: pd.Series(d["n"])})
    assert [values.tolist() for _, values in editor._data.choices[:4]] == [
        [0, 2], [1, 0], [0, 1], [1, 2]]


@pytest.mark.parametrize("function, message", [
    (lambda d: d["sped"], r"'f' failed with KeyError: X has no column 'sped'. Its columns are"),
    (lambda d: 1 / 0, "'f' failed with ZeroDivisionError: division by zero$"),
    (lambda d: 1 if d["speed"] > 2 else 0, "use np.where instead of if"),
    (lambda d: __import__("math").sin(d["speed"]), "np.sin instead of math.sin"),
    (lambda d: d["speed"][:3], "each of the 4 rows, but it returned 3 values"),
    (lambda d: 5, "but it returned a single int"),
    (lambda d: None, "but it returned nothing"),
    (lambda d: np.ones((4, 2)), r"but it returned a ndarray of shape \(4, 2\)"),
    (lambda d: list("abcd"), "must return numbers"),
    ("speed", "'f' must be a function of the columns, got str"),
])
def test_mistakes(runs, function, message):
    with pytest.raises(ValueError, match=message):
        runs({"f": function})


def test_names(runs):
    for given, message in [({"speed": power}, "already is a column called 'speed'"),
                           ([power, power], "Two functions are called 'power'"),
                           ({"cluster": power}, "already called 'cluster'"), ({}, "empty dict")]:
        with pytest.raises(ValueError, match=message):
            runs(given)


def test_in_the_window(runs):
    user = Hands(runs(["cluster", "speed", {"product": power}], views=[["speed", "force"]]))
    user.press("colour")
    user.pick("product")
    assert colouring(user.editor)[0] == "product" and user.status == "Coloured by product."
    assert user.window.legend.bar.isVisible()
    user.point_at((3, 30))
    assert "product = 90" in user.window.graphs[0]._tip.text()
    user.type("c")
    assert colouring(user.editor) is None


def test_from_code(runs):
    editor = runs(None)
    editor.color_by({"product": power})
    assert colouring(editor)[0] == "product" and menu(editor) == ["speed", "force", "product"]
    editor.color_by("speed")
    editor.color_by("product")
    assert colouring(editor)[0] == "product"
    editor.color_by({"product": lambda d: -d["speed"]})   # a better one, such as from Jupyter
    assert colouring(editor)[1] == [-1, -2, -3, -4] and menu(editor)[2:] == ["product"]
    with pytest.raises(ValueError, match="failed"):
        editor.color_by(lambda d: d["x"])
    assert colouring(editor)[0] == "product"


def test_clusterings_share_it(open_editor):
    calls = []

    def count(d):
        calls.append(1)
        return d[0]

    editor = open_editor(RUNS, {"a": LABELS, "b": [0, 0, 0, 0]}, color_by=count)
    editor.add_dataset("more", RUNS + 1, {"c": LABELS, "d": LABELS}, color_by=count)
    assert len(calls) == 2   # once for each data
    editor.color_by({"new": lambda d: d[1]})
    editor.show_dataset("data-b")
    assert colouring(editor)[0] == "new" and "new" in menu(editor)
    editor.show_dataset("more-d")
    assert colouring(editor)[0] == "count" and "new" not in menu(editor)


def test_workspace(workspace, edit):
    workspace.configure("runs", color_by="force")
    assert colouring(edit(color_by={"product": power}))[0] == "product"
    assert colouring(edit(color_by={"runs": power}))[0] == "power"
    assert colouring(edit(color_by={"runs": {"product": power}}))[0] == "product"
    assert colouring(edit())[0] == "force"   # the settings did not change

    workspace.add("other", RUNS[:, :1].repeat(2, axis=1), LABELS)
    assert colouring(edit(color_by={"runs": power}, datasets=["other", "runs"])) is None
    with pytest.raises(ValueError, match="Dataset 'other': color_by: .* no column 'speed'"):
        edit(color_by=power, datasets=["other", "runs"])
    with pytest.raises(ValueError, match="no dataset 'runz'"):
        edit(color_by={"runz": "speed"})


def test_cannot_be_saved_as_default(workspace, edit):
    user = Hands(edit(color_by={"product": power}))
    user.press("default")
    user.pick("The graphs and the colouring, for runs")
    assert "cannot hold the colouring by 'product'" in user.status and not user.status.endswith("…")
    assert workspace.settings("runs") == {}
    for wrong in (power, {"product": power}, ["speed", power]):
        with pytest.raises(ValueError, match="color_by cannot be a function in a settings file"):
            workspace.configure("runs", color_by=wrong)
    user.press("colour")
    user.pick("speed")
    user.editor.save_as_default("dataset")
    assert workspace.settings("runs")["color_by"] == "speed"


def test_failing_edit_leaves_no_window(workspace, edit, monkeypatch):
    workspace.add("other", RUNS + 1, LABELS)
    closed = []
    monkeypatch.setattr(ClusterEditor, "close", lambda editor: closed.append(editor))
    with pytest.raises(ValueError):
        edit(color_by=power, datasets=["runs", "other"])
    assert len(closed) == 1
    closed[0]._window.close()
