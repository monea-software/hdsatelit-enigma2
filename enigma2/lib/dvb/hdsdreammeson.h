/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only */
#ifndef __lib_dvb_hdsdreammeson_h
#define __lib_dvb_hdsdreammeson_h

/* Dreambox One si Dreambox Two (masinile dreamone, dreamtwo: Amlogic S922X, familia meson64; configure.ac:
   HAVE_DREAMBOX_MESON). Ce e altfel fata de celelalte receptoare, dupa BSP-ul OE-Alliance (dreambox-meson64.inc,
   dreamaudiod, dreambox-dvb-modules-meson64) si nucleul linux-dreambox-meson64 fixat in strat (ac3985d6):
   - procesorul nu are decodor de sunet: nucleul da pentru fiecare decodor un /dev/dvb/adapterN/dreamaudioM cu API-ul
     DVB, iar serviciul dreamaudiod (pornit la boot) citeste fluxul de acolo, il decodeaza si il scrie in ALSA;
   - dreamaudiod potriveste sunetul dupa ceasul tsync al nucleului (/sys/class/tsync/pts_pcrscr), care trebuie pus pe
     ceasul PCR al canalului (modul 2, "pcrmaster") inaintea pornirii decodoarelor;
   - volumul: dreamaudiod inmulteste sunetul cu controlul ALSA softvol "Master" (0 = liniste); audio0 nu-l vede;
   - driverul video meson64 are numerele lui pentru tipul fluxului (VIDEO_SET_STREAMTYPE) si refuza scrierile PES pe
     video0: o poza (radio, RaSS) intra intreaga cu ioctl-ul VIDEO_SET_FRAME;
   - marimea si cadenta imaginii nu vin sigur ca evenimente: se citesc din /sys/class/video si /proc/stb/vmpeg.
   Aici stau numai numere, texte si aritmetica (fara enigma2), ca probele de pe PC sa le compileze singure
   (receptor/imagine-hdsatelit/teste/test_mes0412a_*.py). */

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

/* ---------------------------------------------------------------- sunetul */

/* decodorul de sunet al serviciului dreamaudiod pentru decodorul `dev` al adaptorului `adapter` */
inline int caleSunet(char *buf, size_t n, int adapter, int dev)
{
	return snprintf(buf, n, "/dev/dvb/adapter%d/dreamaudio%d", adapter, dev);
}

/* ---------------------------------------------------------------- tipul fluxului video */

/* tipurile enigma2 (eDVBVideo din decoder.h, egale cu videoStream din pmt.h) */
enum { TIP_MPEG2 = 0, TIP_H264 = 1, TIP_VC1 = 3, TIP_MPEG4_PART2 = 4, TIP_VC1_SM = 5, TIP_MPEG1 = 6, TIP_H265 = 7,
	TIP_CAVS = 16 };

/* numarul dat driverului meson64 la VIDEO_SET_STREAMTYPE. Driverul trimite mai departe ca format al decodorului orice
   numar pe care nu-l traduce el: AVS (si AVS+) e 7 (reteta OE-Alliance a driverului muta RealVideo de pe 7 pe 31 ca
   7 sa ajunga la AVS), VC-1 simplu/principal 17, MPEG-1 merge pe decodorul MPEG-2 (0); H.265 e 22, ca la celelalte
   Dreambox. Restul ca pe toate receptoarele. -1 pentru un tip necunoscut (se trimite atunci MPEG-2, ca pana acum). */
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

/* ---------------------------------------------------------------- ceasul tsync (sunet si imagine sincrone) */

/* /dev/tsync al nucleului (include/linux/amlogic/media/frame_sync/tsync.h): aceeasi forma, 20 de octeti */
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

/* fisierele ceasului si valorile scrise inaintea pornirii decodoarelor: modul 2 = pcrmaster; imaginea vine cu 75 ms
   dupa PCR (0x1a5e la 90 kHz); fara potrivirea automata a decalajului. Valorile au "0x": nucleul le citeste in baza
   16 sau cu prefix, iar dreamaudiod le scrie la fel. */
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

/* un PID pentru /dev/tsync: 0x1FFF cand lipseste */
inline int pidSauNimic(int pid)
{
	return (pid > 0 && pid < 0x1FFF) ? pid : 0x1FFF;
}

/* ce se face cu ceasul la o schimbare a decodorului principal */
enum Sincron { SINCRON_NIMIC, SINCRON_OPRESTE, SINCRON_PORNESTE };

/* ultimul ceas pornit: PID-ul imaginii, al PCR-ului si demuxul (-1 = niciunul) */
struct UltimSincron
{
	int vpid, pcrpid, demux;
	UltimSincron(): vpid(-1), pcrpid(-1), demux(-1) {}
};

/* hotararea, numai pe decodorul principal (PiP-ul nu are ceas al lui): oprire cand decodorul nu mai reda (stop,
   derulare); pornire cand se face un decodor video sau PCR nou (`nou`: zap, pornirea dupa stop) si exista macar un PID,
   sau cand imaginea, PCR-ul ori demuxul difera de ultimul ceas pornit; nimic la o schimbare numai de stare cu aceleasi
   PID-uri (pauza si reluarea: ceasul merge mai departe, altfel sunetul ar sari). `ultim` se actualizeaza aici. */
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

/* ---------------------------------------------------------------- poza pe decodorul video (VIDEO_SET_FRAME) */

/* cadrul primit de VIDEO_SET_FRAME al driverului meson64 (168 de octeti pe aarch64): pana la 8 bucati de flux
   elementar, cu PTS-ul primei; -1 = fara PTS. Raspunsul ioctl-ului e numarul de octeti luati (poate fi mai mic). */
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

/* unde incepe fluxul elementar intr-un fisier de poza: dupa antetul PES daca fisierul are unul (00 00 01 Ex), altfel
   0; driverul ia fluxul elementar, nu PES */
inline size_t inceputEs(const uint8_t *d, size_t n)
{
	if (n >= 9 && d[0] == 0 && d[1] == 0 && d[2] == 1 && (d[3] >> 4) == 0xE)
	{
		size_t antet = 9 + (size_t)d[8];
		return antet <= n ? antet : n;
	}
	return 0;
}

/* are fluxul sfarsitul de secventa MPEG-2 (00 00 01 B7)? */
inline bool areSfarsitSecventa(const uint8_t *d, size_t n)
{
	for (size_t i = 0; i + 3 < n; i++)
		if (d[i] == 0 && d[i + 1] == 0 && d[i + 2] == 1 && d[i + 3] == 0xB7)
			return true;
	return false;
}

/* trimite `n` octeti cu VIDEO_SET_FRAME pana ii ia pe toti: `trimite(cadru)` face ioctl-ul si da ce da el (octetii
   luati, 0 = nimic acum, <0 = eroare, cu `eroare` = errno). La 0 sau EAGAIN/EINTR se asteapta prin `asteapta()` si se
   incearca din nou, de cel mult `incercari` ori. PTS-ul merge numai cu prima bucata. true cand a intrat tot.
   `primulPts`: PTS-ul primei bucati; -1 (toti bitii 1) = fara PTS: pe GT Media (gtx-player-video) un PTS porneste ceasul
   tsync pe VMASTER, ceea ce ar muta sunetul radioului de pe PCR (decoder.cpp il da -1 sub HAVE_HDS_AMLOGIC). */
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

/* ---------------------------------------------------------------- marimea si cadenta imaginii */

static const char *const FISIER_LATIME = "/sys/class/video/frame_width";
static const char *const FISIER_INALTIME = "/sys/class/video/frame_height";
/* /proc/stb/vmpeg/N/frame_rate si progressive ale driverului meson64 sunt zecimale (nu hexazecimale ca la Broadcom) */
inline const char *fisierVmpeg(char *buf, size_t n, int dev, const char *nume)
{
	snprintf(buf, n, "/proc/stb/vmpeg/%d/%s", dev, nume);
	return buf;
}

/* un numar zecimal la inceputul unui text (spatiile din fata sarite); -1 cand nu e */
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

/* citirile repetate dupa pornirea imaginii, in milisecunde: dese la inceput, apoi rare; dupa ultima se opreste */
static const int CITIRI_MARIME_MS[] = { 300, 300, 400, 500, 500, 1000, 1000, 2000, 2000, 2000 };
static const int CITIRI_MARIME = (int)(sizeof(CITIRI_MARIME_MS) / sizeof(CITIRI_MARIME_MS[0]));

/* o marime citita e buna cand e intre 16 si 8192 de pixeli pe fiecare latura */
inline bool marimeBuna(int latime, int inaltime)
{
	return latime >= 16 && latime <= 8192 && inaltime >= 16 && inaltime <= 8192;
}

/* ---------------------------------------------------------------- volumul (ALSA "Master") */

static const char *const ALSA_PLACA = "hw:0";
static const char *const ALSA_VOLUM = "Master";

/* nivelul 0..100 al interfetei in sutimi de decibel (cum ia snd_mixer_selem_set_playback_dB_all), pe curba
   amplitudinii: 20 * log10(nivel / 100) dB, deci 50 = -6 dB, 10 = -20 dB; 0 = cel mai mic, 100 = cel mai mare */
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

/* fara decibeli in control: liniar intre min si max */
inline long valoareBruta(int nivel, long mic, long mare)
{
	if (nivel <= 0)
		return mic;
	if (nivel >= 100)
		return mare;
	return mic + ((mare - mic) * nivel + 50) / 100;
}

/* ---------------------------------------------------------------- fereastra imaginii (/sys/class/video/axis) */

static const char *const FISIER_MOD_IESIRE = "/sys/class/display/mode";
/* fereastra stratului video principal si a celui PiP, in pixelii iesirii: "stanga sus dreapta jos" */
static const char *const FISIER_AXA = "/sys/class/video/axis";
static const char *const FISIER_AXA_PIP = "/sys/class/video/axis_pip";

/* marimea iesirii dupa modul Amlogic ("1080p50hz", "2160p60hz", "720p60hz", "576i50hz", "smpte24hz"); 1920x1080 cand
   modul nu se cunoaste */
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

/* textul axei pentru o fereastra data in coordonatele 720x576 ale lui eVideoWidget (0 0 0 0 = ecran intreg), pe o
   iesire de `latime` x `inaltime`: "stanga sus dreapta jos" in pixelii iesirii */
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

/* ---------------------------------------------------------------- raportul imaginii (/sys/class/video/screen_mode) */

static const char *const FISIER_RAPORT = "/sys/class/video/screen_mode";

/* setarea "Aspect Ratio" (eAVSwitch::setAspectRatio, 0..6) -> modul ferestrei video Amlogic (0..13):
   0 4:3 Letterbox -> 7 (4:3, benzi sus si jos), 1 4:3 PanScan -> 8 (4:3, taiat in lateral),
   2 16:9, 3 16:9 mereu, 4 16:10 Letterbox, 5 16:10 PanScan -> 0 (raportul sursei pastrat: 4:3 cu benzi in lateral,
   nedeformat, cum arata 16:9 mereu pe celelalte receptoare), 6 16:9 Letterbox -> 11 (16:9, benzi). -1 = necunoscut. */
inline int modRaport(int setare)
{
	static const int moduri[] = { 7, 8, 0, 0, 0, 0, 11 };
	if (setare < 0 || setare >= (int)(sizeof(moduri) / sizeof(moduri[0])))
		return -1;
	return moduri[setare];
}

}

#endif
