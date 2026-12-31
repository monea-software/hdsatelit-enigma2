# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# Keep the actual player selection and wait for the movie before detecting a channel switch.
# The append also reaches the OE-Alliance recipe with the same name (lower priority, never built here); without this
# path its parse cannot find the patch and stops the whole build.
FILESEXTRAPATHS:prepend := "${THISDIR}/files:"
PR:append = ".hdsplayer2"
SRC_URI:append = " file://youtube-asteapta-pornirea.patch"

do_install:append() {
    install -m 0644 ${UNPACKDIR}/youtube-asteapta-pornirea.patch ${D}${datadir}/licenses/${PN}/
}

python do_patch:append() {
    import os
    path = os.path.join(d.getVar("S"), "src", "compat.py")
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as stream:
        source = stream.read()
    if "def hds_player(" not in source:
        return
    marker = "# Resolve the actual replacement before choosing a DASH path."
    if marker in source:
        return
    before = "def hds_player(url, player):\n\tplayer = int(player)\n"
    if source.count(before) != 1:
        bb.fatal("The YouTube player compatibility helper has changed")
    after = before + (
        "\t# Resolve the actual replacement before choosing a DASH path.\n"
        "\tif player == 4097:\n"
        "\t\ttry:\n"
        "\t\t\tfrom Components.config import config\n"
        "\t\t\tservice = config.plugins.serviceapp.servicemp3\n"
        "\t\t\treplacement = {\"exteplayer3\": 5002, \"gstplayer\": 5001}.get(service.player.value)\n"
        "\t\t\tif service.replace.value and replacement and hds_registered(replacement):\n"
        "\t\t\t\tplayer = replacement\n"
        "\t\texcept (ImportError, AttributeError):\n"
        "\t\t\tpass\n")
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(source.replace(before, after))
}
