# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# AS331: 1 video, 2 OSD transparent pe negru, 3 video cu OSD.
# Zoomul mareste numai stratul OSD al LCD-ului; televizorul ramane neschimbat.
import os
import sys
import time
import subprocess
from PIL import Image, ImageChops

W, H = 400, 240


def osd_marit(im, zoom):
    im = im.convert("RGBA")
    zoom = max(100, min(200, int(zoom)))
    if zoom > 100:
        w, h = im.size
        cw, ch = max(1, w * 100 // zoom), max(1, h * 100 // zoom)
        bbox = im.getchannel("A").getbbox()
        cx, cy = ((bbox[0] + bbox[2]) // 2, (bbox[1] + bbox[3]) // 2) if bbox else (w // 2, h // 2)
        x, y = max(0, min(w - cw, cx - cw // 2)), max(0, min(h - ch, cy - ch // 2))
        im = im.crop((x, y, x + cw, y + ch))
    return im.resize((W, H), Image.Resampling.LANCZOS)


def octeti_lcd(im):
    # Formatul confirmat de AS171 pe DM900: BGR_565_LE.
    b, g, r = im.convert("RGB").split()
    lo = ImageChops.add(r.point(lambda x: x >> 3), g.point(lambda x: ((x >> 2) & 7) << 5))
    hi = ImageChops.add(b.point(lambda x: (x >> 3) << 3), g.point(lambda x: x >> 5))
    return Image.merge("LA", (lo, hi)).tobytes()


def main():
    pauza = float(sys.argv[1]) if len(sys.argv) > 1 else 0.4
    mod = sys.argv[2] if len(sys.argv) > 2 else "1"
    zoom = int(sys.argv[3]) if len(sys.argv) > 3 else 100
    baza = "/tmp/lcdtv-%d" % os.getpid()
    jpg, png, tmp = baza + ".jpg", baza + ".png", baza + ".tmp"

    def captura(optiuni, cale):
        subprocess.run(["grab"] + optiuni + [cale], check=True, timeout=4,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with Image.open(cale) as im:
            return im.copy()

    raportat = False
    try:
        while os.getppid() != 1:
            try:
                inceput = time.monotonic()
                if mod == "1" or (mod == "3" and zoom == 100):
                    opt = ["-v"] if mod == "1" else []
                    im = captura(opt + ["-j", "75", "-r", str(W)], jpg).convert("RGB").resize((W, H))
                else:
                    osd = osd_marit(captura(["-o", "-p"], png), zoom)
                    if mod == "3":
                        im = captura(["-v", "-j", "75", "-r", str(W)], jpg).convert("RGBA").resize((W, H))
                    else:
                        im = Image.new("RGBA", (W, H), (0, 0, 0, 255))
                    im = Image.alpha_composite(im, osd).convert("RGB")
                date = octeti_lcd(im)
                with open(tmp, "wb") as f:
                    f.write(date)
                os.replace(tmp, "/tmp/lcdtv.raw")
                if not raportat:
                    print("AS331 LCD mode=%s zoom=%s frame=%s capture=%.3fs" %
                          (mod, zoom, len(date), time.monotonic() - inceput), flush=True)
                    raportat = True
            except Exception as e:
                print("lcdtv: %s" % e, flush=True)
                time.sleep(2)
            time.sleep(pauza)
    finally:
        for cale in (jpg, png, tmp):
            try:
                os.unlink(cale)
            except OSError:
                pass


if __name__ == "__main__":
    main()
