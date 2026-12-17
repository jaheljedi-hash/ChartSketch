"""Drawing objects. One class (Shape) covers every tool; 'kind' decides how it looks."""
import math
import datetime
from PySide6.QtCore import Qt, QPointF, QRectF, QLineF
from PySide6.QtGui import (QPen, QColor, QPainter, QPainterPath, QPolygonF,
                           QFont, QFontMetricsF, QPainterPathStroker)
from PySide6.QtWidgets import QGraphicsItem, QStyleOptionGraphicsItem

BIG = 200000.0
PS = 25.0   # scene units per price unit (candle mode)
CW = 10.0   # scene units per candle
START = datetime.date(2023, 1, 2)
GREEN, RED = "#26a69a", "#ef5350"
FIB_DEFAULT = "0, 0.236, 0.382, 0.5, 0.618, 0.786, 1, 1.272, 1.618"
# kind -> number of anchor points (0 = free-form)
KINDS = {"trendline": 2, "extline": 2, "arrow": 2, "rect": 2,
         "hline": 1, "hray": 1, "vline": 1, "text": 1, "brush": 0,
         "fibret": 2, "fibext": 2, "channel": 3, "measure": 2,
         "ms_pt": 1, "ms_lvl": 2, "ms_liq": 1}
INFINITE = ("hline", "hray", "vline", "extline")
FIB = ("fibret", "fibext")
TEXTUAL = ("text", "fibret", "fibext", "ms_pt", "ms_lvl", "ms_liq")
# tool key -> (kind, default colour or None, default text)
TOOLSPEC = {k: (k, None, "") for k in KINDS}
TOOLSPEC.update({"fibret": ("fibret", None, FIB_DEFAULT), "fibext": ("fibext", None, FIB_DEFAULT),
                 "measure": ("measure", "#2962ff", ""),
                 "HH": ("ms_pt", GREEN, "HH"), "HL": ("ms_pt", GREEN, "HL"),
                 "LH": ("ms_pt", RED, "LH"), "LL": ("ms_pt", RED, "LL"),
                 "BOS": ("ms_lvl", "#2962ff", "BOS"), "CHOCH": ("ms_lvl", "#ff9800", "CHOCH"),
                 "EQH": ("ms_lvl", RED, "EQH"), "EQL": ("ms_lvl", GREEN, "EQL"),
                 "BSL": ("ms_liq", RED, "BSL"), "SSL": ("ms_liq", GREEN, "SSL")})


def parse_levels(text):
    try:
        v = [float(x) for x in text.replace(";", ",").replace(" ", ",").split(",") if x.strip()]
    except ValueError:
        v = []
    return v or [float(x) for x in FIB_DEFAULT.split(",")]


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

    def _candle(self):
        sc = self.scene()
        return bool(sc and sc.views() and getattr(sc.views()[0], "mode", "") == "candle")

    def _fib_x(self):
        a, b = self.pts[0], self.pts[1]
        x0, x1 = sorted((a.x(), b.x()))
        return x0, max(x1, x0 + 80 / self._scale())

    def fib_levels(self):
        a, b = self.pts[0], self.pts[1]
        rs = parse_levels(self.text)
        if self.kind == "fibret":      # 0 at the end point, 1 at the start point
            return [(r, b.y() + (a.y() - b.y()) * r) for r in rs]
        return [(r, a.y() + (b.y() - a.y()) * r) for r in rs]   # extension: 0 at start, 1 at end, beyond

    def _ch_off(self):
        a, b, c = self.pts
        dx = b.x() - a.x()
        yl = a.y() if abs(dx) < 1e-9 else a.y() + (b.y() - a.y()) * (c.x() - a.x()) / dx
        return QPointF(0, c.y() - yl)

    def measure_text(self):
        a, b = self.pts
        if self._candle():
            pa, pb = -a.y() / PS, -b.y() / PS
            d = pb - pa
            pct = d / pa * 100 if pa else 0.0
            ia, ib = int(math.floor(a.x() / CW)), int(math.floor(b.x() / CW))
            ds = lambda i: (START + datetime.timedelta(days=max(i, 0))).strftime("%d %b %y")
            return f"{d:+.2f} ({pct:+.2f}%)\n{ib - ia:+d} bars\n{ds(ia)} \u2192 {ds(ib)}"
        return f"\u0394x {b.x() - a.x():+.0f}   \u0394y {-(b.y() - a.y()):+.0f}"

    def _rect(self):
        k, pts = self.kind, self.pts
        if k == "text":
            return self._text_rect()
        if k in INFINITE:
            l = self.line()
            return QRectF(l.p1(), l.p2()).normalized()
        if k == "ms_liq":
            return QRectF(pts[0].x(), pts[0].y(), BIG - pts[0].x(), 0)
        if k == "channel":
            d = self._ch_off()
            return QPolygonF(pts + [pts[0] + d, pts[1] + d]).boundingRect()
        if k in FIB:
            x0, x1 = self._fib_x()
            ys = [y for _, y in self.fib_levels()]
            return QRectF(QPointF(x0, min(ys)), QPointF(x1, max(ys))).normalized()
        return QPolygonF(pts).boundingRect()

    def boundingRect(self):
        m = max(300, 600 / self._scale())
        return self._rect().adjusted(-m, -m, m, m)

    def _segments(self):
        k, a = self.kind, self.pts[0]
        if k in FIB:
            x0, x1 = self._fib_x()
            return [QLineF(a, self.pts[1])] + [QLineF(x0, y, x1, y) for _, y in self.fib_levels()]
        if k == "channel":
            d, b = self._ch_off(), self.pts[1]
            return [QLineF(a, b), QLineF(a + d, b + d)]
        if k == "ms_lvl":
            return [QLineF(a.x(), a.y(), self.pts[1].x(), a.y())]
        if k == "ms_liq":
            return [QLineF(a.x(), a.y(), BIG, a.y())]
        return [self.line()]

    def shape(self):
        s = self._scale()
        path = QPainterPath()
        k = self.kind
        if k == "text":
            path.addRect(self._text_rect())
            return path
        if k in ("rect", "measure"):
            path.addRect(QRectF(self.pts[0], self.pts[1]).normalized())
        elif k == "ms_pt":
            q = self.pts[0]
            path.addRect(QRectF(q.x() - 24 / s, q.y() - 30 / s, 48 / s, 60 / s))
        else:
            p = QPainterPath()
            if k == "brush":
                p.moveTo(self.pts[0])
                for q in self.pts[1:]:
                    p.lineTo(q)
            else:
                for l in self._segments():
                    p.moveTo(l.p1())
                    p.lineTo(l.p2())
            st = QPainterPathStroker()
            st.setWidth(16 / s)
            path = st.createStroke(p)
        if self.isSelected() and k != "brush":
            for q in self.pts:
                path.addEllipse(q, 9 / s, 9 / s)
        return path

    # ---- drawing ----
    def _pen(self, col, w=None, style=Qt.SolidLine):
        pen = QPen(QColor(col), w or self.width, style)
        pen.setCosmetic(True)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        return pen

    @staticmethod
    def _label(p, s, pos, text, fg, bg=None, anchor="bl"):
        """Fixed-pixel-size label. anchor = vertical(t/m/b) + horizontal(l/c/r) of the box relative to pos."""
        p.save()
        p.translate(pos)
        p.scale(1 / s, 1 / s)
        f = QFont("Segoe UI")
        f.setPixelSize(11)
        f.setBold(True)
        p.setFont(f)
        r = QFontMetricsF(f).boundingRect(QRectF(0, 0, 10000, 10000), Qt.AlignLeft, text)
        w, h = r.width() + 10, r.height() + 4
        x = {"l": 0, "c": -w / 2, "r": -w}[anchor[1]]
        y = {"t": 0, "m": -h / 2, "b": -h}[anchor[0]]
        box = QRectF(x, y, w, h)
        if bg is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(box, 3, 3)
        p.setPen(QColor(fg))
        p.drawText(box, Qt.AlignCenter, text)
        p.restore()

    def _paint_extra(self, p, s, col):
        k, pts = self.kind, self.pts
        if k in FIB:
            a, b = pts
            x0, x1 = self._fib_x()
            lv = self.fib_levels()
            p.setPen(self._pen(col, 1, Qt.DashLine))
            p.drawLine(a, b)
            srt = sorted(lv, key=lambda t: t[0])
            p.setPen(Qt.NoPen)
            for i in range(len(srt) - 1):
                if i % 2 == 0:
                    f = QColor(col)
                    f.setAlpha(28)
                    p.setBrush(f)
                    p.drawRect(QRectF(QPointF(x0, srt[i][1]), QPointF(x1, srt[i + 1][1])).normalized())
            p.setBrush(Qt.NoBrush)
            p.setPen(self._pen(col, max(1, self.width - 1)))
            for r, y in lv:
                p.drawLine(QPointF(x0, y), QPointF(x1, y))
            cand = self._candle()
            for r, y in lv:
                self._label(p, s, QPointF(x0 - 6 / s, y), f"{r:g} ({-y / PS:.2f})" if cand else f"{r:g}", col, None, "mr")
        elif k == "channel":
            a, b, c = pts
            d = self._ch_off()
            f = QColor(col)
            f.setAlpha(30)
            p.setPen(Qt.NoPen)
            p.setBrush(f)
            p.drawPolygon(QPolygonF([a, b, b + d, a + d]))
            p.setBrush(Qt.NoBrush)
            p.setPen(self._pen(col))
            p.drawLine(a, b)
            p.drawLine(a + d, b + d)
            p.setPen(self._pen(col, 1, Qt.DashLine))
            p.drawLine(a + d / 2, b + d / 2)
        elif k == "measure":
            a, b = pts
            up = b.y() < a.y()
            c = QColor(GREEN if up else RED)
            f = QColor(c)
            f.setAlpha(40)
            r = QRectF(a, b).normalized()
            p.setBrush(f)
            p.setPen(self._pen(col, 1))
            p.drawRect(r)
            m = r.center()
            p.drawLine(QPointF(m.x(), a.y()), QPointF(m.x(), b.y()))
            p.drawLine(QPointF(a.x(), m.y()), QPointF(b.x(), m.y()))
            if up:
                self._label(p, s, QPointF(m.x(), r.top() - 6 / s), self.measure_text(), "white", c, "bc")
            else:
                self._label(p, s, QPointF(m.x(), r.bottom() + 6 / s), self.measure_text(), "white", c, "tc")
        elif k == "ms_pt":
            q = pts[0]
            above = self.text not in ("HL", "LL")
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            p.drawEllipse(q, 3 / s, 3 / s)
            off = 10 / s
            self._label(p, s, QPointF(q.x(), q.y() - off if above else q.y() + off), self.text, "white", col,
                        "bc" if above else "tc")
        elif k == "ms_lvl":
            a, bx = pts[0], pts[1].x()
            p.setPen(self._pen(col, max(1, self.width), Qt.DashLine))
            p.drawLine(QPointF(a.x(), a.y()), QPointF(bx, a.y()))
            below = self.text == "EQL"
            self._label(p, s, QPointF((a.x() + bx) / 2, a.y() + (4 if below else -4) / s), self.text, col, None,
                        "tc" if below else "bc")
        elif k == "ms_liq":
            a = pts[0]
            p.setPen(self._pen(col, max(1, self.width), Qt.DashLine))
            p.drawLine(a, QPointF(BIG, a.y()))
            below = self.text == "SSL"
            self._label(p, s, QPointF(a.x() + 4 / s, a.y() + (4 if below else -4) / s), self.text, "white", col,
                        "tl" if below else "bl")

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
        elif k in TEXTUAL or k in ("channel", "measure"):
            self._paint_extra(p, s, col)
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
            q = QPointF(e.pos())
            self.pts[self._drag] = q
            if self.kind == "ms_lvl":           # structure levels stay horizontal
                self.pts = [QPointF(t.x(), q.y()) for t in self.pts]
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
