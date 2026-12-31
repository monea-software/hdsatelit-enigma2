#!/bin/bash
# WIN1112B: copiaza numai fisierele date (cai relative la arbore) in copia de compilare, cu aceleasi redenumiri ca sync.sh. Folosire: sync_rapid.sh lib/gdi/sdl.cpp ...
A=${HDS_WIN_IMAGE:-/d/Programare/hdsatelit-image-win1112a}; C=${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/e2
for f in "$@"; do
  cp "$A/$f" "$C/$f"
  sed -i -E 's#lib/python/python\.h#lib/python/hdspython.h#g; s#"python\.h"#"hdspython.h"#g; s#lib/gdi/sdl\.h#lib/gdi/hdssdl.h#g; s#"sdl\.h"#"hdssdl.h"#g' "$C/$f"
done
