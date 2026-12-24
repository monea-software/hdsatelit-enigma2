"""Build two installable skins from the same HD Satelit sources as the image."""
from pathlib import Path
import shutil
import sys
import xml.etree.ElementTree as ET


THEMES = {
    "HDS-Laguna": ("pro", "09232E", "006776", "78E9E4", "183B47", "2C535D"),
    "HDS-Onix": ("simplu", "151519", "843451", "FFACC6", "30252E", "543748"),
}


def generate(source, root):
    for name, (layout, panel, accent, light, cell, now) in THEMES.items():
        doc = ET.parse(source / "skin.xml")
        skin = doc.getroot()
        overlay = ET.parse(source / ("skin_" + layout + ".xml"))
        # Preserve every base screen not covered by the layout, including future additions.
        screens = overlay.findall("screen")
        replace = {e.get("name") for e in screens}
        for e in skin.findall("screen"):
            if e.get("name") in replace:
                skin.remove(e)
        skin.extend(screens)
        palette = dict(hdsPanel=panel, hdsPanelSolid=panel, hdsPanelDialog=panel,
                       hdsPanelSoft=panel, hdsBrand=accent, hdsBrandLight=light,
                       hdsTrack=cell, hdsCell=cell, hdsCellNow=now, key_back=cell)
        for e in skin.findall("colors/color"):
            role = e.get("name")
            if role in palette:
                e.set("value", e.get("value")[:3] + palette[role])
        dest = root / name
        dest.mkdir(exist_ok=True)
        doc.write(dest / "skin.xml", encoding="utf-8", xml_declaration=True)
        shutil.copyfile(Path(__file__).with_name(name + ".png"), dest / "prev.png")


if __name__ == "__main__":
    generate(Path(sys.argv[1]), Path(sys.argv[2]))
