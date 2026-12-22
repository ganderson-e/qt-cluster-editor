"""The settings files of a workspace: what may be in them, and reading and writing them.

They are TOML files with one `name = value` per setting. A mistake in one never stops the
editor: that setting is left out, and a message says which file and which setting it was.
"""

import datetime
import difflib
import json
import math
import re
import tomllib

import numpy as np

from ._data import check_noise_label, check_scale

PLACES = ("left", "right", "top", "bottom", "window")

START = """\
# {title}
# Write one setting per line, without the # in front. Text needs quotes.
# {rule}
#
{examples}
"""
RULES = {
    "workspace": "Settings of a dataset or a clustering go before these, and what your code "
                 "passes to\n# ws.edit() goes before all of them.",
    "dataset": "They go before the settings of the workspace. Settings of one clustering go "
               "before these.",
    "clustering": "They go before the settings of the dataset and the workspace."}
EXAMPLES = {
    "workspace": """\
# table = false                  # "left", "right", "top", "bottom", "window", or false to hide it
# legend = "right"               # the same places
# table_size = 500               # pixels. By default it fits the columns
# legend_size = 230
# window_size = "maximized"      # or [1360, 900]
# dark = false
# gpu = true                     # false: never draw with the graphics card
# dot_size = 6
# lines = false                  # join each cluster's points
# cmap = "viridis"
# shown_metrics = ["DBCV"]
# noise_label = "noise"          # what ws.add() takes for noise, instead of -1""",
    "dataset": """\
# views = [["speed", "force"], ["speed", "angle"]]
# color_by = "angle"             # or "cluster", or a list to limit the choice
# cmap = "viridis"
# metric_columns = ["speed", "force"]
# noise_label = "noise"          # what ws.add() takes for noise, instead of -1""",
    "clustering": """\
# color_by = "angle"             # or "cluster"
# cmap = "viridis"
# noise_label = -1               # what the labels had for noise. In the editor it is always -1"""}


# ---------------------------------------------------------------- what they may be


def _yes_or_no(value):
    if not isinstance(value, (bool, np.bool_)):
        raise ValueError(f"must be true or false, not {value!r}.")
    return bool(value)


def _place(value):
    if value not in PLACES:
        raise ValueError(f"must be one of {', '.join(map(repr, PLACES))}, not {value!r}.")
    return value


def check_table_place(value):
    """Where the table goes: a place, or False to hide it. True is the usual place."""
    if isinstance(value, (bool, np.bool_)):
        return "left" if value else False
    try:
        return _place(value)
    except ValueError as error:
        raise ValueError(f"{str(error)[:-1]}. Or false to hide it.") from None


def check_legend_place(value):
    return _place(value)


def check_size(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)) \
            or not 1 <= value < 1e5:
        raise ValueError(f"must be a number of pixels, not {value!r}.")
    return value


def _pixels(value):
    return round(check_size(value))


def check_window_size(value):
    if isinstance(value, str) and value == "maximized":
        return value
    if isinstance(value, str) or not hasattr(value, "__len__") or len(value) != 2:
        raise ValueError(f'must be "maximized" or [width, height], not {value!r}.')
    return [_pixels(side) for side in value]


def _names(value):
    value = [value] if isinstance(value, str) else value
    if not isinstance(value, (list, tuple)) or not all(isinstance(name, str) for name in value):
        raise ValueError(f"must be a list of names, not {value!r}.")
    return list(value)


def _columns(value):
    """Column names, where a list stands for a name with several levels."""
    if not isinstance(value, (list, tuple)):
        raise ValueError(f"must be a list, not {value!r}.")
    return [column_from_file(key) for key in value]


def _views(value):
    if not isinstance(value, (list, tuple)) or not all(
            isinstance(pair, (list, tuple)) and len(pair) == 2 for pair in value):
        raise ValueError(f'must be a list of column pairs, such as [["a", "b"]], not {value!r}.')
    return [_columns(pair) for pair in value]


def _color_by(value):
    items = value if isinstance(value, (list, tuple)) else [value]
    if any(callable(item) or isinstance(item, dict) for item in items):
        raise ValueError("cannot be a function in a settings file. Pass it to ws.edit instead.")
    if value is True or np.ndim(value) and hasattr(value, "dtype"):
        raise ValueError(f'must be a column, a list of columns, or "cluster", not {value!r}.')
    return _columns(value) if isinstance(value, (list, tuple)) else value


def _params(value):
    if not isinstance(value, dict):
        raise ValueError(f"must be like {{min_samples = 5}}, not {value!r}.")
    return value


def _text(value):
    if not isinstance(value, str):
        raise ValueError(f"must be text, not {value!r}.")
    return value


# Names and checks. What depends on the columns of a dataset is checked when it opens.
KNOWN = {
    "workspace": {
        "table": check_table_place, "legend": check_legend_place, "table_size": _pixels,
        "legend_size": _pixels, "window_size": check_window_size, "dark": _yes_or_no,
        "gpu": _yes_or_no, "dot_size": check_size, "lines": _yes_or_no, "cmap": check_scale,
        "shown_metrics": _names, "noise_label": check_noise_label},
    "dataset": {
        "views": _views, "color_by": _color_by, "cmap": check_scale, "metric_columns": _columns,
        "noise_label": check_noise_label},
    "clustering": {
        "algorithm": _text, "params": _params, "noise_label": check_noise_label,
        "color_by": _color_by, "cmap": check_scale},
}


def check(level, name, value):
    """Return a setting as the editor uses it, or raise a ValueError that names it."""
    known = KNOWN[level]
    if name not in known:
        elsewhere = [other for other in KNOWN if name in KNOWN[other]]
        close = difflib.get_close_matches(name, known, 1)
        if elsewhere:
            hint = f"It is a setting of {' and '.join(f'a {other}' for other in elsewhere)}."
        else:
            hint = f"Did you mean {close[0]!r}?" if close else f"There are {', '.join(known)}."
        raise ValueError(f"a {level} has no setting {name!r}. {hint}")
    try:
        return known[name](value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} {error}") from None


def column_from_file(key):
    return tuple(column_from_file(part) for part in key) if isinstance(key, list) else key


# ------------------------------------------------------------------------- files


def read(path, level):
    """The settings in a file, and a list of what is wrong with it."""
    try:
        text = path.read_bytes().decode("utf-8-sig")   # Notepad may put a mark in front
    except FileNotFoundError:
        return {}, []
    except (OSError, UnicodeDecodeError) as error:
        return {}, [f"The file could not be read ({error})."]
    try:
        found = tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        return {}, [f"The whole file was left out, because of a mistake in how it is written: "
                    f"{error}. Text needs quotes, and true and false have small letters."]
    settings, problems = {}, []
    for name, value in found.items():
        try:
            settings[name] = check(level, name, value)
        except ValueError as error:
            problems.append(str(error))
    return settings, problems


def write(path, level, title, changes, save):
    """Change some settings in a file, and keep the rest of it as it is.

    `changes` maps names to values, or to None to take a setting out. `save(path, bytes)`
    writes the file.
    """
    try:
        text = path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
        tomllib.loads(text)
    except FileNotFoundError:
        if all(value is None for value in changes.values()) and changes:
            return
        text = START.format(title=title, rule=RULES[level], examples=EXAMPLES[level]) + "\n"
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
        raise ValueError(f"The settings file {path} has a mistake, so nothing was saved in it. "
                         f"Please correct it first: {error}.") from None
    lines = text.splitlines()
    for name, value in changes.items():
        new = [] if value is None else [f"{name} = {to_toml(value)}"]
        at = _find(lines, name)
        if at is not None:
            lines[at[0]:at[1]] = new
        elif new:
            # Before any [section], where it would mean something else
            end = next((i for i, line in enumerate(lines) if line.lstrip().startswith("[")
                        and _starts_section(lines, i)), len(lines))
            lines[end:end] = new
    text = "\n".join(lines) + "\n"
    tomllib.loads(text)   # never leave a file that cannot be read
    save(path, text.encode())


def _starts_section(lines, i):
    """Whether this line is a [section], and not a part of a list over several lines."""
    try:
        tomllib.loads("\n".join(lines[:i]))
    except tomllib.TOMLDecodeError:
        return False
    return True


def _find(lines, name):
    """The first line of a setting and the line after its last one."""
    start = re.compile(rf"""\s*(?:{re.escape(name)}|"{re.escape(name)}"|'{re.escape(name)}')\s*=""")
    for i, line in enumerate(lines):
        if line.lstrip().startswith("[") and _starts_section(lines, i):
            return None
        if start.match(line):
            for end in range(i + 1, len(lines) + 1):
                try:
                    tomllib.loads("\n".join(lines[i:end]))
                except tomllib.TOMLDecodeError:
                    continue   # the value goes on
                return i, end
    return None


def to_toml(value):
    """Write a value as TOML."""
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if math.isnan(value):
            return "nan"
        if math.isinf(value):
            return "inf" if value > 0 else "-inf"
        text = repr(value)
        return text if "." in text or "e" in text else f"{text}.0"
    if isinstance(value, (datetime.date, datetime.time)):
        return value.isoformat()
    if isinstance(value, (list, tuple, np.ndarray)):
        return f"[{', '.join(to_toml(item) for item in value)}]"
    if isinstance(value, dict):
        inside = ", ".join(f"{_key(key)} = {to_toml(item)}" for key, item in value.items())
        return f"{{{inside}}}"
    if not isinstance(value, str):
        value = str(getattr(value, "__name__", value))   # functions by their name
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def _key(key):
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", str(key)) else json.dumps(str(key),
                                                                           ensure_ascii=False)
