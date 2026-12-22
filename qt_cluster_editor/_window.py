"""The window: what is on it, and what the mouse and the keys do."""

import html
import pathlib

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ._data import (MAX_GRAPHS, NOISE, count_points, describe, file_name, grid_for, scale_name,
                    shorten, shorten_middle)
from ._graph import Graph
from ._parts import Part
from ._rows import SHOW, RowPanel
from ._style import DARK, sheet
from ._widgets import (NEW, Flow, HelpDialog, Legend, Picker, SaveDialog, dot_icon, gradient)

Qt = QtCore.Qt
LEGEND_WIDTH = 230
SIDES = {"left": Qt.DockWidgetArea.LeftDockWidgetArea, "top": Qt.DockWidgetArea.TopDockWidgetArea,
         "right": Qt.DockWidgetArea.RightDockWidgetArea,
         "bottom": Qt.DockWidgetArea.BottomDockWidgetArea}

SCALES = ["viridis", "plasma", "cividis", "rainbow", "rainbow_r", "turbo", "coolwarm",
          "Spectral", "gray"]   # colour scales at the top of the list
SELECT = {None: "replace", "add": "add", "remove": "remove"}
VIEW_HINT = ("Click a cluster in the legend or type its number to highlight it. "
             "Drag around points to select them.")
EDIT_HINT = ("Drag around points to select them, then click the cluster to move them to "
             "in the legend.")

HELP = [
    ("Find a cluster", [
        ("Click a cluster in the legend", "", "highlight it. When editing, move the selected "
                                              "points to it"),
        ("Type a number", "0 to 9", "list only the clusters whose number contains it"),
        ("", "Enter", "highlight that cluster and zoom to it. When editing, select it, or move "
                      "points to it"),
        ("Point at a dot", "", "see its cluster"),
    ]),
    ("Select points", [
        ("Drag around points, or click one", "", "select them, instead of those selected before"),
        ("Hold Shift or Ctrl", "", "add to the selection, or remove from it"),
        ("Clear", "Esc", "clear the selection"),
    ]),
    ("Change labels", [
        ("View, Edit", "e", "labels can only change in editor mode"),
        ("New cluster, Noise", "n, x", "move the selected points there"),
        ("Undo, Redo", "u, U", "or Ctrl+Z and Ctrl+Y"),
        ("Save", "s", "keep your version under a name of its own"),
    ]),
    ("Zoom", [
        ("Zoom to selected", "z", "also after typing a number, or while pointing at a dot"),
        ("in: all graphs", "", "beside it: choose one graph to zoom in, or all of them"),
        ("Zoom out", "Z", "show everything in every graph"),
        ("Pan, Box zoom", "p, o", "drag to move a graph, or to zoom to a box. Esc stops"),
        ("Undo zoom, Reset zoom", "b, h", "above a graph. The keys work on the graph under the "
                                          "pointer"),
        ("Mouse wheel", "", "zoom a graph around the pointer, or one axis while on its numbers"),
        ("Middle or right mouse button", "", "drag to move a graph, or to stretch it"),
    ]),
    ("Look", [
        ("Colour", "c, C", "colour by the next or previous column or function, or by cluster"),
        ("Lines", "l", "join each cluster's points in order of x"),
        ("Click the name of an axis", "", "show another column there"),
        ("Dataset", "d, D", "next or previous dataset or clustering"),
        ("Export", "", "save the graphs as a web page to send to others, or as a picture"),
    ]),
    ("Windows", [
        ("Pop out", "", "above Clusters and Data: give it a window of its own"),
        ("Put back", "", "in that window, or close it: back to the main window"),
        ("Drag a title", "", "move Clusters or Data to another side"),
        ("Save as default", "", "open with this layout, these graphs or this colouring next time"),
    ]),
    ("Table", [
        ("Table", "t", "show or hide it. T pops it out or puts it back"),
        ("Click a row", "", "select that point. Drag, Shift or Ctrl for more rows"),
        ("Click a column's name", "", "sort by it within each cluster, and again to reverse. "
                                      "Shift + click sorts by one more column"),
        ("Search", "", "any text or number, or conditions such as cluster = 7 and speed > 3"),
    ]),
]


class Window(QtWidgets.QMainWindow):
    """Shows an editor. The editor holds the data and does the work."""

    closed = QtCore.Signal()

    def __init__(self, editor, theme, card, card_note, dot_size, layout):
        super().__init__()
        self.editor, self.theme = editor, theme
        self.card, self.dot_size = card, dot_size
        self.is_dark = theme is DARK
        self.tool = None          # "pan", "box" or None
        self.select_how = None    # None to replace the selection, "add" or "remove"
        self.zoom_only = None     # the one graph that zooming to a cluster moves, or all
        self.hovered = None       # (graph, row) under the pointer
        self.graphs = []
        self._icons = {}
        self._popup = None

        self.setWindowTitle("Cluster editor")
        self.setObjectName("window")
        self.setStyleSheet(sheet(theme))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setDockNestingEnabled(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        self._make_buttons()

        self.area = QtWidgets.QWidget()
        self.grid = QtWidgets.QGridLayout(self.area)
        self.grid.setContentsMargins(10, 0, 4, 4)
        self.grid.setSpacing(8)
        self.area.installEventFilter(self)
        self.setCentralWidget(self.area)

        self.legend = Legend(theme, self.icon)
        self.legend.clicked.connect(self._on_legend)
        self.legend.search.textChanged.connect(self._on_typed)
        self.legend.search.other_key.connect(self.keyPressEvent)
        self.legend_part = Part(self, "Clusters", self.legend,
                                SIDES.get(layout["legend"], SIDES["right"]),
                                width=lambda: LEGEND_WIDTH + 40)
        self.rows = RowPanel(theme)
        self.rows.model.set_icons(self.icon)
        self.rows.picked.connect(self._on_rows)
        self.rows.choosing.connect(self._choose_rows)
        self._refit = QtCore.QTimer(self, singleShot=True, interval=0)   # after Qt's layout
        self._refit.timeout.connect(self._fit_table)
        self.rows.fitted.connect(self._on_new_columns)
        self.rows_part = Part(self, "Data", self.rows,
                              SIDES.get(layout["table"], SIDES["left"]),
                              width=lambda: max(480, self.rows.full_width()),
                              hide=self.toggle_table)
        self.rows_part.dock.setVisible(layout["table"] is not False)
        self._start = layout      # what the caller asked for
        self._has_appeared = False
        for part in (self.legend_part, self.rows_part):
            part.moved.connect(self._on_part_moved)
            part.key.connect(self.keyPressEvent)
            part.dock.dockLocationChanged.connect(self._on_dragged)
        # The size of a part once the user dragged its border, or None for one that fits
        self._sizes = {self.legend_part: layout["legend_size"],
                       self.rows_part: layout["table_size"]}
        self._pressed_at = None   # the sizes of the parts when the mouse went down
        self.setCorner(Qt.Corner.BottomRightCorner, Qt.DockWidgetArea.RightDockWidgetArea)

        self._status = QtWidgets.QLabel()
        self._status.setContentsMargins(10, 0, 0, 4)
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().addWidget(self._status, 1)
        self._drawn_by = QtWidgets.QLabel()
        self._drawn_by.setObjectName("muted")
        self._drawn_by.setContentsMargins(0, 0, 10, 4)
        self.statusBar().addPermanentWidget(self._drawn_by)
        self._tell_card(card_note)

        self._reveal = QtCore.QTimer(self, singleShot=True, interval=0)   # after Qt's layout
        self._reveal.timeout.connect(self._reveal_rows)
        self._timer = QtCore.QTimer(self, interval=100)
        self._timer.timeout.connect(editor._check_scores)

        screen = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        self._usual_size = [min(1360, round(screen.width() * 0.92)),
                            min(900, round(screen.height() * 0.9))]
        size = layout["window_size"]
        width, height = self._usual_size if size in (None, "maximized") else size
        self.resize(min(width, screen.width()), min(height, screen.height()))

    # --------------------------------------------------------------- building

    def _make_buttons(self):
        editor = self.editor
        self.buttons = {}
        strip = QtWidgets.QWidget()
        strip.setObjectName("strip")
        layout = QtWidgets.QVBoxLayout(strip)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        def add(row, name, text, tip, action):
            button = QtWidgets.QToolButton()
            button.setText(text)
            button.setToolTip(tip)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda: action())
            row.addWidget(button)
            self.buttons[name] = button

        top = QtWidgets.QHBoxLayout()
        first = Flow()
        add(first, "dataset", "", "Pick another dataset or clustering (d, D)", self._pick_dataset)
        add(first, "view", "View", "Look around. Labels cannot change (e)",
            lambda: setattr(editor, "mode", "view"))
        add(first, "edit", "Edit", "Change labels (e)", lambda: setattr(editor, "mode", "edit"))
        self._locked = QtWidgets.QLabel("Labels are locked")
        self._locked.setObjectName("muted")
        self._locked.setContentsMargins(6, 0, 0, 0)
        first.addWidget(self._locked)
        add(first, "new", "New cluster", "Move the selected points to a new cluster (n)",
            editor.assign_new)
        add(first, "noise", "Noise", "Mark the selected points as noise (x)",
            lambda: editor.assign(NOISE))
        add(first, "undo", "Undo", "Take back the last move (u or Ctrl+Z)", editor.undo)
        add(first, "redo", "Redo", "Repeat a move that you took back (U or Ctrl+Y)", editor.redo)
        add(first, "how", "", "What dragging and clicking in a graph do to the selection",
            self._pick_how)
        top.addLayout(first, 1)
        last = QtWidgets.QHBoxLayout()
        add(last, "save", "Save", "Save your version of the labels (s or Ctrl+S)", self.ask_save)
        add(last, "default", "Save as default  \u25be",
            "Open with this layout, these graphs or this colouring from now on",
            self._pick_default)
        add(last, "help", "Help", "Show the controls (?)", self.show_help)
        top.addLayout(last)
        top.setAlignment(last, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(top)

        second = Flow()
        add(second, "colour", "", "Colour the points by cluster or by a column (c, C)",
            self._pick_colour)
        add(second, "scale", "", "The colours for the values", self._pick_scale)
        add(second, "lines", "Lines", "Join each cluster's points in order of x (l)",
            self.toggle_lines)
        joined = QtWidgets.QWidget()   # one control: what to zoom to, and in which graphs
        pair = QtWidgets.QHBoxLayout(joined)
        pair.setContentsMargins(0, 0, 0, 0)
        pair.setSpacing(0)
        add(pair, "zoom", "Zoom to selected", "Zoom to the selected points (z)",
            lambda: self.zoom_to_cluster(hover=False))
        add(pair, "zooms", "", "In which graphs to zoom to points or a cluster",
            self._pick_zooms)
        self.buttons["zooms"].setProperty("join", "right")
        second.addWidget(joined)
        add(second, "out", "Zoom out", "Show everything again in every graph (Z)", editor.zoom_to)
        add(second, "pan", "Pan", "Drag a graph to move it (p)", lambda: self.toggle_tool("pan"))
        add(second, "box", "Box zoom", "Drag a box on a graph to zoom in there, or with the right "
            "button to zoom out (o)", lambda: self.toggle_tool("box"))
        add(second, "clear", "Clear", "Clear the selection (Esc)", self.clear)
        add(second, "metrics", "", "Choose which scores to show", self._pick_metrics)
        add(second, "add", "Add graph", "Add a graph of two columns", self.add_graph)
        add(second, "table", "Table", "Show or hide the data table (t)", self.toggle_table)
        add(second, "export", "Export \u25be", "Save the graphs as a web page that others can "
            "zoom in, or as a picture", self._pick_export)
        layout.addLayout(second)

        self.scores = QtWidgets.QLabel()
        self.scores.setObjectName("scores")
        self.scores.setWordWrap(True)
        self.scores.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(self.scores)
        self.setMenuWidget(strip)

    def icon(self, label):
        if label not in self._icons:
            self._icons[label] = dot_icon(self.editor._color(label), label == NOISE)
        return self._icons[label]

    def _tell_card(self, note):
        self._drawn_by.setText(f"Drawn by {self.card}" if self.card else "Drawn by the processor")
        self._drawn_by.setToolTip(
            "To draw with the processor instead, open the editor with gpu=False." if self.card
            else f"The graphics card is not used: {note}.")

    def _on_card_failed(self, error):
        if self.card:
            self.card = None
            self._tell_card("it could not draw the points")
            self._drawn_by.setToolTip(f"The graphics card could not draw the points: {error}")
            QtCore.QTimer.singleShot(0, self._leave_card)

    def _leave_card(self):
        for graph in self.graphs:
            graph.plot.useOpenGL(False)

    # ---------------------------------------------------------------- graphs

    def show_graphs(self, zooms=None):
        """Make one graph for each view of the dataset on show."""
        data = self.editor._data
        self.hovered = None
        while len(self.graphs) > len(data.views):
            graph = self.graphs.pop()
            graph.hide()
            graph.deleteLater()
        while len(self.graphs) < len(data.views):
            graph = Graph(self.theme, bool(self.card), self.dot_size or 5)
            graph.selecting.connect(self._on_select)
            graph.pointed.connect(lambda row, graph=graph: self._on_point(graph, row))
            graph.pick_column.connect(
                lambda side, at, graph=graph: self._pick_column(graph, side, at))
            graph.removing.connect(lambda graph=graph: self.remove_graph(graph))
            graph.zoomed.connect(self.update_buttons)
            graph.failed.connect(self._on_card_failed)
            graph.set_tool(self.tool)
            self.graphs.append(graph)
        self._graph_columns = None
        self._place_graphs()
        for i, (graph, view) in enumerate(zip(self.graphs, data.views)):
            graph.remove_button.setVisible(len(self.graphs) > 1)
            graph.set_columns([data.table.name(c) for c in view],
                              [data.table.values(c) for c in view],
                              zooms[i] if zooms else None)
            size = self.dot_size or (6 if len(self.graphs) == 1 else 5)
            graph.dots.set_diameter(size)
            graph.rings.set_diameter(size + 4)
        if self.zoom_only is not None and self.zoom_only >= len(self.graphs):
            self.zoom_only = None

    def _place_graphs(self):
        """Put the graphs beside or below each other, whichever gives them more room."""
        rows, columns = grid_for(len(self.graphs), self.area.width(), self.area.height(),
                                 self._graph_columns)
        if columns == self._graph_columns:
            return
        self._graph_columns = columns
        for i in range(max(rows, self.grid.rowCount())):
            self.grid.setRowStretch(i, int(i < rows))
        for i in range(max(columns, self.grid.columnCount())):
            self.grid.setColumnStretch(i, int(i < columns))
        for i, graph in enumerate(self.graphs):
            self.grid.addWidget(graph, *divmod(i, columns))

    def eventFilter(self, watched, event):
        if watched is self.area and event.type() == QtCore.QEvent.Type.Resize and self.graphs:
            self._place_graphs()
        return super().eventFilter(watched, event)

    def zoom_states(self):
        return [graph.zoom_state() for graph in self.graphs]

    def draw_points(self):
        look, marks, order = self.editor._look()
        for graph in self.graphs:
            graph.draw_dots(look, marks, order)

    def draw_lines(self):
        clusters = []
        self._line_labels = []
        labels = self.editor._data.labels
        if self.editor.lines:
            order = np.argsort(labels, kind="stable")
            present, starts = np.unique(labels[order], return_index=True)
            for label, rows in zip(present, np.split(order, starts[1:])):
                if label != NOISE:
                    self._line_labels.append(int(label))
                    clusters.append(rows)
        for graph in self.graphs:
            graph.draw_lines(clusters, self._line_colors())

    def _line_colors(self):
        """Red, green, blue and opacity per line. Those with selected points stand out.

        While the points show values, the other lines are grey, so that their colours are not
        mistaken for values.
        """
        data = self.editor._data
        chosen = set(data.labels[data.selected].tolist()) - {NOISE}
        faint = 51 if chosen else 178
        plain = data.value is not None
        colors = []
        for label in self._line_labels:
            color = self.editor._color(NOISE if plain and label not in chosen else label)
            colors.append((*QtGui.QColor(color).getRgb()[:3], 255 if label in chosen else faint))
        return np.array(colors, dtype=np.uint8).reshape(-1, 4)

    def color_lines(self):
        """Colour the lines again, after another selection or another way to colour the points."""
        if self.editor.lines:
            for graph in self.graphs:
                graph.lines.set_colors(self._line_colors())

    def refresh(self):
        """Show the labels and colours as they are now."""
        self._name_parts()
        self.rows.set_data(self.editor._data)
        self.draw_points()
        self.draw_lines()
        self._draw_selection()
        self._draw_bar()

    def selection_changed(self):
        """Another selection, with the same labels."""
        self.color_lines()
        self._draw_selection()
        self.rows.selection_changed()

    def _draw_selection(self):
        for graph in self.graphs:
            graph.draw_rings(self.editor._data.selected)
        self.update_legend()
        self.update_buttons()

    def _draw_bar(self):
        value = self.editor._data.value
        self.legend.bar.setVisible(value is not None)
        if value is not None:
            self.legend.bar.set_scale(value[0], self.editor._value_scale()[2], *self.bar_ends())

    def bar_ends(self):
        """What the colour bar says at its two ends."""
        low, high, _ = self.editor._value_scale()
        values = self.editor._data.value[1]
        values = values[np.isfinite(values)]
        below = len(values) and values.min() < low
        above = len(values) and values.max() > high
        return f"{'<= ' if below else ''}{low:.4g}", f"{'>= ' if above else ''}{high:.4g}"

    def add_graph(self):
        data = self.editor._data
        if len(data.views) >= MAX_GRAPHS:
            self.say(f"There can be at most {MAX_GRAPHS} graphs.")
            return
        options = data.table.plottable
        shown = {tuple(view) for view in data.views}
        fresh = next(((x, y) for x in options for y in options
                      if x < y and (x, y) not in shown and (y, x) not in shown), data.views[-1])
        self._change_views(data.views + [fresh], list(range(len(data.views))) + [None])
        self.say("Click the name of an axis to pick another column.")

    def remove_graph(self, graph):
        index = self.graphs.index(graph)
        keep = [i for i in range(len(self.graphs)) if i != index]
        # The last widget goes, so the others take over what their neighbours showed
        self._change_views([self.editor._data.views[i] for i in keep], keep)

    def _pick_column(self, graph, side, at):
        data, index = self.editor._data, self.graphs.index(graph)
        options = data.table.plottable
        now = data.views[index][side]

        def pick(choice):
            view = list(data.views[index])
            view[side] = options[choice]
            views = list(data.views)
            views[index] = tuple(view)
            self._change_views(views, [i if i != index else None for i in range(len(views))])

        self._open([data.table.name(i) for i in options], pick, at,
                   current=options.index(now) if now in options else None)

    def _change_views(self, views, same):
        """Show other columns. `same` has, for each view, the graph whose zoom it keeps."""
        zooms = self.zoom_states()
        data = self.editor._data
        data.views = views
        self.show_graphs([None if i is None else zooms[i] for i in same])
        self.draw_points()
        self.draw_lines()
        self._draw_selection()

    # ------------------------------------------------------- selecting, pointing

    def _on_select(self, hit, keys):
        how = self.select_how
        if keys & Qt.KeyboardModifier.ShiftModifier:
            how = "add"
        elif keys & Qt.KeyboardModifier.ControlModifier:
            how = "remove"
        selected = self.editor._data.selected
        self.editor._set_selection({None: hit, "add": selected | hit,
                                    "remove": selected & ~hit}[how])

    def _on_rows(self, rows):
        mask = np.zeros(len(self.editor._data.labels), dtype=bool)
        mask[rows] = True
        self.editor._set_selection(mask)

    def _on_legend(self, label):
        editor = self.editor
        if editor.mode == "edit" and editor._data.selected.any():
            editor.assign_new() if label == NEW else editor.assign(label)
        elif label != NEW:
            editor._set_selection(editor._data.labels == label)

    def _on_point(self, graph, row):
        self.hovered = None if row is None else (graph, row)
        text = ""
        if row is not None:
            data = self.editor._data
            text = f"{describe(data.labels[row])}\nrow {row}"
            if data.value is not None:
                text += f"\n{data.value[0]} = {data.value[1][row]:.4g}"
        graph.show_tip(text)

    # ---------------------------------------------------------------- legend

    @property
    def typed(self):
        return self.legend.search.text()

    def clear_search(self):
        if self.typed:
            self.legend.search.clear()

    def _on_typed(self, text):
        digits = "".join(c for c in text if c in "0123456789")
        if digits != text:   # pasted
            self.legend.search.setText(digits)
            return
        self.update_legend()
        self.update_buttons()
        self.say_search()

    def update_legend(self):
        data = self.editor._data
        present, counts = np.unique(data.labels, return_counts=True)
        counts = dict(zip(present.tolist(), counts.tolist()))
        typed = self.typed
        rows = [label for label in counts if label != NOISE and typed in str(label)]
        rows.sort(key=lambda label: not str(label).startswith(typed))
        if not typed and NOISE in counts:
            rows.insert(0, NOISE)
        elif not typed and self.editor.mode == "edit":
            counts[NOISE] = 0
            rows.insert(0, NOISE)
        if self.editor.mode == "edit" and data.selected.any() and not typed:
            rows.insert(1, NEW)
        place = self.legend.view.verticalScrollBar().value()
        self.legend.model.set_rows(rows, counts, set(data.labels[data.selected].tolist()))
        self.legend.view.verticalScrollBar().setValue(place)

    def on_number(self):
        """Enter, after typing a cluster number."""
        editor, label = self.editor, int(self.typed)
        rows = editor._data.labels == label
        if editor.mode == "edit" and editor._data.selected.any():
            editor.assign(label)
        elif rows.any():
            editor._set_selection(rows)
            if editor.mode == "view":
                self.zoom_to_rows(rows)
                self.say(f"Zoomed to {count_points(rows.sum())} in cluster {label}.   "
                         "Z: zoom out   Esc: remove the highlight")
        else:
            self.say(f"There is no cluster {label}.")

    # ------------------------------------------------------------------ zoom

    def zoom_to_cluster(self, hover=True):
        """What the z key and the Zoom to selected button do."""
        data = self.editor._data
        if self.typed:
            label = int(self.typed)
        elif hover and self.hovered is not None:
            label = int(data.labels[self.hovered[1]])
        elif data.selected.any():
            self.zoom_to_rows(data.selected)
            self.say(f"Zoomed to the {count_points(data.selected.sum())} selected.")
            return
        else:
            self.say("Click a cluster in the legend or select points first, then zoom.")
            return
        rows = data.labels == label
        if not rows.any():
            self.say(f"There is no cluster {label}.")
            return
        self.zoom_to_rows(rows)
        if self.typed:
            self.say_search(f"Zoomed to cluster {label}.   ")
        else:
            self.say(f"Zoomed to {describe(label)}.")

    def zoom_to_rows(self, rows):
        for i, graph in enumerate(self.graphs):
            if self.zoom_only in (None, i):
                graph.zoom_to(rows)

    def _graph_under_pointer(self):
        if len(self.graphs) == 1:
            return self.graphs[0]
        return next((graph for graph in self.graphs if graph.underMouse()), None)

    def toggle_tool(self, tool):
        self.tool = None if tool == self.tool else tool
        for graph in self.graphs:
            graph.set_tool(self.tool)
        self.update_buttons()
        if self.tool == "pan":
            self.say("Pan is on: drag a graph to move it.   p or Esc: stop")
        elif self.tool == "box":
            self.say("Box zoom is on: drag a box on a graph to zoom in there.   o or Esc: stop")
        else:
            self.say_selection()

    # --------------------------------------------------------------- buttons

    def update_buttons(self):
        editor, data = self.editor, self.editor._data
        editing = editor.mode == "edit"
        some = bool(data.selected.any())
        shown = {
            "dataset": len(editor.datasets) > 1, "new": editing, "noise": editing,
            "undo": editing, "redo": editing, "how": editing, "colour": bool(data.choices),
            "scale": data.value is not None, "zooms": len(self.graphs) > 1,
            "metrics": bool(data.scorers), "default": editor._store is not None}
        enabled = {
            "new": some, "noise": some, "undo": bool(data.undo), "redo": bool(data.redo),
            "zoom": some or bool(self.typed), "clear": some or bool(self.typed),
            "out": any(graph.is_zoomed for graph in self.graphs),
            "add": len(self.graphs) < MAX_GRAPHS}
        on = {"view": not editing, "lines": editor.lines, "pan": self.tool == "pan",
              "box": self.tool == "box", "table": self.rows_part.is_shown,
              "how": self.select_how is not None}
        colour = "cluster" if data.value is None else shorten(data.value[0], 18)
        which = "all graphs" if self.zoom_only is None else f"graph {self.zoom_only + 1}"
        texts = {
            "dataset": f"{shorten_middle(str(data.name), 90)}  \u25be",
            "how": f"Select: {SELECT[self.select_how]}  \u25be",
            "colour": f"Colour: {colour}  \u25be",
            "scale": f"Scale: {shorten(scale_name(editor._scale), 20)}  \u25be",
            "zooms": f"in: {which}  \u25be",
            "metrics": f"Metrics {len(editor.shown_metrics)}/{len(data.scorers)}  \u25be"}
        for name, button in self.buttons.items():
            button.setVisible(shown.get(name, True))
            button.setEnabled(enabled.get(name, True))
            if name in texts:
                button.setText(texts[name])
            state = "on" if on.get(name) else "edit" if name == "edit" and editing else ""
            join = button.property("join")
            if name == "zoom":
                join = "left" if shown["zooms"] else ""
            if (button.property("state"), button.property("join")) != (state, join):
                button.setProperty("state", state)
                button.setProperty("join", join)
                button.style().unpolish(button)
                button.style().polish(button)
        self._locked.setVisible(not editing)

    def _open(self, items, pick, at, **options):
        parent = self
        if isinstance(at, QtWidgets.QWidget):
            parent = at.window()   # the button can be in the table's own window
            at = at.mapToGlobal(QtCore.QPoint(0, at.height() + 3))
        self._popup = Picker(parent, items, pick, **options)
        self._popup.open_at(at)

    def _pick_dataset(self):
        names = self.editor.datasets
        self._open([str(name) for name in names],
                   lambda index: self.editor.show_dataset(names[index]), self.buttons["dataset"],
                   current=names.index(self.editor.dataset))

    def _pick_how(self):
        options = list(SELECT)

        def pick(index):
            self.select_how = options[index]
            self.update_buttons()
            self.say(["Dragging now replaces the selection.",
                      "Dragging now adds to the selection.",
                      "Dragging now removes from the selection."][index])

        self._open(["Replace the selection", "Add to the selection", "Remove from the selection"],
                   pick, self.buttons["how"], current=options.index(self.select_how))

    def _pick_colour(self):
        choices = [None] + self.editor._data.choices
        now = next((i for i, c in enumerate(choices) if c is self.editor._data.value), None)
        self._open(["Cluster"] + [choice[0] for choice in choices[1:]],
                   lambda index: self.editor._color_with(choices[index]), self.buttons["colour"],
                   current=now)

    def _pick_scale(self):
        editor = self.editor
        reverse = (editor._scale[:-2] if editor._scale.endswith("_r") else editor._scale + "_r")
        names = editor._scale_names(SCALES)
        icons = [QtGui.QIcon(gradient(editor._scale_colors(name), 84, 14))
                 for name in [reverse, *names]]
        self._open(["Reverse"] + [scale_name(name) for name in names],
                   lambda index: editor._set_scale(names[index - 1] if index else reverse),
                   self.buttons["scale"], icons=icons,
                   current=names.index(editor._scale) + 1 if editor._scale in names else None)

    def _pick_zooms(self):
        table = self.editor._data.table
        names = [f"Graph {i + 1}:  {table.name(x)}, {table.name(y)}"
                 for i, (x, y) in enumerate(self.editor._data.views)]

        def pick(index):
            self.zoom_only = index - 1 if index else None
            self.update_buttons()
            self.say("Zooming to points or a cluster now moves "
                     + (f"only graph {index}." if index else "all graphs."))

        self._open(["All graphs"] + names, pick, self.buttons["zooms"],
                   current=0 if self.zoom_only is None else self.zoom_only + 1)

    def _pick_metrics(self):
        editor = self.editor
        names = [scorer.name for scorer in editor._data.scorers]

        def pick(index):
            if index < 2:
                editor.shown_metrics = names if index == 0 else []
            else:
                shown = set(editor.shown_metrics) ^ {names[index - 2]}
                editor.shown_metrics = [name for name in names if name in shown]

        def checked():
            shown = set(editor.shown_metrics)
            return [None, None] + [name in shown for name in names]

        self._open(["Show all", "Hide all"] + names, pick, self.buttons["metrics"],
                   checked=checked)
        self.say("Click metrics to show or hide them. Hidden ones are not calculated.")

    def _pick_default(self):
        data = self.editor._data
        clustering = shorten_middle(self.editor._clustering(data), 60)
        what = ["layout", "dataset", "clustering"]
        self._open(["The layout of the window, the lines and the metrics on show",
                    f"The graphs and the colouring, for {shorten(str(data.data_name), 60)}",
                    f"The colouring, only for {clustering}",
                    "Remove these defaults"],
                   lambda index: self.editor._save_as_default(what[index]) if index < 3
                   else self.editor._forget_defaults(), self.buttons["default"])

    def _choose_rows(self, button):
        self._open(SHOW, self.rows.set_show, button, current=self.rows.model.show)

    def toggle_table(self):
        part = self.rows_part
        if part.is_out:
            part.put_back(show=False)
        else:
            part.dock.setVisible(not part.is_shown)
            self._refit.start()
            self.update_buttons()

    def _on_part_moved(self):
        self._name_parts()
        self._refit.start()
        self._reveal.start()
        self.update_buttons()

    def _on_dragged(self, _):
        self._refit.start()

    def _is_flat(self, part):
        """Whether a part lies above or below the graphs, so that its size is a height."""
        return self.dockWidgetArea(part.dock) in (SIDES["top"], SIDES["bottom"])

    def _on_new_columns(self):
        self._sizes[self.rows_part] = self._start["table_size"]
        self._fit_table()

    def _fit_table(self):
        """Make the table as wide as its columns, up to a limit, or as the user made it."""
        rows, legend = self.rows_part, self.legend_part
        for part in (rows, legend):
            if part.is_out or not part.is_shown:
                continue
            flat, size = self._is_flat(part), self._sizes[part]
            if size is None and not flat:
                if part is rows:
                    size = min(self.rows.full_width(), round(self.width() * 0.45))
                elif not (rows.is_shown and not rows.is_out and self.dockWidgetArea(rows.dock)
                          == self.dockWidgetArea(legend.dock)):   # or it has the table's width
                    size = LEGEND_WIDTH
            if size is not None:
                most = round(0.8 * (self.height() if flat else self.width()))
                self.resizeDocks([part.dock], [min(round(size), most)],
                                 Qt.Orientation.Vertical if flat else Qt.Orientation.Horizontal)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refit.start()

    def _part_sizes(self):
        return {part: part.dock.height() if self._is_flat(part) else part.dock.width()
                for part in self._sizes}

    def event(self, event):
        # Only presses on the borders between the parts reach the window itself
        kinds = QtCore.QEvent.Type
        if event.type() == kinds.MouseButtonPress:
            self._pressed_at = self._part_sizes()
        done = super().event(event)
        if event.type() == kinds.MouseButtonRelease and self._pressed_at is not None:
            now = self._part_sizes()
            self._sizes.update({part: size for part, size in now.items()
                                if size != self._pressed_at[part]})
            self._pressed_at = None
        return done

    def appear(self):
        """Show the window, and the first time also the windows of its parts."""
        if not self._has_appeared and self._start["window_size"] == "maximized":
            self.showMaximized()
        else:
            self.show()
        self.raise_()
        self.activateWindow()
        self.setFocus()
        if not self._has_appeared:
            self._has_appeared = True
            for part, place in ((self.legend_part, "legend"), (self.rows_part, "table")):
                if self._start[place] == "window":
                    part.pop_out()

    def layout_now(self):
        """The arrangement of the window as settings, with None for what is as usual."""
        def place(part):
            if part.is_out:
                return "window"
            side = self.dockWidgetArea(part.dock)
            return part.is_shown and next(name for name in SIDES if SIDES[name] == side)

        size = [self.width(), self.height()]
        return {"table": place(self.rows_part), "legend": place(self.legend_part),
                "table_size": self._sizes[self.rows_part],
                "legend_size": self._sizes[self.legend_part],
                "window_size": "maximized" if self.isMaximized()
                else None if size == self._usual_size else size}

    def _name_parts(self):
        for part in (self.legend_part, self.rows_part):
            part.set_dataset(shorten_middle(str(self.editor._data.name), 90))

    def _reveal_rows(self):
        self.rows.view.reveal(self.editor._data.selected)

    def toggle_lines(self):
        self.editor.lines = not self.editor.lines
        self.say("Lines join each cluster's points in order of x. Highlight a cluster to make "
                 "its line stand out.   l: hide" if self.editor.lines else "Lines hidden.")

    def clear(self):
        self.editor._set_selection(np.zeros_like(self.editor._data.selected))

    def ask_save(self):
        self._come_forward()
        self._save_box = SaveDialog(self, self.editor._preview_name, self.editor._save_typed)
        self._save_box.open()
        self._save_box.edit.setFocus()

    def _come_forward(self):
        """Show this window if the key for a dialog was pressed in the window of a part."""
        if any(part.is_out and part.window.isActiveWindow()
               for part in (self.legend_part, self.rows_part)):
            self.raise_()
            self.activateWindow()

    def show_help(self):
        self._come_forward()
        self._help_box = HelpDialog(self, HELP)
        self._help_box.show()

    def picture(self):
        """The graphs without their buttons."""
        ratio = self.devicePixelRatioF()
        picture = QtGui.QPixmap(self.area.size() * ratio)
        picture.setDevicePixelRatio(ratio)
        picture.fill(QtGui.QColor(self.theme["card"]))
        painter = QtGui.QPainter(picture)
        for graph in self.graphs:
            painter.drawPixmap(graph.plot.mapTo(self.area, QtCore.QPoint(0, 0)), graph.plot.grab())
        painter.end()
        return picture

    def _pick_export(self):
        self._open(["Web page to zoom in, for any browser (.html)", "Picture (.png or .jpg)"],
                   lambda index: self._ask_picture() if index else self._ask_page(),
                   self.buttons["export"])

    def _ask_picture(self):
        self._ask_path("Save a picture of the graphs", f"{self.editor._data.data_name}.png",
                       "Pictures (*.png *.jpg)", self.editor.save_picture)

    def _ask_page(self):
        self._ask_path("Save the graphs as a web page",
                       f"{file_name(self.editor._data.name)}.html", "Web pages (*.html)",
                       self.editor.save_html)

    def _ask_path(self, title, name, kinds, save):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, title, name, kinds)
        if not path:
            return
        path = pathlib.Path(path)
        path = path if path.suffix else path.with_suffix(pathlib.Path(name).suffix)
        try:
            save(path)
        except (OSError, ValueError) as error:
            self.say(str(error))
        else:
            size = path.stat().st_size / 1e6
            self.say(f"Saved {path} ({size:.1f} MB)." if size >= 0.1 else f"Saved {path}.")

    # ---------------------------------------------------------------- scores

    def update_scores(self):
        """Show the scores, and look again soon if some are still being calculated."""
        scorers = self.editor._shown_scorers()
        self.scores.setVisible(bool(scorers))
        muted = self.theme["muted"]
        parts = []
        for scorer in scorers:
            value, notes = scorer.message()
            text = (f'<span style="color:{muted}">{html.escape(shorten(scorer.name, 30))}</span> '
                    f"<b>{html.escape(value)}</b>")
            if notes:
                text += f' <span style="color:{muted}; font-size:12px">{html.escape(notes)}</span>'
            # Only break lines between metrics
            parts.append(text.replace("  ", "&nbsp;&nbsp;") if "failed" in value
                         else _keep_together(text))
        self.scores.setText(" &nbsp; &nbsp; ".join(parts))
        if any(scorer.busy for scorer in self.editor._data.scorers):
            self._timer.start()
        else:
            self._timer.stop()

    # ------------------------------------------------------------------ text

    def say(self, message):
        self._status.setText(message)

    def say_selection(self):
        editor, data = self.editor, self.editor._data
        rows = editor.selected
        if not len(rows):
            self.say(EDIT_HINT if editor.mode == "edit" else VIEW_HINT)
        elif len(rows) == 1:
            value = ""
            if data.value is not None:
                value = f", {data.value[0]} = {data.value[1][rows[0]]:.4g}"
            self.say(f"Selected row {rows[0]}, in {describe(data.labels[rows[0]])}{value}.")
        else:
            values, counts = np.unique(data.labels[rows], return_counts=True)
            order = np.argsort(-counts)
            parts = [f"{counts[i]} in {describe(values[i])}" for i in order[:4]]
            if len(order) > 4:
                parts.append(f"{counts[order[4:]].sum()} in other clusters")
            self.say(f"Selected {len(rows)} points: {', '.join(parts)}.")

    def say_search(self, first=""):
        if not self.typed:
            self.say_selection()
            return
        label, data = int(self.typed), self.editor._data
        editing = self.editor.mode == "edit"
        exists = bool(np.any(data.labels == label))
        count = data.selected.sum() if editing else 0
        if count:
            action = f"move {count_points(count)} to {'' if exists else 'new '}cluster {label}"
        elif exists:
            action = f"{'select' if editing else 'zoom to'} cluster {label}"
        else:
            self.say(f"There is no cluster {label}.   Esc: cancel")
            return
        if exists and editing and not first:
            action += "   z: zoom to it"
        self.say(f"{first}Enter: {action}   Esc: cancel")

    # ------------------------------------------------------------------ keys

    def keyPressEvent(self, event):
        editor, key, text = self.editor, event.key(), event.text()
        control = bool(event.modifiers() & (Qt.KeyboardModifier.ControlModifier
                                            | Qt.KeyboardModifier.MetaModifier))
        shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        search = self.legend.search
        if control:
            action = {Qt.Key.Key_Z: "redo" if shift else "undo", Qt.Key.Key_Y: "redo",
                      Qt.Key.Key_S: "save"}.get(key)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            action = "enter"
        elif key == Qt.Key.Key_Escape:
            action = "escape"
        elif key == Qt.Key.Key_Backspace:
            action = "back"
        elif text and text in "0123456789":
            action = "digit"
        else:
            action = {"n": "new", "x": "noise", "u": "undo", "U": "redo",
                      "s": "save"}.get(text, text)

        if action in ("new", "noise", "undo", "redo") and editor.mode == "view":
            self.say("Labels cannot change in viewer mode. Click Edit or press e first.")
        elif action == "enter":
            if self.typed:
                self.on_number()
            self.setFocus()
        elif action == "digit":
            search.setText((self.typed + text)[:9])
        elif action == "back":
            search.setText(self.typed[:-1])
        elif action == "escape":
            self.setFocus()
            if self.tool is not None:
                self.toggle_tool(self.tool)
            elif self.typed:
                self.clear_search()
            else:
                self.clear()
        elif action == "e":
            editor.mode = "view" if editor.mode == "edit" else "edit"
        elif action == "new":
            editor.assign_new()
        elif action == "noise":
            editor.assign(NOISE)
        elif action == "undo":
            editor.undo()
        elif action == "redo":
            editor.redo()
        elif action == "save":
            self.ask_save()
        elif action == "l":
            self.toggle_lines()
        elif action == "t":
            self.toggle_table()
        elif action == "T":
            if self.rows_part.is_out:
                self.rows_part.put_back()
            else:
                self.rows_part.pop_out()
        elif action == "p":
            self.toggle_tool("pan")
        elif action == "o":
            self.toggle_tool("box")
        elif action in ("b", "h"):
            graph = self._graph_under_pointer()
            if graph is None:
                self.say(f"Point at a graph, then press {action} to "
                         f"{'undo its last zoom' if action == 'b' else 'reset its zoom'}.")
            elif action == "b":
                graph.undo_zoom()
            else:
                graph.reset_zoom()
        elif action in ("d", "D"):
            editor._next_dataset(1 if action == "d" else -1)
        elif action == "z":
            self.zoom_to_cluster()
        elif action == "Z":
            editor.zoom_to()
        elif action in ("c", "C"):
            editor._next_color(1 if action == "c" else -1)
        elif action == "?":
            self.show_help()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        self._timer.stop()
        self.legend_part.put_back()
        self.rows_part.put_back()
        self.editor._keep_unsaved()
        super().closeEvent(event)
        self.closed.emit()


def _keep_together(text):
    """Replace the spaces outside tags, so that no line breaks there."""
    parts, inside = [], False
    for character in text:
        inside = character == "<" or inside and character != ">"
        parts.append("&nbsp;" if character == " " and not inside else character)
    return "".join(parts)
