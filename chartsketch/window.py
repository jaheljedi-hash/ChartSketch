"""Main window: toolbars, side panel, status bar, project save/open/export."""
import json
from PySide6.QtCore import Qt, QRectF, QTimer
from PySide6.QtGui import QAction, QColor, QKeySequence, QPainter, QPdfWriter, QPageSize, QPageLayout, QShortcut
from PySide6.QtWidgets import (QMainWindow, QToolBar, QToolButton, QLabel, QComboBox, QCheckBox, QWidget,
                               QVBoxLayout, QHBoxLayout, QGroupBox, QPushButton, QSpinBox, QLineEdit,
                               QFileDialog, QColorDialog, QMenu, QButtonGroup, QMessageBox, QSizePolicy, QGridLayout, QScrollArea)
from .canvas import Scene, View
from .items import Shape, TEXTUAL, FIB, FIB_DEFAULT

SECTIONS = [
    ("Basic", [("select", "Select", "Select / move / resize (Esc)"), ("pan", "Pan", "Pan (or hold middle mouse)"),
               ("trendline", "Trend", "Trendline"), ("hline", "H-Line", "Horizontal line"),
               ("hray", "H-Ray", "Horizontal ray"), ("vline", "V-Line", "Vertical line"),
               ("extline", "Ext", "Extended line"), ("rect", "Rect", "Rectangle"),
               ("arrow", "Arrow", "Arrow"), ("brush", "Brush", "Freehand brush"),
               ("text", "Text", "Text annotation"), ("channel", "Channel", "Parallel channel (drag, then adjust 3rd handle)")]),
    ("Fibonacci", [("fibret", "Fib Ret", "Fibonacci retracement"), ("fibext", "Fib Ext", "Fibonacci extension")]),
    ("Structure", [("HH", "HH", "Higher High"), ("HL", "HL", "Higher Low"), ("LH", "LH", "Lower High"),
                   ("LL", "LL", "Lower Low"), ("BOS", "BOS", "Break of Structure (drag)"),
                   ("CHOCH", "CHOCH", "Change of Character (drag)"), ("EQH", "EQH", "Equal Highs (drag)"),
                   ("EQL", "EQL", "Equal Lows (drag)"), ("BSL", "BSL", "Buy-Side Liquidity"),
                   ("SSL", "SSL", "Sell-Side Liquidity")]),
    ("Measure", [("measure", "Measure", "Price, %, bars and time between two points")]),
]

QSS = """
QMainWindow, QWidget { background:#1e222d; color:#d1d4dc; font-size:12px; }
QToolBar { background:#1e222d; border:0; spacing:4px; padding:3px; }
QToolButton, QPushButton { background:#2a2e39; border:1px solid #363a45; border-radius:4px; padding:5px 8px; }
QToolButton:hover, QPushButton:hover { background:#363a45; }
QToolButton:checked { background:#2962ff; border-color:#2962ff; color:white; }
QToolButton:disabled, QPushButton:disabled { color:#5d606b; }
QComboBox, QSpinBox, QLineEdit { background:#2a2e39; border:1px solid #363a45; border-radius:4px; padding:3px; }
QGroupBox { border:1px solid #363a45; border-radius:4px; margin-top:10px; padding:8px 6px 6px 6px; }
QGroupBox::title { subcontrol-origin:margin; left:8px; padding:0 4px; color:#9598a1; }
QStatusBar, QStatusBar QLabel { background:#1e222d; color:#9598a1; }
"""


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.scene = Scene()
        self.view = View(self.scene)
        self.path = None
        self._updating = False
        self.resize(1280, 800)
        self._build_top()
        self._build_left()
        self._build_right()
        self._build_status()
        self.setCentralWidget(self.view)
        self.scene.selectionChanged.connect(self._on_sel)
        self.scene.undo.indexChanged.connect(self._on_sel)
        self.scene.tool_done.connect(lambda: self.set_tool("select"))
        self.view.cursor_moved.connect(self._on_cursor)
        QShortcut(QKeySequence(Qt.Key_Escape), self, lambda: self.set_tool("select"))
        QShortcut(QKeySequence(Qt.Key_Delete), self, self.scene.delete_selected)
        QShortcut(QKeySequence("Ctrl+D"), self, self.scene.duplicate_selected)
        self._title()
        self._info()

    # ---------- UI building ----------
    def _build_top(self):
        tb = QToolBar("Top")
        tb.setMovable(False)
        self.addToolBar(Qt.TopToolBarArea, tb)
        title = QLabel("  ChartSketch  ")
        title.setStyleSheet("font-size:15px; font-weight:bold; color:#2962ff;")
        tb.addWidget(title)
        for text, key, fn in (("New", "Ctrl+N", self.new_project), ("Open", "Ctrl+O", self.open_project),
                              ("Save", "Ctrl+S", self.save_project)):
            a = QAction(text, self)
            a.setShortcut(key)
            a.triggered.connect(fn)
            tb.addAction(a)
        exp = QToolButton()
        exp.setText("Export")
        exp.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(exp)
        m.addAction("PNG image…", self.export_png)
        m.addAction("PDF document…", self.export_pdf)
        exp.setMenu(m)
        tb.addWidget(exp)
        tb.addSeparator()
        self.mode_box = QComboBox()
        self.mode_box.addItems(["Illustration", "Candlestick"])
        self.mode_box.currentIndexChanged.connect(self.set_mode)
        self.bg_box = QComboBox()
        self.bg_box.addItems(["Dark", "Black"])
        self.bg_box.currentIndexChanged.connect(self.set_bg)
        self.grid_chk = QCheckBox("Grid")
        self.grid_chk.setChecked(True)
        self.grid_chk.toggled.connect(self.set_grid)
        for w in (QLabel(" Mode "), self.mode_box, QLabel(" Background "), self.bg_box, self.grid_chk):
            tb.addWidget(w)
        tb.addSeparator()
        ua, ra = self.scene.undo.createUndoAction(self, "Undo"), self.scene.undo.createRedoAction(self, "Redo")
        ua.setShortcut(QKeySequence.Undo)
        ra.setShortcut(QKeySequence("Ctrl+Y"))
        tb.addAction(ua)
        tb.addAction(ra)
        tb.addSeparator()
        for text, fn in (("Zoom −", lambda: self.view.zoom(1 / 1.25)), ("Zoom +", lambda: self.view.zoom(1.25)),
                         ("Reset view", self.view.reset_view)):
            a = QAction(text, self)
            a.triggered.connect(fn)
            a.triggered.connect(self._info)
            tb.addAction(a)

    def _build_left(self):
        tb = QToolBar("Tools")
        tb.setMovable(False)
        self.addToolBar(Qt.LeftToolBarArea, tb)
        body = QWidget()
        grid = QGridLayout(body)
        grid.setContentsMargins(2, 2, 2, 2)
        grid.setSpacing(3)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        self.tool_btns = {}
        row = 0
        for title, tools in SECTIONS:
            lab = QLabel(title)
            lab.setStyleSheet("color:#787b86; font-size:10px; margin-top:6px;")
            grid.addWidget(lab, row, 0, 1, 2)
            row += 1
            for n, (key, label, tip) in enumerate(tools):
                b = QToolButton()
                b.setText(label)
                b.setToolTip(tip)
                b.setCheckable(True)
                b.setFixedSize(62, 28)
                b.setStyleSheet("padding:2px;")
                b.clicked.connect(lambda _=False, k=key: self.set_tool(k))
                self.group.addButton(b)
                grid.addWidget(b, row + n // 2, n % 2)
                self.tool_btns[key] = b
            row += (len(tools) + 1) // 2
        grid.setRowStretch(row, 1)
        sa = QScrollArea()
        sa.setWidget(body)
        sa.setWidgetResizable(True)
        sa.setFixedWidth(150)
        sa.setFrameShape(QScrollArea.NoFrame)
        tb.addWidget(sa)
        self.tool_btns["select"].setChecked(True)

    def _build_right(self):
        panel = QWidget()
        panel.setFixedWidth(230)
        lay = QVBoxLayout(panel)
        g = QGroupBox("Selected object")
        gl = QVBoxLayout(g)
        self.color_btn = QPushButton("Colour")
        self.color_btn.setToolTip("Colour of the selection (or of new drawings if nothing is selected)")
        self.color_btn.clicked.connect(self.pick_color)
        self.width_spin = QSpinBox()
        self.width_spin.setRange(1, 10)
        self.width_spin.setValue(2)
        self.width_spin.valueChanged.connect(self._width_changed)
        self.text_edit = QLineEdit()
        self.text_edit.setPlaceholderText("Text (text objects)")
        self.text_edit.editingFinished.connect(self._text_changed)
        self.dup_btn, self.del_btn = QPushButton("Duplicate"), QPushButton("Delete")
        self.dup_btn.clicked.connect(self.scene.duplicate_selected)
        self.del_btn.clicked.connect(self.scene.delete_selected)
        for w in (self.color_btn, QLabel("Line thickness"), self.width_spin, QLabel("Text"), self.text_edit,
                  self.dup_btn, self.del_btn):
            gl.addWidget(w)
        lay.addWidget(g)
        c = QGroupBox("Candles")
        cl = QHBoxLayout(c)
        self.up_btn, self.dn_btn = QPushButton("Bullish"), QPushButton("Bearish")
        self.up_btn.clicked.connect(lambda: self.pick_candle("up"))
        self.dn_btn.clicked.connect(lambda: self.pick_candle("down"))
        cl.addWidget(self.up_btn)
        cl.addWidget(self.dn_btn)
        lay.addWidget(c)
        lay.addStretch()
        self._paint_btn(self.up_btn, self.view.up)
        self._paint_btn(self.dn_btn, self.view.down)
        self._paint_btn(self.color_btn, self.scene.color)
        right = QToolBar("Properties")
        right.setMovable(False)
        right.addWidget(panel)
        self.addToolBar(Qt.RightToolBarArea, right)

    def _build_status(self):
        self.zoom_lbl, self.info_lbl, self.cur_lbl = QLabel(), QLabel(), QLabel()
        sb = self.statusBar()
        sb.addWidget(self.zoom_lbl, 1)
        sb.addWidget(self.info_lbl, 3)
        sb.addPermanentWidget(self.cur_lbl)

    # ---------- helpers ----------
    @staticmethod
    def _paint_btn(btn, color):
        lum = QColor(color).lightness()
        btn.setStyleSheet(f"background:{color}; color:{'#000' if lum > 140 else '#fff'};")

    def _sel(self):
        return self.scene._selected()

    def _title(self):
        name = self.path.replace("\\", "/").split("/")[-1] if self.path else "Untitled"
        self.setWindowTitle(f"{name} – ChartSketch")

    def _info(self):
        self.zoom_lbl.setText(f"Zoom: {self.view.transform().m11() * 100:.0f}%")
        n = len(self.scene.shapes())
        self.info_lbl.setText(f"Mode: {self.mode_box.currentText()}   |   Objects: {n}")

    def _on_cursor(self, p):
        if self.view.mode == "candle":
            self.cur_lbl.setText(f"Price {self.view.price_at(p):.2f}   Bar {self.view.bar_at(p)}   ")
        else:
            self.cur_lbl.setText(f"x {p.x():.0f}   y {p.y():.0f}   ")
        self._info()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.view.reset_view)

    # ---------- tool / mode ----------
    def set_tool(self, key):
        self.view.set_tool(key)
        self.tool_btns[key].setChecked(True)

    def set_mode(self, i):
        self.view.mode = "candle" if i == 1 else "illustration"
        self.view.reset_view()
        self.view.viewport().update()
        self._info()

    def set_bg(self, i):
        self.view.bg = "#000000" if i == 1 else "#131722"
        self.view.viewport().update()

    def set_grid(self, on):
        self.view.grid = on
        self.view.viewport().update()

    def pick_candle(self, which):
        c = QColorDialog.getColor(QColor(getattr(self.view, which)), self, "Candle colour")
        if c.isValid():
            setattr(self.view, which, c.name())
            self._paint_btn(self.up_btn if which == "up" else self.dn_btn, c.name())
            self.view.viewport().update()

    # ---------- property panel ----------
    def _on_sel(self, *_):
        sel = self._sel()
        self._updating = True
        if sel:
            it = sel[0]
            self._paint_btn(self.color_btn, it.color)
            self.width_spin.setValue(it.width)
            self.text_edit.setText(it.text)
        else:
            self._paint_btn(self.color_btn, self.scene.color)
            self.width_spin.setValue(self.scene.width)
            self.text_edit.setText("")
        self.text_edit.setEnabled(bool(sel) and sel[0].kind in TEXTUAL)
        self.text_edit.setPlaceholderText("Fib levels, e.g. 0, 0.5, 1, 1.618" if sel and sel[0].kind in FIB
                                          else "Text / label")
        self.dup_btn.setEnabled(bool(sel))
        self.del_btn.setEnabled(bool(sel))
        self._updating = False
        self._info()

    def pick_color(self):
        sel = self._sel()
        cur = sel[0].color if sel else self.scene.color
        c = QColorDialog.getColor(QColor(cur), self, "Colour")
        if not c.isValid():
            return
        if sel:
            self.scene.edit_selected(color=c.name())
        else:
            self.scene.color = c.name()
        self._paint_btn(self.color_btn, c.name())

    def _width_changed(self, v):
        if self._updating:
            return
        if self._sel():
            self.scene.edit_selected(width=v)
        else:
            self.scene.width = v

    def _text_changed(self):
        sel = self._sel()
        if self._updating or not sel or sel[0].kind not in TEXTUAL:
            return
        t = self.text_edit.text().strip()
        if not t and sel[0].kind in FIB:
            t = FIB_DEFAULT
        if t:
            self.scene.edit_selected(text=t)

    # ---------- project files ----------
    def to_dict(self):
        v = self.view
        return {"format": "chartsketch", "version": 1, "mode": v.mode, "bg": v.bg, "grid": v.grid,
                "up": v.up, "down": v.down, "items": [s.state() for s in self.scene.shapes()]}

    def from_dict(self, d):
        if d.get("format") != "chartsketch":
            raise ValueError("Not a ChartSketch project")
        v = self.view
        self.scene.clear_shapes()
        v.mode, v.bg, v.grid, v.up, v.down = d["mode"], d["bg"], d["grid"], d["up"], d["down"]
        self.mode_box.blockSignals(True)
        self.bg_box.blockSignals(True)
        self.grid_chk.blockSignals(True)
        self.mode_box.setCurrentIndex(1 if v.mode == "candle" else 0)
        self.bg_box.setCurrentIndex(1 if v.bg == "#000000" else 0)
        self.grid_chk.setChecked(v.grid)
        for w in (self.mode_box, self.bg_box, self.grid_chk):
            w.blockSignals(False)
        for s in d["items"]:
            self.scene.addItem(Shape.from_state(s))
        self._paint_btn(self.up_btn, v.up)
        self._paint_btn(self.dn_btn, v.down)
        v.reset_view()
        self._info()

    def new_project(self):
        self.scene.clear_shapes()
        self.path = None
        self._title()
        self._info()

    def save_project(self):
        if not self.path:
            p, _ = QFileDialog.getSaveFileName(self, "Save project", "untitled.csk", "ChartSketch project (*.csk)")
            if not p:
                return
            self.path = p if p.lower().endswith(".csk") else p + ".csk"
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=1)
        self._title()

    def open_project(self):
        p, _ = QFileDialog.getOpenFileName(self, "Open project", "", "ChartSketch project (*.csk)")
        if not p:
            return
        try:
            with open(p, encoding="utf-8") as f:
                self.from_dict(json.load(f))
            self.path = p
            self._title()
        except Exception as ex:
            QMessageBox.warning(self, "Open failed", f"Could not open this file:\n{ex}")

    def _grab(self):
        self.scene.clearSelection()
        return self.view.viewport().grab()

    def export_png(self, path=None):
        path = path or QFileDialog.getSaveFileName(self, "Export PNG", "chart.png", "PNG image (*.png)")[0]
        if path:
            self._grab().save(path, "PNG")

    def export_pdf(self, path=None):
        path = path or QFileDialog.getSaveFileName(self, "Export PDF", "chart.pdf", "PDF (*.pdf)")[0]
        if not path:
            return
        pm = self._grab()
        w = QPdfWriter(path)
        w.setPageSize(QPageSize(QPageSize.A4))
        w.setPageOrientation(QPageLayout.Landscape)
        pt = QPainter(w)
        r = pt.viewport()
        s = min(r.width() / pm.width(), r.height() / pm.height())
        pt.drawPixmap(QRectF(0, 0, pm.width() * s, pm.height() * s), pm, QRectF(pm.rect()))
        pt.end()
