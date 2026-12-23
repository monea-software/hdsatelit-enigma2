/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsstatdvb5.h: signal level, quality, and errors from DVBv5 statistics (FE_GET_PROPERTY: DTV_STAT_CNR,
 * DTV_STAT_SIGNAL_STRENGTH, DTV_STAT_POST_ERROR_BIT_COUNT, DTV_STAT_ERROR_BLOCK_COUNT), for drivers that no longer
 * respond to old FE_READ_SNR / FE_READ_SIGNAL_STRENGTH / FE_READ_BER reads.
 *
 * WHY (XBS8, 22.11.2026; forum 801, Vu+ Uno 4K SE 0.7.7): Xbox One DVB-T2 USB tuner (mn88472 demodulator, tda18250
 * tuner) shows 0% power and quality, even though the picture is good. The mn88472 driver (both in Linux 4.12+ and in
 * Vu+ 4.1 kernel after the patch from our layer, mn88472-dvbv5-statistici.patch) provides values only via DTV_STAT_*;
 * old reads return EOPNOTSUPP.
 *
 * WHAT IT DOES: only when the old read fails, eDVBFrontend::hdsCitesteBrut (lib/dvb/frontend.cpp) requests the DVBv5
 * statistic here and scales it to what the rest of the image expects: quality:
 *   FE_SCALE_DECIBEL (thousandths of dB) -> hundredths of dB (as hdscal::calitateTuner gives, lib/dvb/hdscalitate.h); the
 *              percentage is then computed like for other tuners using the formula (ter_max 24 dB, cab_max 42 dB, sat_max
 *   16 dB); level: FE_SCALE_RELATIVE (0..65535) -> same as FE_READ_SIGNAL_STRENGTH (0..65535);
 *   errors: FE_SCALE_COUNTER (ever-increasing counter) -> how many arrived since the last read, like FE_READ_BER on
 *              most drivers; first erroneous bits after correction, otherwise erroneous blocks (packets). Tuners
 * that respond to old reads do not pass through here: their behavior remains unchanged.
 *
 * Without anything from enigma2 (ioctl is passed as a parameter), for testing on a PC.
 *
 * Written from scratch for the HD Satelit image.
 */
#ifndef __lib_dvb_hdsstatdvb5_h
#define __lib_dvb_hdsstatdvb5_h

#include <errno.h>
#include <string.h>
#include <stdint.h>
#include <sys/ioctl.h>
#include <linux/dvb/frontend.h>

namespace hdsstat
{

/* error counter: how much it increased since the last read (first read: 0) */
struct Contor
{
	bool are;
	unsigned long long ultim;
	Contor(): are(false), ultim(0) {}
	unsigned int crestere(unsigned long long acum)
	{
		unsigned long long d = (are && acum >= ultim) ? acum - ultim : 0;
		are = true;
		ultim = acum;
		return d > 0xffffffffULL ? 0xffffffffU : (unsigned int)d;
	}
};

/* tuner state: where the last quality and error counters came from */
struct Stare
{
	bool snr_dvb5;   // last quality read came from DTV_STAT_CNR (so it is already in hundredths of dB)
	Contor biti, blocuri;
	Stare(): snr_dvb5(false) {}
	void goleste() { snr_dvb5 = false; biti = Contor(); blocuri = Contor(); }
};

#if defined(DTV_STAT_CNR) && defined(DTV_STAT_SIGNAL_STRENGTH) && defined(DTV_STAT_ERROR_BLOCK_COUNT)

/* thousandths of dB (FE_SCALE_DECIBEL) -> hundredths of dB, between 0 and 65535 */
inline bool calitateSutimiDb(const struct dtv_stats &s, unsigned int &v)
{
	if (s.scale != FE_SCALE_DECIBEL)
		return false;
	long long x = s.svalue / 10;
	v = x < 0 ? 0 : (x > 65535 ? 65535 : (unsigned int)x);
	return true;
}

/* FE_SCALE_RELATIVE: 0..65535, like FE_READ_SIGNAL_STRENGTH */
inline bool nivelRelativ(const struct dtv_stats &s, unsigned int &v)
{
	if (s.scale != FE_SCALE_RELATIVE)
		return false;
	v = s.uvalue > 65535 ? 65535 : (unsigned int)s.uvalue;
	return true;
}

/* a statistic (first layer); 0 or errno; EOPNOTSUPP when the driver does not provide it (len 0 or FE_SCALE_NOT_AVAILABLE) */
template <class Io>
int citeste(Io io, int fd, uint32_t cmd, struct dtv_stats &s)
{
	struct dtv_property p;
	struct dtv_properties seq;
	memset(&p, 0, sizeof(p));
	p.cmd = cmd;
	seq.num = 1;
	seq.props = &p;
	errno = 0;
	if (io(fd, FE_GET_PROPERTY, &seq) < 0)
		return errno ? errno : EIO;
	if (p.u.st.len < 1 || p.u.st.stat[0].scale == FE_SCALE_NOT_AVAILABLE)
		return EOPNOTSUPP;
	s = p.u.st.stat[0];
	return 0;
}

/* quality in hundredths of dB; 0 or errno */
template <class Io>
int calitate(Io io, int fd, unsigned int &v)
{
	struct dtv_stats s;
	int e = citeste(io, fd, DTV_STAT_CNR, s);
	if (e)
		return e;
	return calitateSutimiDb(s, v) ? 0 : EOPNOTSUPP;
}

/* level 0..65535; 0 or errno */
template <class Io>
int nivel(Io io, int fd, unsigned int &v)
{
	struct dtv_stats s;
	int e = citeste(io, fd, DTV_STAT_SIGNAL_STRENGTH, s);
	if (e)
		return e;
	return nivelRelativ(s, v) ? 0 : EOPNOTSUPP;
}

/* errors since the last read: bits after correction, otherwise blocks; 0 or errno */
template <class Io>
int erori(Io io, int fd, Stare &st, unsigned int &v)
{
	struct dtv_stats s;
	if (!citeste(io, fd, DTV_STAT_POST_ERROR_BIT_COUNT, s) && s.scale == FE_SCALE_COUNTER)
	{
		v = st.biti.crestere(s.uvalue);
		return 0;
	}
	int e = citeste(io, fd, DTV_STAT_ERROR_BLOCK_COUNT, s);
	if (e)
		return e;
	if (s.scale != FE_SCALE_COUNTER)
		return EOPNOTSUPP;
	v = st.blocuri.crestere(s.uvalue);
	return 0;
}

#else /* DVB headers without statistics: nothing to read */

template <class Io> int calitate(Io, int, unsigned int &) { return EOPNOTSUPP; }
template <class Io> int nivel(Io, int, unsigned int &) { return EOPNOTSUPP; }
template <class Io> int erori(Io, int, Stare &, unsigned int &) { return EOPNOTSUPP; }

#endif

}

#endif
