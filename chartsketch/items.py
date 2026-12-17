"""Drawing objects. One class (Shape) covers every tool; 'kind' decides how it looks."""
import math
from PySide6.QtCore import Qt, QPointF, QRectF, QLineF
from PySide6.QtGui import (QPen, QColor, QPainter, QPainterPath, QPolygonF,
                           QFont, QFontMetricsF, QPainterPathStroker)
from PySide6.QtWidgets import QGraphicsItem, QStyleOptionGraphicsItem

BIG = 200000.0
# kind -> number of anchor points (0 = free-form)
KINDS = {"trendline": 2, "extline": 2, "arrow": 2, "rect": 2,
         "hline": 1, "hray": 1, "vline": 1, "text": 1, "brush": 0}
INFINITE = ("hline", "hray", "vline", "extline")


class Shape(QGraphicsItem):
    def __init__(self, kind, pts, color="#2962ff", width=2, text=""):
        super().__init__()
        self.kind, self.color, self.width, self.text = kind, color, int(width), text
        self.pts = [QPointF(p) for p in pts]
        self._drag = -1
        self.setFlags(QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemIsMovable)

    # ---- saving / restoring (also used by undo/redo) ----
    def state(self):
        return {"kind": self.kind, "pts": [[p.x(), p.y()] for p in self.pts],
                "pos": [self.x(), self.y()], "color": self.color,
                "width": self.width, "text": self.text}

    def set_state(self, s):
        self.prepareGeometryChange()
        self.pts = [QPointF(x, y) for x, y in s["pts"]]
        self.setPos(*s["pos"])
        self.color, self.width, self.text = s["color"], int(s["width"]), s["text"]
        self.update()

    @staticmethod
    def from_state(s):
        it = Shape(s["kind"], [QPointF(x, y) for x, y in s["pts"]], s["color"], s["width"], s["text"])
        it.setPos(*s["pos"])
        return it

    def set_points(self, pts):
        self.prepareGeometryChange()
        self.pts = pts
        self.update()

    # ---- geometry ----
    def _scale(self):
        sc = self.scene()
        if sc and sc.views():
            return sc.views()[0].transform().m11() or 1.0
        return 1.0

    def line(self):
        a = self.pts[0]
        if self.kind == "hline":
            return QLineF(-BIG, a.y(), BIG, a.y())
        if self.kind == "hray":
            return QLineF(a.x(), a.y(), BIG, a.y())
        if self.kind == "vline":
            return QLineF(a.x(), -BIG, a.x(), BIG)
        b = self.pts[1]
        if self.kind == "extline":
            d = b - a
            n = math.hypot(d.x(), d.y())
            if n < 1e-9:
                return QLineF(a, b)
            k = BIG / n
            return QLineF(a - d * k, a + d * k)
        return QLineF(a, b)

    def _font(self):
        f = QFont("Segoe UI")
        f.setPixelSize(10 + 3 * self.width)
        return f

    def _text_rect(self):
        r = QFontMetricsF(self._font()).boundingRect(self.text or "Text")
        return r.translated(self.pts[0]).adjusted(-4, -4, 4, 4)

    def _pts_rect(self):
        return QPolygonF(self.pts).boundingRect()

    def boundingRect(self):
        if self.kind == "text":
            r = self._text_rect()
        elif self.kind in INFINITE:
            l = self.line()
            r = QRectF(l.p1(), l.p2()).normalized()
        else:
            r = self._pts_rect()
        return r.adjusted(-300, -300, 300, 300)

    def shape(self):
        s = self._scale()
        path = QPainterPath()
        if self.kind == "text":
            path.addRect(self._text_rect())
            return path
        if self.kind == "rect":
            path.addRect(QRectF(self.pts[0], self.pts[1]).normalized())
        else:
            p = QPainterPath()
            if self.kind == "brush":
                p.moveTo(self.pts[0])
                for q in self.pts[1:]:
                    p.lineTo(q)
            else:
                l = self.line()
                p.moveTo(l.p1())
                p.lineTo(l.p2())
            st = QPainterPathStroker()
            st.setWidth(16 / s)
            path = st.createStroke(p)
        if self.isSelected() and self.kind != "brush":
            for q in self.pts:
                path.addEllipse(q, 9 / s, 9 / s)
        return path

    # ---- drawing ----
    def paint(self, p, opt, widget=None):
        s = QStyleOptionGraphicsItem.levelOfDetailFromTransform(p.worldTransform()) or 1.0
        col = QColor(self.color)
        pen = QPen(col, self.width)
        pen.setCosmetic(True)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(pen)
        k = self.kind
        if k == "text":
            p.setFont(self._font())
            p.drawText(self.pts[0], self.text or "Text")
        elif k == "rect":
            fill = QColor(col)
            fill.setAlpha(45)
            p.setBrush(fill)
            p.drawRect(QRectF(self.pts[0], self.pts[1]).normalized())
        elif k == "brush":
            p.setBrush(Qt.NoBrush)
            p.drawPolyline(QPolygonF(self.pts))
        elif k == "arrow":
            a, b = self.pts
            p.drawLine(a, b)
            ang = math.atan2(b.y() - a.y(), b.x() - a.x())
            hl = (10 + 2 * self.width) / s
            h1 = b - QPointF(hl * math.cos(ang - 0.4), hl * math.sin(ang - 0.4))
            h2 = b - QPointF(hl * math.cos(ang + 0.4), hl * math.sin(ang + 0.4))
            p.setBrush(col)
            p.drawPolygon(QPolygonF([b, h1, h2]))
        else:
            p.drawLine(self.line())
        if self.isSelected():
            hp = QPen(QColor("#ffffff"), 1)
            hp.setCosmetic(True)
            if k in ("brush", "text"):
                hp.setStyle(Qt.DashLine)
                p.setPen(hp)
                p.setBrush(Qt.NoBrush)
                p.drawRect(self._text_rect() if k == "text" else self._pts_rect())
            else:
                p.setPen(hp)
                p.setBrush(QColor("#2962ff"))
                for q in self.pts:
                    p.drawEllipse(q, 4 / s, 4 / s)

    # ---- mouse: dragging an end-point handle resizes; anything else moves ----
    def hit_handle(self, scene_pos):
        if not self.isSelected() or self.kind in ("brush", "text"):
            return -1
        local, r = self.mapFromScene(scene_pos), 10 / self._scale()
        for i, q in enumerate(self.pts):
            if QLineF(q, local).length() <= r:
                return i
        return -1

    def mouseMoveEvent(self, e):
        if self._drag >= 0:
            self.prepareGeometryChange()
            self.pts[self._drag] = QPointF(e.pos())
            self.update()
            e.accept()
            return
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        if self._drag >= 0:
            self._drag = -1
            self.ungrabMouse()
            e.accept()
            return
        super().mouseReleaseEvent(e)
