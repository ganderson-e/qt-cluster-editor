"""The smaller parts of the window: rows of buttons, lists, the legend and dialogs."""

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ._data import describe

Qt = QtCore.Qt
NEW = "new"   # the row of the legend that makes a new cluster


class Flow(QtWidgets.QLayout):
    """Puts widgets beside each other, and on a next line if the window is narrow."""

    def __init__(self, parent=None, gap=6):
        super().__init__(parent)
        self._items, self._gap = [], gap
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, index):
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index):
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._place(QtCore.QRect(0, 0, width, 0), move=False)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._place(rect, move=True)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QtCore.QSize()
        for item in self._items:
            if not item.isEmpty():
                size = size.expandedTo(item.minimumSize())
        return size

    def _place(self, rect, move):
        lines, x = [[]], 0
        for item in self._items:
            if item.isEmpty():   # hidden
                continue
            size = item.sizeHint()
            if lines[-1] and x + size.width() > rect.width():
                lines.append([])
                x = 0
            lines[-1].append((item, x, size))
            x += size.width() + self._gap
        y = 0
        for line in lines:
            high = max((size.height() for _, _, size in line), default=0)
            for item, x, size in line if move else ():
                middle = (high - size.height()) // 2
                item.setGeometry(QtCore.QRect(rect.topLeft() + QtCore.QPoint(x, y + middle), size))
            y += high + self._gap
        return y - self._gap


class Picker(QtWidgets.QFrame):
    """A list that opens at a button. Click to pick, or type to filter it."""

    def __init__(self, parent, items, pick, current=None, checked=None, icons=None, wide=0):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("popup")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self._items, self._pick, self._checked = list(items), pick, checked

        self.filter = QtWidgets.QLineEdit()
        self.filter.setPlaceholderText("Type to filter")
        self.filter.textChanged.connect(self._on_filter)
        self.filter.installEventFilter(self)
        self.list = QtWidgets.QListWidget()
        self.list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setUniformItemSizes(True)
        self.list.itemClicked.connect(self._on_item)
        for i, text in enumerate(self._items):
            item = QtWidgets.QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, i)
            if icons is not None and icons[i] is not None:
                item.setIcon(icons[i])
            self.list.addItem(item)
        if icons is not None:
            self.list.setIconSize(QtCore.QSize(84, 14))
        self._show_checks()

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.addWidget(self.filter)
        layout.addWidget(self.list)
        self.filter.setVisible(len(self._items) > 7)
        if len(self._items) <= 7:
            self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        text = max((self.fontMetrics().horizontalAdvance(item) for item in self._items), default=0)
        width = text + 60 + (92 if icons is not None else 0) + (24 if checked else 0)
        rows = min(len(self._items), 14)
        row = self.list.sizeHintForRow(0) if self._items else 20
        self.list.setFixedSize(min(max(width, 170, wide), 720), rows * row + 8)
        if current is not None:
            self.list.setCurrentRow(current)
            self.list.scrollToItem(self.list.item(current),
                                   QtWidgets.QAbstractItemView.ScrollHint.PositionAtCenter)

    def open_at(self, at):
        """Open with the top left corner here, or as near as the screen allows."""
        self.adjustSize()
        screen = QtGui.QGuiApplication.screenAt(at) or QtGui.QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        x = max(area.left(), min(at.x(), area.right() - self.width()))
        y = max(area.top(), min(at.y(), area.bottom() - self.height()))
        self.move(x, y)
        self.show()
        (self.filter if self.filter.isVisible() else self).setFocus()

    def _show_checks(self):
        if self._checked is None:
            return
        checked = self._checked()
        for i in range(self.list.count()):
            if checked[i] is not None:
                self.list.item(i).setCheckState(
                    Qt.CheckState.Checked if checked[i] else Qt.CheckState.Unchecked)

    def _on_filter(self, text):
        text = text.casefold()
        first = None
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(text not in item.text().casefold())
            if not item.isHidden() and (first is None or (
                    item.text().casefold().startswith(text)
                    and not first.text().casefold().startswith(text))):
                first = item
        self.list.setCurrentItem(first)

    def _on_item(self, item):
        index = item.data(Qt.ItemDataRole.UserRole)
        if self._checked is None:
            self.close()
            self._pick(index)
        else:   # stays open, to tick several
            self._pick(index)
            self._show_checks()

    def _step(self, by):
        row = self.list.currentRow() + by
        while 0 <= row < self.list.count():
            if not self.list.item(row).isHidden():
                self.list.setCurrentRow(row)
                return
            row += by

    def eventFilter(self, watched, event):
        if event.type() == QtCore.QEvent.Type.KeyPress and self._on_key(event):
            return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event):
        if not self._on_key(event):
            super().keyPressEvent(event)

    def _on_key(self, event):
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self.list.currentItem() is not None and not self.list.currentItem().isHidden():
                self._on_item(self.list.currentItem())
        elif key == Qt.Key.Key_Down:
            self._step(1)
        elif key == Qt.Key.Key_Up:
            self._step(-1)
        elif key == Qt.Key.Key_Escape:
            self.close()
        else:
            return False
        return True


class ColorBar(QtWidgets.QWidget):
    """The colour scale with its lowest and highest value."""

    def __init__(self, theme):
        super().__init__()
        self._theme = theme
        self._colors = np.zeros((256, 3), dtype=np.uint8)
        self._title, self._ends = "", ("", "")
        self.setFixedHeight(62)

    def set_scale(self, title, colors, low, high):
        self._title, self._colors, self._ends = title, colors, (low, high)
        self.setToolTip(f"{title}: from {low} to {high}")
        self.update()

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        width = self.width()
        metrics = painter.fontMetrics()
        painter.setPen(QtGui.QColor(self._theme["ink"]))
        painter.drawText(0, 14, metrics.elidedText(self._title, Qt.TextElideMode.ElideRight, width))
        painter.drawPixmap(QtCore.QRect(0, 22, width, 14), gradient(self._colors, 256, 1))
        painter.setPen(QtGui.QColor(self._theme["muted"]))
        low, high = self._ends
        painter.drawText(0, 52, low)
        painter.drawText(width - metrics.horizontalAdvance(high), 52, high)


def gradient(colors, width, height):
    """A picture of a colour scale from its 256 colours."""
    row = colors[np.linspace(0, 255, width).round().astype(int)]
    pixels = np.ascontiguousarray(np.broadcast_to(row, (height, width, 3)))
    image = QtGui.QImage(pixels.tobytes(), width, height, 3 * width,
                         QtGui.QImage.Format.Format_RGB888)
    return QtGui.QPixmap.fromImage(image)


def dot_icon(color, is_noise):
    """A cluster's mark, for the lists."""
    picture = QtGui.QPixmap(32, 32)
    picture.setDevicePixelRatio(2)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QtGui.QPainter(picture)
    painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    if is_noise:
        painter.setPen(QtGui.QPen(QtGui.QColor(color), 1.6))
        painter.drawLine(QtCore.QPointF(5, 5), QtCore.QPointF(11, 11))
        painter.drawLine(QtCore.QPointF(5, 11), QtCore.QPointF(11, 5))
    else:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(color))
        painter.drawEllipse(QtCore.QPointF(8, 8), 5, 5)
    painter.end()
    return QtGui.QIcon(picture)


class LegendModel(QtCore.QAbstractTableModel):
    """The clusters with their number of points."""

    def __init__(self, theme, icon):
        super().__init__()
        self._icon = icon
        self._marked = QtGui.QColor(theme["marked"])
        self.rows = []        # labels, and NEW
        blank = QtGui.QPixmap(32, 32)
        blank.setDevicePixelRatio(2)
        blank.fill(Qt.GlobalColor.transparent)
        self._blank = QtGui.QIcon(blank)
        self._counts = {}
        self._chosen = set()

    def set_rows(self, rows, counts, chosen):
        self.beginResetModel()
        self.rows, self._counts, self._chosen = rows, counts, chosen
        self.endResetModel()

    def rowCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else 2

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        label, column = self.rows[index.row()], index.column()
        roles = Qt.ItemDataRole
        if role == roles.DisplayRole:
            if label == NEW:
                return "New cluster" if column == 0 else "+"
            return describe(label) if column == 0 else f"{self._counts[label]:,}"
        if role == roles.DecorationRole and column == 0:
            return self._blank if label == NEW else self._icon(label)
        if role == roles.BackgroundRole and label in self._chosen:
            return self._marked
        if role == roles.TextAlignmentRole and column == 1:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None


class SearchBox(QtWidgets.QLineEdit):
    """For cluster numbers. Other keys keep their meaning in the window."""

    other_key = QtCore.Signal(object)

    def keyPressEvent(self, event):
        text = event.text()
        if (text and text.isprintable() and not text.isdigit()) or event.key() in (
                Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Escape):
            self.other_key.emit(event)
        else:
            super().keyPressEvent(event)


class Legend(QtWidgets.QWidget):
    """The list of clusters, with the search box and the colour scale."""

    clicked = QtCore.Signal(object)   # a label, or NEW

    def __init__(self, theme, icon):
        super().__init__()
        self.setObjectName("side")
        self.search = SearchBox()
        self.search.setPlaceholderText("Find a cluster number")
        self.search.setMaxLength(9)
        self.search.setClearButtonEnabled(True)
        self.bar = ColorBar(theme)
        self.model = LegendModel(theme, icon)
        self.view = QtWidgets.QTableView()
        self.view.setModel(self.model)
        self.view.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.view.setShowGrid(False)
        self.view.horizontalHeader().hide()
        self.view.horizontalHeader().setSectionResizeMode(
            0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.view.horizontalHeader().setSectionResizeMode(
            1, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        self.view.verticalHeader().hide()
        self.view.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Fixed)
        self.view.verticalHeader().setDefaultSectionSize(25)
        self.view.setCursor(Qt.CursorShape.PointingHandCursor)
        self.view.clicked.connect(lambda index: self.clicked.emit(self.model.rows[index.row()]))
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(4, 0, 10, 6)
        layout.addWidget(self.search)
        layout.addWidget(self.bar)
        layout.addWidget(self.view, 1)


class SaveDialog(QtWidgets.QDialog):
    """Asks what to call a version, and shows the name that it will get."""

    def __init__(self, parent, name_for, save):
        super().__init__(parent)
        self.setWindowTitle("Save your version")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setMinimumWidth(460)
        self._name_for, self._save = name_for, save
        self.edit = QtWidgets.QLineEdit()
        self.edit.setPlaceholderText("for example: merged")
        self.edit.textChanged.connect(self._preview)
        self.preview = QtWidgets.QLabel()
        self.preview.setObjectName("muted")
        self.preview.setWordWrap(True)
        buttons = QtWidgets.QDialogButtonBox()
        save_button = buttons.addButton("Save", QtWidgets.QDialogButtonBox.ButtonRole.AcceptRole)
        save_button.setDefault(True)
        buttons.addButton("Cancel", QtWidgets.QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(QtWidgets.QLabel("Name for your version, if you want one:"))
        layout.addWidget(self.edit)
        layout.addWidget(self.preview)
        layout.addWidget(buttons)
        self._preview()

    def _preview(self):
        self.preview.setText(f"It will be called {self._name_for(self.edit.text())}")

    def accept(self):
        name = self.edit.text()
        super().accept()
        self._save(name)


class HelpDialog(QtWidgets.QDialog):
    """The controls of the window."""

    def __init__(self, parent, sections):
        super().__init__(parent)
        self.setWindowTitle("Help")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        rows = []
        for title, entries in sections:
            rows.append(f'<tr><td colspan="3" style="padding-top:12px"><b>{title}</b></td></tr>')
            rows += [f'<tr><td style="padding:2px 18px 2px 0">{what}</td>'
                     f'<td style="padding:2px 18px 2px 0"><b>{key}</b></td>'
                     f'<td style="padding:2px 0">{does}</td></tr>' for what, key, does in entries]
        text = QtWidgets.QLabel(f"<table>{''.join(rows)}</table>")
        text.setContentsMargins(14, 6, 14, 14)
        text.setObjectName("card")
        area = QtWidgets.QScrollArea()
        area.setWidget(text)
        area.setWidgetResizable(True)
        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(area)
        self.resize(900, 680)
