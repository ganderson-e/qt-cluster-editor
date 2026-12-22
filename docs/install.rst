Install
=======

In the folder of the repository:

.. code-block:: shell

   pip install .

This needs Python 3.11 or newer. It also installs PySide6 for the window, pyqtgraph for the graphs, numpy,
and matplotlib for its colour scales. These are optional:

- ``pandas``, to use DataFrames
- ``scikit-learn``, to run ``demo.py``

pip only installs a newer copy if the version number has gone up. To update anyway:

.. code-block:: shell

   pip install --force-reinstall --no-deps .

Where the window opens
----------------------

The editor always opens in a window of its own.

Scripts
   Call ``editor.show()`` after you make the editor. The script waits there until you close the
   window.

Jupyter and Spyder
   The window opens by itself, and you can go on in the notebook while it is open. Changes that you
   make in the window are in ``editor.labels`` at once. While a cell runs, the window waits for it. The
   notebook must run on your own computer, not on a server.

IPython and Python's console
   The same as in Jupyter.

Build these pages
-----------------

With the Python environment that you use for the editor:

.. code-block:: shell

   pip install -r docs/requirements.txt
   python -m sphinx docs docs/_build

Then open ``docs/_build/index.html``. The build takes the screenshots again, so they always
show the current window. Neither the pages nor the screenshots go into git.
