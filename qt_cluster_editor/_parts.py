"""The parts beside the graphs, which can each have a window of their own."""

from PySide6 import QtCore, QtWidgets

Qt = QtCore.Qt


def _button(text, tip, action):
    button = QtWidgets.QToolButton()
    button.setObjectName("small")
    button.setText(text)
    button.setToolTip(tip)
    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(lambda: action())
    return button


class _OwnWindow(QtWidgets.QWidget):
    """Holds a part that was popped out. It can lie beside or behind the main window."""

    closing = QtCore.Signal()
    key = QtCore.Signal(object)   # a key that the part does not use itself

    def __init__(self, main):
        super().__init__()   # without a parent, or it would always cover the main window
        self.setObjectName("side")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setStyleSheet(main.styleSheet())
        self.setWindowIcon(main.windowIcon())
        self.back = QtWidgets.QToolButton()
        self.back.setText("Put back")
        self.back.setToolTip("Put this back in the main window. Closing this window does the same.")
        self.back.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.back.clicked.connect(self.close)
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(4, 8, 4, 4)
        layout.setSpacing(2)
        top = QtWidgets.QHBoxLayout()
        top.setContentsMargins(8, 0, 8, 0)
        top.addWidget(self.back)
        top.addStretch(1)
        layout.addLayout(top)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.setFocus()   # leave the search box
        self.key.emit(event)

    def closeEvent(self, event):
        super().closeEvent(event)
        self.closing.emit()


class Part(QtCore.QObject):
    """A panel at a side of the main window, with a title and a button to pop it out."""

    moved = QtCore.Signal()       # out or back
    key = QtCore.Signal(object)   # pressed in its own window

    def __init__(self, main, title, panel, side, width, hide=None):
        """`width()` is for its own window at first. `hide` is what a "Hide" button does."""
        super().__init__(main)
        self.main, self.title, self.panel, self.width = main, title, panel, width
        self.window = None   # kept once it was needed, so that it opens in the same place

        self.dock = QtWidgets.QDockWidget(title, main)
        self.dock.setObjectName(title)
        self.dock.setFeatures(QtWidgets.QDockWidget.DockWidgetFeature.DockWidgetMovable)
        bar = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(bar)
        row.setContentsMargins(10, 4, 8, 2)
        row.addWidget(QtWidgets.QLabel(title), 1)
        self.out_button = _button("Pop out", f"Give {title} a window of its own", self.pop_out)
        row.addWidget(self.out_button)
        if hide is not None:
            row.addWidget(_button("Hide", "The Table button shows it again (t)", hide))
        self.dock.setTitleBarWidget(bar)
        self.dock.setWidget(panel)
        main.addDockWidget(side, self.dock)

    @property
    def is_out(self):
        return self.window is not None and self.panel.window() is self.window

    @property
    def is_shown(self):
        return self.is_out or self.dock.isVisibleTo(self.main)

    def pop_out(self):
        if not self.is_out:
            if self.window is None:
                self._make_window()
            self.window.layout().addWidget(self.panel, 1)
            self.panel.show()
            self.dock.hide()
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        self.window.setFocus()
        self.moved.emit()

    def _make_window(self):
        self.window = _OwnWindow(self.main)
        self.window.closing.connect(self.put_back)
        self.window.key.connect(self.key)
        screen = self.main.screen().availableGeometry()
        margins = self.window.layout().contentsMargins()
        width = min(self.width() + margins.left() + margins.right(), round(screen.width() * 0.9))
        height = round(screen.height() * 0.75)
        at = self.main.mapToGlobal(QtCore.QPoint(60, 90)) if self.dock.isHidden() \
            else self.dock.mapToGlobal(QtCore.QPoint(24, 24))
        self.window.setGeometry(
            max(screen.left(), min(at.x(), screen.right() - width)),
            max(screen.top() + 32, min(at.y(), screen.bottom() - height)), width, height)

    def put_back(self, show=True):
        if self.is_out:
            self.dock.setWidget(self.panel)
            self.dock.setVisible(show)
            self.window.hide()
            self.moved.emit()

    def set_dataset(self, name):
        if self.window is not None:
            self.window.setWindowTitle(f"{self.title}: {name}")
