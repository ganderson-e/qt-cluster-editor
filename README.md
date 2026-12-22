# qt-cluster-editor

Look at clustered data in a desktop window, compare clusterings, and edit their labels by hand.

- Data with any number of columns, shown as linked 2D graphs
- A data table linked to the graphs, which you can sort within each cluster, search, and pop out into a window of its own
- Several datasets and clusterings in one window, kept in a folder between sessions
- Graphs saved as one web page that others can zoom in, in any browser
- Points coloured by cluster, by a column, or by your own function of the columns
- Settings files, so that the window opens with your layout, graphs and colours
- Viewer mode for looking around, and editor mode for moving points, with undo
- Your own metrics, scored again after every change
- Drawn by the graphics card if there is one, or else by the processor

It follows on from [mpl-cluster-editor](https://github.com/ganderson-e/mpl-cluster-editor) and opens the same workspace folders.

## Install

In this folder:

```
pip install .
```

It needs Python 3.11 or newer, and installs PySide6, pyqtgraph, numpy and matplotlib (for its colour scales). DataFrames also need `pandas`.

## Use

```python
from qt_cluster_editor import Workspace


def noise_share(X, labels):   # a metric takes (X, labels) and returns one number
    return (labels == -1).mean()


if __name__ == "__main__":
    ws = Workspace("clusterings")   # a folder, created if missing
    ws.add("spikes", X, labels, "hdbscan", {"min_cluster_size": 15})

    editor = ws.edit(metrics={"Noise share": noise_share})
    editor.show()                   # waits until you close the window
```

`X` is an array or DataFrame with one row per point. `labels` holds one whole number per row, with -1 for noise, and is never changed.

In Jupyter the window opens by itself, and the notebook stays usable.

To draw without the graphics card, use `ws.edit(gpu=False)`. The bottom right corner of the window shows which one is in use.

`demo.py` is a complete example. It needs scikit-learn.

## Documentation

The `docs` folder covers every button and key, the table, workspaces and all options. To build it and then open `docs/_build/index.html`:

```
pip install -r docs/requirements.txt
python -m sphinx docs docs/_build
```

## Tests

```
pip install pytest pandas
python -m pytest
```
