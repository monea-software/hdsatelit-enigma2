# WIN1112H: pozele instalatorului, iconitele si ecranul de pornire din SIGLA ADEVARATA HD SATELIT (hdsatelit-logo.svg / hdsatelit-logo-inchis.svg ale forumului:
# D:/Programare/hdsatelit-forum/public/assets), nimic desenat de noi. Fara desene generate: numai sigla randata cu Inkscape si litera „HD” decupata din ea.
# Folosire: py -3.12 fa_sigla.py <dosar cu logo.png si logo-inchis.png (randate la 2080 px latime)> <dosar poze iesire> <dosar launcher>
# Iesiri: poze/mare-{100,150,200}.bmp, poze/mica-{100,150,200}.bmp, poze/hdsatelit.ico (16,32,48,256), launcher/hdsatelit.ico, poze/pornire-windows.png (1280x720)
import sys, os
from PIL import Image, ImageDraw, ImageFont
src, poze, lans = sys.argv[1:4]
logo = Image.open(os.path.join(src, "logo.png")).convert("RGBA")
logo = logo.crop(logo.getbbox())
inchis = Image.open(os.path.join(src, "logo-inchis.png")).convert("RGBA")
inchis = inchis.crop(inchis.getbbox())
# „HD”: literele pana la prima coloana goala dupa D (sigla are HD si SAT despartite de un gol in canal alfa)
al = logo.split()[3]
x = 0; w, h = logo.size; gol = None
cols = [al.crop((i, 0, i + 1, h)).getbbox() is None for i in range(w)]
inceput = False
for i in range(w):
    if not cols[i]: inceput = True
    elif inceput and cols[i] and i > w * 0.1:   # prima coloana goala dupa litere = intre D si S? (D si S se ating pe unele randuri: se taie dupa D la proportie)
        gol = i; break
HD = logo.crop((0, 0, 544, h)); HD = HD.crop(HD.getbbox())   # litera H si D: coloanele goale incep la x=544 (masurat pe sigla randata la 2080 px)
def font(px, bold=True):
    for f in ("C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arialbd.ttf"):
        try: return ImageFont.truetype(f, px)
        except Exception: pass
    return ImageFont.load_default()
def tile(n, fundal=(255, 255, 255, 255), rotund=True):
    im = Image.new("RGBA", (n * 4, n * 4), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    r = int(n * 4 * 0.18) if rotund else 0
    d.rounded_rectangle((0, 0, n * 4 - 1, n * 4 - 1), r, fill=fundal)
    m = int(n * 4 * 0.07)
    d.rounded_rectangle((m // 2, m // 2, n * 4 - 1 - m // 2, n * 4 - 1 - m // 2), max(r - m // 2, 0), outline=(56, 78, 160, 255), width=max(2, n // 8))
    aw = n * 4 - 2 * m - 2 * max(2, n // 8)
    hh = int(aw * HD.height / HD.width)
    hd = HD.resize((aw, hh), Image.LANCZOS)
    im.alpha_composite(hd, ((n * 4 - aw) // 2, (n * 4 - hh) // 2))
    return im.resize((n, n), Image.LANCZOS)
# iconita .ico: 16, 32, 48, 256
ic = [tile(n) for n in (16, 32, 48, 256)]
ic[3].save(os.path.join(poze, "hdsatelit.ico"), sizes=[(16, 16), (32, 32), (48, 48), (256, 256)], append_images=[ic[0], ic[1], ic[2]])
Image.open(os.path.join(poze, "hdsatelit.ico"))
import shutil; shutil.copy(os.path.join(poze, "hdsatelit.ico"), os.path.join(lans, "hdsatelit.ico"))
tile(256).save(os.path.join(poze, "hdsatelit-hd-256.png"))
# poza mica a expertului (55 x 55 la 100%) si cea mare (164 x 314)
for k, nume in ((1.0, "100"), (1.5, "150"), (2.0, "200")):
    n = int(55 * k); t = tile(n * 2).resize((n, n), Image.LANCZOS)
    fund = Image.new("RGB", (n, n), (255, 255, 255)); fund.paste(t, (0, 0), t); fund.save(os.path.join(poze, "mica-%s.bmp" % nume))
    W, H = int(164 * k), int(314 * k)
    im = Image.new("RGBA", (W, H), (255, 255, 255, 255)); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, int(6 * k)), fill=(56, 78, 160, 255))
    lw = int(144 * k); lh = int(lw * logo.height / logo.width)
    lg = logo.resize((lw, lh), Image.LANCZOS)
    y0 = int(112 * k)
    im.alpha_composite(lg, ((W - lw) // 2, y0))
    f = font(int(26 * k)); tw = d.textlength("Windows", font=f)
    d.text(((W - tw) / 2, y0 + lh + int(10 * k)), "Windows", font=f, fill=(56, 54, 56, 255))
    f = font(int(11 * k), False); tw = d.textlength("hdsatelit.com", font=f)
    d.text(((W - tw) / 2, H - int(30 * k)), "hdsatelit.com", font=f, fill=(56, 78, 160, 255))
    im.convert("RGB").save(os.path.join(poze, "mare-%s.bmp" % nume))
# ecranul de pornire din fereastra (1280 x 720, fundal inchis ca pana acum; sigla alba pentru fundal inchis, ca pe tema inchisa a forumului)
S = Image.new("RGBA", (1280, 720), (16, 24, 32, 255))
lw = 640; lh = int(lw * inchis.height / inchis.width)
S.alpha_composite(inchis.resize((lw, lh), Image.LANCZOS), ((1280 - lw) // 2, 260))
d = ImageDraw.Draw(S); f = font(44); tw = d.textlength("Windows", font=f)
d.text(((1280 - tw) / 2, 260 + lh + 24), "Windows", font=f, fill=(200, 210, 235, 255))
S.convert("RGB").save(os.path.join(poze, "pornire-windows.png"))
print("ok", HD.size)
