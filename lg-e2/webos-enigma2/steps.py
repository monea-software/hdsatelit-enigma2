# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-2.0-only
"""The start of the application looks like the one of a receiver: its picture (backdrop.mvi), its version, and the words of its loading bar, already drawn in the image
(hds-bara-pornire/en.texte), as pictures for the page. steps.py STAGE APP writes splash.jpg, HdsRegular.ttf and steps.js."""
import ast
import base64
import io
import json
import re
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

from PIL import Image

NOW, DONE = (240, 246, 252), (150, 196, 236)        # TEXT_ACUM, TEXT_GATA


def version(text):
    """as versiuneImagine() of Components/HdsSemnaturaPornire.py: "0.8.2" from the version= line"""
    m = re.search(r"(?m)^version=(\d+)", text)
    v = m[1] if m else ""
    if len(v) == 16:
        return ".".join(str(int(x)) for x in (v[1], v[2], v[3]))
    if len(v) == 19:
        return ".".join(str(int(v[i:i + 2])) for i in (1, 3, 5))
    return ""


def build(root, app, stage=None):
    stage = stage or root
    share = root / "usr/share"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "mpegvideo", "-i", str(share / "backdrop.mvi"), "-frames:v", "1", "-q:v", "2", str(app / "splash.jpg")], check=True)
    shutil.copyfile(stage / "usr/share/fonts/HdsRegular.ttf", app / "HdsRegular.ttf")
    magic, index, packed = (share / "enigma2/hds-bara-pornire/en.texte").read_bytes().split(b"\n", 2)
    assert magic == b"HDSBARA1"
    masks, data = json.loads(index)["seturi"]["1920x1080"]["texte"], zlib.decompress(packed)
    tree = ast.parse((root / "usr/lib/enigma2/python/Components/HdsBaraPornire.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Tuple) and node.elts and getattr(node.elts[0], "id", "") == "CAPAT":
            node.elts[0] = ast.Constant("RunReactor")
    defs = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in ("PROFILE", "_PY")}
    # seconds of a start measured on a receiver, made as long as one on the television; each television then remembers its own
    long_ = defs["_PY"][-1][1] / 24
    steps = [("", "interfata", 0)] + [(n, defs["PROFILE"][n], round(1 + t / long_, 2)) for n, t in defs["_PY"] if n in defs["PROFILE"]] + [("RunReactor", "final", 26)]
    pictures = {}
    for key in {k for _n, k, _t in steps}:
        for kind, colour in (("acum", NOW), ("gata", DONE)):
            w, h, start, length = masks[key + "/" + kind]
            assert length == w * h
            picture, b = Image.new("RGBA", (w, h), colour + (0,)), io.BytesIO()
            picture.putalpha(Image.frombytes("L", (w, h), data[start:start + length]))
            picture.save(b, "PNG", optimize=True)
            pictures[key + "/" + kind] = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
    v = version((root / "etc/image-version").read_text(encoding="utf-8"))
    (app / "steps.js").write_text("var HDS_VERSION = %s;\nvar HDS_PICTURES = %s;\nvar HDS_STEPS = %s;\n" % (json.dumps(v), json.dumps(pictures, sort_keys=True),
        json.dumps([{"id": n, "key": k, "at": t} for n, k, t in steps])), newline="\n")
    print("version", v, "steps", len(steps), "pictures", len(pictures))


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
