"""Scene (drawing logic + undo) and View (background, candles, axes, zoom, pan)."""
import math
import random
import datetime
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QUndoStack, QUndoCommand, QFont
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView, QInputDialog
from .items import Shape, KINDS, TOOLSPEC, PS, CW, START


def gen_candles(n=400, seed=7):
    rnd, price, out = random.Random(seed), 100.0, []
    for _ in range(n):
        o = price
        c = o + rnd.gauss(0.03, 0.9)
        h = max(o, c) + abs(rnd.gauss(0, 0.4))
        l = min(o, c) - abs(rnd.gauss(0, 0.4))
        out.append((o, h, l, c))
        price = c
    return out


def nice(v):
    v = max(v, 1e-9)
    mag = 10 ** math.floor(math.log10(v))
    for m in (1, 2, 5, 10):
        if v <= m * mag:
            return m * mag
    return 10 * mag


# ---------------- undo commands ----------------
class AddCmd(QUndoCommand):
    def __init__(self, scene, item, text="Add"):
        super().__init__(text)
        self.scene, self.item = scene, item

    def redo(self):
        if self.item.scene() is None:
            self.scene.addItem(self.item)

    def undo(self):
        self.scene.removeItem(self.item)


class RemoveCmd(AddCmd):
    def __init__(self, scene, item):
        super().__init__(scene, item, "Delete")

    def redo(self):
        if self.item.scene() is not None:
            self.scene.removeItem(self.item)

    def undo(self):
        if self.item.scene() is None:
            self.scene.addItem(self.item)


class StateCmd(QUndoCommand):
    def __init__(self, item, before, after, text="Edit"):
        super().__init__(text)
        self.item, self.before, self.after = item, before, after

    def redo(self):
        self.item.set_state(self.after)

    def undo(self):
        self.item.set_state(self.before)


# ---------------- scene ----------------
class Scene(QGraphicsScene):
    tool_done = Signal()

    def __init__(self):
        super().__init__(QRectF(-20000, -20000, 40000, 40000))
        self.undo = QUndoStack(self)
        self.tool, self.cur, self.snap = "select", None, {}
        self.color, self.width = "#2962ff", 2

    def shapes(self):
        return [i for i in self.items(Qt.AscendingOrder) if isinstance(i, Shape)]

    def _selected(self):
        return [i for i in self.selectedItems() if isinstance(i, Shape)]

    def _px(self):
        return self.views()[0].transform().m11() if self.views() else 1.0

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return super().mousePressEvent(e)
        if self.tool == "select":
            self.snap = {s: s.state() for s in self.shapes()}
            for s in self._selected():          # end-point handles win over anything underneath
                i = s.hit_handle(e.scenePos())
                if i >= 0:
                    s._drag = i
                    s.grabMouse()
                    e.accept()
                    return
            return super().mousePressEvent(e)
        if self.tool == "pan":
            e.ignore()
            return
        tool, p, text = self.tool, e.scenePos(), ""
        if tool == "text":
            text, ok = QInputDialog.getText(None, "Text annotation", "Text:")
            if not ok or not text:
                self.tool_done.emit()
                return
        kind, dcol, dtext = TOOLSPEC[tool]
        n = KINDS[kind]
        self.clearSelection()
        self.cur = Shape(kind, [p] * max(n, 1), dcol or self.color, self.width, text or dtext)
        self.addItem(self.cur)
        if n == 1:
            self._finish()

    def mouseMoveEvent(self, e):
        if self.cur is not None and (self.cur.kind == "brush" or KINDS[self.cur.kind] >= 2):
            p, c = e.scenePos(), self.cur
            if c.kind == "brush":
                c.set_points(c.pts + [p])
            else:
                if c.kind == "ms_lvl":
                    p = QPointF(p.x(), c.pts[0].y())
                pts = [c.pts[0], p]
                if c.kind == "channel":
                    pts.append(p + QPointF(0, 60 / self._px()))
                c.set_points(pts)
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self.cur is not None:
            return self._finish()
        super().mouseReleaseEvent(e)
        if self.snap:
            changed = [(s, b, s.state()) for s, b in self.snap.items() if s.scene() is self and s.state() != b]
            if changed:
                self.undo.beginMacro("Move/Resize")
                for s, b, a in changed:
                    self.undo.push(StateCmd(s, b, a, "Move/Resize"))
                self.undo.endMacro()
            self.snap = {}

    def mouseDoubleClickEvent(self, e):
        it = self.itemAt(e.scenePos(), self.views()[0].transform()) if self.views() else None
        if self.tool == "select" and isinstance(it, Shape) and it.kind == "text":
            text, ok = QInputDialog.getText(None, "Edit text", "Text:", text=it.text)
            if ok and text:
                self.edit_selected(text=text) if it.isSelected() else None
            return
        super().mouseDoubleClickEvent(e)

    def _finish(self):
        it, self.cur = self.cur, None
        n = KINDS[it.kind]
        tiny = 3 / self._px()
        bad = (n >= 2 and (it.pts[1] - it.pts[0]).manhattanLength() < tiny) or (it.kind == "brush" and len(it.pts) < 2)
        if bad:
            self.removeItem(it)
        else:
            self.undo.push(AddCmd(self, it, "Add " + it.kind))
            it.setSelected(True)
        self.tool_done.emit()

    # ---- editing operations ----
    def delete_selected(self):
        sel = self._selected()
        if sel:
            self.undo.beginMacro("Delete")
            for s in sel:
                self.undo.push(RemoveCmd(self, s))
            self.undo.endMacro()

    def duplicate_selected(self):
        sel = self._selected()
        if not sel:
            return
        new = []
        self.undo.beginMacro("Duplicate")
        for s in sel:
            st = s.state()
            st["pos"] = [st["pos"][0] + 20, st["pos"][1] + 20]
            n = Shape.from_state(st)
            self.undo.push(AddCmd(self, n, "Duplicate"))
            new.append(n)
        self.undo.endMacro()
        self.clearSelection()
        for n in new:
            n.setSelected(True)

    def edit_selected(self, **kw):
        sel = self._selected()
        self.undo.beginMacro("Edit")
        for s in sel:
            b = s.state()
            a = dict(b, **kw)
            if a != b:
                self.undo.push(StateCmd(s, b, a))
        self.undo.endMacro()

    def clear_shapes(self):
        for s in self.shapes():
            self.removeItem(s)
        self.undo.clear()


# ---------------- view ----------------
class View(QGraphicsView):
    cursor_moved = Signal(object)

    def __init__(self, scene):
        super().__init__(scene)
        self.setRenderHint(QPainter.Antialiasing)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTransformationAnchor(QGraphicsView.NoAnchor)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setFrameShape(QGraphicsView.NoFrame)
        self.setMouseTracking(True)
        self.mode, self.bg, self.grid = "illustration", "#131722", True
        self.up, self.down = "#26a69a", "#ef5350"
        self.candles = gen_candles()
        self._mid = None
        self.set_tool("select")

    def set_tool(self, tool):
        self.scene().tool = tool
        self.setDragMode({"pan": QGraphicsView.ScrollHandDrag,
                          "select": QGraphicsView.RubberBandDrag}.get(tool, QGraphicsView.NoDrag))
        if tool in ("pan", "select"):
            self.viewport().unsetCursor() if tool == "select" else None
        else:
            self.viewport().setCursor(Qt.CrossCursor)

    def zoom(self, f, pos=None):
        s = self.transform().m11()
        f = max(0.05 / s, min(50 / s, f))
        pos = pos or self.viewport().rect().center()
        old = self.mapToScene(pos)
        self.scale(f, f)
        d = self.mapToScene(pos) - old
        self.translate(d.x(), d.y())
        self.viewport().update()

    def reset_view(self):
        self.resetTransform()
        if self.mode == "candle":
            n = min(100, len(self.candles))
            s = max(0.1, (self.viewport().width() - 80) / (n * CW))
            self.scale(s, s)
            rec = self.candles[-n:]
            ymid = -(max(c[1] for c in rec) + min(c[2] for c in rec)) / 2 * PS
            self.centerOn((len(self.candles) - n / 2) * CW, ymid)
        else:
            self.centerOn(0, 0)

    def price_at(self, p):
        return -p.y() / PS

    def bar_at(self, p):
        return int(math.floor(p.x() / CW))

    # ---- events ----
    def wheelEvent(self, e):
        self.zoom(1.15 if e.angleDelta().y() > 0 else 1 / 1.15, e.position().toPoint())

    def mousePressEvent(self, e):
        if e.button() == Qt.MiddleButton:
            self._mid = e.position()
            self.viewport().setCursor(Qt.ClosedHandCursor)
            e.accept()
            return
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if self._mid is not None:
            d = e.position() - self._mid
            self._mid = e.position()
            h, v = self.horizontalScrollBar(), self.verticalScrollBar()
            h.setValue(h.value() - int(d.x()))
            v.setValue(v.value() - int(d.y()))
            self.viewport().update()
            return
        self.cursor_moved.emit(self.mapToScene(e.position().toPoint()))
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._mid is not None:
            self._mid = None
            self.set_tool(self.scene().tool)
            return
        super().mouseReleaseEvent(e)

    # ---- painting ----
    def _visible(self):
        return self.mapToScene(self.viewport().rect()).boundingRect()

    def drawBackground(self, p, rect):
        p.fillRect(rect, QColor(self.bg))
        vis = self._visible()
        if self.grid:
            if self.mode == "candle":
                ys, xs = nice(vis.height() / PS / 8) * PS, max(1, nice(vis.width() / CW / 8)) * CW
            else:
                ys = xs = nice(vis.width() / 12)
            pen = QPen(QColor(255, 255, 255, 18))
            pen.setCosmetic(True)
            p.setPen(pen)
            x = math.floor(vis.left() / xs) * xs
            while x <= vis.right():
                p.drawLine(QPointF(x, vis.top()), QPointF(x, vis.bottom()))
                x += xs
            y = math.floor(vis.top() / ys) * ys
            while y <= vis.bottom():
                p.drawLine(QPointF(vis.left(), y), QPointF(vis.right(), y))
                y += ys
        if self.mode == "candle":
            s = self.transform().m11()
            i0 = max(0, int(vis.left() // CW) - 1)
            i1 = min(len(self.candles), int(vis.right() // CW) + 2)
            for i in range(i0, i1):
                o, h, l, c = self.candles[i]
                col = QColor(self.up if c >= o else self.down)
                pen = QPen(col, 1)
                pen.setCosmetic(True)
                p.setPen(pen)
                p.setBrush(col)
                x = i * CW + CW / 2
                p.drawLine(QPointF(x, -h * PS), QPointF(x, -l * PS))
                p.drawRect(QRectF(x - CW * 0.35, -max(o, c) * PS, CW * 0.7, max(abs(c - o) * PS, 1 / s)))

    def drawForeground(self, p, rect):
        if self.mode != "candle":
            return
        vr = self.viewport().rect()
        W, H, RW, BH = vr.width(), vr.height(), 62, 24
        vis = self._visible()
        p.save()
        p.resetTransform()
        p.setRenderHint(QPainter.Antialiasing, False)
        p.fillRect(W - RW, 0, RW, H, QColor("#1e222d"))
        p.fillRect(0, H - BH, W, BH, QColor("#1e222d"))
        p.setPen(QColor("#2a2e39"))
        p.drawLine(W - RW, 0, W - RW, H)
        p.drawLine(0, H - BH, W, H - BH)
        p.setPen(QColor("#b2b5be"))
        f = QFont("Segoe UI")
        f.setPixelSize(11)
        p.setFont(f)
        step = nice(vis.height() / PS / 8)
        v = math.ceil(-vis.bottom() / PS / step) * step
        while v <= -vis.top() / PS:
            y = self.mapFromScene(QPointF(0, -v * PS)).y()
            if 8 < y < H - BH - 4:
                p.drawText(W - RW + 6, y + 4, f"{v:.2f}")
            v += step
        ts = max(1, int(nice(vis.width() / CW / 8)))
        i = math.ceil(max(0, vis.left() / CW) / ts) * ts
        while i * CW <= vis.right():
            x = self.mapFromScene(QPointF(i * CW + CW / 2, 0)).x()
            if 20 < x < W - RW - 20 and i < len(self.candles):
                d = START + datetime.timedelta(days=i)
                p.drawText(x - 28, H - 7, d.strftime("%d %b %y" if ts >= 20 else "%d %b"))
            i += ts
        p.restore()
