# SPDX-License-Identifier: GPL-2.0-only
# Keep the original file, including its SONAME. Retain the recipe's links and headers.
PR:append:spiderx4k = ".spx1"
do_install:append:spiderx4k() {
    install -m 0755 ${S}/lib/libMali.so ${D}${libdir}/libMali.so
}
