"""The graphs as one web page, to look at in any browser. page.html is its template."""

import base64
import html
import json
from importlib import resources

import numpy as np
from PySide6 import QtGui

from ._data import NOISE, describe, same_values
from ._marks import CROSS

COLORS = ("page", "card", "ink", "muted", "line", "grid", "on", "on ink", "faint", "hover")


def web_page(window):
    """The page, as text, with what the graphs of this window show now.

    It holds the plotted columns, the labels and the values that colour the points, and
    nothing else of the data.
    """
    data, table = window.editor._data, window.editor._data.table
    look, marks, _ = window.editor._look()
    labels, cluster, counts = np.unique(data.labels, return_inverse=True, return_counts=True)
    lines = dict(zip(window._line_labels, window._line_colors().tolist()))

    used = list(dict.fromkeys(position for view in data.views for position in view))
    columns = [_column(table.name(position), table.values(position)) for position in used]
    value = None
    if data.value is not None:
        name, values = data.value
        value = next((i for i, position in enumerate(used) if table.name(position) == name
                      and table.values(position).dtype.kind != "M"
                      and same_values(table.values(position), values)), len(columns))
        if value == len(columns):
            columns.append(_column(name, values))

    graphs = []
    for (x, y), graph in zip(data.views, window.graphs):
        # The page counts dates in milliseconds, and the window in seconds
        units = [1000 if axis.is_date else 1 for axis in graph.axes]
        home, now = ([[end * unit for end in side] for side, unit in zip(area, units)]
                     for area in (graph.home, graph._now()))
        graphs.append({"x": used.index(x), "y": used.index(y), "home": home, "now": now})

    content = {
        "title": str(data.name), "dark": window.is_dark,
        "theme": {name: window.theme[name] for name in COLORS},
        "columns": columns, "graphs": graphs, "across": window._graph_columns or 1,
        "clusters": [{"name": describe(label), "noise": label == NOISE, "count": count,
                      "color": QtGui.QColor(window.editor._color(label)).name(),
                      "line": lines.get(label)}
                     for label, count in zip(labels.tolist(), counts.tolist())],
        "cluster": _pack(_small(cluster)), "look": _pack(_small(look)),
        "marks": _pack(marks.astype(np.uint8).ravel()),
        "selected": _pack(np.flatnonzero(data.selected).astype(np.uint32)),
        "value": value, "ends": window.bar_ends() if value is not None else None,
        "lines": window.editor.lines, "cross": CROSS,
        "dot": window.graphs[0].dots.diameter, "stroke": window.graphs[0].dots.stroke}
    text = json.dumps(content, allow_nan=False, ensure_ascii=False)
    text = text.replace("<", "\\u003c")   # so that a name cannot end the script

    template = resources.files(__package__).joinpath("page.html").read_text(encoding="utf-8")
    before, after = template.split("__DATA__")
    return before.replace("__TITLE__", html.escape(str(data.name))) + text + after


def _column(name, values):
    is_date = values.dtype.kind == "M"
    if is_date:
        missing = np.isnat(values)
        values = values.astype("datetime64[us]").astype(np.int64) / 1e3
        values[missing] = np.nan
    numbers = np.asarray(values, dtype=float)
    known = numbers[np.isfinite(numbers)]
    is_whole = not is_date and bool(np.all(known == np.round(known))
                                    and np.all(np.abs(known) < 1e15))
    return {"name": str(name), "date": is_date, "whole": is_whole,
            "values": _pack(_short(numbers, known, is_whole or is_date))}


def _short(numbers, known, exact):
    """The numbers in half the space, if that makes no visible difference."""
    with np.errstate(over="ignore"):
        short, short_known = numbers.astype(np.float32), known.astype(np.float32)
    allowed = 0 if exact or not len(known) else 1e-7 * np.ptp(known)
    return short if np.all(np.abs(short_known - known) <= allowed) else numbers


def _small(numbers):
    """Whole numbers from 0, in as few bytes as they need."""
    most = numbers.max(initial=0)
    return numbers.astype(np.uint8 if most < 2 ** 8 else np.uint16 if most < 2 ** 16
                          else np.uint32)


def _pack(array):
    little = array.astype(array.dtype.newbyteorder("<"))
    return {"type": array.dtype.name, "data": base64.b64encode(little.tobytes()).decode("ascii")}
