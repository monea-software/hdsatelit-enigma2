#include <lib/base/eerror.h>
#include <lib/dvb/volume.h>
#include <stdio.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <unistd.h>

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

/* Dreambox One si Two (configure.ac: HAVE_DREAMBOX_MESON): sunetul il scrie serviciul dreamaudiod in ALSA si il
   inmulteste cu controlul softvol "Master" al placii 0 (0 = liniste, 255 = 0 dB, 0,2 dB pe pas); audio0 si
   AUDIO_SET_MIXER nu ajung la el. Volumul si mutul se pun deci in "Master", pe curba amplitudinii
   (hdsdreammeson::sutimiDb). Controlul il face pluginul softvol la prima deschidere a PCM-ului "dreamhdmi" (asound.conf
   din alsa-state, meson64): cand lipseste, PCM-ul se deschide si se inchide o data, inainte ca dreamaudiod sa ia placa.
   libasound vine cu dlopen, ca la egalizator: nicio dependinta noua la constructie; fara ea ramane calea veche. Un
   volum care n-a ajuns (placa ocupata, controlul inca lipsa) se pune din nou la pornirea sunetului (reaplicaAlsa,
   din lib/dvb/decoder.cpp). */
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

	/* 1 pus, 0 controlul lipseste, -1 eroare */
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
				/* 0 si mutul: valoarea cea mai mica (0 = liniste in dreamaudiod); altfel pe decibeli, cand se poate */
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

	/* nivelul 0..100 si mutul in "Master"; true cand au ajuns */
	bool pune(int nivel, bool mut)
	{
		if (!incarca())
			return false;
		int rez = puneAcum(nivel, mut);
		if (rez == 0 && m_pcm_open && m_pcm_close)
		{
			/* controlul il face softvol la deschiderea PCM-ului lui: o data, fara sa scrie nimic */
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
	volumeUnMute();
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

void eDVBVolumecontrol::setVolume(int left, int right)
{
		/* left, right is 0..100 */
	leftVol = checkVolume(left);
	rightVol = checkVolume(right);
	
		/* convert to -1dB steps */
	left = 63 - leftVol * 63 / 100;
	right = 63 - rightVol * 63 / 100;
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
	alsaInAsteptare = !alsaVolum.pune(leftVol, muted);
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


void eDVBVolumecontrol::volumeMute()
{
	int fd = openMixer();
#ifdef HAVE_DVB_API_VERSION	
	ioctl(fd, AUDIO_SET_MUTE, true);
#endif
	closeMixer(fd);
	muted = true;
#ifdef HAVE_DREAMBOX_MESON
	alsaInAsteptare = !alsaVolum.pune(leftVol, true);
#endif

	//HACK?
	FILE *f;
	if((f = fopen("/proc/stb/audio/j1_mute", "wb")) == NULL) {
		eDebug("cannot open /proc/stb/audio/j1_mute(%m)");
		return;
	}
	
	fprintf(f, "%d", 1);

	fclose(f);
}

void eDVBVolumecontrol::volumeUnMute()
{
	int fd = openMixer();
#ifdef HAVE_DVB_API_VERSION
	ioctl(fd, AUDIO_SET_MUTE, pistaPlaciiTacuta ? 1 : 0);   /* pista placii tacuta de egalizator ramane tacuta */
#endif
	closeMixer(fd);
	muted = false;
#ifdef HAVE_DREAMBOX_MESON
	alsaInAsteptare = !alsaVolum.pune(leftVol, false);
#endif

	//HACK?
	FILE *f;
	if((f = fopen("/proc/stb/audio/j1_mute", "wb")) == NULL) {
		eDebug("cannot open /proc/stb/audio/j1_mute(%m)");
		return;
	}
	
	fprintf(f, "%d", 0);

	fclose(f);
}

/* Egalizatorul la canalele TV pe HiSilicon (lib/service/servicedvb.cpp, selectAudioStream): imaginea si sunetul au acelasi
   player, iar AUDIO_STOP / AUDIO_PLAY pe decodorul de sunet in mijlocul imaginii o opresc 0,3-1,2 s (masurat pe SF8008,
   16.11.2026, unelte/stb/masoara_inghetare_egalizator.py). AUDIO_SET_MUTE taie acolo numai pista decodorului placii
   (/proc/msp/sound0: Track(0) master), nu iesirile, si nu opreste imaginea; sunetul egalizatorului e alta pista (ALSA).
   /proc/stb/audio/j1_mute taie iesirile, deci nu se atinge aici. Tacerea pistei ramane peste zap-uri si peste schimbarea
   pistei de sunet (masurat), deci se trimite numai la schimbare. */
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
/* lib/dvb/decoder.cpp, dupa pornirea sunetului pe Dreambox One/Two: volumul care n-a ajuns in "Master" (la pornirea
   receptorului controlul inca nu exista) se pune acum, o data */
void eDVBVolumecontrol::reaplicaAlsa()
{
	if (alsaInAsteptare)
		alsaInAsteptare = !alsaVolum.pune(leftVol, muted);
}
#endif
