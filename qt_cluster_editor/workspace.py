"""Keep datasets, their clusterings and your edits together in one folder.

The folder holds one subfolder per dataset, with data.npz and labels/<clustering>.npy.
numpy can read them all, and loading them never runs code from the files. Settings are in
settings.toml in the folder and in each subfolder, and in labels/<clustering>.toml. Folders made
with mpl-cluster-editor work here as well, and the other way round. A new
workspace gets a .gitignore, so that git does not pick up your data. Delete that file
if you want the workspace in your repository.
"""

import json
import os
import pathlib
import tempfile
from collections.abc import Mapping

import numpy as np

from . import _settings
from ._data import (MAX_NAME, NOISE, Table, as_labels, as_views, check_scale, clustering_name,
                    color_choices, file_name, is_minus_one, same_values)
from .editor import ClusterEditor


class Workspace:
    """A folder of datasets, each with one or more clusterings.

    Parameters
    ----------
    folder : str or Path
        Created if it does not exist. A relative path starts from the folder that
        Python runs in.
    """

    def __init__(self, folder="clusterings"):
        self.folder = pathlib.Path(folder).expanduser().resolve()
        is_new = not self.folder.exists()
        self.folder.mkdir(parents=True, exist_ok=True)
        if is_new:
            (self.folder / ".gitignore").write_text("*\n", encoding="utf-8")

    def __repr__(self):
        lines = [f"Workspace {self.folder}"]
        for name, clusterings in self.datasets.items():
            lines.append(f"  {name}: {', '.join(clusterings) or 'no clusterings'}")
        return "\n".join(lines if len(lines) > 1 else lines + ["  empty"])

    @property
    def datasets(self):
        """A dict with every dataset name and the list of its clusterings."""
        return {path.parent.name: sorted(file.stem for file in path.parent.glob("labels/*.npy"))
                for path in sorted(self.folder.glob("*/data.npz"))}

    # ------------------------------------------------------------- content

    def add(self, name, X, labels, algorithm=None, params=None, columns=None,
            replace=False, noise_label=None):
        """Store a dataset with one or more clusterings.

        `X` is a DataFrame or an array with one row per point, and `columns` gives an
        array's column names.

        `labels` is one sequence of labels, with the name of the `algorithm` and a dict
        of the `params` it ran with. They become the clustering's name, such as
        "hdbscan[min_cluster_size=15,min_samples=5]"; without an algorithm it is called
        "original". To add several at once, give a dict of name: labels instead, where
        `clustering_name` writes such names.

        `noise_label` is what the labels have for noise, such as "noise" or 0. It becomes
        -1, and the clustering's settings file notes what it was. Without it, the
        `noise_label` in the settings files counts, or else -1.

        To add clusterings to a dataset, call this again with the same X. What is
        already stored is skipped. A different X or different labels under a name that
        is taken raise an error; with replace=True such labels are replaced.
        """
        name = _check_name(name)
        if params and algorithm is None:
            raise ValueError("params needs the name of the algorithm.")
        if not isinstance(labels, Mapping):
            key = "original" if algorithm is None else clustering_name(algorithm, **(params or {}))
            labels = {key: labels}
        elif algorithm is not None:
            raise ValueError("With a dict of labels, put the algorithm and its parameters in the "
                             "names: {clustering_name(algorithm, ...): labels}.")
        if not labels:
            raise ValueError("labels is an empty dict.")
        table = Table(X, columns)   # checks the shape and the names
        clusterings, noise_labels = {}, {}
        for key, values in labels.items():
            key = _check_name(key)
            noise_labels[key] = self._usual_noise_label(name, key) if noise_label is None \
                else _settings.check("clustering", "noise_label", noise_label)
            clusterings[key] = as_labels(values, noise_labels[key])
            if len(clusterings[key]) != len(table):
                raise ValueError(f"{name!r} has {len(table)} rows but {key!r} has "
                                 f"{len(clusterings[key])} labels.")
        arrays = _pack(X, columns)

        # Check everything before writing anything
        stored = self.datasets
        is_new = name not in stored
        self._check_free(name, stored)
        if not is_new and not _same_arrays(arrays, self._read(name)):
            raise ValueError(f"The workspace already has other data called {name!r}. Choose "
                             f"another name, or call remove({name!r}) first, which also "
                             "deletes its clusterings.")
        to_write = {}
        for key, values in clusterings.items():
            if key in stored.get(name, ()):
                if np.array_equal(self.labels(name, key), values):
                    continue
                if not replace:
                    raise ValueError(f"{name!r} already has other labels called {key!r}. Choose "
                                     "another name, or pass replace=True to replace them.")
            else:
                self._check_free(key, stored.get(name, ()))
                self._check_unambiguous(name, key, stored)
            to_write[key] = values

        folder = self.folder / name
        (folder / "labels").mkdir(parents=True, exist_ok=True)
        if is_new:
            _write(folder / "data.npz", lambda file: np.savez(file, **arrays))
        for key, values in to_write.items():
            self._write_labels(name, key, values)
        for key in clusterings:
            known = self._read_settings(name, key)
            notes = {"algorithm": algorithm, "params": params or None}
            notes = {what: value for what, value in notes.items()
                     if value is not None and what not in known}
            if noise_labels[key] != known.get("noise_label", NOISE):
                notes["noise_label"] = noise_labels[key]
            if notes:
                self._write_settings(notes, name, key)

    def data(self, name):
        """A dataset as it was added: an array, or a DataFrame (needs pandas)."""
        return _unpack(self._read(name))

    def labels(self, name, clustering):
        """One clustering of a dataset, as an int array."""
        stored = self.datasets
        self._check_known(name, stored)
        if clustering not in stored[name]:
            raise ValueError(f"{name!r} has no clustering {clustering!r}. "
                             f"It has {stored[name]}.")
        labels = np.load(self._labels_path(name, clustering), allow_pickle=False)
        # Usually `add` did this. It is for a noise_label that somebody wrote in the file.
        noise = self._read_settings(name, clustering).get("noise_label", NOISE)
        if is_minus_one(noise) or isinstance(noise, str) or not (labels == noise).any():
            return labels
        if (labels == NOISE).any():
            self._report([f"{self.short_path(self._settings_path(name, clustering))}: "
                          f"noise_label = {noise} was left out, because these labels already "
                          "have -1 for noise."])
            return labels
        return np.where(labels == noise, NOISE, labels)

    def save_labels(self, name, clustering, labels):
        """Store labels under a new name, and return that name and the file's path.

        If the name is taken, a number is added, as in "merged-2".
        """
        stored = self.datasets
        self._check_known(name, stored)
        labels = as_labels(labels)
        count = len(self._table(name))
        if len(labels) != count:
            raise ValueError(f"{name!r} has {count} rows but there are {len(labels)} labels.")
        wanted = free = _check_name(clustering)
        number = 1
        while True:
            try:
                self._check_free(free, stored[name], allow_same=False)
                self._check_unambiguous(name, free, stored)
                break
            except ValueError:
                number += 1
                free = f"{wanted}-{number}"
        self._write_labels(name, free, labels)
        return free, self._labels_path(name, free)

    def remove(self, name, clustering=None):
        """Delete one clustering, or a dataset with all its clusterings, and their settings."""
        stored = self.datasets
        self._check_known(name, stored)
        if clustering is not None:
            self.labels(name, clustering)   # raises if there is none
            self._labels_path(name, clustering).unlink()
            self._settings_path(name, clustering).unlink(missing_ok=True)
            return
        for key in stored[name]:
            self._labels_path(name, key).unlink()
            self._settings_path(name, key).unlink(missing_ok=True)
        self._settings_path(name).unlink(missing_ok=True)
        folder = self.folder / name
        (folder / "data.npz").unlink()
        for path in (folder / "labels", folder):
            if not any(path.iterdir()):   # leave files that are not ours
                path.rmdir()

    # ------------------------------------------------------------ settings

    def configure(self, dataset=None, clustering=None, **settings):
        """Write settings into a settings file, and return its path.

        Without a dataset they are for the whole workspace, such as configure(table=False).
        With a dataset, or a dataset and one of its clusterings, they are for that one only,
        such as configure("spikes", color_by="angle"). None takes a setting out of the file.
        Without any settings, this makes the file if there is none, for you to edit.
        """
        level = self._check_place(dataset, clustering)
        checked = {name: None if value is None and name in _settings.KNOWN[level]
                   else _settings.check(level, name, value) for name, value in settings.items()}
        if dataset is not None:
            table = self._table(dataset)
            for name, value in checked.items():
                if value is not None:
                    _check_columns(name, value, table)
        self._write_settings(checked, dataset, clustering)
        return self._settings_path(dataset, clustering)

    def settings(self, dataset=None, clustering=None):
        """The settings in the file of the workspace, a dataset or a clustering, as a dict."""
        self._check_place(dataset, clustering)
        return self._read_settings(dataset, clustering)

    def short_path(self, path):
        """A path for messages, starting at the workspace's own folder."""
        return pathlib.Path(path).relative_to(self.folder.parent).as_posix()

    def copy_look(self, name, old, new):
        """Give a new version of a clustering the colouring in the settings of the old one."""
        look = {key: value for key, value in self._read_settings(name, old).items()
                if key in ("color_by", "cmap")}
        if look:
            self._write_settings(look, name, new)

    def forget_defaults(self, name, clustering):
        """Take out what the "Save as default" button writes. Returns whether there was any."""
        found = False
        for place, keys in (((None, None), ("table", "legend", "table_size", "legend_size",
                                            "window_size", "lines", "shown_metrics")),
                            ((name, None), ("views", "color_by", "cmap")),
                            ((name, clustering), ("color_by", "cmap"))):
            here = [key for key in keys if key in self._read_settings(*place)]
            if here:
                self._write_settings(dict.fromkeys(here), *place)
                found = True
        return found

    def _check_place(self, dataset, clustering):
        if dataset is None:
            if clustering is not None:
                raise ValueError("Name the dataset of the clustering too.")
            return "workspace"
        stored = self.datasets
        self._check_known(dataset, stored)
        if clustering is None:
            return "dataset"
        if clustering not in stored[dataset]:
            raise ValueError(f"{dataset!r} has no clustering {clustering!r}. "
                             f"It has {stored[dataset]}.")
        return "clustering"

    def _settings_path(self, dataset=None, clustering=None):
        if dataset is None:
            return self.folder / "settings.toml"
        if clustering is None:
            return self.folder / dataset / "settings.toml"
        return self.folder / dataset / "labels" / f"{clustering}.toml"

    def _read_settings(self, dataset=None, clustering=None, problems=None):
        """The settings of one file. What is wrong with it goes to `problems`, or is ignored."""
        path = self._settings_path(dataset, clustering)
        level = "workspace" if dataset is None else "dataset" if clustering is None \
            else "clustering"
        found, wrong = _settings.read(path, level)
        if problems is not None:
            problems += [f"{self.short_path(path)}: {text}" for text in wrong]
        return found

    def _write_settings(self, changes, dataset=None, clustering=None):
        level = "workspace" if dataset is None else "dataset" if clustering is None \
            else "clustering"
        title = {"workspace": "Settings of this workspace", "dataset": f"Settings of {dataset}",
                 "clustering": f"Settings of {dataset}-{clustering}"}[level]
        _settings.write(self._settings_path(dataset, clustering), level, title, changes,
                        lambda path, content: _write(path, lambda file: file.write(content)))

    def _usual_noise_label(self, name, clustering):
        """What the settings files say. The most specific one counts."""
        problems = []
        found = [self._read_settings(*place, problems=problems).get("noise_label")
                 for place in ((name, clustering), (name, None), (None, None))]
        self._report([text for text in problems if "noise_label" in text or "whole file" in text])
        return next((label for label in found if label is not None), NOISE)

    @staticmethod
    def _report(problems):
        for text in problems:
            print(f"Settings: {text}")

    # -------------------------------------------------------------- editor

    def edit(self, datasets=None, metrics=None, views=None, color_by=None,
             metric_columns=None, **options):
        """Open the editor on the workspace and return it. In a script, then call its `show`.

        What you pass here goes before the settings files of the workspace.

        Parameters
        ----------
        datasets : str or list of str, optional
            The datasets to load. All of them by default.
        metrics : dict of name: function, or a function, or a list of functions, optional
            Each is called as metric(X, labels) and returns one number.
        views, color_by, metric_columns : optional
            As in ClusterEditor. If your datasets have different columns, give a
            dict of dataset name: value. Datasets that are not in it use their settings file.
            For `color_by`, a dict whose names are not those of datasets has functions, as in
            ClusterEditor. Put it inside the other for a single dataset:
            {"runs": {"power": function}}.
        options
            Anything else that ClusterEditor takes, such as `cmap` or `gpu`.
        """
        stored = self.datasets
        if isinstance(datasets, str):
            datasets = [datasets]
        for name in datasets or ():
            self._check_known(name, stored)
        names = [name for name in (stored if datasets is None else datasets) if stored[name]]
        if not names:
            raise ValueError("There is nothing to edit yet. Add a dataset with its labels first: "
                             "ws.add(name, X, labels).")
        if (isinstance(color_by, Mapping) and color_by and not set(color_by) & set(stored)
                and all(callable(value) for value in color_by.values())):
            color_by = dict.fromkeys(stored, color_by)   # functions for all datasets
        choices = {"views": views, "color_by": color_by, "metric_columns": metric_columns}
        for option, value in choices.items():
            if isinstance(value, Mapping):
                for name in value:
                    self._check_known(name, stored)

        problems = []
        general = self._read_settings(problems=problems)
        general.pop("noise_label", None)
        shown_metrics = general.pop("shown_metrics", None)
        fixed = {"color_by": False, "cmap": "cmap" in options}   # given here, whatever files say
        options = {**general, **options}

        editor, looks = None, []
        try:
            for name in names:
                table = self._table(name)
                own = {option: value.get(name) if isinstance(value, Mapping) else value
                       for option, value in choices.items()}
                files = self._checked_settings(name, None, table, problems)
                twin = editor and next((data for data in editor._datasets.values()
                                        if data.table.equals(table)), None)
                if twin and own["views"] is None and "views" in files:
                    if as_views(files["views"], table) != twin.views:
                        problems.append(f"{self.short_path(self._settings_path(name))}: views was "
                                        f"left out, because {name} has the same data as "
                                        f"{twin.data_name} and shares its graphs.")
                    del files["views"]
                fixed["color_by"] = own["color_by"] is not None
                look = {key: files[key] for key in ("color_by", "cmap")
                        if key in files and not fixed[key]}
                for option in ("views", "metric_columns") if metrics is not None else ("views",):
                    if own[option] is None:
                        own[option] = files.get(option)
                if own["color_by"] is None and not twin:
                    own["color_by"] = look.get("color_by")
                clusterings = {key: self.labels(name, key) for key in stored[name]}
                for key in clusterings:
                    special = {setting: value for setting, value in self._checked_settings(
                                   name, key, table, problems).items()
                               if setting in fixed and not fixed[setting]}
                    if special or look:
                        looks.append((f"{name}-{key}", {**look, **special}, bool(special or twin)))
                if editor is None:
                    editor = ClusterEditor(table, clusterings, name=name,
                                           metrics=metrics, **own, **options)
                else:
                    editor.add_dataset(name, table, clusterings, **own)
            editor._store = self
            editor._start_with(looks, shown_metrics if "shown_metrics" not in options else None,
                               problems)
        except Exception as error:
            if editor is None and str(error).startswith("color_by: "):
                raise ValueError(f"Dataset {name!r}: {error}") from error
            if editor is not None:   # do not leave half of the datasets on the screen
                editor.close()
            raise
        self._report(problems)
        return editor

    def _checked_settings(self, name, clustering, table, problems):
        """The settings of a dataset or a clustering that fit its columns."""
        found = {}
        for key, value in self._read_settings(name, clustering, problems).items():
            try:
                _check_columns(key, value, table)
            except ValueError as error:
                path = self.short_path(self._settings_path(name, clustering))
                problems.append(f"{path}: {error}")
            else:
                found[key] = value
        return found

    # ------------------------------------------------------------- helpers

    def _labels_path(self, name, clustering):
        return self.folder / name / "labels" / f"{clustering}.npy"

    def _write_labels(self, name, clustering, labels):
        _write(self._labels_path(name, clustering), lambda file: np.save(file, labels))

    def _read(self, name):
        self._check_known(name, self.datasets)
        with np.load(self.folder / name / "data.npz", allow_pickle=False) as file:
            return dict(file)

    def _table(self, name):
        return _unpack_table(self._read(name))

    @staticmethod
    def _check_known(name, stored):
        if name not in stored:
            raise ValueError(f"The workspace has no dataset {name!r}. It has {list(stored)}.")

    @staticmethod
    def _check_free(name, taken, allow_same=True):
        """Names that differ only in case would be the same file on Windows."""
        for other in taken:
            if other.casefold() == name.casefold() and not (allow_same and other == name):
                raise ValueError(f"There already is {other!r}.")

    @staticmethod
    def _check_unambiguous(name, clustering, stored):
        """The window calls a clustering "dataset-clustering", so that must be unique."""
        for other, clusterings in stored.items():
            for key in clusterings:
                if other != name and f"{other}-{key}" == f"{name}-{clustering}":
                    raise ValueError(f"{name}-{clustering} would also be the name of the "
                                     f"clustering {key!r} of {other!r}. Choose another name.")


def _check_columns(setting, value, table):
    """Check a setting that depends on the columns of the dataset."""
    try:
        if setting == "views":
            as_views(value, table)
        elif setting == "color_by":
            color_choices(value, table, len(table))
        elif setting == "metric_columns":
            table.number_positions(value)
        elif setting == "cmap":
            check_scale(value)
    except ValueError as error:
        raise ValueError(f"{setting}: {error}") from None


def _check_name(name):
    name = str(name)
    if not name or name != file_name(name):
        raise ValueError(f"{name!r} cannot be used as a file name on every computer. "
                         f"Try {file_name(name) or 'another name'!r}.")
    if len(name) > MAX_NAME:
        raise ValueError(f"This name is too long for a file ({len(name)} characters, at most "
                         f"{MAX_NAME}): {name[:60]}...")
    return name


def _write(path, save):
    """Write a file in one step, so that a crash never leaves half of one."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "wb") as file:
            save(file)
        os.replace(temporary, path)
    except BaseException:
        os.unlink(temporary)
        raise


# ----------------------------------------------------------------- file format
#
# data.npz has an array "info" with JSON text. For an array, "X" is the array and info
# holds its column names. For a DataFrame, info lists the columns, and the arrays "0",
# "1", ... hold their values. Values that numpy cannot store without pickle, such as
# text, are kept as JSON.


def _pack(X, columns=None):
    """Turn an array or DataFrame into a dict of plain arrays."""
    if not (hasattr(X, "iloc") and hasattr(X, "columns")):
        X = np.asarray(X)
        if X.dtype.kind not in "biufmMU":
            raise ValueError(f"An array of type {X.dtype} cannot be stored. For columns of "
                             "different types, use a DataFrame.")
        names = None if columns is None else [_plain_name(name) for name in columns]
        return {"info": _to_json({"type": "array", "names": names}), "X": X}

    import pandas as pd
    arrays = {}
    info = {"type": "DataFrame", "names": [_plain_name(name) for name in X.columns],
            "columns": [_pack_column(X.iloc[:, i], str(i), arrays) for i in range(X.shape[1])]}
    if not (isinstance(X.index, pd.RangeIndex) and X.index.equals(pd.RangeIndex(len(X)))):
        index = X.index.to_frame(index=False)
        info["index"] = [_pack_column(index.iloc[:, i], f"index{i}", arrays)
                         for i in range(index.shape[1])]
        info["index_names"] = [_plain_name(name) for name in X.index.names]
    return {"info": _to_json(info), **arrays}


def _pack_column(column, key, arrays):
    """Add a column's values to `arrays` and return how to read them back."""
    import pandas as pd
    dtype = column.dtype
    spec = {"key": key, "dtype": str(dtype)}
    if isinstance(dtype, pd.CategoricalDtype):
        spec["kind"] = "category"
        spec["ordered"] = bool(dtype.ordered)
        spec["categories"] = _pack_column(pd.Series(dtype.categories), f"{key}categories", arrays)
        arrays[key] = column.cat.codes.to_numpy()
    elif isinstance(dtype, pd.DatetimeTZDtype):
        spec["kind"] = "time zone"
        spec["zone"] = str(dtype.tz)
        arrays[key] = column.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy()
    elif isinstance(dtype, np.dtype) and dtype.kind in "biufmM":
        spec["kind"] = "plain"
        arrays[key] = column.to_numpy()
    elif getattr(dtype, "numpy_dtype", np.dtype(object)).kind in "biuf":   # may have gaps
        spec["kind"] = "nullable"
        arrays[key] = column.to_numpy(dtype=dtype.numpy_dtype, na_value=0)
        arrays[f"{key}missing"] = column.isna().to_numpy()
    else:
        spec["kind"] = "json"
        values = column.tolist()
        if dtype != object:   # a text type: its missing value is restored by the type
            values = [None if gap else value for gap, value in zip(column.isna(), values)]
        if not all(value is None or type(value) in (str, int, float, bool) for value in values):
            raise ValueError(f"Column {column.name!r} holds values that cannot be stored. "
                             "Convert it to numbers, text or dates, or leave it out.")
        arrays[key] = _to_json(values)
    return spec


def _unpack(arrays):
    """The array or DataFrame that `_pack` was given."""
    info = _from_json(arrays["info"])
    if info["type"] == "array":
        return arrays["X"]
    try:
        import pandas as pd
    except ImportError as error:
        raise ImportError("This dataset was added as a DataFrame, so loading it needs "
                          "pandas: pip install pandas") from error

    frame = pd.concat([_unpack_column(spec, arrays) for spec in info["columns"]], axis=1)
    frame.columns = pd.Index([_tuples(name) for name in info["names"]])
    if "index" in info:
        levels = [_unpack_column(spec, arrays) for spec in info["index"]]
        names = [_tuples(name) for name in info["index_names"]]
        frame.index = (pd.Index(levels[0], name=names[0]) if len(levels) == 1
                       else pd.MultiIndex.from_arrays(levels, names=names))
    return frame


def _unpack_column(spec, arrays):
    import pandas as pd
    values = arrays[spec["key"]]
    if spec["kind"] == "category":
        categories = pd.Index(_unpack_column(spec["categories"], arrays))
        return pd.Series(pd.Categorical.from_codes(values, categories, ordered=spec["ordered"]))
    if spec["kind"] == "time zone":
        return pd.Series(values).dt.tz_localize("UTC").dt.tz_convert(spec["zone"])
    if spec["kind"] == "nullable":
        column = pd.Series(values).astype(spec["dtype"])
        column[arrays[f"{spec['key']}missing"]] = pd.NA
        return column
    if spec["kind"] == "json":
        return pd.Series(_from_json(values), dtype=object).astype(spec["dtype"])
    return pd.Series(values)


def _unpack_table(arrays):
    """The dataset for the editor. This does not need pandas."""
    info = _from_json(arrays["info"])
    if info["type"] == "array":
        columns = list(arrays["X"].T)
    else:
        columns = [_simple_column(spec, arrays) for spec in info["columns"]]
    names = info["names"]
    return Table.from_columns(columns, names and [_tuples(name) for name in names])


def _simple_column(spec, arrays):
    """A column as an array that can be plotted if it holds numbers or dates."""
    values = arrays[spec["key"]]
    if spec["kind"] == "nullable":
        missing = arrays[f"{spec['key']}missing"]
        return np.where(missing, np.nan, values) if missing.any() else values
    if spec["kind"] == "category":
        categories = _simple_column(spec["categories"], arrays)
        found = categories[values] if len(categories) else np.full(len(values), None)
        if (values < 0).any():
            gap = np.nan if categories.dtype.kind in "biuf" else None
            found = np.where(values < 0, gap, found)
        return found
    if spec["kind"] == "json":
        column = np.empty(len(_from_json(values)), dtype=object)
        column[:] = _from_json(values)
        return column
    return values


def _same_arrays(a, b):
    return a.keys() == b.keys() and all(
        a[key].dtype == b[key].dtype and a[key].shape == b[key].shape
        and same_values(a[key], b[key]) for key in a)


def _plain_name(name):
    """A column name that JSON can hold."""
    if isinstance(name, np.generic):
        name = name.item()
    if isinstance(name, tuple):
        return [_plain_name(part) for part in name]
    if name is not None and not isinstance(name, (str, int, float)):
        raise ValueError(f"The column name {name!r} cannot be stored. Use text or a number.")
    return name


def _tuples(name):
    return tuple(_tuples(part) for part in name) if isinstance(name, list) else name


def _to_json(value):
    return np.frombuffer(json.dumps(value).encode(), dtype=np.uint8)


def _from_json(array):
    return json.loads(array.tobytes().decode())
