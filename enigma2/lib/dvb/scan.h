/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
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

/* HDSatelit: apartenenta din SDT sau BAT DVB (EN 300 468, descriptor 0x41).
   Colector independent de tuner, probat cu sectiuni PSI locale pe PC. */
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
	int pozitie = -1, mod = 0, pid = 17; /* 0 necunoscut, 1 SDT, 2 BAT */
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
				if (pas > 16) return false; // sectiune intarziata a versiunii vechi
				if (pas == 16) { lipsa = true; return false; }
			}
			t = Tabela(); t.versiune = v; t.ultima = d[7];
		}
		// O versiune noua sau o sectiune neintreaga nu lasa snapshotul vechi drept complet.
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
			// Un descriptor privat necunoscut nu devine dovada de lista completa.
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
	void stateChange(iDVBChannel *);
	ePtr<eConnection> m_stateChanged_connection;

		/* state handling */	
	RESULT nextChannel();
	
	RESULT startFilter();	
	enum { readyPAT=1, readySDT=2, readyNIT=4, readyBAT=8,
	       validPAT=16, validSDT=32, validNIT=64, validBAT=128,
	       /* VCT citit in paralel; ragaz scurt dupa tabelele obisnuite, daca inca lipseste */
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
	/* Cererea este copiata sincron la start; rezultatul nu poate fi salvat nefiltrat. */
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
	/* PMT0412A: SID -> PID-ul PMT din PAT-ul transponderului curent (ramane si dupa PMT-urile citite sau pierdute);
	   serviciile gasite il tin minte in cache (cPMTPID), pentru PAT-urile de mai tarziu fara SID */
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
	/* HDSatelit (0.8.0): descriptorul de satelit al unei intrari din NIT (actual sau al altei retele) */
	void hdsSatelitDinNit(SatelliteDeliverySystemDescriptor &d, eOriginalNetworkID onid, eTransportStreamID tsid,
		bool s2_gasit, int s2_isi, int s2_gold, bool alta_retea);
	/* HDSatelit (0.8.0, lib/dvb/hdsvct.h): numele canalelor din VCT-ul ATSC (TVCT/CVCT, PID 0x1FFB), numai la cautarea pornita
	   cu start(), nu la actualizarea listei din fundal de la zap. Cititorul brut porneste odata cu PAT-ul; VCT-ul lipsa se
	   asteapta cel mult hdsvct::RAGAZ_MS dupa celelalte tabele si PMT-uri. */
	bool m_hds_cautare;
	ePtr<iDVBSectionReader> m_hds_psip;
	long long m_hds_psip_t0; /* cand a pornit cititorul (hdsjurnal::monotonMs), pentru ora sectiunilor */
	ePtr<eConnection> m_hds_psip_conn;
	ePtr<eTimer> m_hds_vct_plafon;
	hdsvct::Colector m_hds_vct;
	/* serviciile numite din VCT -> transponderul lor n-a avut SDT la aceasta cautare (hdsvct::vctInlocuiesteInLista) */
	std::map<eServiceReferenceDVB, bool> m_hds_nume_vct;
	std::map<eServiceReferenceDVB, std::pair<int, int> > m_hds_numere_vct;
	bool m_hds_tp_cu_sdt; /* transponderul de acum a dat SDT-ul (processSDT) */
	void hdsPornestePsip();
	void hdsOpresteVct();
	void hdsSectiunePsip(const __u8 *data);
	void hdsVctPlafon();
	bool hdsAsteaptaVct();
	const hdsvct::Canal *hdsCanalVct(int sid);
	void hdsNumeleDinVct();
	/* HDSatelit (0.8.0): NIT-ul altor retele (0x41) la cautarea in retea pe satelit: cules fara asteptare (cititor brut,
	   nu intra in m_ready_all), prelucrat la sfarsitul transponderului cu regulile de pozitie ale NIT-ului actual, fara
	   indreptarea est/vest (hdsscanreguli::pozitieDinNit) */
	ePtr<iDVBSectionReader> m_hds_nit_alt;
	ePtr<eConnection> m_hds_nit_alt_conn;
	std::map<unsigned int, std::vector<__u8> > m_hds_nit_alt_sectiuni; /* (network_id << 8 | section_number) -> sectiunea */
	void hdsPornesteNitAlt();
	void hdsOpresteNitAlt();
	void hdsSectiuneNitAlt(const __u8 *data);
	void hdsNitAltaRetea();
	bool hdsStiutPentruNitAlt(iDVBFrontendParameters *feparm);
	/* AMRZ (24.11.2026): ce aduce NIT other se tine deoparte si se pune in coada abia cand lista si NIT-ul actual s-au terminat
	   (nextChannel), ca partea lor de cautare sa ramana exact ca inainte */
	std::list<std::pair<eDVBChannelID, ePtr<iDVBFrontendParameters> > > m_hds_nit_alt_amanate;
	/* NIT9 (24.11.2026): intrarile venite numai din NIT other (tinute vii aici, ca adresele sa nu se refoloseasca) si
	   descriptorul propriu al fiecarui transponder din NIT-urile actuale citite ((ONID << 16 | TSID, pozitia) -> parametrii);
	   la insertInto un transponder prins din NIT other ia descriptorul propriu sau pastreaza lista (hdsParametriNitAlt) */
	std::list<ePtr<iDVBFrontendParameters> > m_hds_din_nit_alt;
	std::map<std::pair<unsigned int, int>, eDVBFrontendParametersSatellite> m_hds_nit_propriu;
	void hdsParametriNitAlt(iDVBChannelList *db);
	/* HDSatelit (0.8.0, lib/dvb/hdsscanreguli.h): acelasi TSID si ONID pe doua transpondere prinse in aceeasi cautare
	   (namespace-ul cu frecventa numai pentru al doilea) si, la sfarsit, ns_orb pentru cel pe care lista il avea deja */
	bool hdsNamespaceLaColiziune(eDVBNamespace &ns, eOriginalNetworkID onid, eTransportStreamID tsid,
		unsigned long hash);
	bool hdsNamespaceFrecventa(const eDVBChannelID &orb, iDVBFrontendParameters *parametri, unsigned long hash,
		iDVBChannelList *db, eDVBNamespace &ales, bool &in_lista, const eDVBChannelID *elibereaza=0) const;
	bool m_hds_namespace_epuizat; /* salvarea se abandoneaza intreaga, inclusiv scanRemoveServices */
	std::map<eDVBChannelID, std::list<eDVBChannelID> > m_hds_coliziuni; /* (ns_orb, tsid, onid) -> ceilalti, pe ns_frecventa */
	std::map<eDVBChannelID, std::string> m_hds_continut; /* serviciile din SDT ale fiecarui transponder prins (SID si nume) */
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
	hdsjscan::Stare m_hds_jurnal; /* HDSatelit: jurnalul scanarii (lib/dvb/hdsjurnaltuner.h) */
	bool m_usePAT;
	bool m_scan_debug;
	ePyObject m_additional_tsid_onid_check_func;
	bool m_show_add_tsid_onid_check_failed_msg;
public:
	/* A completed scan can retain its result while releasing the tuner for another pass. */
	void releaseResources();
	eDVBScan(iDVBChannel *channel, bool usePAT=true, bool debug=true );
	~eDVBScan();

	enum {
		scanNetworkSearch = 1, scanSearchBAT = 2,
		scanRemoveServices = 4, scanDontRemoveFeeds = 8,
		scanDontRemoveUnscanned = 16,
		clearToScanOnFirstNIT = 32, scanOnlyFree = 64,
		/* HDSatelit: NIT-ul se asteapta si se pastreaza (reteaua, numerele canalelor), dar frecventele anuntate
		   nu intra in scanare; pus numai la cablu pe o frecventa (Screens/ScanerCablu.py) */
		hdsNitInformativ = 128,
		/* Components/HdsOperatoriSatelit.STEAG_OPERATOR, contract fara SWIG nou. */
		hdsDupaOperator = 256,
		/* Numai transporturi cu PAT si SDT actuale complete; separat de golire. */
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
