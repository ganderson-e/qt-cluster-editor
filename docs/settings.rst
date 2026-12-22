Settings files
==============

A workspace can remember how you want its window to open. The settings are in small text files in the
workspace folder. There are three ways to change them, and you can mix them:

- the **Save as default** button in the window
- ``ws.configure(...)`` in your code
- editing the files

You do not need any of them: without settings files, everything opens as usual.

Save as default
---------------

Arrange the window as you like it, click **Save as default** and pick what to keep:

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Choice
     - What it saves
   * - **The layout of the window, the lines and the metrics on show**
     - Where the table and the clusters are, or that the table is hidden or a part popped out, the
       borders that you dragged, the size of the window, **Lines** and **Metrics**. This is for the
       whole workspace.
   * - **The graphs and the colouring, for** *dataset*
     - The columns of each graph, the **Colour** and the **Scale**, for all clusterings of this dataset
   * - **The colouring, only for** *clustering*
     - The **Colour** and the **Scale**, for the clustering on show
   * - **Remove these defaults**
     - Takes the saved settings of these three kinds out again, also those that you wrote yourself.
       Your other settings stay.

The line at the bottom of the window says in which file the settings are. The button is there if a
workspace opened the window.

The files
---------

.. code-block:: text

   clusterings/
     settings.toml                              for the whole workspace
     waves/
       settings.toml                            for this dataset
       labels/
         hdbscan[min_cluster_size=30].toml      for this clustering

If two files have the same setting, the most specific one counts: the clustering's goes before the
dataset's, and the dataset's before the workspace's. What you pass to ``ws.edit(...)`` goes before all
of them, for that window only: it does not change the files. ``ws.configure(...)`` does.

They are TOML files with one setting per line. Text needs quotes, and ``true`` and ``false`` have small
letters:

.. code-block:: toml

   # clusterings/settings.toml
   table = false
   dark = true

.. code-block:: toml

   # clusterings/waves/settings.toml
   views = [["time", "height"], ["time", "speed"]]
   color_by = "speed"

To get a file with every possible setting in it as an example, make it with ``configure`` and open it in
an editor:

.. code-block:: python

   print(ws.configure())            # makes the file if there is none, and returns its path
   print(ws.configure("runs"))      # the one of a dataset

Changes count from the next time that you open the window.

If there is a mistake in a file, the window still opens, without that setting. The line at its bottom and
the console say which file and which setting it is.

From code
---------

.. code-block:: python

   ws.configure(table=False, dark=True)                          # the workspace
   ws.configure("runs", color_by="angle", cmap="plasma")         # a dataset
   ws.configure("runs", "original", color_by="cluster")          # one clustering
   ws.configure(dark=None)                                       # takes a setting out

   ws.settings()                    # what is in the file, as a dict
   ws.settings("runs")
   ws.settings("runs", "original")

The button from code is ``editor.save_as_default("layout")``, or ``"dataset"`` or ``"clustering"``.

Settings of the workspace
-------------------------

.. list-table::
   :header-rows: 1
   :widths: 24 50 26

   * - Setting
     - What it sets
     - Example
   * - ``table``
     - Where the data table is: ``"left"``, ``"right"``, ``"top"``, ``"bottom"``, or ``"window"`` for a
       window of its own. ``false`` hides it.
     - ``false``
   * - ``legend``
     - Where the clusters are, with the same places
     - ``"window"``
   * - ``table_size``, ``legend_size``
     - Their width in pixels, or their height at the top or bottom
     - ``500``
   * - ``window_size``
     - The size of the window, or ``"maximized"``
     - ``[1360, 900]``
   * - ``dark``
     - Dark colours
     - ``true``
   * - ``gpu``
     - ``false`` never uses the graphics card
     - ``false``
   * - ``dot_size``
     - The diameter of the dots in pixels
     - ``8``
   * - ``lines``
     - Whether each cluster's points are joined by a line
     - ``true``
   * - ``cmap``
     - The colour scale: a name, or a list of colours from low to high
     - ``["navy", "white"]``
   * - ``shown_metrics``
     - The metrics to show at the start. Names of metrics that you did not pass to ``edit`` are
       skipped.
     - ``["DBCV"]``
   * - ``noise_label``
     - What ``ws.add`` takes for noise, see below
     - ``"noise"``

Settings of a dataset
---------------------

.. list-table::
   :header-rows: 1
   :widths: 24 50 26

   * - Setting
     - What it sets
     - Example
   * - ``views``
     - The graphs, as pairs of columns
     - ``[["speed", "force"]]``
   * - ``color_by``
     - The column that colours the points at the start, or ``"cluster"``. A list limits the **Colour**
       button to these columns. :doc:`Functions <configure>` only work in ``ws.edit``.
     - ``"angle"``
   * - ``cmap``
     - The colour scale
     - ``"plasma"``
   * - ``metric_columns``
     - The columns that the metrics get
     - ``["speed", "force"]``
   * - ``noise_label``
     - What ``ws.add`` takes for noise in new clusterings of this dataset
     - ``0``

Settings of a clustering
------------------------

``ws.add`` makes this file and notes the ``algorithm`` and its ``params`` in it, for you to look up. You
can add:

.. list-table::
   :header-rows: 1
   :widths: 24 50 26

   * - Setting
     - What it sets
     - Example
   * - ``color_by``, ``cmap``
     - Its own colouring
     - ``"angle"``
   * - ``noise_label``
     - What these labels have for noise. ``ws.add`` fills it in if it is not -1.
     - ``0``

Clusterings of the same data share their colouring: if you change it for one, the others change too. A
clustering with its own ``color_by`` or ``cmap`` does not take part in that. It opens with its own
colouring, and changing it leaves the others as they are.

.. _noise-label:

The noise label
---------------

In the editor, in ``ws.labels`` and for your metrics, noise is always -1. If your labels have something
else for it, say so when you add them:

.. code-block:: python

   ws.add("runs", df, [0, 0, "noise"] * 100, "by-eye", noise_label="noise")
   ws.add("runs", df, labels, "gmm", noise_label=0)        # cluster 0 is noise here

It can be a number, text, or ``float("nan")`` for missing labels. The other labels have to be whole
numbers.

To avoid repeating it, put it in the settings of the workspace or the dataset:

.. code-block:: python

   ws.configure("runs", noise_label="noise")
   ws.add("runs", df, [1, 1, "noise"] * 100, "by-ear")

This only counts for labels that you add afterwards.
