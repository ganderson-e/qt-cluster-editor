"""The editor: look at clustered points in a window, and move them to other clusters."""

import os
import pathlib

import matplotlib
import matplotlib.colors
import numpy as np

from . import _app
from ._data import (NOISE, NOISE_COLOR, PALETTE, Dataset, as_views, clusterings,
                    color_choices, color_scales, count_points, describe, edited_name, file_name,
                    make_dataset, scale_name, same_values, scale_to_save, shorten,
                    shorten_middle)
from ._marks import CROSS, DOT, graphics_card
from ._page import web_page
from ._settings import check_legend_place, check_size, check_table_place, check_window_size
from ._style import DARK, LIGHT

FIRST_METRICS = 3   # how many metrics to show at the start


class ClusterEditor:
    """Look at clustered points in linked graphs, and move them to other clusters.

    Parameters
    ----------
    X : DataFrame or array, shape (n, d)
        The points that were clustered, one row per label.
    labels : sequence of int, length n, or dict of such sequences
        Cluster labels, with -1 for noise. Copied, never modified. Give a dict of
        name: labels to switch between several clusterings of X.
    views : list of [x, y] pairs, optional
        One graph per pair. Each entry is a column number or a column name. The default
        is a single graph with the first two columns that hold numbers or dates.
    color_by : column, or list of columns, optional
        Start with the points coloured by the value in this column. A list also limits the
        columns to choose from in the window. An array with one value per row works too.
        "cluster" means the colours of the clusters, which is the default.
        A function works too, or a dict of name: function. It gets the columns by name, or by
        number if they have none, and returns one number per row, such as
        {"power": lambda d: d["speed"] * d["force"]}.
    cmap : str, Colormap, list of colours, or dict of name: any of these
        The colour scale for `color_by`. A list runs from low to high values. A dict adds
        its scales to the list in the window and starts with the first one.
    columns : list of str, optional
        Names for all columns of X when it is an array. Without them, columns
        are known by number. A DataFrame has its own names.
    metrics : dict of name: function, or a function, or a list of functions, optional
        Each is called as metric(X, labels) and must return one number. X is a
        float array of shape (n, columns) and labels an int array of length n,
        with -1 for noise. They run in the background, at the start and after every change
        of the labels.
    metric_columns : list of columns, optional
        The columns to pass to the metrics. Give the ones you clustered on. The
        default is every numeric column of X.
    name : str
        What to call the data, in the window and in the names of saved files.
    lines : bool
        Start with each cluster's points joined by a line, in order of their x value.
    shown_metrics : list of str, optional
        The names of the metrics to show at the start. By default the first three.
    dot_size : float, optional
        The diameter of the dots in pixels. By default 6, or 5 with several graphs.
    gpu : bool
        Draw with the graphics card if there is one that can. With False, or without such a
        card, the processor draws. The window says at the bottom right which one it is.
    table : bool or str
        Where the data table is at the start: "left", "right", "top" or "bottom" of the
        graphs, or "window" for a window of its own. True is the same as "left", and False
        hides it.
    legend : str
        Where the list of clusters is at the start. It takes the same places.
    table_size, legend_size : int, optional
        How wide they are in pixels, or how high at the top or bottom. By default the table
        fits its columns.
    window_size : [width, height] or "maximized", optional
        The size of the window at the start.
    dark : bool
        Use dark colours for the window.

    Attributes
    ----------
    labels : int array
        A copy of the labels with your edits.
    original_labels : int array
        A copy of the labels as passed in.
    changed : int array
        Row numbers whose label differs from the original.
    selected : int array
        Row numbers selected at the moment.
    score : float or None
        The first metric on show, for the current labels. Reading it waits for the calculation
        and raises the metric's error if it failed.
    scores : dict
        The score by name for the metrics on show, or None for one that failed.
    shown_metrics : list of str
        The metrics on show. Set it to choose others. The rest are not calculated.
    views : list of [x, y] pairs
        The columns that the graphs show now.
    mode : "view" or "edit"
        What the window allows. It starts in "view", where nothing can change a
        label. Set it to switch. Calls from code, such as `assign`, always work.
    cmap : Colormap
        The colour scale for values. Set it to anything that the `cmap` option takes.
    lines : bool
        Whether the lines are shown. Set it to show or hide them.
    drawn_by : str or None
        The name of the graphics card that draws the points, or None for the processor.
    dataset : str
        The name of the dataset on show. The attributes above are about this one.
        A named clustering of some data is called "data-clustering".
    datasets : list of str
        The names of all datasets.
    all_labels : dict
        A copy of the labels with your edits, for every dataset by name.
    saved : dict
        A copy of the labels as they were at each `save`, by the name of the file.
    """

    def __init__(self, X, labels, views=None, color_by=None, cmap="viridis", columns=None,
                 metrics=None, metric_columns=None, name="data", lines=False,
                 shown_metrics=None, dot_size=None, gpu=True, table=True, dark=False,
                 legend="right", table_size=None, legend_size=None, window_size=None):
        layout = _check_layout(table, legend, table_size, legend_size, window_size)
        self._options = {"views": views, "color_by": color_by, "columns": columns,
                         "metrics": metrics, "metric_columns": metric_columns}
        (key, labels), *others = clusterings(name, labels)
        self._data = make_dataset(key, name, X, labels, **self._options)   # the one on show
        self._datasets = {key: self._data}
        self._saved = {}       # file name: labels
        self._store = None     # the Workspace that opened this editor, if any
        self._mode = "view"
        self._lines = bool(lines)
        self._own_scales = color_scales(cmap)
        self._common_scale = next(iter(self._own_scales))
        self._metrics_on = {}  # metric name: whether it is shown
        self._note_metrics(self._data)
        if shown_metrics is not None:
            self._metrics_on = self._choose_metrics(shown_metrics)

        _app.get_app()
        from ._window import Window
        card, note = graphics_card() if gpu else (None, "it was turned off with gpu=False")
        self._window = Window(self, DARK if dark else LIGHT, card, note, dot_size, layout)
        self._window.closed.connect(self._on_closed)
        self._window.show_graphs()
        self._window.refresh()
        self._window.say_selection()
        self._score()
        for key, labels in others:   # these share their views and colours with the first
            self._add_dataset(key, name, self._data.table, labels,
                              {"views": None, "color_by": None})
        if _app.runs_by_itself():
            self._open()

    @classmethod
    def from_datasets(cls, datasets, **options):
        """Load several datasets and switch between them in the window.

        `datasets` is a dict of name: (X, labels). X is a DataFrame or an array, and
        labels can be a dict of name: labels for several clusterings of that X. The
        options are those of ClusterEditor and apply to all datasets. For
        different options, such as other views, use `add_dataset`.
        """
        datasets = dict(datasets)
        if not datasets:
            raise ValueError("datasets is empty.")
        for name, pair in datasets.items():
            if not isinstance(pair, (tuple, list)) or len(pair) != 2:
                raise ValueError(f"Dataset {name!r} must be a pair (X, labels).")
        (name, (X, labels)), *others = datasets.items()
        self = cls(X, labels, name=name, **options)
        try:
            for name, (X, labels) in others:
                self.add_dataset(name, X, labels)
        except Exception:
            self.close()
            raise
        return self

    # -------------------------------------------------------------- the window

    def show(self):
        """Open the window.

        In a script this waits until you close the window. In Jupyter, IPython and Python's
        own console the window opens by itself, and this returns at once.
        """
        self._open()
        if not _app.runs_by_itself():
            _app.wait_for(self._window)

    def close(self):
        """Close the window, as its own close button does. The results stay available."""
        self._window.close()
        _app._open.discard(self)

    def _open(self):
        _app._open.add(self)
        self._window.appear()

    def _on_closed(self):
        _app._open.discard(self)

    def save_picture(self, path):
        """Save a picture of the graphs, without the buttons and lists, as a png or jpg file."""
        path = pathlib.Path(path)
        if not self._window.picture().save(str(path)):
            raise OSError(f"Could not write the picture {path}. Its name must end in .png or "
                          ".jpg, and its folder must exist.")
        return path

    def save_html(self, path):
        """Save the graphs as a web page, to look at in any browser or to send to others.

        It is one file that needs no internet and no installation. It shows the graphs as they
        are now, and lets you zoom, move, point at a dot for its values, and show or hide
        clusters, but not change labels. It holds the plotted columns, the labels and the values
        that colour the points, for all rows, and no other columns.
        """
        path = pathlib.Path(path)
        if path.suffix.lower() not in (".html", ".htm"):
            raise ValueError(f"The name of a web page must end in .html, not {path.name!r}.")
        path.write_text(web_page(self._window), encoding="utf-8")
        return path

    # ------------------------------------------------------------- results

    @property
    def labels(self):
        return self._data.labels.copy()

    @property
    def original_labels(self):
        return self._data.original.copy()

    @property
    def changed(self):
        return np.flatnonzero(self._data.labels != self._data.original)

    @property
    def selected(self):
        return np.flatnonzero(self._data.selected)

    @property
    def score(self):
        shown = self._shown_scorers()
        if not shown:
            return None
        score = shown[0].wait()
        self._window.update_scores()
        if isinstance(score, Exception):
            raise score
        return score

    @property
    def scores(self):
        scores = {scorer.name: scorer.wait() for scorer in self._shown_scorers()}
        self._window.update_scores()
        return {name: None if isinstance(score, Exception) else score
                for name, score in scores.items()}

    @property
    def shown_metrics(self):
        return [scorer.name for scorer in self._shown_scorers()]

    @shown_metrics.setter
    def shown_metrics(self, names):
        self._metrics_on = self._choose_metrics(names)
        self._score()
        self._window.update_buttons()

    @property
    def views(self):
        return [[self._data.table.key(x), self._data.table.key(y)] for x, y in self._data.views]

    @property
    def mode(self):
        return self._mode

    @mode.setter
    def mode(self, mode):
        if mode not in ("view", "edit"):
            raise ValueError('mode must be "view" or "edit".')
        self._mode = mode
        self._window.select_how = None
        self._window.update_legend()
        self._window.update_buttons()
        self._window.say_search()

    @property
    def lines(self):
        return self._lines

    @lines.setter
    def lines(self, on):
        if bool(on) != self._lines:
            self._lines = bool(on)
            self._window.draw_lines()
            self._window.update_buttons()

    @property
    def cmap(self):
        return self._find_scale(self._scale)

    @cmap.setter
    def cmap(self, cmap):
        scales = color_scales(cmap)
        self._own_scales = {**scales, **{name: scale for name, scale in self._own_scales.items()
                                         if name not in scales}}
        self._set_scale(next(iter(scales)))

    @property
    def drawn_by(self):
        return self._window.card

    @property
    def dataset(self):
        return self._data.name

    @property
    def datasets(self):
        return list(self._datasets)

    @property
    def all_labels(self):
        return {name: data.labels.copy() for name, data in self._datasets.items()}

    @property
    def saved(self):
        return {name: labels.copy() for name, labels in self._saved.items()}

    # ---------------------------------------------------------------- saving

    def save(self, name="", folder=None):
        """Save the edited labels of the dataset on show, and return the file's path.

        `name` is what to call your version. It follows the name of the clustering
        that you edited: saving "spikes-hdbscan[min_samples=5]" as "merged" makes
        "spikes-hdbscan[min_samples=5]-edited-merged", and without a name
        "spikes-hdbscan[min_samples=5]-edited". If the clustering has no name, that is
        "spikes-merged". If the result exists, a number is added, so an earlier save is
        never overwritten.

        In an editor opened by a Workspace, this adds a clustering to the workspace and
        shows it. The one you started from goes back to how it was. Any other editor
        writes a CSV file to `folder`, by default the current one. In a workspace editor,
        give a folder to get a CSV file as well. To choose the whole file name, give a
        path that ends in .csv; this does overwrite.

        The columns are row, original_label and edited_label. To load the labels:
        np.loadtxt(path, delimiter=",", skiprows=1, dtype=int)[:, 2]
        """
        data = self._data
        exact = isinstance(name, os.PathLike) or str(name).lower().endswith(".csv")
        to_store = self._store is not None and folder is None
        folder = "." if folder is None else folder
        if exact:
            path = pathlib.Path(folder, name)
        else:
            clustering = edited_name(data, file_name(name))
            if to_store:
                return self._save_to_store(clustering)
            stem = file_name(f"{data.data_name}-{clustering}")
            path = pathlib.Path(folder, f"{stem}.csv")
            number = 1
            while path.exists():
                number += 1
                path = pathlib.Path(folder, f"{stem}-{number}.csv")
        rows = np.column_stack([np.arange(len(data.labels)), data.original, data.labels])
        with open(path, "w" if exact else "x", encoding="utf-8") as file:
            np.savetxt(file, rows, fmt="%d", delimiter=",", comments="",
                       header="row,original_label,edited_label")
        self._saved[path.stem] = data.labels.copy()
        return path

    def _save_to_store(self, clustering):
        old = self._data
        clustering, path = self._store.save_labels(old.data_name, clustering, old.labels)
        new = Dataset(f"{old.data_name}-{clustering}", old.data_name, old.labels, old.table,
                      choices=old.choices, scorers=old.scorers)
        new.look_like(old)
        new.own_look, new.value, new.scale = old.own_look, old.value, old.scale
        if new.own_look:
            self._store.copy_look(old.data_name, self._clustering(old), clustering)
        new.undo, new.redo = old.undo, old.redo
        old.labels = old.original.copy()
        old.undo, old.redo = [], []
        old.scorers = [scorer.fresh() for scorer in old.scorers]
        self._datasets[new.name] = new
        self._saved[new.name] = new.labels.copy()
        self._data = new
        self._window.refresh()
        self._score()
        return path

    def _preview_name(self, typed):
        """What `_save_typed` will call a version, unless that name is taken."""
        name = edited_name(self._data, file_name(typed.strip().removesuffix(".csv")))
        full = f"{self._data.data_name}-{name}"
        return full if self._store is not None else f"{file_name(full)}.csv"

    def _save_typed(self, typed):
        """What the Save button does."""
        try:
            path = self.save(typed.strip().removesuffix(".csv"))
        except (OSError, ValueError) as error:
            self._window.say(f"Could not save: {shorten(str(error), 160)}")
            return
        if self._store is not None:
            self._window.say(f"Saved as {shorten_middle(self._data.name, 110)} in the workspace.")
            return
        print(f"Saved {path.resolve()}")
        folder = path.resolve().parent
        self._window.say(f"Saved as {shorten_middle(path.name, 110)} in the folder "
                         f"{shorten(folder.name or str(folder), 40)}.")

    def _keep_unsaved(self):
        """Put edits that were not saved in the workspace, so that they are not lost."""
        if self._store is None:
            return
        for data in self._datasets.values():
            if np.array_equal(data.labels, data.original) or (
                    data.kept is not None and np.array_equal(data.labels, data.kept)):
                continue
            try:
                name, _ = self._store.save_labels(
                    data.data_name, edited_name(data, "unsaved"), data.labels)
            except (OSError, ValueError) as error:
                print(f"Could not keep the unsaved edits to {data.name}: {error}")
            else:
                print(f"Kept the unsaved edits to {data.name} as {data.data_name}-{name}.")
                data.kept = data.labels.copy()

    # ------------------------------------------------- editing (also from code)

    def select(self, rows):
        """Select these row numbers (or a boolean mask), replacing the selection."""
        mask = np.zeros(len(self._data.labels), dtype=bool)
        rows = np.asarray(rows)
        mask[rows if rows.size else []] = True
        self._set_selection(mask)

    def assign(self, label):
        """Move the selected points to cluster `label` (-1 for noise)."""
        label = int(label)
        if label < NOISE:
            raise ValueError("Cluster labels must be -1 (noise) or larger.")
        self._window.clear_search()
        rows = self.selected
        if not len(rows):
            self._window.say("Select some points first.")
            return
        moving = rows[self._data.labels[rows] != label]
        if not len(moving):
            self._window.say(f"The selected points are already in {describe(label)}.")
            return
        self._data.undo.append((moving, self._data.labels[moving].copy(), label))
        self._data.redo.clear()
        self._data.labels[moving] = label
        self._data.selected[:] = False
        self._after_change(f"Moved {count_points(len(moving))} to {describe(label)}.")

    def assign_new(self):
        """Move the selected points to a new cluster."""
        self.assign(max(self._data.labels.max(), self._data.original.max(), NOISE) + 1)

    def undo(self):
        """Take back the last move and select its points again."""
        self._window.clear_search()
        if not self._data.undo:
            self._window.say("Nothing to undo.")
            return
        rows, before, label = self._data.undo.pop()
        self._data.redo.append((rows, before, label))
        self._data.labels[rows] = before
        self._data.selected[:] = False
        self._data.selected[rows] = True
        self._after_change(f"Undid the move of {count_points(len(rows))} to {describe(label)}.")

    def redo(self):
        """Repeat the last move that was undone."""
        self._window.clear_search()
        if not self._data.redo:
            self._window.say("Nothing to redo.")
            return
        rows, before, label = self._data.redo.pop()
        self._data.undo.append((rows, before, label))
        self._data.labels[rows] = label
        self._data.selected[:] = False
        self._after_change(f"Moved {count_points(len(rows))} to {describe(label)} again.")

    def _after_change(self, message):
        """The labels are different now."""
        self._window.refresh()
        self._rescore()
        self._window.say(message)

    def _set_selection(self, mask):
        self._data.selected = mask
        self._window.clear_search()
        self._window.selection_changed()
        self._window.say_selection()

    # ------------------------------------------------- looking (also from code)

    def zoom_to(self, label=None):
        """Zoom every graph to cluster `label` (-1 for noise), or show everything if None."""
        if label is None:
            for graph in self._window.graphs:
                graph.reset_zoom()
            return
        rows = self._data.labels == label
        if not rows.any():
            raise ValueError(f"There is no cluster {label}." if label != NOISE
                             else "There is no noise.")
        self._window.zoom_to_rows(rows)

    def color_by(self, column=None):
        """Colour the points by a column's value, or by cluster if None.

        It takes everything that the `color_by` option takes. A new function is added to the
        list in the window, and one that is there can be chosen by its name.
        """
        data, table = self._data, self._data.table
        columns = [table.name(i) for i in range(table.n_columns)]
        others = {choice[0]: choice for choice in data.choices if choice[0] not in columns}
        if isinstance(column, str) and column in others:
            self._color_with(others[column])
            return
        offered, choice = color_choices(column, table, len(data.labels))
        choice = _same_choice(choice, data.choices)
        for new in offered:
            if new[0] not in columns:
                new = choice if choice is not None and choice[0] == new[0] else new
                names = [other[0] for other in data.choices]
                if new[0] in names:   # a newer version of it
                    data.choices[names.index(new[0])] = new
                else:
                    data.choices.append(new)
        self._color_with(choice)

    def set_views(self, views):
        """Show these column pairs instead, one graph for each."""
        views = as_views(views, self._data.table)
        now = list(self._data.views)
        self._window._change_views(views, [now.index(v) if v in now else None for v in views])

    def add_dataset(self, name, X, labels, **options):
        """Add a dataset to switch to. Call `show_dataset` to show it.

        `labels` can be a dict of name: labels for several clusterings of X.

        The options are views, color_by, columns, metrics and metric_columns, as
        in ClusterEditor. By default they are the same as for the first dataset.
        Datasets with the same data share their views and colours.
        """
        for key, values in clusterings(name, labels):
            self._add_dataset(key, name, X, values, options)
            X = self._datasets[key].table
            # The next clusterings share these with the first
            options = {**options, "views": None, "color_by": None}

    def _add_dataset(self, name, data_name, X, labels, options):
        if name in self._datasets:
            raise ValueError(f"There already is a dataset called {name!r}.")
        unknown = set(options) - set(self._options)
        if unknown:
            raise TypeError(f"Unknown option(s): {', '.join(sorted(unknown))}.")
        chosen = {**self._options, **options}
        if hasattr(X, "columns") and "columns" not in options:
            chosen["columns"] = None   # a DataFrame has its own names
        if chosen["metrics"] is None and "metric_columns" not in options:
            chosen["metric_columns"] = None
        try:
            data = make_dataset(name, data_name, X, labels, **chosen)
        except ValueError as error:
            raise ValueError(f"Dataset {name!r}: {error}") from error

        twin = next((d for d in self._datasets.values() if d.table.equals(data.table)), None)
        if twin is not None:
            same = {"views": data.views == twin.views,
                    "color_by": dict(data.choices).keys() == dict(twin.choices).keys()}
            for option, is_same in same.items():
                if options.get(option) is not None and not is_same:
                    raise ValueError(f"Dataset {name!r} has the same data as {twin.name!r} and "
                                     f"shares its {option}, so leave out {option}.")
            data.table = twin.table   # tells show_dataset that the data is the same
            data.choices = twin.choices
            data.look_like(twin)
        self._datasets[name] = data
        self._note_metrics(data)
        self._window.update_buttons()

    def show_dataset(self, name):
        """Switch to another dataset."""
        if name not in self._datasets:
            raise ValueError(f"There is no dataset called {name!r}. "
                             f"There are {self.datasets}.")
        old, new = self._data, self._datasets[name]
        if new is old:
            return
        self._window.clear_search()
        old.zooms = self._window.zoom_states()
        for data in self._datasets.values():
            if data.table is old.table and data is not old:
                data.look_like(old)
        self._data = new
        if new.table is not old.table:
            self._window.show_graphs(new.zooms)
        self._window.refresh()
        self._score()
        if new.selected.any():
            self._window.say_selection()
        else:
            clusters = len(np.unique(new.labels[new.labels != NOISE]))
            noise = np.sum(new.labels == NOISE)
            self._window.say(f"{name}: {count_points(len(new.labels))}, {clusters} clusters, "
                             f"{noise} noise.")

    # ------------------------------------------------------- settings files

    @staticmethod
    def _clustering(data):
        """The name of a clustering in the workspace."""
        return data.name[len(data.data_name) + 1:]

    def save_as_default(self, what):
        """Save how things look now in the workspace's settings files, for the next time.

        `what` is "layout" for the arrangement of the window with the lines and the metrics on
        show, "dataset" for the graphs and the colouring of this dataset, or "clustering" for
        the colouring of this clustering only. Returns the path of the file.
        """
        if self._store is None:
            raise ValueError("Only an editor that a Workspace opened can save defaults.")
        data = self._data
        if what == "layout":
            settings = {**self._window.layout_now(), "lines": self._lines}
            if data.scorers:
                settings["shown_metrics"] = self.shown_metrics
            return self._store.configure(**settings)
        if what not in ("dataset", "clustering"):
            raise ValueError('what must be "layout", "dataset" or "clustering".')
        look = {"color_by": self._color_to_save(), "cmap": None}
        if data.value is not None:   # otherwise the colour scale is not in use
            look["cmap"] = scale_to_save(self._find_scale(self._scale), self._scale)
        if what == "clustering":
            path = self._store.configure(data.data_name, self._clustering(data), **look)
            data.own_look, data.scale = True, self._scale
            return path
        path = self._store.configure(data.data_name, views=self.views, **look)
        if data.own_look:   # or it would go before what was saved now
            self._store.configure(data.data_name, self._clustering(data), color_by=None, cmap=None)
            data.own_look = False
        data.scale = self._scale
        return path

    def _start_with(self, looks, shown_metrics, problems):
        """Take in what the settings files of the workspace say."""
        for name, look, own in looks:
            self._give_look(name, **look, own=own)
        shown = [name for name in shown_metrics or () if name in self._metrics_on]
        if shown or shown_metrics == []:   # other scripts may bring other metrics
            self.shown_metrics = shown
        self._window.refresh()
        self._window.update_buttons()
        if problems:
            more = f" ({len(problems) - 1} more in the console)" if len(problems) > 1 else ""
            self._window.say(f"Settings: {shorten(problems[0], 220)}{more}")

    def _color_to_save(self):
        """What `color_by` has to be for the colouring as it is now."""
        data, table = self._data, self._data.table
        keys = {table.name(i): table.key(i) for i in table.plottable}
        names = [choice[0] for choice in data.choices]
        start = None if data.value is None else data.value[0]
        if start is not None and start not in keys:
            raise ValueError(f"a settings file cannot hold the colouring by {start!r}, because "
                             "it is not a column of the data. Pick another colour first, and "
                             "keep passing this one as color_by.")
        by_cluster = False if "cluster" in keys.values() else "cluster"
        first = by_cluster if start is None else keys[start]
        every = [name for name, _ in color_choices(None, table, len(data.labels))[0]]
        if set(every) <= set(names):
            return first
        return [first, *(keys[name] for name in names if name != start and name in keys)]

    def _save_as_default(self, what):
        """What the button does."""
        try:
            path = self.save_as_default(what)
        except (OSError, ValueError) as error:
            self._window.say(f"Could not save: {shorten(str(error), 200)}")
        else:
            self._window.say(f"Saved in {self._store.short_path(path)}, for the next time that "
                             "you open the editor.")

    def _forget_defaults(self):
        """Take out of the settings files what `save_as_default` puts there."""
        data = self._data
        try:
            changed = self._store.forget_defaults(data.data_name, self._clustering(data))
        except (OSError, ValueError) as error:
            self._window.say(f"Could not remove them: {shorten(str(error), 200)}")
            return
        self._window.say("Removed the defaults for the layout, this dataset and this clustering. "
                         "This window stays as it is." if changed else
                         "There are no saved defaults for the layout, this dataset or this "
                         "clustering.")

    def _next_dataset(self, step):
        names = self.datasets
        if len(names) == 1:
            self._window.say("There is only one dataset.")
        else:
            self.show_dataset(names[(names.index(self._data.name) + step) % len(names)])

    # --------------------------------------------------------------- metrics

    def _note_metrics(self, data):
        """Show a dataset's metrics if there are few, or else only the first ones."""
        shown = 0
        for scorer in data.scorers:
            shown += self._metrics_on.setdefault(scorer.name, shown < FIRST_METRICS)

    def _choose_metrics(self, names):
        names = [names] if isinstance(names, str) else list(names)
        unknown = [name for name in names if name not in self._metrics_on]
        if unknown:
            raise ValueError(f"There is no metric called {unknown[0]!r}. "
                             f"There are {list(self._metrics_on)}.")
        return {name: name in names for name in self._metrics_on}

    def _shown_scorers(self):
        return [scorer for scorer in self._data.scorers if self._metrics_on[scorer.name]]

    def _rescore(self):
        """The labels changed: all scores are out of date."""
        for scorer in self._data.scorers:
            if self._metrics_on[scorer.name]:
                scorer.submit(self._data.labels.copy(), self._data.original.copy())
            else:
                scorer.forget()
        self._window.update_scores()

    def _score(self):
        """Calculate the scores on show that are missing."""
        for scorer in self._shown_scorers():
            if scorer.is_missing:
                scorer.submit(self._data.labels.copy(), self._data.original.copy())
        self._window.update_scores()

    def _check_scores(self):
        """Called by a timer while the metrics run in their threads."""
        collected = [scorer.collect() for scorer in self._data.scorers]
        if any(collected) or not any(scorer.busy for scorer in self._data.scorers):
            self._window.update_scores()

    # --------------------------------------------------------------- colours

    def _color(self, label):
        """A cluster's own colour, whatever the points are coloured by."""
        return NOISE_COLOR if label == NOISE else PALETTE[int(label) % len(PALETTE)]

    def _next_color(self, step):
        if not self._data.choices:
            self._window.say("There are no columns to colour by.")
            return
        options = [None] + self._data.choices
        now = next((i for i, option in enumerate(options) if option is self._data.value), 0)
        self._color_with(options[(now + step) % len(options)])

    @property
    def _scale(self):
        """The name of the colour scale in use."""
        return self._data.scale or self._common_scale

    @_scale.setter
    def _scale(self, name):
        if self._data.scale is None:
            self._common_scale = name
        else:
            self._data.scale = name

    def _add_scale(self, given):
        """Take in a `cmap` from a settings file, and return the name it has here."""
        if isinstance(given, str):
            return given
        names = []
        for name, scale in color_scales(given).items():
            free, number = name, 1
            while free in self._own_scales and self._own_scales[free] != scale:
                number += 1
                free = f"{name} {number}"
            self._own_scales[free] = scale
            names.append(free)
        return names[0]

    def _give_look(self, name, color_by=None, cmap=None, own=False):
        """Set the colouring that a dataset starts with, from a settings file.

        With `own`, it does not share it with the other clusterings of the same data.
        """
        data = self._datasets[name]
        if color_by is not None:
            _, choice = color_choices(color_by, data.table, len(data.labels))
            data.value = _same_choice(choice, data.choices)
        if cmap is not None:
            data.scale = self._add_scale(cmap)
        data.own_look = own

    def _color_with(self, choice):
        self._data.value = choice
        self._after_look("Coloured by cluster." if choice is None else f"Coloured by {choice[0]}.")

    def _set_scale(self, name):
        self._scale = name
        self._after_look(f"Colour scale: {scale_name(name)}.")

    def _after_look(self, message):
        self._window.draw_points()
        self._window.color_lines()
        self._window._draw_bar()
        self._window.update_buttons()
        self._window.say(message)

    def _find_scale(self, name):
        """The colormap with this name, where "_r" at the end means reversed."""
        if name in self._own_scales:
            return self._own_scales[name]
        if name.endswith("_r") and name[:-2] in self._own_scales:
            return self._own_scales[name[:-2]].reversed()
        return matplotlib.colormaps[name]

    def _scale_names(self, first):
        """The caller's colour scales, these common ones, and all others of matplotlib."""
        others = sorted((name for name in matplotlib.colormaps if not name.endswith("_r")),
                        key=str.lower)
        return list(dict.fromkeys([*self._own_scales, *first, *others]))

    def _scale_colors(self, name):
        """A colour scale as 256 rows of red, green and blue."""
        colors = self._find_scale(name)(np.linspace(0, 1, 256))[:, :3]
        return np.round(255 * colors).astype(np.uint8)

    def _value_scale(self):
        """The values at both ends of the colour scale, and its 256 colours."""
        values = self._data.value[1][np.isfinite(self._data.value[1])]
        low, high = 0.0, 1.0
        if len(values):
            # One extreme outlier would otherwise give all other points one colour.
            low, high = np.percentile(values, [1, 99])
            if not low < high:
                low, high = values.min(), values.max()
        return low, high, self._scale_colors(self._scale)

    def _look(self):
        """How to draw each point: its row in a palette, the palette, and the drawing order."""
        data = self._data
        is_noise = data.labels == NOISE
        grey = [round(255 * c) for c in matplotlib.colors.to_rgb(NOISE_COLOR)]
        if data.value is None:
            colors = [[round(255 * c) for c in matplotlib.colors.to_rgb(color)]
                      for color in PALETTE]
            palette = [[*color, DOT] for color in colors] + [[*grey, CROSS]]
            look = np.where(is_noise, len(PALETTE), data.labels % len(PALETTE))
        else:
            low, high, colors = self._value_scale()
            colors = np.vstack([colors, [grey]])   # the last one is for missing values
            values = data.value[1]
            known = np.isfinite(values)
            share = (np.where(known, values, low) - low) / ((high - low) or 1)
            look = np.where(known, np.clip(np.round(255 * share), 0, 255), 256).astype(int)
            look += 257 * is_noise
            palette = [[*color, shape] for shape in (DOT, CROSS) for color in colors.tolist()]
        order = np.argsort(~is_noise, kind="stable")   # noise goes behind the clusters
        return look, np.array(palette, dtype=np.uint8), order


def _same_choice(choice, choices):
    """The entry of the Colour button for this (name, values) pair, if it has one."""
    if choice is None:
        return None
    return next((other for other in choices if other[0] == choice[0]
                 and same_values(other[1], choice[1])), choice)


def _check_layout(table, legend, table_size, legend_size, window_size):
    """The options about the parts of the window, checked."""
    checks = {"table": (check_table_place, table), "legend": (check_legend_place, legend),
              "table_size": (check_size, table_size), "legend_size": (check_size, legend_size),
              "window_size": (check_window_size, window_size)}
    layout = {}
    for name, (check, value) in checks.items():
        try:
            layout[name] = None if value is None else check(value)
        except ValueError as error:
            raise ValueError(f"{name} {error}") from None
    return layout
