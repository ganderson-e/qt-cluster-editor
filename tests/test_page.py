"""The web page that Export makes. What it does in a browser is not tested here."""

import base64
import json
import re

import numpy as np
import pytest
from conftest import LABELS, POINTS, Hands
from PySide6 import QtWidgets


def read(path):
    """What the page holds, with its arrays unpacked."""
    text = path.read_text(encoding="utf-8")
    page = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>',
                                text, re.DOTALL)[1])

    def unpack(packed):
        return np.frombuffer(base64.b64decode(packed["data"]), packed["type"])

    for column in page["columns"]:
        column["values"] = unpack(column["values"])
    for key in ("cluster", "look", "marks", "selected"):
        page[key] = unpack(page[key])
    return page, text


def test_it_holds_what_is_on_show(open_editor, tmp_path):
    X = np.column_stack([POINTS, POINTS[:, 0] / 3, np.arange(6) + 90210])
    editor = open_editor(X, LABELS, [["a", "b"]], columns=["a", "b", "c", "private"],
                         color_by={"double": lambda d: 2 * d["c"]}, lines=True, name="runs")
    editor._window.graphs[0].zoom_to(LABELS == 0)
    editor.select([4])
    path = editor.save_html(tmp_path / "runs.html")
    page, text = read(path)
    assert "private" not in text and page["title"] == "runs"
    assert [column["name"] for column in page["columns"]] == ["a", "b", "double"]
    for column, values in zip(page["columns"], [X[:, 0], X[:, 1], 2 * X[:, 2]]):
        assert np.allclose(column["values"], values, rtol=1e-6)
    assert [column["whole"] for column in page["columns"]] == [True, True, False]
    assert page["columns"][page["value"]]["name"] == "double" and len(page["ends"]) == 2
    names = [cluster["name"] for cluster in page["clusters"]]
    assert names == ["noise", "cluster 0", "cluster 1"]
    assert [cluster["count"] for cluster in page["clusters"]] == [1, 3, 2]
    assert [names[i] for i in page["cluster"]] == ["cluster 0"] * 3 + ["cluster 1"] * 2 + ["noise"]
    assert page["selected"].tolist() == [4] and page["lines"]
    assert page["clusters"][0]["line"] is None and page["clusters"][2]["line"][3] == 255
    graph = page["graphs"][0]
    assert graph["now"] == [list(side) for side in editor._window.graphs[0]._now()]
    assert graph["now"] != graph["home"]

    editor.color_by("a")   # a column that is there already
    page, _ = read(editor.save_html(path))
    assert len(page["columns"]) == 2 and page["value"] == 0
    editor.color_by()
    page, _ = read(editor.save_html(path))
    assert page["value"] is None and page["ends"] is None


def test_numbers_are_exact_enough(open_editor, tmp_path):
    X = np.column_stack([1e9 + np.arange(6) / 8, np.arange(6) + 2 ** 25 + 1,
                         [1e300, 0, 1, 2, np.nan, np.inf]])
    page, _ = read(open_editor(X, LABELS, [[0, 1], [1, 2]]).save_html(tmp_path / "a.html"))
    for column, values in zip(page["columns"], X.T):
        assert np.array_equal(column["values"], values, equal_nan=True)


def test_dates(open_editor, tmp_path):
    pd = pytest.importorskip("pandas")
    days = pd.to_datetime(["2026-01-02 03:04:05.678", None, *["2026-02-01"] * 4], format="ISO8601")
    frame = pd.DataFrame({"day": days, "n": range(6)})
    page, _ = read(open_editor(frame, LABELS).save_html(tmp_path / "a.html"))
    column = page["columns"][0]
    assert column["date"] and column["values"][0] == days[0].timestamp() * 1000
    assert np.isnan(column["values"][1])
    low, high = page["graphs"][0]["home"][0]
    assert low < column["values"][0] < column["values"][2] < high


def test_names_cannot_break_the_page(open_editor, tmp_path):
    name = "</script><b>&\u00e9 __DATA__"
    page, text = read(open_editor(POINTS, LABELS, columns=[name, "b"], name=name)
                      .save_html(tmp_path / "a.html"))
    assert page["title"] == name == page["columns"][0]["name"]
    assert "<b>" not in text and "<title>&lt;/script&gt;" in text


def test_nothing_from_the_internet(open_editor, tmp_path):
    _, text = read(open_editor().save_html(tmp_path / "a.html"))
    assert "default-src 'none'" in text and not re.search(r"https?://", text)


def test_the_button(open_editor, tmp_path, monkeypatch):
    hands = Hands(open_editor(name="runs"))
    asked = []

    def ask(parent, title, name, kinds):
        asked.append(name)
        return str(tmp_path / "mine"), kinds   # without the ending

    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName", ask)
    hands.press("export")
    hands.pick("Web page to zoom in, for any browser (.html)")
    hands.press("export")
    hands.pick("Picture (.png or .jpg)")
    assert asked == ["runs.html", "runs.png"]
    assert (tmp_path / "mine.html").exists() and (tmp_path / "mine.png").exists()
    monkeypatch.setattr(QtWidgets.QFileDialog, "getSaveFileName",
                        lambda *_: (str(tmp_path / "mine.txt"), ""))
    hands.press("export")
    hands.pick("Web page to zoom in, for any browser (.html)")
    assert "must end in .html" in hands.status
