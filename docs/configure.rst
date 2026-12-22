Configuring the editor
======================

Pass these options to ``ws.edit(...)`` or to ``ClusterEditor(...)``. All of them are optional. To keep
them for the next time, see :doc:`settings`.

.. list-table::
   :header-rows: 1
   :widths: 24 50 26

   * - Option
     - What it sets
     - By default
   * - ``views``
     - The graphs: a list of ``[x, y]`` pairs of columns
     - One graph of the first two columns with numbers or dates
   * - ``color_by``
     - The column that colours the points at the start, or a function of the columns
     - Coloured by cluster
   * - ``cmap``
     - The colour scale for the values
     - ``"viridis"``
   * - ``lines``
     - Whether each cluster's points are joined by a line at the start
     - ``False``
   * - ``metrics``
     - Functions that score the clusters, by name
     - None
   * - ``metric_columns``
     - The columns that the metrics get
     - Every column with numbers
   * - ``shown_metrics``
     - The names of the metrics to show at the start
     - The first three
   * - ``dot_size``
     - The diameter of the dots, in pixels
     - 6, or 5 with several graphs
   * - ``gpu``
     - Whether the graphics card may draw the points, see below
     - ``True``
   * - ``table``
     - Where the data table is: ``"left"``, ``"right"``, ``"top"``, ``"bottom"``, or ``"window"`` for a
       window of its own. ``False`` hides it.
     - ``"left"``
   * - ``legend``
     - Where the clusters are, with the same places
     - ``"right"``
   * - ``table_size``, ``legend_size``
     - Their width in pixels, or their height at the top or bottom
     - The table fits its columns
   * - ``window_size``
     - ``[width, height]`` in pixels, or ``"maximized"``
     - Up to 1360 by 900
   * - ``dark``
     - Dark colours for the window
     - ``False``

For example:

.. code-block:: python

   editor = ws.edit(
       views=[["speed", "force"], ["speed", "angle"]],
       color_by="angle",
       cmap="rainbow_r",
       lines=True,
       metrics={"Noise share": noise_share, "Clusters": cluster_count},
       metric_columns=["speed", "force"],
       shown_metrics=["Clusters"],
       dot_size=8,
   )

Name a column as in your DataFrame or in ``columns``. If an array has no names, use the number of the
column, counted from 0.

Graphs
------

.. code-block:: python

   ws.edit(views=[["speed", "force"], ["speed", "angle"], ["force", "angle"]])

Colour by a column
------------------

.. code-block:: python

   ws.edit(color_by="angle")               # the Colour button lists every column
   ws.edit(color_by=["angle", "force"])    # it lists only these two
   ws.edit(color_by="cluster")             # by cluster, whatever the settings files say

The first one is on at the start. ``ClusterEditor`` also takes an array with one value per point, for
values that are not in your data.

Colour by a function
--------------------

``color_by`` also takes a function of the columns. Put it in a dict to give it a name:

.. code-block:: python

   ws.edit(color_by={"power": lambda d: d["speed"] * d["force"]})

The function gets the whole columns by name, as numpy arrays, and returns one number for each row. If
your array has no column names, use the numbers: ``d[0] * d[1]``. It does not need pandas, and changing
``d`` does not change your data.

It works on whole columns and not on one row at a time, so use ``np.where`` instead of ``if``:

.. code-block:: python

   def side(d):
       return np.where(d["angle"] > 0, d["speed"], -d["speed"])

   ws.edit(color_by=side)                                      # called "side" in the window
   ws.edit(color_by={"side": side,                             # several to choose from
                     "distance": lambda d: np.hypot(d["speed"], d["force"])})
   ws.edit(color_by=["cluster", "angle", {"side": side}])      # a list is the whole choice

The names are in the list of the **Colour** button, above the columns. Point at a dot to see its value.
The first one in the dict or list is on at the start.

While the window is open:

.. code-block:: python

   editor.color_by({"power": lambda d: d["speed"] * d["force"]})    # adds it to the list
   editor.color_by("angle")
   editor.color_by("power")                                         # by its name from now on

Pass one with the same name again to replace it.

If a function fails, or does not return one number for each row, you get an error with its name and
the reason. A name cannot be that of a column.

A settings file cannot hold a function, so pass it to ``ws.edit`` each time. **Save as default** tells
you so if you try.

Colour scales
-------------

``cmap`` takes any of these:

.. code-block:: python

   ws.edit(color_by="angle", cmap="rainbow")      # a matplotlib name
   ws.edit(color_by="angle", cmap="rainbow_r")    # "_r" reverses it
   ws.edit(color_by="angle", cmap=["navy", "white", "darkred"])    # from low to high values
   ws.edit(color_by="angle", cmap={               # several to choose from
       "heat": ["navy", "white", "darkred"],
       "soft": "Pastel1",
   })

Your own scales are at the top of the list that the **Scale** button opens. The editor starts with the
first one.

Graphics card
-------------

The graphics card draws the dots and lines if there is one that can. Otherwise the processor does, and
everything works the same. The bottom right corner of the window shows which one is in use. If it is the
processor, point at the text to see why.

To draw with the processor even if there is a graphics card, for example because its driver causes
problems:

.. code-block:: python

   ws.edit(gpu=False)

``editor.drawn_by`` is the name of the graphics card, or ``None`` for the processor. A driver that only
imitates a graphics card, as on many virtual machines, does not count, because it is slower than the
processor. If the graphics card fails while the window is open, the processor takes over.

Different options for each dataset
----------------------------------

If your datasets have different columns, give ``views``, ``color_by`` or ``metric_columns`` as a dict of
dataset name to value. Datasets that are not in it use their settings file or the default.

.. code-block:: python

   ws.edit(views={"runs": [["speed", "force"]], "waves": [[0, 1], [1, 2]]},
           color_by={"runs": "angle"})

Functions to colour by work the same way. In a dict for ``color_by``, a name that is not a dataset's is
the name of a function, for all datasets that you open. For one dataset, put that dict inside:

.. code-block:: python

   ws.edit(color_by={"runs": {"power": lambda d: d["speed"] * d["force"]}})

The other options are the same for all datasets.

Change things from code
-----------------------

In Jupyter, or from Python's console, you can change the window while it is open:

.. code-block:: python

   editor.mode = "edit"                    # or "view"
   editor.show_dataset("runs-original")
   editor.set_views([["speed", "angle"]])
   editor.color_by("force")                # editor.color_by() colours by cluster
   editor.cmap = "plasma"
   editor.lines = False
   editor.shown_metrics = ["Noise share"]
   editor.zoom_to(1)                       # editor.zoom_to() shows everything

You can also edit from code. This works in both modes, and undo works on it too:

.. code-block:: python

   editor.select([0, 1, 2])                # row numbers, or a mask of True and False
   editor.assign(1)                        # or editor.assign_new(), or editor.assign(-1)
   editor.undo()
   editor.redo()
   editor.save("merged")

And read the result, also after the window is closed:

.. code-block:: python

   editor.labels             # with your edits
   editor.original_labels    # as you passed them in
   editor.changed            # the rows that differ
   editor.selected           # the rows selected now
   editor.scores             # the scores on show
   editor.all_labels         # the labels of every clustering, by name
   editor.saved              # the labels at each save, by name

Without a workspace
-------------------

``ClusterEditor`` opens the same window without a folder. **Save** then writes a CSV file, and
``editor.labels`` holds the result.

.. code-block:: python

   from qt_cluster_editor import ClusterEditor

   editor = ClusterEditor(X, labels, name="spikes")
   editor.show()
   new_labels = editor.labels

It takes all options above, and ``columns=[...]`` to name the columns of an array. For several
clusterings of the same data, pass a dict:

.. code-block:: python

   editor = ClusterEditor(X, {"hdbscan": labels, "optics": other_labels}, name="spikes")

For several datasets:

.. code-block:: python

   editor = ClusterEditor.from_datasets({
       "spikes": (X, {"hdbscan": labels, "optics": other_labels}),
       "runs": (df, labels),
   })
   editor.add_dataset("faster runs", df * 2, labels, views=[["speed", "angle"]])

To read a saved CSV file:

.. code-block:: python

   path = editor.save("merged")
   new_labels = np.loadtxt(path, delimiter=",", skiprows=1, dtype=int)[:, 2]

Save a web page or a picture
----------------------------

.. code-block:: python

   editor.save_html("graphs.html")
   editor.save_picture("graphs.png")

This is what the **Export** button does. Both show the graphs as they are now. In the web page, others can
zoom and point at the dots: see :doc:`window` for what it can do and what data is in it.

You can make them without opening the window, for example in a script that runs your clustering:

.. code-block:: python

   editor = ws.edit(color_by="angle", views=[["speed", "force"]])
   editor.save_html("runs.html")
   editor.close()

Close the window
----------------

.. code-block:: python

   editor.close()

The results stay available, and ``editor.show()`` opens the window again.
