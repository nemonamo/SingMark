"""Shared light/dark colors for Qt stylesheets and custom-painted widgets."""
import re
from PySide6.QtGui import QColor, QPalette

DARK_COLORS = {
    "#f5f4f0":"#151b18", "#273b30":"#dbe8df", "#87917e":"#a0b0a4",
    "#8b9b72":"#acc697", "#ffffff":"#202922", "#e2e7d8":"#354339",
    "#f4f7eb":"#253127", "#cfdcba":"#42573e", "#f8faef":"#19251e",
    "#dbe2d1":"#405043", "#edf2e3":"#303f32", "#b8cba1":"#79956b",
    "#dce7ca":"#3c503d", "#adb4a3":"#718276", "#f0f1ed":"#202821",
    "#e6e8e1":"#303b32", "#2c5b40":"#356948", "#3d7050":"#427d59",
    "#a06c5c":"#e0a18f", "#fcfdf9":"#1b231e", "#dce3d1":"#425044",
    "#d8e5be":"#476344", "#7b9b58":"#91b477", "#e3edce":"#3c5436",
    "#fbfcf8":"#222d25", "#e1e7d7":"#37483b", "#ecf3dc":"#324b36",
    "#b4c994":"#719566", "#304b2a":"#dbedd3", "#f1f5e7":"#2d3b30",
    "#758467":"#b0c1a3", "#b6c6a0":"#718765", "#557c3e":"#709857",
    "#e1e7d8":"#394638", "#719157":"#8fb773", "#356044":"#93c7a0",
    "#f4f5ef":"#19211b", "#cbd7ba":"#4a6045", "#839175":"#b1c2a6",
    "#efefe9":"#19221c", "#edf0e6":"#26352a", "#dfeacb":"#3b5134",
    "#36542c":"#d9efcf", "#f1f4e9":"#26332a", "#9ca68e":"#a8b79b",
    "#dbe9bf":"#3a5133", "#b9c7a4":"#68845c", "#8e9a7f":"#a6b698",
    "#2f6443":"#c0e5ae", "#7e8b71":"#aabd9e", "#31583b":"#d8efcb",
    "#8b957f":"#b2c2a5", "#7b7355":"#d0c6a1", "#6f8e4f":"#a0c77d",
    "#ad4938":"#ffac96", "#416c35":"#b1d699", "#af604c":"#ffa58d",
}


def theme_color(color,dark):
    return DARK_COLORS.get(color.lower(),color) if dark else color


def stylesheet(base,dark):
    if not dark:
        return base
    result = re.sub(r"#[0-9a-fA-F]{6}",lambda m:theme_color(m.group(),True),base)
    result = result.replace("background: white","background: #202922")
    return result + "\nQLabel#ContextLyric { color:#809384; font-size:17px; }"


def palette(dark,standard):
    result = QPalette(standard)
    if dark:
        for role,color in ((QPalette.ColorRole.Window,"#151b18"),(QPalette.ColorRole.WindowText,"#dbe8df"),
                           (QPalette.ColorRole.Base,"#1b231e"),(QPalette.ColorRole.AlternateBase,"#26352a"),
                           (QPalette.ColorRole.Text,"#dbe8df"),(QPalette.ColorRole.Button,"#202922"),
                           (QPalette.ColorRole.ButtonText,"#dbe8df"),(QPalette.ColorRole.Highlight,"#476344"),
                           (QPalette.ColorRole.HighlightedText,"#ffffff"),(QPalette.ColorRole.PlaceholderText,"#8c9e90")):
            result.setColor(role,QColor(color))
    return result
