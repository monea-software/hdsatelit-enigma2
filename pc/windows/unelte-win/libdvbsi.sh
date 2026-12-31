#!/bin/bash
# WIN1112C: reface libdvbsi++ pentru Windows CU ORDINEA OCTETILOR CORECTA. Defect gasit pe 11.12 (proba tunerului simulat): fara __BYTE_ORDER definit,
# byte_stream.h alegea ramura big-endian (0 == 0), iar PAT/PMT/SDT/EIT se citeau cu octetii intorsi (tsid 1 -> 256, lungime 13 -> 3328, 437 de programe in loc de 1),
# deci PMT nu se cerea niciodata. Folosire (prin msys.sh): libdvbsi.sh   (sursele in $HDS_RADACINA/tools/win-src/libdvbsi)
cd /d/Programare/tools/win-src/libdvbsi/src || exit 1
make clean >/dev/null 2>&1
make -j8 CXXFLAGS="-g0 -O1 -D__BYTE_ORDER=1234 -D__BIG_ENDIAN=4321 -D__LITTLE_ENDIAN=1234 -Dbswap_16=__builtin_bswap16 -Dbswap_32=__builtin_bswap32 -Dbswap_64=__builtin_bswap64" 2>&1 | tail -3
make install 2>&1 | tail -2
