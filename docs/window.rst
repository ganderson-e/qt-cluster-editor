Using the window
================

Everything has a button. Many things also have a key, which you never have to use.
The **Help** button, or the ``?`` key, shows a short list of the controls in the window.

.. image:: images/editor.png
   :alt: The window in editor mode, with part of a cluster selected

The window has:

- the buttons at the top, and below them the scores of your metrics, if you gave any
- **Data**, the table with all columns, at the left
- the graphs, beside or below each other, whichever gives them more room
- **Clusters**, the legend with its search box, at the right
- at the bottom, a line of text that says what just happened or what you can do next, and at its right
  whether the graphics card or the processor draws the points

A greyed-out button has nothing to do at the moment. **Zoom to selected**, for example, needs a
selection.

.. _own-window:

Arrange the window
------------------

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Action
     - What it does
   * - **Pop out** above Data or Clusters
     - Gives that part a window of its own. You can resize it, maximise it or move it to another
       screen, and the graphs take over its place. It stays linked to the graphs, and keys work in it
       too. ``T`` does the same for the table.
   * - **Put back** in that window
     - Puts the part back in the main window. Closing its window does the same, and so does ``T`` for
       the table.
   * - Drag the title **Data** or **Clusters**
     - Moves that part to another side of the main window.
   * - Drag the border between two parts
     - Resizes them.
   * - **Hide** above Data, or **Table**, or ``t``
     - Hides the table. **Table** or ``t`` shows it again.

The table's part is as wide as its columns, up to almost half of the window. A wider table scrolls
sideways. Once you drag a border, the widths stay as you made them until you open a dataset with other
columns.

Closing the main window also closes the others.

To open with this arrangement from now on, click **Save as default**: see :doc:`settings`.

Viewer and editor mode
----------------------

.. list-table::
   :header-rows: 1
   :widths: 30 12 58

   * - Button
     - Key
     - What it does
   * - **View**
     - ``e``
     - Viewer mode. Nothing can change a label. The window opens in this mode.
   * - **Edit**
     - ``e``
     - Editor mode. The buttons that change labels appear.

The key switches between the two.

Find a cluster
--------------

The legend lists the clusters with their number of points.

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Action
     - What it does
   * - Click a cluster in the legend
     - Highlights it, which also selects its points. In editor mode with points selected, it
       :ref:`moves them <move-points>` instead.
   * - Type a number
     - Searches: the legend lists only the clusters whose number contains it. The search box above
       the legend shows what you typed. You can also click the search box first.
   * - ``Enter`` after a number
     - In viewer mode, highlights that cluster and zooms to it. In editor mode, selects it, or
       moves the selected points to it.
   * - ``Backspace``, ``Esc``
     - Corrects or cancels the search.
   * - Mouse wheel over the legend
     - Scrolls a long legend.
   * - Point at a dot
     - Shows its cluster and row number, and its value when the points are coloured by a column.

Select points
-------------

Points you select in one graph are selected in all of them. Selecting works in both modes.

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Action
     - What it does
   * - Drag around points
     - Selects the points inside the loop, instead of the ones selected before.
   * - Click a point
     - Selects only the point nearest to the pointer.
   * - Click an empty place in a graph
     - Clears the selection.
   * - ``Shift`` + drag or click
     - Adds to the selection.
   * - ``Ctrl`` + drag or click
     - Removes from the selection.
   * - **Select** (editor mode)
     - Chooses whether dragging and clicking replace, add to or remove from the selection, so that
       you do not have to hold a key.
   * - Click a row of the :ref:`table <data-table>`
     - Selects that point.
   * - **Clear**, or ``Esc``
     - Clears the selection. ``Esc`` first stops **Pan** or **Box zoom** and then cancels a search,
       if one of them is on.

.. _data-table:

The data table
--------------

.. image:: images/table.png
   :alt: The table, sorted within clusters and searched, with three rows selected

The table has a row for each point, with its row number, its cluster and every column of your data,
also those with text. It is linked to the graphs: select points in a graph and their rows light up, or
click rows to circle their points in every graph.

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Action
     - What it does
   * - Click a point in a graph
     - Scrolls the table to its row, so that you can read its other columns.
   * - Click a row
     - Selects that point. Drag, or ``Shift`` + click, for a range of rows. ``Ctrl`` + click adds or
       removes one row. The arrow keys go to the next row.
   * - Click the name of a column
     - Sorts by that column within each cluster. Click again to reverse the order.
   * - ``Shift`` + click the name of a column
     - Sorts by it where the columns before it are equal. Small numbers show the order.
   * - Click **cluster**
     - Reverses the order of the clusters. Noise and missing values always go last.
   * - **Keep clusters together**
     - Switch it off to sort all rows at once, whatever their cluster.
   * - **Show**
     - Lists all rows, only the selected points, or only the points whose label you changed.
   * - Drag the name of a column
     - Moves the column. Drag the border between two names to change the width.
   * - **Table**, or ``t``
     - Shows or hides the table.
   * - **Pop out**, or ``T``
     - Gives the table a :ref:`window of its own <own-window>`. **Put back** or ``T`` puts it back.

Labels that you changed show what they were, such as "3 (was 1)".

To see one cluster only, click it in the legend and set **Show** to the selected points.

Search the table
~~~~~~~~~~~~~~~~

Type in the box above the table:

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Search
     - What it finds
   * - ``spike``
     - Rows with that text in any column, in capitals or not
   * - ``3.25``
     - Rows with that number in any column of your data, rounded to as many decimals as you type
   * - ``cluster = 7``, ``cluster = noise``
     - The points of a cluster
   * - ``row = 120``
     - One row
   * - ``speed > 3.5``
     - A condition on a column. Use ``=``, ``!=``, ``<``, ``<=``, ``>`` or ``>=``.
   * - ``day >= 2026-12-01``
     - A condition on a column with dates
   * - ``cluster = 7 and speed > 3.5``
     - Rows that meet all conditions. A comma does the same as ``and``.

The number of rows found is below the box. If the search has a mistake, the reason is there too.

.. _move-points:

Move points to another cluster
------------------------------

Click **Edit** first and select some points. Then:

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Action
     - What it does
   * - Click a cluster in the legend
     - Moves the points there. This includes the rows for noise and for a new cluster.
   * - Type a number, then ``Enter``
     - Moves the points to the cluster with that number, which may be a new one.
   * - **New cluster**, or ``n``
     - Moves the points to a new cluster. It gets the next free number after the highest one.
   * - **Noise**, or ``x``
     - Marks the points as noise (``-1``).
   * - **Undo**, or ``u`` or ``Ctrl+Z``
     - Takes back the last move and selects its points again. You can go back to the start.
   * - **Redo**, or ``U`` or ``Ctrl+Y``
     - Repeats a move that you took back.

To rename or merge a whole cluster, click it in the legend and then click the cluster to move it to.
The labels you passed in never change. Undo, redo and the scores are separate for each clustering.

Zoom
----

.. image:: images/zoom.png
   :alt: Two graphs, one zoomed in with buttons to undo or reset its zoom

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Action
     - What it does
   * - **Box zoom**, or ``o``, then drag a box on any graph
     - Zooms that graph to the box. With the right mouse button, zooms out. This tool stays on.
   * - **Pan**, or ``p``, then drag a graph
     - Moves what the graph shows. This tool stays on.
   * - Drag with the middle mouse button
     - Also moves the graph, without switching on a tool.
   * - Drag with the right mouse button
     - Stretches or shrinks the axes.
   * - Mouse wheel over a graph
     - Zooms that graph in or out around the pointer.
   * - Mouse wheel or drag on the numbers of an axis
     - Zooms or moves that axis only.
   * - **Undo zoom** above a graph, or ``b`` while pointing at it
     - Takes back the last zoom or pan of that graph, one action at a time. See below.
   * - **Reset zoom** above a graph, or ``h`` while pointing at it
     - Shows all of that graph again. The buttons appear once there is something to do.
   * - **Zoom to selected**, or ``z``
     - Zooms to the selected points or the highlighted cluster. The key also works after you type a
       cluster number, or while you point at a dot, for the cluster of that dot.
   * - **in: all graphs**, joined to **Zoom to selected**
     - Chooses whether zooming to points or a cluster moves all graphs or only one. It is there when
       you have several graphs.
   * - **Zoom out**, or ``Z``
     - Shows everything again in every graph.

While **Pan** or **Box zoom** is on, its button is blue and dragging does not select points. To stop,
click the button again, or press its key again or ``Esc``.

Each graph remembers its own zooming. **Undo zoom** takes back a box zoom, a pan, a zoom to points or
a cluster, a zoom out and a reset, whether you used a button or a key. Turning the mouse
wheel counts as one action until you pause for a second. Undoing a zoom never changes a label, and
**Undo** never changes the zoom.

Colours, scales and lines
-------------------------

Every clustered point is a dot and noise is an "x". Each cluster keeps its colour while you edit.
There are 24 colours, so cluster 24 has the colour of cluster 0.

.. image:: images/scale.png
   :alt: The list of colour scales with a preview of each

.. list-table::
   :header-rows: 1
   :widths: 30 12 58

   * - Button
     - Key
     - What it does
   * - **Colour**
     - ``c``, ``C``
     - Colours the points by the value of a column, by a function of the columns that you passed as
       ``color_by`` (see :doc:`configure`), or by cluster. The keys go to the next or previous one
       in the list. A colour bar shows the values. Its ends are the 1st and 99th percentile, so
       that one extreme value does not give all others the same colour.
   * - **Scale**
     -
     - Appears while points are coloured by a column or function. Picks the colours for the values, such as
       rainbow or rainbow reversed. **Reverse** swaps the ends of the current scale. The list
       has every matplotlib colour scale: scroll, or type part of a name.
   * - **Lines**
     - ``l``
     - Joins the points of each cluster with a line, in order of their x value. The lines have the
       cluster's colour. While the points are coloured by a column or function, the lines are grey,
       so that you cannot mistake them for values. Clusters with selected points stand out, always
       in their own colour. Noise is not joined.

.. image:: images/lines.png
   :alt: Points coloured by a column, with a line for each cluster

Graphs
------

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Action
     - What it does
   * - Click the name of an axis
     - Opens a list of columns to show on that axis instead.
   * - **Add graph**
     - Adds a graph, up to 12.
   * - **Remove** above a graph
     - Removes it. The last graph cannot be removed.
   * - **Export**
     - Saves the graphs as they are now, as a web page (see below) or as a picture. The picture is
       without the buttons and lists.

Send the graphs to others
-------------------------

**Export** > **Web page** makes one ``.html`` file that opens in any browser. Whoever gets it needs no
internet, no Python and no installation. Try :download:`an example <images/example.html>`.

The page starts with the graphs as they are in your window: the same columns, zoom, colours and lines,
and rings around the points that you selected. There you can:

- scroll to zoom, or scroll on the numbers of an axis to zoom only that one
- drag to move a graph, or click **Box zoom** and drag a box
- pinch on a phone or tablet
- double-click a graph, or click **Reset zoom**, to show all of it
- point at a dot to see its cluster, its row number and its values
- click a cluster to hide or show it, or **Only** to hide all others

Nobody can change labels there, and the page has no data table.

.. note::

   The file holds the values themselves, for every row, also those outside the zoom or in a cluster that
   is hidden later: the columns of the graphs, the labels, and the values that colour the points. Other
   columns are not in it. The names of the dataset, the clustering and these columns are.

Two graphs of 20,000 points with three columns, coloured by a function, take about 0.5 MB, and 100,000
points 2.6 MB. If a mail program or a chat shows the page empty or as text, save the file first and
then open it.

Metrics
-------

.. image:: images/metrics.png
   :alt: The list of metrics, with check marks for the ones on show

**Metrics** opens a list where you click the metrics to show or hide. **Show all** and **Hide all**
are at the top. Hidden metrics are not calculated. The list stays open until you click outside it or
press ``Esc``.

The score is shown in bold. After it come the score before the last change and the one at the start,
if they differ. The scores are calculated in the background, so you can go on working.
See :doc:`metrics` for how to pass your own.

Datasets and clusterings
------------------------

If there are several, the name of the one on show is the first button.

.. list-table::
   :header-rows: 1
   :widths: 42 58

   * - Action
     - What it does
   * - Click the name
     - Opens a list of all datasets and clusterings.
   * - ``d``, ``D``
     - Goes to the next or previous one.

Clusterings of the same data share the zoom, graphs, colours and selection, so you can compare
them by switching back and forth.

Save
----

.. image:: images/save.png
   :alt: The box that asks for a name

Click **Save**, or press ``s`` or ``Ctrl+S``. Type a name for your version or leave it out, then click **Save** in
the box or press ``Enter``. The box shows the name that your version will get. **Cancel** or ``Esc`` closes it.

- In a window opened by a :doc:`workspace <workspace>`, your version becomes a new clustering there.
  The one you started from goes back to how it was.
- Otherwise it becomes a CSV file in the folder that Python runs in, with the columns ``row``,
  ``original_label`` and ``edited_label``.

An earlier save is never overwritten: if the name is taken, a number is added.

If you close a workspace window without saving, your edits are kept as a clustering whose name ends
in ``-edited-unsaved``. Without a workspace, read ``editor.labels`` after you close the window, or
your edits are lost.

Lists
-----

All lists in the window work the same way: click a name to pick it, type to filter, press ``Enter``
to pick the first one, scroll with the mouse wheel or the arrow keys, and press ``Esc`` or click
elsewhere to close.

All keys
--------

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Key
     - What it does
   * - ``0`` to ``9``
     - Search for a cluster number
   * - ``Enter``
     - Go to that cluster, or move the selected points to it
   * - ``Backspace``
     - Remove the last digit of the search
   * - ``Esc``
     - Cancel what is open, stop a tool, or clear the selection
   * - ``e``
     - Viewer or editor mode
   * - ``n``, ``x``
     - Move the selected points to a new cluster, or to noise
   * - ``u``, ``Ctrl+Z``
     - Undo
   * - ``U``, ``Ctrl+Y``
     - Redo
   * - ``z``, ``Z``
     - Zoom to the selected points, zoom out
   * - ``b``
     - Undo the last zoom of the graph under the pointer
   * - ``h``
     - Reset the zoom of the graph under the pointer
   * - ``p``, ``o``
     - Pan or box zoom, on or off
   * - ``c``, ``C``
     - Colour by the next or previous column or function
   * - ``l``
     - Lines
   * - ``d``, ``D``
     - Next or previous dataset or clustering
   * - ``s``, ``Ctrl+S``
     - Save
   * - ``t``
     - Show or hide the table
   * - ``T``
     - Pop the table out, or put it back
   * - ``?``
     - Help

While you type in the table's search box, the letters go there. Press ``Tab`` or click a graph to use the
keys again.
