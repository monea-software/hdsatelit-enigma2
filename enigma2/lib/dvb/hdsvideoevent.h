/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsvideoevent.h (HBC1112A): citirea evenimentelor decodorului video (ioctl VIDEO_GET_EVENT) intr-un tampon mai mare decat
 * structura video_event din antetele cu care e construit enigma2. Un driver al gazdei (la oaspetele multiboot, nucleul
 * gazdei, ex. Dreambox Two cu nucleul 4.9) poate scrie o structura mai lunga decat cea din antetele noastre; iesirea din
 * ioctl ar strica atunci stiva functiei, iar stiva ei sta peste cadrele interpretorului Python (bucla principala se
 * cheama din Python): cadere la intamplare in libpython, la alt loc de fiecare data. Tamponul mare, adus la zero, nu mai
 * lasa driverul sa scrie in afara lui; apoi se copiaza numai cat are structura noastra. Scris fara enigma2: probele de pe PC
 * il compileaza singure, cu un driver de proba care scrie mai mult.
 */

#ifndef __lib_dvb_hdsvideoevent_h
#define __lib_dvb_hdsvideoevent_h

#include <string.h>

namespace hdsvideoevent
{
	enum { TAMPON = 256 };

	/* io(void *tampon) -> rezultatul ioctl-ului (negativ = eroare); Eveniment = struct video_event din antete.
	   Tamponul are TAMPON octeti, aliniat; un Eveniment mai mare decat TAMPON nu se citeste (-1). */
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
