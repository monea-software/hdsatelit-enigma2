# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# 0.7.5 (MA8, 15.11.2026; TODO 05.11 14:43): pluginul faad (decodorul AAC prin libfaad2, gst-plugins-bad ext/faad) pentru
# egalizatorul imaginii, care decodeaza in procesor posturile AAC (lib/service/hdsegalizator.cpp, elementul "faad").
# Optiunea "faad" exista in reteta din openembedded-core (PACKAGECONFIG[faad] = "-Dfaad=enabled,-Dfaad=disabled,faad2"; faad e
# in GSTREAMER_GPL, deci reteta pune singura -Dgpl=enabled). faad2 are LICENSE_FLAGS commercial, primit deja in hdsatelit.conf
# (LICENSE_FLAGS_ACCEPTED). Se face numai subpachetul gstreamer1.0-plugins-bad-faad; il cere hdsatelit-base numai pe masinile
# care au deja libfaad2 (packagegroups/hdsatelit-base.bbappend). Umbrela plugins-bad nu intra in imagine.
# Fara PR nou: celelalte pachete plugins-bad raman aceleasi; pachetul nou il aduce hdsatelit-base (PR-ul lui urca).
PACKAGECONFIG:append = " faad"

# paza: daca un strat de mai sus scoate optiunea, constructia se opreste aici, nu la receptor
do_install:append() {
	[ -f ${D}${libdir}/gstreamer-1.0/libgstfaad.so ] || bbfatal "gstreamer1.0-plugins-bad: pluginul faad nu s-a construit (PACKAGECONFIG faad)"
}

PR:append = ".hds3"
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"

# Timpii DASH sunt deja in ceasul prezentarii; inceputul listei nu se aduna iar.
SRC_URI:append = " file://0006-dash-bad-seek-relative-to-segment.patch"

# The legacy player adds Period start to fragment times itself.
SRC_URI:append = " file://0007-dash-period-relative-output.patch"

# JRZ0112A (01.12.2026): interfata cadea cu semnalul 11 in gst_mpd_client_get_next_segment_availability_start_time
# (libgstdash.so+0x22d4c, SF8008 0.8.0): reimprospatarea manifestului lasa in pad-uri pointeri spre clientul eliberat.
# Noul client se publica numai dupa ce toate fluxurile lui sunt pregatite, iar o reimprospatare cu alt numar de fluxuri
# se ignora, cu clientul vechi pastrat intreg.
SRC_URI:append = " file://0009-dash-transactional-stream-update.patch"

# The common source can already carry this correction, with its regression.
# Keep that patch once, and verify its exact content before omitting our copy.
HDS_DASH_BASE_SEEK_SHA256 = "a63a71be4f78381fc0e72143ce1124d4187d0098ca4f6432c77aaf659a0245e5"
python __anonymous() {
    import hashlib
    base_name = '0010-dash-fix-sliding-window-seek.patch'
    own_name = '0006-dash-bad-seek-relative-to-segment.patch'
    sources = (d.getVar('SRC_URI') or '').split()
    name = lambda source: source.split(';', 1)[0].rsplit('/', 1)[-1]
    base = [source for source in sources if name(source) == base_name]
    if not base:
        d.setVar('HDS_DASH_SEEK_PATCH_PROVIDER', own_name)
        return
    if len(base) != 1 or d.getVar('PV') != '1.28.8':
        bb.fatal('DASH: review the common patch chain for this source version')
    path = bb.utils.which(d.getVar('FILESPATH'), base_name)
    if not path:
        bb.fatal('DASH: common seek patch is listed but missing')
    with open(path, 'rb') as stream:
        actual = hashlib.sha256(stream.read()).hexdigest()
    if actual != d.getVar('HDS_DASH_BASE_SEEK_SHA256'):
        bb.fatal('DASH: common seek patch changed; review before replacing the local correction')
    d.setVar('SRC_URI', ' '.join(source for source in sources if name(source) != own_name))
    d.setVar('HDS_DASH_SEEK_PATCH_PROVIDER', base_name)
}

# Duratele Restart pot avea mai mult de 24 ore; acumularea ramane verificata.
SRC_URI:append = " file://0008-dash-duration-elapsed-hours.patch"
