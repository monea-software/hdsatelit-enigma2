#!/bin/bash
# WIN1112A: copiaza arborele win1112a peste copia de compilare (pastreaza orele, ca make sa refaca numai ce s-a schimbat)
tar -c --exclude=.git -C ${HDS_WIN_IMAGE:-/d/Programare/hdsatelit-image-win1112a} . | tar -x -C ${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/e2
# Windows are sistem de fisiere fara deosebire intre litere mari/mici: <Python.h> gaseste lib/python/python.h.
# In COPIA de compilare redenumim antetul nostru (in arborele git ramane python.h, ca pe Linux).
cd ${HDS_WIN_BUILD:-/d/Programare/tools/win-build}/e2
if [ -f lib/python/python.h ]; then
  mv lib/python/python.h lib/python/hdspython.h
fi
grep -rlE "lib/python/python\.h|\"python\.h\"|<python\.h>" --include=*.cpp --include=*.h --include=*.i --include=*.am --include=*.in --include=Makefile* . 2>/dev/null | xargs -r sed -i -E 's#lib/python/python\.h#lib/python/hdspython.h#g; s#"python\.h"#"hdspython.h"#g'
grep -q " -Werror " configure && sed -i "s/ -Werror / -Wno-format /g" configure.ac configure
# la fel: <SDL.h> gaseste lib/gdi/sdl.h
if [ -f lib/gdi/sdl.h ]; then mv lib/gdi/sdl.h lib/gdi/hdssdl.h; fi
grep -rlE "lib/gdi/sdl\.h|\"sdl\.h\"" --include=*.cpp --include=*.h --include=*.am --include=*.in --include=Makefile* . 2>/dev/null | xargs -r sed -i -E 's#lib/gdi/sdl\.h#lib/gdi/hdssdl.h#g; s#"sdl\.h"#"hdssdl.h"#g'
# UINT32 din basetsd.h (Windows) se loveste de functia UINT32() din dvb_ci: redenumita in copie
grep -rlE "\bUINT32\b" lib/dvb_ci 2>/dev/null | xargs -r sed -i -E 's/\bUINT32\b/HDS_UINT32/g'
