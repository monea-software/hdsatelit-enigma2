# WIN1112F: ajutoare pentru proba_demo: pas NUME [taste...] = trimite tastele (coduri virtuale hex) si face captura logica NUME.png
B=/d/Programare/tools/win-build; U=$HDS_RADACINA/hdsatelit-unelte-win1112a/unelte/win; OUT=${OUT:-$B/R/WIN1112F/demo}
export PATH=/d/Programare/tools/msys64/ucrt64/bin:$PATH
taste() { powershell.exe -NoProfile -File "$U/taste_fereastra.ps1" -Proces enigma2 -Taste "$1" -Pauza ${2:-700} | tail -1; }
cap() { rm -f $OUT/$1.bmp; cygpath -m "$OUT/$1.bmp" > $B/vroot/tmp/hds-captura-cere; sleep 3; py -3.12 -c "
from PIL import Image
im=Image.open('$(cygpath -m $OUT)/$1.bmp'); print('$1',im.size); im.convert('RGB').save('$(cygpath -m $OUT)/$1.png'); " ; rm -f $OUT/$1.bmp; }
