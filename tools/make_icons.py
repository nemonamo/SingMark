"""Render original SVG artwork to a Windows icon, plus matching toolbar icons."""
import os
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtGui import QImage,QPainter
from PySide6.QtCore import Qt

root=Path(__file__).resolve().parents[1]/"assets"
icons=root/"icons"
icons.mkdir(exist_ok=True)
paths={
    "open":'M3 7h7l2 3h9v10H3z M3 10V5h7l2 2h7v3',
    "save":'M5 3h12l4 4v14H3V3z M7 3v7h10V3 M7 21v-7h10v7',
    "new":'M14 3H5v18h14V8z M14 3v5h5 M8 14h8 M12 10v8',
    "pen":'m4 16-1 5 5-1L21 7l-4-4z M14 6l4 4',
}
for name,path in paths.items():
    (icons/(name+".svg")).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{path}" fill="none" stroke="#789c6c" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>',encoding="utf-8")
app=QApplication([])
renderer=QSvgRenderer(str(root/"singmark.svg"))
image=QImage(256,256,QImage.Format.Format_ARGB32)
image.fill(Qt.GlobalColor.transparent)
painter=QPainter(image)
renderer.render(painter)
painter.end()
assert image.save(str(root/"singmark.ico"))
assert image.save(str(root/"singmark.png"))
print("SingMark icons generated")
