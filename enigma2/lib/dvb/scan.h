/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __lib_dvb_scan_h
#define __lib_dvb_scan_h

#include <dvbsi++/service_description_section.h>
#include <dvbsi++/network_information_section.h>
#include <dvbsi++/bouquet_association_section.h>
#include <dvbsi++/program_association_section.h>
#include <dvbsi++/program_map_section.h>

#include <set>
#include <map>
#include <tuple>
#include <vector>
#include <string>
#include <stdint.h>

#include <lib/dvb/idemux.h>
#include <lib/dvb/esection.h>
#include <lib/dvb/db.h>
#include <lib/dvb/hdsretea.h>
#include <lib/dvb/hdsjurnaltuner.h>
#include <lib/dvb/hdsvct.h>

class SatelliteDeliverySystemDescriptor;

/* HDSatelit: membership from DVB SDT or BAT (EN 300 468, descriptor 0x41).
   Independent tuner collector, tested with local PSI sections on PC. */
namespace hdsoperator
{
struct Tabela
{
	int versiune = -1, ultima = -1;
	std::map<int, std::vector<uint8_t> > sectiuni;
};

class Filtru
{
	std::map<int, Tabela> m_bat;
	std::set<std::tuple<int, int, int> > m_servicii;
	bool m_bat_complet = false;
public:
	int pozitie = -1, mod = 0, pid = 17; /* 0 unknown, 1 SDT, 2 BAT */
	bool catalog_complet = false, lipsa = false;
	std::set<int> onid, buchete;
	std::set<std::string> furnizori;

	static uint32_t crc(const uint8_t *d, size_t n)
	{
		uint32_t c = 0xFFFFFFFFu;
		for (size_t i = 0; i < n; ++i)
		{
			c ^= uint32_t(d[i]) << 24;
			for (int b = 0; b < 8; ++b) c = (c << 1) ^ ((c & 0x80000000u) ? 0x04C11DB7u : 0);
		}
		return c;
	}
	static int u16(const uint8_t *d) { return (d[0] << 8) | d[1]; }

	bool citesteBat(const uint8_t *d, size_t n)
	{
		if (mod != 2 || !d || n < 16 || n > 4096 || d[0] != 0x4A || (d[1] & 0xF0) != 0xF0 ||
			(size_t)(3 + (u16(d + 1) & 4095)) != n || !(d[5] & 1) || d[6] > d[7] || crc(d, n)) return false;
		int id = u16(d + 3);
		if (!buchete.count(id)) return false;
		Tabela &t = m_bat[id];
		int v = (d[5] >> 1) & 31;
		if (t.versiune != v)
		{
			if (t.versiune >= 0)
			{
				int pas = (v - t.versiune) & 31;
				if (pas > 16) return false; // delayed section of the old version
				if (pas == 16) { lipsa = true; return false; }
			}
			t = Tabela(); t.versiune = v; t.ultima = d[7];
		}
		// A new version or an incomplete section does not leave the old snapshot as complete.
		m_bat_complet = false; m_servicii.clear();
		std::set<std::tuple<int, int, int> > servicii;
		if (!serviciiBat(d, n, servicii)) { t.sectiuni.erase(d[6]); return false; }
		size_t numar = 0;
		for (const auto &b : m_bat) numar += b.second.sectiuni.size();
		if (numar >= 512 && !t.sectiuni.count(d[6])) { lipsa = true; return false; }
		if (t.ultima != d[7]) { lipsa = true; return false; }
		auto veche = t.sectiuni.find(d[6]);
		std::vector<uint8_t> noua(d, d + n);
		if (veche != t.sectiuni.end() && veche->second != noua) { lipsa = true; return false; }
		t.sectiuni[d[6]] = noua;
		m_bat_complet = false;
		m_servicii.clear();
		for (int b : buchete)
		{
			auto i = m_bat.find(b);
			if (i == m_bat.end() || i->second.sectiuni.size() != size_t(i->second.ultima + 1)) return true;
			for (const auto &s : i->second.sectiuni)
				if (!serviciiBat(s.second.data(), s.second.size(), m_servicii)) return false;
		}
		m_bat_complet = !m_servicii.empty();
		return true;
	}

	static bool serviciiBat(const uint8_t *d, size_t n, std::set<std::tuple<int, int, int> > &servicii)
	{
		size_t capat = n - 4, p = 10 + (u16(d + 8) & 4095);
		if (p + 2 > capat) return false;
		size_t sfarsit = p + 2 + (u16(d + p) & 4095);
		if (sfarsit != capat) return false;
		p += 2;
		while (p < sfarsit)
		{
			if (p + 6 > sfarsit) return false;
			int tsid = u16(d + p), onid = u16(d + p + 2);
			size_t pana = p + 6 + (u16(d + p + 4) & 4095);
			if (pana > sfarsit) return false;
			p += 6;
			bool lista = false;
			while (p < pana)
			{
				if (p + 2 > pana || p + 2 + d[p + 1] > pana) return false;
				size_t urmator = p + 2 + d[p + 1];
				if (d[p] == 0x41)
				{
					lista = true;
					if (d[p + 1] % 3) return false;
					for (size_t x = p + 2; x < urmator; x += 3)
						servicii.insert(std::make_tuple(onid, tsid, u16(d + x)));
					if (servicii.size() > 65536) return false;
				}
				p = urmator;
			}
			// An unknown private descriptor does not become proof of a complete list.
			if (!lista) return false;
		}
		return true;
	}

	bool batComplet() const { return m_bat_complet && !lipsa; }
	bool acoperite(const std::set<std::tuple<int, int, int> > &gasite) const
	{
		if (mod != 2) return true;
		for (const auto &s : m_servicii) if (!gasite.count(s)) return false;
		return batComplet();
	}
	bool accepta(int sat, int o, int t, int s, const std::string &furnizor, bool din_sdt) const
	{
		if (sat != pozitie || !din_sdt) return false;
		if (mod == 2) return batComplet() && m_servicii.count(std::make_tuple(o, t, s));
		return mod == 1 && onid.count(o) && (furnizori.empty() || furnizori.count(furnizor));
	}
	bool complet() const { return catalog_complet && !lipsa && (mod == 1 || (mod == 2 && batComplet())); }
};
} // namespace hdsoperator

struct service
{
	service(unsigned short pmtPid)
		:pmtPid(pmtPid), serviceType(0xFF), scrambled(false)
	{
	}
	unsigned short pmtPid;
	unsigned char serviceType;
	bool scrambled;
};

class eDVBScan: public sigc::trackable, public iObject
{
	DECLARE_REF(eDVBScan);
		/* chid helper functions: */
		
		/* heuristically determine if onid/tsid is valid */
	int isValidONIDTSID(int orbital_position, eOriginalNetworkID onid, eTransportStreamID tsid);
		/* build dvb namespace */
	eDVBNamespace buildNamespace(eOriginalNetworkID onid, eTransportStreamID tsid, unsigned long hash);
	
		/* scan resources */	
	eUsePtr<iDVBChannel> m_channel;
	ePtr<iDVBDemux> m_demux;
	
		/* infrastructure */
	void hdsStareTuner(iDVBChannel *);
	void stateChange(iDVBChannel *);
	ePtr<eConnection> m_stateChanged_connection;

		/* state handling */	
	// Requested pause applies only between two transports, after filter closure.
	bool m_hds_pauza_ceruta = false, m_hds_in_pauza = false, m_hds_fara_tuner = false;
	RESULT nextChannel();
	
	RESULT startFilter();	
	enum { readyPAT=1, readySDT=2, readyNIT=4, readyBAT=8,
	       validPAT=16, validSDT=32, validNIT=64, validBAT=128,
	       /* VCT read in parallel; short grace period after regular tables if still missing */
	       readyVCT=256, validVCT=512};

		/* scan state variables */
	int m_channel_state;
	int m_ready, m_ready_all;

	std::map<eDVBChannelID, ePtr<iDVBFrontendParameters> > m_new_channels;
	std::map<eDVBChannelID, ePyObjectWrapper> m_tuner_data; // data read from tuner for every new channel

	std::map<eServiceReferenceDVB, ePtr<eDVBService> > m_new_services;
	std::map<eServiceReferenceDVB, ePtr<eDVBService> >::iterator m_last_service;
		/* HDSatelit: the services of m_new_services that came from an SDT (the others were found only in PAT/PMT) */
	std::set<eServiceReferenceDVB> m_sdt_services;
	/* The request is copied synchronously at startup; the result cannot be saved unfiltered. */
	bool m_hds_operator_activ = false, m_hds_operator_final = false;
	bool m_hds_operator_acoperire_lipsa = false;
	hdsoperator::Filtru m_hds_operator;
	ePyObject m_hds_operator_stare;
	ePtr<iDVBSectionReader> m_hds_operator_bat;
	ePtr<eConnection> m_hds_operator_bat_conn;
	ePtr<eTimer> m_hds_operator_ceas;
	bool m_hds_operator_asteapta = false, m_hds_operator_timeout = false;
	bool hdsPreiaOperator();
	void hdsOperatorStare(const char *cheie, bool valoare);
	void hdsPornesteOperatorBat();
	void hdsOpresteOperatorBat();
	void hdsSectiuneOperatorBat(const __u8 *data);
	void hdsOperatorPlafon();
	bool hdsAsteaptaOperatorBat();
	void hdsFiltreazaOperator();
	bool hdsAcceptaOperator(const eServiceReferenceDVB &ref, const eDVBService &service) const;
		/* HDSatelit: what the NITs read in this scan say (network id and name, announced transponders, logical channel
		   numbers), for the result of the last scan in the web interface; nothing of it goes to the channel list.
		   NIT-ul se citeste la cautarea in retea si, numai pentru informatie, la cablu pe o frecventa
		   (hdsNitInformativ, lib/dvb/hdsretea.h). */
	hdsretea::Colector m_networks;
	std::map<iDVBFrontendParameters*, unsigned int> m_network_on_tp; /* network id of the NIT read on a tuned transponder */
	std::map<iDVBFrontendParameters*, eDVBChannelID> m_nit_chid; /* tsid/onid announced for a transponder added from a NIT */
	std::list<ePtr<iDVBFrontendParameters> > m_nit_chid_refs; /* keeps those transponders alive: the keys stay unique */
	void hdsNoteNIT();
	void hdsNoteFromNIT(const eDVBChannelID &chid, iDVBFrontendParameters *feparm);

	std::map<unsigned short, service> m_pmts_to_read;
	/* PMT0412A: SID -> PMT PID from the current transponder PAT (persists even after read or
	   lost PMTs); found services cache it (cPMTPID) for later PATs without SID */
	std::map<unsigned short, unsigned short> m_hds_pid_pmt;
	std::map<unsigned short, service>::iterator m_pmt_in_progress;
	bool m_pmt_running;
	bool m_abort_current_pmt;

	std::list<ePtr<iDVBFrontendParameters> > m_ch_toScan, m_ch_scanned, m_ch_unavailable;
	ePtr<iDVBFrontendParameters> m_ch_current;
	bool m_hds_reincercat = false;
	eDVBChannelID m_chid_current;
	eTransportStreamID m_pat_tsid;

	ePtr<eTable<ServiceDescriptionSection> > m_SDT;
	ePtr<eTable<ServiceDescriptionSection> > m_hds_previous_sdt;
	bool m_hds_sdt_retry = false;
	void hdsRestoreScanNames(iDVBChannelList *db);
	ePtr<eTable<NetworkInformationSection> > m_NIT;
	ePtr<eTable<BouquetAssociationSection> > m_BAT;
	ePtr<eTable<ProgramAssociationSection> > m_PAT;
	ePtr<eTable<ProgramMapSection> > m_PMT;

	void SDTready(int err);
	void NITready(int err);
	void BATready(int err);
	void PATready(int err);
	void PMTready(int err);

	void addKnownGoodChannel(const eDVBChannelID &chid, iDVBFrontendParameters *feparm);
	void addChannelToScan(const eDVBChannelID &chid, iDVBFrontendParameters *feparm);

	int sameChannel(iDVBFrontendParameters *ch1, iDVBFrontendParameters *ch2, bool exact=false) const;

	void channelDone();
	/* HDSatelit (0.8.0): satellite descriptor of a NIT entry (actual or other network) */
	void hdsSatelitDinNit(SatelliteDeliverySystemDescriptor &d, eOriginalNetworkID onid, eTransportStreamID tsid,
		bool s2_gasit, int s2_isi, int s2_gold, bool alta_retea);
	/* HDSatelit (0.8.0, lib/dvb/hdsvct.h): channel names from the ATSC VCT (TVCT/CVCT, PID 0x1FFB), only for searches started
	   with start(), not for background list updates from zap. The raw reader starts together with the PAT; missing VCT is
	   awaited for at most hdsvct::RAGAZ_MS after the other tables and PMTs. */
	bool m_hds_cautare;
	ePtr<iDVBSectionReader> m_hds_psip;
	long long m_hds_psip_t0; /* when the reader started (hdsjurnal::monotonMs), for section timestamps */
	ePtr<eConnection> m_hds_psip_conn;
	ePtr<eTimer> m_hds_vct_plafon;
	hdsvct::Colector m_hds_vct;
	/* named services from the VCT -> their transponder had no SDT in this search (hdsvct::vctInlocuiesteInLista) */
	std::map<eServiceReferenceDVB, bool> m_hds_nume_vct;
	std::map<eServiceReferenceDVB, std::pair<int, int> > m_hds_numere_vct;
	bool m_hds_tp_cu_sdt; /* current transponder provided the SDT (processSDT) */
	void hdsPornestePsip();
	void hdsOpresteVct();
	void hdsSectiunePsip(const __u8 *data);
	void hdsVctPlafon();
	bool hdsAsteaptaVct();
	const hdsvct::Canal *hdsCanalVct(int sid);
	void hdsNumeleDinVct();
	/* HDSatelit (0.8.0): other networks NIT (0x41) during satellite network search: collected without waiting (raw reader, does
	   not enter m_ready_all), processed at the end of the transponder using the position rules of the actual NIT, without
	   east/west correction (hdsscanreguli::pozitieDinNit) */
	ePtr<iDVBSectionReader> m_hds_nit_alt;
	ePtr<eConnection> m_hds_nit_alt_conn;
	std::map<unsigned int, std::vector<__u8> > m_hds_nit_alt_sectiuni; /* (network_id << 8 | section_number) -> section */
	void hdsPornesteNitAlt();
	void hdsOpresteNitAlt();
	void hdsSectiuneNitAlt(const __u8 *data);
	void hdsNitAltaRetea();
	bool hdsStiutPentruNitAlt(iDVBFrontendParameters *feparm);
	/* AMRZ (24.11.2026): what NIT other brings is kept aside and queued only when the list and current NIT have finished
	   (nextChannel), so their search part remains exactly as before */
	std::list<std::pair<eDVBChannelID, ePtr<iDVBFrontendParameters> > > m_hds_nit_alt_amanate;
	/* NIT9 (24.11.2026): entries coming only from NIT other (kept alive here so addresses are not reused) and the
	   own descriptor of each transponder from the read actual NITs ((ONID << 16 | TSID, position) -> parameters); at
	   insertInto a transponder caught from NIT other takes its own descriptor or keeps the list (hdsParametriNitAlt) */
	std::list<ePtr<iDVBFrontendParameters> > m_hds_din_nit_alt;
	std::map<std::pair<unsigned int, int>, eDVBFrontendParametersSatellite> m_hds_nit_propriu;
	void hdsParametriNitAlt(iDVBChannelList *db);
	/* APK2112A: puts the known 16/32APSK over what NIT cannot say (hdsscanreguli::pastreazaApsk), only on tuners that need it */
	bool hdsTineApsk(const eDVBFrontendParametersSatellite &stiut, eDVBFrontendParametersSatellite &nit) const;
	/* HDSatelit (0.8.0, lib/dvb/hdsscanreguli.h): same TSID and ONID on two transponders caught in the same search
	   (namespace with frequency only for the second) and, at the end, ns_orb for the one the list already had */
	bool hdsNamespaceLaColiziune(eDVBNamespace &ns, eOriginalNetworkID onid, eTransportStreamID tsid,
		unsigned long hash);
	bool hdsNamespaceFrecventa(const eDVBChannelID &orb, iDVBFrontendParameters *parametri, unsigned long hash,
		iDVBChannelList *db, eDVBNamespace &ales, bool &in_lista, const eDVBChannelID *elibereaza=0) const;
	bool m_hds_namespace_epuizat; /* save is abandoned entirely, including scanRemoveServices */
	std::map<eDVBChannelID, std::list<eDVBChannelID> > m_hds_coliziuni; /* (ns_orb, tsid, onid) -> others, on ns_frecventa */
	std::map<eDVBChannelID, std::string> m_hds_continut; /* services from the SDT of each caught transponder (SID and name) */
	std::string hdsContinutSdt();
	void hdsColiziuniLaSfarsit(iDVBChannelList *db);
	void hdsMutaCanal(const eDVBChannelID &din, const eDVBChannelID &spre);
	struct HdsTransportVerificat
	{
		ePtr<iDVBFrontendParameters> parametri;
		std::set<int> prezente;
	};
	std::map<eDVBChannelID, HdsTransportVerificat> m_hds_verificate;
	std::map<eServiceReferenceDVB, ePtr<eDVBService> > m_hds_servicii_vechi;
	bool m_hds_pat_complet = false, m_hds_sdt_complet = false, m_hds_scan_terminata = false;
	void hdsRetineLipsuri(eDVBNamespace ns);
	void hdsAplicaLipsuri(iDVBChannelList *db, bool fundal);
	sigc::signal<void(int)> m_event;
	RESULT processSDT(eDVBNamespace dvbnamespace, const ServiceDescriptionSection &sdt);
	
	int m_flags;
	int m_num_new_services; /* HDSatelit: services not in the channel list before this scan, -1 until insertInto */
	hdsjscan::Stare m_hds_jurnal; /* HDSatelit: scan log (lib/dvb/hdsjurnaltuner.h) */
	bool m_usePAT;
	bool m_scan_debug;
	ePyObject m_additional_tsid_onid_check_func;
	bool m_show_add_tsid_onid_check_failed_msg;
public:
	/* A completed scan can retain its result while releasing the tuner for another pass. */
	void releaseResources();
	void hdsPauza(bool da);
	bool hdsFaraTuner() const { return m_hds_fara_tuner; }
	eDVBScan(iDVBChannel *channel, bool usePAT=true, bool debug=true );
	~eDVBScan();

	enum {
		scanNetworkSearch = 1, scanSearchBAT = 2,
		scanRemoveServices = 4, scanDontRemoveFeeds = 8,
		scanDontRemoveUnscanned = 16,
		clearToScanOnFirstNIT = 32, scanOnlyFree = 64,
		/* HDSatelit: NIT is awaited and kept (network, channel numbers), but announced frequencies do not
		   enter the scan; set only for cable on a frequency (Screens/ScanerCablu.py) */
		hdsNitInformativ = 128,
		/* Components/HdsOperatoriSatelit.STEAG_OPERATOR, contract without new SWIG. */
		hdsDupaOperator = 256,
		/* Only transports with complete current PAT and SDT; separate from flushing. */
		hdsMarcareLipsuri = 512 };

	void start(const eSmartPtrList<iDVBFrontendParameters> &known_transponders, int flags);

	enum { evtUpdate, evtNewService, evtFinish, evtFail };
	RESULT connectEvent(const sigc::slot<void(int)> &event, ePtr<eConnection> &connection);
	void insertInto(iDVBChannelList *db, bool dontRemoveNewFlags=false);
	
	void getStats(int &transponders_done, int &transponders_total, int &services);
		/* HDSatelit: for the scan screen (time left, final summary) */
	int getNumUnavailable() const { return (int)m_ch_unavailable.size(); }
	int getLastServiceType();
	int getNumNewServices() const { return m_num_new_services; }
	void getLastServiceName(std::string &name);
		/* HDSatelit: read only, for the result of the last scan in the web interface. Every service read in this
		   scan, old and new: [(sid, namespace, tsid, onid, service type, name, provider, [caid], from SDT)].
		   Every transponder tried: [(system, orbital position, frequency, polarisation, symbol rate, tuned,
		   has a channel id, namespace, tsid, onid, tsid from NIT, onid from NIT, network id of the NIT read on it,
		   cable modulation)], -1 where unknown. Every network whose NIT was read: [(network id, name,
		   [private data specifiers], [(tsid, onid, system, kHz, ksymb/s, modulation, fec, orbital position,
		   polarisation, DVB-S2)], [(tsid, onid, sid, logical channel number, visible, tag, private data specifier,
		   channel list)], [(tsid, onid, tag, private data specifier, bytes)], truncated)]. Nothing is written to the
		   channel list. */
	PyObject *getFoundServices();
		/* Keys of services marked scrambled by SDT or PMT, matching fields 0..4 of getFoundServices. */
	PyObject *getScrambledServiceKeys();
	PyObject *getScannedTransponders();
	PyObject *getNetworks();
	RESULT getFrontend(ePtr<iDVBFrontend> &);
	RESULT getCurrentTransponder(ePtr<iDVBFrontendParameters> &);
	eDVBChannelID getCurrentChannelID() { return m_chid_current; }
};

#endif
