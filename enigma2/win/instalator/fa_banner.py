# WIN1112H: bannerele de pe pagina de progres a instalatorului, ca BMP la 100/150/200% (latimea zonei 552/828/1104 px), aspectul 1650:525 pastrat, scalare LANCZOS,
# pentru TOATE cele 21 de limbi ale instalatorului. Sursa: bannerele produsului „windows” facute de generatorul nostru
# D:/Programare/hdsatelit-unelte/reclame-e2/banner-forum/fa_banner_2200x700.py --produs windows (produse/hdsatelit-banner-windows-<limba>-2200x700.png).
# Folosire: py -3.12 fa_banner.py <dosar produse> <dosar poze iesire>
import sys, os, glob
from PIL import Image
src, out = sys.argv[1:3]
for f in glob.glob(os.path.join(out, "banner-*.bmp")): os.remove(f)
n = 0
for l in ("en", "ro", "de", "fr", "it", "es", "pt", "ptbr", "nl", "pl", "cs", "sk", "hu", "ru", "uk", "tr", "bg", "el", "hr", "sr", "ar"):
    im = Image.open(os.path.join(src, "hdsatelit-banner-windows-%s-2200x700.png" % l)).convert("RGB")
    for k, w in (("100", 552), ("150", 828), ("200", 1104)):
        im.resize((w, round(w * 525 / 1650)), Image.LANCZOS).save(os.path.join(out, "banner-%s-%s.bmp" % (l, k))); n += 1
print("ok", n)
