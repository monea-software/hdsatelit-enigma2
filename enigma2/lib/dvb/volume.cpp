#include <lib/base/eerror.h>
#include <lib/dvb/volume.h>
#include <stdio.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <unistd.h>

#ifdef HAVE_HISILICON
#include <sound/asound.h>
#include <string.h>

/* In the combined driver of the Novaler Multibox 4K, 4K SE and 4K PRO, ALL Playback Switch chooses between two sounds: on = what a program
   plays through ALSA (IPaudio, a voice) is heard and the TV channels are silent, off = the TV channels are heard and ALSA is silent
   (REP2512K: AS1165, AS1733 and AS1774, the last one tested both ways with the user). In the separate module hi_aiao the same value is
   passed directly to the mute function. */
bool eDVBVolumecontrol::mixerHisiMultibox()
{
	return !access("/sys/module/multibox_4", F_OK) || !access("/sys/module/multiboxse_4", F_OK)
		|| !access("/sys/module/multiboxpro_4", F_OK);
}

int eDVBVolumecontrol::iesiriHisiMute()
{
	FILE *f = fopen("/proc/msp/sound0", "r");
	if (!f)
		return -1;
	int mut = -1;
	char rand[512];
	while (fgets(rand, sizeof(rand), f))
	{
		/* Track(0) can remain muted while the equalizer plays. */
		if (strncmp(rand, "HDMI0:", 6) && strncmp(rand, "SPDIF0:", 7) && strncmp(rand, "DAC0:", 5))
			continue;
		if (strstr(rand, "Mute(off)"))
		{
			mut = 0;
			break;
		}
		if (strstr(rand, "Mute(on)"))
			mut = 1;
	}
	fclose(f);
	return mut;
}

/* A program plays through this card now. Components/HdsComutatorSunet.py follows the switch between two starts and unmutes. */
static bool pcmCanta(int card)
{
	char cale[64], rand[32] = "";
	snprintf(cale, sizeof(cale), "/proc/asound/card%d/pcm0p/sub0/status", card);
	FILE *f = fopen(cale, "r");
	if (!f)
		return false;
	const bool citit = fgets(rand, sizeof(rand), f) != nullptr;
	fclose(f);
	return citit && (strstr(rand, "RUNNING") || strstr(rand, "DRAINING"));	/* "state: RUNNING"; "closed", or open without playing */
}

static void verificaHisi(int fd, int card, const char *etapa)
{
	/* numid depends on driver and on the order of control registration. */
	snd_ctl_elem_info info = {};
	info.id.iface = SNDRV_CTL_ELEM_IFACE_MIXER;
	strcpy((char *)info.id.name, "ALL Playback Switch");
	if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_INFO, &info) < 0 ||
		info.type != SNDRV_CTL_ELEM_TYPE_BOOLEAN || info.count != 1)
		return;
	snd_ctl_elem_value v = {};
	v.id = info.id;
	if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_READ, &v) < 0)
		return;
	const bool vechi = v.value.integer.value[0] != 0;
	if (etapa)
	{
		eDebug("[eDVBVolumecontrol] HISI-AIAO ALL %s: %d", etapa, vechi);
		return;
	}
	const int mut = eDVBVolumecontrol::iesiriHisiMute();
	eDebug("[eDVBVolumecontrol] HISI-AIAO ALL dupa unmute: %d, mut iesiri %d", vechi, mut);
	bool redare;
	if (eDVBVolumecontrol::mixerHisiMultibox())
		redare = pcmCanta(card);  /* always on, as 0.8.2 did (3d819554d), left every TV channel without sound */
	else if (!access("/sys/module/hi_aiao", F_OK))
		redare = false;
	else if (mut == 1)
		redare = !vechi;  /* another driver variant, all outputs are muted */
	else
		return;
	if (vechi == redare && mut != 1)
		return;
	v.value.integer.value[0] = redare;
	if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_WRITE, &v) < 0)
	{
		eDebug("[eDVBVolumecontrol] HISI-AIAO ALL: scriere esuata (%m)");
		return;
	}
	int dupa = eDVBVolumecontrol::iesiriHisiMute();
	eDebug("[eDVBVolumecontrol] HISI-AIAO ALL %d -> %d, mut iesiri %d -> %d", vechi, redare, mut, dupa);
	/* At boot the previous state may remain visible until the first
	   stream. We return only if an active output was stopped by write. */
	if (mut == 0 && dupa == 1 && vechi != redare)
	{
		v.value.integer.value[0] = vechi;
		if (ioctl(fd, SNDRV_CTL_IOCTL_ELEM_WRITE, &v) < 0)
			eDebug("[eDVBVolumecontrol] HISI-AIAO ALL: revenire esuata (%m)");
	}
}

/* With the specified stage we read only for diagnostics. Only after unmute do we write. */
static void mixerHisi(const char *etapa)
{
	/* The USB card can be first. We don't touch Master or volume levels. */
	for (int i = 0; i < 32; ++i)
	{
		char cale[32];
		snprintf(cale, sizeof(cale), "/dev/snd/controlC%d", i);
		int fd = open(cale, O_RDWR | O_CLOEXEC | O_NONBLOCK);
		if (fd < 0)
			continue;
		snd_ctl_card_info card = {};
		bool hisi = ioctl(fd, SNDRV_CTL_IOCTL_CARD_INFO, &card) >= 0 &&
			(!strcmp((char *)card.id, "HISIAIAO") || !strcmp((char *)card.name, "HISI-AIAO"));
		if (hisi)
			verificaHisi(fd, i, etapa);
		close(fd);
		if (hisi)
			break;
	}
}
#endif

#if HAVE_DVB_API_VERSION < 3
#define VIDEO_DEV "/dev/dvb/card0/video0"
#define AUDIO_DEV "/dev/dvb/card0/audio0"
#include <ost/audio.h>
#include <ost/video.h>
#else
#define VIDEO_DEV "/dev/dvb/adapter0/video0"
#define AUDIO_DEV "/dev/dvb/adapter0/audio0"
#include <linux/dvb/audio.h>
#include <linux/dvb/video.h>
#endif

#ifdef HAVE_DREAMBOX_MESON
#include <dlfcn.h>
#include <string.h>
#include <lib/dvb/hdsdreammeson.h>

/* Dreambox One and Two (configure.ac: HAVE_DREAMBOX_MESON): audio is written by the dreamaudiod service to ALSA and
   multiplied by the "Master" softvol control of card 0 (0 = silence, 255 = 0 dB, 0.2 dB per step); audio0 and
   AUDIO_SET_MIXER do not reach it. Volume and mute are therefore set in "Master", on the amplitude
   curve (hdsdreammeson::sutimiDb). Control is handled by the softvol plugin at the first opening of the "dreamhdmi" PCM
   (asound.conf from alsa-state, meson64): when missing, the PCM is opened and closed once, before dreamaudiod takes the
   card. libasound is loaded via dlopen, like the equalizer: no new build dependencies; without it, the old path remains.
   A volume that failed to set (card busy, control still missing) is set again when audio starts (reaplicaAlsa,
   from lib/dvb/decoder.cpp). */
namespace
{
class AlsaVolum
{
	typedef int (*f_mixer_open)(void **, int);
	typedef int (*f_mixer_attach)(void *, const char *);
	typedef int (*f_mixer_register)(void *, void *, void **);
	typedef int (*f_mixer)(void *);
	typedef void *(*f_elem)(void *);
	typedef const char *(*f_nume)(void *);
	typedef int (*f_are)(void *);
	typedef int (*f_domeniu)(void *, long *, long *);
	typedef int (*f_pune)(void *, long);
	typedef int (*f_pune_db)(void *, long, int);
	typedef int (*f_comutator)(void *, int);
	typedef int (*f_pcm_open)(void **, const char *, int, int);
	typedef int (*f_pcm_close)(void *);
	bool m_incercat;
	void *m_lib;
	f_mixer_open m_open;
	f_mixer_attach m_attach;
	f_mixer_register m_register;
	f_mixer m_load, m_close;
	f_elem m_primul, m_urmatorul;
	f_nume m_nume;
	f_are m_are_volum, m_are_comutator;
	f_domeniu m_domeniu, m_domeniu_db;
	f_pune m_pune;
	f_pune_db m_pune_db;
	f_comutator m_comutator;
	f_pcm_open m_pcm_open;
	f_pcm_close m_pcm_close;

	bool incarca()
	{
		if (m_incercat)
			return m_lib != 0;
		m_incercat = true;
		void *l = dlopen("libasound.so.2", RTLD_NOW | RTLD_LOCAL);
		if (!l)
		{
			eDebug("[eDVBVolumecontrol] libasound.so.2 lipseste: %s", dlerror());
			return false;
		}
		m_open = (f_mixer_open)dlsym(l, "snd_mixer_open");
		m_attach = (f_mixer_attach)dlsym(l, "snd_mixer_attach");
		m_register = (f_mixer_register)dlsym(l, "snd_mixer_selem_register");
		m_load = (f_mixer)dlsym(l, "snd_mixer_load");
		m_close = (f_mixer)dlsym(l, "snd_mixer_close");
		m_primul = (f_elem)dlsym(l, "snd_mixer_first_elem");
		m_urmatorul = (f_elem)dlsym(l, "snd_mixer_elem_next");
		m_nume = (f_nume)dlsym(l, "snd_mixer_selem_get_name");
		m_are_volum = (f_are)dlsym(l, "snd_mixer_selem_has_playback_volume");
		m_are_comutator = (f_are)dlsym(l, "snd_mixer_selem_has_playback_switch");
		m_domeniu = (f_domeniu)dlsym(l, "snd_mixer_selem_get_playback_volume_range");
		m_domeniu_db = (f_domeniu)dlsym(l, "snd_mixer_selem_get_playback_dB_range");
		m_pune = (f_pune)dlsym(l, "snd_mixer_selem_set_playback_volume_all");
		m_pune_db = (f_pune_db)dlsym(l, "snd_mixer_selem_set_playback_dB_all");
		m_comutator = (f_comutator)dlsym(l, "snd_mixer_selem_set_playback_switch_all");
		m_pcm_open = (f_pcm_open)dlsym(l, "snd_pcm_open");
		m_pcm_close = (f_pcm_close)dlsym(l, "snd_pcm_close");
		if (!m_open || !m_attach || !m_register || !m_load || !m_close || !m_primul || !m_urmatorul || !m_nume ||
			!m_are_volum || !m_are_comutator || !m_domeniu || !m_pune || !m_comutator)
		{
			eDebug("[eDVBVolumecontrol] libasound.so.2 fara functiile mixerului");
			dlclose(l);
			return false;
		}
		m_lib = l;
		return true;
	}

	/* 1 set, 0 control missing, -1 error */
	int puneAcum(int nivel, bool mut)
	{
		void *mixer = 0;
		if (m_open(&mixer, 0) < 0 || !mixer)
			return -1;
		int rez = -1;
		if (m_attach(mixer, hdsdreammeson::ALSA_PLACA) >= 0 && m_register(mixer, 0, 0) >= 0 && m_load(mixer) >= 0)
		{
			rez = 0;
			for (void *e = m_primul(mixer); e; e = m_urmatorul(e))
			{
				const char *n = m_nume(e);
				if (!n || strcmp(n, hdsdreammeson::ALSA_VOLUM) || !m_are_volum(e))
					continue;
				int tinta = mut ? 0 : nivel;
				long mic = 0, mare = 0;
				bool bun = false;
				/* 0 and mute: the lowest value (0 = silence in dreamaudiod); otherwise in decibels, when possible */
				if (tinta > 0 && m_domeniu_db && m_pune_db && m_domeniu_db(e, &mic, &mare) == 0 && mare > mic)
					bun = m_pune_db(e, hdsdreammeson::sutimiDb(tinta, mic, mare), 0) >= 0;
				else if (m_domeniu(e, &mic, &mare) >= 0 && mare > mic)
					bun = m_pune(e, hdsdreammeson::valoareBruta(tinta, mic, mare)) >= 0;
				if (m_are_comutator(e))
					m_comutator(e, mut ? 0 : 1);
				rez = bun ? 1 : -1;
				break;
			}
		}
		m_close(mixer);
		return rez;
	}

public:
	AlsaVolum(): m_incercat(false), m_lib(0), m_open(0), m_attach(0), m_register(0), m_load(0), m_close(0), m_primul(0),
		m_urmatorul(0), m_nume(0), m_are_volum(0), m_are_comutator(0), m_domeniu(0), m_domeniu_db(0), m_pune(0),
		m_pune_db(0), m_comutator(0), m_pcm_open(0), m_pcm_close(0) {}

	/* level 0..100 and mute in "Master"; true when they have arrived */
	bool pune(int nivel, bool mut)
	{
		if (!incarca())
			return false;
		int rez = puneAcum(nivel, mut);
		if (rez == 0 && m_pcm_open && m_pcm_close)
		{
			/* control is handled by softvol at its PCM opening: once, without writing anything */
			void *pcm = 0;
			if (m_pcm_open(&pcm, "dreamhdmi", 0 /* SND_PCM_STREAM_PLAYBACK */, 1 /* SND_PCM_NONBLOCK */) >= 0 && pcm)
				m_pcm_close(pcm);
			rez = puneAcum(nivel, mut);
		}
		if (rez != 1)
			eDebug("[eDVBVolumecontrol] ALSA %s: volumul %d%s nu a ajuns (%s)", hdsdreammeson::ALSA_VOLUM, nivel,
				mut ? " (mut)" : "", rez == 0 ? "controlul lipseste" : "eroare");
		return rez == 1;
	}
};

AlsaVolum alsaVolum;
}
#endif

eDVBVolumecontrol* eDVBVolumecontrol::instance = NULL;

eDVBVolumecontrol* eDVBVolumecontrol::getInstance()
{
	if (instance == NULL)
		instance = new eDVBVolumecontrol;
	return instance;
}

eDVBVolumecontrol::eDVBVolumecontrol() : muted(false), pistaPlaciiTacuta(false)
{
#ifdef HAVE_DREAMBOX_MESON
	leftVol = rightVol = 100;
	alsaInAsteptare = true;
#endif
#ifdef HAVE_HISILICON
	/* pregatesteSunet applies the saved level and unmutes before
	   Navigation, only if the user didn't save mute or zero volume. */
	volumeMute();
#else
	volumeUnMute();
#endif
#if defined(__sh__)
	leftVol = rightVol = 100;
#else
	setVolume(100, 100);
#endif
}

int eDVBVolumecontrol::openMixer()
{
	return open( AUDIO_DEV, O_RDWR );
}

void eDVBVolumecontrol::closeMixer(int fd)
{
	close(fd);
}

void eDVBVolumecontrol::volumeUp(int left, int right)
{
	setVolume(leftVol + left, rightVol + right);
}

void eDVBVolumecontrol::volumeDown(int left, int right)
{
	setVolume(leftVol - left, rightVol - right);
}

int eDVBVolumecontrol::checkVolume(int vol)
{
	if (vol < 0)
		vol = 0;
	else if (vol > 100)
		vol = 100;
	return vol;
}

// Keep the remote control and saved level independent of the temporary attenuation.
void eDVBVolumecontrol::setMoviePercent(int percent)
{
	percent = checkVolume(percent);
	if (moviePercent != percent)
	{
		moviePercent = percent;
		setVolume(leftVol, rightVol);
	}
}

void eDVBVolumecontrol::setVolume(int left, int right)
{
		/* left, right is 0..100 */
	leftVol = checkVolume(left);
	rightVol = checkVolume(right);
	
		/* convert to -1dB steps */
	left = 63 - leftVol * moviePercent * 63 / 10000;
	right = 63 - rightVol * moviePercent * 63 / 10000;
		/* now range is 63..0, where 0 is loudest */

#if HAVE_DVB_API_VERSION < 3
	audioMixer_t mixer;
#else
	audio_mixer_t mixer;
#endif

#if HAVE_DVB_API_VERSION < 3
		/* convert to linear scale. 0 = loudest, ..63 */
	mixer.volume_left = 63.0-pow(1.068241, 63-left);
	mixer.volume_right = 63.0-pow(1.068241, 63-right);
#else
	mixer.volume_left = left;
	mixer.volume_right = right;
#endif

	eDebug("Setvolume: %d %d (raw)", leftVol, rightVol);
	eDebug("Setvolume: %d %d (-1db)", left, right);
#if HAVE_DVB_API_VERSION < 3
	eDebug("Setvolume: %d %d (lin)", mixer.volume_left, mixer.volume_right);
#endif
#ifdef HAVE_DREAMBOX_MESON
	alsaInAsteptare = !alsaVolum.pune(leftVol * moviePercent / 100, muted);
#endif

	int fd = openMixer();
	if (fd >= 0)
	{
#ifdef HAVE_DVB_API_VERSION
		ioctl(fd, AUDIO_SET_MIXER, &mixer);
#endif
		closeMixer(fd);
		return;
	}

	//HACK?
	FILE *f;
	if((f = fopen("/proc/stb/avs/0/volume", "wb")) == NULL) {
		eDebug("cannot open /proc/stb/avs/0/volume(%m)");
		return;
	}

	fprintf(f, "%d", left); /* in -1dB */

	fclose(f);
}

int eDVBVolumecontrol::getVolume()
{
	return leftVol;
}

bool eDVBVolumecontrol::isMuted()
{
	return muted;
}


static void mutIesiri(bool mut)
{
	FILE *f = fopen("/proc/stb/audio/j1_mute", "wb");
	if (!f)
		eDebug("cannot open /proc/stb/audio/j1_mute(%m)");
	else
	{
		fprintf(f, "%d", mut ? 1 : 0);
		fclose(f);
	}
#ifdef HAVE_HISILICON
	mixerHisi(mut ? "dupa mut" : nullptr);
#endif
}

void eDVBVolumecontrol::volumeMute()
{
#ifdef HAVE_HISILICON
	mixerHisi("inainte de mut");
#endif
	int fd = openMixer();
#ifdef HAVE_DVB_API_VERSION	
	ioctl(fd, AUDIO_SET_MUTE, true);
#endif
	closeMixer(fd);
	muted = true;
#ifdef HAVE_DREAMBOX_MESON
	alsaInAsteptare = !alsaVolum.pune(leftVol * moviePercent / 100, true);
#endif

	mutIesiri(true);
}

void eDVBVolumecontrol::volumeUnMute()
{
#ifdef HAVE_HISILICON
	mixerHisi("inainte de unmute");
#endif
	int fd = openMixer();
#ifdef HAVE_DVB_API_VERSION
	ioctl(fd, AUDIO_SET_MUTE, pistaPlaciiTacuta ? 1 : 0);   /* the card track silenced by the equalizer remains silent */
#endif
	closeMixer(fd);
	muted = false;
#ifdef HAVE_DREAMBOX_MESON
	alsaInAsteptare = !alsaVolum.pune(leftVol * moviePercent / 100, false);
#endif

	mutIesiri(false);
}

/* Equalizer for TV channels on HiSilicon (lib/service/servicedvb.cpp, selectAudioStream): video and audio share the same
   player, and AUDIO_STOP / AUDIO_PLAY on the audio decoder in the middle of video stops it for 0.3-1.2 s (measured on
   SF8008, 16.11.2026, tools/stb/masoara_inghetare_egalizator.py). AUDIO_SET_MUTE cuts only the card decoder track there
   (/proc/msp/sound0: Track(0) master), not the outputs, and does not stop the video; the equalizer audio is a different
   track (ALSA). /proc/stb/audio/j1_mute cuts the outputs, so it is not touched here. Track silence persists across zaps and
   audio track changes (measured), so it is sent only on change. */
void eDVBVolumecontrol::setPistaPlaciiTacuta(bool tacuta)
{
	if (tacuta == pistaPlaciiTacuta)
		return;
	pistaPlaciiTacuta = tacuta;
	eDebug("[eDVBVolumecontrol] pista placii %s (egalizatorul)", tacuta ? "tacuta" : "redata");
	int fd = openMixer();
	if (fd < 0)
		return;
#ifdef HAVE_DVB_API_VERSION
	ioctl(fd, AUDIO_SET_MUTE, (muted || tacuta) ? 1 : 0);
#endif
	closeMixer(fd);
}

void eDVBVolumecontrol::volumeToggleMute()
{
	if (isMuted())
		volumeUnMute();
	else
		volumeMute();
}

#ifdef HAVE_DREAMBOX_MESON
/* lib/dvb/decoder.cpp, after audio start on Dreambox One/Two: the volume that did not reach "Master" (at receiver
   boot the control does not exist yet) is set now, once */
void eDVBVolumecontrol::reaplicaAlsa()
{
	if (alsaInAsteptare)
		alsaInAsteptare = !alsaVolum.pune(leftVol * moviePercent / 100, muted);
}
#endif
