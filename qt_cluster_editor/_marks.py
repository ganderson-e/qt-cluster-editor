"""Draw many dots, crosses, rings and lines quickly, on the graphics card or the processor.

pyqtgraph's own scatter plot is drawn by the processor, also in an OpenGL window. The items
here keep the points in the graphics card's memory instead, so that zooming only sends it a
new position of the view. Without a graphics card they are painted with ready-made pictures
of each dot.
"""

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtOpenGL, QtOpenGLWidgets
from pyqtgraph.Qt.internals import PrimitiveArray

Qt = QtCore.Qt

DOT, CROSS, RING = 0, 1, 2   # the shapes

# OpenGL's own names and numbers
GL_POINTS, GL_TRIANGLES = 0x0000, 0x0004
GL_UNSIGNED_BYTE, GL_FLOAT = 0x1401, 0x1406
GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_BLEND = 0x0302, 0x0303, 0x0BE2
GL_RENDERER = 0x1F01
GL_PROGRAM_POINT_SIZE, GL_POINT_SPRITE = 0x8642, 0x8861

# OpenGL drivers that draw with the processor
SOFTWARE = ("llvmpipe", "softpipe", "swiftshader", "gdi generic", "basic render",
            "software", "swrast", "warp")

MARK_VERTEX = """
attribute highp vec2 position;
attribute lowp vec4 look;
uniform highp mat4 transform;
uniform highp float size;
varying lowp vec3 color;
varying lowp float shape;
void main() {
    gl_Position = transform * vec4(position, 0.0, 1.0);
    gl_PointSize = size;
    color = look.rgb;
    shape = look.a * 255.0;
}
"""

# `size` is the width of the square that a mark is drawn in, in pixels, `radius` that of the
# mark, and `stroke` half the width of the lines of crosses and rings.
MARK_FRAGMENT = """
uniform highp float size;
uniform highp float radius;
uniform highp float stroke;
varying lowp vec3 color;
varying lowp float shape;
void main() {
    highp vec2 at = (gl_PointCoord - 0.5) * size;
    highp float outside;
    if (shape < 0.5) {
        outside = length(at) - radius;
    } else if (shape < 1.5) {
        highp float line = abs(abs(at.x) - abs(at.y)) * 0.7071 - stroke;
        outside = max(line, max(abs(at.x), abs(at.y)) - radius * 0.8 - stroke * 0.7);
    } else {
        outside = abs(length(at) - radius) - stroke;
    }
    highp float cover = clamp(0.5 - outside, 0.0, 1.0);
    if (cover <= 0.0) discard;
    gl_FragColor = vec4(color, cover);
}
"""

# Each piece of a line is a rectangle, because many drivers only draw thin lines. `corner`
# says which end of the piece a vertex belongs to and on which side of it.
LINE_VERTEX = """
attribute highp vec2 position;
attribute highp vec2 other;
attribute highp vec2 corner;
attribute lowp vec4 look;
uniform highp mat4 transform;
uniform highp vec2 viewport;
uniform highp float width;
varying lowp vec4 color;
varying highp float across;
void main() {
    highp vec4 here = transform * vec4(position, 0.0, 1.0);
    highp vec4 there = transform * vec4(other, 0.0, 1.0);
    highp vec2 along = (there.xy - here.xy) * viewport * corner.x;
    highp float far = length(along);
    along = far > 0.0 ? along / far : vec2(1.0, 0.0);
    highp float half_width = 0.5 * width * (look.a > 0.95 ? 2.0 : 1.0) + 0.5;
    across = corner.y * half_width;
    here.xy += vec2(-along.y, along.x) * across * 2.0 / viewport;
    gl_Position = here;
    color = look;
}
"""

LINE_FRAGMENT = """
uniform highp float width;
varying lowp vec4 color;
varying highp float across;
void main() {
    highp float half_width = 0.5 * width * (color.a > 0.95 ? 2.0 : 1.0);
    highp float cover = clamp(half_width + 0.5 - abs(across), 0.0, 1.0);
    gl_FragColor = vec4(color.rgb, color.a * cover);
}
"""


def graphics_card():
    """The name of the graphics card that can draw here, or None and why there is none."""
    context = QtGui.QOpenGLContext()
    if not context.create():
        return None, "OpenGL is not available"
    surface = QtGui.QOffscreenSurface()
    surface.setFormat(context.format())
    surface.create()
    if not surface.isValid() or not context.makeCurrent(surface):
        return None, "OpenGL could not start"
    try:
        functions = context.functions()
        name = str(functions.glGetString(GL_RENDERER) or "")
        version = context.format().version()
    finally:
        context.doneCurrent()
    if any(word in name.lower() for word in SOFTWARE):
        return None, f"only a software driver was found ({name})"
    if version < (2, 0):
        return None, f"{name or 'the graphics card'} only has OpenGL {version[0]}.{version[1]}"
    return name or "graphics card", ""


class _Buffers:
    """What an item keeps in the graphics card's memory."""

    def __init__(self, widget, key, vertex, fragment, layout):
        self.widget = widget
        self.context = widget.context()
        self.is_new = True
        self.layout = layout   # (attribute, buffer, type, offset, count, stride)
        self.program = widget.retrieveProgram(key)
        if self.program is None:
            self.program = QtOpenGL.QOpenGLShaderProgram()
            kinds = QtOpenGL.QOpenGLShader.ShaderTypeBit
            version = "" if self.context.isOpenGLES() else "#version 120\n"
            for kind, source in ((kinds.Vertex, vertex), (kinds.Fragment, fragment)):
                if not self.program.addShaderFromSourceCode(kind, version + source):
                    raise RuntimeError(self.program.log())
            for location, (name, *_) in enumerate(layout):
                self.program.bindAttributeLocation(name, location)
            if not self.program.link():
                raise RuntimeError(self.program.log())
            widget.storeProgram(key, self.program)
        self.buffers = {name: QtOpenGL.QOpenGLBuffer(QtOpenGL.QOpenGLBuffer.Type.VertexBuffer)
                        for name in dict.fromkeys(row[1] for row in layout)}
        for buffer in self.buffers.values():
            if not buffer.create():
                raise RuntimeError("The graphics card has no room for the points.")

    def write(self, name, array):
        buffer = self.buffers[name]
        buffer.bind()
        array = np.ascontiguousarray(array)
        buffer.allocate(array.tobytes(), array.nbytes)
        buffer.release()

    def bind(self):
        self.program.bind()
        for location, (_, name, kind, offset, count, stride) in enumerate(self.layout):
            self.buffers[name].bind()
            self.program.enableAttributeArray(location)
            self.program.setAttributeBuffer(location, kind, offset, count, stride)
            self.buffers[name].release()

    def release(self):
        for location in range(len(self.layout)):
            self.program.disableAttributeArray(location)
        self.program.release()


class _Item(pg.GraphicsObject):
    """Shared by the marks and the lines."""

    failed = QtCore.Signal(str)   # the graphics card could not draw this

    KEY = VERTEX = FRAGMENT = LAYOUT = None

    def __init__(self):
        super().__init__()
        self._buffers = None
        self._stale = set()    # which arrays the graphics card does not have yet
        self._bounds = QtCore.QRectF()
        self._centre = np.zeros(2)
        self._gave_up = False
        self._picture = None   # what the processor drew last, and for which view

    def viewTransformChanged(self):
        super().viewTransformChanged()
        self.prepareGeometryChange()
        self._bounds = QtCore.QRectF(self.viewRect())

    def boundingRect(self):
        return self._bounds

    def paint(self, painter, option, widget):
        if not len(self):
            return
        if isinstance(widget, QtOpenGLWidgets.QOpenGLWidget) and not self._gave_up:
            painter.beginNativePainting()
            try:
                self._paint_card(widget)
            except Exception as error:   # carry on with the processor
                self._gave_up = True
                self.failed.emit(str(error))
            finally:
                painter.endNativePainting()
        else:
            self._paint_picture(painter, widget)

    def _paint_picture(self, painter, widget):
        """Draw with the processor, or again show what it drew if nothing has changed.

        Without this, a lasso or a label at the pointer would draw every point again.
        """
        if widget is None:   # not a window: a picture file, for example
            self._paint_processor(painter)
            return
        t, ratio = painter.transform(), widget.devicePixelRatioF()
        key = (t.m11(), t.m22(), t.dx(), t.dy(), widget.width(), widget.height(), ratio)
        if self._picture is None or self._picture[0] != key:
            picture = QtGui.QPixmap(round(widget.width() * ratio), round(widget.height() * ratio))
            picture.setDevicePixelRatio(ratio)
            picture.fill(Qt.GlobalColor.transparent)
            inner = QtGui.QPainter(picture)
            inner.setTransform(t)
            self._paint_processor(inner)
            inner.end()
            self._picture = (key, picture)
        painter.save()
        painter.resetTransform()
        painter.drawPixmap(0, 0, self._picture[1])
        painter.restore()

    def _changed(self):
        self._picture = None
        self.update()

    def _start(self, widget):
        """Get the graphics card ready to draw this item."""
        if self._buffers is None or self._buffers.context is not widget.context():
            self._buffers = _Buffers(widget, self.KEY, self.VERTEX, self.FRAGMENT, self.LAYOUT)
            self._stale = set(self._buffers.buffers)
        for name in self._stale:
            self._buffers.write(name, self._array(name))
        self._stale = set()

        # Coordinates go in as 32 bits, relative to the centre of the data
        projection = QtGui.QMatrix4x4()
        projection.ortho(QtCore.QRectF(widget.rect()))
        to_scene = QtGui.QTransform(self.sceneTransform())
        to_scene.translate(*self._centre)
        functions = widget.getFunctions()
        widget.setViewboxClip(self.getViewBox())
        functions.glEnable(GL_BLEND)
        functions.glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA,
                                      1, GL_ONE_MINUS_SRC_ALPHA)
        self._buffers.bind()
        self._set("transform", projection * QtGui.QMatrix4x4(to_scene))
        return functions

    def _set(self, name, value):
        program = self._buffers.program
        if isinstance(value, float):
            program.setUniformValue1f(program.uniformLocation(name), value)
        else:
            program.setUniformValue(program.uniformLocation(name), value)


class Marks(_Item):
    """Dots, crosses and rings, each with a fixed size in pixels."""

    KEY, VERTEX, FRAGMENT = "cluster marks", MARK_VERTEX, MARK_FRAGMENT
    LAYOUT = [("position", "position", GL_FLOAT, 0, 2, 0),
              ("look", "look", GL_UNSIGNED_BYTE, 0, 4, 0)]

    def __init__(self, diameter, stroke=1.2):
        super().__init__()
        self.diameter, self.stroke = diameter, stroke
        self._points = np.empty((0, 2))
        self._look = np.empty(0, dtype=int)
        self._palette = np.empty((0, 4), dtype=np.uint8)
        self._sprites = None   # (pixel ratio, picture with one mark per palette entry, its cell)
        self._fragments = PrimitiveArray(QtGui.QPainter.PixmapFragment, 10)

    def __len__(self):
        return len(self._points)

    def set_diameter(self, diameter):
        if diameter != self.diameter:
            self.diameter, self._sprites = diameter, None
            self._changed()

    def set_points(self, points):
        """Set the positions, an (n, 2) array without gaps. Call `set_look` after it."""
        self._points = points
        self._centre = (points.min(axis=0) + points.max(axis=0)) / 2 if len(points) else np.zeros(2)
        self._stale.add("position")

    def set_look(self, look, palette):
        """`palette` has a row (red, green, blue, shape) of bytes; `look` is each point's row."""
        self._look = look
        self._stale.add("look")
        if not np.array_equal(palette, self._palette):
            self._palette = palette
            self._sprites = None
        self._changed()

    def _array(self, name):
        if name == "position":
            return (self._points - self._centre).astype(np.float32)
        return self._palette[self._look]

    def _paint_card(self, widget):
        functions = self._start(widget)
        ratio = widget.devicePixelRatioF()
        if not self._buffers.context.isOpenGLES():
            functions.glEnable(GL_PROGRAM_POINT_SIZE)
            if self._buffers.context.format().profile() != \
                    QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile:
                functions.glEnable(GL_POINT_SPRITE)
        self._set("radius", self.diameter / 2 * ratio)
        self._set("stroke", self.stroke / 2 * ratio)
        self._set("size", (self.diameter + 2 * self.stroke) * ratio + 2)
        functions.glDrawArrays(GL_POINTS, 0, len(self))
        self._buffers.release()

    def _paint_processor(self, painter):
        ratio = painter.device().devicePixelRatioF()
        if self._sprites is None or self._sprites[0] != ratio:
            self._sprites = (ratio, *self._draw_sprites(ratio))
        _, picture, cell, columns = self._sprites

        view = self.viewRect()
        inside = ((self._points[:, 0] >= view.left()) & (self._points[:, 0] <= view.right())
                  & (self._points[:, 1] >= view.top()) & (self._points[:, 1] <= view.bottom()))
        look = self._look
        points = self._points
        if not inside.all():
            points, look = points[inside], look[inside]
        t = painter.transform()
        painter.save()
        painter.resetTransform()
        self._fragments.resize(len(points))
        fragments = self._fragments.ndarray()
        fragments[:, 0] = points[:, 0] * t.m11() + t.dx()
        fragments[:, 1] = points[:, 1] * t.m22() + t.dy()
        fragments[:, 2] = look % columns * cell
        fragments[:, 3] = look // columns * cell
        fragments[:, 4:6] = cell
        fragments[:, 6:10] = 1 / ratio, 1 / ratio, 0, 1
        painter.drawPixmapFragments(*self._fragments.drawargs(), picture)
        painter.restore()

    def _draw_sprites(self, ratio):
        """One picture that holds every entry of the palette as a mark."""
        cell = int(np.ceil((self.diameter + 2 * self.stroke + 2) * ratio))
        columns = max(1, min(len(self._palette), 32))
        rows = -(-len(self._palette) // columns)
        picture = QtGui.QPixmap(columns * cell, max(1, rows) * cell)
        picture.fill(Qt.GlobalColor.transparent)
        painter = QtGui.QPainter(picture)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        radius = self.diameter / 2 * ratio
        for i, (red, green, blue, shape) in enumerate(self._palette.tolist()):
            color = QtGui.QColor(red, green, blue)
            painter.resetTransform()
            painter.translate((i % columns + 0.5) * cell, (i // columns + 0.5) * cell)
            painter.setPen(Qt.PenStyle.NoPen if shape == DOT
                           else QtGui.QPen(color, self.stroke * ratio))
            painter.setBrush(color if shape == DOT else Qt.BrushStyle.NoBrush)
            if shape == CROSS:
                reach = radius * 0.8
                painter.drawLine(QtCore.QPointF(-reach, -reach), QtCore.QPointF(reach, reach))
                painter.drawLine(QtCore.QPointF(-reach, reach), QtCore.QPointF(reach, -reach))
            else:
                painter.drawEllipse(QtCore.QPointF(0, 0), radius, radius)
        painter.end()
        return picture, cell, columns


class Lines(_Item):
    """One line per cluster. Highlighted ones are opaque and drawn twice as wide."""

    KEY, VERTEX, FRAGMENT = "cluster lines", LINE_VERTEX, LINE_FRAGMENT
    LAYOUT = [("position", "shape", GL_FLOAT, 0, 2, 24),
              ("other", "shape", GL_FLOAT, 8, 2, 24),
              ("corner", "shape", GL_FLOAT, 16, 2, 24),
              ("look", "look", GL_UNSIGNED_BYTE, 0, 4, 0)]

    def __init__(self, width=1.0):
        super().__init__()
        self.width = width
        self._lines = []    # an (n, 2) array per line
        self._colors = np.empty((0, 4), dtype=np.uint8)

    def __len__(self):
        return len(self._lines)

    def set_lines(self, lines, colors):
        """`colors` has a row (red, green, blue, opacity) per line. 255 is a highlighted one."""
        keep = [i for i, line in enumerate(lines) if len(line) > 1]
        self._lines = [lines[i] for i in keep]
        if keep:
            everything = np.concatenate(self._lines)
            self._centre = (everything.min(axis=0) + everything.max(axis=0)) / 2
        self._stale.add("shape")
        self._kept = keep
        self.set_colors(colors)

    def set_colors(self, colors):
        self._colors = colors[self._kept] if len(colors) else colors
        self._stale.add("look")
        self._changed()

    def _array(self, name):
        pieces = np.array([len(line) - 1 for line in self._lines], dtype=int)
        if name == "look":
            return np.repeat(self._colors, pieces * 6, axis=0)
        start = np.concatenate([line[:-1] for line in self._lines]) - self._centre
        end = np.concatenate([line[1:] for line in self._lines]) - self._centre
        shape = np.empty((len(start), 6, 6), dtype=np.float32)
        # Two triangles. At the far end the direction is reversed, which corner[0] corrects.
        for i, (at_end, side) in enumerate([(0, -1), (0, 1), (1, -1), (1, -1), (0, 1), (1, 1)]):
            shape[:, i, 0:2] = end if at_end else start
            shape[:, i, 2:4] = start if at_end else end
            shape[:, i, 4] = -1 if at_end else 1
            shape[:, i, 5] = side
        self._vertices = 6 * len(start)
        return shape

    def _paint_card(self, widget):
        functions = self._start(widget)
        ratio = widget.devicePixelRatioF()
        self._set("width", self.width * ratio)
        self._set("viewport", QtGui.QVector2D(widget.width() * ratio, widget.height() * ratio))
        functions.glDrawArrays(GL_TRIANGLES, 0, self._vertices)
        self._buffers.release()

    def _paint_processor(self, painter):
        t = painter.transform()
        scale, shift = np.array([t.m11(), t.m22()]), np.array([t.dx(), t.dy()])
        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        limit = 1e6   # Qt cannot draw to pixels much further away
        for line, color in zip(self._lines, self._colors.tolist()):
            painter.setPen(QtGui.QPen(QtGui.QColor(*color),
                                      self.width * (2 if color[3] == 255 else 1)))
            points = np.clip(line * scale + shift, -limit, limit)
            painter.drawPolyline(pg.functions.arrayToQPolygonF(points[:, 0], points[:, 1]))
        painter.restore()
