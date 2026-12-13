# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# Contractul AV SM1 difera de DVB AV clasic. Un model nou nu se construieste
# accidental pe calea generica inainte de implementarea backendului propriu.
DEPENDS:append:gtmedia-combo = " alsa-lib"
do_configure:prepend:gtmedia-combo() {
    grep -q 'HAVE_HDS_AMLOGIC' "${S}/configure.ac" || bbfatal "SM1: backendul AV propriu lipseste din sursa HDS; vezi pregatirea GT Media"
}
