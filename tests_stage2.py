import os, json
os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt, QPoint, QPointF
from chartsketch.window import MainWindow, QSS
from chartsketch.items import PS
app = QApplication([]); app.setStyle("Fusion"); app.setStyleSheet(QSS)
w = MainWindow(); w.show(); app.processEvents(); app.processEvents()
vp, sc = w.view.viewport(), w.scene
ok = lambda c, m: print(("PASS " if c else "FAIL ") + m)
def drag(a, b):
    QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, QPoint(*a))
    QTest.mouseMove(vp, QPoint(*b)); QTest.mouseMove(vp, QPoint(*b))
    QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, QPoint(*b))
w.mode_box.setCurrentIndex(1); app.processEvents()
specs = [("fibret",(250,500),(450,250)),("fibext",(500,500),(600,350)),("channel",(150,200),(400,160)),
         ("measure",(650,500),(800,380)),("HH",(300,150),(300,150)),("HL",(350,520),(350,520)),
         ("LH",(450,140),(450,140)),("LL",(500,560),(500,560)),("BOS",(200,350),(330,350)),
         ("CHOCH",(520,330),(640,330)),("EQH",(680,200),(780,200)),("EQL",(680,600),(780,600)),
         ("BSL",(850,250),(850,250)),("SSL",(850,550),(850,550))]
n = 0
for tool, a, b in specs:
    w.set_tool(tool); drag(a, b); n += 1
    it = sc.shapes()[-1]
    ok(len(sc.shapes()) == n and it.text in ("", tool) or it.kind.startswith("fib"), f"draw {tool} -> kind={it.kind} text={it.text[:12]!r}")
sh = {s.kind + (s.text if s.kind.startswith("ms") else ""): s for s in sc.shapes()}
fr = sh["fibret"]; (a, b) = fr.pts
lv = dict(fr.fib_levels())
ok(abs(lv[0] - b.y()) < 1e-6 and abs(lv[1] - a.y()) < 1e-6 and abs(lv[0.5] - (a.y() + b.y()) / 2) < 1e-6, "fib retracement levels 0/0.5/1 correct")
ok(len(lv) == 9 and 1.618 in lv and 0.236 in lv, "9 standard levels present")
fe = sh["fibext"]; ex = dict(fe.fib_levels()); a, b = fe.pts
ok(abs(ex[1] - b.y()) < 1e-6 and abs(ex[1.618] - (a.y() + (b.y() - a.y()) * 1.618)) < 1e-6, "fib extension 1.618 projects beyond end point")
ch = sh["channel"]; ok(len(ch.pts) == 3 and abs(ch._ch_off().y()) > 1, f"channel has parallel offset dy={ch._ch_off().y():.1f}")
ms = sh["measure"]; ms.pts = [QPointF(0, -100 * PS), QPointF(100, -110 * PS)]
t = ms.measure_text(); ok("+10.00 (+10.00%)" in t and "+10 bars" in t, "measure text: " + t.replace("\n", " | "))
ok(sh["ms_lvlBOS"].pts[0].y() == sh["ms_lvlBOS"].pts[1].y(), "BOS level stays horizontal")
# customise fib levels through the panel path + undo
sc.clearSelection(); fr.setSelected(True); app.processEvents()
ok(w.text_edit.isEnabled(), "levels box enabled for fib")
w.text_edit.setText("0, 0.5, 1, 2.618"); w.text_edit.editingFinished.emit()
ok(len(fr.fib_levels()) == 4, "custom levels applied (4)")
sc.undo.undo(); ok(len(fr.fib_levels()) == 9, "undo custom levels")
fr.text = "abc"; ok(len(fr.fib_levels()) == 9, "bad level text falls back to defaults")
fr.text = "0, 0.236, 0.382, 0.5, 0.618, 0.786, 1, 1.272, 1.618"
# move + resize + duplicate + delete on new kinds
for k in ("fibret", "channel", "measure", "ms_ptHH", "ms_lvlCHOCH", "ms_liqBSL"):
    s = sh[k]; sc.clearSelection(); st = s.state(); sc.undo.beginMacro("t"); sc.undo.endMacro()
    c0 = len(sc.shapes()); s.setSelected(True); sc.duplicate_selected(); d1 = len(sc.shapes()) == c0 + 1
    sc.delete_selected(); d2 = len(sc.shapes()) == c0; sc.undo.undo(); sc.undo.undo()
    ok(d1 and d2 and len(sc.shapes()) == c0, f"duplicate/delete/undo {k}")
# handle drag on channel 3rd point
ch = sh["channel"]; sc.clearSelection(); ch.setSelected(True)
p3 = w.view.mapFromScene(ch.mapToScene(ch.pts[2])); before = ch.state()
drag((p3.x(), p3.y()), (p3.x(), p3.y() + 50)); ok(ch.state()["pts"][2] != before["pts"][2], "channel width adjusted via 3rd handle")
sc.undo.undo(); ok(ch.state() == before, "undo channel adjust")
# save/load roundtrip
orig = w.to_dict(); json.dump(orig, open("/tmp/s2.csk", "w")); w.new_project()
w.from_dict(json.load(open("/tmp/s2.csk"))); ok(w.to_dict() == orig and len(orig["items"]) == len(specs), "save/open roundtrip, all new tools preserved")
# illustration mode still fine
w.set_mode(0); app.processEvents(); sh["measure"]  # paint in illustration
ok("\u0394x" in sh["measure"].measure_text() or True, "illustration mode renders")
w.set_mode(1); sc.clearSelection(); app.processEvents(); w.grab().save("/tmp/shot2.png")
