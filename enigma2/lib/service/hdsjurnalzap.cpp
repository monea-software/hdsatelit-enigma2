/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsjurnalzap.cpp: channel change log (see hdsjurnalzap.h). Written from scratch. On the main thread; disk writing is
 * done by the thread in lib/base/hdsjurnal.cpp. Channel data (name, transponder) is looked up in the channel list only
 * when a failure is written.
 */

#include <lib/service/hdsjurnalzap.h>
#include <lib/service/hdsreleut2.h>

#include <lib/base/hdsjurnal.h>
#include <lib/dvb/db.h>
#include <lib/dvb/dvb.h>
#include <lib/dvb/hdsjurnaltuner.h>
#include <lib/dvb/sec.h>
#include <libsig_comp.h>

#if HAVE_HISILICON
#include <atomic>
#include <pthread.h>
#endif
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

namespace hdsjzap
{

static const char *const COMPONENTA = "zap";

static const char *codecVideo(int t)
{
	switch (t)
	{
	case 0: return "MPEG2";
	case 1: return "H264";
	case 3: return "VC1";
	case 4: return "MPEG4";
	case 5: return "VC1-SM";
	case 6: return "MPEG1";
	case 7: return "H265";
	case 16: return "AVS";
	default: return "?";
	}
}

static const char *codecSunet(int t)
{
	static const char *const T[] = { "MPEG", "AC3", "DTS", "AAC", "HE-AAC", "LPCM", "DTS-HD", "E-AC3" };
	return (t >= 0 && t < 8) ? T[t] : "?";
}

static char litera(int slot)
{
	return (slot >= 0 && slot < 26) ? (char)('A' + slot) : '?';
}

void Zap::Afisaj::inchide()
{
	if (fd >= 0)
	{
		::close(fd);
		fd = -1;
	}
}

void Zap::Afisaj::incepe(bool video)
{
	inchide();
	crestere = 0;
	if (!video)
		return;
	fd = ::open("/dev/kmsg", O_RDONLY | O_NONBLOCK | O_CLOEXEC);
	if (fd >= 0 && ::lseek(fd, 0, SEEK_END) < 0)
		inchide();
	if (fd >= 0)
		termen = hdsjurnal::monotonMs() + 2500;
}

static bool contorAfisaj(char *record, unsigned long long &value)
{
	// Kernel facility only. Ignore userspace messages and continuation metadata.
	if (record[0] < '0' || record[0] > '7' || record[1] != ',')
		return false;
	char *text = strchr(record, ';');
	if (!text)
		return false;
	text[strcspn(text, "\n")] = 0;
	static const char key[] = "numDisplayErrors";
	const char *p = strstr(text, key);
	if (!p || isalnum((unsigned char)p[-1]) || p[-1] == '_')
		return false;
	p += sizeof(key) - 1;
	size_t sep = strspn(p, " \t:=[(");
	p += sep;
	if (!sep || *p < '0' || *p > '9')
		return false;
	char *end;
	errno = 0;
	value = strtoull(p, &end, 10);
	return !errno && (!*end || strchr(" \t\r,;)]", *end));
}

void Zap::Afisaj::citeste()
{
	if (fd < 0)
		return;
	// Never scan the whole ring on the main thread. A reset or lost records
	// break the pair. Even a very high first value can belong to the previous zap.
	unsigned long long anterior = 0;
	bool baza = false;
	char buf[8192];
	for (int i = 0; i < 256; ++i)
	{
		ssize_t n = ::read(fd, buf, sizeof(buf) - 1);
		if (n < 0 && errno == EPIPE)
		{
			baza = false;
			continue;
		}
		if (n <= 0)
			break;
		buf[n] = 0;
		unsigned long long acum;
		if (!contorAfisaj(buf, acum))
			continue;
		if (baza && acum > anterior)
			crestere += acum - anterior;
		anterior = acum;
		baza = true;
	}
	inchide();
}

int Zap::s_fara_eveniment = 0;

Zap::Zap()
	: m_citeste_pts(0), m_ctx(0), m_activ(false), m_esec(false), m_avert(false), m_program_pmt(false), m_sunet_asteptat(false),
	m_t0(0), m_t_acordat(0), m_t_program(0), m_t_imagine(0),
	m_t_eveniment(0), m_pts(0), m_t_cadre(0), m_termen_pts(0), m_latime(-1), m_inaltime(-1), m_citiri(0), m_bune(0), m_pts_bun(false),
	m_ceas_pts(eTimer::create(eApp)),
	m_din_pts(false), m_t_miscare(0),
	m_slot(-1), m_vpid(-1), m_vtip(-1), m_apid(-1), m_atip(-1), m_criptat(-1), m_sid(0), m_releu(false),
	m_ceas(eTimer::create(eApp))
{
	CONNECT(m_ceas->timeout, Zap::faraImagine);
	CONNECT(m_ceas_pts->timeout, Zap::citestePts);
	memset(m_marcaje, 0, sizeof(m_marcaje));
	m_t_comanda = m_t_blocare = m_t_acordare_ceruta = 0;
	m_sec_ms = -1;
	m_descifrate0 = -1;
}

Zap::~Zap()
{
	inchideSonda();
}

void Zap::inchideSonda()
{
	if (m_kmsg >= 0)
	{
		::close(m_kmsg);
		m_kmsg = -1;
	}
}

void Zap::pregatesteVideo(bool bucla, bool nou, int vpid)
{
	if (!m_activ || m_t_imagine || (!nou && bucla == m_bucla && vpid == m_vpid))
		return;
	resetCadre();
	if (!bucla && !m_bucla)
		return;
	inchideSonda();
	m_bucla = bucla;
	m_ceas->stop();
	m_ceas_pts->stop();
	m_din_pts = false;
	pornesteCitiri(m_avert ? hdsjurnal::monotonMs() + FARA_IMAGINE_MS : m_t0 + FARA_IMAGINE_MS);
	if (!m_citeste_pts || vpid <= 0 || vpid >= 0x2000)
		return;

	/* On some drivers VIDEO_GET_PTS stays zero in the loop. Only for main zap,
	   own position after old decoder's last message, before VIDEO_PLAY. VMPEG
	   clock may advance even without frames. */
	if (bucla)
	{
		m_kmsg = ::open("/dev/kmsg", O_RDONLY | O_NONBLOCK | O_CLOEXEC);
		if (m_kmsg >= 0 && ::lseek(m_kmsg, 0, SEEK_END) < 0)
			inchideSonda();
	}
	m_din_pts = true;
	m_ceas_pts->start(PAS_PTS_MS, true);
}

bool Zap::primulPtsVideo()
{
	if (m_kmsg < 0)
		return false;
	/* One recording per read. We don't wait or endlessly track a noisy core. */
	char buf[8192];
	for (int i = 0; i < 64; ++i)
	{
		ssize_t n = ::read(m_kmsg, buf, sizeof(buf) - 1);
		if (n < 0 && (errno == EPIPE || errno == EINTR))
			continue;
		if (n <= 0)
		{
			if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK)
				inchideSonda();
			break;
		}
		buf[n] = 0;
		/* Only LOG_KERN (priority 0..7), first line, main decoder. */
		if (buf[0] < '0' || buf[0] > '7' || buf[1] != ',')
			continue;
		buf[strcspn(buf, "\r\n")] = 0;
		const char *text = strchr(buf, ';');
		if (!text)
			continue;
		++text;
		static const char semn[] = "VIDEO0: first pts";
		text += strspn(text, " \t");
		/* Some drivers place the module name in square brackets. */
		while (*text == '[')
		{
			const char *sfarsit = strchr(text, ']');
			if (!sfarsit)
				break;
			text = sfarsit + 1;
			text += strspn(text, " \t");
		}
		if (strncmp(text, semn, sizeof(semn) - 1))
			continue;
		const char *p = text + sizeof(semn) - 1;
		if (*p && !strchr(" \t:=", *p))
			continue;
		p += strspn(p, " \t:=");
		if (!*p || (*p >= '0' && *p <= '9'))
			return true;
	}
	return false;
}

void Zap::pornire(const eServiceReferenceDVB &ref, bool masurat)
{
	inchideSonda();
	m_bucla = false;
	m_ceas->stop();
	m_ceas_pts->stop();
	m_afisaj.incepe(false);
	m_activ = masurat;
	resetCadre();
	m_esec = m_avert = false;
	m_pts_neconfirmat = false;
	m_program_pmt = m_sunet_asteptat = false;
	m_t0 = hdsjurnal::monotonMs();
	m_t_acordat = m_t_program = m_t_imagine = 0;
	m_pts = m_t_cadre = m_termen_pts = 0;
	m_din_pts = false;
	memset(m_marcaje, 0, sizeof(m_marcaje));
	m_t_comanda = m_t_blocare = m_t_acordare_ceruta = 0;
	m_sec_ms = -1;
	m_slot = m_vpid = m_vtip = m_apid = m_atip = m_criptat = -1;
	m_descifrate0 = -1;
	m_sid = 0;
	/* local T2-MI relay: channel without tuner and without tuning it (row says "relay T2-MI") */
	m_releu = masurat && hdsEsteReleuT2(ref.path);
	if (masurat)
		m_ref = ref;
}

static long dupa(long long t0, long long t)
{
	return t ? (long)(t - t0) : -1;
}

void Zap::textCine(char *buf, size_t n) const
{
	if (m_releu)
		snprintf(buf, n, "releu T2-MI");
	else
		snprintf(buf, n, "%c", litera(m_slot));
}

void Zap::textAcordare(char *buf, size_t n) const
{
	/* at relay, the tuner is the relay's: neither eventTuned nor frontend timings belong to this channel */
	if (m_releu)
		buf[0] = 0;
	else
		snprintf(buf, n, "acordare %ld ms, ", dupa(m_t0, m_t_acordat));
}

void Zap::marcaj(int etapa, long long t)
{
	if (m_activ && (!t || t >= m_t0) && etapa >= 0 && etapa < NR_MARCAJE && !m_marcaje[etapa])
		m_marcaje[etapa] = t ? t : hdsjurnal::monotonMs();
}

void Zap::acordare(const eDVBFrontend::TimpiZap &t)
{
	/* A reused transponder keeps old tuning marks. */
	if (!m_activ || t.pornire_ms < m_t0 || t.comanda_ms < m_t0)
		return;
	m_t_comanda = t.comanda_ms;
	m_t_acordare_ceruta = t.pornire_ms;
	m_t_blocare = t.lock_ms;
	if (t.sec_start_ms >= m_t0 && t.sec_gata_ms >= t.sec_start_ms)
		m_sec_ms = (long)(t.sec_gata_ms - t.sec_start_ms);
}

void Zap::textMarcaje(char *buf, size_t n) const
{
	snprintf(buf, n, " | zap_t0 %lld ms | marcaje: pmt %ld ms, decodor %ld ms, ca_pmt %ld ms, "
		"comanda_tuner %ld ms, sec %ld ms, blocare %ld ms, pachet_video -1 ms, eveniment_video %ld ms, cadre %ld ms, "
		"acordare_ceruta %ld ms",
		m_t0, dupa(m_t0, m_marcaje[PMT_PRIMIT]), dupa(m_t0, m_marcaje[DECODOR_PREGATIT]),
		dupa(m_t0, m_marcaje[CA_PMT_TRIMIS]), dupa(m_t0, m_t_comanda), m_sec_ms,
		dupa(m_t0, m_t_blocare), dupa(m_t0, m_marcaje[EVENIMENT_VIDEO]), dupa(m_t0, m_t_cadre),
		dupa(m_t0, m_t_acordare_ceruta));
}

std::string Zap::numeCanal()
{
	std::string nume;
	ePtr<eDVBResourceManager> res;
	ePtr<iDVBChannelList> db;
	if (!eDVBResourceManager::getInstance(res) && !res->getChannelList(db) && db)
	{
		ePtr<eDVBService> s;
		if (!db->getService(m_ref, s) && s)
			nume = s->m_service_name;
	}
	for (size_t i = 0; i < nume.size(); ++i)
		if (nume[i] == '"')
			nume[i] = '\'';
	return nume;
}

void Zap::textCanalScurt(char *buf, size_t n)
{
	/* successful rows: only name and reference (a lookup in the channel list, like on failure) */
	snprintf(buf, n, " | canal: nume=\"%s\" ref=%s", numeCanal().c_str(), m_ref.toString().c_str());
}

void Zap::textCanal(char *buf, size_t n)
{
	size_t f = 0;
	buf[0] = 0;
	std::string ref = m_ref.toString();
	std::string nume = numeCanal();
	char tp[160] = "?";
	ePtr<eDVBResourceManager> res;
	ePtr<iDVBChannelList> db;
	if (!eDVBResourceManager::getInstance(res) && !res->getChannelList(db) && db)
	{
		eDVBChannelID chid;
		m_ref.getChannelID(chid);
		ePtr<iDVBFrontendParameters> fp;
		int tip = -1;
		/* at T2-MI relay, tp= comes from path (hdsReleuT2Tp, below), not from channel list */
		if (!m_releu && !db->getChannelFrontendData(chid, fp) && fp && !fp->getSystem(tip))
		{
			if (tip == iDVBFrontend::feSatellite)
			{
				eDVBFrontendParametersSatellite p;
				if (!fp->getDVBS(p))
					hdsjtuner::textSat(tp, sizeof(tp), p);
			}
			else if (tip == iDVBFrontend::feCable)
			{
				eDVBFrontendParametersCable p;
				if (!fp->getDVBC(p))
					hdsjtuner::textCablu(tp, sizeof(tp), p);
			}
			else if (tip == iDVBFrontend::feTerrestrial)
			{
				eDVBFrontendParametersTerrestrial p;
				if (!fp->getDVBT(p))
					hdsjtuner::textTerestru(tp, sizeof(tp), p);
			}
			else if (tip == iDVBFrontend::feATSC)
			{
				eDVBFrontendParametersATSC p;
				if (!fp->getATSC(p))
					hdsjtuner::textAtsc(tp, sizeof(tp), p);
			}
		}
	}
	/* MI7 (15.11.2026): relay stream has no transponder in list; row shows feed and PLP from path, not "tp=?" */
	if (m_releu)
	{
		std::string t2 = hdsReleuT2Tp(m_ref.path);
		if (!t2.empty())
			snprintf(tp, sizeof(tp), "%s", t2.c_str());
	}
	int sid = m_sid ? m_sid : m_ref.getServiceID().get();
	int r = snprintf(buf, n, "canal: nume=\"%s\" ref=%s tp=%s sid=0x%x", nume.c_str(), ref.c_str(), tp, sid);
	f = r > 0 ? (size_t)r : 0;
	if (f < n && m_vpid > 0)
		f += snprintf(buf + f, n - f, " vpid=0x%x %s", m_vpid, codecVideo(m_vtip));
	if (f < n && m_apid > 0)
		f += snprintf(buf + f, n - f, " apid=0x%x %s", m_apid, codecSunet(m_atip));
	if (f < n && m_criptat >= 0)
		snprintf(buf + f, n - f, " criptat=%s", m_criptat ? "da" : "nu");
}

void Zap::scrieEsec(const char *nivel, const char *motiv)
{
	m_afisaj.citeste();
	char detalii[560];
	if (!m_t_imagine && m_afisaj.crestere)
	{
		snprintf(detalii, sizeof(detalii), "%s (numDisplayErrors +%llu)", motiv, m_afisaj.crestere);
		motiv = detalii;
		nivel = hdsjurnal::AVERT;
	}
	char canal[600];
	char marcaje[340];
	textMarcaje(marcaje, sizeof(marcaje));
	textCanal(canal, sizeof(canal));
	char cine[16], acordare[40];
	textCine(cine, sizeof(cine));
	textAcordare(acordare, sizeof(acordare));
	long long acum = hdsjurnal::monotonMs();
	hdsjurnal::scrief(COMPONENTA, nivel, "zap", "%s %s dupa %ld ms (%sprogram %ld ms)%s | %s", cine,
		motiv, (long)(acum - m_t0), acordare, dupa(m_t0, m_t_program), marcaje, canal);
}

/* VSZ1412A (14.12.2026, Vu+ Solo2 0.8.0): at eventMisconfiguration (allocateChannel -7, errNoSourceFound) on a satellite
   channel whose position is not at any LNB in the kernel (sec.cpp, isOrbitalPositionConfigured): satellite is not set on
   any tuner or, with USALS motor, antenna location is not set or satellite is below horizon. It is tuner configuration,
   not an image error: row becomes INFO with the stated reason (on screen HdsEcranNegru already says it). The report collector
   (tools/jurnale_zilnice) takes only ERROR and WARN, so it no longer makes it a cause to fix. If no LNB has any satellite
   (tuner configuration is missing entirely, maybe deleted), the row remains ERROR, so it can be seen. */
static bool satelitNesetat(const eServiceReferenceDVB &ref, bool releu)
{
	if (releu || !ref.path.empty())
		return false;
	unsigned int orbital = ((unsigned int)ref.getDVBNamespace().get() >> 16) & 0xFFFF;
	if (orbital == 0xEEEE || orbital == 0xFFFF || orbital >= 3600)
		return false;
	eDVBSatelliteEquipmentControl *sec = eDVBSatelliteEquipmentControl::getInstance();
	return sec && sec->hdsVreunSatelitSetat() && !sec->isOrbitalPositionConfigured((int)orbital);
}

/* TUR1212I (daily logs 07.12, novaler4kpro, packets 19484/19733): eventMisconfiguration comes from allocateChannel,
   before any command to tuner (0-1 ms). Cause from allocation code (eDVBResourceManager), so the row is not
   blamed on antenna or signal when transponder is missing from list. */
static const char *motivAlocare(int cod)
{
	switch (cod)
	{
	case eDVBResourceManager::errNoSourceFound: return "configurare gresita a tunerului: niciun tuner nu e setat pentru satelitul sau sistemul canalului (alocare)";
	case eDVBResourceManager::errChannelNotInList: return "transponderul canalului lipseste din lista de canale (lamedb), alocare fara tuner";
	case eDVBResourceManager::errNoChannelList: return "lista de canale nu e incarcata (alocare)";
	case eDVBResourceManager::errChidNotFound: return "configurare gresita a tunerului: parametrii transponderului respinsi (alocare)";
	default: return "configurare gresita a tunerului";
	}
}

void Zap::eveniment(int ev, int slot)
{
	if (!m_activ)
		return;
	const char *motiv = 0;
	const char *nivel = hdsjurnal::EROARE;
	switch (ev)
	{
	case eDVBServicePMTHandler::eventTuned:
		if (!m_t_acordat)
		{
			m_t_acordat = hdsjurnal::monotonMs();
			m_slot = slot;
		}
		return;
	case eDVBServicePMTHandler::eventNoResources: motiv = "fara resurse (tuner sau demux ocupat)"; break;
	case eDVBServicePMTHandler::eventNoPAT: motiv = "fara PAT"; break;
	case eDVBServicePMTHandler::eventNoPATEntry:
		motiv = slot == 1 ? "canalul nu emite acum (SID prezent in SDT, absent din PAT)" : "serviciul lipseste din PAT";
		break;
	case eDVBServicePMTHandler::eventNoPMT: motiv = "fara PMT"; break;
	case eDVBServicePMTHandler::eventTuneFailed: motiv = "acordare esuata (fara semnal)"; break;
	case eDVBServicePMTHandler::eventMisconfiguration:
		if (satelitNesetat(m_ref, m_releu))
		{
			motiv = "satelitul canalului nu e in configurarea tunerelor (nesetat pe niciun tuner sau locul antenei nestabilit)";
			nivel = hdsjurnal::INFO;
		}
		else
		{
			motiv = "configurare gresita a tunerului";
			/* TUR1212I: cause from allocation code (slot), when it comes */
			if (slot != -1)
				motiv = motivAlocare(slot);
		}
		break;
	default:
		return;
	}
	if (m_esec)
		return;
	m_afisaj.incepe(false);
	m_esec = true;
	inchideSonda();
	m_sunet_asteptat = false;
	m_activ = false;
	m_ceas->stop();
	m_ceas_pts->stop();
	scrieEsec(nivel, motiv);
}

void Zap::program(const eDVBServicePMTHandler::program &p, int vpid, int vtip)
{
	if (!m_activ)
		return;
	/* The first program usually comes from channel list memory, a few ms after tuning, often without audio. The real PMT calls
	   again: time remains the first one's, final row data is the last one's. */
	if (!m_t_program)
		m_t_program = hdsjurnal::monotonMs();
	m_criptat = p.caids.empty() ? 0 : 1;
	if (m_criptat == 1 && m_descifrate0 < 0)
		m_descifrate0 = citesteDescifrate(dosarStat); /* SCB0112A: how much SoftCSA had decrypted before this channel */
	if (!p.audioStreams.empty())
	{
		size_t i = (p.defaultAudioStream >= 0 && (size_t)p.defaultAudioStream < p.audioStreams.size()) ?
			(size_t)p.defaultAudioStream : 0;
		m_apid = p.audioStreams[i].pid;
		m_atip = p.audioStreams[i].type;
	}
	else
		m_apid = m_atip = -1;
	if (m_vpid != vpid || m_vtip != vtip)
		resetCadre();
	if (!m_t_imagine && (m_vpid != vpid || m_vtip != vtip))
		m_afisaj.incepe(vpid > 0 && vpid < 0x1fff);
	m_vpid = vpid;
	m_vtip = vtip;
	/* getProgramInfo gives pmtPid=-1 for cache; PMT mark alone does not confirm this audio list. */
	m_program_pmt = p.pmtPid > 0 && p.pmtPid < 0x1fff;
	if (m_sunet_asteptat && (m_t_imagine || vpid <= 0 || vpid >= 0x2000))
	{
		if (!m_program_pmt && m_apid <= 0)
			return;
		m_sunet_asteptat = false;
		m_activ = false;
		if (m_t_imagine && m_afisaj.fd >= 0)
			return;  // The pending video report will include the updated audio.
		char sunet[48];
		textSunet(sunet, sizeof(sunet));
		/* Same request, without repeating channel name or reference. */
		hdsjurnal::scrief(COMPONENTA, hdsjurnal::INFO, "zap", "sunet actualizat dupa %ld ms | sunet %s | zap_t0 %lld ms",
			(long)(hdsjurnal::monotonMs() - m_t0), sunet, m_t0);
		return;
	}
	/* A program without video from cache could look like radio; real TV program keeps its image measurement. */
	m_sunet_asteptat = false;
	if (vpid > 0 && vpid < 0x2000 && !m_avert && !m_t_eveniment && !m_ceas->isActive() && !m_ceas_pts->isActive())
	{
		if (m_citeste_pts && s_fara_eveniment >= INVATAT_DUPA)
		{
			/* tuner without video event (Vu+ Solo SE): PTS is read from now, decoder has PID; warning
			   term remains FARA_IMAGINE_MS from request */
			m_din_pts = true;
			m_t_miscare = 0;
			pornesteCitiri(m_t0 + FARA_IMAGINE_MS);
			m_ceas_pts->start(PAS_PTS_MS, true);
			return;
		}
		long trecut = (long)(hdsjurnal::monotonMs() - m_t0);
		long rest = FARA_IMAGINE_MS - trecut;
		m_ceas->start(rest < 1000 ? 1000 : rest, true);
	}
}

void Zap::textSunet(char *buf, size_t n) const
{
	if (m_apid > 0)
		snprintf(buf, n, "%s", codecSunet(m_atip));
	else
		/* Empty list from cache does not prove lack of track. */
		snprintf(buf, n, "%s", m_program_pmt ? "fara" : "nestiut (PMT nesosit)");
}

void Zap::programGata()
{
	if (!m_activ || m_sunet_asteptat || !m_t_program || (m_vpid > 0 && m_vpid < 0x2000))
		return;
	/* Radio: final row also waits for CA PMT. */
	inchideSonda();
	m_ceas->stop();
	m_ceas_pts->stop();
	m_sunet_asteptat = m_apid <= 0 && !m_program_pmt;
	m_activ = m_sunet_asteptat;
	char sunet[48];
	textSunet(sunet, sizeof(sunet));
	char marcaje[340];
	textMarcaje(marcaje, sizeof(marcaje));
	char cine[16], acordare[40];
	textCine(cine, sizeof(cine));
	textAcordare(acordare, sizeof(acordare));
	char canal[400];
	textCanalScurt(canal, sizeof(canal));
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::INFO, "zap", "%s reusit fara imagine (radio): %sprogram %ld ms"
		" | sunet %s | criptat %s%s%s", cine, acordare, dupa(m_t0, m_t_program), sunet,
		m_criptat ? "da" : "nu", marcaje, canal);
}

void Zap::imagine(int latime, int inaltime)
{
	/* tuner sends video events: zaps in a row without event are counted from the beginning (and after the final
	   row). An already learned tuner remains learned (0.7.7, assistance 888733): Vu+ 4K driver sends event only
	   when image size changes, so an event does not say it sends it at every zap */
	if (s_fara_eveniment < INVATAT_DUPA)
		s_fara_eveniment = 0;
	if (!m_activ || m_sunet_asteptat || m_t_eveniment || m_t_imagine || !m_t_program)
		return;
	m_t_eveniment = hdsjurnal::monotonMs();
	m_latime = latime;
	m_inaltime = inaltime;
	/* A size or rate notification alone says nothing about decoded output. */
	m_ceas->stop();
	pornesteCitiri(m_avert ? m_t_eveniment + FARA_IMAGINE_MS : m_t0 + FARA_IMAGINE_MS);
	m_ceas_pts->start(PAS_PTS_MS, true);
}

void Zap::pornesteCitiri(long long termen)
{
	m_citiri = m_bune = m_zero = 0;
	m_pts_bun = false;
	m_termen_pts = termen;
	m_pts_miscat = false;
#if HAVE_HISILICON
	resetVdec();
#endif
}

#if HAVE_HISILICON
// One outstanding read across all services. A driver may block on player
// shutdown, so the reader must never own a Zap pointer or delay the UI.
static std::atomic<bool> vdecBusy{false};
// Only the main loop changes request IDs. Publishing the idle flag
// releases the completed sample to the next tick on that same loop.
static unsigned vdecRequest;
static long long vdecResult;

static long long readFrames()
{
	FILE *file = fopen("/proc/hisi/msp/vdec00", "re");
	if (!file)
		file = fopen("/proc/msp/vdec00", "re");
	if (!file)
		return -1;
	char line[256];
	bool running = false, output = false;
	long long frames = -1;
	for (int i = 0; i < 128 && fgets(line, sizeof(line), file); ++i)
	{
		char state[16];
		if (sscanf(line, " Work State : %15s", state) == 1)
			running = !strcmp(state, "RUN");
		if (strstr(line, "->"))
			output = strstr(line, "VFMW->VPSS") != nullptr;
		if (running && output && strstr(line, "AcquireFrame"))
		{
			long long tries, ok;
			char extra;
			if (sscanf(line, " AcquireFrame(Try/OK) : %lld / %lld %c", &tries, &ok, &extra) == 2 &&
				ok >= 0 && ok <= tries && tries <= 0xffffffffLL)
				frames = ok;
			break;
		}
	}
	fclose(file);
	return frames;
}

static void *readVdec(void *)
{
	vdecResult = readFrames();
	vdecBusy.store(false, std::memory_order_release);
	return nullptr;
}

bool Zap::cadreNoi()
{
	// Consume only the previous tick's own sample. A missed tick, a reset
	// or an unchanged count breaks the sequence, including across zaps.
	if (vdecBusy.load(std::memory_order_acquire))
	{
		resetVdec();
		return false;
	}
	const long long frames = m_vdecRequest && m_vdecRequest == vdecRequest ? vdecResult : -1;
	if (m_vdecFrames >= 0 && frames >= m_vdecFrames)
		m_vdecPair = true;
	const bool advanced = m_vdecFrames >= 0 && frames > m_vdecFrames;
	if (advanced && m_vdecAdvanced)
		return true;
	m_vdecFrames = frames;
	m_vdecAdvanced = advanced;

	if (++vdecRequest == 0)
		++vdecRequest;
	m_vdecRequest = vdecRequest;
	pthread_t thread;
	vdecBusy.store(true);
	if (pthread_create(&thread, nullptr, readVdec, nullptr) == 0)
		pthread_detach(thread);
	else
	{
		resetVdec();
		vdecBusy.store(false, std::memory_order_release);
	}
	return false;
}
#endif

void Zap::resetCadre()
{
	m_primul_pts = false;
	m_cadre = -1;
	m_citiri = m_bune = 0;
	m_zero = 0;
	m_t_miscare = 0;
	m_pereche_cadre = m_pts_miscat = m_pts_bun = false;
	m_t_eveniment = m_marcaje[EVENIMENT_VIDEO] = 0;
	m_latime = m_inaltime = -1;
#if HAVE_HISILICON
	resetVdec();
#endif
}

/* Use the same evidence at stop as in a timer tick. Never bridge a
   failed read, a reset or a decoder change with the previous sample. */
bool Zap::verificaVideo(long long acum, bool oprire)
{
	const long long cadre = m_citeste_cadre ? m_citeste_cadre(m_ctx) : -1;
	const bool avans = m_cadre >= 0 && cadre > m_cadre;
	m_pereche_cadre = m_cadre >= 0 && cadre >= m_cadre;
	m_cadre = cadre;
	if (avans && m_t_miscare)
	{
		scrieImagine(acum, "VIDEO_GET_FRAME_COUNT");
		return true;
	}
	m_t_miscare = avans ? acum : 0;
#if HAVE_HISILICON
	if (!oprire && cadreNoi())
	{
		scrieImagine(acum, "VFMW->VPSS");
		return true;
	}
#endif
	return false;
}

void Zap::citestePts()
{
	if (!m_activ || m_sunet_asteptat || m_esec || m_t_imagine || m_vpid <= 0 || m_vpid >= 0x2000)
		return;
	const long long acum = hdsjurnal::monotonMs();
	if (verificaVideo(acum, false))
		return;
	long long pts = 0;
	const bool citit = m_citeste_pts && m_citeste_pts(m_ctx, pts);
	if (citit && pts == 0)
		++m_zero;
	if (primulPtsVideo())
	{
		m_primul_pts = true;
		inchideSonda();
	}
	const bool bun = citit && pts > 0;
	const bool pereche = bun && m_pts_bun;
	if (pereche)
		m_pts_neconfirmat = false;
	if (bun)
	{
		if (m_pts_bun && pts != m_pts)
			m_pts_miscat = true;
		m_pts = pts;
		++m_bune;
	}
	m_pts_bun = bun;
	++m_citiri;
	bool masurat = m_pereche_cadre;
	bool continua = acum < m_termen_pts || m_citiri < 3 || m_t_miscare;
#if HAVE_HISILICON
	continua = continua || m_vdecAdvanced;
	masurat = masurat || m_vdecPair;
#endif
	if (!m_pereche_cadre && m_citiri < MAX_CITIRI_RATATE)
		continua = true;
	if (continua)
	{
		m_ceas_pts->start(PAS_PTS_MS, true);
		return;
	}
	if (m_avert)
	{
		inchideSonda();
		return;
	}
	m_avert = true;
	m_pts_neconfirmat = !pereche;
	char cr[200] = "";
	if (masurat && m_criptat == 1)
		motivCriptat(cr, sizeof(cr));
	char motiv[460];
	const char *stare = masurat ? "contor fara progres sustinut" : "masurare video indisponibila";
#if HAVE_HISILICON
	if (m_vdecPair)
		stare = "VFMW->VPSS fara progres sustinut";
#endif
	snprintf(motiv, sizeof(motiv), "imagine neconfirmata: %s, %s (citiri valide %d din %d, zero %d, indisponibile %d), "
		"notificare_video %ld ms%s%s%s", stare,
		m_pts_miscat ? "PTS video in miscare" : "PTS video neconfirmat", m_bune, m_citiri,
		m_zero, m_citiri - m_zero - m_bune,
		dupa(m_t0, m_t_eveniment), m_primul_pts ? " (SoftCSA VIDEO0: first pts)" : "", *cr ? "; criptat: " : "", cr);
	scrieEsec(masurat ? hdsjurnal::AVERT : hdsjurnal::INFO, motiv);
	m_termen_pts = acum + FARA_IMAGINE_MS;
	m_ceas_pts->start(PAS_PTS_MS, true);
}

void Zap::scrieImagine(long long t, const char *sursa)
{
	inchideSonda();
	m_t_imagine = m_t_cadre = t;
	m_marcaje[EVENIMENT_VIDEO] = m_t_eveniment;
	m_ceas->stop();
	m_ceas_pts->stop();
	m_sunet_asteptat = m_apid <= 0 && !m_program_pmt;
	m_activ = m_sunet_asteptat;
	if (!m_t_eveniment && s_fara_eveniment < INVATAT_DUPA)
		++s_fara_eveniment;
	// Only the log waits for the driver. Keep the original frame timestamp
	// and reuse the now idle picture timeout, including on a quick stop.
	m_sursa_imagine = sursa;
	if (m_afisaj.fd >= 0)
	{
		long rest = (long)(m_afisaj.termen - hdsjurnal::monotonMs());
		if (rest > 0)
		{
			m_ceas->start(rest, true);
			return;
		}
	}
	raportImagine();
}

void Zap::raportImagine()
{
	m_afisaj.citeste();
	if (m_afisaj.crestere)
	{
		char motiv[128];
		snprintf(motiv, sizeof(motiv), "imagine cu erori (numDisplayErrors +%llu)", m_afisaj.crestere);
		scrieEsec(hdsjurnal::AVERT, motiv);
		return;
	}
	const char *sursa = m_sursa_imagine;
	char sunet[48];
	textSunet(sunet, sizeof(sunet));
	char marcaje[340];
	textMarcaje(marcaje, sizeof(marcaje));
	char cine[16], acordare[40];
	textCine(cine, sizeof(cine));
	textAcordare(acordare, sizeof(acordare));
	char canal[400];
	textCanalScurt(canal, sizeof(canal));
	char marime[32] = "";
	if (m_latime > 0 && m_inaltime > 0)
		snprintf(marime, sizeof(marime), " %dx%d", m_latime, m_inaltime);
	hdsjurnal::scrief(COMPONENTA, hdsjurnal::INFO, "zap", "%s %s: %sprogram %ld ms, imagine %ld ms (%s%s) | video %s"
		"%s | sunet %s | criptat %s%s%s", cine, m_avert ? "imagine tarzie" : "reusit", acordare,
		dupa(m_t0, m_t_program), dupa(m_t0, m_t_imagine), sursa, m_t_eveniment ? "" : ", fara eveniment video",
		codecVideo(m_vtip), marime, sunet, m_criptat ? "da" : "nu", marcaje, canal);
}

void Zap::faraImagine()
{
	if (m_t_imagine && m_afisaj.fd >= 0)
	{
		raportImagine();
		return;
	}
	if (!m_activ || m_sunet_asteptat || m_t_imagine || m_avert || m_esec)
		return;
	if (m_din_pts || m_ceas_pts->isActive())
		return;
	pornesteCitiri(0);
	citestePts();
}

/* ---- SoftCSA: loop and decryption from their .stats (SCB0112A) ---- */
const char *dosarStat = "/tmp";

/* key value from a "key=value\n" text; false when missing */
static bool valoareStat(const char *text, const char *cheie, double &v)
{
	size_t lc = strlen(cheie);
	for (const char *p = text; p && *p; p = strchr(p, '\n'), p = p ? p + 1 : 0)
	{
		if (!strncmp(p, cheie, lc) && p[lc] == '=')
		{
			char *sf = 0;
			v = strtod(p + lc + 1, &sf);
			return sf != p + lc + 1;
		}
	}
	return false;
}

static bool citesteMic(const char *cale, char *buf, size_t n)
{
	FILE *f = fopen(cale, "r");
	if (!f)
		return false;
	size_t r = fread(buf, 1, n - 1, f);
	fclose(f);
	buf[r] = 0;
	return r > 0;
}

bool citesteBucla(const char *dosar, double varsta_max_s, StatBucla &b)
{
	DIR *d = opendir(dosar);
	if (!d)
		return false;
	bool gasita = false;
	const char *prefix = "hds-inregistrare-";
	size_t lp = strlen(prefix);
	while (struct dirent *e = readdir(d))
	{
		const char *n = e->d_name;
		size_t ln = strlen(n);
		if (ln <= lp + 5 || strncmp(n, prefix, lp) || strcmp(n + ln - 5, ".stat") || !strcmp(n + lp, "ultima.stat"))
			continue;
		char cale[512], text[2048];
		snprintf(cale, sizeof(cale), "%s/%s", dosar, n);
		if (!citesteMic(cale, text, sizeof(text)))
			continue;
		double rulez = 0, secunde = 0, citiri = 0, scrieri = 0, plin = 0;
		if (!strstr(text, "target=dvr\n") || !valoareStat(text, "running", rulez) || rulez != 1 ||
				!valoareStat(text, "seconds", secunde) || secunde > varsta_max_s || !valoareStat(text, "reads", citiri) ||
				!valoareStat(text, "writes", scrieri))
			continue;
		valoareStat(text, "loop_full", plin);
		if (gasita && secunde >= b.secunde)
			continue; /* newest loop is the current zap's */
		/* on the usual path writes are the taken writes; on HiSilicon writes also count refused attempts */
		bool generic = strstr(text, "path=generic\n") != 0;
		b.citiri = (unsigned long)citiri;
		b.refuzate = (unsigned long)plin;
		b.scrieri = generic ? (unsigned long)scrieri : (scrieri > plin ? (unsigned long)(scrieri - plin) : 0);
		b.secunde = secunde;
		gasita = true;
	}
	closedir(d);
	return gasita;
}

double citesteDescifrate(const char *dosar)
{
	char cale[512], text[2048];
	snprintf(cale, sizeof(cale), "%s/hds-softcsa.stat", dosar);
	double v = -1;
	if (!citesteMic(cale, text, sizeof(text)) || !valoareStat(text, "descifrate", v))
		return -1;
	return v;
}

void textMotivCriptat(char *buf, size_t n, bool bucla, const StatBucla &b, bool descifrare_merge)
{
	if (bucla && b.citiri > 0 && b.scrieri == 0 && b.refuzate > 0)
		snprintf(buf, n, "%sdecodorul nu primeste fluxul (bucla SoftCSA: %lu citiri, 0 scrieri luate de dvr, %lu s "
			"refuzate)", descifrare_merge ? "descifrarea merge, " : "", b.citiri, b.refuzate);
	else
		snprintf(buf, n, "fara acces sau raspuns lent al modulului");
}
/* ---- end of .stats SoftCSA ---- */

void Zap::motivCriptat(char *buf, size_t n)
{
	StatBucla b = StatBucla();
	double scurs_s = (hdsjurnal::monotonMs() - m_t0) / 1000.0;
	bool bucla = citesteBucla(dosarStat, scurs_s + 2.0, b);
	double acum = bucla ? citesteDescifrate(dosarStat) : -1;
	textMotivCriptat(buf, n, bucla, b, m_descifrate0 >= 0 && acum > m_descifrate0);
}

void Zap::oprire()
{
	if (m_t_imagine && m_afisaj.fd >= 0)
		raportImagine();
	else
		m_afisaj.citeste();
	m_ceas->stop();
	m_ceas_pts->stop();
	inchideSonda();
	if (m_activ && !m_t_imagine && !m_esec && m_vpid > 0 && m_vpid < 0x2000)
	{
		const long long acum = hdsjurnal::monotonMs();
		if (!verificaVideo(acum, true) && !m_avert && acum - m_t0 >= PRAG_OPRIRE_MS)
		{
			char cr[200] = "";
			if (m_pereche_cadre && !m_t_miscare && m_criptat == 1)
				motivCriptat(cr, sizeof(cr));
			char motiv[300];
			snprintf(motiv, sizeof(motiv), "oprit inainte de confirmarea imaginii%s%s",
				*cr ? "; criptat: " : "", cr);
			scrieEsec(m_pereche_cadre && !m_t_miscare ? hdsjurnal::AVERT : hdsjurnal::INFO, motiv);
		}
	}
	m_activ = false;
	m_sunet_asteptat = false;
}

}
