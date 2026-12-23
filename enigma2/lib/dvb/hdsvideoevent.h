/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsvideoevent.h (HBC1112A): reading video decoder events (ioctl VIDEO_GET_EVENT) into a buffer larger than
 * video_event struct from headers enigma2 is built with. A host driver (on multiboot guest, host kernel,
 * e.g., Dreambox Two with kernel 4.9) may write a struct longer than the one in our headers; ioctl exit would
 * then corrupt function stack, and its stack sits over Python interpreter frames (main loop is called
 * from Python): random crash in libpython, at a different place each time. Large buffer, zeroed out, no longer
 * lets driver write outside it; then only as much as our struct has is copied. Written without enigma2: PC tests
 * compile it alone, with a test driver that writes more.
 */

#ifndef __lib_dvb_hdsvideoevent_h
#define __lib_dvb_hdsvideoevent_h

#include <string.h>

namespace hdsvideoevent
{
	enum { TAMPON = 256 };

	/* io(void *buffer) -> ioctl result (negative = error); Event = video_event struct from headers.
	   Buffer is BUFFER bytes, aligned; an Event larger than BUFFER is not read (-1). */
	template <class Eveniment, class Citire>
	inline int citeste(Eveniment &iesire, Citire io)
	{
		if (sizeof(Eveniment) > TAMPON)
			return -1;
		union
		{
			unsigned char octeti[TAMPON];
			long long aliniere8;
			void *aliniere_p;
		} tampon;
		memset(&tampon, 0, sizeof(tampon));
		int r = io((void *)tampon.octeti);
		if (r < 0)
			return r;
		memcpy(&iesire, tampon.octeti, sizeof(Eveniment));
		return r;
	}
}

#endif
