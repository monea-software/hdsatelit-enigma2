# HD Satelit Windows: poza de pornire (PNG) -> BMP 1280x720 pentru ecranul de pornire din fereastra (sdl.cpp, HDS_PORNIRE_BMP)
import sys
from PIL import Image
im = Image.open(sys.argv[1]).convert("RGB")
sc = max(1280 / im.width, 720 / im.height)
im = im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS)
x, y = (im.width - 1280) // 2, (im.height - 720) // 2
im.crop((x, y, x + 1280, y + 720)).save(sys.argv[2], "BMP")
