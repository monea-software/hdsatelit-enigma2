/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsegalizator.cpp: egalizatorul in procesor (vezi hdsegalizator.h pentru drum si fire).
 *
 * Sesiunea (un post sau un fisier de proba):
 *   sursa (demux PES sau fisier TS / flux audio) -> PES -> flux elementar -> appsrc
 *   -> parser + decodor (GStreamer) -> audioconvert -> audioresample -> F32 48 kHz stereo -> appsink
 *   -> Lant (hdsegalizator_dsp.h: benzi, efect, Noapte, nivel, volum, limitator, rampa) + Spectru
 *   -> Potrivire (tampon cu potrivirea ceasurilor) -> 16 biti -> ALSA
 *   sau, la proba din fisier, direct -> 16 biti -> fisier WAV (fara tampon, cat de repede merge).
 *
 * AAC in LATM (cum transmit posturile DVB): cand imaginea are un decodor ADTS (faad pe receptor), cadrele LOAS se
 * impacheteaza din nou ca ADTS (hdsegalizator_flux.h, LatmLaAdts) si merg pe drumul ADTS; decodorul LATM (avdec_aac_latm)
 * se foloseste numai fara decodor ADTS sau cand configuratia postului nu se poate spune in ADTS.
 *
 * Cazurile in care sunetul se intoarce pe placa (mesajul 3 catre firul enigma2, care cheama reaplicarea): GStreamer
 * sau decodorul lipsesc, placa ALSA nu se deschide sau are iesirea oprita din mixer (comutatorul „ALL”/„Master” oprit
 * sau volumul lor la minim: ar iesi liniste), nicio data de sunet in PRIMA_DATA_MS de la pornire, eroare de decodare,
 * ALSA cade de mai multe ori la rand. Sursa care a cazut se tine minte si nu se mai ia pana la schimbarea
 * postului sau a setarii. O pauza a datelor dupa ce au mers (ploaie, postul tace) nu intoarce sunetul: placa n-ar avea
 * nici ea date; iese liniste pana revin datele.
 *
 * Canalele TV (vezi hdsegalizator.h): la sursele TV firul cititor pastreaza PTS-ul fiecarui PES si
 * il da bucatii trimise in GStreamer (appsrc in format „time”); mostrele decodate isi pastreaza timpul, deci fiecare
 * bucata scrisa in tampon are PTS-ul ei (marcajele sesiunii); firul placii compara PTS-ul cadrului care iese cu PTS-ul
 * imaginii aratate (CeasImagine: pe HiSilicon din /proc/msp/sync00, citit tot de firul cititor; altfel VIDEO_GET_PTS) si
 * hotaraste cu SincronImagine (sincronTv). La pornire si dupa un gol nimic nu iese pana la decizia pe primul esantion;
 * cat merge, abaterile mici le potriveste raportul, iar cele mari (peste PRAG_MERS_S) se fac dupa ce perioada coboara.
 * Iesirea trece prin RampaIesire: dupa orice tacere sunetul urca in RAMPA_IESIRE_S, tacerile pornesc stins.
 * Radio din satelit: tamponul de dinaintea placii tine TINTA_RADIO_MS (cu 150 ms se golea la cateva secunde).
 *
 * Posturile de pe internet (vezi hdsegalizator.h): playbin-ul serviciului -> sinkFlux() -> appsink -> laMostraFlux -> Lant ->
 * Potrivire (fara potrivirea ceasurilor; firul GStreamer asteapta placa) -> ALSA, sau WAV la proba. m_lacat_flux tine sesiunea
 * cat prelucreaza firul GStreamer: inchideSesiunea o scoate de sub el inainte s-o stearga.
 *
 * Volumul: placa aplica volumul enigma2 pe iesiri (atunci si pe sunetul nostru) sau pe pista ei (atunci nu). In modul
 * automat, la fiecare volum sub 100 se citeste o data /proc/msp/sound0: iesirile cu Vol(100) inseamna volum pe pista,
 * deci volumul se aplica aici, pe aceeasi scara ca volume.cpp (63 de trepte de 1 dB). Mutul se aplica mereu aici.
 */

#include <lib/service/hdsegalizator.h>
#include <lib/service/hdsegalizator_dsp.h>
#include <lib/service/hdsegalizator_flux.h>
#include <lib/base/ebase.h>
#include <lib/base/eerror.h>
#include <lib/base/message.h>
#include <lib/dvb/volume.h>

#if HAVE_GSTREAMER
#include <gst/gst.h>
#endif

#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
#include <linux/dvb/dmx.h>

/* ceasul demultiplexorului: ABI-ul driverului DVB ('o' 50), scos din antetele noi ale nucleului, pastrat de drivere */
#ifdef DMX_GET_STC
typedef struct dmx_stc CeasDemux;
#define CERERE_CEAS DMX_GET_STC
#else
struct CeasDemux
{
	unsigned int num;       /* ce ceas (0) */
	unsigned int base;      /* impartitorul pana la 90 kHz */
	unsigned long long stc;
};
#define CERERE_CEAS _IOR('o', 50, struct CeasDemux)
#endif

#include <stdlib.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

using namespace hdsegal;

namespace
{
	const int PRIMA_DATA_MS = 3000;       /* fara niciun octet de sunet atata timp de la pornire: sunetul inapoi pe placa */
	const int FARA_DATE_MS = 2000;        /* dupa ce au mers: starea „fara date” */
	const int PERIOADA_ALSA = 480;        /* 10 ms */
	const unsigned LATENTA_ALSA_US = 100000;
	/* TV: limitele sincronului (fara ceas, fara pornire potrivita, corectii la rand) sunt in SincronTv (hdsegalizator_dsp.h) */
	const int CITIRE_SYNC_MS = 100;       /* TV pe HiSilicon: ceasul imaginii din /proc/msp/sync00, la atat */
	const int TINTA_RADIO_MS = 350;       /* radio din satelit: tamponul de dinaintea placii (fara imagine, latenta nu conteaza) */
	const double RAMPA_IESIRE_S = 0.010;  /* sunetul urca dupa orice tacere si coboara inaintea unei corectii, in atat */
	const char *const SYNC_PLACA = "/proc/msp/sync00";   /* sincronul placii HiSilicon (decodorul principal) */
	const int POTRIVIRE_TV_MAX_MS = 300;
	const int CADERI_ALSA = 20;           /* scrieri ALSA cazute la rand dupa care sunetul se intoarce pe placa */
	/* TV pe HiSilicon: ALSA canta pe a doua pista a placii, alaturi de pista decodorului (care la preluare numai tace). A doua
	   pista cere memorie a placii; dupa zile de mers ea lipseste: ALSA primeste ENOMEM cat timp decodorul canta, iar
	   decodorul care nu-si ia pista (ALSA deschis inaintea lui) tine si ceasul imaginii pe loc si nu mai canta nici dupa
	   (masurat pe SF8008). De aceea ALSA se deschide abia cand placa canta si da ceasul, la ASTEAPTA_PISTA_MS, cu atatia ms
	   de sunet in tampon; refuzat atunci, sunetul ramane pe placa, neatins */
	const int ASTEAPTA_PISTA_MS = 10;
	const int PRELUARE_TAMPON_MS = 100;
	const size_t MAX_APPSRC = 256 * 1024; /* octeti in coada appsrc (demux): peste atat bucatile se arunca */
	const size_t MARIME_TAMPON_DEMUX = 128 * 1024;

	uint64_t acumMs()
	{
		struct timespec t;
		clock_gettime(CLOCK_MONOTONIC, &t);
		return (uint64_t)t.tv_sec * 1000u + (uint64_t)t.tv_nsec / 1000000u;
	}

	uint64_t procesorFirNs()
	{
		struct timespec t;
		clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
		return (uint64_t)t.tv_sec * 1000000000ull + (uint64_t)t.tv_nsec;
	}

	void numeFir(const char *nume)
	{
		pthread_setname_np(pthread_self(), nume);
	}

	/* ---------------------------------------------------------------- libasound, incarcata la nevoie */
	struct Alsa
	{
		/* valorile din alsa/pcm.h si alsa/mixer.h (ABI stabil): SND_PCM_STREAM_PLAYBACK, SND_PCM_FORMAT_S16_LE,
		   SND_PCM_ACCESS_RW_INTERLEAVED, SND_PCM_NONBLOCK, SND_PCM_STATE_DRAINING, SND_MIXER_SCHN_FRONT_LEFT */
		enum { REDARE = 0, S16_LE = 2, RW_INTRETESUT = 3, NEBLOCANT = 1, STARE_GOLIRE = 5, CANAL_STANGA = 0 };
		typedef int (*f_open)(void **, const char *, int, int);
		typedef int (*f_set_params)(void *, int, int, unsigned, unsigned, int, unsigned);
		typedef long (*f_writei)(void *, const void *, unsigned long);
		typedef int (*f_recover)(void *, int, int);
		typedef int (*f_close)(void *);
		typedef int (*f_drop)(void *);
		typedef int (*f_drain)(void *);
		typedef int (*f_nonblock)(void *, int);
		typedef int (*f_state)(void *);
		typedef const char *(*f_strerror)(int);
		typedef int (*f_delay)(void *, long *);
		/* mixerul (numai citire): o iesire oprita din mixer ar da liniste cu starea „merge” */
		typedef int (*f_mixer_open)(void **, int);
		typedef int (*f_mixer_attach)(void *, const char *);
		typedef int (*f_mixer_register)(void *, void *, void **);
		typedef int (*f_mixer_load)(void *);
		typedef int (*f_mixer_close)(void *);
		typedef void *(*f_elem)(void *);
		typedef const char *(*f_elem_nume)(void *);
		typedef int (*f_elem_are)(void *);
		typedef int (*f_elem_comutator)(void *, int, int *);
		typedef int (*f_elem_domeniu)(void *, long *, long *);
		typedef int (*f_elem_volum)(void *, int, long *);

		void *lib;
		std::once_flag o_data;
		f_open open;
		f_set_params set_params;
		f_writei writei;
		f_recover recover;
		f_close close;
		f_drop drop;
		f_drain drain;
		f_nonblock nonblock;
		f_state state;
		f_strerror strerror;
		f_delay delay;
		f_mixer_open m_open;
		f_mixer_attach m_attach;
		f_mixer_register m_register;
		f_mixer_load m_load;
		f_mixer_close m_close;
		f_elem m_primul;
		f_elem m_urmatorul;
		f_elem_nume m_nume;
		f_elem_are m_are_comutator, m_are_volum;
		f_elem_comutator m_comutator;
		f_elem_domeniu m_domeniu;
		f_elem_volum m_volum;

		Alsa(): lib(0), open(0), set_params(0), writei(0), recover(0), close(0), drop(0), drain(0), nonblock(0),
			state(0), strerror(0), delay(0), m_open(0), m_attach(0), m_register(0), m_load(0), m_close(0), m_primul(0),
			m_urmatorul(0), m_nume(0), m_are_comutator(0), m_are_volum(0), m_comutator(0), m_domeniu(0), m_volum(0) {}

		/* o singura data, de pe orice fir (firul enigma2 si firul de control o pot cere deodata) */
		bool incarca()
		{
			std::call_once(o_data, [this] { incarcaAcum(); });
			return lib != 0;
		}

		/* iesirea placii `placa` oprita din mixer: 1 da (comutatorul „Master” oprit, „ALL” pornit, sau volumul lor la
		   minim), 0 nu, -1 nu se stie (mixerul nu se poate citi). Numai citire.
		   „ALL Playback Switch” e al placii HiSilicon (HISIAIAO) si e MUTUL tuturor iesirilor: driverul (hi_aiao.ko,
		   snd_soc_put_hisi_switch) da valoarea direct functiei de mut, deci pornit = mut, oprit = sunet (pe receptor e oprit
		   si sunetul se aude). Un „Master” obisnuit e invers: pornit = sunet. */
		int iesireOprita(const std::string &placa)
		{
			if (!incarca() || !m_open)
				return -1;
			/* mixerul placii: „hw:N” din numele placii ALSA („hw:N,M”, „plughw:N,M”), altfel cel implicit */
			std::string ctl = "default";
			size_t p = placa.find("hw:");
			if (p != std::string::npos)
			{
				size_t v = placa.find(',', p);
				ctl = "hw:" + placa.substr(p + 3, v == std::string::npos ? std::string::npos : v - p - 3);
			}
			void *mixer = 0;
			if (m_open(&mixer, 0) < 0 || !mixer)
				return -1;
			int rez = -1;
			if (m_attach(mixer, ctl.c_str()) >= 0 && m_register(mixer, 0, 0) >= 0 && m_load(mixer) >= 0)
			{
				rez = 0;
				for (void *e = m_primul(mixer); e; e = m_urmatorul(e))
				{
					const char *n = m_nume(e);
					if (!n || (strcmp(n, "ALL") && strcmp(n, "Master")))
						continue;
					int pornit = 1;
					const bool e_mut = strcmp(n, "ALL") == 0;
					if (m_are_comutator(e) && m_comutator(e, CANAL_STANGA, &pornit) >= 0 && (e_mut ? pornit : !pornit))
					{
						eDebug("[HdsEgalizator] mixerul %s: %s", ctl.c_str(), e_mut ? "comutatorul ALL pornit (mut)" :
							"comutatorul Master oprit");
						rez = 1;
					}
					long mic = 0, mare = 0, vol = 0;
					if (m_are_volum(e) && m_domeniu(e, &mic, &mare) >= 0 && mare > mic &&
						m_volum(e, CANAL_STANGA, &vol) >= 0 && vol <= mic)
					{
						eDebug("[HdsEgalizator] mixerul %s: volumul %s la minim", ctl.c_str(), n);
						rez = 1;
					}
				}
			}
			m_close(mixer);
			return rez;
		}

	private:
		void incarcaAcum()
		{
			/* HDS_EGAL_ALSA: proba fara placa de sunet, in emulator, o biblioteca cu aceleasi functii */
			const char *biblioteca = getenv("HDS_EGAL_ALSA");
			void *l = biblioteca && *biblioteca ? dlopen(biblioteca, RTLD_NOW | RTLD_LOCAL) : dlopen("libasound.so.2", RTLD_NOW | RTLD_LOCAL);
			if (!l)
			{
				eDebug("[HdsEgalizator] libasound.so.2 lipseste: %s", dlerror());
				return;
			}
			open = (f_open)dlsym(l, "snd_pcm_open");
			set_params = (f_set_params)dlsym(l, "snd_pcm_set_params");
			writei = (f_writei)dlsym(l, "snd_pcm_writei");
			recover = (f_recover)dlsym(l, "snd_pcm_recover");
			close = (f_close)dlsym(l, "snd_pcm_close");
			drop = (f_drop)dlsym(l, "snd_pcm_drop");
			drain = (f_drain)dlsym(l, "snd_pcm_drain");
			nonblock = (f_nonblock)dlsym(l, "snd_pcm_nonblock");
			state = (f_state)dlsym(l, "snd_pcm_state");
			strerror = (f_strerror)dlsym(l, "snd_strerror");
			delay = (f_delay)dlsym(l, "snd_pcm_delay");     /* numai pentru sincronul TV; fara ea se ia latenta pusa la deschidere */
			if (!open || !set_params || !writei || !recover || !close || !drop || !drain || !nonblock || !state || !strerror)
			{
				eDebug("[HdsEgalizator] libasound.so.2 fara functiile de redare");
				dlclose(l);
				return;
			}
			m_open = (f_mixer_open)dlsym(l, "snd_mixer_open");
			m_attach = (f_mixer_attach)dlsym(l, "snd_mixer_attach");
			m_register = (f_mixer_register)dlsym(l, "snd_mixer_selem_register");
			m_load = (f_mixer_load)dlsym(l, "snd_mixer_load");
			m_close = (f_mixer_close)dlsym(l, "snd_mixer_close");
			m_primul = (f_elem)dlsym(l, "snd_mixer_first_elem");
			m_urmatorul = (f_elem)dlsym(l, "snd_mixer_elem_next");
			m_nume = (f_elem_nume)dlsym(l, "snd_mixer_selem_get_name");
			m_are_comutator = (f_elem_are)dlsym(l, "snd_mixer_selem_has_playback_switch");
			m_are_volum = (f_elem_are)dlsym(l, "snd_mixer_selem_has_playback_volume");
			m_comutator = (f_elem_comutator)dlsym(l, "snd_mixer_selem_get_playback_switch");
			m_domeniu = (f_elem_domeniu)dlsym(l, "snd_mixer_selem_get_playback_volume_range");
			m_volum = (f_elem_volum)dlsym(l, "snd_mixer_selem_get_playback_volume");
			if (!m_open || !m_attach || !m_register || !m_load || !m_close || !m_primul || !m_urmatorul || !m_nume ||
				!m_are_comutator || !m_are_volum || !m_comutator || !m_domeniu || !m_volum)
			{
				/* fara functiile mixerului se merge mai departe: lipseste numai verificarea iesirii oprite */
				eDebug("[HdsEgalizator] libasound.so.2 fara functiile mixerului");
				m_open = 0;
			}
			lib = l;
		}
	};

	Alsa alsa;

	/* coborarea si linistea din tamponul placii se aud pana la capat, dar cel mult ~200 ms: o placa blocata nu tine firul
	   de iesire (si prin el firul de control, care il asteapta) */
	void golesteCuLimita(void *pcm)
	{
		alsa.nonblock(pcm, 1);
		if (alsa.drain(pcm) == -EAGAIN)
			for (int i = 0; i < 20 && alsa.state(pcm) == Alsa::STARE_GOLIRE; i++)
				usleep(10000);
		if (alsa.state(pcm) == Alsa::STARE_GOLIRE)
			alsa.drop(pcm);
	}

	/* ---------------------------------------------------------------- PES -> flux elementar audio */
	class PesLaEs
	{
	public:
		/* bucati de PES taiate oricum -> octetii sunetului (stream id 0xC0-0xDF) adaugati in `es`; cu `pts`, pentru
		   fiecare PES cu PTS: (locul in `es` unde incepe sunetul lui, PTS-ul pe 33 de biti) */
		void adauga(const uint8_t *d, size_t n, std::vector<uint8_t> &es,
			std::vector<std::pair<size_t, uint64_t> > *pts = 0)
		{
			m_buf.insert(m_buf.end(), d, d + n);
			size_t i = 0, pastreaza = m_buf.size();
			const size_t marime = m_buf.size();
			while (true)
			{
				size_t p = cauta(i);
				if (p == NIMIC)
				{
					pastreaza = marime > 3 ? marime - 3 : 0;
					if (pastreaza < i)
						pastreaza = i;
					break;
				}
				if (p + 9 > marime)
				{
					pastreaza = p;
					break;
				}
				if ((m_buf[p + 6] & 0xC0) != 0x80)
				{
					i = p + 1;
					continue;
				}
				size_t lungime = ((size_t)m_buf[p + 4] << 8) | m_buf[p + 5];
				size_t inceput = p + 9 + m_buf[p + 8];
				size_t sfarsit;
				if (lungime == 0)
				{
					size_t q = cauta(inceput);
					if (q == NIMIC)
					{
						pastreaza = p;
						break;
					}
					sfarsit = q;
				}
				else
				{
					sfarsit = p + 6 + lungime;
					if (sfarsit > marime)
					{
						pastreaza = p;
						break;
					}
				}
				if (inceput < sfarsit)
				{
					if (pts && (m_buf[p + 7] & 0x80) && m_buf[p + 8] >= 5)
					{
						const uint8_t *h = &m_buf[p + 9];
						uint64_t v = ((uint64_t)(h[0] & 0x0E) << 29) | ((uint64_t)h[1] << 22) |
							((uint64_t)(h[2] & 0xFE) << 14) | ((uint64_t)h[3] << 7) | (uint64_t)(h[4] >> 1);
						pts->push_back(std::make_pair(es.size(), v));
					}
					es.insert(es.end(), m_buf.begin() + inceput, m_buf.begin() + sfarsit);
				}
				i = sfarsit;
			}
			m_buf.erase(m_buf.begin(), m_buf.begin() + pastreaza);
			if (m_buf.size() > 512 * 1024)
				m_buf.clear();
		}

		void goleste() { m_buf.clear(); }

	private:
		static const size_t NIMIC = (size_t)-1;

		size_t cauta(size_t de_la) const
		{
			for (size_t k = de_la; k + 3 < m_buf.size(); k++)
				if (m_buf[k] == 0 && m_buf[k + 1] == 0 && m_buf[k + 2] == 1 && (m_buf[k + 3] & 0xE0) == 0xC0)
					return k;
			return NIMIC;
		}

		std::vector<uint8_t> m_buf;
	};

	/* ---------------------------------------------------------------- LOAS -> cadre intregi (AAC in LATM) */
	class LoasCadre
	{
	public:
		/* fluxul LOAS (sincronizarea 0x2B7 pe 11 biti, lungimea pe 13 biti) -> cadre intregi, cate unul pe bucata:
		   decodorul LATM vrea cadrele despartite (aacparse nu le desparte bine). Un inceput fals se sare cand dupa
		   cadru nu urmeaza alta sincronizare. */
		void adauga(const uint8_t *d, size_t n, std::vector<std::vector<uint8_t> > &cadre)
		{
			m_buf.insert(m_buf.end(), d, d + n);
			size_t i = 0;
			while (i + 3 <= m_buf.size())
			{
				if (m_buf[i] != 0x56 || (m_buf[i + 1] & 0xE0) != 0xE0)
				{
					i++;
					continue;
				}
				size_t l = 3 + (((size_t)(m_buf[i + 1] & 0x1f) << 8) | m_buf[i + 2]);
				if (i + l > m_buf.size())
					break;
				if (i + l + 2 <= m_buf.size() && (m_buf[i + l] != 0x56 || (m_buf[i + l + 1] & 0xE0) != 0xE0))
				{
					i++;
					continue;
				}
				cadre.push_back(std::vector<uint8_t>(m_buf.begin() + i, m_buf.begin() + i + l));
				i += l;
			}
			m_buf.erase(m_buf.begin(), m_buf.begin() + i);
			if (m_buf.size() > 64 * 1024)
				m_buf.clear();
		}

	private:
		std::vector<uint8_t> m_buf;
	};

	/* ---------------------------------------------------------------- pachete TS -> PES (numai fisiere de proba) */
	class TsLaPes
	{
	public:
		explicit TsLaPes(int pid): m_pid(pid) {}

		/* pachete intregi de 188 de octeti; cu pid -1 se alege primul PID care incepe un PES audio */
		void adauga(const uint8_t *d, size_t n, std::vector<uint8_t> &pes)
		{
			for (size_t o = 0; o + 188 <= n; o += 188)
			{
				const uint8_t *p = d + o;
				if (p[0] != 0x47)
					continue;
				int pid = ((p[1] & 0x1f) << 8) | p[2];
				bool inceput = p[1] & 0x40;
				int afc = (p[3] >> 4) & 3;
				if (!(afc & 1))
					continue;
				size_t poz = 4;
				if (afc & 2)
					poz += 1 + p[4];
				if (poz >= 188)
					continue;
				if (m_pid < 0)
				{
					if (inceput && poz + 4 <= 188 && p[poz] == 0 && p[poz + 1] == 0 && p[poz + 2] == 1 &&
						(p[poz + 3] & 0xE0) == 0xC0)
						m_pid = pid;
					else
						continue;
				}
				if (pid == m_pid)
					pes.insert(pes.end(), p + poz, p + 188);
			}
		}

		int pid() const { return m_pid; }

	private:
		int m_pid;
	};

	/* ---------------------------------------------------------------- felul fluxului dupa primele cadre */

	/* un cadru AC-3 / E-AC-3 la d[0..] (sincronizarea 0x0B77, ATSC A/52): lungimea lui in octeti si bsid-ul (pana la 10
	   AC-3, 11..16 E-AC-3), sau 0 */
	inline size_t lungimeDolby(const uint8_t *d, size_t n, int &bsid)
	{
		static const unsigned short cuvinte[38][3] = {
			{ 64, 69, 96 }, { 64, 70, 96 }, { 80, 87, 120 }, { 80, 88, 120 }, { 96, 104, 144 }, { 96, 105, 144 },
			{ 112, 121, 168 }, { 112, 122, 168 }, { 128, 139, 192 }, { 128, 140, 192 }, { 160, 174, 240 },
			{ 160, 175, 240 }, { 192, 208, 288 }, { 192, 209, 288 }, { 224, 243, 336 }, { 224, 244, 336 },
			{ 256, 278, 384 }, { 256, 279, 384 }, { 320, 348, 480 }, { 320, 349, 480 }, { 384, 417, 576 },
			{ 384, 418, 576 }, { 448, 487, 672 }, { 448, 488, 672 }, { 512, 557, 768 }, { 512, 558, 768 },
			{ 640, 696, 960 }, { 640, 697, 960 }, { 768, 835, 1152 }, { 768, 836, 1152 }, { 896, 975, 1344 },
			{ 896, 976, 1344 }, { 1024, 1114, 1536 }, { 1024, 1115, 1536 }, { 1152, 1253, 1728 },
			{ 1152, 1254, 1728 }, { 1280, 1393, 1920 }, { 1280, 1394, 1920 } };
		if (n < 6 || d[0] != 0x0B || d[1] != 0x77)
			return 0;
		bsid = d[5] >> 3;
		if (bsid <= 10)
		{
			int fscod = d[4] >> 6, frmsizecod = d[4] & 0x3f;
			if (fscod == 3 || frmsizecod >= 38)
				return 0;
			return (size_t)cuvinte[frmsizecod][fscod] * 2;
		}
		if (bsid <= 16)
		{
			if ((d[4] >> 6) == 3 && ((d[4] >> 4) & 3) == 3)
				return 0;                      /* fscod2 rezervat */
			return ((((size_t)d[2] & 7) << 8) | d[3]) * 2 + 2;
		}
		return 0;
	}

	inline int felDinEs(const uint8_t *d, size_t n)
	{
		for (size_t i = 0; i + 4 < n; i++)
		{
			if (d[i] == 0x0B && d[i + 1] == 0x77)
			{
				/* doua sincronizari la distanta unui cadru: AC-3 sau E-AC-3 dupa bsid */
				int bsid = 0, bsid2 = 0;
				size_t lung = lungimeDolby(d + i, n - i, bsid);
				if (lung > 7 && i + lung + 6 <= n && lungimeDolby(d + i + lung, n - i - lung, bsid2))
					return bsid > 10 ? eHdsEgalizator::felEac3 : eHdsEgalizator::felAc3;
			}
			if (d[i] == 0x56 && (d[i + 1] & 0xE0) == 0xE0)
			{
				size_t lung = ((size_t)(d[i + 1] & 0x1f) << 8) | d[i + 2];
				size_t urm = i + 3 + lung;
				if (urm + 1 < n && d[urm] == 0x56 && (d[urm + 1] & 0xE0) == 0xE0)
					return eHdsEgalizator::felAacLatm;
			}
			if (d[i] == 0xFF && (d[i + 1] & 0xF0) == 0xF0 && ((d[i + 1] >> 1) & 3) == 0)
			{
				size_t lung = ((size_t)(d[i + 3] & 3) << 11) | ((size_t)d[i + 4] << 3) | (i + 5 < n ? d[i + 5] >> 5 : 0);
				size_t urm = i + lung;
				if (lung > 7 && urm + 1 < n && d[urm] == 0xFF && (d[urm + 1] & 0xF6) == 0xF0)
					return eHdsEgalizator::felAacAdts;
			}
			if (d[i] == 0xFF && (d[i + 1] & 0xE0) == 0xE0 && ((d[i + 1] >> 1) & 3) != 0 && ((d[i + 1] >> 3) & 3) != 1)
			{
				int idx = d[i + 2] >> 4;
				if (idx != 0 && idx != 15 && ((d[i + 2] >> 2) & 3) != 3)
					return eHdsEgalizator::felMpeg;
			}
		}
		return -1;
	}

	/* numele codecului dupa primul antet MPEG audio: MP1 / MP2 / MP3 */
	inline const char *numeMpeg(const uint8_t *d, size_t n)
	{
		for (size_t i = 0; i + 3 < n; i++)
			if (d[i] == 0xFF && (d[i + 1] & 0xE0) == 0xE0 && ((d[i + 1] >> 1) & 3) != 0)
			{
				int strat = (d[i + 1] >> 1) & 3;
				return strat == 3 ? "MP1" : (strat == 2 ? "MP2" : "MP3");
			}
		return "MPEG";
	}

	/* ---------------------------------------------------------------- fisier WAV, 16 biti, stereo, 48 kHz */
	class Wav
	{
	public:
		Wav(): m_f(0), m_octeti(0) {}
		~Wav() { inchide(); }

		bool deschide(const std::string &cale)
		{
			m_f = fopen(cale.c_str(), "wb");
			if (!m_f)
				return false;
			m_octeti = 0;
			antet();
			return true;
		}

		void scrie(const int16_t *d, int esantioane)
		{
			if (m_f && fwrite(d, 2, esantioane, m_f) == (size_t)esantioane)
				m_octeti += (uint32_t)esantioane * 2;
		}

		void inchide()
		{
			if (!m_f)
				return;
			fseek(m_f, 0, SEEK_SET);
			antet();
			fclose(m_f);
			m_f = 0;
		}

		bool deschis() const { return m_f != 0; }

	private:
		void pune32(uint8_t *p, uint32_t v) { p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24; }
		void pune16(uint8_t *p, uint16_t v) { p[0] = v; p[1] = v >> 8; }

		void antet()
		{
			uint8_t h[44];
			memcpy(h, "RIFF", 4);
			pune32(h + 4, 36 + m_octeti);
			memcpy(h + 8, "WAVEfmt ", 8);
			pune32(h + 16, 16);
			pune16(h + 20, 1);
			pune16(h + 22, CANALE);
			pune32(h + 24, RATA);
			pune32(h + 28, RATA * CANALE * 2);
			pune16(h + 32, CANALE * 2);
			pune16(h + 34, 16);
			memcpy(h + 36, "data", 4);
			pune32(h + 40, m_octeti);
			if (fwrite(h, 1, 44, m_f) != 44)
				eDebug("[HdsEgalizator] antetul WAV nu s-a scris");
		}

		FILE *m_f;
		uint32_t m_octeti;
	};

	struct Sursa
	{
		int demux, pid, fel;
		bool tv;              /* canal cu imagine: sunetul se tine dupa ceasul imaginii */
		std::string fisier, wav;
		std::string flux;     /* adresa unui post de pe internet: decodeaza playbin-ul serviciului */
		Sursa(): demux(-1), pid(-1), fel(-1), tv(false) {}
		bool aceeasi(const Sursa &a) const
		{
			return demux == a.demux && pid == a.pid && fel == a.fel && tv == a.tv && fisier == a.fisier && flux == a.flux;
		}
		bool valida() const { return pid >= 0 || !fisier.empty() || !flux.empty(); }
	};

	/* cele 4 stari care se vad in stare() */
	enum Stare { STARE_OPRIT, STARE_PORNESTE, STARE_MERGE, STARE_FARA_DATE, STARE_EROARE, STARE_PROBA_GATA };
	const char *NUME_STARE[] = { "oprit", "porneste", "merge", "fara-date", "eroare", "proba-gata" };

	/* mesajele catre firul enigma2 (acelasi numar ca semnalul schimbare) */
	enum { MESAJ_MERGE = 1, MESAJ_OPRIT = 2, MESAJ_INAPOI_PE_PLACA = 3, MESAJ_FARA_DATE = 4, MESAJ_PROBA_GATA = 5,
		/* canal TV: drumul din procesor preia sunetul de la placa (Preluare, hdsegalizator_dsp.h) */
		MESAJ_PRELUARE = 6 };
}

/* ======================================================================== motorul (firele) */

class eHdsEgalizatorMotor
{
public:
	struct Sesiune
	{
		Sursa sursa, cerut;
		eHdsEgalizatorMotor *motor;
#if HAVE_GSTREAMER
		GstElement *pipe, *appsrc, *appsink, *decodor;
#endif
		std::thread cititor, iesire;
		std::atomic<bool> gata;
		int fd;
		void *pcm;
		Lant lant;
		Spectru spectru;
		Potrivire potrivire;
		Conversie16 conv;
		Wav wav;
		float tmp[BUCATA * CANALE];
		int16_t tmp16[BUCATA * CANALE];
		PesLaEs pes;
		LoasCadre loas;
		LatmLaAdts latm;
		bool reimpacheteaza;            /* LATM: cadrele merg ca ADTS spre decodorul ADTS */
		std::atomic<bool> latm_rau;     /* configuratia LATM a devenit una care nu se poate spune in ADTS */
		std::atomic<int> debit_antet;   /* kbit/s din antetul cadrelor MPEG (0: nu se stie) */
		uint64_t ultim_debit_ms;        /* firul cititor: ultima citire a antetului */
		std::vector<uint8_t> inceput;   /* octetii cititi inainte de pornirea decodorului */
		std::atomic<uint64_t> ns_cit, ns_dec, ns_ies;
		uint64_t ultim_ns_dec;
		std::atomic<uint64_t> octeti_es, cadre;
		std::atomic<uint64_t> ultima_data_ms;
		std::atomic<int> caderi_alsa;
		std::atomic<bool> eos;
		std::atomic<bool> rampaJos;
		std::atomic<double> pregain_db, abatere_ppm;
		std::atomic<int> benzi_active;
		std::atomic<unsigned> limitari;
		unsigned versiune;
		uint64_t pornit_ms;
		std::string decodor_nume, codec;
		bool info_decodor;
		int esantionare, canale;
		/* TV: PTS-ul bucatilor scrise in tampon si sincronul cu imaginea (hdsegalizator_dsp.h) */
		MarcajePts marcaje;
		SincronTv sincron;
		bool coboara;                /* firul placii: perioada aceasta coboara inaintea unei corectii */
		uint64_t pts_baza;           /* firul cititor: primul PTS al sesiunii (timpul 0 in GStreamer) */
		std::atomic<bool> pts_baza_ok;
		int fd_audio0;               /* numai o sesiune de flux, cu setFluxAudio0 */
		/* TV: placa canta sunetul pana la preluare (Preluare in hdsegalizator_dsp.h); firul placii: clipa mesajului (0 inca nu);
		   intentia = numarul alegerii de pe firul enigma2 pentru care s-a deschis sesiunea */
		std::atomic<bool> umbra;
		uint64_t preluare_la;
		bool rampa_preluare;
		unsigned long long intentie;
		/* TV pe HiSilicon: ALSA nu e deschis inca, placa canta; firul placii il deschide cand placa da ceasul
		   (asteaptaPista); alsa_refuzat: placa n-a avut loc pentru a doua pista, verifica() intoarce pe placa */
		std::atomic<bool> alsa_amanat, alsa_refuzat;
		std::string placa_amanata;

		Sesiune(): motor(0),
#if HAVE_GSTREAMER
			pipe(0), appsrc(0), appsink(0), decodor(0),
#endif
			gata(false), fd(-1), pcm(0), reimpacheteaza(false), latm_rau(false), debit_antet(0), ultim_debit_ms(0),
			ns_cit(0), ns_dec(0), ns_ies(0), ultim_ns_dec(0), octeti_es(0), cadre(0),
			ultima_data_ms(0), caderi_alsa(0), eos(false), rampaJos(false), pregain_db(0.0), abatere_ppm(0.0),
			benzi_active(0), limitari(0), versiune(0), pornit_ms(0), info_decodor(false),
			esantionare(0), canale(0), coboara(false), pts_baza(0), pts_baza_ok(false), fd_audio0(-1), umbra(false), preluare_la(0),
			rampa_preluare(false), intentie(0), alsa_amanat(false), alsa_refuzat(false)
		{
		}
	};

	eHdsEgalizatorMotor():
		pompa(0), m_cerereSpectru(0), m_stare(STARE_OPRIT), m_versiune(1), m_volum_mod(0), m_placa("default"), m_sesiune(0),
		m_ultim_volum(-1), m_ultim_mut(false), m_volum_aici(true), m_procent(0.0), m_procent_cit(0.0),
		m_procent_dec(0.0), m_procent_ies(0.0), m_debit(0), m_debit_aprox(true), m_ultim_octeti(0), m_ultim_cadre(0),
		m_ultim_masura(0), m_suma_octeti(0.0), m_suma_cadre(0.0), m_volumctl(0), m_tv(true), m_potrivire_tv_ms(0),
		m_ceas_placa(::access(SYNC_PLACA, R_OK) == 0), m_sesiune_flux(0), m_flux_audio0(false)
	{
		for (int i = 0; i < 3; i++)
			m_ultime_fir[i] = 0;
		std::thread t(&eHdsEgalizatorMotor::firControl, this);
		t.detach();
	}

	eFixedMessagePump<int> *pompa;
	std::atomic<uint64_t> m_cerereSpectru;    /* ultima citire a starii (ms), pentru spectrul la cerere */

	/* ---- firul enigma2 ---- */

	void porneste(const Sursa &s)
	{
		std::lock_guard<std::mutex> l(m_lacatComenzi);
		if (!s.flux.empty())
			++m_flux_porniri;
		/* canal TV: sesiunea tine minte alegerea pentru care porneste (preluarea de la placa se potriveste numai cu ea) */
		m_comenzi.push_back(Comanda(Comanda::PORNESTE, s, s.tv ? m_flux_intentie.load() : 0));
		m_cv.notify_one();
	}

	void opreste()
	{
		std::lock_guard<std::mutex> l(m_lacatComenzi);
		m_comenzi.push_back(Comanda(Comanda::OPRESTE, Sursa()));
		m_cv.notify_one();
	}
	bool asteaptaFluxul() const { return m_flux_porniri.load() != 0 || m_flux_deschis.load(); }

	/* canalele TV: daca driverul da ceasul demultiplexorului (STC), sunetul din procesor s-ar putea tine dupa imagine;
	   firul de control il citeste de doua ori (numai citire) si pune raspunsul in stare() si in jurnal */
	void probeazaCeasul(int demux)
	{
		Sursa s;
		s.demux = demux;
		std::lock_guard<std::mutex> l(m_lacatComenzi);
		m_comenzi.push_back(Comanda(Comanda::CEAS, s));
		m_cv.notify_one();
	}

	void setBanda(int i, double db)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_setari.benzi[i] = limiteaza(db, CASTIG_MINIM_DB, CASTIG_MAXIM_DB);
		m_versiune++;
	}

	void setNoapte(bool n)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_setari.noapte = n;
		m_versiune++;
	}

	void setEfect(int efect)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_setari.efect = efect >= 0 && efect < Efecte::NUMAR ? efect : 0;
		m_versiune++;
	}

	void setNivel(double db)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_setari.nivel_db = limiteaza(db, -12.0, 12.0);
		m_versiune++;
	}

	void setVolumMod(int mod)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_volum_mod = mod;
		m_ultim_volum = -1;        /* se hotaraste din nou */
	}

	void setPlaca(const std::string &p)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_placa = p.empty() ? "default" : p;
	}

	void setVolumControl(eDVBVolumecontrol *v) { m_volumctl = v; }

	void setTv(bool da) { m_tv = da; }
	bool tv() const { return m_tv.load(); }
	bool tvDeProba() const { return !m_ceas_placa; }
	bool tvOpritLaPornire() const { return m_tv_oprit_pornire.load(); }
	/* The processor path (GStreamer -> ALSA) is heard only where it was measured: the boards with the HiSilicon board
	   clock. On the others (Broadcom: Vu+ Duo 4K SE with the ALSA card "VuPlus", default = OSS /dev/dsp) the PCM takes
	   the sound and then stays in SETUP without any error the engine could see, while the board decoder has PID -1:
	   radio and stream radio were silent until the equalizer was switched off. There radio and streams stay on the
	   board decoder; TV keeps its trial (tvDeProba), where the board plays until the processor path takes over. */
	bool procesorNeprobat() const { return !m_ceas_placa; }
	bool pcmMesonRezervat()
	{
		std::lock_guard<std::mutex> l(m_lacat);
#ifdef HAVE_DREAMBOX_MESON
		return hdsegal::pcmMesonRezervat(true, m_placa.c_str());
#else
		return false;
#endif
	}
	void setPotrivireTv(int ms)
	{
		m_potrivire_tv_ms = ms < -POTRIVIRE_TV_MAX_MS ? -POTRIVIRE_TV_MAX_MS : (ms > POTRIVIRE_TV_MAX_MS ? POTRIVIRE_TV_MAX_MS : ms);
	}

	/* PTS-ul imaginii (firul enigma2, de la servicedvb, VIDEO_GET_PTS); reseteaza = alt serviciu. Pe HiSilicon ceasul
	   imaginii vine din sincronul placii (citesteCeasPlaca): VIDEO_GET_PTS e acolo cu 0,7-1,2 s inaintea imaginii de pe
	   ecran (masurat pe SF8008), deci se tine numai pentru comparatie in stare() */
	void ceasImagine(long long pts)
	{
		std::lock_guard<std::mutex> l(m_lacat_ceas);
		if (m_ceas_placa)
			m_ceas_decodor.citire(pts, (int64_t)acumMs());
		else
			m_ceas_imagine.citire(pts, (int64_t)acumMs());
	}

	void reseteazaCeasImagine()
	{
		std::lock_guard<std::mutex> l(m_lacat_ceas);
		m_ceas_imagine.reseteaza();
		m_ceas_decodor.reseteaza();
	}

	/* firul cititor, TV pe HiSilicon: VidLocalTime din /proc/msp/sync00 = PTS-ul (in ms) al imaginii aratate acum, cum il
	   tine sincronul placii; merge si cand decodorul placii n-are sunet (PID -1). Numai citire, 1-2 ms. */
	void citesteCeasPlaca();

	bool imagineLa(uint64_t t_ms, uint64_t &pts, int &unitate)
	{
		std::lock_guard<std::mutex> l(m_lacat_ceas);
		unitate = m_ceas_imagine.unitate();
		return m_ceas_imagine.la((int64_t)t_ms, pts);
	}

	/* sursa care merge (sau care porneste) acum, pentru idempotenta alegerii pistei */
	bool mergeCu(const Sursa &s)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		return m_sursa_dorita.valida() && m_sursa_dorita.aceeasi(s);
	}

	bool activ()
	{
		std::lock_guard<std::mutex> l(m_lacat);
		return m_sursa_dorita.valida();
	}

	/* canal TV dorit acum (sesiunea porneste, e in umbra sau a preluat): servicedvb trimite ceasul imaginii */
	bool tvDorit()
	{
		std::lock_guard<std::mutex> l(m_lacat);
		return m_sursa_dorita.valida() && m_sursa_dorita.tv;
	}

	/* sesiunea alegerii de acum a preluat sunetul de la placa (Preluare, hdsegalizator_dsp.h) */
	bool preluata() const
	{
		const unsigned long long p = m_preluat_intentie.load();
		return p != 0 && p == m_flux_intentie.load();
	}

	bool proba()
	{
		std::lock_guard<std::mutex> l(m_lacat);
		return !m_sursa_dorita.fisier.empty();
	}

	void noteazaDorita(const Sursa &s)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_sursa_dorita = s;
		++m_flux_intentie;
	}
	unsigned long long pregatesteFlux(const Sursa &s)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		if (!m_sursa_dorita.valida() || !m_sursa_dorita.aceeasi(s))
		{
			m_sursa_dorita = s;
			++m_flux_intentie;
		}
		return m_flux_intentie.load();
	}
	void fluxPregatit(unsigned long long token)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		if (token != m_flux_intentie.load() || m_sursa_dorita.flux.empty())
			return;
		std::lock_guard<std::mutex> c(m_lacatComenzi);
		++m_flux_porniri;
		m_comenzi.push_back(Comanda(Comanda::PORNESTE, m_sursa_dorita, token));
		m_cv.notify_one();
	}

	bool esuata(const Sursa &s)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		return m_esuata.valida() && m_esuata.aceeasi(s);
	}

	void noteazaEsuata(const Sursa &s)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_esuata = s;
	}

	void uitaEsuata()
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_esuata = Sursa();
	}

	PyObject *stare(const std::string &post);

	/* ---- fluxurile ---- */

	/* firul enigma2 */
	void setIesireFlux(const std::string &cale)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_iesire_flux = cale;
	}

	void setFluxAudio0(bool da) { m_flux_audio0 = da; }

	std::string iesireFlux()
	{
		std::lock_guard<std::mutex> l(m_lacat);
		return m_iesire_flux;
	}

	/* motivul pentru care adresa nu are decodor ("" daca n-a fost gasit asa ceva); cel mult cateva zeci de adrese */
	std::string motivFlux(const std::string &adresa)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		std::map<std::string, std::string>::const_iterator i = m_fara_decodor.find(adresa);
		return i == m_fara_decodor.end() ? std::string() : i->second;
	}

	void retineFlux(const std::string &adresa, const std::string &motiv)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		if (m_fara_decodor.size() >= 200)
			m_fara_decodor.clear();
		m_fara_decodor[adresa] = motiv;
	}

	void infoFlux(const std::string &codec, int kbit)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		if (m_sesiune && !m_sesiune->sursa.flux.empty())
		{
			m_sesiune->codec = codec;
			m_sesiune->debit_antet = kbit;
		}
	}

	/* firul GStreamer al serviciului */
#if HAVE_GSTREAMER
	static GstFlowReturn laMostraFlux(GstElement *sink, gpointer user);
#endif
	void mostreFlux(const float *date, int cadre);

	/* ---- firul de control ---- */
private:
	struct Comanda
	{
		enum Fel { PORNESTE, OPRESTE, CEAS } fel;
		Sursa sursa;
		unsigned long long flux_token;
		Comanda(Fel f, const Sursa &s, unsigned long long token = 0): fel(f), sursa(s), flux_token(token) {}
	};

	void trimite(int cod)
	{
		if (pompa)
			pompa->send(cod);
	}

	void seteazaStarea(Stare s, const std::string &motiv)
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_stare = s;
		m_motiv = motiv;
	}

	void firControl()
	{
		numeFir("hds-egal");
		while (true)
		{
			std::deque<Comanda> de_facut;
			{
				std::unique_lock<std::mutex> l(m_lacatComenzi);
				m_cv.wait_for(l, std::chrono::milliseconds(200), [this] { return !m_comenzi.empty(); });
				de_facut.swap(m_comenzi);
			}
			/* din mai multe comenzi la rand conteaza numai ultima pornire sau oprire (o schimbare rapida de posturi);
			   proba ceasului nu tine de sesiune */
			const Comanda *ultima = 0;
			for (size_t i = 0; i < de_facut.size(); i++)
			{
				if (de_facut[i].fel == Comanda::CEAS)
					citesteCeasul(de_facut[i].sursa.demux);
				else if (!de_facut[i].flux_token || de_facut[i].flux_token == m_flux_intentie.load())
					ultima = &de_facut[i];
			}
			/* Inclusiv confirmarile READY expirate elibereaza numaratoarea exact o data. */
			for (size_t i = 0; i < de_facut.size(); ++i)
				if (&de_facut[i] != ultima && de_facut[i].fel == Comanda::PORNESTE && !de_facut[i].sursa.flux.empty())
					--m_flux_porniri;
			if (ultima)
			{
				/* Pornirile de flux suprascrise nu vor mai deschide placa. Ultima ramane numarata
				   pana la sfarsitul deschiderii: nu exista o fereastra libera inainte de open(). */
				const Comanda &c = *ultima;
				if (c.fel == Comanda::PORNESTE)
				{
					inchideSesiunea();
					m_intentie_deschidere = c.flux_token;
					if (!c.flux_token || c.flux_token == m_flux_intentie.load())
						deschideSesiunea(c.sursa);
					if (!c.sursa.flux.empty())
						--m_flux_porniri;
				}
				else
				{
					bool era = m_sesiune != 0;
					inchideSesiunea();
					seteazaStarea(STARE_OPRIT, "");
					if (era)
						trimite(MESAJ_OPRIT);
				}
			}
			verifica();
		}
	}

	/* `s` e o copie: de cele mai multe ori vine din sesiunea pe care inchideSesiunea() o sterge */
	void esec(Sursa s, const std::string &motiv)
	{
		eDebug("[HdsEgalizator] sunetul se intoarce pe placa: %s", motiv.c_str());
		/* Un ceas neprobat: placa revine inaintea oricarei asteptari dupa ALSA/GStreamer.
		   Intrerupatorul este numai in RAM si nu se reseteaza la zap sau la schimbarea setarilor. */
		const bool tv_proba = s.tv && s.fisier.empty();
		if (!tv_proba)
			inchideSesiunea();
		{
			std::lock_guard<std::mutex> l(m_lacat);
			if (tv_proba)
			{
				m_tv_oprit_pornire = true;
				m_preluat_intentie = 0;
				if (m_sesiune)
					m_sesiune->rampaJos = true;
			}
			m_stare = STARE_EROARE;
			m_motiv = motiv;
			if (s.fisier.empty())
				m_esuata = s;
			/* alt post, pornit intre timp, ramane dorit */
			if (m_sursa_dorita.aceeasi(s))
				m_sursa_dorita = Sursa();
		}
		trimite(s.fisier.empty() ? MESAJ_INAPOI_PE_PLACA : MESAJ_OPRIT);
		if (tv_proba)
			inchideSesiunea();
	}

	void citesteCeasul(int demux);
	void notaDebit(Sesiune *s, const std::vector<uint8_t> &es);
	void deschideSesiunea(const Sursa &cerut);
	void deschideFlux(Sesiune *s, const Sursa &cerut);
	bool deschideIesirea(Sesiune *s, const Sursa &sursa, const Sursa &cerut, std::string &placa);
	void reiaMasurile();
	void inchideSesiunea();
	void verifica();
	void volum();
	void procesor();
	void firCititor(Sesiune *s);
	void firIesire(Sesiune *s);
	void prelucreaza(Sesiune *s, const float *date, int cadre, long long pts90);
	int sincronTv(Sesiune *s);
	bool asteaptaPista(Sesiune *s);
	void impingeTv(Sesiune *s, const std::vector<uint8_t> &es, const std::vector<std::pair<size_t, uint64_t> > &pts);
	void impingeCuPts(Sesiune *s, const uint8_t *d, size_t n, bool are_pts, uint64_t pts);
#if HAVE_GSTREAMER
	static GstFlowReturn laMostra(GstElement *sink, gpointer user);
	void infoDecodor(Sesiune *s);
#endif
	void impinge(Sesiune *s, const std::vector<uint8_t> &es, bool asteapta);
	void impingeBucata(Sesiune *s, const std::vector<uint8_t> &b);

	std::mutex m_lacatComenzi;
	std::condition_variable m_cv;
	std::deque<Comanda> m_comenzi;

	/* m_lacat: setarile, starea, sursele (firul enigma2 <-> firul de control <-> firul de decodare) */
	std::mutex m_lacat;
	Setari m_setari;
	Stare m_stare;
	std::string m_motiv;
	unsigned m_versiune;
	int m_volum_mod;
	std::string m_placa;
	Sursa m_sursa_dorita, m_esuata;
	std::string m_ceas_tv;                /* proba ceasului STC: „da”, „nu”, „fara-demux” sau gol */
	std::string m_iesire_flux;            /* proba: fisierul WAV al sesiunilor de flux */
	std::map<std::string, std::string> m_fara_decodor;   /* adresa -> motivul: se tine pana la repornire */

	/* numai pe firul de control */
	Sesiune *m_sesiune;
	int m_ultim_volum;
	bool m_ultim_mut;
	bool m_volum_aici;
	double m_procent, m_procent_cit, m_procent_dec, m_procent_ies;
	int m_debit;
	bool m_debit_aprox;                   /* debitul din octeti (AAC), nu din antet */
	uint64_t m_ultim_octeti, m_ultim_cadre, m_ultim_masura;
	double m_suma_octeti, m_suma_cadre;   /* ferestre de ~10 s pentru debit */
	uint64_t m_ultime_fir[3];
	eDVBVolumecontrol *m_volumctl;
	/* canalele TV */
	std::atomic<bool> m_tv;
	std::atomic<int> m_potrivire_tv_ms;
	std::mutex m_lacat_ceas;
	CeasImagine m_ceas_imagine;
	CeasImagine m_ceas_decodor;           /* pe HiSilicon: VIDEO_GET_PTS, numai pentru comparatie */
	const bool m_ceas_placa;              /* exista /proc/msp/sync00: ceasul imaginii din sincronul placii */
	std::atomic<bool> m_tv_oprit_pornire{false};
	/* sesiunea de flux care primeste mostre; laturi: firul GStreamer al serviciului si firul de control */
	std::mutex m_lacat_flux;
	Sesiune *m_sesiune_flux;
	std::atomic<bool> m_flux_audio0;
	std::atomic<unsigned> m_flux_porniri{0};
	std::atomic<bool> m_flux_deschis{false};
	std::atomic<unsigned long long> m_flux_intentie{1};
	/* canal TV: intentia comenzii care deschide sesiunea (firul de control) si a sesiunii care a preluat sunetul de la placa
	   (0: niciuna; firul placii o pune, inchideSesiunea o sterge) */
	unsigned long long m_intentie_deschidere = 0;
	std::atomic<unsigned long long> m_preluat_intentie{0};
};

/* ------------------------------------------------------------------------ decodoarele din GStreamer */

namespace
{
	struct Decodoare
	{
		bool gst;
		std::string mpeg, adts, latm, ac3, eac3;
		std::once_flag o_data;
		Decodoare(): gst(false) {}
	};
	Decodoare decodoare_;

#if HAVE_GSTREAMER
	inline bool exista(const char *nume)
	{
		GstElementFactory *f = gst_element_factory_find(nume);
		if (!f)
			return false;
		gst_object_unref(f);
		return true;
	}

	inline std::string primul(const char *const *nume)
	{
		for (; *nume; nume++)
			if (exista(*nume))
				return *nume;
		return "";
	}
#endif

	void cautaDecodoare()
	{
#if HAVE_GSTREAMER
		GError *err = 0;
		if (!gst_is_initialized() && !gst_init_check(0, 0, &err))
		{
			eDebug("[HdsEgalizator] GStreamer nu porneste: %s", err ? err->message : "?");
			if (err)
				g_error_free(err);
			return;
		}
		decodoare_.gst = true;
		static const char *const mpeg[] = { "mpg123audiodec", "avdec_mp2float", 0 };
		static const char *const adts[] = { "faad", "fdkaacdec", "avdec_aac", 0 };
		static const char *const latm[] = { "avdec_aac_latm", "fdkaacdec", 0 };
		/* AC-3 / E-AC-3: FFmpeg-ul imaginii 0.8.0; pe o imagine fara ele raman goale si
		   postul ramane pe placa, ca inainte. Cautarea e aici, la rulare, nu dupa o lista a imaginii. */
		static const char *const ac3[] = { "avdec_ac3", "avdec_ac3_fixed", 0 };
		static const char *const eac3[] = { "avdec_eac3", 0 };
		if (exista("mpegaudioparse"))
			decodoare_.mpeg = primul(mpeg);
		if (exista("aacparse"))
		{
			decodoare_.adts = primul(adts);
			decodoare_.latm = primul(latm);
		}
		if (exista("ac3parse"))
		{
			decodoare_.ac3 = primul(ac3);
			decodoare_.eac3 = primul(eac3);
		}
		eDebug("[HdsEgalizator] decodoare: MPEG %s, AAC ADTS %s, AAC LATM %s, AC-3 %s, E-AC-3 %s",
			decodoare_.mpeg.empty() ? "-" : decodoare_.mpeg.c_str(),
			decodoare_.adts.empty() ? "-" : decodoare_.adts.c_str(),
			!decodoare_.adts.empty() ? "prin ADTS" : (decodoare_.latm.empty() ? "-" : decodoare_.latm.c_str()),
			decodoare_.ac3.empty() ? "-" : decodoare_.ac3.c_str(),
			decodoare_.eac3.empty() ? "-" : decodoare_.eac3.c_str());
#endif
	}

	/* o singura cautare, de pe orice fir (firul enigma2 si firul de control o pot cere deodata) */
	const Decodoare &decodoare()
	{
		std::call_once(decodoare_.o_data, cautaDecodoare);
		return decodoare_;
	}

	/* LATM: cu un decodor ADTS in imagine, cadrele se impacheteaza ca ADTS (drumul decodorului de pe receptor) */
	const std::string &decodorPentru(int fel)
	{
		const Decodoare &d = decodoare();
		if (fel == eHdsEgalizator::felAacAdts)
			return d.adts;
		if (fel == eHdsEgalizator::felAacLatm)
			return d.adts.empty() ? d.latm : d.adts;
		if (fel == eHdsEgalizator::felAc3)
			return d.ac3;
		if (fel == eHdsEgalizator::felEac3)
			return d.eac3;
		return d.mpeg;
	}

	inline bool esteDolby(int fel)
	{
		return fel == eHdsEgalizator::felAc3 || fel == eHdsEgalizator::felEac3;
	}
}

/* ------------------------------------------------------------------------ ceasul demultiplexorului (canalele TV) */

void eHdsEgalizatorMotor::citesteCeasul(int demux)
{
	char cale[64];
	snprintf(cale, sizeof(cale), "/dev/dvb/adapter0/demux%d", demux);
	std::string rez;
	int fd = ::open(cale, O_RDWR | O_CLOEXEC);
	if (fd < 0)
		rez = "fara-demux";
	else
	{
		/* doua citiri la 100 ms: ceasul trebuie sa fi mers ~9000 de pasi de 90 kHz */
		CeasDemux a, b;
		memset(&a, 0, sizeof(a));
		a.num = 0;
		a.base = 1;
		b = a;
		bool bun = ::ioctl(fd, CERERE_CEAS, &a) >= 0;
		if (bun)
		{
			usleep(100000);
			bun = ::ioctl(fd, CERERE_CEAS, &b) >= 0;
		}
		::close(fd);
		long long pasi = 0;
		if (bun)
		{
			unsigned long long va = a.base ? a.stc / a.base : a.stc, vb = b.base ? b.stc / b.base : b.stc;
			pasi = (long long)(vb - va);
		}
		rez = bun && pasi > 4500 && pasi < 18000 ? "da" : "nu";
		eDebug("[HdsEgalizator] ceasul demultiplexorului (STC) pe demux%d: %s (%s, %lld pasi de 90 kHz in 100 ms)",
			demux, rez.c_str(), bun ? "citit" : "DMX_GET_STC refuzat", pasi);
	}
	std::lock_guard<std::mutex> l(m_lacat);
	m_ceas_tv = rez;
}

/* ------------------------------------------------------------------------ sesiunea */

void eHdsEgalizatorMotor::deschideSesiunea(const Sursa &cerut)
{
	Sursa sursa = cerut;
	seteazaStarea(STARE_PORNESTE, "");
#if HAVE_GSTREAMER
	const Decodoare &dec = decodoare();
	if (!dec.gst)
	{
		esec(cerut, "fara-gstreamer");
		return;
	}
	Sesiune *s = new Sesiune();
	s->motor = this;
	s->sursa = sursa;
	s->cerut = cerut;
	s->pornit_ms = acumMs();
	s->sincron.porneste(s->pornit_ms);
	/* canal TV: placa canta sunetul pana la preluare (Preluare, hdsegalizator_dsp.h) */
	s->umbra = sursa.tv && sursa.fisier.empty();
	s->intentie = m_intentie_deschidere;
	if (!sursa.fisier.empty() || !sursa.flux.empty())
		s->potrivire.faraPotrivire();
	else if (sursa.tv)
		s->potrivire.raportExtern(1.0);     /* TV: raportul il da sincronul cu imaginea */
	else
		/* radio din satelit: PES-urile vin la ~100-130 ms, dmix ia cate 43 ms; cu 150 ms tamponul atingea zero la cateva
		   secunde (o tacere scurta auzita, masurat pe SF8008) */
		s->potrivire.setTinta(RATA * TINTA_RADIO_MS / 1000);
	{
		/* de aici, esec() inchide tot ce s-a deschis in sesiune */
		std::lock_guard<std::mutex> l(m_lacat);
		m_sesiune = s;
	}
	if (!sursa.flux.empty())
	{
		deschideFlux(s, cerut);
		return;
	}
	std::vector<uint8_t> inceput;
	if (!sursa.fisier.empty())
	{
		/* proba: felul fluxului din primii 256 KB ai fisierului (firul cititor il citeste apoi de la capat) */
		FILE *f = fopen(sursa.fisier.c_str(), "rb");
		if (!f)
		{
			esec(cerut, "fisier-lipsa");
			return;
		}
		std::vector<uint8_t> brut(256 * 1024);
		size_t n = fread(brut.data(), 1, brut.size(), f);
		fclose(f);
		brut.resize(n);
		if (n >= 376 && brut[0] == 0x47 && brut[188] == 0x47)
		{
			TsLaPes ts(sursa.pid);
			std::vector<uint8_t> pes;
			ts.adauga(brut.data(), n - n % 188, pes);
			PesLaEs p;
			p.adauga(pes.data(), pes.size(), inceput);
			sursa.pid = ts.pid();
		}
		else
			inceput = brut;
		sursa.fel = felDinEs(inceput.data(), inceput.size());
		if (sursa.fel < 0)
		{
			esec(cerut, "format-necunoscut");
			return;
		}
	}
	else
	{
		char cale[64];
		snprintf(cale, sizeof(cale), "/dev/dvb/adapter0/demux%d", sursa.demux);
		s->fd = ::open(cale, O_RDWR | O_CLOEXEC);
		bool bun = s->fd >= 0;
		if (bun)
		{
			struct dmx_pes_filter_params f;
			memset(&f, 0, sizeof(f));
			f.pid = sursa.pid;
			f.input = DMX_IN_FRONTEND;
			f.output = DMX_OUT_TAP;
			f.pes_type = DMX_PES_OTHER;
			f.flags = DMX_IMMEDIATE_START;
			if (::ioctl(s->fd, DMX_SET_BUFFER_SIZE, MARIME_TAMPON_DEMUX) < 0)
				eDebug("[HdsEgalizator] DMX_SET_BUFFER_SIZE: %m");
			bun = ::ioctl(s->fd, DMX_SET_PES_FILTER, &f) >= 0;
			if (!bun)
				eDebug("[HdsEgalizator] filtrul PES pe %s, PID %d: %m", cale, sursa.pid);
		}
		else
			eDebug("[HdsEgalizator] %s: %m", cale);
		if (!bun)
		{
			esec(cerut, "demux-refuzat");
			return;
		}
		if (sursa.fel != eHdsEgalizator::felMpeg)
		{
			/* AAC: PMT spune numai „AAC” (ADTS si LATM apar sub ambele feluri), deci felul se afla din primele cadre;
			   octetii cititi aici intra primii in decodor */
			uint64_t pana = acumMs() + 800;
			std::vector<uint8_t> buf(16 * 1024);
			int fel = -1;
			while (fel < 0 && acumMs() < pana)
			{
				struct pollfd pfd;
				pfd.fd = s->fd;
				pfd.events = POLLIN;
				pfd.revents = 0;
				if (poll(&pfd, 1, 50) > 0 && (pfd.revents & POLLIN))
				{
					ssize_t n = ::read(s->fd, buf.data(), buf.size());
					if (n > 0)
						s->pes.adauga(buf.data(), (size_t)n, s->inceput);
				}
				fel = felDinEs(s->inceput.data(), s->inceput.size());
			}
			/* AAC: felul din cadre; Dolby: PMT spune AC-3 sau E-AC-3, dar decodorul se alege dupa bsid-ul cadrelor */
			if (esteDolby(sursa.fel) ? esteDolby(fel) : (fel == eHdsEgalizator::felAacAdts || fel == eHdsEgalizator::felAacLatm))
				sursa.fel = fel;
			if (!s->inceput.empty())
			{
				s->octeti_es += s->inceput.size();
				s->ultima_data_ms = acumMs();
			}
		}
	}
	/* TV cu LATM: fluxul LOAS intra cu PTS-ul fiecarui PES in aacparse, apoi in decodorul LATM (impachetarea ADTS de
	   mana, din impinge(), nu tine PTS-ul pe cadre) */
	const bool latm_tv = sursa.tv && sursa.fel == eHdsEgalizator::felAacLatm;
	const std::string &decodor = latm_tv ? decodoare().latm : decodorPentru(sursa.fel);
	if (decodor.empty())
	{
		esec(cerut, sursa.fel == eHdsEgalizator::felMpeg ? "fara-decodor-mpeg" :
			(esteDolby(sursa.fel) ? "fara-decodor-dolby" : "fara-decodor-aac"));
		return;
	}
	if (sursa.fel == eHdsEgalizator::felAacLatm && !latm_tv && !decodoare().adts.empty())
	{
		/* configuratia din primele cadre: una care nu se poate spune in ADTS (mai multe programe, cadre de 960...)
		   intoarce sunetul pe placa; fara configuratie inca (vine din cand in cand) se merge pe ADTS */
		const std::vector<uint8_t> &primii = sursa.fisier.empty() ? s->inceput : inceput;
		LoasCadre loas;
		LatmLaAdts proba;
		std::vector<std::vector<uint8_t> > cadre;
		std::vector<uint8_t> adts;
		loas.adauga(primii.data(), primii.size(), cadre);
		for (size_t i = 0; i < cadre.size() && !proba.cadreFacute() && !proba.nesuportat(); i++)
			proba.cadru(cadre[i].data(), cadre[i].size(), adts);
		if (!proba.cadreFacute() && proba.nesuportat())
		{
			esec(cerut, "latm-nesuportat");
			return;
		}
		/* HE-AAC (SBR / PS semnalate, obiectul 5/29): cadrele merg tot prin ADTS, cu obiectul miezului, iar decodorul
		   gaseste SBR si PS in cadre (semnalarea implicita). Refuzul de dinainte (numai AAC-LC) a cazut cu
		   hotararea pentru 0.8.0 (AAC intreg, cu HE-AAC). */
		s->reimpacheteaza = true;
		if (proba.cadreFacute())
			eDebug("[HdsEgalizator] LATM prin ADTS: profilul %d, esantionarea %d, canalele %d%s%s", proba.config().profil,
				proba.config().idx_esantionare, proba.config().canale, proba.config().sbr ? ", SBR" : "",
				proba.config().ps ? ", PS" : "");
	}
	{
		/* stare() le citeste de pe firul enigma2 */
		std::lock_guard<std::mutex> l(m_lacat);
		s->sursa = sursa;
		s->decodor_nume = decodor;
		if (sursa.fel == eHdsEgalizator::felMpeg)
			s->codec = inceput.empty() ? "MPEG" : numeMpeg(inceput.data(), inceput.size());
		else if (sursa.fel == eHdsEgalizator::felAc3)
			s->codec = "AC-3";
		else if (sursa.fel == eHdsEgalizator::felEac3)
			s->codec = "E-AC-3";
		else
			s->codec = sursa.fel == eHdsEgalizator::felAacLatm ? "AAC (LATM)" : "AAC";
	}

	std::string placa;
	if (sursa.tv && sursa.fisier.empty() && m_ceas_placa)
	{
		/* HiSilicon: ALSA se deschide in firul placii, abia dupa ce decodorul placii si-a luat pista (asteaptaPista) */
		{
			std::lock_guard<std::mutex> l(m_lacat);
			placa = m_placa;
		}
		if (!alsa.incarca())
		{
			esec(cerut, "fara-alsa");
			return;
		}
		if (alsa.iesireOprita(placa) == 1)
		{
			esec(cerut, "placa-oprita");
			return;
		}
		s->placa_amanata = placa;
		s->alsa_amanat = true;
	}
	else if (!deschideIesirea(s, sursa, cerut, placa))
		return;

	/* LATM spre decodorul LATM: cadrele LOAS le desparte firul cititor (LoasCadre), deci fara parser; LATM prin ADTS
	   merge pe drumul ADTS */
	const int drum = s->reimpacheteaza ? (int)eHdsEgalizator::felAacAdts : sursa.fel;
	const char *caps = drum == eHdsEgalizator::felMpeg ? "audio/mpeg,mpegversion=(int)1" :
		(drum == eHdsEgalizator::felAc3 ? "audio/x-ac3" :
		(drum == eHdsEgalizator::felEac3 ? "audio/x-eac3" :
		(drum == eHdsEgalizator::felAacLatm ? (latm_tv ? "audio/mpeg,mpegversion=(int)4,stream-format=(string)loas" :
		"audio/mpeg,mpegversion=(int)4,stream-format=(string)loas,framed=(boolean)true") :
		"audio/mpeg,mpegversion=(int)4,stream-format=(string)adts")));
	const char *parser = drum == eHdsEgalizator::felMpeg ? "mpegaudioparse ! " :
		(esteDolby(drum) ? "ac3parse ! " : (drum == eHdsEgalizator::felAacLatm && !latm_tv ? "" : "aacparse ! "));
	char text[1024];
	snprintf(text, sizeof(text),
		"appsrc name=sursa caps=\"%s\" format=%s is-live=%s block=%s max-bytes=%u ! %s%s name=decodor ! "
		"audioconvert ! audioresample ! audio/x-raw,format=F32LE,rate=%d,channels=%d,layout=interleaved ! "
		"appsink name=iesire emit-signals=true sync=false max-buffers=16 drop=false",
		/* cu parser, octetii intra ca flux (bytes); cadrele LATM despartite merg direct in decodor, care cere timp; la TV
		   fiecare PES intra cu PTS-ul lui (time), ca mostrele decodate sa-l pastreze */
		caps, ((drum == eHdsEgalizator::felAacLatm && !latm_tv) || sursa.tv) ? "time" : "bytes",
		sursa.fisier.empty() ? "true" : "false", sursa.fisier.empty() ? "false" : "true",
		(unsigned)(sursa.fisier.empty() ? MAX_APPSRC * 2 : 65536), parser, decodor.c_str(), RATA, CANALE);
	GError *err = 0;
	GstElement *pipe = gst_parse_launch(text, &err);
	if (!pipe || err)
	{
		eDebug("[HdsEgalizator] drumul GStreamer nu se face: %s", err ? err->message : "?");
		if (err)
			g_error_free(err);
		if (pipe)
			gst_object_unref(pipe);
		esec(cerut, "eroare-gstreamer");
		return;
	}
	s->pipe = pipe;
	s->appsrc = gst_bin_get_by_name(GST_BIN(s->pipe), "sursa");
	s->appsink = gst_bin_get_by_name(GST_BIN(s->pipe), "iesire");
	s->decodor = gst_bin_get_by_name(GST_BIN(s->pipe), "decodor");
	if (!s->appsrc || !s->appsink || !s->decodor)
	{
		esec(cerut, "eroare-gstreamer");
		return;
	}
	g_signal_connect(s->appsink, "new-sample", G_CALLBACK(&eHdsEgalizatorMotor::laMostra), s);

	/* lantul porneste direct cu setarile de acum si urca in RAMPA_MS */
	{
		std::lock_guard<std::mutex> l(m_lacat);
		s->lant.seteaza(m_setari);
		s->versiune = m_versiune;
	}
	s->lant.aseazaBenzile();
	s->lant.rampa(true);

	if (gst_element_set_state(s->pipe, GST_STATE_PLAYING) == GST_STATE_CHANGE_FAILURE)
	{
		esec(cerut, "eroare-gstreamer");
		return;
	}
	s->cititor = std::thread(&eHdsEgalizatorMotor::firCititor, this, s);
	if (s->pcm || s->alsa_amanat.load())
		s->iesire = std::thread(&eHdsEgalizatorMotor::firIesire, this, s);
	reiaMasurile();
	eDebug("[HdsEgalizator] pornit: %s%s, PID %d, %s, %s%s, iesirea %s", sursa.fisier.empty() ? "demux" : sursa.fisier.c_str(),
		sursa.tv ? " (TV, dupa ceasul imaginii)" : "", sursa.pid, s->codec.c_str(), decodor.c_str(),
		s->reimpacheteaza ? " (prin ADTS)" : "", sursa.fisier.empty() ? placa.c_str() : sursa.wav.c_str());
#else
	esec(cerut, "fara-gstreamer");
#endif
}

#if HAVE_GSTREAMER /* chemata numai din ramurile GStreamer (deschideSesiunea, deschideFlux) */
/* iesirea: ALSA pentru posturi si pentru proba in timp real (iesirea „alsa”), altfel fisierul WAV al probei. La esec a chemat
   esec() si intoarce false. */
bool eHdsEgalizatorMotor::deschideIesirea(Sesiune *s, const Sursa &sursa, const Sursa &cerut, std::string &placa)
{
	{
		std::lock_guard<std::mutex> l(m_lacat);
		placa = m_placa;
	}
	if (sursa.wav.empty() || sursa.wav.compare(0, 4, "alsa") == 0)
	{
		if (!alsa.incarca())
		{
			esec(cerut, "fara-alsa");
			return false;
		}
		if (alsa.iesireOprita(placa) == 1)
		{
			esec(cerut, "placa-oprita");
			return false;
		}
		/* deschiderea nu asteapta o placa ocupata (firul de control n-ar mai ajunge la intoarcerea pe placa); scrierile
		   apoi asteapta placa */
		void *pcm = 0;
		int r = alsa.open(&pcm, placa.c_str(), Alsa::REDARE, Alsa::NEBLOCANT);
		if (r >= 0)
		{
			{
				std::lock_guard<std::mutex> l(m_lacat);
				s->pcm = pcm;
			}
			r = alsa.nonblock(pcm, (!sursa.flux.empty() || sursa.tv) ? 1 : 0);
			if (r >= 0)
				r = alsa.set_params(pcm, Alsa::S16_LE, Alsa::RW_INTRETESUT, CANALE, RATA, 1, LATENTA_ALSA_US);
		}
		if (r < 0)
		{
			eDebug("[HdsEgalizator] placa ALSA %s: %s", placa.c_str(), alsa.strerror(r));
			esec(cerut, "alsa-refuzat");
			return false;
		}
	}
	else if (!s->wav.deschide(sursa.wav))
	{
		esec(cerut, "wav-refuzat");
		return false;
	}
	return true;
}
#endif

void eHdsEgalizatorMotor::reiaMasurile()
{
	m_ultim_volum = -1;
	m_ultim_octeti = 0;
	m_ultim_cadre = 0;
	m_suma_octeti = m_suma_cadre = 0.0;
	m_ultim_masura = acumMs();
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_debit = 0;
		m_debit_aprox = true;
	}
	for (int i = 0; i < 3; i++)
		m_ultime_fir[i] = 0;
}

#if HAVE_GSTREAMER /* chemata numai din ramura GStreamer a lui deschideSesiunea */
/* un post de pe internet: numai iesirea si lantul; decodeaza playbin-ul serviciului, iar mostrele vin prin mostreFlux */
void eHdsEgalizatorMotor::deschideFlux(Sesiune *s, const Sursa &cerut)
{
	m_flux_deschis = true;
	if (m_flux_audio0.load())
	{
		s->fd_audio0 = ::open("/dev/dvb/adapter0/audio0", O_RDWR | O_CLOEXEC);
		eDebug("[HdsEgalizator] flux: audio0 %s", s->fd_audio0 >= 0 ? "deschis" : "nu se deschide");
	}
	std::string placa;
	if (!deschideIesirea(s, s->sursa, cerut, placa))
		return;
	{
		std::lock_guard<std::mutex> l(m_lacat);
		s->lant.seteaza(m_setari);
		s->versiune = m_versiune;
	}
	s->lant.aseazaBenzile();
	s->lant.rampa(true);
	if (s->pcm)
		s->iesire = std::thread(&eHdsEgalizatorMotor::firIesire, this, s);
	reiaMasurile();
	{
		std::lock_guard<std::mutex> l(m_lacat_flux);
		m_sesiune_flux = s;
	}
	eDebug("[HdsEgalizator] pornit: flux online, iesirea %s", s->pcm ? placa.c_str() : s->sursa.wav.c_str());
}
#endif

void eHdsEgalizatorMotor::inchideSesiunea()
{
	Sesiune *s = m_sesiune;
	if (!s)
		return;
	{
		/* stare() (firul enigma2) citeste sesiunea sub lacat: de aici nu o mai vede */
		std::lock_guard<std::mutex> l(m_lacat);
		m_sesiune = 0;
	}
	m_preluat_intentie = 0;
	/* iesirea coboara in 20 ms, scrie doua perioade de liniste, le lasa sa se auda si se opreste singura */
	if (s->iesire.joinable())
	{
		s->rampaJos = true;
		s->iesire.join();
	}
	s->gata = true;
	{
		/* firul GStreamer al serviciului nu mai ajunge la ea: asteptarea din prelucreaza a iesit la rampaJos sau la gata */
		std::lock_guard<std::mutex> l(m_lacat_flux);
		if (m_sesiune_flux == s)
			m_sesiune_flux = 0;
	}
#if HAVE_GSTREAMER
	/* starea NULL deblocheaza si o impingere care asteapta loc in coada (proba din fisier) */
	if (s->appsrc)
	{
		GstFlowReturn r;
		g_signal_emit_by_name(s->appsrc, "end-of-stream", &r);
	}
	if (s->pipe)
		gst_element_set_state(s->pipe, GST_STATE_NULL);
#endif
	if (s->cititor.joinable())
		s->cititor.join();
	if (s->fd >= 0)
	{
		::ioctl(s->fd, DMX_STOP);
		::close(s->fd);
	}
	if (s->pcm)
		alsa.close(s->pcm);
	if (s->fd_audio0 >= 0)
		::close(s->fd_audio0);
	/* Nu m_sesiune=0: decodorul urmator poate porni numai dupa inchiderea ambelor iesiri. */
	if (!s->sursa.flux.empty())
		m_flux_deschis = false;
	s->wav.inchide();
#if HAVE_GSTREAMER
	if (s->decodor)
		gst_object_unref(s->decodor);
	if (s->appsink)
		gst_object_unref(s->appsink);
	if (s->appsrc)
		gst_object_unref(s->appsrc);
	if (s->pipe)
		gst_object_unref(s->pipe);
#endif
	eDebug("[HdsEgalizator] oprit dupa %llu ms: %llu octeti de sunet, %llu cadre, %u goluri",
		(unsigned long long)(acumMs() - s->pornit_ms), (unsigned long long)s->octeti_es.load(),
		(unsigned long long)s->cadre.load(), s->potrivire.goluri());
	if (s->sursa.tv)
		eDebug("[HdsEgalizator] TV: sincronul %s, ultima abatere %.0f ms, %u perioade de tacere, %u aruncari",
			s->sincron.stare.load() == SincronTv::POTRIVIT ? "potrivit" : (s->sincron.stare.load() == SincronTv::FARA_CEAS ?
			"fara ceasul imaginii" : (s->sincron.stare.load() == SincronTv::NEPOTRIVIT ? "nepotrivit" : "inca nepotrivit")),
			s->sincron.eroare_ms.load(), s->sincron.taceri.load(), s->sincron.aruncari.load());
	delete s;
}

/* ------------------------------------------------------------------------ firele */

void eHdsEgalizatorMotor::impinge(Sesiune *s, const std::vector<uint8_t> &es, bool asteapta)
{
#if HAVE_GSTREAMER
	if (es.empty() || !s->appsrc)
		return;
	if (!asteapta)
	{
		guint64 nivel = 0;
		g_object_get(s->appsrc, "current-level-bytes", &nivel, NULL);
		if (nivel > MAX_APPSRC)
			return;               /* decodorul a ramas in urma: bucata se pierde, nu memoria */
	}
	if (s->sursa.fel == eHdsEgalizator::felAacLatm)
	{
		std::vector<std::vector<uint8_t> > cadre;
		s->loas.adauga(es.data(), es.size(), cadre);
		if (s->reimpacheteaza)
		{
			std::vector<uint8_t> adts;
			for (size_t i = 0; i < cadre.size(); i++)
				s->latm.cadru(cadre[i].data(), cadre[i].size(), adts);
			if (s->latm.nesuportat())
				s->latm_rau = true;
			if (!adts.empty())
				impingeBucata(s, adts);
		}
		else
			for (size_t i = 0; i < cadre.size(); i++)
				impingeBucata(s, cadre[i]);
	}
	else
		impingeBucata(s, es);
#else
	(void)s;
	(void)es;
	(void)asteapta;
#endif
}

void eHdsEgalizatorMotor::impingeBucata(Sesiune *s, const std::vector<uint8_t> &b)
{
#if HAVE_GSTREAMER
	GstBuffer *g = gst_buffer_new_allocate(NULL, b.size(), NULL);
	gst_buffer_fill(g, 0, b.data(), b.size());
	GstFlowReturn r;
	g_signal_emit_by_name(s->appsrc, "push-buffer", g, &r);
	gst_buffer_unref(g);
#else
	(void)s;
	(void)b;
#endif
}

/* TV: fiecare PES cu PTS-ul lui; octetii de dinaintea primului PTS al sesiunii nu intra (fara timp) */
void eHdsEgalizatorMotor::impingeTv(Sesiune *s, const std::vector<uint8_t> &es,
	const std::vector<std::pair<size_t, uint64_t> > &pts)
{
#if HAVE_GSTREAMER
	if (es.empty() || !s->appsrc)
		return;
	guint64 nivel = 0;
	g_object_get(s->appsrc, "current-level-bytes", &nivel, NULL);
	if (nivel > MAX_APPSRC)
		return;
	size_t de_la = 0;
	bool are = false;
	uint64_t p = 0;
	for (size_t i = 0; i <= pts.size(); i++)
	{
		size_t pana = i < pts.size() ? pts[i].first : es.size();
		if (pana > de_la && (are || s->pts_baza_ok))
			impingeCuPts(s, es.data() + de_la, pana - de_la, are, p);
		if (i < pts.size())
		{
			de_la = pts[i].first;
			are = true;
			p = pts[i].second;
		}
	}
#else
	(void)s;
	(void)es;
	(void)pts;
#endif
}

void eHdsEgalizatorMotor::impingeCuPts(Sesiune *s, const uint8_t *d, size_t n, bool are_pts, uint64_t pts)
{
#if HAVE_GSTREAMER
	if (are_pts && !s->pts_baza_ok)
	{
		s->pts_baza = pts;
		s->pts_baza_ok = true;
	}
	GstBuffer *g = gst_buffer_new_allocate(NULL, n, NULL);
	gst_buffer_fill(g, 0, d, n);
	if (are_pts)
	{
		int64_t dif = diferentaPts(pts, s->pts_baza);
		if (dif >= 0)
			GST_BUFFER_PTS(g) = (GstClockTime)dif * 100000u / 9u;    /* 90 kHz -> ns */
	}
	GstFlowReturn r;
	g_signal_emit_by_name(s->appsrc, "push-buffer", g, &r);
	gst_buffer_unref(g);
#else
	(void)s;
	(void)d;
	(void)n;
	(void)are_pts;
	(void)pts;
#endif
}

/* debitul din antetul cadrelor MPEG (firul cititor, cel mult o data la 2 s dupa ce s-a gasit) */
void eHdsEgalizatorMotor::notaDebit(Sesiune *s, const std::vector<uint8_t> &es)
{
	if (s->sursa.fel != eHdsEgalizator::felMpeg || es.empty())
		return;
	uint64_t acum = acumMs();
	if (s->debit_antet.load() && acum - s->ultim_debit_ms < 2000)
		return;
	int k = debitMpeg(es.data(), es.size());
	if (k > 0)
	{
		s->debit_antet = k;
		s->ultim_debit_ms = acum;
	}
}

void eHdsEgalizatorMotor::firCititor(Sesiune *s)
{
	numeFir("hds-egal-cit");
	std::vector<uint8_t> buf(32 * 1024), es, pes;
	PesLaEs &p = s->pes;
	uint64_t ns0 = procesorFirNs();
	if (!s->sursa.fisier.empty())
	{
		FILE *f = fopen(s->sursa.fisier.c_str(), "rb");
		bool ts = false;
		TsLaPes t(s->sursa.pid);
		if (f)
		{
			size_t n = fread(buf.data(), 1, 376, f);
			ts = n == 376 && buf[0] == 0x47 && buf[188] == 0x47;
			fseek(f, 0, SEEK_SET);
		}
		while (f && !s->gata)
		{
			size_t n = fread(buf.data(), 1, ts ? 188 * 170 : buf.size(), f);
			if (n == 0)
				break;
			es.clear();
			if (ts)
			{
				pes.clear();
				t.adauga(buf.data(), n - n % 188, pes);
				p.adauga(pes.data(), pes.size(), es);
			}
			else
				es.assign(buf.begin(), buf.begin() + n);
			s->octeti_es += es.size();
			if (!es.empty())
				s->ultima_data_ms = acumMs();
			notaDebit(s, es);
			impinge(s, es, true);
			uint64_t ns1 = procesorFirNs();
			s->ns_cit += ns1 - ns0;
			ns0 = ns1;
		}
		if (f)
			fclose(f);
#if HAVE_GSTREAMER
		if (!s->gata && s->appsrc)
		{
			GstFlowReturn r;
			g_signal_emit_by_name(s->appsrc, "end-of-stream", &r);
		}
#endif
		return;
	}
	if (!s->inceput.empty())
	{
		/* la TV octetii cititi pentru felul fluxului n-au PTS: nu intra (impingeTv arunca oricum ce e inaintea primului PTS) */
		if (!s->sursa.tv)
			impinge(s, s->inceput, false);
		s->inceput.clear();
	}
	std::vector<std::pair<size_t, uint64_t> > pts;
	/* TV pe HiSilicon: firul acesta citeste si ceasul imaginii, la CITIRE_SYNC_MS (asteptarea mai scurta il tine la timp) */
	const bool ceas_placa = s->sursa.tv && m_ceas_placa;
	uint64_t ultim_sync = 0;
	while (!s->gata)
	{
		if (ceas_placa && acumMs() - ultim_sync >= (uint64_t)CITIRE_SYNC_MS)
		{
			ultim_sync = acumMs();
			citesteCeasPlaca();
		}
		struct pollfd pfd;
		pfd.fd = s->fd;
		pfd.events = POLLIN;
		pfd.revents = 0;
		int r = poll(&pfd, 1, ceas_placa ? 20 : 100);
		if (r > 0 && (pfd.revents & POLLIN))
		{
			ssize_t n = ::read(s->fd, buf.data(), buf.size());
			if (n > 0)
			{
				es.clear();
				pts.clear();
				p.adauga(buf.data(), (size_t)n, es, s->sursa.tv ? &pts : 0);
				if (!es.empty())
				{
					s->octeti_es += es.size();
					s->ultima_data_ms = acumMs();
					notaDebit(s, es);
					if (s->sursa.tv)
						impingeTv(s, es, pts);
					else
						impinge(s, es, false);
				}
			}
			else if (n < 0 && errno != EAGAIN && errno != EINTR && errno != EOVERFLOW)
				usleep(20000);
		}
		else if (r > 0)
			usleep(20000);        /* POLLERR (tampon plin la demux): o pauza scurta, fara bucla pe procesor */
		uint64_t ns1 = procesorFirNs();
		s->ns_cit += ns1 - ns0;
		ns0 = ns1;
	}
}

void eHdsEgalizatorMotor::firIesire(Sesiune *s)
{
	numeFir("hds-egal-ies");
	std::vector<float> f(PERIOADA_ALSA * CANALE);
	std::vector<int16_t> b(PERIOADA_ALSA * CANALE);
	uint64_t ns0 = procesorFirNs();
	int la_rand = 0, dupa = 0;
	double g = 1.0;
	const double pas_jos = 1.0 / (0.020 * RATA);
	/* dupa orice tacere (pornirea, golul, tacerea sincronului) sunetul urca in RAMPA_IESIRE_S, inaintea unei corectii
	   coboara; tacerile pornesc din ultimul esantion, stins: nicio treapta nu ajunge in placa */
	RampaIesire rampa(RAMPA_IESIRE_S);
	while (!s->gata)
	{
		if (s->alsa_amanat.load())
		{
			/* TV pe HiSilicon, inainte de preluare: placa canta, nimic nu iese de aici */
			if (s->rampaJos)
				break;
			if (!asteaptaPista(s))
				return;
			if (s->alsa_amanat.load())
			{
				usleep(ASTEAPTA_PISTA_MS * 1000);
				continue;
			}
		}
		/* TV: fara ceas, inainte de sincron sau fara PTS perioada e tacere; cu sunetul devreme, tacerea hotarata de sincron
		   (exact), apoi sunetul */
		int tacere = (s->sursa.tv && !s->rampaJos) ? sincronTv(s) : 0;
		/* canal TV in umbra: placa a cantat pana acum; sunetul de aici urca in rampa de preluare, iar mesajul care opreste
		   sunetul placii pleaca sa cada in rampa (Preluare, hdsegalizator_dsp.h) */
		if (s->umbra && s->preluare_la && !tvOpritLaPornire())
		{
			if (!s->rampa_preluare)
			{
				rampa.urcareaUrmatoare(Preluare::RAMPA_S);
				s->rampa_preluare = true;
			}
			const uint64_t acum = acumMs();
			if (acum >= s->preluare_la)
			{
				s->umbra = false;
				m_preluat_intentie = s->intentie;
				eDebug("[HdsEgalizator] TV: sunetul trece de pe placa in egalizator dupa %llu ms", (unsigned long long)(acum - s->pornit_ms));
				trimite(MESAJ_PRELUARE);
			}
		}
		const bool coboara = s->coboara;
		s->coboara = false;
		int produse = 0;
		if (tacere < PERIOADA_ALSA)
			produse = s->potrivire.citeste(f.data() + (size_t)tacere * CANALE, PERIOADA_ALSA - tacere);
		rampa.aplica(f.data(), PERIOADA_ALSA, tacere, produse, coboara);
		if (s->rampaJos)
		{
			for (int i = 0; i < PERIOADA_ALSA; i++)
			{
				g -= pas_jos;
				if (g < 0.0)
					g = 0.0;
				f[2 * i] *= (float)g;
				f[2 * i + 1] *= (float)g;
			}
			if (g <= 0.0 && ++dupa > 2)
				break;
		}
		s->conv.converteste(f.data(), b.data(), PERIOADA_ALSA * CANALE);
		s->abatere_ppm = (s->potrivire.raport() - 1.0) * 1e6;
		long w = alsa.writei(s->pcm, b.data(), PERIOADA_ALSA);
		if (!s->sursa.flux.empty() || s->sursa.tv)
		{
			/* Fluxul foloseste ALSA neblocant: oprirea nu poate ramane prinsa in writei.
			   Scrierile partiale se termina aici; la placa blocata nu pastram date fara limita. */
			long scris = w > 0 ? w : 0;
			uint64_t inceput = acumMs();
			while (scris < PERIOADA_ALSA && (w >= 0 || w == -EAGAIN || w == -EINTR))
			{
				if (s->gata)
				{
					alsa.drop(s->pcm);
					return;
				}
				/* la oprire 200 ms, cat sa se auda coborarea fara pocnet; in redare o placa ocupata scurt (schimbarea HDMI) nu e cadere */
				if (acumMs() - inceput >= (s->rampaJos ? 200u : 1000u)) { w = -EIO; break; }
				if (w <= 0) usleep(2000);
				w = alsa.writei(s->pcm, b.data() + scris * CANALE, PERIOADA_ALSA - scris);
				if (w > 0) scris += w;
			}
			if (scris == PERIOADA_ALSA) w = scris;
		}
		/* timpul firului cu tot cu scrierea in placa (asteptarea in writei nu consuma procesor) */
		uint64_t ns1 = procesorFirNs();
		s->ns_ies += ns1 - ns0;
		ns0 = ns1;
		if (w < 0)
		{
			/* recover(-ESTRPIPE) poate astepta resume fara limita, chiar pe un PCM neblocant.
			   Fluxul online revine pe decodorul placii; oprirea nu asteapta o placa suspendata. */
			if ((!s->sursa.flux.empty() || s->sursa.tv) &&
				(s->gata || s->rampaJos || (w != -EPIPE && w != -EINTR)))
			{
				s->caderi_alsa = CADERI_ALSA;
				alsa.drop(s->pcm);
				return;
			}
			int r = alsa.recover(s->pcm, (int)w, 1);
			if (r < 0)
			{
				if (++la_rand >= CADERI_ALSA)
				{
					s->caderi_alsa = la_rand;
					alsa.drop(s->pcm);
					return;
				}
				usleep(10000);
			}
		}
		else
			la_rand = 0;
	}
	if (!s->pcm)
		return;
	if (s->rampaJos)
		golesteCuLimita(s->pcm);
	else
		alsa.drop(s->pcm);
}

/* TV pe HiSilicon, firul placii, cat ALSA e amanat: ceasul imaginii (placa canta, deci sincronul placii il da). Cu ceasul
   stabil si sunet decodat in tampon ALSA se deschide alaturi de placa, apoi preluarea merge ca pe celelalte receptoare
   (SincronTv, rampa, pista placii tace). false: placa n-are loc pentru a doua pista (ENOMEM dupa zile de mers); sunetul
   ramane pe placa, care n-a fost atinsa (verifica() intoarce cu alsa-refuzat) */
bool eHdsEgalizatorMotor::asteaptaPista(Sesiune *s)
{
	s->sincron.faraPornire = true;
	sincronTv(s);
	if (!s->sincron.ceasStabil() || s->potrivire.umplere() < RATA * PRELUARE_TAMPON_MS / 1000 ||
		s->sincron.stare.load() == SincronTv::FARA_CEAS)
	{
		/* ceasul placii vine, dar nu se linisteste niciodata: dupa cat ar fi asteptat drumul obisnuit (fara ceas, apoi
		   pornirea potrivita) sesiunea se opreste, ca procesorul sa nu decodeze degeaba */
		const uint64_t de_la = acumMs() - s->pornit_ms;
		if (s->sincron.stare.load() != SincronTv::FARA_CEAS &&
			de_la > (uint64_t)(SincronTv::FARA_CEAS_MS + SincronTv::NEPOTRIVIT_MS))
		{
			eDebug("[HdsEgalizator] TV: ceasul imaginii nu s-a linistit in %llu ms; sunetul ramane pe placa",
				(unsigned long long)de_la);
			s->sincron.stare = SincronTv::NEPOTRIVIT;
			return false;
		}
		return true;
	}
	void *pcm = 0;
	int r = alsa.open(&pcm, s->placa_amanata.c_str(), Alsa::REDARE, Alsa::NEBLOCANT);
	if (r >= 0)
	{
		/* Deschiderea amanata TV are aceeasi limita ca drumul direct: writei nu poate astepta driverul. */
		r = alsa.nonblock(pcm, 1);
		if (r >= 0)
			r = alsa.set_params(pcm, Alsa::S16_LE, Alsa::RW_INTRETESUT, CANALE, RATA, 1, LATENTA_ALSA_US);
		if (r < 0)
			alsa.close(pcm);
	}
	if (r < 0)
	{
		eDebug("[HdsEgalizator] placa ALSA %s alaturi de placa: %s (fara loc pentru a doua pista; sunetul ramane pe placa)",
			s->placa_amanata.c_str(), alsa.strerror(r));
		s->alsa_refuzat = true;
		return false;
	}
	{
		std::lock_guard<std::mutex> l(m_lacat);
		s->pcm = pcm;
	}
	s->sincron.faraPornire = false;
	s->alsa_amanat = false;
	eDebug("[HdsEgalizator] TV: placa ALSA %s deschisa alaturi de placa dupa %llu ms", s->placa_amanata.c_str(),
		(unsigned long long)(acumMs() - s->pornit_ms));
	return true;
}

/* TV, firul placii: -> cate cadre de tacere incep perioada; hotararea o ia SincronTv (hdsegalizator_dsp.h, probata pe
   PC): nimic nu iese pana la decizia pe primul esantion, corectiile mari se fac dupa ce perioada coboara, iar fara pornire
   potrivita in SincronTv::NEPOTRIVIT_MS sau cu prea multe corectii la rand starea devine NEPOTRIVIT (verifica() trece
   sunetul pe placa, in liniste). Aici numai ceasul imaginii, intarzierea ALSA si jurnalul. */
int eHdsEgalizatorMotor::sincronTv(Sesiune *s)
{
	uint64_t acum = acumMs();
	uint64_t pts_v = 0;
	int unitate = 0;
	bool ok_v = imagineLa(acum, pts_v, unitate);
	double alsa_s = -1.0;
	long fr = 0;
	if (ok_v && alsa.delay && s->pcm && alsa.delay(s->pcm, &fr) == 0 && fr >= 0)
		alsa_s = (double)fr / RATA;
	SincronTv::Eveniment ev = SincronTv::NIMIC;
	int tacere = s->sincron.pas(acum, ok_v, pts_v, alsa_s, m_potrivire_tv_ms.load() / 1000.0, s->potrivire, s->marcaje,
		s->coboara, ev);
	if (ev == SincronTv::PORNIT && s->umbra)
		s->preluare_la = Preluare::clipaMesajului(acum, s->sincron.pana_auzit_s);
	if (ev == SincronTv::PORNIT)
		eDebug("[HdsEgalizator] TV: sunetul porneste potrivit cu imaginea (abatere %.0f ms, ceasul imaginii %s, dupa %llu ms)",
			s->sincron.eroare_ms.load(), m_ceas_placa ? "din sincronul placii" : (unitate == 1 ? "de la decodor, in ms" :
			"de la decodor, la 90 kHz"), (unsigned long long)(acum - s->pornit_ms));
	else if (ev == SincronTv::NEPOTRIVIT_LA_PORNIRE)
		eDebug("[HdsEgalizator] TV: sunetul nu s-a putut porni potrivit in %d ms (abatere %.0f ms, drumul ALSA si placa %.0f ms, "
			"tamponul %.0f ms)", SincronTv::NEPOTRIVIT_MS, s->sincron.eroare_ms.load(), s->sincron.intarziere_ms.load(),
			s->potrivire.umplere() * 1000.0 / RATA);
	else if (ev == SincronTv::PREA_MULTE_CORECTII)
		eDebug("[HdsEgalizator] TV: %d corectii mari in %d ms (abatere %.0f ms): ceasul imaginii nu se potriveste",
			SincronTv::CORECTII_MAX, SincronTv::CORECTII_FEREASTRA_MS, s->sincron.eroare_ms.load());
	return tacere;
}

/* firul cititor, TV pe HiSilicon: VidLocalTime din sincronul placii (ms) -> ceasul imaginii */
void eHdsEgalizatorMotor::citesteCeasPlaca()
{
	int fd = ::open(SYNC_PLACA, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return;
	char text[8192];
	size_t n = 0;
	const uint64_t t0 = acumMs();
	while (n < sizeof(text) - 1)
	{
		ssize_t r = ::read(fd, text + n, sizeof(text) - 1 - n);
		if (r <= 0)
			break;
		n += (size_t)r;
	}
	const uint64_t t1 = acumMs();
	::close(fd);
	text[n] = 0;
	const char *p = strstr(text, "VidLocalTime");
	if (!p)
		return;
	p += strlen("VidLocalTime");
	while (*p == ' ' || *p == '\t' || *p == ':')
		p++;
	long long v = strtoll(p, 0, 10);
	if (v <= 0)
		return;
	std::lock_guard<std::mutex> l(m_lacat_ceas);
	m_ceas_imagine.citire(v, (int64_t)((t0 + t1) / 2), 1);
}

void eHdsEgalizatorMotor::prelucreaza(Sesiune *s, const float *date, int cadre, long long pts90)
{
	unsigned v;
	{
		std::lock_guard<std::mutex> l(m_lacat);
		v = m_versiune;
		if (v != s->versiune)
		{
			s->lant.seteaza(m_setari);
			s->versiune = v;
		}
	}
	/* Tampoane fixe: nici o mostra mare primita de la decodor nu mareste vectori pe firul audio. */
	const bool spectru = acumMs() - m_cerereSpectru.load() < 3000;
	for (int facut = 0; facut < cadre;)
	{
		int n = cadre - facut;
		if (n > BUCATA)
			n = BUCATA;
		memcpy(s->tmp, date + (size_t)facut * CANALE, (size_t)n * CANALE * sizeof(float));
		s->lant.prelucreaza(s->tmp, n);
		if (spectru)
			s->spectru.adauga(s->tmp, n);
		/* alsa_amanat intai: firul placii scrie pcm inainte sa-l stinga */
		if (s->alsa_amanat.load() || s->pcm)
		{
			/* Fisier/flux: placa impune ritmul si decodarea asteapta locul liber. */
			if (!s->sursa.fisier.empty() || !s->sursa.flux.empty())
				while (!s->gata && !s->rampaJos && s->potrivire.umplere() > s->potrivire.tinta() + RATA / 50)
					usleep(5000);
			/* PTS-ul mostrei desemneaza primul cadru; impartirea nu adauga alte marcaje. */
			if (facut == 0 && s->sursa.tv && pts90 >= 0)
				s->marcaje.marcheaza(s->potrivire.scrise(), (uint64_t)pts90);
			s->potrivire.scrie(s->tmp, n);
		}
		else if (s->wav.deschis())
		{
			s->conv.converteste(s->tmp, s->tmp16, n * CANALE);
			s->wav.scrie(s->tmp16, n * CANALE);
		}
		facut += n;
	}
	s->cadre += cadre;
	s->pregain_db = s->lant.pregainDb();
	s->benzi_active = s->lant.benziActive();
	s->limitari = s->lant.limitari();
}

#if HAVE_GSTREAMER
GstFlowReturn eHdsEgalizatorMotor::laMostra(GstElement *sink, gpointer user)
{
	Sesiune *s = (Sesiune *)user;
	GstSample *m = 0;
	g_signal_emit_by_name(sink, "pull-sample", &m);
	if (!m)
		return GST_FLOW_EOS;
	uint64_t ns0 = procesorFirNs();
	GstBuffer *b = gst_sample_get_buffer(m);
	GstMapInfo h;
	if (b && gst_buffer_map(b, &h, GST_MAP_READ))
	{
		int cadre = (int)(h.size / (sizeof(float) * CANALE));
		long long pts90 = -1;
		if (s->sursa.tv && s->pts_baza_ok && GST_BUFFER_PTS_IS_VALID(b))
			pts90 = (long long)((s->pts_baza + (uint64_t)GST_BUFFER_PTS(b) * 9u / 100000u) & MASCA_PTS);
		if (cadre > 0 && !s->gata)
			s->motor->prelucreaza(s, (const float *)h.data, cadre, pts90);
		gst_buffer_unmap(b, &h);
	}
	gst_sample_unref(m);
	/* timpul firului de decodare: de la mostra de dinainte (decodarea ei) pana la sfarsitul prelucrarii acesteia */
	uint64_t ns1 = procesorFirNs();
	if (s->ultim_ns_dec && ns1 > s->ultim_ns_dec)
		s->ns_dec += ns1 - s->ultim_ns_dec;
	else
		s->ns_dec += ns1 - ns0;
	s->ultim_ns_dec = ns1;
	return GST_FLOW_OK;
}

GstFlowReturn eHdsEgalizatorMotor::laMostraFlux(GstElement *sink, gpointer user)
{
	GstSample *m = 0;
	g_signal_emit_by_name(sink, "pull-sample", &m);
	if (!m)
		return GST_FLOW_EOS;
	GstBuffer *b = gst_sample_get_buffer(m);
	GstMapInfo h;
	if (b && gst_buffer_map(b, &h, GST_MAP_READ))
	{
		int cadre = (int)(h.size / (sizeof(float) * CANALE));
		if (cadre > 0)
			((eHdsEgalizatorMotor *)user)->mostreFlux((const float *)h.data, cadre);
		gst_buffer_unmap(b, &h);
	}
	gst_sample_unref(m);
	return GST_FLOW_OK;
}

void eHdsEgalizatorMotor::infoDecodor(Sesiune *s)
{
	if (s->info_decodor || !s->decodor || s->cadre.load() == 0)
		return;
	GstPad *pad = gst_element_get_static_pad(s->decodor, "src");
	if (!pad)
		return;
	GstCaps *c = gst_pad_get_current_caps(pad);
	if (c)
	{
		const GstStructure *st = gst_caps_get_structure(c, 0);
		int rata = 0, canale = 0;
		if (st && gst_structure_get_int(st, "rate", &rata) && gst_structure_get_int(st, "channels", &canale))
		{
			std::lock_guard<std::mutex> l(m_lacat);
			s->esantionare = rata;
			s->canale = canale;
			s->info_decodor = true;
		}
		gst_caps_unref(c);
	}
	gst_object_unref(pad);
}
#endif

/* firul GStreamer al serviciului. Fara sesiune (s-a inchis, iar serviciul inca n-a schimbat sink-ul) mostrele se pierd. */
void eHdsEgalizatorMotor::mostreFlux(const float *date, int cadre)
{
	std::lock_guard<std::mutex> l(m_lacat_flux);
	Sesiune *s = m_sesiune_flux;
	if (!s || s->gata)
		return;
	uint64_t ns0 = procesorFirNs();
	s->ultima_data_ms = acumMs();
	prelucreaza(s, date, cadre, -1);
	uint64_t ns1 = procesorFirNs();
	if (s->ultim_ns_dec && ns1 > s->ultim_ns_dec)
		s->ns_dec += ns1 - s->ultim_ns_dec;
	else
		s->ns_dec += ns1 - ns0;
	s->ultim_ns_dec = ns1;
}

/* ------------------------------------------------------------------------ verificarile firului de control */

void eHdsEgalizatorMotor::verifica()
{
	Sesiune *s = m_sesiune;
	if (!s)
		return;
	uint64_t acum = acumMs();
#if HAVE_GSTREAMER
	/* un post de pe internet n-are pipeline aici: erorile lui sunt ale serviciului */
	GstBus *bus = s->pipe ? gst_element_get_bus(s->pipe) : 0;
	GstMessage *m;
	while (bus && (m = gst_bus_pop_filtered(bus, (GstMessageType)(GST_MESSAGE_ERROR | GST_MESSAGE_EOS))))
	{
		if (GST_MESSAGE_TYPE(m) == GST_MESSAGE_ERROR)
		{
			GError *err = 0;
			gchar *dbg = 0;
			gst_message_parse_error(m, &err, &dbg);
			eDebug("[HdsEgalizator] eroare GStreamer: %s (%s)", err ? err->message : "?", dbg ? dbg : "");
			if (err)
				g_error_free(err);
			g_free(dbg);
			gst_message_unref(m);
			gst_object_unref(bus);
			esec(s->cerut, "eroare-decodare");
			return;
		}
		gst_message_unref(m);
		s->eos = true;
	}
	if (bus)
		gst_object_unref(bus);
	infoDecodor(s);
#endif
	if (s->eos && !s->sursa.fisier.empty())
	{
		inchideSesiunea();
		{
			std::lock_guard<std::mutex> l(m_lacat);
			m_stare = STARE_PROBA_GATA;
			m_motiv = "";
			m_sursa_dorita = Sursa();
		}
		trimite(MESAJ_PROBA_GATA);
		return;
	}
	if (s->alsa_refuzat.load())
	{
		esec(s->cerut, "alsa-refuzat");
		return;
	}
	if (s->caderi_alsa.load() >= CADERI_ALSA)
	{
		esec(s->cerut, "alsa-cazut");
		return;
	}
	if (s->latm_rau.load())
	{
		esec(s->cerut, "latm-nesuportat");
		return;
	}
	if (s->sursa.tv && s->sincron.stare.load() == SincronTv::FARA_CEAS)
	{
		esec(s->cerut, "tv-fara-ceas");
		return;
	}
	if (s->sursa.tv && s->sincron.stare.load() == SincronTv::NEPOTRIVIT)
	{
		esec(s->cerut, "tv-nepotrivit");
		return;
	}
	uint64_t ultima = s->ultima_data_ms.load();
	Stare st;
	{
		std::lock_guard<std::mutex> l(m_lacat);
		st = m_stare;
	}
	if (ultima == 0)
	{
		/* un post de pe internet se poate conecta mai greu; daca nu raspunde, spune serviciul */
		if (s->sursa.flux.empty() && acum - s->pornit_ms > (uint64_t)PRIMA_DATA_MS)
		{
			esec(s->cerut, "fara-date-la-pornire");
			return;
		}
	}
	else if (acum - ultima > (uint64_t)FARA_DATE_MS)
	{
		if (st != STARE_FARA_DATE)
		{
			seteazaStarea(STARE_FARA_DATE, "");
			trimite(MESAJ_FARA_DATE);
		}
	}
	else if (st != STARE_MERGE && s->cadre.load() > 0)
	{
		seteazaStarea(STARE_MERGE, "");
		trimite(MESAJ_MERGE);
	}
	volum();
	procesor();
}

void eHdsEgalizatorMotor::volum()
{
	if (!m_volumctl || !m_sesiune || !m_sesiune->sursa.fisier.empty())
		return;
	int v = m_volumctl->getVolume();
	bool mut = m_volumctl->isMuted();
	if (v == m_ultim_volum && mut == m_ultim_mut)
		return;
	int mod;
	{
		std::lock_guard<std::mutex> l(m_lacat);
		mod = m_volum_mod;
	}
	bool aici = mod == 1;
	if (mod == 0)
	{
		aici = m_volum_aici;
		if (v < 100)
		{
			/* iesirile placii cu Vol(100) cand volumul enigma2 e sub 100: volumul e pe pista placii, deci se pune aici */
			FILE *f = fopen("/proc/msp/sound0", "r");
			if (!f)
				aici = true;
			else
			{
				char rand[512];
				int iesiri = 0, pline = 0;
				while (fgets(rand, sizeof(rand), f))
				{
					if (strncmp(rand, "DAC0:", 5) && strncmp(rand, "SPDIF0:", 7) && strncmp(rand, "HDMI0:", 6))
						continue;
					const char *p = strstr(rand, " Vol(");
					if (!p)
						continue;
					iesiri++;
					if (atoi(p + 5) >= 100)
						pline++;
				}
				fclose(f);
				if (iesiri)
					aici = pline == iesiri;
			}
		}
		m_volum_aici = aici;
	}
	double factor = 1.0;
	if (aici)
		factor = v <= 0 ? 0.0 : dbLaLiniar(-(double)(63 - v * 63 / 100));
	{
		std::lock_guard<std::mutex> l(m_lacat);
		m_setari.volum = factor;
		m_setari.mut = mut;
		m_versiune++;
	}
	m_ultim_volum = v;
	m_ultim_mut = mut;
}

void eHdsEgalizatorMotor::procesor()
{
	Sesiune *s = m_sesiune;
	uint64_t acum = acumMs();
	uint64_t dt = acum - m_ultim_masura;
	if (dt < 1000)
		return;
	uint64_t fire[3] = { s->ns_cit.load(), s->ns_dec.load(), s->ns_ies.load() };
	double p[3];
	for (int i = 0; i < 3; i++)
	{
		p[i] = m_ultime_fir[i] ? (double)(fire[i] - m_ultime_fir[i]) / (dt * 1e6) * 100.0 : 0.0;
		m_ultime_fir[i] = fire[i];
	}
	/* debitul: din antet la MPEG; altfel octetii fata de sunetul decodat, pe ~10 s (nu depinde de viteza cu care vin
	   datele, deci merge si la proba din fisier) */
	uint64_t octeti = s->octeti_es.load(), cadre = s->cadre.load();
	double k = exp(-(double)dt / 10000.0);
	m_suma_octeti = m_suma_octeti * k + (double)(octeti - m_ultim_octeti);
	m_suma_cadre = m_suma_cadre * k + (double)(cadre - m_ultim_cadre);
	m_ultim_octeti = octeti;
	m_ultim_cadre = cadre;
	m_ultim_masura = acum;
	int antet = s->debit_antet.load();
	int debit = antet > 0 ? antet :
		(m_suma_cadre > RATA / 2 ? (int)(m_suma_octeti * 8.0 * RATA / m_suma_cadre / 1000.0 + 0.5) : 0);
	std::lock_guard<std::mutex> l(m_lacat);
	/* medie pe ~4 s, ca cifra de pe ecran sa nu sara */
	m_procent_cit += (p[0] - m_procent_cit) * 0.3;
	m_procent_dec += (p[1] - m_procent_dec) * 0.3;
	m_procent_ies += (p[2] - m_procent_ies) * 0.3;
	m_procent = m_procent_cit + m_procent_dec + m_procent_ies;
	m_debit = debit;
	m_debit_aprox = antet <= 0;
}

namespace
{
	void puneText(PyObject *d, const char *k, const std::string &v)
	{
		PyObject *o = PyUnicode_FromString(v.c_str());
		PyDict_SetItemString(d, k, o);
		Py_DECREF(o);
	}

	void puneInt(PyObject *d, const char *k, long v)
	{
		PyObject *o = PyLong_FromLong(v);
		PyDict_SetItemString(d, k, o);
		Py_DECREF(o);
	}

	void puneReal(PyObject *d, const char *k, double v)
	{
		PyObject *o = PyFloat_FromDouble(v);
		PyDict_SetItemString(d, k, o);
		Py_DECREF(o);
	}
}

PyObject *eHdsEgalizatorMotor::stare(const std::string &post)
{
	m_cerereSpectru = acumMs();
	PyObject *d = PyDict_New();
	std::lock_guard<std::mutex> l(m_lacat);
	Sesiune *s = m_sesiune;
	puneText(d, "stare", NUME_STARE[m_stare]);
	puneText(d, "motiv", m_motiv);
	/* o proba din fisier nu tine de postul de acum */
	puneText(d, "post", (s && !s->sursa.fisier.empty()) ? std::string("proba") : post);
	puneInt(d, "volum_aici", m_volum_aici ? 1 : 0);
	puneText(d, "placa", m_placa);
	puneText(d, "ceas_tv", m_ceas_tv);
	puneInt(d, "tv", m_tv.load() ? 1 : 0);
	puneInt(d, "tv_de_proba", tvDeProba() ? 1 : 0);
	puneInt(d, "tv_oprit_pornire", tvOpritLaPornire() ? 1 : 0);
	puneInt(d, "potrivire_tv_ms", m_potrivire_tv_ms.load());
	puneText(d, "ceas_imagine_sursa", m_ceas_placa ? "placa" : "decodor");
	if (s && s->sursa.tv)
	{
		uint64_t p = 0;
		int unitate = 0;
		const uint64_t acum = acumMs();
		const bool are = imagineLa(acum, p, unitate);
		if (are && m_ceas_placa)
		{
			/* cu cat e ceasul din VIDEO_GET_PTS inaintea imaginii aratate (sincronul placii): dovada pe receptor */
			uint64_t p_dec = 0;
			bool are_dec;
			{
				std::lock_guard<std::mutex> c(m_lacat_ceas);
				are_dec = m_ceas_decodor.la((int64_t)acum, p_dec);
			}
			if (are_dec)
				puneReal(d, "ceas_decodor_fata_de_placa_ms", (double)diferentaPts(p_dec, p) / 90.0);
		}
		puneInt(d, "sesiune_tv", 1);
		/* 0: placa canta inca sunetul, pana se potriveste drumul din procesor; 1: sunetul trece prin egalizator */
		puneInt(d, "preluat", s->umbra.load() ? 0 : 1);
		puneReal(d, "sincron_tv_ms", s->sincron.eroare_ms.load());
		puneReal(d, "intarziere_tv_ms", s->sincron.intarziere_ms.load());
		puneInt(d, "ceas_imagine", unitate);
		puneInt(d, "taceri_tv", (long)s->sincron.taceri.load());
		puneInt(d, "aruncari_tv", (long)s->sincron.aruncari.load());
	}
	if (s)
	{
		puneText(d, "codec", s->codec);
		puneText(d, "decodor", s->decodor_nume);
		puneInt(d, "pid", s->sursa.pid);
		puneInt(d, "demux", s->sursa.demux);
		puneInt(d, "esantionare", s->esantionare);
		puneInt(d, "canale", s->canale);
		puneInt(d, "debit", m_debit);
		puneInt(d, "debit_aprox", m_debit_aprox ? 1 : 0);
		puneInt(d, "latm_prin_adts", s->reimpacheteaza ? 1 : 0);
		puneReal(d, "procesor", m_procent);
		PyObject *f = PyDict_New();
		puneReal(f, "citire", m_procent_cit);
		puneReal(f, "decodare", m_procent_dec);
		puneReal(f, "iesire", m_procent_ies);
		PyDict_SetItemString(d, "procesor_fire", f);
		Py_DECREF(f);
		puneReal(d, "tampon_ms", s->pcm ? s->potrivire.umplere() * 1000.0 / RATA : 0.0);
		puneInt(d, "goluri", s->potrivire.goluri());
		puneInt(d, "aruncate", s->potrivire.aruncate());
		puneReal(d, "abatere_ppm", s->abatere_ppm.load());
		puneReal(d, "castig_inainte_db", s->pregain_db.load());
		puneInt(d, "benzi_active", s->benzi_active.load());
		puneInt(d, "limitari", (long)s->limitari.load());
		puneText(d, "iesire", (s->pcm || s->alsa_amanat.load()) ? "alsa:" + m_placa : "wav:" + s->sursa.wav);
		puneText(d, "fisier", s->sursa.fisier);
		puneReal(d, "secunde", (acumMs() - s->pornit_ms) / 1000.0);
		puneInt(d, "cadre", (long)s->cadre.load());
		double niv[BENZI];
		s->spectru.citeste(niv, 0);
		PyObject *sp = PyList_New(BENZI);
		for (int i = 0; i < BENZI; i++)
			PyList_SET_ITEM(sp, i, PyFloat_FromDouble(niv[i]));
		PyDict_SetItemString(d, "spectru", sp);
		Py_DECREF(sp);
	}
	return d;
}

/* ======================================================================== fata catre Python si servicedvb */

eHdsEgalizator *eHdsEgalizator::instance = 0;

namespace
{
	/* setarile de pe firul enigma2 si ce s-a hotarat pentru postul de acum */
	struct FataStare
	{
		bool pornit;
		bool pauza;            /* serviciul principal e pe pauza (fara timeshift, decodorul placii oprit pe loc) */
		const void *ceas_probat; /* serviciul pentru care proba ceasului STC e facuta */
		std::string post;      /* da, oprit, pauza, tv, inregistrare, format, fara-gstreamer, fara-decodor-mpeg/aac, ... */
		bool dolby;            /* AC-3 / E-AC-3 se pot decoda aici: comutatorul AC3 nu e pe trecere (setDolbyDecodat) */
		std::string motiv;     /* un post de pe internet fara decodor: motivul de spus la „esuat” */
		std::string motiv_esuat; /* decodorul a cazut pe flux: motivul, pana cand postul porneste din nou */
		FataStare(): pornit(false), pauza(false), ceas_probat(0), post("nimic"), dolby(false) {}
	};
	FataStare fata;
}

eHdsEgalizator::eHdsEgalizator(): m_motor(new eHdsEgalizatorMotor()), m_proprietar(0)
{
	instance = this;
	m_motor->pompa = new eFixedMessagePump<int>(eApp, 1);
	CONNECT(m_motor->pompa->recv_msg, eHdsEgalizator::mesaj);
	m_motor->setVolumControl(eDVBVolumecontrol::getInstance());
}

eHdsEgalizator::~eHdsEgalizator()
{
	instance = 0;
}

eHdsEgalizator *eHdsEgalizator::getInstance()
{
	if (!instance)
		new eHdsEgalizator();
	return instance;
}

bool eHdsEgalizator::asteaptaEliberareaFluxului()
{
	return instance && instance->m_motor->asteaptaFluxul();
}

void eHdsEgalizator::setPornit(int pornit)
{
	bool p = pornit != 0;
	if (p == fata.pornit)
		return;
	fata.pornit = p;
	m_motor->uitaEsuata();
	reaplica();
}

void eHdsEgalizator::setBanda(int banda, double db)
{
	if (banda >= 0 && banda < BENZI)
		m_motor->setBanda(banda, db);
}

void eHdsEgalizator::setNoapte(int noapte)
{
	m_motor->setNoapte(noapte != 0);
}

void eHdsEgalizator::setEfect(int efect)
{
	m_motor->setEfect(efect);
}

void eHdsEgalizator::setNivel(double db)
{
	m_motor->setNivel(db);
}

void eHdsEgalizator::setVolumAici(int mod)
{
	m_motor->setVolumMod(mod < 0 || mod > 2 ? 0 : mod);
}

void eHdsEgalizator::setPlacaAlsa(const char *nume)
{
	m_motor->setPlaca(nume ? nume : "");
}

void eHdsEgalizator::setTv(int da)
{
	bool d = da != 0;
	if (d == m_motor->tv())
		return;
	m_motor->setTv(d);
	m_motor->uitaEsuata();
	reaplica();
}

void eHdsEgalizator::setDolbyDecodat(int da)
{
	bool d = da != 0;
	if (d == fata.dolby)
		return;
	fata.dolby = d;
	m_motor->uitaEsuata();
	reaplica();
}

void eHdsEgalizator::setPotrivireTv(int ms)
{
	m_motor->setPotrivireTv(ms);
}

void eHdsEgalizator::ceasImagine(long long pts)
{
	m_motor->ceasImagine(pts);
}

void eHdsEgalizator::reaplica()
{
	if (!m_reaplica.empty())
		m_reaplica();
	else if (!fata.pornit && m_motor->activ() && !m_motor->proba())
		m_motor->opreste();
}

PyObject *eHdsEgalizator::stare()
{
	PyObject *d = m_motor->stare(fata.post);
	puneInt(d, "pornit", fata.pornit ? 1 : 0);
	/* numai pentru probe: 1 cat bariera radio -> TV tine decodorul amanat din cauza sesiunii de flux */
	puneInt(d, "flux_ocupat", m_motor->asteaptaFluxul() ? 1 : 0);
	if (!fata.motiv.empty())
		puneText(d, "motiv", fata.motiv);
	return d;
}

PyObject *eHdsEgalizator::decodoare()
{
	const Decodoare &dec = ::decodoare();
	PyObject *d = PyDict_New();
	puneInt(d, "gstreamer", dec.gst ? 1 : 0);
	const std::string *n[5] = { &dec.mpeg, &dec.adts, &dec.latm, &dec.ac3, &dec.eac3 };
	const char *k[5] = { "mpeg", "aac_adts", "aac_latm", "ac3", "eac3" };
	for (int i = 0; i < 5; i++)
	{
		if (n[i]->empty())
			PyDict_SetItemString(d, k[i], Py_None);
		else
			puneText(d, k[i], *n[i]);
	}
	puneInt(d, "alsa", alsa.incarca() ? 1 : 0);
	puneInt(d, "latm_prin_adts", dec.adts.empty() ? 0 : 1);
	return d;
}

int eHdsEgalizator::pornesteDinFisier(const char *cale, int pid, const char *iesire)
{
	if (!cale || !*cale || !iesire || !*iesire)
		return -1;
	Sursa s;
	s.fisier = cale;
	s.wav = iesire;
	s.pid = pid;
	m_motor->noteazaDorita(s);
	m_motor->porneste(s);
	return 0;
}

void eHdsEgalizator::opresteFisier()
{
	if (m_motor->proba())
	{
		m_motor->noteazaDorita(Sursa());
		m_motor->opreste();
	}
}

void eHdsEgalizator::setIesireFlux(const char *cale)
{
	m_motor->setIesireFlux(cale ? cale : "");
}

void eHdsEgalizator::setFluxAudio0(int da)
{
	m_motor->setFluxAudio0(da != 0);
}

bool eHdsEgalizator::preiaFlux(const void *proprietar, const std::string &adresa, const sigc::slot<void()> &reaplica,
	unsigned long long *pregatire)
{
	if (pregatire) *pregatire = 0;
	m_proprietar = proprietar;
	m_reaplica = reaplica;
	fata.motiv.clear();
	Sursa s;
	s.flux = adresa;
	s.wav = m_motor->iesireFlux();
	std::string motiv, fara_decodor;
	if (!fata.pornit)
		motiv = "oprit";
	else if (s.wav.empty() && m_motor->pcmMesonRezervat())
		motiv = "meson-daemon";
	else if (s.wav.empty() && m_motor->procesorNeprobat())
		motiv = "placa-neprobata";   /* the stream keeps the sink of the player (board decoder): procesorNeprobat */
	else if (!::decodoare().gst)
		motiv = "fara-gstreamer";
	else if (s.wav.empty() && !alsa.incarca())
		motiv = "fara-alsa";
	else if (!(fara_decodor = m_motor->motivFlux(adresa)).empty())
	{
		motiv = fara_decodor == "fara-decodor-aac" ? fara_decodor : std::string("esuat");
		fata.motiv = fara_decodor;
	}
	else if (m_motor->esuata(s))
	{
		motiv = "esuat";
		fata.motiv = fata.motiv_esuat;
	}
	if (!motiv.empty())
	{
		fata.post = motiv;
		if (m_motor->activ() && !m_motor->proba())
		{
			m_motor->noteazaDorita(Sursa());
			m_motor->opreste();
		}
		return false;
	}
	fata.post = "da";
	if (pregatire)
	{
		*pregatire = m_motor->pregatesteFlux(s);
		return true;
	}
	if (m_motor->mergeCu(s))
		return true;
	m_motor->noteazaDorita(s);
	m_motor->porneste(s);
	return true;
}

void eHdsEgalizator::fluxPregatit(unsigned long long pregatire)
{
	m_motor->fluxPregatit(pregatire);
}

GstElement *eHdsEgalizator::sinkFlux()
{
#if HAVE_GSTREAMER
	char text[512];
	snprintf(text, sizeof(text), "audioconvert ! audioresample ! audio/x-raw,format=F32LE,rate=%d,channels=%d,layout=interleaved ! "
		"appsink name=iesire emit-signals=true sync=false max-buffers=16 drop=false", RATA, CANALE);
	GError *err = 0;
	GstElement *bin = gst_parse_bin_from_description(text, TRUE, &err);
	if (!bin || err)
	{
		eDebug("[HdsEgalizator] sink-ul fluxului nu se face: %s", err ? err->message : "?");
		if (err)
			g_error_free(err);
		if (bin)
			gst_object_unref(bin);
		return 0;
	}
	GstElement *iesire = gst_bin_get_by_name(GST_BIN(bin), "iesire");
	if (!iesire)
	{
		gst_object_unref(bin);
		return 0;
	}
	g_signal_connect(iesire, "new-sample", G_CALLBACK(&eHdsEgalizatorMotor::laMostraFlux), m_motor);
	gst_object_unref(iesire);
	gst_object_set_name(GST_OBJECT(bin), "hdsegal");
	return bin;
#else
	return 0;
#endif
}

void eHdsEgalizator::fluxFaraDecodor(const std::string &adresa, bool aac)
{
	eDebug("[HdsEgalizator] fluxul online nu are decodor in procesor (%s): sunetul trece pe placa", aac ? "AAC" : "alt format");
	m_motor->retineFlux(adresa, aac ? "fara-decodor-aac" : "format-necunoscut");
}

void eHdsEgalizator::fluxEroareDecodare(const std::string &adresa)
{
	eDebug("[HdsEgalizator] decodorul a cazut pe fluxul online: sunetul trece pe placa");
	Sursa s;
	s.flux = adresa;
	m_motor->noteazaEsuata(s);
	fata.motiv_esuat = "eroare-decodare";
}

void eHdsEgalizator::fluxInfo(const std::string &codec, int kbit)
{
	m_motor->infoFlux(codec, kbit);
}

bool eHdsEgalizator::preiaSunetul(const void *proprietar, int demux, int pid, int fel, bool radio,
	const sigc::slot<void()> &reaplica)
{
	m_proprietar = proprietar;
	m_reaplica = reaplica;
	fata.motiv.clear();
	std::string motiv;
	if (!fata.pornit)
		motiv = "oprit";
	else if (fata.pauza)
		motiv = "pauza";
	else if (pid < 0)
		motiv = "fara-sunet";
	else if (demux < 0)
		motiv = "inregistrare";
	else if (m_motor->pcmMesonRezervat())
		motiv = "meson-daemon";
	else if (radio && m_motor->procesorNeprobat())
		motiv = "placa-neprobata";   /* radio (and TV without picture) stays on the board: procesorNeprobat */
	else if (!radio && !m_motor->tv())
		motiv = "tv";
	else if (!radio && m_motor->tvOpritLaPornire())
		motiv = "tv-oprit-pornire";
	else if (fel != felMpeg && fel != felAacAdts && fel != felAacLatm && !esteDolby(fel))
		motiv = "format";
	else if (!radio && fel != felMpeg && m_motor->tvDeProba())
		motiv = "format";          /* fara ceasul placii (Broadcom, H8) TV ramane numai MPEG: o proba cazuta acolo ar opri si MPEG-ul */
	else if (!radio && fel == felAacLatm && ::decodoare().latm.empty())
		motiv = "format";          /* TV cu LATM: numai cu decodorul LATM (PTS-ul pe cadre il tine aacparse) */
	else if (esteDolby(fel) && !fata.dolby)
		motiv = "format";          /* AC-3 pe trecere spre amplificator (sau nespus de Python): ramane pe placa, neschimbat */
	else if (!::decodoare().gst)
		motiv = "fara-gstreamer";
	else if (esteDolby(fel) && ::decodoare().ac3.empty() && ::decodoare().eac3.empty())
		motiv = "format";          /* imagine fara decodoarele Dolby: textul de pana acum */
	else if (!esteDolby(fel) && decodorPentru(fel).empty())
		motiv = fel == felMpeg ? "fara-decodor-mpeg" : "fara-decodor-aac";
	else if (!alsa.incarca())
		motiv = "fara-alsa";
	Sursa s;
	s.demux = demux;
	s.pid = pid;
	s.fel = fel;
	s.tv = !radio;
	if (motiv.empty() && m_motor->esuata(s))
		motiv = "esuat";
	if (motiv == "tv" && demux >= 0 && fata.ceas_probat != proprietar)
	{
		fata.ceas_probat = proprietar;
		m_motor->probeazaCeasul(demux);
	}
	if (!motiv.empty())
	{
		fata.post = motiv;
		if (m_motor->activ() && !m_motor->proba())
		{
			m_motor->noteazaDorita(Sursa());
			m_motor->opreste();
		}
		return false;
	}
	fata.post = "da";
	/* canal TV: placa canta sunetul din primul cadru, ca fara egalizator, pana preia drumul din procesor (MESAJ_PRELUARE,
	   Preluare in hdsegalizator_dsp.h); pana atunci raspunsul e false, iar decodorul placii pastreaza PID-ul */
	if (m_motor->mergeCu(s))
		return !s.tv || m_motor->preluata();
	if (s.tv)
		m_motor->reseteazaCeasImagine();    /* alt canal: ceasul imaginii se invata din nou */
	m_motor->noteazaDorita(s);
	m_motor->porneste(s);
	return !s.tv;
}

bool eHdsEgalizator::vreaCeasImagine(const void *proprietar)
{
	return proprietar && proprietar == m_proprietar && m_motor->tvDorit();
}

void eHdsEgalizator::serviciuOprit(const void *proprietar)
{
	if (proprietar != m_proprietar)
		return;
	m_proprietar = 0;
	m_reaplica = sigc::slot<void()>();
	m_motor->uitaEsuata();
	fata.motiv.clear();
	fata.motiv_esuat.clear();
	fata.post = "nimic";
	fata.pauza = false;
	fata.ceas_probat = 0;
	if (m_motor->activ() && !m_motor->proba())
	{
		m_motor->noteazaDorita(Sursa());
		m_motor->opreste();
	}
}

void eHdsEgalizator::pauza(const void *proprietar, bool pauza)
{
	if (proprietar != m_proprietar || pauza == fata.pauza)
		return;
	fata.pauza = pauza;
	if (pauza)
	{
		/* sunetul din procesor se opreste odata cu decodorul placii; la pornire, pista se alege din nou */
		fata.post = "pauza";
		if (m_motor->activ() && !m_motor->proba())
		{
			m_motor->noteazaDorita(Sursa());
			m_motor->opreste();
		}
	}
	else if (!m_reaplica.empty())
		m_reaplica();
}

void eHdsEgalizator::mesaj(const int &cod)
{
	if (cod == MESAJ_INAPOI_PE_PLACA)
	{
		fata.post = "esuat";
		if (!m_reaplica.empty())
			m_reaplica();
	}
	else if (cod == MESAJ_PRELUARE)
	{
		/* pista aleasa din nou: preiaSunetul raspunde acum true, decodorul placii primeste PID-ul -1; un mesaj ramas de la
		   canalul de dinainte (alta alegere intre timp) nu mai schimba nimic */
		if (m_motor->preluata() && !m_reaplica.empty())
			m_reaplica();
	}
	/*emit*/ schimbare(cod);
}
