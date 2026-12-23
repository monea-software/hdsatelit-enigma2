/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef __ecranpornire_h
#define __ecranpornire_h

/*
 * Home screen (/usr/share/backdrop.mvi) made from the user picture.
 *
 * Two functions, following the form of savePNG from epng.h:
 *  - pregatesteEcranPornire: image (JPG or PNG) -> 1920x1080 surface, filled and symmetrically cropped; with
 *    a given rand_de_jos, and the bottom strip darkened as needed with the row written over it (empty = image
 *    without any text, as the image makes them now);
 *  - faEcranPornire: same surface, encoded as an MPEG-2 I-frame and written to the requested file. Without rand_de_jos it releases the
 *    GIL for the duration of the conversion (called from Python on a separate thread, does not hold the enigma2 thread).
 *
 * The working file (backdrop.mvi) is NOT touched here: the requested file is written, and moving it over the old
 * one is done by Components/HdsEcranePornire.aplica(), which writes alongside, does fsync and moves with os.replace.
 *
 * Boot signature (the row with the sites and the image version, over the picture placed by showiframe):
 *  - deseneazaSemnaturaPornire: a dark capsule with text, bottom, centered, drawn on OSD (gMainDC) at
 *    the dimensions of a 1920x1080 screen, shrunk on a smaller OSD (720x576 before skin). Returns 0, -1
 *    (empty text or missing OSD) or -6 (no font writes the text);
 *  - ascundeSemnaturaPornire: asks the desktop to redraw its location (at the first drawing of the interface).
 *
 * The paths and text are std::string, not const char *: a Python str with bytes that are not UTF-8 (a picture from
 * a USB stick, with a Latin-1 name) arrives intact via std::string, whereas a const char * would throw a TypeError
 * (measured).
 *
 * Return codes (0 = ready). Human-readable texts are written in Python for translation: -1
 *   image cannot be opened or read -2 image
 *   is neither JPEG nor PNG -3 image
 *   has too many pixels (see ECRAN_PORNIRE_MAXIM_PIXELI) -4 image
 *   could not be decoded (corrupt file) -5 reserved,
 *   unused (memory cannot be verified: enigma2 has no exceptions) -6 could not
 *   write bottom row (font not registered) -7 MPEG encoder 2
 *   (lib/gdi/mpeg2intra.h) could not encode image -8 requested file
 *   could not be written -9 image has too
 *   many details: even at quantization 31 the file does not fit under the threshold (deleted)
 */

#include <string>

#include <lib/gdi/gpixmap.h>

/* How large the chosen picture can be. Above that, decoding is not even attempted: enigma2 is compiled
   with -fno-exceptions, so a failed allocation cannot be caught and stops the receiver instead.
   At 32 bits per pixel, 24 million pixels means 96 MB, and an ordinary phone picture has 12. */
#define ECRAN_PORNIRE_MAXIM_PIXELI 24000000

SWIG_VOID(int) pregatesteEcranPornire(ePtr<gPixmap> &SWIG_OUTPUT, const std::string &poza, const std::string &rand_de_jos);

int faEcranPornire(const std::string &poza, const std::string &fisier, const std::string &rand_de_jos, int cod_cuantizare = 4);

int deseneazaSemnaturaPornire(const std::string &text);
void ascundeSemnaturaPornire();

#endif
