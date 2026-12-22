Coming from mpl-cluster-editor
==============================

Workspace folders are the same, and so are most options, buttons and keys. This is different in your code:

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - mpl-cluster-editor
     - qt-cluster-editor
   * - ``from cluster_workspace import Workspace``
     - ``from qt_cluster_editor import Workspace``
   * - ``from cluster_editor import ClusterEditor``
     - ``from qt_cluster_editor import ClusterEditor``
   * - ``plt.show()``
     - ``editor.show()``
   * - ``%matplotlib widget`` in Jupyter
     - Nothing: the window opens by itself
   * - ``s=12``, an area
     - ``dot_size=6``, a diameter in pixels
   * - ``editor.disconnect()`` and ``figure.savefig("clusters.png")``
     - ``editor.save_picture("clusters.png")``
   * - ``ax=`` and ``ClusterEditor.from_scatter``
     - Not available, because the graphs are no longer matplotlib's

New are the data table, drawing with the graphics card, and the **Export** button.
