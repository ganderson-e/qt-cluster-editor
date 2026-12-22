"""The data table: every row of the dataset, sorted, searched and linked to the graphs."""

import re

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from ._data import NOISE
from ._style import palette
from ._widgets import Flow

Qt = QtCore.Qt

ROW, CLUSTER = 0, 1   # the first two columns of the table; those of the data follow
FIRST = 2
SHOW = ["All rows", "Selected points", "Changed points"]
COMPARE = {"=": np.equal, "==": np.equal, "!=": np.not_equal, "<": np.less, ">": np.greater,
           "<=": np.less_equal, ">=": np.greater_equal}


def is_missing(value):
    try:
        return value is None or bool(value != value)
    except (TypeError, ValueError):   # pandas.NA, or an array
        return type(value).__name__ == "NAType"


def as_text(value):
    """How a value looks in the table."""
    if is_missing(value):
        return ""
    if isinstance(value, (float, np.floating)):
        return f"{value:.6g}"
    if isinstance(value, np.datetime64):
        text = str(value).replace("T", " ")
        text = re.sub(r"(\.\d*?)0+$", r"\1", text).rstrip(".")
        return text.removesuffix(" 00:00:00")
    return str(value)


def sort_values(values):
    """Numbers that sort like the values of a column, with NaN for missing ones."""
    if values.dtype.kind == "f":
        return values.astype(float)
    if values.dtype.kind in "biuSU":
        return np.unique(values, return_inverse=True)[1].astype(float)
    if values.dtype.kind in "mM":
        ranks = np.unique(values, return_inverse=True)[1].astype(float)
        ranks[np.isnat(values)] = np.nan
        return ranks
    keys = [None if is_missing(value)
            else (0, float(value), "") if isinstance(value, (int, float, np.number, np.bool_))
            else (1, 0.0, str(value).casefold()) for value in values.tolist()]
    ranks = {key: rank for rank, key in enumerate(sorted(set(keys) - {None}))}
    return np.array([np.nan if key is None else ranks[key] for key in keys], dtype=float)


class Search:
    """Finds rows. A search is one or more parts joined by "and" or commas.

    A part is a condition such as `speed > 3` or `cluster = 7`, or any text or number to
    look for in every column of the data.
    """

    def __init__(self, table, labels):
        self._table, self._labels = table, labels
        self._columns = {table.name(i).casefold(): table.values(i)
                         for i in reversed(range(table.n_columns))}
        self._columns.update({table.name(i): table.values(i) for i in range(table.n_columns)})
        self._columns.update({"row": np.arange(len(labels)), "cluster": labels})

    def rows(self, text):
        """A mask of the rows that match. Raises ValueError if the text makes no sense."""
        found = np.ones(len(self._labels), dtype=bool)
        for part in re.split(r"\s+and\s+|\s*,\s*|\s*&+\s*", text.strip(), flags=re.IGNORECASE):
            if part:
                found &= self._part(part)
        return found

    def _part(self, part):
        match = re.match(r"(.+?)\s*(<=|>=|!=|==|=|<|>)\s*(.*)$", part)
        if not match:
            return self._anywhere(part)
        name, sign, wanted = match.groups()
        values = self._columns.get(name, self._columns.get(name.casefold()))
        if values is None:
            raise ValueError(f"There is no column called {name!r}")
        if not wanted:
            raise ValueError(f"Type a value after {sign}")
        return self._compare(values, name, sign, wanted.strip().strip("'\""))

    def _compare(self, values, name, sign, wanted):
        kind = values.dtype.kind
        if values is self._labels and wanted.casefold() == "noise":
            wanted = str(NOISE)
        if kind == "b" and wanted.casefold() in ("true", "false"):
            wanted = str(int(wanted.casefold() == "true"))
        if kind in "biuf":
            try:
                number = float(wanted)
            except ValueError:
                raise ValueError(f"{name} holds numbers, and {wanted!r} is not one") from None
            missing = np.isnan(values) if kind == "f" else np.zeros(len(values), dtype=bool)
            return COMPARE[sign](self._rounded(values, wanted, sign), number) & ~missing
        if kind == "M":
            try:
                moment = np.datetime64(wanted.replace(" ", "T"))
            except ValueError:
                raise ValueError("Write a date as 2026-12-31, or 2026-12-31 14:30") from None
            if sign in ("=", "==", "!="):   # the whole day, if only a day was typed
                same = values.astype(moment.dtype) == moment
                return (same if sign != "!=" else ~same) & ~np.isnat(values)
            return COMPARE[sign](values, moment)
        texts = np.array([as_text(value).casefold() for value in values.tolist()], dtype=object)
        return COMPARE[sign](texts, wanted.casefold()).astype(bool) & (texts != "")

    @staticmethod
    def _rounded(values, wanted, sign):
        """Compare with as many decimals as were typed, because the table rounds as well."""
        decimals = re.search(r"\.(\d+)$", wanted)
        if values.dtype.kind == "f" and sign in ("=", "==", "!=") and decimals:
            return np.round(values, len(decimals[1]))
        return values

    def _anywhere(self, wanted):
        found = np.zeros(len(self._labels), dtype=bool)
        try:
            number = float(wanted)
        except ValueError:
            number = None
        text = wanted.casefold()
        for i in range(self._table.n_columns):
            values = self._table.values(i)
            if values.dtype.kind in "biuf":
                if number is not None:
                    found |= self._rounded(values, wanted, "=") == number
            elif values.dtype.kind == "M":
                found |= np.char.find(np.char.replace(np.datetime_as_string(values), "T", " "),
                                      wanted) >= 0
            else:
                found |= np.fromiter((text in as_text(value).casefold()
                                      for value in values.tolist()), bool, len(values))
        return found


class RowModel(QtCore.QAbstractTableModel):
    """What the table shows. `order` holds the row numbers of the dataset, from the top down."""

    def __init__(self, theme):
        super().__init__()
        self.together = True       # keep the points of a cluster together
        self.clusters_down = False
        self.keys = []             # (column, descending), the most important first
        self.order = np.empty(0, dtype=int)
        self.data_set = None
        self.show = 0              # an entry of SHOW
        self.text = ""
        self._table = None
        self._ranks = {}
        self._marked = QtGui.QColor(theme["marked"])
        self._muted = QtGui.QColor(theme["muted"])
        self._icon = lambda label: None

    def set_icons(self, icon):
        self._icon = icon

    def set_data(self, data):
        """Show a dataset, or show it again after its labels changed."""
        new = data.table is not self._table
        self.beginResetModel() if new else self.layoutAboutToBeChanged.emit()
        self.data_set, self._table = data, data.table
        if new:
            self._ranks, self.keys, self.text = {}, [], ""
        try:
            self._arrange()
        finally:
            self.endResetModel() if new else self.layoutChanged.emit()
        return new

    def arrange(self):
        """Sort and search again. Raises ValueError for a search that makes no sense."""
        self.layoutAboutToBeChanged.emit()
        try:
            self._arrange()
        finally:
            self.layoutChanged.emit()

    def _arrange(self):
        data = self.data_set
        wanted = [None, data.selected, data.labels != data.original][self.show]
        if wanted is None:
            wanted = np.ones(len(data.labels), dtype=bool)
        if self.text.strip():
            try:
                wanted = wanted & Search(data.table, data.labels).rows(self.text)
            except ValueError:
                self.order = np.empty(0, dtype=int)
                raise
        rows = np.flatnonzero(wanted)

        levels = []   # from the most important on
        if self.together:
            levels += self._level(CLUSTER, self.clusters_down, rows)
        for column, down in self.keys:
            levels += self._level(column, down, rows)
        self.order = rows[np.lexsort([rows] + levels[::-1])]

    def _level(self, column, down, rows):
        """The sorting keys for one column: missing values, and noise, always go last."""
        if column == ROW:
            values = rows.astype(float)
        elif column == CLUSTER:
            values = self.data_set.labels[rows].astype(float)
            values[values == NOISE] = np.nan
        else:
            if column not in self._ranks:
                self._ranks[column] = sort_values(self._table.values(column - FIRST))
            values = self._ranks[column][rows]
        missing = np.isnan(values)
        return [missing, np.where(missing, 0, -values if down else values)]

    def sort_by(self, column, add):
        """What clicking a column's name does."""
        if column == CLUSTER and self.together:
            self.clusters_down = not self.clusters_down
        else:
            now = dict(self.keys)
            down = not now[column] if column in now else False
            if add and column in now:
                self.keys = [(key, down if key == column else old) for key, old in self.keys]
            elif add:
                self.keys = self.keys + [(column, down)]
            else:
                self.keys = [(column, down if self.keys and self.keys[0][0] == column else False)]
        self.arrange()

    # ----------------------------------------------------------- for Qt

    def rowCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else len(self.order)

    def columnCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() or self._table is None else FIRST + self._table.n_columns

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        roles = Qt.ItemDataRole
        row, column = int(self.order[index.row()]), index.column()
        if role == roles.DisplayRole:
            if column == ROW:
                return str(row)
            if column == CLUSTER:
                now, first = self.data_set.labels[row], self.data_set.original[row]
                text = "noise" if now == NOISE else str(now)
                if now != first:
                    text += f"  (was {'noise' if first == NOISE else first})"
                return text
            return as_text(self._table.values(column - FIRST)[row])
        if role == roles.DecorationRole and column == CLUSTER:
            return self._icon(int(self.data_set.labels[row]))
        if role == roles.BackgroundRole and self.data_set.selected[row]:
            return self._marked
        if role == roles.ForegroundRole and column == ROW:
            return self._muted
        if role == roles.TextAlignmentRole:
            number = column == ROW or column >= FIRST \
                and self._table.values(column - FIRST).dtype.kind in "iuf"
            return int(Qt.AlignmentFlag.AlignVCenter
                       | (Qt.AlignmentFlag.AlignRight if number else Qt.AlignmentFlag.AlignLeft))
        return None

    def name(self, column):
        return ["row", "cluster"][column] if column < FIRST else self._table.name(column - FIRST)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal or self._table is None:
            return None
        if role == Qt.ItemDataRole.ToolTipRole:
            return ("Click to sort. Shift + click to sort by this column after the others. "
                    "Drag to move the column.")
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        text = self.name(section)
        keys = dict(self.keys)
        if section == CLUSTER and self.together:
            return f"{text} {chr(0x25bc) if self.clusters_down else chr(0x25b2)}"
        if section in keys:
            text += f" {chr(0x25bc) if keys[section] else chr(0x25b2)}"
            if len(keys) > 1:
                text += str(list(keys).index(section) + 1)
        return text


class RowView(QtWidgets.QTableView):
    """The table itself. Clicking rows selects the points, as in the graphs."""

    picked = QtCore.Signal(object)   # row numbers of the dataset

    def __init__(self, model):
        super().__init__()
        self.setModel(model)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.verticalHeader().hide()
        self.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.Fixed)
        self.verticalHeader().setDefaultSectionSize(24)
        header = self.horizontalHeader()
        header.setSectionsMovable(True)
        header.setSectionsClickable(True)
        header.setHighlightSections(False)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self._from = self._to = None   # where in the table a selection starts and ends

    def full_width(self):
        """The width at which every column is in sight, and nothing is left over."""
        return (self.horizontalHeader().length() + self.verticalScrollBar().sizeHint().width()
                + 2 * self.frameWidth())

    def _select(self, position, keys):
        """Select the row at this place in the table, as the held keys say."""
        model = self.model()
        order = model.order
        if not len(order):
            return
        position = min(max(position, 0), len(order) - 1)
        self._to = position
        if keys & Qt.KeyboardModifier.ControlModifier:
            self._from = position
            chosen = model.data_set.selected.copy()
            chosen[order[position]] ^= True
            rows = np.flatnonzero(chosen)
        else:
            if not keys & Qt.KeyboardModifier.ShiftModifier or self._from is None:
                self._from = position
            low, high = sorted((min(self._from, len(order) - 1), position))
            rows = order[low:high + 1]
        self.picked.emit(rows)

    def mousePressEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        self.setFocus()
        if event.button() == Qt.MouseButton.LeftButton and index.isValid():
            self._select(index.row(), event.modifiers())

    def mouseMoveEvent(self, event):
        index = self.indexAt(event.position().toPoint())
        if event.buttons() & Qt.MouseButton.LeftButton and index.isValid() \
                and not event.modifiers() & Qt.KeyboardModifier.ControlModifier \
                and index.row() != self._to:
            self._select(index.row(), Qt.KeyboardModifier.ShiftModifier)

    def mouseReleaseEvent(self, event):
        pass

    def mouseDoubleClickEvent(self, event):
        pass

    def keyPressEvent(self, event):
        page = max(1, self.viewport().height() // self.rowHeight(0) - 1) if len(
            self.model().order) else 1
        steps = {Qt.Key.Key_Down: 1, Qt.Key.Key_Up: -1, Qt.Key.Key_PageDown: page,
                 Qt.Key.Key_PageUp: -page, Qt.Key.Key_Home: -10**9, Qt.Key.Key_End: 10**9}
        if event.key() in steps:
            here = -1 if self._to is None else self._to
            self._select(here + steps[event.key()],
                         event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
            self.scrollTo(self.model().index(self._to, max(0, self.columnAt(0))))
        elif event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            bar = self.horizontalScrollBar()
            bar.setValue(bar.value() + (60 if event.key() == Qt.Key.Key_Right else -60))
        else:
            event.ignore()   # the window's own keys

    def reveal(self, selected):
        """Scroll to the first of these points, unless one is in sight already."""
        places = np.flatnonzero(selected[self.model().order])
        self._from = self._to = int(places[0]) if len(places) else None
        if not len(places):
            return
        top, bottom = self.rowAt(0), self.rowAt(self.viewport().height() - 1)
        bottom = len(self.model().order) - 1 if bottom < 0 else bottom
        if not ((places >= top) & (places < max(bottom, top + 1))).any():
            self.scrollTo(self.model().index(self._to, max(0, self.columnAt(0))),
                          QtWidgets.QAbstractItemView.ScrollHint.PositionAtCenter)


class RowPanel(QtWidgets.QWidget):
    """The table with the search box and the choices above it."""

    picked = QtCore.Signal(object)
    choosing = QtCore.Signal(object)   # the "Show" button was clicked
    fitted = QtCore.Signal()           # the columns are other ones, with other widths

    def __init__(self, theme):
        super().__init__()
        self.model = RowModel(theme)
        self.view = RowView(self.model)
        self.view.picked.connect(self._on_pick)
        self._picking = False

        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search:  any text or number,  cluster = 7,  "
                                       "speed > 3 and angle < 1")
        self.search.setClearButtonEnabled(True)
        self.show_button = QtWidgets.QToolButton()
        self.show_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.show_button.setToolTip("Which points to list")
        self.show_button.clicked.connect(lambda: self.choosing.emit(self.show_button))
        self.group = QtWidgets.QCheckBox("Keep clusters together")
        self.group.setPalette(palette(theme))
        self.group.setChecked(True)
        self.group.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.group.setToolTip("Sort within each cluster, instead of the whole table at once")
        self.count = QtWidgets.QLabel()
        self.count.setObjectName("muted")
        self.problem = QtWidgets.QLabel()   # what is wrong with the search
        self.problem.setWordWrap(True)
        self.problem.hide()

        # Search once the typing pauses
        self._wait = QtCore.QTimer(self, singleShot=True, interval=250)
        self._wait.timeout.connect(self._on_search)
        self.search.textChanged.connect(lambda: self._wait.start())
        self.search.returnPressed.connect(self._on_search)
        self.group.toggled.connect(self._on_group)
        self.view.horizontalHeader().sectionClicked.connect(self._on_header)
        self.view.horizontalHeader().sectionResized.connect(self._hug)

        choices = Flow(gap=8)
        choices.addWidget(self.show_button)
        choices.addWidget(self.group)
        choices.addWidget(self.count)
        table = QtWidgets.QHBoxLayout()   # with nothing but the page beside a narrow table
        table.addWidget(self.view, 1)
        table.addStretch(0)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(6)
        layout.addWidget(self.search)
        layout.addWidget(self.problem)
        layout.addLayout(choices)
        layout.addLayout(table, 1)

    def set_data(self, data):
        """Show a dataset, or its new labels."""
        self._say("")
        try:
            is_new = self.model.set_data(data)
        except ValueError as error:   # an earlier search, for columns that are still there
            self._say(str(error))
            is_new = False
        if is_new:
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
            self._fit_columns()
        self._tell()
        self.view.viewport().update()

    def _fit_columns(self):
        """Make each column as wide as its name and first rows need."""
        metrics = self.view.fontMetrics()
        rows = range(min(60, self.model.rowCount()))
        for column in range(self.model.columnCount()):
            texts = [self.model.name(column) + "  \u25b2 1"]
            texts += [self.model.data(self.model.index(row, column)) for row in rows]
            width = max(metrics.horizontalAdvance(text) for text in texts) + 28
            self.view.setColumnWidth(column, min(max(width, 70) + 24 * (column == CLUSTER), 320))
        self._hug()
        self.fitted.emit()

    def _hug(self):
        self.view.setMaximumWidth(self.view.full_width())

    def full_width(self):
        """The width of the panel at which the table just fits."""
        margins = self.layout().contentsMargins()
        return self.view.full_width() + margins.left() + margins.right()

    def selection_changed(self):
        """The selection is another one, from anywhere in the window."""
        if self.model.show == 1:
            self._again()
        if not self._picking:
            self.view.reveal(self.model.data_set.selected)
        self.view.viewport().update()

    def set_show(self, index):
        self.model.show = index
        self._again()

    def _on_pick(self, rows):
        self._picking = True
        try:
            self.picked.emit(rows)
        finally:
            self._picking = False

    def _on_search(self):
        self._wait.stop()
        if self.search.text() != self.model.text:
            self.model.text = self.search.text()
            self._again()

    def _on_group(self, on):
        self.model.together = on
        self._again()

    def _on_header(self, column):
        held = QtWidgets.QApplication.keyboardModifiers()
        self.sort_by(column, bool(held & Qt.KeyboardModifier.ShiftModifier))

    def sort_by(self, column, add=False):
        try:
            self.model.sort_by(column, add)
        except ValueError:
            pass   # the message about the search is already there
        self.view.scrollToTop()

    def _again(self):
        self._say("")
        try:
            self.model.arrange()
        except ValueError as error:
            self._say(str(error))
        self._tell()

    def _say(self, problem):
        self.problem.setText(problem)
        self.problem.setVisible(bool(problem))

    def _tell(self):
        shown, total = len(self.model.order), len(self.model.data_set.labels)
        self.count.setText(f"{total:,} rows" if shown == total
                           else f"{shown:,} of {total:,} rows")
        self.show_button.setText(f"Show: {SHOW[self.model.show].lower()}  \u25be")
