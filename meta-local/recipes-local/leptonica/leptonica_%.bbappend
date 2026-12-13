# HDSatelit: formatele originale Leptonica, inclusiv citire/scriere din memorie.
# jpeg, tiff, libpng si zlib vin din reteta de baza; giflib/openjpeg sunt optiunile ei.
PR:append = ".lpf1012a"
PACKAGECONFIG:append = " giflib openjpeg webp"
PACKAGECONFIG[webp] = "--with-libwebp --with-libwebpmux,--without-libwebp --without-libwebpmux,libwebp"

# Reteta de baza opreste WebP separat de PACKAGECONFIG.
EXTRA_OECONF:remove = "--without-libwebp"
EXTRA_OECONF += "--with-zlib --with-libpng --with-jpeg --with-libtiff"

# Nu acceptam succesul configure cu un codec lipsa si functiile lui stub.
do_configure:append() {
    for codec in LIBZ LIBPNG LIBJPEG LIBGIF LIBTIFF LIBWEBP LIBWEBP_ANIM LIBJP2K; do
        if ! grep -Eq "^#define HAVE_${codec} 1$" ${B}/config_auto.h; then
            bbfatal "Leptonica: suportul ${codec} lipseste dupa configure"
        fi
    done
}
