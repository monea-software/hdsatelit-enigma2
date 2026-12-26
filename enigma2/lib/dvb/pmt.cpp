/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <lib/base/nconfig.h> // access to python config
#include <lib/base/eerror.h>
#include <lib/base/hdsjurnal.h>
#include <lib/dvb/pmt.h>
#include <lib/dvb/hdscademux.h>
#include <lib/dvb/cahandler.h>
#include <lib/dvb/specs.h>
#include <lib/dvb/dvb.h>
#include <lib/dvb/metaparser.h>
#include <lib/dvb_ci/dvbci.h>
#include <lib/dvb/epgcache.h>
#include <lib/dvb/scan.h>
#include <lib/dvb/hdscedare.h>
#include <lib/dvb_ci/dvbci_session.h>
#include <lib/dvb_ci/hdscicale.h>
#include <dvbsi++/ca_descriptor.h>
#include <dvbsi++/ca_program_map_section.h>
#include <dvbsi++/teletext_descriptor.h>
#include <dvbsi++/descriptor_tag.h>
#include <dvbsi++/iso639_language_descriptor.h>
#include <dvbsi++/stream_identifier_descriptor.h>
#include <dvbsi++/subtitling_descriptor.h>
#include <dvbsi++/teletext_descriptor.h>
#include <dvbsi++/video_stream_descriptor.h>
#include <dvbsi++/registration_descriptor.h>
#include <dvbsi++/application_signalling_descriptor.h>
#include <cstdio>
#include <map>

#if HAVE_HDS_PCDEC
bool hdsPcDecodeaza(int tip); /* lib/dvb/hdspcsession.cpp */
#endif

namespace
{
	struct StareJurnalPat
	{
		int tsidFaraSid = -1;
		std::string rand;
		std::vector<uint32_t> crc;
		int tsidAltPachet = -1;	// complete PAT with programs, none of them ours
	};

	/* Only the last state of each live handler; free() and a new start
	   of tables removes it. We do not mix the TV log with PiP/recordings. */
	std::map<const void *, StareJurnalPat> &stariJurnalPat()
	{
		static std::map<const void *, StareJurnalPat> stari;
		return stari;
	}

	bool jurnalPat(const void *handler, eTable<ProgramAssociationSection> *tabela, int sid)
	{
		int tsid = -1, versiune = -1, actuala = -1, ultima = -1;
		int programe = 0, nit = 0;
		unsigned primite = 0;
		bool sectiuni[256] = {};
		bool coerenta = true, gasit = false;
		StareJurnalPat stare;
		if (tabela)
		{
			const std::vector<ProgramAssociationSection*> &sect = tabela->getSections();
			for (std::vector<ProgramAssociationSection*>::const_iterator i = sect.begin(); i != sect.end(); ++i)
			{
				if (!*i)
					continue;
				const ProgramAssociationSection &pat = **i;
				if (tsid == -1)
				{
					tsid = pat.getTableIdExtension();
					versiune = pat.getVersionNumber();
					actuala = pat.getCurrentNextIndicator();
					ultima = pat.getLastSectionNumber();
				}
				unsigned nr = pat.getSectionNumber();
				if (tsid != pat.getTableIdExtension() || versiune != pat.getVersionNumber() ||
					actuala != pat.getCurrentNextIndicator() || ultima != pat.getLastSectionNumber() ||
					nr > (unsigned)ultima || sectiuni[nr])
					coerenta = false;
				sectiuni[nr] = true;
				++primite;
				stare.crc.push_back(pat.getCrc32());
				/* libdvbsi++ separa program_number zero in getNetworks(). */
				nit += pat.getNetworks()->size();
				for (ProgramAssociationConstIterator p = pat.getPrograms()->begin(); p != pat.getPrograms()->end(); ++p)
				{
					++programe;
					if ((*p)->getProgramNumber() == sid)
						gasit = true;
				}
			}
		}
		bool completa = coerenta && ultima >= 0 && primite == (unsigned)(ultima + 1);
		if (completa && actuala && !gasit)
			stare.tsidFaraSid = tsid;
		// Keep the evidence with this handler's PAT, invalidated on retune or a new table.
		stare.tsidAltPachet = completa && actuala && programe && !gasit ? tsid : -1;
		const char *motiv = !tabela ? "lipsa" : !coerenta ? "incoerenta" : !completa ? "incompleta" :
			!actuala ? "viitoare" : !programe ? "goala" : gasit ? "sid-prezent" : "sid-absent";
		if (!completa)
			programe = nit = -1; // we do not present a section as a whole table
		char rand[256];
		std::snprintf(rand, sizeof(rand), "PATready tsid=%d versiune=%d current_next=%d sectiuni=%u/%d programe=%d nit=%d sid=%04x stare=%s",
			tsid, versiune, actuala, primite, ultima + 1, programe, nit, sid, motiv);
		stare.rand = rand;
		StareJurnalPat &veche = stariJurnalPat()[handler];
		if (veche.rand == stare.rand && veche.crc == stare.crc)
			return false;
		veche = stare;
		eDebug("%s", rand);
		return true;
	}
}

eDVBServicePMTHandler::eDVBServicePMTHandler()
	:m_ca_servicePtr(0), m_dvb_scan(0), m_decode_demux_num(0xFF), m_no_pat_entry_delay(eTimer::create()),
	m_ait_wanted(false), m_ait_pid(-1), m_ait_version(-1), m_ait_retry(eTimer::create()), m_ait_signal(eTimer::create()),
	m_yields_to_zap(false), m_yielding_channel(0), m_yielding_uses(0),
	m_ca_din_memorie(false), m_ca_din_memorie_trimis(false), m_info_live_amana(false), m_decodare_mai_tarziu(false),
	m_ca_prin_ci(false)
{
	m_use_decode_demux = 0;
	m_pmt_pid = -1;
	m_hds_pmt_devreme = -1;
	m_hds_pmt_rezerva = -1;
	m_hds_alocare = 0;
	eDVBResourceManager::getInstance(m_resourceManager);
	CONNECT(m_PMT.tableReady, eDVBServicePMTHandler::PMTready);
	CONNECT(m_PMT.tableReady, eDVBServicePMTHandler::hdsPmtSosit);  /* PMT0412A, after PMTready */
	CONNECT(m_PAT.tableReady, eDVBServicePMTHandler::PATready);
	CONNECT(m_PAT.tableReady, eDVBServicePMTHandler::hdsVerificaSdt);
	CONNECT(m_no_pat_entry_delay->timeout, eDVBServicePMTHandler::hdsTermenSdt);
	CONNECT(m_AIT.tableReady, eDVBServicePMTHandler::AITready);
	CONNECT(m_ait_retry->timeout, eDVBServicePMTHandler::AITretry);
	CONNECT(m_ait_signal->timeout, eDVBServicePMTHandler::AITsignal);
}

eDVBServicePMTHandler::~eDVBServicePMTHandler()
{
	free();
}

namespace
{
	/* PIDs to start the decoder remembered: any entry from cache, except the PMT PID (cPMTPID). A service that
	   remembers only the PMT PID (watched until PAT, without decoder) does not start an empty program from memory. */
	bool purtatorDateCuPmt(eDVBService *s, uint32_t usage)
	{
		if (!s || !s->usePMT() || !(usage & (1u << 7)))
			return false;
		int pid = s->getCacheEntry(eDVBService::cDATAPID);
		return pid > 0 && pid < 0x1fff;
	}

	bool arePidTinute(eDVBService *s)
	{
		if (!s || s->cacheEmpty())
			return false;
		for (int i = 0; i < eDVBService::cacheMax; ++i)
			if (i != eDVBService::cPMTPID && s->getCacheEntry((eDVBService::cacheID)i) != -1)
				return true;
		return false;
	}
}

void eDVBServicePMTHandler::pornesteTabele(bool rapid)
{
	stariJurnalPat().erase(this);
	m_hds_pmt_devreme = -1;
	m_hds_pmt_rezerva = -1;
	if (m_service && !m_service->usePMT())
		return;
	if (m_pmt_pid != -1)
	{
		m_PMT.begin(eApp, eDVBPMTSpec(m_pmt_pid, m_reference.getServiceID().get()), m_demux);
		if (m_pvr_init)
			m_pvr_init->advance(eFilePushStartup::pmt, m_pmt_pid);
		return;
	}
	m_PAT.begin(eApp, eDVBPATSpec(), m_demux);
	if (m_pvr_init)
		m_pvr_init->advance(eFilePushStartup::pat);
	/* HDSatelit (0.7.4, zap speed): PMT no longer waits for PAT (a repetition of it, plus the main loop pass until PATready,
	   on the SF8008 test receiver part of the 400-760 ms between signal and PMT). The filter starts on the remembered PID; PATready leaves it
	   if the PAT gives the same PID and service, otherwise it starts the correct one (or stops it, without entry in PAT),
	   so a PID changed by the station costs only the time until now. Helps especially encrypted channels watched for
	   the first time from boot (CA PMT, ECM), CI modules (receive PMT only at PMTready), and channels without
	   remembered PIDs. */
	if (rapid && m_service)
	{
		int pid = m_service->getCacheEntry(eDVBService::cPMTPID);
		if (pid > 0 && pid < 0x1FFF)
		{
			m_hds_pmt_devreme = pid;
			m_PMT.begin(eApp, eDVBPMTSpec(pid, m_reference.getServiceID().get()), m_demux);
		}
	}
}

void eDVBServicePMTHandler::channelStateChanged(iDVBChannel *channel)
{
	int state;
	channel->getState(state);
	
	if ((m_last_channel_state != iDVBChannel::state_ok)
		&& (state == iDVBChannel::state_ok) && (!m_demux))
	{
		if (m_channel)
		{
			if (m_pvr_demux_tmp)
			{
				m_demux = m_pvr_demux_tmp;
				m_pvr_demux_tmp = NULL;
			}
			else if (m_channel->getDemux(m_demux, (!m_use_decode_demux) ? 0 : iDVBChannel::capDecode))
				eDebug("Allocating %s-decoding a demux for now tuned-in channel failed.", m_use_decode_demux ? "" : "non-");
		}

		/* live channel in the main window: PAT (and PMT from remembered PID) start before evTunedIn, whose
		   Python listeners run here, on the spot. Initialization from file also starts filters before
		   listeners; other paths (recordings, PiP, timeshift from cache) remain as before. */
		bool hds_rapid = m_demux && m_ca_din_memorie && !m_pvr_channel && eDVBFrontend::hdsZapRapid();
		bool tabele_devreme = hds_rapid || (m_demux && m_pvr_channel && m_pvr_init);
		if (tabele_devreme)
			pornesteTabele(hds_rapid);

		serviceEvent(eventTuned);

		if (m_demux)
		{
			eDebug("ok ... now we start!!");

			if (!tabele_devreme)
				pornesteTabele(false);

			if ( m_service && !m_service->cacheEmpty() )
			{
				/* only the remembered PMT PID (cPMTPID) is not a program to start: the decoder waits for the PMT */
				/* private PID and PCR from cache do not prove PMT/CA PMT.
				   The carrier recorder waits for PMTready, including after a warm zap. */
				if (arePidTinute(m_service) && !purtatorDateCuPmt(m_service, m_access_usage))
				{
					serviceEvent(eventNewProgramInfo);
					/* decoder started from remembered PIDs (and its demux is known): for an encrypted channel with remembered
					   PMT, the CA PMT now leaves, not after PAT and PMT */
					trimiteCaDinMemorie();
					notificaInfoLive();
				}
			}
		}
	} else if ((m_last_channel_state != iDVBChannel::state_failed) && 
			(state == iDVBChannel::state_failed))
	{
		eDebug("tune failed.");
		serviceEvent(eventTuneFailed);
	}
}

void eDVBServicePMTHandler::channelEvent(iDVBChannel *channel, int event)
{
	switch (event)
	{
	case iDVBChannel::evtPreStart:
		serviceEvent(eventPreStart);
		break;
	case iDVBChannel::evtEOF:
		serviceEvent(eventEOF);
		break;
	case iDVBChannel::evtSOF:
		serviceEvent(eventSOF);
		break;
	default:
		break;
	}
}

void eDVBServicePMTHandler::PMTready(int error)
{
	if (error)
		serviceEvent(eventNoPMT);
	else
	{
		m_hds_sdt_zap = 0;
		m_hds_sid_in_sdt = false;
		if (m_ca_din_memorie && !m_pvr_channel)
			etapaZap(zapPmtPrimit, hdsjurnal::monotonMs());
		m_have_cached_program = false;
		std::shared_ptr<eFilePushStartup> startup = m_pvr_init;
		/* A data stream transmitted by the recorder does not allocate a TV decoder from
		   this notification. We prepare CA PMT before the private PID reaches the
		   relay. TV/PiP finds its decoder demux through the event and keeps the order. */
		int pid_date = m_service ? m_service->getCacheEntry(eDVBService::cDATAPID) : -1;
		bool ca_inainte_de_date = !m_pvr_channel && !m_decodare_mai_tarziu &&
			purtatorDateCuPmt(m_service, m_access_usage);
		bool ca_pmt_pregatit = false;
		if (!ca_inainte_de_date)
		{
			serviceEvent(eventNewProgramInfo);
			/* The decoder has its PID filters now. Replay the probe from its original
			   offset so the first useful picture/audio is still available. */
			if (startup)
				startup->advance(eFilePushStartup::ready);
		}
		bool ca_inscris = true;
		if (m_decodare_mai_tarziu && !m_pvr_channel)
		{
			/* recording "decodes later": without CA PMT to the access module and without CI; the guide sees the PMT */
			if (eEPGCache *epg = eEPGCache::getInstance())
				epg->PMTready(this);
		}
		else if (!m_pvr_channel) // don't send campmt to camd.socket for playbacked services
		{
			/* a channel on a single path (lib/dvb_ci/hdscicale.h): with the option on, it is first determined if a CI module takes
			   the service; if it takes it, the service is not registered (or is removed) from the access module. With the option
			   off (factory default), the decision is the old one: register when not registered. */
			bool numai_ci = hdsNumaiCi();
			if (numai_ci && !m_ca_servicePtr)
				eDVBCIInterfaces::getInstance()->recheckPMTHandlers();
			bool ci_alocat = numai_ci && eDVBCIInterfaces::getInstance()->isHandlerAssigned(this);
			hdsCaleCa cale = hdsCaleModulAcces(numai_ci, ci_alocat, m_ca_servicePtr != 0);
			m_ca_prin_ci = ci_alocat;
			if (cale == HDS_CALE_INSCRIE)
			{
				int demuxes[2] = {0,0};
				uint8_t tmp;
				m_demux->getCADemuxID(tmp);
				demuxes[0]=tmp;
				if (m_decode_demux_num != 0xFF)
					demuxes[1]=m_decode_demux_num;
				else
					demuxes[1]=demuxes[0];
				ca_inscris = !eDVBCAService::register_service(m_reference, demuxes, m_ca_servicePtr, this, m_access_usage);
				if (ca_inscris)
				{
					urmaresteCaPmt();
					eDVBCIInterfaces::getInstance()->recheckPMTHandlers();
				}
			}
			else if (cale == HDS_CALE_RENUNTA)
				renuntaLaModululDeAcces();
			else if (m_ca_din_memorie_trimis)
			{
				/* registration was done at zap, with CA PMT from memory: CI is now re-verified, like at the first registration */
				m_ca_din_memorie_trimis = false;
				eDVBCIInterfaces::getInstance()->recheckPMTHandlers();
			}
			eDVBCIInterfaces::getInstance()->gotPMT(this);
		}
		if (m_ca_servicePtr)
		{
			if (ca_inscris)
			{
				ePtr<eTable<ProgramMapSection> > ptr;
				if (!m_PMT.getCurrent(ptr))
				{
					m_ca_servicePtr->buildCAPMT(ptr);
					ca_pmt_pregatit = true;
					tinePmtMinte(ptr);
				}
				else
					eDebug("eDVBServicePMTHandler cannot call buildCAPMT");
			}
		}
		if (ca_inainte_de_date)
		{
			eDebug("[HDS purtator] ref=%s PID=%04x CA=%s", m_reference.toString().c_str(), pid_date,
				ca_pmt_pregatit ? "CA-PMT-pregatit" : m_ca_prin_ci ? "cale-CI" : "nepregatit");
			serviceEvent(eventNewProgramInfo);
			if (startup)
				startup->advance(eFilePushStartup::ready);
		}
		/* The guide can start other filters or notifications; it does not hold the CA PMT in wait. Recording with
		   later decoding has already notified the guide on its branch, without registration to the access module. */
		if (!m_pvr_channel && !m_decodare_mai_tarziu)
			if (eEPGCache *epg = eEPGCache::getInstance())
				epg->PMTready(this);
		/* after decoder and after CAMs: AIT does not delay channel start */
		updateAIT();
		notificaInfoLive();
	}
}

namespace
{
	/* last PMT of encrypted services seen on TV, only in memory (at most PMT_TINUTE_MAX: for a new service
	   over the number, the first one is removed from the map). Finished tables no longer hold the section reader
	   and demux (eGTable::sectionRead releases them at the end). Map is not destroyed on exit: tables have
	   main loop clocks, which would stop after it. */
	const size_t PMT_TINUTE_MAX = 64;
	typedef std::map<eServiceReferenceDVB, ePtr<eTable<ProgramMapSection> > > PmtTinute;

	PmtTinute &pmtTinute()
	{
		static PmtTinute *harta = new PmtTinute;
		return *harta;
	}

	/* PMT has at least one CA descriptor (of the program or a track) */
	bool areCa(eTable<ProgramMapSection> *ptr)
	{
		std::vector<ProgramMapSection*>::const_iterator i;
		for (i = ptr->getSections().begin(); i != ptr->getSections().end(); ++i)
		{
			const ProgramMapSection &pmt = **i;
			for (DescriptorConstIterator desc = pmt.getDescriptors()->begin(); desc != pmt.getDescriptors()->end(); ++desc)
				if ((*desc)->getTag() == CA_DESCRIPTOR)
					return true;
			for (ElementaryStreamInfoConstIterator es = pmt.getEsInfo()->begin(); es != pmt.getEsInfo()->end(); ++es)
				for (DescriptorConstIterator desc = (*es)->getDescriptors()->begin();
					desc != (*es)->getDescriptors()->end(); ++desc)
					if ((*desc)->getTag() == CA_DESCRIPTOR)
						return true;
		}
		return false;
	}
}

void eDVBServicePMTHandler::tinePmtMinte(eTable<ProgramMapSection> *ptr)
{
	if (m_pvr_channel || !ptr)
		return;
	PmtTinute &harta = pmtTinute();
	// A recording or PiP may see a newer PMT before live TV returns.
	// Refresh existing entries only, so a warm tune cannot roll back that service.
	const bool cached = harta.find(m_reference) != harta.end();
	if (!m_ca_din_memorie && !cached)
		return;
	if (!areCa(ptr))
	{
		harta.erase(m_reference);
		return;
	}
	if (!cached && harta.size() >= PMT_TINUTE_MAX)
		harta.erase(harta.begin());
	harta[m_reference] = ptr;
}

void eDVBServicePMTHandler::trimiteCaDinMemorie()
{
	/* only the live channel in the main window, before its first registration, on an encrypted service */
	if (!m_ca_din_memorie || m_pvr_channel || m_ca_servicePtr || !m_demux || !m_service || m_service->m_ca.empty())
		return;
	/* decoder demux is found at decoder start (getDecodeDemux, from eventNewProgramInfo); without it, the demux mask
	   would come out different from that of the true PMT, and the registration would not be redone */
	if (m_decode_demux_num == 0xFF)
		return;
	/* a CI module has already taken the service (allocated at tune) and the channel runs only through CI (lib/dvb_ci/hdscicale.h) */
	if (hdsNumaiCi() && eDVBCIInterfaces::getInstance()->isHandlerAssigned(this))
	{
		m_ca_prin_ci = true;
		return;
	}
	/* true PMT has already arrived: the usual path (PMTready) */
	ePtr<eTable<ProgramMapSection> > curent;
	if (!m_PMT.getCurrent(curent))
		return;
	PmtTinute &harta = pmtTinute();
	PmtTinute::iterator it = harta.find(m_reference);
	if (it == harta.end())
		return;
	int demuxes[2] = {0,0};
	uint8_t tmp;
	m_demux->getCADemuxID(tmp);
	demuxes[0] = tmp;
	demuxes[1] = m_decode_demux_num;
	if (eDVBCAService::register_service(m_reference, demuxes, m_ca_servicePtr, this, m_access_usage) || !m_ca_servicePtr)
		return;
	urmaresteCaPmt();
	m_ca_din_memorie_trimis = true;
	eDebug("[eDVBServicePMTHandler] CA PMT din memorie pentru %s", m_reference.toString().c_str());
	m_ca_servicePtr->buildCAPMT(it->second);
}

void eDVBServicePMTHandler::urmaresteCaPmt()
{
	if (m_ca_din_memorie && m_ca_servicePtr && !m_ca_timpi_connection.connected())
		m_ca_timpi_connection = m_ca_servicePtr->caPmtTrimis.connect(
			sigc::mem_fun(*this, &eDVBServicePMTHandler::caPmtTrimis));
}

void eDVBServicePMTHandler::caPmtTrimis(long long t)
{
	etapaZap(zapCaPmtTrimis, t);
}

void eDVBServicePMTHandler::renuntaLaModululDeAcces()
{
	m_ca_prin_ci = true;
	if (!m_ca_servicePtr || !m_demux)
		return;
	int demuxes[2] = {0,0};
	uint8_t tmp;
	m_demux->getCADemuxID(tmp);
	demuxes[0] = tmp;
	demuxes[1] = m_decode_demux_num != 0xFF ? m_decode_demux_num : demuxes[0];
	/* if the service remains with someone else (a recording of it), that one receives the CA PMT without this demux */
	ePtr<eTable<ProgramMapSection> > ptr;
	if (m_PMT.getCurrent(ptr))
	{
		ptr = 0;
		/* registered from memory, before the true PMT: CA PMT for others is made from the remembered PMT */
		if (m_ca_din_memorie_trimis)
		{
			PmtTinute::iterator it = pmtTinute().find(m_reference);
			if (it != pmtTinute().end())
				ptr = it->second;
		}
	}
	m_ca_timpi_connection.disconnect();
	eDVBCAService::unregister_service(m_reference, demuxes, ptr, this);
	m_ca_servicePtr = 0;
	m_ca_din_memorie_trimis = false;
	hdsjurnal::scrief("ci", hdsjurnal::INFO, "slot", "CI: %s merge numai prin modulul CI, scos de la modulul de acces",
		m_reference.toString().c_str());
}

bool eDVBServicePMTHandler::retryCaStartup()
{
	if (m_pvr_channel || m_ca_prin_ci || m_decodare_mai_tarziu || m_access_usage != 1 || !m_ca_servicePtr)
		return false;
	eDVBCIInterfaces *ci = eDVBCIInterfaces::getInstance();
	if (ci && ci->isHandlerAssigned(this))
		return false;
	return m_ca_servicePtr->retryLiveStartup(this);
}

void eDVBServicePMTHandler::ciALuatCanalul()
{
	if (m_pvr_channel || m_decodare_mai_tarziu || !hdsNumaiCi())
		return;
	renuntaLaModululDeAcces();
}

void eDVBServicePMTHandler::ciAPlecat()
{
	/* only the service kept away from the access module due to CI; without PMT, PMTready registers it */
	if (!m_ca_prin_ci || m_ca_servicePtr || m_pvr_channel || m_decodare_mai_tarziu || !m_demux)
		return;
	ePtr<eTable<ProgramMapSection> > ptr;
	if (m_PMT.getCurrent(ptr))
		return;
	int demuxes[2] = {0,0};
	uint8_t tmp;
	m_demux->getCADemuxID(tmp);
	demuxes[0] = tmp;
	demuxes[1] = m_decode_demux_num != 0xFF ? m_decode_demux_num : demuxes[0];
	if (eDVBCAService::register_service(m_reference, demuxes, m_ca_servicePtr, this, m_access_usage) || !m_ca_servicePtr)
		return;
	m_ca_prin_ci = false;
	urmaresteCaPmt();
	hdsjurnal::scrief("ci", hdsjurnal::INFO, "slot", "CI: modulul CI nu mai are %s, inscris iar la modulul de acces",
		m_reference.toString().c_str());
	m_ca_servicePtr->buildCAPMT(ptr);
	tinePmtMinte(ptr);
}

void eDVBServicePMTHandler::notificaInfoLive()
{
	if (!m_info_live_amana)
		return;
	m_info_live_amana = false;
	infoLiveReady();
}

/* Run after PATready, only while the missing-SID timer is armed. The background
   scan may include SDT-other or be skipped when reusing a tuned transponder. */
void eDVBServicePMTHandler::hdsVerificaSdt(int error)
{
	int tsid = m_reference.getTransportStreamID().get();
	if (error || m_pvr_channel || !m_demux || tsid < 0 ||
		stariJurnalPat()[this].tsidFaraSid != tsid)
	{
		m_hds_sdt_zap = 0;
		m_hds_sid_in_sdt = false;
		return;
	}
	if (!m_no_pat_entry_delay->isActive() || m_hds_sdt_zap)
		return;
	m_hds_asteapta_sdt = false;
	eDVBSDTSpec spec(tsid);
	spec.m_spec.timeout = 2500;
	m_hds_sdt_zap = new eTable<ServiceDescriptionSection>(false);
	m_hds_sdt_zap->ready = 0;
	if (m_hds_sdt_zap->start(m_demux, spec))
		m_hds_sdt_zap = 0;
}

void eDVBServicePMTHandler::hdsTermenSdt()
{
	/* Allow one more SDT cycle. A valid PAT or a recovered PMT still cancels
	   this same timer. Never infer service presence from the saved list. */
	if (m_hds_sdt_zap && !m_hds_sdt_zap->ready && !m_hds_asteapta_sdt)
	{
		m_hds_asteapta_sdt = true;
		m_no_pat_entry_delay->start(1500, true);
		return;
	}
	m_hds_sid_in_sdt = false;
	if (m_hds_sdt_zap && m_hds_sdt_zap->ready && !m_hds_sdt_zap->error)
	{
		for (const auto *section : m_hds_sdt_zap->getSections())
		{
			if (!section || section->getTableId() != 0x42 || !section->getCurrentNextIndicator() ||
				section->getTransportStreamId() != m_reference.getTransportStreamID().get() ||
				section->getOriginalNetworkId() != m_reference.getOriginalNetworkID().get())
				continue;
			for (const auto *service : *section->getDescriptions())
				if (service->getServiceId() == m_reference.getServiceID().get())
					m_hds_sid_in_sdt = true;
		}
	}
	m_hds_sdt_zap = 0;
	sendEventNoPatEntry();
}

int eDVBServicePMTHandler::hdsPatTsid() const
{
	const auto &states = stariJurnalPat();
	auto it = states.find(this);
	return it != states.end() && !m_pvr_channel ? it->second.tsidAltPachet : -1;
}

void eDVBServicePMTHandler::sendEventNoPatEntry()
{
	serviceEvent(eventNoPATEntry);
}

/* PMT0412A: PMT arrived from the remembered PID, with PAT without SID, has the service SID (filter also requests
   table_id_extension), so the channel works and the "service missing from PAT" message no longer leaves. Second listener of
   m_PMT.tableReady (after PMTready, which remains untouched). */
void eDVBServicePMTHandler::hdsPmtSosit(int error)
{
	if (error || m_hds_pmt_rezerva == -1)
		return;
	m_no_pat_entry_delay->stop();
	eDebug("PMT received on the remembered pid %04x (SID missing from PAT)", m_hds_pmt_rezerva);
}

/* PMT0412A: remembered PMT PID of the service (cPMTPID, written by PATready at a good PAT and by scan), good for
   reading PMT when PAT does not have the SID: only on a real channel (not files, not timeshift), between 0x0010 and
   0x1FFE, with setting on (factory Yes). It is asked only when PAT does not have the SID. */
int eDVBServicePMTHandler::pidPmtRezerva()
{
	if (!m_service || m_pvr_channel)
		return -1;
	int pid = m_service->getCacheEntry(eDVBService::cPMTPID);
	if (pid < 0x10 || pid > 0x1FFE)
		return -1;
	std::string setare;
	if (!ePythonConfigQuery::getConfigValue("config.usage.hds_pmt_din_memorie", setare) && setare == "False")
		return -1;
	return pid;
}

void eDVBServicePMTHandler::PATready(int)
{
	ePtr<eTable<ProgramAssociationSection> > ptr;
	int hds_pat_rezultat = m_PAT.getCurrent(ptr);
	bool hds_pat_nou = jurnalPat(this, hds_pat_rezultat ? 0 : ptr.operator->(), m_reference.getServiceID().get());
	if (!hds_pat_rezultat)
	{
		int service_id_single = -1;
		int pmtpid_single = -1;
		int pmtpid = -1;
		int cnt=0;
		std::vector<ProgramAssociationSection*>::const_iterator i;
		for (i = ptr->getSections().begin(); pmtpid == -1 && i != ptr->getSections().end(); ++i)
		{
			const ProgramAssociationSection &pat = **i;
			ProgramAssociationConstIterator program;
			for (program = pat.getPrograms()->begin(); pmtpid == -1 && program != pat.getPrograms()->end(); ++program)
			{
				++cnt;
				if (eServiceID((*program)->getProgramNumber()) == m_reference.getServiceID())
					pmtpid = (*program)->getProgramMapPid();
				if (cnt == 1 && pmtpid_single == -1 && pmtpid == -1)
				{
					pmtpid_single = (*program)->getProgramMapPid();
					service_id_single = (*program)->getProgramNumber();
				}
				else
					pmtpid_single = service_id_single = -1;
			}
		}
		bool hds_alt_serviciu = false;
		if (pmtpid_single != -1) // only one PAT entry .. and not valid pmtpid found
		{
			if (hds_pat_nou)
				eDebug("use single pat entry!");
			m_reference.setServiceID(eServiceID(service_id_single));
			pmtpid = pmtpid_single;
			hds_alt_serviciu = true;
		}
		/* PMT started on signal on the remembered PID (pornesteTabele): only the first PAT after tuning
		   verifies it; later PAT updates proceed as before */
		int hds_devreme = m_hds_pmt_devreme;
		m_hds_pmt_devreme = -1;
		int hds_rezerva_veche = m_hds_pmt_rezerva;
		/* PMT0412A: PAT without SID (and without the single entry above): remembered PID, only now; a good PAT
		   asks nothing extra */
		int hds_rezerva = pmtpid == -1 ? pidPmtRezerva() : -1;
		if (pmtpid == -1 && hds_rezerva != -1) {
			m_hds_pmt_rezerva = hds_rezerva;
			if (hds_rezerva_veche == hds_rezerva)
			{
				if (hds_pat_nou)
					eDebug("SID %04x still missing from PAT, PMT stays on the remembered pid %04x", m_reference.getServiceID().get(), hds_rezerva);
			}
			else
			{
				eDebug("SID %04x missing from PAT, PMT from the remembered pid %04x", m_reference.getServiceID().get(), hds_rezerva);
				if (hds_devreme != hds_rezerva)
					m_PMT.begin(eApp, eDVBPMTSpec(hds_rezerva, m_reference.getServiceID().get()), m_demux);
				/* PMT not yet arrived: after one second without it, "service missing from PAT", as before (filter remains
				   started: a PMT arrived later starts the channel) */
				ePtr<eTable<ProgramMapSection> > hds_pmt;
				if (m_PMT.getCurrent(hds_pmt))
					m_no_pat_entry_delay->start(1000, true);
			}
		}
		else if (pmtpid == -1) {
			if (hds_pat_nou)
				eDebug("no PAT entry found.. start delay");
			m_hds_pmt_rezerva = -1;
			if (hds_devreme != -1 || hds_rezerva_veche != -1)
				m_PMT.stop(); /* as before: without PMT started, "service missing from PAT" after one second */
			m_no_pat_entry_delay->start(1000, true);
		}
		else {
			if (hds_pat_nou)
				eDebug("use pmtpid %04x for service_id %04x", pmtpid, m_reference.getServiceID().get());
			m_no_pat_entry_delay->stop();
			m_hds_pmt_rezerva = -1;
			/* remembered PMT PID for the next zap (and in lamedb, "c:19", with other PIDs) */
			if (m_service && !m_pvr_channel && !hds_alt_serviciu &&
				m_service->getCacheEntry(eDVBService::cPMTPID) != pmtpid)
				m_service->setCacheEntry(eDVBService::cPMTPID, pmtpid);
			if ((hds_devreme == pmtpid || hds_rezerva_veche == pmtpid) && !hds_alt_serviciu)
			{
				if (hds_pat_nou)
					eDebug("PMT pid %04x already started from the remembered PID", pmtpid);
			}
			else
				m_PMT.begin(eApp, eDVBPMTSpec(pmtpid, m_reference.getServiceID().get()), m_demux);
			if (m_pvr_init)
				m_pvr_init->advance(eFilePushStartup::pmt, pmtpid);
		}
	} else
		serviceEvent(eventNoPAT);
}

PyObject *eDVBServicePMTHandler::getCaIds(bool pair)
{
	ePyObject ret;

	program prog;

	if ( !getProgramInfo(prog) )
	{
		if (pair)
		{
			int cnt=prog.caids.size();
			if (cnt)
			{
				ret=PyList_New(cnt);
				std::list<program::capid_pair>::iterator it(prog.caids.begin());
				while(cnt--)
				{
					ePyObject tuple = PyTuple_New(2);
					PyTuple_SET_ITEM(tuple, 0, PyLong_FromLong(it->caid));
					PyTuple_SET_ITEM(tuple, 1, PyLong_FromLong((it++)->capid));
					PyList_SET_ITEM(ret, cnt, tuple);
				}
			}
		}
		else
		{
			std::set<program::capid_pair> set(prog.caids.begin(), prog.caids.end());
			std::set<program::capid_pair>::iterator it(set.begin());
			int cnt=set.size();
			ret=PyList_New(cnt);
			while(cnt--)
				PyList_SET_ITEM(ret, cnt, PyLong_FromLong((it++)->caid));
		}
	}

	return ret ? (PyObject*)ret : (PyObject*)PyList_New(0);
}

int eDVBServicePMTHandler::getProgramInfo(program &program)
{
	ePtr<eTable<ProgramMapSection> > ptr;
	/* remembered audio track (at most one, in any format: lib/dvb/db.cpp, getCachedAudio) and its type */
	int cached_apid = -1, cached_apid_type = -1;
	int cached_vpid = -1;
	int cached_tpid = -1;
	int ret = -1;

	program.videoStreams.clear();
	program.audioStreams.clear();
	program.pcrPid = -1;
	program.pmtPid = -1;
	program.textPid = -1;
	program.aitPid = -1;
	program.pisteNecunoscute.clear();

	int first_ac3 = -1;
	program.defaultAudioStream = 0;
	audioStream *prev_audio = 0;

	if ( m_service && !m_service->cacheEmpty() )
	{
		cached_vpid = m_service->getCacheEntry(eDVBService::cVPID);
		cached_apid = m_service->getCachedAudio(cached_apid_type);
		cached_tpid = m_service->getCacheEntry(eDVBService::cTPID);
	}

	if ( ((m_service && m_service->usePMT()) || !m_service) && !m_PMT.getCurrent(ptr))
	{
		if (m_have_cached_program)
		{
			program = m_cached_program;
			ret = 0;
		}
		else
		{
			eDVBTableSpec table_spec;
			ptr->getSpec(table_spec);
			program.pmtPid = table_spec.pid < 0x1fff ? table_spec.pid : -1;
			program.aitPid = 0;
			int ait_fel = 0;  /* chosen AIT track: 2 with type 0x0010, 1 without any type in 0x6F */
			std::vector<ProgramMapSection*>::const_iterator i;
			for (i = ptr->getSections().begin(); i != ptr->getSections().end(); ++i)
			{
				const ProgramMapSection &pmt = **i;
				int is_hdmv = 0;

				program.pcrPid = pmt.getPcrPid();

				for (DescriptorConstIterator desc = pmt.getDescriptors()->begin();
					desc != pmt.getDescriptors()->end(); ++desc)
				{
					if ((*desc)->getTag() == CA_DESCRIPTOR)
					{
						CaDescriptor *descr = (CaDescriptor*)(*desc);
						program::capid_pair pair;
						pair.caid = descr->getCaSystemId();
						pair.capid = descr->getCaPid();
						program.caids.push_back(pair);
					}
					else if ((*desc)->getTag() == REGISTRATION_DESCRIPTOR)
					{
						RegistrationDescriptor *d = (RegistrationDescriptor*)(*desc);
						if (d->getFormatIdentifier() == 0x48444d56) // HDMV
							is_hdmv = 1;
					}
				}

				ElementaryStreamInfoConstIterator es;
				for (es = pmt.getEsInfo()->begin(); es != pmt.getEsInfo()->end(); ++es)
				{
					int isaudio = 0, isvideo = 0, issubtitle = 0, forced_video = 0, forced_audio = 0, isteletext = 0;
					int streamtype = (*es)->getType();
					videoStream video;
					audioStream audio;
					audio.component_tag=video.component_tag=-1;
					video.type = videoStream::vtMPEG2;
					audio.type = audioStream::atMPEG;
					audio.rdsPid = -1;

					/* HbbTV AIT put by the station on a track with another stream_type (0x00 reserved, private): taken only when
					   the track has application_signalling_descriptor with type 0x0010; an audio or video track does not have it */
					bool ait_alt_tip = false;
					if (streamtype == 0x00 || streamtype == 0x06 || streamtype >= 0x80)
					{
						for (DescriptorConstIterator desc = (*es)->getDescriptors()->begin();
							desc != (*es)->getDescriptors()->end() && !ait_alt_tip; ++desc)
						{
							if ((*desc)->getTag() != APPLICATION_SIGNALLING_DESCRIPTOR)
								continue;
							const ApplicationSignallingList *tipuri =
								((ApplicationSignallingDescriptor*)*desc)->getApplicationSignallings();
							for (ApplicationSignallingConstIterator t = tipuri->begin(); t != tipuri->end(); ++t)
							{
								if (((*t)->getApplicationType() & 0x7FFF) == 0x0010)
									ait_alt_tip = true;
							}
						}
					}

					if (streamtype == 0x05 || ait_alt_tip)
					{
						/* AIT (ETSI TS 102 809 ch. 5.3.5): private sections with application_signalling_descriptor (0x6F);
						   HbbTV when descriptor has type 0x0010. An empty 0x6F does not reach here (libdvbsi++ discards
						   it), so a 0x05 track without any type is taken as a possible AIT, after the one with 0x0010;
						   AIT filter (updateAIT) requests table_id_extension 0x0010 anyway. */
						int fel = 1;
						for (DescriptorConstIterator desc = (*es)->getDescriptors()->begin();
							desc != (*es)->getDescriptors()->end(); ++desc)
						{
							if ((*desc)->getTag() != APPLICATION_SIGNALLING_DESCRIPTOR)
								continue;
							const ApplicationSignallingList *tipuri =
								((ApplicationSignallingDescriptor*)*desc)->getApplicationSignallings();
							for (ApplicationSignallingConstIterator t = tipuri->begin(); t != tipuri->end(); ++t)
							{
								if (((*t)->getApplicationType() & 0x7FFF) == 0x0010)
									fel = 2;
								else if (fel == 1)
									fel = 0;
							}
						}
						if (fel > ait_fel)
						{
							ait_fel = fel;
							program.aitPid = (*es)->getPid();
						}
						continue;
					}

#if HAVE_HDS_PCDEC
					/* RBX2212A: HK1 RBOX R1 has no H.265 decoder that the kernel can use and the processor cannot follow it: the
					   track stays among the unknown ones, for the message with the format name; the sound plays */
					if ((streamtype == 0x24 || streamtype == 0x27) && !hdsPcDecodeaza(videoStream::vtH265_HEVC))
						streamtype = -1;
#endif
					switch (streamtype)
					{
					case 0x1b: // AVC Video Stream (MPEG4 H264)
						video.type = videoStream::vtMPEG4_H264;
						isvideo = 1;
						//break; fall through !!!
					case 0x24: // H.265 HEVC
					case 0x27: // H.265 HEVC temporal video sub-bitstream
						if (!isvideo)
						{
							video.type = videoStream::vtH265_HEVC;
							isvideo = 1;
						}
						//break; fall through (to 0x02, which sets forced_video)
					case 0x42: // AVS / AVS+ (GB/T 20090.2): board decoder AVS type (16, table from showiframe)
						if (!isvideo)
						{
							video.type = videoStream::vtCAVS;
							isvideo = 1;
						}
						//break; fall through (to 0x02, which sets forced_video, then CA descriptors and language)
					case 0x10: // MPEG 4 Part 2
						if (!isvideo)
						{
							video.type = videoStream::vtMPEG4_Part2;
							isvideo = 1;
						}
						//break; fall through !!!
					case 0x01: // MPEG 1 video
						if (!isvideo)
							video.type = videoStream::vtMPEG1;
						//break; fall through !!!
					case 0x02: // MPEG 2 video
						isvideo = 1;
						forced_video = 1;
						//break; fall through !!!
					case 0x03: // MPEG 1 audio
					case 0x04: // MPEG 2 audio:
						if (!isvideo) {
							isaudio = 1;
							forced_audio = 1;
						}
						//break; fall through !!!
					case 0x0f: // MPEG 2 AAC
						if (!isvideo && !isaudio)
						{
							isaudio = 1;
							audio.type = audioStream::atAAC;
							forced_audio = 1;
						}
						//break; fall through !!!
					case 0x11: // MPEG 4 AAC
						if (!isvideo && !isaudio)
						{
							isaudio = 1;
							audio.type = audioStream::atAACHE;
							forced_audio = 1;
						}
						//break; fall through
					case 0x84: // DDP (bluray)
					case 0x87: // DDP (ATSC)
						if (!isvideo && !isaudio)
						{
							isaudio = 1;
							audio.type = audioStream::atDDP;
						}
						//break; fall through
					case 0x80: // user private ... but bluray LPCM
					case 0xA0: // bluray secondary LPCM
						if (!isvideo && !isaudio && is_hdmv)
						{
							isaudio = 1;
							audio.type = audioStream::atLPCM;
						}
					case 0x81: // AC3: ATSC/SCTE (North America) and bluray
					case 0xA1: // bluray secondary AC3
						/* HDSatelit (0.7.5, TC308, LinuxSat 164155: feeds on 101W without audio): 0x81 is AC3 and without
						   HDMV and without AC3 descriptor (0x6A) or the 'AC-3' recording one, as in enigma2 OE-Alliance
						   (lib/dvb/pmtparse.cpp). Before, the stream reached unknown tracks: 0 audio tracks, no audio
						   until the AC3 PID manually put in lamedb. The descriptors below can still specify the type. Only 0x81
						   itself: 0x80 (LPCM on bluray, DigiCipher II video on American feeds) falls here too and remains
						   as it was. */
						if (!isvideo && !isaudio && (is_hdmv || streamtype == 0x81))
						{
							isaudio = 1;
							audio.type = audioStream::atAC3;
						}
					case 0x82: // bluray DTS (dvb user private...)
					case 0xA2: // bluray secondary DTS
						if (!isvideo && !isaudio && is_hdmv)
						{
							isaudio = 1;
							audio.type = audioStream::atDTS;
						}
					case 0x86: // bluray DTS-HD (dvb user private...)
					case 0xA6: // bluray secondary DTS-HD
						if (!isvideo && !isaudio && is_hdmv)
						{
							isaudio = 1;
							audio.type = audioStream::atDTSHD;
						}
					case 0x06: // PES Private
					case 0xEA: // TS_PSI_ST_SMPTE_VC1
					{
						int num_descriptors = 0;
						/* HDSatelit (0.7.5, TC308, 101W): ATSC A/52 descriptors in the track loop, AC-3 (label 0x81) and E-AC-3
						   (0xCC), on a 0x06/0x81/0x87 stream that does not have the DVB AC3 descriptor (0x6A) or 'AC-3'. On DVB
						   0x80-0xFE are private operator labels, so they are taken only when the track does not
						   have private_data_specifier (0x5F, searched before: descriptor order is not fixed). OE-Alliance does
						   not read them at all (stream remains unknown, no audio). */
						bool hds_atsc = (streamtype == 0x06 || streamtype == 0x81 || streamtype == 0x87);
						for (DescriptorConstIterator desc = (*es)->getDescriptors()->begin();
							hds_atsc && desc != (*es)->getDescriptors()->end(); ++desc)
						{
							if ((*desc)->getTag() == 0x5F) // private_data_specifier
								hds_atsc = false;
						}
						for (DescriptorConstIterator desc = (*es)->getDescriptors()->begin();
							desc != (*es)->getDescriptors()->end(); ++desc)
						{
							uint8_t tag = (*desc)->getTag();
							/* check descriptors to get the exakt stream type. */
							++num_descriptors;
							if (!forced_video && !forced_audio)
							{
								switch (tag)
								{
								case 0x81: // ATSC AC-3 audio descriptor (A/52 anexa A)
									if (hds_atsc && !isvideo && streamtype != 0x87)
									{
										isaudio = 1;
										audio.type = audioStream::atAC3;
									}
									break;
								case 0xCC: // ATSC E-AC-3 audio descriptor (A/52 anexa G)
									if (hds_atsc && !isvideo)
									{
										isaudio = 1;
										audio.type = audioStream::atDDP;
									}
									break;
								case AUDIO_STREAM_DESCRIPTOR:
									isaudio = 1;
									break;
								case VIDEO_STREAM_DESCRIPTOR:
								{
									isvideo = 1;
									VideoStreamDescriptor *d = (VideoStreamDescriptor*)(*desc);
									if (d->getMpeg1OnlyFlag())
										video.type = videoStream::vtMPEG1;
									break;
								}
								case SUBTITLING_DESCRIPTOR:
								{
									SubtitlingDescriptor *d = (SubtitlingDescriptor*)(*desc);
									const SubtitlingList *list = d->getSubtitlings();
									subtitleStream s;
									s.pid = (*es)->getPid();
									for (SubtitlingConstIterator it(list->begin()); it != list->end(); ++it)
									{
										s.subtitling_type = (*it)->getSubtitlingType();
										switch(s.subtitling_type)
										{
										case 0x10 ... 0x13:
										case 0x20 ... 0x23: // dvb subtitles
											break;
										default:
											eDebug("dvb subtitle %s PID %04x with wrong subtitling type (%02x)... force 0x10!!",
												s.language_code.c_str(), s.pid, s.subtitling_type);
											s.subtitling_type = 0x10;
											break;
										}
										s.composition_page_id = (*it)->getCompositionPageId();
										s.ancillary_page_id = (*it)->getAncillaryPageId();
										s.language_code = (*it)->getIso639LanguageCode();
//										eDebug("add dvb subtitle %s PID %04x, type %d, composition page %d, ancillary_page %d",
//											s.language_code.c_str(), s.pid, s.subtitling_type, s.composition_page_id, s.ancillary_page_id);
										issubtitle=1;
										program.subtitleStreams.push_back(s);
									}
									break;
								}
								case TELETEXT_DESCRIPTOR:
									if ( program.textPid == -1 || (*es)->getPid() == cached_tpid )
									{
										subtitleStream s;
										s.subtitling_type = 0x01; // EBU TELETEXT SUBTITLES
										s.pid = program.textPid = (*es)->getPid();
										TeletextDescriptor *d = (TeletextDescriptor*)(*desc);
										isteletext = 1;
										const VbiTeletextList *list = d->getVbiTeletexts();
										for (VbiTeletextConstIterator it(list->begin()); it != list->end(); ++it)
										{
											switch((*it)->getTeletextType())
											{
											case 0x02: // Teletext subtitle page
											case 0x05: // Teletext subtitle page for hearing impaired pepople
												s.language_code = (*it)->getIso639LanguageCode();
												s.teletext_page_number = (*it)->getTeletextPageNumber();
												s.teletext_magazine_number = (*it)->getTeletextMagazineNumber();
//												eDebug("add teletext subtitle %s PID %04x, page number %d, magazine number %d",
//													s.language_code.c_str(), s.pid, s.teletext_page_number, s.teletext_magazine_number);
												program.subtitleStreams.push_back(s);
												issubtitle=1;
											default:
												break;
											}
										}
									}
									break;
								case DTS_DESCRIPTOR:
									isaudio = 1;
									audio.type = audioStream::atDTS;
									break;
								case 0x2B: // TS_PSI_DT_MPEG2_AAC
									isaudio = 1;
									audio.type = audioStream::atAAC; // MPEG2-AAC
									break;
								case 0x1C: // TS_PSI_DT_MPEG4_Audio
								case AAC_DESCRIPTOR:
									isaudio = 1;
									audio.type = audioStream::atAACHE; // MPEG4-AAC
									break;
								case AC3_DESCRIPTOR:
									isaudio = 1;
									audio.type = audioStream::atAC3;
									break;
								case ENHANCED_AC3_DESCRIPTOR: // 0x7a, E-AC-3 (Dolby Digital Plus)
									isaudio = 1;
									audio.type = audioStream::atDDP;
									break;
								case REGISTRATION_DESCRIPTOR: /* some services don't have a separate AC3 descriptor */
								{
									RegistrationDescriptor *d = (RegistrationDescriptor*)(*desc);
									switch (d->getFormatIdentifier())
									{
									case 0x44545331 ... 0x44545333: // DTS1/DTS2/DTS3
										isaudio = 1;
										audio.type = audioStream::atDTS;
										break;
									case 0x41432d33: // == 'AC-3'
										isaudio = 1;
										audio.type = audioStream::atAC3;
										break;
									case 0x42535344: // == 'BSSD' (LPCM)
										isaudio = 1;
										audio.type = audioStream::atLPCM;
										break;
									case 0x56432d31: // == 'VC-1'
									{
										const AdditionalIdentificationInfoVector *vec = d->getAdditionalIdentificationInfo();
										if (vec->size() > 1 && (*vec)[0] == 0x01) // subdescriptor tag
										{
											if ((*vec)[1] >= 0x90) // profile_level
												video.type = videoStream::vtVC1; // advanced profile
											else
												video.type = videoStream::vtVC1_SM; // simple main
											isvideo = 1;
										}
										break;
									}
									case 0x48455643: // == 'HEVC'
										isvideo = 1;
										video.type = videoStream::vtH265_HEVC;
										break;
									default:
										break;
									}
									break;
								}
								case 0x28: // TS_PSI_DT_AVC
									isvideo = 1;
									video.type = videoStream::vtMPEG4_H264;
									break;
								case 0x1B: // TS_PSI_DT_MPEG4_Video
									isvideo = 1;
									video.type = videoStream::vtMPEG4_Part2;
									break;
								default:
									break;
								}
							}
							switch (tag)
							{
							case ISO_639_LANGUAGE_DESCRIPTOR:
								if (!isvideo)
								{
									int cnt=0;
									const Iso639LanguageList *languages = ((Iso639LanguageDescriptor*)*desc)->getIso639Languages();
										/* use last language code */
									for (Iso639LanguageConstIterator i(languages->begin()); i != languages->end(); ++i, ++cnt)
									{
										if (cnt == 0)
											audio.language_code = (*i)->getIso639LanguageCode();
										else
											audio.language_code += "/" + (*i)->getIso639LanguageCode();
									}
								}
								break;
							case STREAM_IDENTIFIER_DESCRIPTOR:
								audio.component_tag =
									video.component_tag =
										((StreamIdentifierDescriptor*)*desc)->getComponentTag();
								break;
							case CA_DESCRIPTOR:
							{
								CaDescriptor *descr = (CaDescriptor*)(*desc);
								program::capid_pair pair;
								pair.caid = descr->getCaSystemId();
								pair.capid = descr->getCaPid();
								program.caids.push_back(pair);
								break;
							}
							default:
								break;
							}
						}
						if (!num_descriptors && streamtype == 0x06 && prev_audio)
						{
							prev_audio->rdsPid = (*es)->getPid();
							eDebug("Rds PID %04x detected ? ! ?", prev_audio->rdsPid);
						}
						prev_audio = 0;
					}
					default:
						break;
					}
					if (isteletext && (isaudio || isvideo))
					{
						eDebug("ambiguous streamtype for PID %04x detected.. forced as teletext!", (*es)->getPid());
						continue; // continue with next PID
					}
					else if (issubtitle && (isaudio || isvideo))
						eDebug("ambiguous streamtype for PID %04x detected.. forced as subtitle!", (*es)->getPid());
					else if (isaudio && isvideo)
						eDebug("ambiguous streamtype for PID %04x detected.. forced as video!", (*es)->getPid());
					if (issubtitle) // continue with next PID
						continue;
					else if (isvideo)
					{
						video.pid = (*es)->getPid();
						if (video.pid < 0x10 || video.pid >= 0x1fff)
						{
							eDebug("[PMT] ignored reserved video PID %04x", video.pid);
							continue;
						}
						if ( !program.videoStreams.empty() && video.pid == cached_vpid )
						{
							program.videoStreams.push_back(program.videoStreams[0]);
							program.videoStreams[0] = video;
						}
						else
							program.videoStreams.push_back(video);
					}
					else if (isaudio)
					{
						audio.pid = (*es)->getPid();

							/* if we find the cached pids, this will be our default stream */
						if (cached_apid != -1 && audio.pid == cached_apid)
							program.defaultAudioStream = program.audioStreams.size();

							/* also, we need to know the first non-mpeg (i.e. "ac3"/dts/...) stream */
						if ((audio.type != audioStream::atMPEG) && ((first_ac3 == -1)
							|| (cached_apid_type != audioStream::atMPEG && cached_apid != -1 && audio.pid == cached_apid)))
							first_ac3 = program.audioStreams.size();

						program.audioStreams.push_back(audio);
						prev_audio = &program.audioStreams.back();
					}
					else
					{
						/* unknown track (AV1, H.266 VVC, AVS2, AVS3, data...): only noted, for the message with the
						   format name; never becomes a video track, so it does not reach the decoder */
						if (!isteletext && program.pisteNecunoscute.size() < program::MAX_PISTE_NECUNOSCUTE)
						{
							program::pistaNecunoscuta necunoscuta;
							necunoscuta.pid = (*es)->getPid();
							necunoscuta.stream_type = (*es)->getType();
							necunoscuta.inregistrare = 0;
							necunoscuta.nr_etichete = 0;
							for (DescriptorConstIterator desc = (*es)->getDescriptors()->begin();
								desc != (*es)->getDescriptors()->end(); ++desc)
							{
								/* track descriptor labels, only for the log row (servicedvb.cpp, updateDecoder):
								   this is how one sees immediately what the station signals (e.g., 0x81 ATSC, 0x5F) */
								if (necunoscuta.nr_etichete < program::pistaNecunoscuta::MAX_ETICHETE)
									necunoscuta.etichete[necunoscuta.nr_etichete++] = (*desc)->getTag();
								if ((*desc)->getTag() == REGISTRATION_DESCRIPTOR && !necunoscuta.inregistrare)
									necunoscuta.inregistrare = ((RegistrationDescriptor*)*desc)->getFormatIdentifier();
							}
							program.pisteNecunoscute.push_back(necunoscuta);
						}
						continue;
					}
				}
			}
			ret = 0;

			/* HDSatelit (0.7.5, TC308, 101W): the read PMT has NO recognized audio track, but the channel has one remembered
			   (lamedb c:01/c:04/..., put by human or chosen before). Then the cache track remains in the program, in
			   its way, so that audio is not lost when the PMT arrives (Toons ET: first 00b8 from cache, then PMT without
			   audio and apid -1). Only when the PMT has no audio: a channel with tracks in PMT remains exactly as before.
			   A PID that is image, teletext, subtitle, or AIT in the PMT is not taken. OE-Alliance keeps the cache
			   only with the dxNoDVB flag (PMT completely ignored); here the PMT remains used for the rest. */
			if (program.audioStreams.empty() && cached_apid != -1 && cached_apid_type != -1)
			{
				bool hds_ocupat = (cached_apid == program.textPid || cached_apid == program.aitPid);
				for (std::vector<videoStream>::const_iterator v(program.videoStreams.begin());
					!hds_ocupat && v != program.videoStreams.end(); ++v)
					hds_ocupat = (v->pid == cached_apid);
				for (std::vector<subtitleStream>::const_iterator s(program.subtitleStreams.begin());
					!hds_ocupat && s != program.subtitleStreams.end(); ++s)
					hds_ocupat = (s->pid == cached_apid);
				if (!hds_ocupat)
				{
					audioStream hds_tinut;
					hds_tinut.component_tag = -1;
					hds_tinut.type = cached_apid_type;
					hds_tinut.pid = cached_apid;
					hds_tinut.rdsPid = -1;
					program.audioStreams.push_back(hds_tinut);
					program.defaultAudioStream = 0;
					eDebug("[eDVBServicePMTHandler] PMT fara pista de sunet recunoscuta: raman pe pista tinuta minte %04x (fel %d)",
						cached_apid, cached_apid_type);
				}
			}

			/* finally some fixup: if our default audio stream is an MPEG audio stream,
			   and we have 'defaultac3' set, use the first available ac3 stream instead.
			   (note: if an ac3 audio stream was selected before, this will be also stored
			   in 'fisrt_ac3', so we don't need to worry. */
			bool defaultac3 = false;
			std::string default_ac3;

			if (!ePythonConfigQuery::getConfigValue("config.av.defaultac3", default_ac3))
				defaultac3 = default_ac3 == "True";

			if (defaultac3 && (first_ac3 != -1))
				program.defaultAudioStream = first_ac3;

			m_cached_program = program;
			m_have_cached_program = true;
		}
	} else if ( m_service && !m_service->cacheEmpty() )
	{
		/* start() may request the program after a sync agreement, without another
		   event. This path also does not start the private PID from cache alone. */
		if (purtatorDateCuPmt(m_service, m_access_usage))
			return ret;
		int cached_pcrpid = m_service->getCacheEntry(eDVBService::cPCRPID),
			vpidtype = m_service->getCacheEntry(eDVBService::cVTYPE),
			cnt=0;
		if ( vpidtype == -1 )
			vpidtype = videoStream::vtMPEG2;
		if (cached_vpid >= 0x10 && cached_vpid < 0x1fff)
		{
			videoStream s;
			s.pid = cached_vpid;
			s.type = vpidtype;
			program.videoStreams.push_back(s);
			++cnt;
		}
		/* Audio remembered in its format (MPEG, AC3, DD+, HE-AAC, AAC, DTS): starts with the image. */
		if ( cached_apid != -1 )
		{
			audioStream s;
			s.type = cached_apid_type;
			s.pid = cached_apid;
			s.rdsPid = -1;
			program.audioStreams.push_back(s);
			++cnt;
		}
		if ( cached_pcrpid != -1 )
		{
			++cnt;
			program.pcrPid = cached_pcrpid;
		}
		if ( cached_tpid != -1 )
		{
			++cnt;
			program.textPid = cached_tpid;
		}
		CAID_LIST &caids = m_service->m_ca;
		for (CAID_LIST::iterator it(caids.begin()); it != caids.end(); ++it) {
			program::capid_pair pair;
			pair.caid = *it;
			pair.capid = -1; // not known yet
			program.caids.push_back(pair);
		}
		if ( cnt )
			ret = 0;
	}
	return ret;
}

int eDVBServicePMTHandler::getChannel(eUsePtr<iDVBChannel> &channel)
{
	channel = m_channel;
	if (channel)
		return 0;
	else
		return -1;
}

int eDVBServicePMTHandler::getDataDemux(ePtr<iDVBDemux> &demux)
{
	demux = m_demux;
	if (demux)
		return 0;
	else
		return -1;
}

int eDVBServicePMTHandler::getDecodeDemux(ePtr<iDVBDemux> &demux)
{
	int ret=0;
		/* if we're using the decoding demux as data source
		   (for example in pvr playbacks), return that one. */
	if (m_use_decode_demux)
	{
		demux = m_demux;
		return ret;
	}
	
	ASSERT(m_channel); /* calling without a previous ::tune is certainly bad. */

	ret = m_channel->getDemux(demux, iDVBChannel::capDecode);
	if (!ret)
		demux->getCADemuxID(m_decode_demux_num);

	return ret;
}

int eDVBServicePMTHandler::getPVRChannel(ePtr<iDVBPVRChannel> &pvr_channel)
{
	pvr_channel = m_pvr_channel;
	if (pvr_channel)
		return 0;
	else
		return -1;
}

int eDVBServicePMTHandler::getFCCDecodeDemux(ePtr<iDVBDemux> &demux)
{
	uint8_t before = m_decode_demux_num;
	int r = getDecodeDemux(demux);
	if (r || !m_ca_servicePtr || before == m_decode_demux_num)
		return r;
	uint8_t data;
	if (!m_demux || m_demux->getCADemuxID(data) ||
		!m_ca_servicePtr->replaceDecodeDemux(this, data, before == 0xff ? data : before, m_decode_demux_num))
	{
		m_decode_demux_num = before;
		demux = 0;
		return -1;
	}
	/* Keep recording/PiP owners and their demux counts. Only this live owner's
	 * pair changed. buildCAPMT recomputes its mask, including the other owners. */
	ePtr<eTable<ProgramMapSection> > pmt;
	if (!m_PMT.getCurrent(pmt)) m_ca_servicePtr->buildCAPMT(pmt);
	return 0;
}

void eDVBServicePMTHandler::SDTScanEvent(int event)
{
	switch (event)
	{
		case eDVBScan::evtFinish:
		{
			ePtr<iDVBChannelList> db;
			if (m_resourceManager->getChannelList(db) != 0)
				eDebug("no channel list");
			else
			{
				eDVBChannelID chid;
				m_reference.getChannelID(chid);
				if (chid == m_dvb_scan->getCurrentChannelID())
				{
					/* HDSatelit (0.7.4): 'Update channel list on view' setting (config.usage.hds_actualizare_lista,
					   data/setup.xml, usage section), enabled by default. If disabled, scan results are not added to the
					   list: deleted channels do not return, and new ones appear only after a scan. Scanning continues in
					   tuneExt: the tuner calculation (lib/dvb/hdscedare.h, LIVE_USES = 2, dvb.cpp canAllocateChannel)
					   also counts its usage. Read here at the end of each scan, the setting is applied immediately;
					   a missing or unread key leaves the update enabled, as per factory settings. */
					std::string actualizare;
					bool actualizare_lista = ePythonConfigQuery::getConfigValue("config.usage.hds_actualizare_lista", actualizare) != 0
						|| actualizare != "False";
					if (actualizare_lista)
					{
						m_dvb_scan->insertInto(db, true);
						eDebug("sdt update done!");
						sdtApplied();
					}
					else
						eDebug("sdt update skipped (config.usage.hds_actualizare_lista off)");
				}
				else
					eDebug("ignore sdt update data.... incorrect transponder tuned!!!");
			}
			break;
		}

		default:
			break;
	}
}

int eDVBServicePMTHandler::tune(eServiceReferenceDVB &ref, int use_decode_demux, eCueSheet *cue, bool simulate, eDVBService *service)
{
	ePtr<iTsSource> s;
	return tuneExt(ref, use_decode_demux, s, NULL, cue, simulate, service);
}

int eDVBServicePMTHandler::tuneExt(eServiceReferenceDVB &ref, int use_decode_demux, ePtr<iTsSource> &source, const char *streaminfo_file, eCueSheet *cue, bool simulate, eDVBService *service)
{
	RESULT res=0;
	clearPvrInit();
	/* the yielding uses counted on the channel of a former tune go back before m_channel changes */
	clearYieldingUses();
	m_ca_din_memorie_trimis = false;
	m_ca_prin_ci = false;
	m_hds_pmt_devreme = -1;
	m_hds_pmt_rezerva = -1;
	m_hds_alocare = 0;
	m_reference = ref;
	m_use_decode_demux = use_decode_demux;
	m_no_pat_entry_delay->stop();
	m_hds_sdt_zap = 0;
	m_hds_sid_in_sdt = false;

		/* use given service as backup. This is used for timeshift where we want to clone the live stream using the cache, but in fact have a PVR channel */
	m_service = service;
	
		/* is this a normal (non PVR) channel? */
	if (ref.path.empty())
	{
		eDVBChannelID chid;
		ref.getChannelID(chid);
		res = m_resourceManager->allocateChannel(chid, m_channel, simulate);
		if (!simulate)
			eDebug("allocate Channel: res %d", res);

		ePtr<iDVBChannelList> db;
		if (!m_resourceManager->getChannelList(db))
			db->getService((eServiceReferenceDVB&)m_reference, m_service);

		/* "Decode later" recording is not passed to CI modules (they would decrypt it immediately). */
		if (!res && !simulate && !m_decodare_mai_tarziu)
			eDVBCIInterfaces::getInstance()->addPMTHandler(this);
	} else if (!simulate) // no simulation of playback services
	{
		if (!ref.getServiceID().get() /* incorrect sid in meta file or recordings.epl*/ )
		{
			eDVBTSTools tstools;
			bool b = source || !tstools.openFile(ref.path.c_str(), 1);
			eWarning("no .meta file found, trying to find PMT pid");
			if (source)
				tstools.setSource(source, NULL);
			if (b)
			{
				int service_id, pmt_pid;
				if (!tstools.findPMT(pmt_pid, service_id))
				{
					eDebug("PMT pid found on pid %04x, service id %d", pmt_pid, service_id);
					m_reference.setServiceID(service_id);
					m_pmt_pid = pmt_pid;
				}
			}
			else
				eWarning("no valid source to find PMT pid!");
		}
		eDebug("alloc PVR");
			/* allocate PVR */
		res = m_resourceManager->allocatePVRChannel(m_pvr_channel);
		if (res)
			eDebug("allocatePVRChannel failed!\n");
		m_channel = m_pvr_channel;
	}

	if (!simulate)
	{
		if (m_channel)
		{
			m_channel->connectStateChange(
				sigc::mem_fun(*this, &eDVBServicePMTHandler::channelStateChanged), 
				m_channelStateChanged_connection);
			m_last_channel_state = -1;
			channelStateChanged(m_channel);
	
			m_channel->connectEvent(
				sigc::mem_fun(*this, &eDVBServicePMTHandler::channelEvent), 
				m_channelEvent_connection);

			if (ref.path.empty())
			{
				m_dvb_scan = 0;
				m_dvb_scan = new eDVBScan(m_channel, true, false);
				m_dvb_scan->connectEvent(sigc::mem_fun(*this, &eDVBServicePMTHandler::SDTScanEvent), m_scan_event_connection);
			}
			updateYieldingUses();
		} else
		{
			if (res == eDVBResourceManager::errAllSourcesBusy)
				serviceEvent(eventNoResources);
			else /* errChidNotFound, errNoChannelList, errChannelNotInList, errNoSourceFound */
			{
				m_hds_alocare = res;
				serviceEvent(eventMisconfiguration);
			}
			return res;
		}

		if (m_pvr_channel)
		{
			m_pvr_channel->setCueSheet(cue);

			if (m_pvr_channel->getDemux(m_pvr_demux_tmp, (!m_use_decode_demux) ? 0 : iDVBChannel::capDecode))
				eDebug("Allocating %s-decoding a demux for PVR channel failed.", m_use_decode_demux ? "" : "non-");
			else
			{
				ePtr<iTsSource> playback_source = source;
				if (!playback_source)
				{
					eRawFile *file = new eRawFile;
					playback_source = file;
					if (file->open(ref.path.c_str()) < 0)
						return -ENOENT;
				}
				/* Cached timeshift PID filters can already decode; leave that path
				   alone. Other file sources need PAT/PMT before useful playback. */
				if (!source && (!m_service || m_service->usePMT()) && !arePidTinute(m_service))
				{
					m_pvr_init_source = playback_source;
					m_pvr_init = eFilePushStartup::attach(playback_source.operator->());
				}
				res = m_pvr_channel->playSource(playback_source, source ? streaminfo_file : ref.path.c_str());
				if (res)
					clearPvrInit();
			}
		}
	}

	return res;
}

void eDVBServicePMTHandler::clearPvrInit()
{
	if (m_pvr_init)
	{
		m_pvr_init->cancel();
		eFilePushStartup::detach(m_pvr_init_source.operator->());
		m_pvr_init.reset();
		m_pvr_init_source = 0;
	}
}

void eDVBServicePMTHandler::setYieldsToZap(bool yields)
{
	m_yields_to_zap = yields;
	updateYieldingUses();
}

void eDVBServicePMTHandler::clearYieldingUses()
{
	if (m_yielding_channel)
		m_yielding_channel->addYieldingUses(-m_yielding_uses);
	m_yielding_channel = 0;
	m_yielding_uses = 0;
}

void eDVBServicePMTHandler::updateYieldingUses()
{
	/* only a tuned channel counts (not a PVR one): m_channel is then an eDVBChannel of the resource manager, held by
	   this handler as long as the count stays on it */
	eDVBChannel *channel = 0;
	int uses = 0;
	if (m_yields_to_zap && m_channel && !m_pvr_channel && m_reference.path.empty())
	{
		channel = (eDVBChannel*) &(*m_channel);
		uses = hdscedare::handlerUses(true, m_dvb_scan ? true : false);
	}
	if (channel == m_yielding_channel && uses == m_yielding_uses)
		return;
	clearYieldingUses();
	if (channel && uses)
	{
		channel->addYieldingUses(uses);
		m_yielding_channel = channel;
		m_yielding_uses = uses;
	}
}

void eDVBServicePMTHandler::free()
{
	stariJurnalPat().erase(this);
	clearPvrInit();
	m_info_live_amana = false;
	m_no_pat_entry_delay->stop();
	m_hds_sdt_zap = 0;
	m_hds_sid_in_sdt = false;
	m_hds_pmt_devreme = -1;
	m_hds_pmt_rezerva = -1;
	m_ca_timpi_connection.disconnect();
	/* the yielding uses go back while this handler still holds the channel */
	clearYieldingUses();
	m_scan_event_connection = 0;
	m_dvb_scan = 0;

	if (m_ca_servicePtr)
	{
		int demuxes[2] = {0,0};
		uint8_t tmp;
		m_demux->getCADemuxID(tmp);
		demuxes[0]=tmp;
		if (m_decode_demux_num != 0xFF)
			demuxes[1]=m_decode_demux_num;
		else
			demuxes[1]=demuxes[0];
		ePtr<eTable<ProgramMapSection> > ptr;
		if (m_PMT.getCurrent(ptr) && m_ca_din_memorie_trimis)
		{
			/* Registered from memory and started before the actual PMT: if the service remains with another owner
			   (a recording of it), the CA PMT without the TV demux is created from the remembered PMT. */
			PmtTinute::iterator it = pmtTinute().find(m_reference);
			if (it != pmtTinute().end())
				ptr = it->second;
		}
		eDVBCAService::unregister_service(m_reference, demuxes, ptr, this);
		m_ca_servicePtr = 0;
	}
	m_ca_din_memorie_trimis = false;
	m_ca_prin_ci = false;

	if (m_channel)
		eDVBCIInterfaces::getInstance()->removePMTHandler(this);

	if (m_pvr_channel)
	{
		m_pvr_channel->stopFile();
		m_pvr_channel->setCueSheet(0);
	}

	m_AIT.stop();
	m_ait_retry->stop();
	m_ait_signal->stop();
	m_ait_apps.clear();
	m_ait_pid = m_ait_version = -1;

	m_PMT.stop();
	m_PAT.stop();
	m_service = 0;
	/* References keep the channel alive even after clearing m_channel. */
	m_channelStateChanged_connection = 0;
	m_channelEvent_connection = 0;
	m_channel = 0;
	m_pvr_channel = 0;
	m_demux = 0;
	m_pvr_demux_tmp = 0;
	m_decode_demux_num = 0xFF;
}

void eDVBServicePMTHandler::updateAIT()
{
	if (!m_ait_wanted)
	{
		/* Cancel deferred updates as well as the current and next table. */
		if (m_ait_pid >= 0 || m_ait_version >= 0)
		{
			m_AIT.stop();
			m_ait_retry->stop();
			m_ait_signal->stop();
			m_ait_apps.clear();
			m_ait_pid = m_ait_version = -1;
		}
		return;
	}
	if (!m_demux)
		return;
	program p;
	int pid = 0;
	if (!getProgramInfo(p) && p.aitPid > 0)
		pid = p.aitPid;
	if (pid == m_ait_pid)
		return; /* Same PID (even with a new PMT version): the table tracks AIT versions automatically. */
	bool aveam = m_ait_version >= 0;
	m_AIT.stop();
	m_ait_retry->stop();
	m_ait_apps.clear();
	m_ait_version = -1;
	m_ait_pid = pid;
	if (pid > 0)
	{
		eDebug("[eDVBServicePMTHandler] AIT HbbTV pe PID %04x", pid);
		m_AIT.begin(eApp, eDVBAITSpec(pid), m_demux);
	}
	if (aveam)
		m_ait_signal->start(0, true);
}

void eDVBServicePMTHandler::AITready(int error)
{
	if (!m_ait_wanted || m_ait_pid <= 0)
		return;
	if (error)
	{
		/* Comes only on the first read (eAUTable): no full table; again as long as the PID remains the same. */
		eDebug("[eDVBServicePMTHandler] AIT necitit pe PID %04x, din nou peste 5 s", m_ait_pid);
		m_ait_retry->start(5000, true);
		return;
	}
	ePtr<eTable<eHdsAitSection> > ptr;
	if (m_AIT.getCurrent(ptr))
		return;
	std::vector<hdsait::Aplicatie> apps;
	int version = -1;
	std::vector<eHdsAitSection*> &sections = ptr->getSections();
	for (std::vector<eHdsAitSection*>::const_iterator i = sections.begin(); i != sections.end(); ++i)
	{
		if (!*i)
			continue;
		if ((*i)->eroare() != hdsait::BUN)
		{
			eDebug("[eDVBServicePMTHandler] AIT pe PID %04x: sectiune stricata (%d)", m_ait_pid, (*i)->eroare());
			continue;
		}
		const hdsait::Sectiune &s = (*i)->sectiune();
		if (s.tip != hdsait::TIP_HBBTV || s.test)
			continue;
		if (version < 0)
			version = s.versiune;
		for (size_t k = 0; k < s.aplicatii.size() && apps.size() < hdsait::MAX_APLICATII; ++k)
			apps.push_back(s.aplicatii[k]);
	}
	m_ait_apps.swap(apps);
	m_ait_version = version;
	eDebug("[eDVBServicePMTHandler] AIT v%d pe PID %04x: %d aplicatii", version, m_ait_pid, (int)m_ait_apps.size());
	for (size_t k = 0; k < m_ait_apps.size(); ++k)
	{
		const hdsait::Aplicatie &a = m_ait_apps[k];
		std::string adresa;
		for (size_t t = 0; t < a.transporturi.size() && adresa.empty(); ++t)
			if (a.transporturi[t].protocol == hdsait::PROTOCOL_HTTP && !a.transporturi[t].adrese.empty())
				adresa = a.transporturi[t].adrese[0] + a.cale;
		eDebug("[eDVBServicePMTHandler]   %08x/%04x cod %u prioritate %d transporturi %d %s", (unsigned)a.org, a.id,
			a.cod, a.prioritate, (int)a.transporturi.size(), adresa.c_str());
	}
	m_ait_signal->start(0, true);
}

void eDVBServicePMTHandler::AITretry()
{
	if (m_ait_wanted && m_demux && m_ait_pid > 0)
		m_AIT.begin(eApp, eDVBAITSpec(m_ait_pid), m_demux);
}

void eDVBServicePMTHandler::AITsignal()
{
	/* Listeners can stop playback. Only notify from the main loop. */
	if (m_ait_wanted)
		serviceEvent(eventHBBTVInfo);
}

CAServiceMap eDVBCAService::exist;
ChannelMap eDVBCAService::exist_channels;
ePtr<eConnection> eDVBCAService::m_chanAddedConn;

eDVBCAService::eDVBCAService()
	:m_buffer(512), m_prev_build_hash(0), m_sendstate(0), m_retryTimer(eTimer::create(eApp)), m_id(0), m_version(-1)
{
	memset(m_used_demux, 0xFF, sizeof(m_used_demux));
	CONNECT(m_retryTimer->timeout, eDVBCAService::sendCAPMT);
	Connect();
}

eDVBCAService::~eDVBCAService()
{
	eDebug("[eDVBCAService] free service %s", m_service.toString().c_str());
	::close(m_sock);
}

// begin static methods
RESULT eDVBCAService::register_service( const eServiceReferenceDVB &ref, int demux_nums[2], eDVBCAService *&caservice, const void *owner, uint32_t usage )
{
	CAServiceMap::iterator it = exist.find(ref);
	eDVBCAService *service = it != exist.end() ? it->second : 0;
	int loops = demux_nums[0] != demux_nums[1] ? 2 : 1;
	/* Each registration holds its own pair, including demuxes used by other owners. Refusal
	   keeps the registry and the received pointer, without partial registration. */
	if (service)
	{
		int free_slots = 0;
		for (unsigned int i = 0; i < sizeof(service->m_used_demux); ++i)
			if (service->m_used_demux[i] == 0xFF)
				++free_slots;
		if (free_slots < loops)
		{
			eDebug("[eDVBCAService] no more demux slots free for service %s!!", ref.toString().c_str());
			return -1;
		}
	}
	if ( it != exist.end() )
		caservice = it->second;
	else
	{
		caservice = (exist[ref]=new eDVBCAService());
		caservice->m_service = ref;
		if (eDVBCAHandler::getInstance())
			caservice->m_id = eDVBCAHandler::getInstance()->serviceId(ref);
		eDebug("[eDVBCAService] new service %s (id %u)", ref.toString().c_str(), caservice->m_id);
	}
	caservice->m_access_uses[owner] = usage;
	for (int i=0; i < loops; ++i)
	{
// search free demux entry
		int iter=0, max_demux_slots = sizeof(caservice->m_used_demux);

		while ( iter < max_demux_slots && caservice->m_used_demux[iter] != 0xFF )
			++iter;

		if ( iter < max_demux_slots )
		{
			caservice->m_used_demux[iter] = demux_nums[i] & 0xFF;
			eDebug("[eDVBCAService] add demux %d to slot %d service %s", caservice->m_used_demux[iter], iter, ref.toString().c_str());
		}
		else
		{
			eDebug("[eDVBCAService] no more demux slots free for service %s!!", ref.toString().c_str());
			return -1;
		}
	}
	if (eDVBCAHandler::getInstance())
		eDVBCAHandler::getInstance()->serviceRegistered();
	return 0;
}

bool eDVBCAService::replaceDecodeDemux(const void *owner, int data, int before, int after)
{
	if (!owner || m_access_uses.find(owner) == m_access_uses.end()) return false;
	return hdscademux::replace(m_used_demux, sizeof(m_used_demux), data, before, after);
}

RESULT eDVBCAService::unregister_service( const eServiceReferenceDVB &ref, int demux_nums[2], eTable<ProgramMapSection> *ptr, const void *owner )
{
	CAServiceMap::iterator it = exist.find(ref);
	if ( it == exist.end() )
	{
		eDebug("[eDVBCAService] try to unregister non registered %s", ref.toString().c_str());
		return -1;
	}
	else
	{
		eDVBCAService *caservice = it->second;
		caservice->m_access_uses.erase(owner);
		int loops = demux_nums[0] != demux_nums[1] ? 2 : 1;
		for (int i=0; i < loops; ++i)
		{
			bool freed = false;
			int iter = 0,
				used_demux_slots = 0,
				/* CAS2 (0.8.0): m_used_demux is uint8_t[32]; /sizeof(int) looked at 8 slots only, so a slot after the 8th was
				   never freed and a service still in use (recordings, streams, PiP of one channel) could be removed */
				max_demux_slots = sizeof(caservice->m_used_demux);
			while ( iter < max_demux_slots )
			{
				if ( caservice->m_used_demux[iter] != 0xFF )
				{
					if ( !freed && caservice->m_used_demux[iter] == demux_nums[i] )
					{
						eDebug("[eDVBCAService] free slot %d demux %d for service %s", iter, caservice->m_used_demux[iter], caservice->m_service.toString().c_str() );
						caservice->m_used_demux[iter] = 0xFF;
						freed=true;
					}
					else
						++used_demux_slots;
				}
				++iter;
			}
			if (!freed)
				eDebug("[eDVBCAService] couldn't free demux slot for demux %d", demux_nums[i]);
			if (i || loops == 1)
			{
				if (!used_demux_slots)  // no more used.. so we remove it
				{
					eDVBCAHandler *h = eDVBCAHandler::getInstance();
					if (h)
						h->serviceRemoved(it->second);
					delete it->second;
					exist.erase(it);
					/* the softcam connected to enigma2 gets the list without this service */
					if (h)
						h->serviceListChanged();
				}
				else
				{
					if (ptr)
						it->second->buildCAPMT(ptr);
					else
						eDebug("[eDVBCAService] can not send updated demux info");
				}
			}
		}
	}
	return 0;
}

void eDVBCAService::registerChannelCallback(eDVBResourceManager *res_mgr)
{
	res_mgr->connectChannelAdded(sigc::ptr_fun(&DVBChannelAdded), m_chanAddedConn);
}

void eDVBCAService::DVBChannelAdded(eDVBChannel *chan)
{
	if ( chan )
	{
		eDebug("[eDVBCAService] new channel %p!", chan);
		channel_data *data = new channel_data();
		data->m_channel = chan;
		data->m_prevChannelState = -1;
		data->m_dataDemux = -1;
		exist_channels[chan] = data;
		chan->connectStateChange(sigc::ptr_fun(&DVBChannelStateChanged), data->m_stateChangedConn);
	}
}

void eDVBCAService::DVBChannelStateChanged(iDVBChannel *chan)
{
	ChannelMap::iterator it =
		exist_channels.find(chan);
	if ( it != exist_channels.end() )
	{
		int state=0;
		chan->getState(state);
		if ( it->second->m_prevChannelState != state )
		{
			switch (state)
			{
				case iDVBChannel::state_ok:
				{
					eDebug("[eDVBCAService] channel %p running", chan);
					break;
				}
				case iDVBChannel::state_release:
				{
					eDebug("[eDVBCAService] remove channel %p", chan);
					unsigned char msg[8] = { 0x9f,0x80,0x3f,0x04,0x83,0x02,0x00,0x00 };
					msg[7] = it->second->m_dataDemux & 0xFF;
					int sock, clilen;
					struct sockaddr_un servaddr;
					memset(&servaddr, 0, sizeof(struct sockaddr_un));
					servaddr.sun_family = AF_UNIX;
					strcpy(servaddr.sun_path, "/tmp/camd.socket");
					clilen = sizeof(servaddr.sun_family) + strlen(servaddr.sun_path);
					sock = socket(PF_UNIX, SOCK_STREAM, 0);
					if (sock > -1)
					{
						connect(sock, (struct sockaddr *) &servaddr, clilen);
						fcntl(sock, F_SETFL, O_NONBLOCK);
						int val=1;
						setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &val, 4);
						if (write(sock, msg, 8) != 8)
							eDebug("[eDVBCAService] write leave transponder failed!!");
						close(sock);
					}
					exist_channels.erase(it);
					delete it->second;
					it->second=0;
					break;
				}
				default: // ignore all other events
					return;
			}
			if (it->second)
				it->second->m_prevChannelState = state;
		}
	}
}

channel_data *eDVBCAService::getChannelData(eDVBChannelID &chid)
{
	for (ChannelMap::iterator it(exist_channels.begin()); it != exist_channels.end(); ++it)
	{
		if (chid == it->second->m_channel->getChannelID())
			return it->second;
	}
	return 0;
}
// end static methods

#define CA_REPLY_DEBUG
#define MAX_LENGTH_BYTES 4
#define MIN_LENGTH_BYTES 1

void eDVBCAService::socketCB(int what)
{
	if (what & (eSocketNotifier::Read | eSocketNotifier::Priority))
	{
		char msgbuffer[4096];
		ssize_t length = read(m_sock, msgbuffer, sizeof(msgbuffer));
		if (length == -1)
		{
			if (errno != EAGAIN && errno != EINTR && errno != EBUSY)
			{
				eDebug("[eSocketMMIHandler] read (%m)");
				what |= eSocketNotifier::Error;
			}
		} else if (length == 0)
		{
			what |= eSocketNotifier::Hungup;
		} else
		{
			int len = length;
			unsigned char *data = (unsigned char*)msgbuffer;
			int clear = 1;
	// If a new message starts, then the previous message
	// should already have been processed. Otherwise the
	// previous message was incomplete and should therefore
	// be deleted.
			if ((len >= 1) && ((data[0] & 0xFF) != 0x9f))
				clear = 0;
			if ((len >= 2) && ((data[1] & 0x80) != 0x80))
				clear = 0;
			if ((len >= 3) && ((data[2] & 0x80) != 0x00))
				clear = 0;
			if (clear)
			{
				m_buffer.clear();
#ifdef CA_REPLY_DEBUG
				eDebug("clear buffer");
#endif
			}
#ifdef CA_REPLY_DEBUG
			eDebug("Put to buffer:");
			for (int i=0; i < len; ++i)
				eDebugNoNewLine("%02x ", data[i]);
			eDebug("\n--------");
#endif
			m_buffer.write( data, len );

			while ( m_buffer.size() >= (3 + MIN_LENGTH_BYTES) )
			{
				unsigned char tmp[3+MAX_LENGTH_BYTES];
				m_buffer.peek(tmp, 3+MIN_LENGTH_BYTES);
				if (((tmp[0] & 0xFF) != 0x9f) || ((tmp[1] & 0x80) != 0x80) || ((tmp[2] & 0x80) != 0x00))
				{
					m_buffer.skip(1);
#ifdef CA_REPLY_DEBUG
					eDebug("skip %02x", tmp[0]);
#endif
					continue;
				}
				if (tmp[3] & 0x80)
				{
					int peekLength = (tmp[3] & 0x7f) + 4;
					if (m_buffer.size() < peekLength)
						continue;
					m_buffer.peek(tmp, peekLength);
				}
				int size=0;
				int LengthBytes=eDVBCISession::parseLengthField(tmp+3, size);
				int messageLength = 3+LengthBytes+size;
				if ( m_buffer.size() >= messageLength )
				{
					unsigned char dest[messageLength];
					m_buffer.read(dest, messageLength);
#ifdef CA_REPLY_DEBUG
					eDebug("dump ca reply:");
					for (int i=0; i < messageLength; ++i)
						eDebugNoNewLine("%02x ", dest[i]);
					eDebug("\n--------");
#endif
//					/*emit*/ mmi_progress(0, dest, (const void*)(dest+3+LengthBytes), messageLength-3-LengthBytes);
				}
			}
		}
	}
	if (what & eSocketNotifier::Hungup) {
		/*eDebug("[eDVBCAService] connection closed")*/;
		m_sendstate=1;
		sendCAPMT();
	}
	if (what & eSocketNotifier::Error)
		eDebug("[eDVBCAService] connection error");
}

void eDVBCAService::Connect()
{
	m_sn=0;
	memset(&m_servaddr, 0, sizeof(struct sockaddr_un));
	m_servaddr.sun_family = AF_UNIX;
	strcpy(m_servaddr.sun_path, "/tmp/camd.socket");
	m_clilen = sizeof(m_servaddr.sun_family) + strlen(m_servaddr.sun_path);
	m_sock = socket(PF_UNIX, SOCK_STREAM, 0);
	if (m_sock != -1)
	{
		if (!connect(m_sock, (struct sockaddr *) &m_servaddr, m_clilen))
		{
			int val=1;
			fcntl(m_sock, F_SETFL, O_NONBLOCK);
			setsockopt(m_sock, SOL_SOCKET, SO_REUSEADDR, &val, 4);
			m_sn = eSocketNotifier::create(eApp, m_sock,
				eSocketNotifier::Read|eSocketNotifier::Priority|eSocketNotifier::Error|eSocketNotifier::Hungup);
			CONNECT(m_sn->activated, eDVBCAService::socketCB);
			
		}
//		else
//			eDebug("[eDVBCAService] connect failed %m");
	}
	else
		eDebug("[eDVBCAService] create socket failed %m");
}

uint32_t eDVBCAService::usageMask() const
{
	uint32_t mask = 0;
	for (const auto &use : m_access_uses) mask |= use.second;
	return mask;
}

void eDVBCAService::buildCAPMT(eTable<ProgramMapSection> *ptr)
{
	if (!ptr)
		return;

	eDVBTableSpec table_spec;
	ptr->getSpec(table_spec);

	int pmtpid = table_spec.pid,
		pmt_version = table_spec.version;

	uint8_t demux_mask = 0;
	int data_demux = -1;

	int iter=0, max_demux_slots = sizeof(m_used_demux);
	while ( iter < max_demux_slots )
	{
		if ( m_used_demux[iter] != 0xFF )
		{
			if ( m_used_demux[iter] > data_demux )
				data_demux = m_used_demux[iter];
			demux_mask |= (1 << m_used_demux[iter]);
		}
		++iter;
	}

	if ( data_demux == -1 )
	{
		eDebug("[eDVBCAService] no data demux found for service %s", m_service.toString().c_str() );
		return;
	}

	eDebug("demux %d mask %02x prevhash %08x", data_demux, demux_mask, m_prev_build_hash);

	unsigned int build_hash = ( pmtpid << 16);
	build_hash |= (demux_mask << 8);
	build_hash |= (pmt_version&0xFF);

	bool isUpdate = m_prev_build_hash != 0;

	std::vector<ProgramMapSection*>::const_iterator i=ptr->getSections().begin();
	if (i == ptr->getSections().end())
		return;
	{
		CaProgramMapSection capmt(*i++, m_prev_build_hash ? 0x05 /*update*/ : 0x03 /*only*/, 0x01 );

		while( i != ptr->getSections().end() )
		{
//			eDebug("append");
			capmt.append(*i++);
		}

		// add our private descriptors to capmt
		uint8_t tmp[10];

		tmp[0]=0x84;  // pmt pid
		tmp[1]=0x02;
		tmp[2]=pmtpid>>8;
		tmp[3]=pmtpid&0xFF;
		capmt.injectDescriptor(tmp, false);

		tmp[0] = 0x82; // demux
		tmp[1] = 0x02;
		tmp[2] = demux_mask;	// descramble bitmask
		tmp[3] = data_demux&0xFF; // read section data from demux number
		capmt.injectDescriptor(tmp, false);

		tmp[0] = 0x81; // dvbnamespace
		tmp[1] = 0x08;
		tmp[2] = m_service.getDVBNamespace().get()>>24;
		tmp[3]=(m_service.getDVBNamespace().get()>>16)&0xFF;
		tmp[4]=(m_service.getDVBNamespace().get()>>8)&0xFF;
		tmp[5]=m_service.getDVBNamespace().get()&0xFF;
		tmp[6]=m_service.getTransportStreamID().get()>>8;
		tmp[7]=m_service.getTransportStreamID().get()&0xFF;
		tmp[8]=m_service.getOriginalNetworkID().get()>>8;
		tmp[9]=m_service.getOriginalNetworkID().get()&0xFF;
		capmt.injectDescriptor(tmp, false);

		// The serializer has no capacity argument. Include the program command
		// and the BER header before writing to either fixed-size buffer.
		size_t body = 7;
		for (const auto *desc : *capmt.getDescriptors())
			body += 2 + desc->getLength();
		for (const auto *stream : *capmt.getEsInfo())
			body += stream->getLength();
		const size_t header = body < 128 ? 4 : body < 256 ? 5 : 6;
		if (header + body > sizeof(m_capmt))
			return;

		// A cached PMT can have the same five-bit version as the live PMT.
		// Compare the actual CA data, ignoring only list management (ONLY vs UPDATE).
		if (isUpdate && build_hash == m_prev_build_hash && usageMask() == m_previous_usage)
		{
			uint8_t candidate[sizeof(m_capmt)];
			const size_t size = capmt.writeToBuffer(candidate);
			if (!memcmp(candidate, m_capmt, header) &&
				!memcmp(candidate + header + 1, m_capmt + header + 1, size - header - 1))
				return;
			memcpy(m_capmt, candidate, size);
			eDebug("[eDVBCAService] CA PMT changed at same version %d for %s", pmt_version, m_service.toString().c_str());
		}
		else
			capmt.writeToBuffer(m_capmt);
		m_version = pmt_version;
	}

	m_prev_build_hash = build_hash;
	m_previous_usage = usageMask();

	if ( m_sendstate != 0xFFFFFFFF )
		m_sendstate=0;
	sendCAPMT();
	if (m_version >= 0 && eDVBCAHandler::getInstance())
		eDVBCAHandler::getInstance()->capmtBuilt(this, isUpdate);
}

void eDVBCAService::sendCAPMT()
{
	/* a softcam connected to enigma2 (lib/dvb/cahandler.h) gets the CA PMT there: the old path stays quiet, the same CA
	   PMT on both would start two descramblings */
	if (eDVBCAHandler::getInstance() && eDVBCAHandler::getInstance()->clientConnected())
	{
		m_retryTimer->stop();
		return;
	}
	if (m_version < 0)
		return; /* nothing built yet (the retry timer of an old connection) */

	if ( m_sendstate && m_sendstate != 0xFFFFFFFF ) // broken pipe retry
	{
		::close(m_sock);
		Connect();
	}

	int wp=0;
	if ( m_capmt[3] & 0x80 )
	{
		int i=0;
		int lenbytes = m_capmt[3] & ~0x80;
		while(i < lenbytes)
			wp = (wp << 8) | m_capmt[4 + i++];
		wp+=4;
		wp+=lenbytes;
	}
	else
	{
		wp = m_capmt[3];
		wp+=4;
	}

	if ( write(m_sock, m_capmt, wp) == wp )
	{
		if (!caPmtTrimis.empty())
			caPmtTrimis(hdsjurnal::monotonMs());
		m_sendstate=0xFFFFFFFF;
		eDebug("[eDVBCAService] send %d bytes",wp);
		eDVBChannelID chid;
		m_service.getChannelID(chid);
		channel_data *data = getChannelData(chid);
		if (data)
		{
			int lenbytes = m_capmt[3] & 0x80 ? m_capmt[3] & ~0x80 : 0;
			data->m_dataDemux = m_capmt[24+lenbytes];
		}
#if 1
		for(int i=0;i<wp;i++)
			eDebugNoNewLine("%02x ", m_capmt[i]);
		eDebug("%s", "");
#endif
	}
	else
	{
		switch(m_sendstate)
		{
			case 0xFFFFFFFF:
				++m_sendstate;
				m_retryTimer->start(0,true);
//				eDebug("[eDVBCAService] send failed .. immediate retry");
				break;
			default:
				m_retryTimer->start(5000,true);
//				eDebug("[eDVBCAService] send failed .. retry in 5 sec");
				break;
		}
		++m_sendstate;
	}
}

int eDVBCAService::capmtLength(int &lenbytes) const
{
	lenbytes = 0;
	int wp = 0;
	if (m_capmt[3] & 0x80)
	{
		lenbytes = m_capmt[3] & ~0x80;
		for (int i = 0; i < lenbytes; ++i)
			wp = (wp << 8) | m_capmt[4 + i];
	}
	else
		wp = m_capmt[3];
	return wp + 4 + lenbytes;
}

int eDVBCAService::writeCAPMTObject(ePMTClient *client, int list_management, int cmd_id)
{
	if (!client || m_version < 0)
		return -1;
	int lenbytes;
	int wp = capmtLength(lenbytes);
	if (wp <= 0 || wp > (int)sizeof(m_capmt))
		return -1;
	unsigned char buf[sizeof(m_capmt) + 5];
	buf[0] = 0xA5; /* protocol 3: message start and message id; skipped for an older protocol */
	buf[1] = m_id >> 24;
	buf[2] = m_id >> 16;
	buf[3] = m_id >> 8;
	buf[4] = m_id & 0xFF;
	memcpy(buf + 5, m_capmt, wp);
	if (list_management >= 0)
		buf[5 + 4 + lenbytes] = (unsigned char)list_management;
	/* ca_pmt_cmd_id: list_management (1), program_number (2), version (1), program_info_length (2), then the command */
	if (cmd_id >= 0)
		buf[5 + 4 + lenbytes + 6] = (unsigned char)cmd_id;
	if (client->protocolVersion() == 3)
	{
		auto object = hdsdvbapi::withUsage(buf + 5, wp, usageMask());
		if (object.empty()) return -1;
		std::vector<uint8_t> packet(buf, buf + 5);
		packet.insert(packet.end(), object.begin(), object.end());
		return client->writeCAPMTObject(reinterpret_cast<const char*>(packet.data()), object.size(),
			cmd_id == CMD_NOT_SELECTED ? 0 : m_id);
	}
	return client->writeCAPMTObject((const char*)buf, wp, cmd_id == CMD_NOT_SELECTED ? 0 : m_id);
}

bool eDVBCAService::retryLiveStartup(const void *owner)
{
	// A live startup must never reset a recording, stream or PiP sharing it.
	if (!owner || m_version < 0 || m_access_uses.size() != 1)
		return false;
	auto use = m_access_uses.find(owner);
	if (use == m_access_uses.end() || use->second != 1)
		return false;
	eDVBCAHandler *handler = eDVBCAHandler::getInstance();
	return handler && handler->retryServiceStartup(this);
}

void eDVBCAService::notifyCapmtDelivered(uint32_t id)
{
	for (const auto &entry : exist)
		if (entry.second->m_id == id) { entry.second->notifyCapmtSent(); break; }
}

void eDVBCAService::notifyCapmtSent()
{
	if (!caPmtTrimis.empty())
		caPmtTrimis(hdsjurnal::monotonMs());
}

int eDVBCAService::numberOfBuiltServices()
{
	int n = 0;
	for (CAServiceMap::const_iterator it = exist.begin(); it != exist.end(); ++it)
		if (it->second->m_version >= 0)
			++n;
	return n;
}

void eDVBCAService::builtServices(std::vector<eDVBCAService*> &services)
{
	services.clear();
	for (CAServiceMap::const_iterator it = exist.begin(); it != exist.end(); ++it)
		if (it->second->m_version >= 0)
			services.push_back(it->second);
}

int eDVBCAService::findById(uint32_t id, eServiceReferenceDVB &ref)
{
	for (CAServiceMap::const_iterator it = exist.begin(); it != exist.end(); ++it)
	{
		if (it->second->m_id == id)
		{
			ref = it->first;
			return 0;
		}
	}
	return -1;
}

void eDVBCAService::resendLegacy()
{
	for (CAServiceMap::const_iterator it = exist.begin(); it != exist.end(); ++it)
	{
		if (it->second->m_version < 0)
			continue;
		it->second->m_sendstate = 1; /* connect again */
		it->second->sendCAPMT();
	}
}

static PyObject *createTuple(int pid, const char *type)
{
	PyObject *r = PyTuple_New(2);
	PyTuple_SET_ITEM(r, 0, PyLong_FromLong(pid));
	PyTuple_SET_ITEM(r, 1, PyUnicode_FromString(type));
	return r;
}

static inline void PyList_AppendSteal(PyObject *list, PyObject *item)
{
	PyList_Append(list, item);
	Py_DECREF(item);
}

extern void PutToDict(ePyObject &dict, const char*key, ePyObject item); // defined in dvb/frontend.cpp

PyObject *eDVBServicePMTHandler::program::createPythonObject()
{
	ePyObject r = PyDict_New();
	ePyObject l = PyList_New(0);

	PyList_AppendSteal(l, createTuple(0, "pat"));

	if (pmtPid != -1)
		PyList_AppendSteal(l, createTuple(pmtPid, "pmt"));

	for (std::vector<eDVBServicePMTHandler::videoStream>::const_iterator
			i(videoStreams.begin()); 
			i != videoStreams.end(); ++i)
		PyList_AppendSteal(l, createTuple(i->pid, "video"));

	for (std::vector<eDVBServicePMTHandler::audioStream>::const_iterator
			i(audioStreams.begin()); 
			i != audioStreams.end(); ++i)
		PyList_AppendSteal(l, createTuple(i->pid, "audio"));

	for (std::vector<eDVBServicePMTHandler::subtitleStream>::const_iterator
			i(subtitleStreams.begin());
			i != subtitleStreams.end(); ++i)
		PyList_AppendSteal(l, createTuple(i->pid, "subtitle"));

	PyList_AppendSteal(l, createTuple(pcrPid, "pcr"));

	if (textPid != -1)
		PyList_AppendSteal(l, createTuple(textPid, "text"));

	PutToDict(r, "pids", l);

	return r;
}

extern void PutToDict(ePyObject &dict, const char*key, long value); // defined in dvb/frontend.cpp

static PyObject *octeti(const std::string &s)
{
	return PyBytes_FromStringAndSize(s.data(), s.size());
}

static PyObject *listaOcteti(const std::vector<std::string> &v)
{
	PyObject *l = PyList_New(0);
	for (size_t i = 0; i < v.size(); ++i)
		PyList_AppendSteal(l, octeti(v[i]));
	return l;
}

PyObject *eDVBServicePMTHandler::getHbbtvInfo()
{
	ePyObject r = PyDict_New();
	PutToDict(r, "pid", (long)m_ait_pid);
	PutToDict(r, "versiune", (long)m_ait_version);
	ePyObject l = PyList_New(0);
	for (size_t i = 0; i < m_ait_apps.size(); ++i)
	{
		const hdsait::Aplicatie &a = m_ait_apps[i];
		ePyObject d = PyDict_New();
		PutToDict(d, "org", ePyObject(PyLong_FromUnsignedLong(a.org)));
		PutToDict(d, "id", (long)a.id);
		PutToDict(d, "cod", (long)a.cod);
		PutToDict(d, "prioritate", (long)a.prioritate);
		PutToDict(d, "vizibilitate", (long)a.vizibilitate);
		PutToDict(d, "legat", (long)a.legat);
		PutToDict(d, "utilizare", (long)a.utilizare);
		PutToDict(d, "nume", ePyObject(octeti(a.nume)));
		PutToDict(d, "limba", ePyObject(octeti(a.limba)));
		PutToDict(d, "cale", ePyObject(octeti(a.cale)));
		PutToDict(d, "limite", ePyObject(listaOcteti(a.limite)));
		ePyObject profile = PyList_New(0);
		for (size_t k = 0; k < a.profile.size(); ++k)
		{
			PyObject *p = PyList_New(4);
			PyList_SET_ITEM(p, 0, PyLong_FromLong(a.profile[k].profil));
			PyList_SET_ITEM(p, 1, PyLong_FromLong(a.profile[k].major));
			PyList_SET_ITEM(p, 2, PyLong_FromLong(a.profile[k].minor));
			PyList_SET_ITEM(p, 3, PyLong_FromLong(a.profile[k].micro));
			PyList_AppendSteal(profile, p);
		}
		PutToDict(d, "profile", profile);
		ePyObject etichete = PyList_New(0);
		for (size_t k = 0; k < a.etichete.size(); ++k)
			PyList_AppendSteal(etichete, PyLong_FromLong(a.etichete[k]));
		PutToDict(d, "etichete", etichete);
		ePyObject varste = PyList_New(0);
		for (size_t k = 0; k < a.varste.size(); ++k)
		{
			PyObject *v = PyList_New(2);
			PyList_SET_ITEM(v, 0, octeti(a.varste[k].first));
			PyList_SET_ITEM(v, 1, PyLong_FromLong(a.varste[k].second));
			PyList_AppendSteal(varste, v);
		}
		PutToDict(d, "varste", varste);
		ePyObject transporturi = PyList_New(0);
		for (size_t k = 0; k < a.transporturi.size(); ++k)
		{
			const hdsait::Transport &t = a.transporturi[k];
			ePyObject x = PyDict_New();
			PutToDict(x, "protocol", (long)t.protocol);
			PutToDict(x, "eticheta", (long)t.eticheta);
			PutToDict(x, "la_distanta", (long)t.la_distanta);
			PutToDict(x, "onid", (long)t.onid);
			PutToDict(x, "tsid", (long)t.tsid);
			PutToDict(x, "sid", (long)t.sid);
			PutToDict(x, "tag", (long)t.tag);
			PutToDict(x, "adrese", ePyObject(listaOcteti(t.adrese)));
			PutToDict(x, "extensii", ePyObject(listaOcteti(t.extensii)));
			PyList_AppendSteal(transporturi, x);
		}
		PutToDict(d, "transporturi", transporturi);
		PyList_AppendSteal(l, d);
	}
	PutToDict(r, "aplicatii", l);
	return r;
}
