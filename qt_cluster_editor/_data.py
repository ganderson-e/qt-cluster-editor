"""The data, labels, metrics and names behind the window. Nothing here draws."""

import re
import threading
from collections.abc import Mapping

import matplotlib
import matplotlib.colors
import numpy as np

NOISE = -1
MAX_GRAPHS = 12
MAX_NAME = 150       # characters in the name of a clustering, which is also a file name

# Clusters take these colours in order, and start again after the last one. All are drawn
# as dots, and noise as an "x". The later colours are those furthest from the earlier ones,
# also for colour-blind readers.
PALETTE = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17",
           "#6a4ce2", "#ec4647", "#9c0c6c", "#9cc0fc", "#6c5424", "#c048b4",
           "#54e484", "#c084fc", "#485490", "#a8546c", "#e4b4c0", "#8400b4",
           "#007890", "#c09c6c", "#d83cfc", "#60a8cc", "#3000fc", "#30d8d8"]
NOISE_COLOR = "#8c8c8c"


class Dataset:
    """One set of points with its labels, and everything the user does to it."""

    def __init__(self, name, data_name, labels, table=None, views=None, choices=(),
                 start=None, scorers=()):
        self.name = name
        self.data_name = data_name   # shorter than `name` if the clustering has a name too
        self.labels = labels
        self.original = labels.copy()
        self.selected = np.zeros(len(labels), dtype=bool)
        self.undo, self.redo = [], []   # (rows, their labels before, the new label)
        self.scorers = list(scorers)
        self.table = table       # shared by datasets with the same data
        self.views = views       # pairs of column positions
        self.choices = list(choices)   # (name, values) pairs that c steps through
        self.value = start       # the one that colours the points, or None for the clusters
        self.scale = None        # the name of its own colour scale, or None for the editor's
        self.own_look = False    # it does not share its colouring with others of the same data
        self.zooms = None        # of each graph, kept while not on show
        self.kept = None         # the unsaved labels that went into the workspace on closing

    def look_like(self, other):
        """Copy the views, zoom, colouring and selection of a dataset with the same data."""
        self.views, self.zooms, self.choices = other.views, other.zooms, other.choices
        if not (self.own_look or other.own_look):
            self.value, self.scale = other.value, other.scale
        self.selected = other.selected.copy()


def clusterings(name, labels):
    """The (dataset name, labels) pairs for data with one or several clusterings."""
    if not isinstance(labels, Mapping):
        return [(name, labels)]
    if not labels:
        raise ValueError("labels is an empty dict.")
    return [(f"{name}-{clustering}", values) for clustering, values in labels.items()]


def named_metrics(given):
    """The metrics as a dict of name: function."""
    if given is None:
        return {}
    if isinstance(given, Mapping):
        metrics = {str(name): function for name, function in given.items()}
    else:
        functions = given if isinstance(given, (list, tuple)) else [given]
        metrics = {}
        for function in functions:
            name = function_name(function, "score")
            if name in metrics:
                raise ValueError(f"Two metrics are called {name!r}. "
                                 "Give a dict of name: function instead.")
            metrics[name] = function
    for name, function in metrics.items():
        if not callable(function):
            raise TypeError(f"The metric {name!r} must be a function of (X, labels), "
                            f"got {type(function).__name__}.")
    return metrics


def function_name(function, nameless):
    """The name of a function, or `nameless` for a lambda."""
    inner = getattr(function, "func", function)   # look inside functools.partial
    name = getattr(inner, "__name__", type(inner).__name__)
    return nameless if name == "<lambda>" else name


def clustering_name(algorithm, /, **params):
    """Name a clustering after its algorithm and parameters.

    clustering_name("hdbscan", min_samples=5, min_cluster_size=15) gives
    "hdbscan[min_cluster_size=15,min_samples=5]". The parameters are sorted, so their
    order does not matter. Characters that file names cannot have become "_".
    """
    def text(value):
        if isinstance(value, (float, np.floating)):
            return f"{value:.10g}"   # 0.15 rather than 0.15000000000000002
        return str(getattr(value, "__name__", value))   # functions by their name

    inside = ",".join(f"{key}={text(value)}" for key, value in sorted(params.items()))
    name = file_name(f"{algorithm}[{inside}]" if params else algorithm)
    if len(name) > MAX_NAME:
        raise ValueError(f"The name of this clustering is too long for a file ({len(name)} "
                         f"characters, at most {MAX_NAME}). Give only the parameters that you "
                         f"changed: {shorten(name, 80)}")
    return name


def edited_name(data, label=""):
    """What to call an edited version, such as "hdbscan[min_samples=5]-edited-merged"."""
    label = "" if label.strip() == "edited" else label
    if data.name == data.data_name:
        return label or "edited"
    source = str(data.name)[len(f"{data.data_name}-"):]
    source = re.sub(r"-edited(-.*)?$", "", source)   # an edit of an edit: the same source
    return f"{source}-edited" + (f"-{label}" if label else "")


def file_name(name):
    """Replace what cannot be in a file name on Windows, macOS or Linux."""
    name = "".join("_" if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in str(name))
    name = name.strip(" .")
    if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", name, re.IGNORECASE):
        name = f"_{name}"   # reserved by Windows
    return name


def make_dataset(name, data_name, X, labels, views, color_by, columns, metrics, metric_columns):
    """Check what the caller passed in and build a Dataset."""
    labels = as_labels(labels)
    table = X if isinstance(X, Table) else Table(X, columns)
    if len(table) != len(labels):
        raise ValueError(f"X has {len(table)} rows but there are {len(labels)} labels.")
    if views is None:
        if not table.plottable:
            raise ValueError("X has no columns with numbers or dates to show.")
        views = [(table.plottable * 2)[:2]]   # the first two
    else:
        views = as_views(views, table)
    choices, start = color_choices(color_by, table, len(labels))
    metrics = named_metrics(metrics)
    if metrics:
        positions = table.number_positions(metric_columns)
    elif metric_columns is not None:
        raise ValueError("metric_columns needs metrics.")
    scorers = [Scorer(key, function, lambda: table.numbers(positions))
               for key, function in metrics.items()]
    return Dataset(name, data_name, labels, table, views, choices, start, scorers)


class Table:
    """Column access that is the same for DataFrames and arrays."""

    def __init__(self, X, names=None):
        is_frame = hasattr(X, "iloc") and hasattr(X, "columns")
        data = X if is_frame else np.asarray(X)
        if data.ndim != 2 or data.shape[1] < 2:
            raise ValueError("X must be a table with at least two columns, "
                             f"got shape {data.shape}.")
        self._length, self.n_columns = data.shape
        if is_frame:
            if names is not None:
                raise ValueError("columns is only for arrays: a DataFrame has its own names.")
            names = list(data.columns)
            self._columns = [data.iloc[:, i].to_numpy() for i in range(self.n_columns)]
        else:
            self._columns = list(data.T)
        self._names = None if names is None else list(names)
        if self._names is not None and len(self._names) != self.n_columns:
            raise ValueError(f"columns has {len(self._names)} names but X has "
                             f"{self.n_columns} columns.")
        self._find_plottable()

    @classmethod
    def from_columns(cls, columns, names):
        """Build it from one array per column, and their names or None."""
        self = cls.__new__(cls)
        self._columns, self._names = list(columns), names
        self._length, self.n_columns = len(self._columns[0]), len(self._columns)
        self._find_plottable()
        return self

    def _find_plottable(self):
        """The columns to offer in the window: numbers and dates."""
        self.plottable = [i for i, values in enumerate(self._columns)
                          if values.dtype.kind in "biufM"]

    def __len__(self):
        return self._length

    def equals(self, other):
        """Whether both hold the same values under the same names."""
        return (self._length == other._length and self._names == other._names
                and len(self._columns) == len(other._columns)
                and all(a is b or a.dtype == b.dtype and same_values(a, b)
                        for a, b in zip(self._columns, other._columns)))

    def position(self, key):
        """Find a column by its name, or else by its number."""
        names = self._names or []
        if names.count(key) > 1:
            raise ValueError(f"X has more than one column named {key!r}.")
        if key in names:
            return names.index(key)
        count = self.n_columns
        if not isinstance(key, (int, np.integer)) or not -count <= key < count:
            known = f"Its columns are {names}." if names else f"It has {count} columns."
            raise ValueError(f"X has no column {key!r}. {known}")
        return int(key) % count

    def number_positions(self, keys=None):
        """Check the columns to score. By default all numeric ones."""
        if keys is None:
            positions = [i for i in self.plottable if self._columns[i].dtype.kind != "M"]
        else:
            positions = [self.position(key) for key in keys]
        for i in positions:
            if self._columns[i].dtype.kind not in "biuf":
                raise ValueError(f"The metric needs numbers, but {self.name(i)!r} has none.")
        if not positions:
            raise ValueError("There are no numeric columns to score.")
        return positions

    def numbers(self, positions):
        """These columns as one new float array."""
        return np.column_stack([self._columns[i] for i in positions]).astype(float)

    def values(self, position):
        return self._columns[position]

    def key(self, position):
        """What the caller calls this column."""
        return position if self._names is None else self._names[position]

    def name(self, position):
        """Its name on the figure."""
        return f"column {position}" if self._names is None else str(self._names[position])


class Columns(Mapping):
    """What a colour function gets: d["speed"] is a copy of that column, as an array."""

    def __init__(self, table):
        self._table = table

    def __getitem__(self, key):
        try:
            values = self._table.values(self._table.position(key))
        except ValueError as error:
            raise KeyError(str(error)) from None
        # Small whole numbers would silently start again at 0 when multiplied
        return values.astype(float) if values.dtype.kind in "iuf" else values.copy()

    def __iter__(self):
        return (self._table.key(i) for i in range(self._table.n_columns))

    def __len__(self):
        return self._table.n_columns


class Scorer:
    """Runs a metric in a background thread, always for the newest labels."""

    def __init__(self, name, metric, get_data):
        self.name = name
        self._metric = metric
        self._get_data = get_data   # returns a new array for the metric
        self._thread = None
        self._waiting = None    # labels to score once the thread is free
        self._first = None      # the original labels, if they must be scored before that
        self._is_outdated = False   # whether the running calculation is for older labels
        self._result = None
        # Each a float, the exception that the metric raised, or None if not known yet
        self.start = self.previous = self.current = None

    def fresh(self):
        """The same metric without any results."""
        return Scorer(self.name, self._metric, self._get_data)

    @property
    def busy(self):
        return self._thread is not None

    def wait(self):
        """The score of the newest labels, or the exception that the metric raised."""
        while self.busy:
            self.collect(wait=True)
        return self.current

    @property
    def is_missing(self):
        """Whether the score is unknown and nothing will bring it."""
        return (self.current is None and self._waiting is None
                and (self._thread is None or self._is_outdated))

    def message(self):
        """What the window says about this metric: its score, and a note on earlier ones."""
        if self.busy:
            value = "calculating\u2026"
        elif self.current is None:
            value = ""
        elif isinstance(self.current, Exception):
            reason = " ".join(f"{type(self.current).__name__}: {self.current}".split())
            value = f"failed: {shorten(reason, 80)}"
        else:
            value = f"{self.current:.4f}"
        notes = [f"{when}: {score:.4f}"
                 for when, score in (("before", self.previous), ("at the start", self.start))
                 if isinstance(score, float) and score != self.current]
        return value, "     ".join(notes)

    def submit(self, labels, original):
        """Score these labels, and first the original ones if that never happened."""
        if self.start is None and self._thread is None and not np.array_equal(labels, original):
            self._first = original
        self._waiting = labels
        self._begin()

    def forget(self):
        """The labels changed, but nobody is looking at the score."""
        self.previous = self.current = self._waiting = None
        self._is_outdated = True

    def _begin(self):
        if self._thread is not None:
            return
        if self._first is not None:
            labels, self._first, self._is_outdated = self._first, None, True
        elif self._waiting is not None:
            labels, self._waiting, self._is_outdated = self._waiting, None, False
        else:
            return
        self._thread = threading.Thread(target=self._run, args=(labels,), daemon=True)
        self._thread.start()

    def _run(self, labels):
        try:
            self._result = float(self._metric(self._get_data(), labels))
        except Exception as error:   # show it in the window and keep editing
            self._result = error

    def collect(self, wait=False):
        """Take over a finished result. Returns whether there was one."""
        if self._thread is None:
            return False
        if wait:
            self._thread.join()
        if self._thread.is_alive():
            return False
        self._thread = None
        if self.start is None:
            self.start = self._result
        if self._waiting is None and not self._is_outdated:
            self.previous, self.current = self.current, self._result
        self._begin()
        return True


def as_views(views, table):
    """Check the column pairs and turn them into pairs of column positions."""
    views = list(views)
    if not views or any(isinstance(v, str) or not hasattr(v, "__len__") or len(v) != 2
                        for v in views):
        raise ValueError("views must be a list of column pairs, such as [[0, 1], [0, 2]].")
    pairs = [(table.position(x), table.position(y)) for x, y in views]
    for position in {position for pair in pairs for position in pair}:
        if position not in table.plottable:
            raise ValueError(f"{table.name(position)!r} cannot be on an axis, because it does not "
                             "hold numbers or dates.")
    if len(pairs) > MAX_GRAPHS:
        raise ValueError(f"There can be at most {MAX_GRAPHS} graphs, got {len(pairs)}.")
    return pairs


def grid_for(count, width, height, now=None):
    """The (rows, columns) that make `count` graphs largest in a space of this size.

    `now` is the number of columns on show. It stays unless another one is clearly better.
    """
    def room(columns):
        rows = -(-count // columns)
        return min(width / columns, 1.3 * height / rows)   # a graph may be wider than high

    best = max(range(1, count + 1), key=room)
    if now is not None and now <= count and room(best) < 1.1 * room(now):
        best = now
    return -(-count // best), best


def color_scales(given):
    """The caller's colour scales as a dict of name: Colormap."""
    if isinstance(given, Mapping):
        if not given:
            raise ValueError("cmap is an empty dict.")
        return {str(name): color_scale(scale, str(name)) for name, scale in given.items()}
    if isinstance(given, str):
        return {given: matplotlib.colormaps.get_cmap(given)}
    scale = color_scale(given, "my colours")
    return {scale.name: scale}


def color_scale(given, name):
    if isinstance(given, (list, tuple, np.ndarray)):
        if len(given) < 2:
            raise ValueError("A colour scale needs at least two colours.")
        scale = matplotlib.colors.LinearSegmentedColormap.from_list(name, list(given))
        scale.given_colors = [matplotlib.colors.to_hex(color, keep_alpha=False)
                              for color in given]   # for the settings files
        return scale
    return matplotlib.colormaps.get_cmap(given)


def check_scale(given):
    """Check a `cmap` from a settings file."""
    if isinstance(given, str) and given not in matplotlib.colormaps:
        raise ValueError(f"{given!r} is not a colour scale of matplotlib. The list of the Scale "
                         "button has them all.")
    if not isinstance(given, (str, list, tuple, dict)):
        raise ValueError(f"must be the name of a colour scale or a list of colours, not {given!r}.")
    color_scales(given)
    return given


def scale_to_save(scale, name):
    """What a settings file says for a colour scale, so that it comes back the same."""
    if name in matplotlib.colormaps:
        return name
    colors = getattr(scale, "given_colors", None)
    if colors is None:
        colors = [matplotlib.colors.to_hex(color) for color in scale(np.linspace(0, 1, 33))]
    return colors


def scale_name(name):
    return f"{name[:-2]} reversed" if name.endswith("_r") else name


def color_choices(color_by, table, count):
    """The (name, values) pairs to step through, and the one to start with or None.

    One column or function starts there, and still offers every numeric column. So does a
    dict of name: function, with its first one. A list offers only what is in it. "cluster"
    or False stands for the colours of the clusters.
    """
    every = [(table.name(i), table.values(i).astype(float)) for i in table.plottable
             if table.values(i).dtype.kind != "M"]
    if color_by is None or means_cluster(color_by, table):
        return every, None
    if callable(color_by) or isinstance(color_by, Mapping):
        made = function_choices([color_by], table)
        return [*made, *every], made[0]
    if not isinstance(color_by, (list, tuple)):
        start = color_choice(color_by, table, count)
        same = [i for i, (name, values) in enumerate(every)
                if name == start[0] and same_values(values, start[1])]
        if same:
            return every, every[same[0]]
        return [start, *every], start
    if not len(color_by):
        raise ValueError("color_by is an empty list.")
    functions = [key for key in color_by if callable(key) or isinstance(key, Mapping)]
    made = iter(function_choices(functions, table))
    chosen = []
    for key in color_by:
        if isinstance(key, Mapping):
            chosen += [next(made) for _ in key]
        elif callable(key):
            chosen.append(next(made))
        elif not means_cluster(key, table):
            chosen.append(color_choice(key, table, count))
    return chosen, None if means_cluster(color_by[0], table) else chosen[0]


def function_choices(given, table):
    """The (name, values) pairs of colour functions, and of dicts of name: function."""
    named = []
    for item in given:
        if isinstance(item, Mapping):
            if not item:
                raise ValueError("color_by has an empty dict.")
            named += [(str(name), function) for name, function in item.items()]
        else:
            named.append((function_name(item, "value"), item))
    columns = [table.name(i) for i in range(table.n_columns)]
    names = [name for name, _ in named]
    for name, function in named:
        if not callable(function):
            raise ValueError(f"color_by: {name!r} must be a function of the columns, "
                             f"got {type(function).__name__}.")
        problem = "Two functions are" if names.count(name) > 1 else \
            "There already is a column" if name in columns else \
            "The colouring by cluster is already" if name == "cluster" else None
        if problem:
            raise ValueError(f"color_by: {problem} called {name!r}. Give the function another "
                             "name with a dict of name: function.")
    return [(name, function_values(name, function, table)) for name, function in named]


def function_values(name, function, table):
    """Call a colour function and check that it returned one number for each row."""
    try:
        values = function(Columns(table))
    except Exception as error:
        reason = error.args[0] if isinstance(error, KeyError) and error.args else error
        hint = ""
        if "truth value of an array" in str(error) or "converted to Python scalar" in str(error):
            hint = (" It gets whole columns and not one row at a time, so use np.where instead "
                    "of if, np.maximum instead of max, and np.sin instead of math.sin.")
        raise ValueError(f"color_by: the function {name!r} failed with "
                         f"{type(error).__name__}: {reason}{hint}") from error
    returned = type(values).__name__
    try:
        values = np.asarray(values)
    except ValueError:   # lists of different lengths
        values = np.empty(0)
    if values.shape != (len(table),):
        got = "nothing" if returned == "NoneType" else \
            f"a single {returned}" if values.shape == () else \
            f"{len(values)} values" if values.ndim == 1 and len(values) else \
            f"a {returned} of shape {values.shape}"
        raise ValueError(f"color_by: the function {name!r} must return one value for each of the "
                         f"{len(table)} rows, but it returned {got}.")
    try:
        if values.dtype.kind not in "biufO":
            raise TypeError
        return values.astype(float)
    except (TypeError, ValueError):
        raise ValueError(f"color_by: the function {name!r} must return numbers, but it returned "
                         f"values of type {values.dtype}.") from None


def means_cluster(key, table):
    """Whether this entry of color_by means the clusters, and not a column of that name."""
    if isinstance(key, str) and key == "cluster":
        return "cluster" not in [table.key(i) for i in range(table.n_columns)]
    return key is False


def color_choice(key, table, count):
    """Turn a column, or an array with one value per row, into (name, values)."""
    if np.ndim(key) == 1 and not isinstance(key, str):
        name, values = str(getattr(key, "name", None) or "value"), np.asarray(key)
        if len(values) != count:
            raise ValueError(f"color_by has {len(values)} values but there are {count} labels.")
    elif table is None:
        raise ValueError("color_by must be an array with one value per point here.")
    else:
        position = table.position(key)
        name, values = table.name(position), table.values(position)
    if np.asarray(values).dtype.kind not in "biuf":
        raise ValueError(f"Cannot colour by {name!r}: its values are not numbers.")
    return name, np.asarray(values, dtype=float)


def same_values(a, b):
    """Whether two columns are equal, where NaN counts as equal to NaN."""
    if a.dtype.kind != "O":
        return bool(np.all((a == b) | ((a != a) & (b != b))))
    try:
        return all(x is y or x == y or (x != x and y != y) for x, y in zip(a, b))
    except (TypeError, ValueError):   # values that cannot be compared, such as pandas.NA
        return False


def shorten(name, length=16):
    return name if len(name) <= length else name[:length - 1] + "\u2026"


def shorten_middle(name, length):
    """Shorten a name but keep both ends, because the end says if it was edited."""
    if len(name) <= length:
        return name
    end = (length - 1) // 2
    return name[:length - 1 - end] + "\u2026" + name[len(name) - end:]


def as_labels(labels, noise_label=NOISE):
    """The labels as whole numbers with -1 for noise, whatever they had for it."""
    labels = np.asarray(labels) if hasattr(labels, "dtype") or hasattr(labels, "ndim") \
        else _mixed_array(labels)
    if labels.ndim != 1 or not len(labels):
        raise ValueError("labels must be a one-dimensional, non-empty sequence.")
    is_noise = np.zeros(len(labels), dtype=bool)
    if not is_minus_one(noise_label):
        is_noise = _equals_label(labels, noise_label)
    others = labels[~is_noise]
    if others.dtype.kind in "OSUT":   # numbers beside a text noise label can be text as well
        others = _numbers(others)
    try:
        whole = others.astype(np.int64)
        valid = others.dtype.kind in "biuf" and np.array_equal(whole, others)
    except (TypeError, ValueError):
        valid = False
    if not valid or len(whole) and whole.min() < NOISE:
        what = "with -1 for noise" if is_minus_one(noise_label) \
            else f"apart from the noise label {noise_label!r}"
        texts = {label for label in others.tolist() if isinstance(label, str)
                 and _number_or_none(label) is None}
        hint = f" If {min(texts)!r} means noise, add them to a workspace with " \
               f"noise_label={min(texts)!r}." if len(texts) == 1 else ""
        raise ValueError(f"labels must be whole numbers, {what}.{hint}")
    if is_noise.any() and (whole == NOISE).any():
        raise ValueError(f"labels have both {noise_label!r}, which you gave as the noise label, "
                         "and -1, which means noise in the editor.")
    result = np.full(len(labels), NOISE, dtype=np.int64)
    result[~is_noise] = whole
    return result


def _mixed_array(labels):
    """An array of a sequence, where numbers beside text stay numbers."""
    labels = list(labels)
    if any(isinstance(label, str) for label in labels):
        array = np.empty(len(labels), dtype=object)
        array[:] = labels
        return array
    return np.asarray(labels)


def _numbers(labels):
    """Turn text such as "3" into numbers. The result is not numeric if that fails."""
    try:
        return np.array([float(label) for label in labels.tolist()], dtype=float)
    except (TypeError, ValueError):
        return labels


def _equals_label(labels, noise_label):
    if isinstance(noise_label, float) and noise_label != noise_label:   # NaN
        return np.array([_is_gap(label) for label in labels.tolist()], dtype=bool)
    if isinstance(noise_label, str):
        return np.array([label == noise_label for label in labels.tolist()], dtype=bool)
    if labels.dtype.kind in "OSUT":
        values = [_number_or_none(label) for label in labels.tolist()]
        return np.array([value == noise_label for value in values], dtype=bool)
    return labels == noise_label


def _is_gap(label):
    try:
        return bool(label is None or label != label)
    except TypeError:   # pandas.NA
        return True


def _number_or_none(label):
    try:
        return float(label)
    except (TypeError, ValueError):
        return None


def is_minus_one(noise_label):
    return not isinstance(noise_label, str) and noise_label == NOISE


def check_noise_label(value):
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"must be a number or text, not {value!r}.")
    return value


def describe(label):
    return "noise" if label == NOISE else f"cluster {label}"


def count_points(count):
    return f"{count} point" if count == 1 else f"{count} points"
