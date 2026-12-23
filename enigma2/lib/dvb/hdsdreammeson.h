/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only */
#ifndef __lib_dvb_hdsdreammeson_h
#define __lib_dvb_hdsdreammeson_h

/* Dreambox One and Dreambox Two (dreamone, dreamtwo machines: Amlogic S922X, meson64 family; configure.ac:
   HAVE_DREAMBOX_MESON). Differences compared to other receivers, based on the OE-Alliance BSP (dreambox-meson64.inc,
   dreamaudiod, dreambox-dvb-modules-meson64) and the layer-pinned linux-dreambox-meson64 kernel (ac3985d6):
   - the SoC lacks an audio decoder: the kernel provides a /dev/dvb/adapterN/dreamaudioM device with the DVB API for each
     decoder, and the dreamaudiod service (started at boot) reads the stream from there, decodes it, and outputs to ALSA;
   - dreamaudiod syncs audio against the kernel tsync clock (/sys/class/tsync/pts_pcrscr), which must be configured to
     the channel's PCR clock (mode 2, "pcrmaster") prior to starting the decoders;
   - volume: dreamaudiod scales audio using the ALSA softvol "Master" control (0 = mute); audio0 does not see it;
   - the meson64 video driver uses custom values for stream types (VIDEO_SET_STREAMTYPE) and rejects PES writes to video0:
     still pictures (radio, RaSS) are injected whole via the VIDEO_SET_FRAME ioctl;
   - video dimensions and framerate are not reliably delivered as events: they must be polled from /sys/class/video and
   /proc/stb/vmpeg. Contains only numbers, strings, and arithmetic (no enigma2 dependencies), allowing PC tests to compile
   standalone (receptor/imagine-hdsatelit/teste/test_mes0412a_*.py). */

#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <sys/ioctl.h>

namespace hdsdreammeson
{

/* ---------------------------------------------------------------- audio */

/* dreamaudiod audio decoder for decoder `dev` on adapter `adapter` */
inline int caleSunet(char *buf, size_t n, int adapter, int dev)
{
	return snprintf(buf, n, "/dev/dvb/adapter%d/dreamaudio%d", adapter, dev);
}

/* ---------------------------------------------------------------- video stream type */

/* enigma2 types (eDVBVideo from decoder.h, matching videoStream from pmt.h) */
enum { TIP_MPEG2 = 0, TIP_H264 = 1, TIP_VC1 = 3, TIP_MPEG4_PART2 = 4, TIP_VC1_SM = 5, TIP_MPEG1 = 6, TIP_H265 = 7,
	TIP_CAVS = 16 };

/* value passed to the meson64 driver in VIDEO_SET_STREAMTYPE. The driver passes through any unmapped value directly to
   the decoder: AVS (and AVS+) is 7 (the OE-Alliance driver recipe remaps RealVideo from 7 to 31 so 7 reaches AVS),
   VC-1 simple/main is 17, MPEG-1 routes through the MPEG-2 decoder (0); H.265 is 22, as on other Dreambox models.
   Remaining types follow standard receivers. -1 for unknown types (falls back to MPEG-2, preserving legacy behavior). */
inline int tipFlux(int tip)
{
	switch (tip)
	{
	case TIP_MPEG2: return 0;
	case TIP_H264: return 1;
	case TIP_VC1: return 3;
	case TIP_MPEG4_PART2: return 4;
	case TIP_VC1_SM: return 17;
	case TIP_MPEG1: return 0;
	case TIP_H265: return 22;
	case TIP_CAVS: return 7;
	}
	return -1;
}

/* ---------------------------------------------------------------- tsync clock (audio and video sync) */

/* kernel /dev/tsync (include/linux/amlogic/media/frame_sync/tsync.h): identical layout, 20 bytes */
struct InfoDemux
{
	int demux_device_id;
	int index;
	int vpid;
	int apid;
	int pcrpid;
};
static_assert(sizeof(InfoDemux) == 20, "InfoDemux trebuie sa fie struct dmx_info a nucleului");

#define HDS_TSYNC_IOC_SET_DEMUX_INFO _IOW('T', 0x06, struct hdsdreammeson::InfoDemux)
#define HDS_TSYNC_IOC_STOP_TSYNC_PCR _IO('T', 0x08)

/* clock files and values written before starting decoders: mode 2 = pcrmaster; image comes with 75 ms after PCR
   (0x1a5e at 90 kHz); without automatic offset matching. Values have "0x": the kernel reads them in base 16 or with
   prefix, and dreamaudiod writes them the same way. */
static const char *const FISIER_TSYNC_MOD = "/sys/class/tsync/mode";
static const char *const FISIER_TSYNC_PORNIT = "/sys/class/tsync/enable";
static const char *const FISIER_PCR_DECALAJ = "/proc/stb/pcr_offset";
static const char *const FISIER_PCR_DECALAJ_AUTO = "/proc/stb/auto_pcr_offset";
static const char *const DISPOZITIV_TSYNC = "/dev/tsync";
static const char *const DISPOZITIV_AMVIDEO = "/dev/amvideo";
#define HDS_AMSTREAM_IOC_VPAUSE _IOW('S', 0x17, int)
static const char *const TSYNC_MOD_PCR = "2";
static const char *const TSYNC_PORNIT = "1";
static const char *const PCR_DECALAJ = "0x1a5e";
static const char *const PCR_DECALAJ_AUTO = "0x0";

/* a PID for /dev/tsync: 0x1FFF when absent */
inline int pidSauNimic(int pid)
{
	return (pid > 0 && pid < 0x1FFF) ? pid : 0x1FFF;
}

/* clock management on primary decoder reconfiguration */
enum Sincron { SINCRON_NIMIC, SINCRON_OPRESTE, SINCRON_PORNESTE };

/* last initialized clock: video PID, PCR PID, and demux (-1 = none) */
struct UltimSincron
{
	int vpid, pcrpid, demux;
	UltimSincron(): vpid(-1), pcrpid(-1), demux(-1) {}
};

/* decision logic, executed only on the primary decoder (PiP has no dedicated clock): stop when decoder ceases
   playback (stop, trick play); start when a new video or PCR decoder is created (`nou`: zap, restart after stop) and at least
   one PID is present, or when video, PCR, or demux differs from the last running clock; no-op on state-only transitions
   with identical PIDs (pause and resume: clock keeps running to avoid audio glitches). `ultim` is updated here. */
inline Sincron ceSincron(bool principal, bool reda, bool nou, int vpid, int apid, int pcrpid, int demux,
	UltimSincron &ultim)
{
	if (!principal)
		return SINCRON_NIMIC;
	if (!reda)
	{
		bool pornit = ultim.vpid != -1 || ultim.pcrpid != -1 || ultim.demux != -1;
		ultim = UltimSincron();
		return pornit ? SINCRON_OPRESTE : SINCRON_NIMIC;
	}
	int v = pidSauNimic(vpid), a = pidSauNimic(apid), p = pidSauNimic(pcrpid);
	if (v == 0x1FFF && a == 0x1FFF && p == 0x1FFF)
		return SINCRON_NIMIC;
	if (!nou && ultim.vpid == v && ultim.pcrpid == p && ultim.demux == demux)
		return SINCRON_NIMIC;
	ultim.vpid = v;
	ultim.pcrpid = p;
	ultim.demux = demux;
	return SINCRON_PORNESTE;
}

/* ---------------------------------------------------------------- picture on video decoder (VIDEO_SET_FRAME) */

/* frame passed to meson64 driver VIDEO_SET_FRAME (168 bytes on aarch64): up to 8 elementary stream chunks,
   with the PTS of the first; -1 = no PTS. ioctl return value is the number of bytes consumed (may be partial). */
struct CadruVideo
{
	int64_t pts;
	int64_t size[8];
	const uint8_t *data[8];
	int64_t reserved[4];
};
#if defined(__LP64__) || defined(_LP64)
static_assert(sizeof(CadruVideo) == 168, "CadruVideo trebuie sa aiba marimea cadrului driverului");
#endif

#define HDS_DREAM_VIDEO_SET_FRAME _IOWR('o', 64, struct hdsdreammeson::CadruVideo)

/* elementary stream offset within an image file: past the PES header if present (00 00 01 Ex), otherwise 0; driver
   accepts elementary streams, not PES */
inline size_t inceputEs(const uint8_t *d, size_t n)
{
	if (n >= 9 && d[0] == 0 && d[1] == 0 && d[2] == 1 && (d[3] >> 4) == 0xE)
	{
		size_t antet = 9 + (size_t)d[8];
		return antet <= n ? antet : n;
	}
	return 0;
}

/* does the stream have the MPEG-2 sequence end (00 00 01 B7)? */
inline bool areSfarsitSecventa(const uint8_t *d, size_t n)
{
	for (size_t i = 0; i + 3 < n; i++)
		if (d[i] == 0 && d[i + 1] == 0 && d[i + 2] == 1 && d[i + 3] == 0xB7)
			return true;
	return false;
}

/* send `n` bytes via VIDEO_SET_FRAME until fully consumed: `trimite(cadru)` executes the ioctl and returns its
   result (bytes consumed, 0 = none right now, <0 = error, with `eroare` = errno). On 0 or EAGAIN/EINTR, wait via
   `asteapta()` and retry up to `incercari` times. PTS is sent only with the first chunk. true on complete
   write. `primulPts`: first chunk PTS; -1 (all bits 1) = no PTS: on GT Media (gtx-player-video), a PTS locks the tsync
   clock to VMASTER, detaching radio audio from PCR (decoder.cpp sets it to -1 under HAVE_HDS_AMLOGIC). */
template <class Trimite, class Asteapta>
bool trimiteCadru(const uint8_t *d, size_t n, Trimite trimite, Asteapta asteapta, int incercari, int64_t primulPts = 0)
{
	CadruVideo cadru;
	memset(&cadru, 0, sizeof(cadru));
	cadru.pts = primulPts;
	while (n > 0)
	{
		cadru.data[0] = d;
		cadru.size[0] = (int64_t)n;
		int eroare = 0;
		long luat = trimite(cadru, eroare);
		if (luat > 0)
		{
			if ((size_t)luat > n)
				luat = (long)n;
			d += luat;
			n -= (size_t)luat;
			cadru.pts = -1;
			continue;
		}
		if (luat < 0 && eroare != EAGAIN && eroare != EINTR)
			return false;
		if (--incercari <= 0)
			return false;
		asteapta();
	}
	return true;
}

/* ---------------------------------------------------------------- image size and frame rate */

static const char *const FISIER_LATIME = "/sys/class/video/frame_width";
static const char *const FISIER_INALTIME = "/sys/class/video/frame_height";
/* meson64 driver /proc/stb/vmpeg/N/frame_rate and progressive are decimal (unlike Broadcom's hexadecimal) */
inline const char *fisierVmpeg(char *buf, size_t n, int dev, const char *nume)
{
	snprintf(buf, n, "/proc/stb/vmpeg/%d/%s", dev, nume);
	return buf;
}

/* parse leading decimal integer from string (leading whitespace skipped); -1 if invalid */
inline int numarZecimal(const char *text)
{
	if (!text)
		return -1;
	while (*text == ' ' || *text == '\t')
		text++;
	if (*text < '0' || *text > '9')
		return -1;
	char *sfarsit = 0;
	long v = strtol(text, &sfarsit, 10);
	if (v < 0 || v > 0x7fffffff)
		return -1;
	return (int)v;
}

/* polling retry intervals following video start, in milliseconds: frequent initially, then tapering off; terminates after final attempt */
static const int CITIRI_MARIME_MS[] = { 300, 300, 400, 500, 500, 1000, 1000, 2000, 2000, 2000 };
static const int CITIRI_MARIME = (int)(sizeof(CITIRI_MARIME_MS) / sizeof(CITIRI_MARIME_MS[0]));

/* a decoded dimension is valid when between 16 and 8192 pixels on each axis */
inline bool marimeBuna(int latime, int inaltime)
{
	return latime >= 16 && latime <= 8192 && inaltime >= 16 && inaltime <= 8192;
}

/* ---------------------------------------------------------------- volume (ALSA "Master") */

static const char *const ALSA_PLACA = "hw:0";
static const char *const ALSA_VOLUM = "Master";

/* UI volume level 0..100 in hundredths of a dB (as expected by snd_mixer_selem_set_playback_dB_all), on
   an amplitude curve: 20 * log10(level / 100) dB, where 50 = -6 dB, 10 = -20 dB; 0 = minimum, 100 = maximum */
inline long sutimiDb(int nivel, long minDb, long maxDb)
{
	if (nivel <= 0)
		return minDb;
	if (nivel >= 100)
		return maxDb;
	long v = (long)lround(2000.0 * log10((double)nivel / 100.0));
	if (v < minDb)
		v = minDb;
	if (v > maxDb)
		v = maxDb;
	return v;
}

/* fallback when control lacks dB support: linear between min and max */
inline long valoareBruta(int nivel, long mic, long mare)
{
	if (nivel <= 0)
		return mic;
	if (nivel >= 100)
		return mare;
	return mic + ((mare - mic) * nivel + 50) / 100;
}

/* ---------------------------------------------------------------- image window (/sys/class/video/axis) */

static const char *const FISIER_MOD_IESIRE = "/sys/class/display/mode";
/* primary video and PiP layer window geometry, in display output pixels: "left top right bottom" */
static const char *const FISIER_AXA = "/sys/class/video/axis";
static const char *const FISIER_AXA_PIP = "/sys/class/video/axis_pip";

/* output size by Amlogic mode ("1080p50hz", "2160p60hz", "720p60hz", "576i50hz", "smpte24hz"); 1920x1080 when
   mode is unknown */
inline void marimeIesire(const char *mod, int &latime, int &inaltime)
{
	latime = 1920;
	inaltime = 1080;
	if (!mod)
		return;
	while (*mod == ' ')
		mod++;
	if (!strncmp(mod, "480", 3)) { latime = 720; inaltime = 480; }
	else if (!strncmp(mod, "576", 3)) { latime = 720; inaltime = 576; }
	else if (!strncmp(mod, "720", 3)) { latime = 1280; inaltime = 720; }
	else if (!strncmp(mod, "1080", 4)) { latime = 1920; inaltime = 1080; }
	else if (!strncmp(mod, "2160", 4)) { latime = 3840; inaltime = 2160; }
	else if (!strncmp(mod, "smpte", 5)) { latime = 4096; inaltime = 2160; }
}

/* axis text for a window given in 720x576 coordinates of eVideoWidget (0 0 0 0 = full screen), on an output
   of `latime` x `inaltime`: "left top right bottom" in output pixels */
inline int textAxa(char *buf, size_t n, int stanga, int sus, int lat, int inalt, int latime, int inaltime)
{
	if (lat <= 0 || inalt <= 0)
		return snprintf(buf, n, "0 0 %d %d", latime - 1, inaltime - 1);
	long s = (long)stanga * latime / 720, t = (long)sus * inaltime / 576;
	long w = (long)lat * latime / 720, h = (long)inalt * inaltime / 576;
	if (w < 1)
		w = 1;
	if (h < 1)
		h = 1;
	return snprintf(buf, n, "%ld %ld %ld %ld", s, t, s + w - 1, t + h - 1);
}

/* ---------------------------------------------------------------- aspect ratio (/sys/class/video/screen_mode) */

static const char *const FISIER_RAPORT = "/sys/class/video/screen_mode";

/* "Aspect Ratio" setting (eAVSwitch::setAspectRatio, 0..6) -> Amlogic video window mode (0..13):
   0 4:3 Letterbox -> 7 (4:3, bars top and bottom), 1 4:3 PanScan -> 8 (4:3, cropped
   sides), 2 16:9, 3 16:9 always, 4 16:10 Letterbox, 5 16:10 PanScan -> 0 (source ratio kept: 4:3 with side bars,
   undeformed, how 16:9 always looks on other receivers), 6 16:9 Letterbox -> 11 (16:9, bars). -1 = unknown. */
inline int modRaport(int setare)
{
	static const int moduri[] = { 7, 8, 0, 0, 0, 0, 11 };
	if (setare < 0 || setare >= (int)(sizeof(moduri) / sizeof(moduri[0])))
		return -1;
	return moduri[setare];
}

}

#endif
