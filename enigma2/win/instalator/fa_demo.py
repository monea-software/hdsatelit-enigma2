# WIN1112G: pozele demo ale instalatorului (demo/s1.png..s8.png, capturi din programul real) -> demo/s1.bmp..s8.bmp (24 biti, 960x540):
# TBitmapImage din Inno Setup nu incarca PNG ("Bitmap image is not valid"), doar BMP. Folosire: py -3.12 fa_demo.py
import os
from PIL import Image
aici = os.path.dirname(os.path.abspath(__file__))
for i in range(1, 9):
    im = Image.open(os.path.join(aici, "demo", "s%d.png" % i)).convert("RGB")
    im = im.resize((960, 540), Image.LANCZOS)
    im.save(os.path.join(aici, "demo", "s%d.bmp" % i), "BMP")
    print("s%d.bmp" % i, im.size)
