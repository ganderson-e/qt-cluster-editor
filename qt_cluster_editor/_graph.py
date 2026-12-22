"""One graph: the points of two columns, with the mouse actions on them."""

import html
import time

import numpy as np
import pyqtgraph as pg
from matplotlib.path import Path
from PySide6 import QtCore, QtGui, QtWidgets

from ._marks import Lines, Marks

Qt = QtCore.Qt

CLICK_RADIUS = 10    # pixels: how close a click or the pointer must be to a point
SCROLL_PAUSE = 1.0   # seconds: turning the wheel again within this is the same zoom action
MAX_STEPS = 200      # zoom actions to remember


class ColumnAxis(pg.DateAxisItem):
    """An axis for numbers or dates. Clicking its name picks another column."""

    clicked = QtCore.Signal()

    def __init__(self, side):
        self.is_date = False
        super().__init__(side, utcOffset=0)
        self.enableAutoSIPrefix(False)
        self.label.setCursor(Qt.CursorShape.PointingHandCursor)

    def tickValues(self, low, high, size):
        kind = pg.DateAxisItem if self.is_date else pg.AxisItem
        return kind.tickValues(self, low, high, size)

    def tickStrings(self, values, scale, spacing):
        kind = pg.DateAxisItem if self.is_date else pg.AxisItem
        return kind.tickStrings(self, values, scale, spacing)

    def linkToView(self, view):
        pg.AxisItem.linkToView(self, view)   # without the limits that dates would set

    def set_name(self, name, color):
        self.setLabel(html.escape(name) + " \u25be", color=color)

    def mouseClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton \
                and self.label.sceneBoundingRect().contains(event.scenePos()):
            event.accept()
            self.clicked.emit()


class DataView(pg.ViewBox):
    """The area with the points. Turns the mouse into selecting, panning and zooming."""

    lassoed = QtCore.Signal(object, object)   # corners in pixels, the keys held
    clicked = QtCore.Signal(object, object)   # position in pixels, the keys held
    moving = QtCore.Signal(str)               # the user is about to change the zoom

    def __init__(self, ink):
        super().__init__(enableMenu=False)
        self.tool = None   # "pan", "box" or None to select
        self.disableAutoRange()
        self._trail = []
        self._outline = QtWidgets.QGraphicsPathItem(self)
        pen = QtGui.QPen(QtGui.QColor(ink), 1.2, Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        self._outline.setPen(pen)
        self._outline.setZValue(1000)

    def wheelEvent(self, event, axis=None):
        self.moving.emit("wheel")
        super().wheelEvent(event, axis)

    def mouseClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.tool is None:
            event.accept()
            self.clicked.emit(event.pos(), event.modifiers())

    def mouseDragEvent(self, event, axis=None):
        event.accept()
        button = event.button()
        left, right = Qt.MouseButton.LeftButton, Qt.MouseButton.RightButton
        if axis is None and self.tool == "box" and button in (left, right):
            self._drag_box(event, zoom_out=button == right)
        elif axis is None and self.tool is None and button == left:
            self._drag_lasso(event)
        else:   # the middle button pans, the right one stretches
            if event.isStart():
                self.moving.emit("drag")
            super().mouseDragEvent(event, axis)

    def _drag_lasso(self, event):
        if event.isStart():
            self._trail = [event.buttonDownPos()]
        self._trail.append(event.pos())
        path = QtGui.QPainterPath()
        path.addPolygon(QtGui.QPolygonF([QtCore.QPointF(point) for point in self._trail]))
        if event.isFinish():
            corners, self._trail = self._trail, []
            self._outline.setPath(QtGui.QPainterPath())
            self.lassoed.emit(corners, event.modifiers())
        else:
            self._outline.setPath(path)

    def _drag_box(self, event, zoom_out):
        box = QtCore.QRectF(event.buttonDownPos(), event.pos()).normalized()
        box = box.intersected(self.rect())
        path = QtGui.QPainterPath()
        if not event.isFinish():
            path.addRect(box)
        self._outline.setPath(path)
        if not event.isFinish() or box.width() < 3 or box.height() < 3:
            return
        self.moving.emit("box")
        area = self.childGroup.mapRectFromParent(box)
        if zoom_out:   # what is on show now shrinks into the box
            now = self.viewRect()
            wide, high = now.width() / area.width(), now.height() / area.height()
            area = QtCore.QRectF(now.x() - (area.x() - now.x()) * wide,
                                 now.y() - (area.y() - now.y()) * high,
                                 now.width() * wide, now.height() * high)
        self.setRange(area, padding=0)

    def cancel(self):
        """Forget a selection that was being drawn."""
        self._outline.setPath(QtGui.QPainterPath())


class Plot(pg.PlotWidget):
    """pyqtgraph's widget, which also says when the pointer leaves it."""

    left = QtCore.Signal()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.left.emit()


class Graph(QtWidgets.QFrame):
    """A graph with the buttons above it."""

    selecting = QtCore.Signal(object, object)   # a mask of the points hit, the keys held
    pointed = QtCore.Signal(object)             # the row under the pointer, or None
    pick_column = QtCore.Signal(int, object)    # 0 for x or 1 for y, where to open the list
    removing = QtCore.Signal()
    zoomed = QtCore.Signal()
    failed = QtCore.Signal(str)

    def __init__(self, theme, use_card, dot_size):
        super().__init__()
        self.setObjectName("graph")
        self._theme = theme
        self.steps = []         # the views to go back to, each ((x0, x1), (y0, y1))
        self._last_move = ("", 0)
        self.home = ((0, 1), (0, 1))
        self.points = np.empty((0, 2))
        self._hovered = None

        self.view = DataView(theme["ink"])
        self.axes = [ColumnAxis("bottom"), ColumnAxis("left")]
        self.plot = Plot(viewBox=self.view, background=theme["card"],
                         axisItems={"bottom": self.axes[0], "left": self.axes[1]})
        self.plot.useOpenGL(use_card)
        self.plot.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.plot.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.plot.hideButtons()
        for axis in self.axes:
            axis.setPen(theme["faint"])
            axis.setTextPen(theme["muted"])
            axis.setZValue(-200)   # the grid goes behind the points
        self.plot.showGrid(x=True, y=True, alpha=0.12)

        self.dots = Marks(dot_size)
        self.rings = Marks(dot_size + 4)
        self.lines = Lines()
        for item, depth in ((self.lines, 1), (self.dots, 2), (self.rings, 3)):
            item.setZValue(depth)
            item.failed.connect(self.failed)
            self.plot.addItem(item)
        ink = QtGui.QColor(theme["ink"])
        self._ring_palette = np.array([[ink.red(), ink.green(), ink.blue(), 2]], dtype=np.uint8)

        self.undo_button = self._button("Undo zoom", "Take back the last zoom or pan of this "
                                        "graph (b)", self.undo_zoom)
        self.reset_button = self._button("Reset zoom", "Show all of this graph again (h)",
                                         self.reset_zoom)
        self.remove_button = self._button("Remove", "Remove this graph", self.removing.emit)
        head = QtWidgets.QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 0)
        head.addWidget(self.remove_button)
        head.addStretch()
        head.addWidget(self.undo_button)
        head.addWidget(self.reset_button)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(4)
        layout.addLayout(head)
        layout.addWidget(self.plot, 1)

        self._tip = QtWidgets.QLabel(self.plot)
        self._tip.setObjectName("tip")
        self._tip.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._tip.hide()

        for side, axis in enumerate(self.axes):
            axis.clicked.connect(lambda side=side: self.pick_column.emit(side, self._below(side)))
        self.view.lassoed.connect(self._on_lasso)
        self.view.clicked.connect(self._on_click)
        self.view.moving.connect(self.note_view)
        self.view.sigRangeChanged.connect(self._on_range)
        self.plot.sceneObj.sigMouseMoved.connect(self._on_move)
        self.plot.left.connect(lambda: self._point_at(None))

    def _button(self, text, tip, action):
        button = QtWidgets.QToolButton()
        button.setObjectName("small")
        button.setText(text)
        button.setToolTip(tip)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(lambda: action())
        return button

    def _below(self, side):
        """Where on the screen to open the list of columns for an axis."""
        label = self.axes[side].label
        box = self.plot.mapFromScene(label.sceneBoundingRect()).boundingRect()
        return self.plot.viewport().mapToGlobal(box.topLeft() if side == 0 else box.topRight())

    # --------------------------------------------------------------- content

    def set_columns(self, names, values, zoom=None):
        """Show two columns. `zoom` is what `zoom_state` returned for them, if anything."""
        columns = []
        for axis, name, column in zip(self.axes, names, values):
            axis.is_date = column.dtype.kind == "M"
            axis.set_name(name, self._theme["ink"])
            axis.picture = None
            if axis.is_date:
                missing = np.isnat(column)
                column = column.astype("datetime64[us]").astype(np.int64) / 1e6
                column[missing] = np.nan
            columns.append(np.asarray(column, dtype=float))
        self.points = np.column_stack(columns)
        self._usable = np.isfinite(self.points).all(axis=1)
        self.home = self._around(self._usable, 1.1)
        self._point_at(None)
        if zoom is None:
            self.steps = []
            self._show(self.home)
        else:
            now, self.steps = zoom
            self._show(now)
        self.update_buttons()

    def zoom_state(self):
        return self._now(), list(self.steps)

    def draw_dots(self, look, palette, order):
        """Colour the points. The rows in `order` are drawn from the first to the last."""
        rows = order[self._usable[order]]
        self.dots.set_points(self.points[rows])
        self.dots.set_look(look[rows], palette)

    def draw_rings(self, selected):
        points = self.points[selected & self._usable]
        self.rings.set_points(points)
        self.rings.set_look(np.zeros(len(points), dtype=int), self._ring_palette)

    def draw_lines(self, clusters, colors):
        """Join each cluster's points in order of x. `clusters` has a mask or rows for each."""
        lines = []
        for rows in clusters:
            points = self.points[rows][self._usable[rows]]
            lines.append(points[np.lexsort((points[:, 1], points[:, 0]))])
        self.lines.set_lines(lines, colors)

    # ----------------------------------------------------------------- mouse

    def _scale(self):
        """Pixels per unit of the data, for x and y."""
        t = self.view.childGroup.transform()
        return np.array([t.m11(), t.m22()]), np.array([t.dx(), t.dy()])

    def _pixels(self):
        scale, shift = self._scale()
        return self.points * scale + shift

    def _on_lasso(self, corners, keys):
        path = Path([(point.x(), point.y()) for point in corners])
        self.selecting.emit(path.contains_points(self._pixels()) & self._usable, keys)

    def _on_click(self, at, keys):
        hit = np.zeros(len(self.points), dtype=bool)
        row = self.nearest(at)
        if row is not None:
            hit[row] = True
        self.selecting.emit(hit, keys)

    def nearest(self, at):
        """The row of the point closest to a pixel, or None if none is near."""
        if not self._usable.any():
            return None
        distance = np.hypot(*(self._pixels() - [at.x(), at.y()]).T)
        row = int(np.nanargmin(distance))
        return row if distance[row] <= CLICK_RADIUS else None

    def _on_move(self, at):
        busy = QtWidgets.QApplication.mouseButtons() != Qt.MouseButton.NoButton
        inside = self.view.sceneBoundingRect().contains(at)
        self._point_at(None if busy or not inside else self.nearest(self.view.mapFromScene(at)))

    def _point_at(self, row):
        if row != self._hovered:
            self._hovered = row
            self.pointed.emit(row)

    def show_tip(self, text):
        """Show a text beside the point under the pointer."""
        if self._hovered is None or not text:
            self._tip.hide()
            return
        self._tip.setText(text)
        self._tip.adjustSize()
        scale, shift = self._scale()
        at = self.view.mapToScene(QtCore.QPointF(*(self.points[self._hovered] * scale + shift)))
        x, y = at.x() + 12, at.y() - 12 - self._tip.height()
        if x + self._tip.width() > self.plot.width():
            x = at.x() - 12 - self._tip.width()
        self._tip.move(round(max(0, x)), round(y if y >= 0 else at.y() + 12))
        self._tip.show()

    def set_tool(self, tool):
        self.view.tool = tool
        self.view.cancel()
        self.view.setCursor({"pan": Qt.CursorShape.OpenHandCursor,
                             "box": Qt.CursorShape.CrossCursor}.get(tool,
                                                                    Qt.CursorShape.ArrowCursor))

    # ------------------------------------------------------------------ zoom

    def _now(self):
        x, y = self.view.viewRange()
        return tuple(x), tuple(y)

    def _show(self, area):
        self.view.setRange(xRange=area[0], yRange=area[1], padding=0, disableAutoRange=True)

    def _around(self, rows, room, least=0.0):
        """The area with these points. `room` is its size compared with theirs."""
        points = self.points[rows & self._usable]
        if not len(points):
            return (0.0, 1.0), (0.0, 1.0)
        low, high = points.min(axis=0), points.max(axis=0)
        half = np.maximum((high - low) * room, least) / 2
        middle = (low + high) / 2
        half = np.where(half > 0, half, np.maximum(np.abs(middle) * 0.05, 0.5))
        return tuple(zip((middle - half).tolist(), (middle + half).tolist()))

    def _same(self, a, b):
        size = np.ptp(self.home, axis=1)[:, None]
        return bool(np.all(np.abs(np.subtract(a, b)) < 1e-6 * np.minimum(size, np.ptp(
            a, axis=1)[:, None])))

    def note_view(self, kind=""):
        """Remember what is on show, to go back to. Turning the wheel on is one action."""
        last, when = self._last_move
        self._last_move = (kind, time.monotonic())
        if kind == "wheel" == last and time.monotonic() - when < SCROLL_PAUSE:
            return
        self.steps = self.steps[-MAX_STEPS:] + [self._now()]

    def zoom_to(self, rows):
        """Zoom to these points, with a margin. Returns whether there are any."""
        if not (rows & self._usable).any():
            return False
        self.note_view()
        self._show(self._around(rows, 1.2, least=np.ptp(self.home, axis=1) * 0.05))
        return True

    def undo_zoom(self):
        """Take back the last zoom or pan. Returns whether there was one."""
        now = self._now()
        while self.steps:
            step = self.steps.pop()
            if not self._same(step, now):
                self._last_move = ("", 0)
                self._show(step)
                self.update_buttons()
                return True
        self.update_buttons()
        return False

    def reset_zoom(self):
        if self.is_zoomed:
            self.note_view()
            self._show(self.home)

    @property
    def is_zoomed(self):
        return not self._same(self._now(), self.home)

    def _on_range(self, *_):
        self._tip.hide()
        self.update_buttons()
        self.zoomed.emit()

    def update_buttons(self):
        now = self._now()
        self.undo_button.setEnabled(any(not self._same(step, now) for step in self.steps))
        self.reset_button.setEnabled(self.is_zoomed)
