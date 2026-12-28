# -*- coding: utf-8 -*-
"""E2A2412A: NAME-1280x720.bgra -> PNG over a grey picture (so that what is transparent is seen).   py -3.12 brute_png.py FOLDER"""
import glob
import re
import sys

from PIL import Image

for f in sorted(glob.glob(sys.argv[1] + "/*.bgra")):
	w, h = map(int, re.search(r"(\d+)x(\d+)\.bgra$", f).groups())
	i = Image.frombuffer("RGBA", (w, h), open(f, "rb").read(), "raw", "BGRA", 0, 1)
	f2 = Image.new("RGBA", (w, h), (70, 80, 90, 255))
	f2.alpha_composite(i)
	f2.convert("RGB").save(f[:-5] + ".png")
	print(f[:-5] + ".png")
