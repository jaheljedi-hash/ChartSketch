import os, json
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QPoint
from chartsketch import canvas
from chartsketch.window import MainWindow, QSS
canvas.QInputDialog.getText = staticmethod(lambda *a, **k: ("Support", True))
app = QApplication([]); app.setStyle("Fusion"); app.setStyleSheet(QSS)
w = MainWindow(); w.show(); app.processEvents(); app.processEvents()
vp, sc = w.view.viewport(), w.scene
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)

def drag(a, b):
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, QPoint(*a))
    QTest.mouseMove(vp, QPoint(*b)); QTest.mouseMove(vp, QPoint(*b))
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, QPoint(*b))
def click(a): drag(a, a)

w.mode_box.setCurrentIndex(1); app.processEvents()
n = 0
for tool, a, b in [("trendline",(300,300),(500,200)),("rect",(550,300),(700,400)),("arrow",(300,450),(450,520)),
                   ("extline",(200,150),(300,180)),("brush",(600,150),(650,120)),("hline",(400,600),(400,600)),
                   ("vline",(800,400),(800,400)),("hray",(450,350),(450,350)),("text",(750,200),(750,200))]:
    w.set_tool(tool); drag(a, b); n += 1
    ok(len(sc.shapes()) == n and w.view.scene().tool == "select", f"draw {tool} (total {len(sc.shapes())})")
# undo/redo
for _ in range(n): sc.undo.undo()
ok(len(sc.shapes()) == 0, "undo all")
for _ in range(n): sc.undo.redo()
ok(len(sc.shapes()) == n, "redo all")
# move trendline
tl = sc.shapes()[0]; sc.clearSelection(); before = tl.state()
drag((400, 250), (450, 300))
ok(tl.state()["pos"] != before["pos"] and tl.isSelected(), f"move trendline pos={tl.state()['pos']}")
sc.undo.undo(); ok(tl.state() == before, "undo move")
sc.undo.redo()
# resize via handle
p1 = w.view.mapFromScene(tl.mapToScene(tl.pts[1])); b = tl.state()
drag((p1.x(), p1.y()), (p1.x() + 60, p1.y() + 40))
ok(tl.state()["pts"] != b["pts"], "resize via handle")
# edit props, duplicate, delete
sc.edit_selected(color="#ff0000", width=5); ok(tl.color == "#ff0000" and tl.width == 5, "colour/width edit")
sc.undo.undo(); ok(tl.color != "#ff0000", "undo edit")
cnt = len(sc.shapes()); sc.duplicate_selected(); ok(len(sc.shapes()) == cnt + 1, "duplicate")
sc.delete_selected(); ok(len(sc.shapes()) == cnt, "delete"); sc.undo.undo(); ok(len(sc.shapes()) == cnt + 1, "undo delete")
txt = [s for s in sc.shapes() if s.kind == "text"][0]; ok(txt.text == "Support", "text content")
# save / load roundtrip
w.view.up = "#00ff00"; w.path = "/tmp/t.csk"; w.save_project()
orig = w.to_dict(); w.new_project(); ok(len(sc.shapes()) == 0, "new project clears")
w.from_dict(json.load(open("/tmp/t.csk")))
ok(w.to_dict() == orig and w.view.up == "#00ff00" and w.view.mode == "candle", "save/open roundtrip identical")
w.export_png("/tmp/t.png"); w.export_pdf("/tmp/t.pdf")
ok(os.path.getsize("/tmp/t.png") > 5000 and os.path.getsize("/tmp/t.pdf") > 1000, "PNG + PDF export")
w.view.zoom(1.5); w.set_tool("pan"); w.set_mode(0); w.set_bg(1); app.processEvents()
ok(True, "mode/bg/zoom switch ran")
w.set_mode(1); w.set_bg(0); sc.clearSelection(); app.processEvents(); w.grab().save("/tmp/shot.png")
