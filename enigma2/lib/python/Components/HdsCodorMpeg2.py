# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsCodorMpeg2.py: image boot screen encoder, seen from Python.
#
# Components/HdsEcranePornire.py performs the conversion ONLY through this module: converteste() calls faceEcranPornire
# below, without any backup tool (gst-launch/mpeg2enc/ffmpeg do not have a size gate).
# faceEcranPornire calls the function from enigma2 (lib/gdi/ecranpornire.cpp), which:
#   - reads image size from header and stops if too large, BEFORE requesting memory;
#   - decodes JPG or PNG with libjpeg / libpng (both already in image);
#   - rotates image by EXIF tag (phone photo held vertically);
#   - brings it to 1920x1080 without distortion, cropping symmetrically what exceeds;
#   - writes a bottom row only if provided one (image gives empty text: the row with sites and version is written by the
#     interface over the photo, at boot, Components/HdsSemnaturaPornire.py);
#   - encodes it as an MPEG-2 I-frame (lib/gdi/mpeg2intra.cpp) and writes the requested
# file. So the receiver does not need any tool outside the image for the user's picture.
#
# The working file (/usr/share/backdrop.mvi) is not touched here: we write the requested file, and HdsEcranePornire moves
# it to its place (writes to .nou and does os.replace).

from enigma import faEcranPornire

# Boot quantization code (1..31; lower = better photo and larger file). 4 is the one from the recipe gallery and gives files
# under 350 KB for ordinary photos. If the file turns out too large, the enigma2 function retries on its own with
# harsher quantization.
CUANTIZARE = 4


def N_(text):
    """Marks a text for xgettext (--keyword=N_) without translating it now: table is translated at use."""
    return text


# What the encoder replied, in human words (codes are written in lib/gdi/ecranpornire.h); translated at use.
MESAJE = {
    -1: N_("poza nu mai există sau nu poate fi citită"),
    -2: N_("fișierul ales nu este o poză JPG sau PNG"),
    -3: N_("poza are prea mulți pixeli (peste 24 de milioane)"),
    -4: N_("poza pare stricată și nu a putut fi citită"),
    -6: N_("nu s-a putut scrie textul: lipsește fontul interfeței"),
    -7: N_("poza nu a putut fi codată"),
    -8: N_("fișierul nu a putut fi scris în memoria receptorului"),
    -9: N_("poza are prea multe detalii mărunte și nu încape ca ecran de pornire; alege o poză mai simplă"),
}


def _t(text):
    """Translation enigma2 (_ function from builtins), or the text itself on PC."""
    try:
        return _(text)  # noqa: F821
    except NameError:
        return text


def faceEcranPornire(cale_poza, cale_mvi, rand_jos=""):
    """User picture -> MPEG-2 I-frame of 1920x1080, without text (rand_jos empty) or with the given line written below.

    That's how HdsEcranePornire.converteste() calls it: returns true if it wrote the file, and throws an exception with the
    reason if not (reason reaches the message shown to the user).
    """
    cod = faEcranPornire(cale_poza, cale_mvi, rand_jos or "", CUANTIZARE)
    if cod:
        raise RuntimeError(_t(MESAJE[cod]) if cod in MESAJE else _t("codorul a răspuns %d") % cod)
    return True
