# Pozele expertului instalatorului (WizardImageFile / WizardSmallImageFile) din sigla HD Satelit (data/skin_default/skinlogo.png).
# Folosire: py -3.12 fa_poze.py <radacina imaginii> <dosar iesire>   (scrie mare-100.bmp, mare-200.bmp, mica-100.bmp, mica-200.bmp)
import sys
from PIL import Image, ImageDraw, ImageFont

rad, out = sys.argv[1], sys.argv[2]
logo = Image.open(rad + "/data/skin_default/skinlogo.png").convert("RGBA")
icon = logo.crop((50, 40, 200, 175))  # cadranul (antena) din sigla
px = icon.load()  # fundalul albastru devine transparent, cadranul (albastru deschis si alb) ramane, cu margini netede
for yy in range(icon.height):
    for xx in range(icon.width):
        r, g, bl, al = px[xx, yy]
        t = max(0.0, min(1.0, (bl - 150) / 60.0)) if bl > r + 20 or bl > 200 else 0.0
        px[xx, yy] = (r, g, bl, int(255 * t * (al / 255)))

def font(px, bold=True):
    for f in ("C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        try:
            return ImageFont.truetype(f, px)
        except Exception:
            pass
    return ImageFont.load_default()

def mare(k):
    w, h = int(164 * k), int(314 * k)
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):  # degrade de sus (albastru HD Satelit) in jos (aproape negru)
        t = y / h
        d.line([(0, y), (w, y)], fill=(int(21 + (14 - 21) * t), int(75 + (24 - 75) * t), int(122 + (34 - 122) * t)))
    ic = icon.resize((int(110 * k), int(110 * k * icon.height / icon.width)), Image.LANCZOS)
    im.paste(ic, ((w - ic.width) // 2, int(40 * k)), ic)
    for i, (txt, px, col) in enumerate((("HD Satelit", 24, (255, 255, 255)), ("Windows", 20, (186, 226, 252)), ("Enigma2", 13, (140, 190, 230)))):
        f = font(int(px * k), i < 2)
        tw = d.textlength(txt, font=f)
        d.text(((w - tw) / 2, int((170 + [0, 30, 62][i]) * k)), txt, font=f, fill=col)
    f = font(int(10 * k), False)
    tw = d.textlength("hdsatelit.com", font=f)
    d.text(((w - tw) / 2, int(288 * k)), "hdsatelit.com", font=f, fill=(140, 190, 230))
    return im

def mica(k):
    s = int(55 * k)
    im = Image.new("RGB", (s, s), (21, 75, 122))
    ic = icon.resize((int(46 * k), int(46 * k * icon.height / icon.width)), Image.LANCZOS)
    im.paste(ic, ((s - ic.width) // 2, (s - ic.height) // 2), ic)
    return im

for k, n in ((1, "100"), (1.5, "150"), (2, "200")):
    mare(k).save("%s/mare-%s.bmp" % (out, n))
    mica(k).save("%s/mica-%s.bmp" % (out, n))
print("ok")

# pictograma instalatorului si a scurtaturilor
big = icon.resize((256, int(256 * icon.height / icon.width)), Image.LANCZOS)
sq = Image.new("RGBA", (256, 256), (0, 0, 0, 0)); sq.paste(big, (0, (256 - big.height) // 2), big)
sq.save(out + "/hdsatelit.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
