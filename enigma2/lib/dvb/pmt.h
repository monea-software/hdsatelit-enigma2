/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __lib_dvb_dvbmid_h
#define __lib_dvb_dvbmid_h

#ifndef SWIG
#include <map>
#include <string>
#include <vector>
#include <lib/base/buffer.h>
#include <lib/base/filepush.h>
#include <lib/dvb/idvb.h>
#include <lib/dvb/dvb.h>
#include <lib/dvb/idemux.h>
#include <lib/base/hdscalculator.h>
#include <lib/dvb/esection.h>
#include <lib/dvb/hdsait.h>
#include <lib/python/python.h>
#include <dvbsi++/program_map_section.h>
#include <dvbsi++/program_association_section.h>
#include <dvbsi++/service_description_section.h>

#include <sys/socket.h>
#include <sys/types.h>
#include <sys/un.h>
#include <unistd.h>
#include <fcntl.h>

class eDVBCAService;
class eDVBScan;
class ePMTClient;

struct channel_data: public sigc::trackable
{
	ePtr<eDVBChannel> m_channel;
	ePtr<eConnection> m_stateChangedConn;
	int m_prevChannelState;
	int m_dataDemux;
};

// TODO .. put all static stuff into a 'eDVBCAServiceHandler class'

typedef std::map<eServiceReferenceDVB, eDVBCAService*> CAServiceMap;
typedef std::map<iDVBChannel*, channel_data*> ChannelMap;

class eDVBCAService: public sigc::trackable
{
	eIOBuffer m_buffer;
	ePtr<eSocketNotifier> m_sn;
	eServiceReferenceDVB m_service;
	uint8_t m_used_demux[32];
	std::map<const void*, uint32_t> m_access_uses;
	uint32_t m_previous_usage = 0;
	uint32_t usageMask() const;
	unsigned int m_prev_build_hash;

	int m_sock, m_clilen; 
	struct sockaddr_un m_servaddr;
	unsigned int m_sendstate;
	unsigned char m_capmt[2048];
	ePtr<eTimer> m_retryTimer;
	void sendCAPMT();
	void Connect();
	void socketCB(int what);
		/* the second path, the softcam connected to enigma2 (lib/dvb/cahandler.h): the message id of this service, the
		   PMT version of the CA PMT in m_capmt (-1 before the first one) and its length */
	uint32_t m_id;
	int m_version;
	int capmtLength(int &lenbytes) const;

	static void DVBChannelAdded(eDVBChannel*);
	static void DVBChannelStateChanged(iDVBChannel*);
	static CAServiceMap exist;
	static ChannelMap exist_channels;
	static ePtr<eConnection> m_chanAddedConn;
	static channel_data *getChannelData(eDVBChannelID &chid);

	eDVBCAService();
	~eDVBCAService();
public:
	static void registerChannelCallback(eDVBResourceManager *res_mgr);
	static RESULT register_service( const eServiceReferenceDVB &ref, int demux_nums[2], eDVBCAService *&caservice, const void *owner = nullptr, uint32_t usage = 1 );
	static RESULT unregister_service( const eServiceReferenceDVB &ref, int demux_nums[2], eTable<ProgramMapSection> *ptr, const void *owner = nullptr );
	void buildCAPMT(eTable<ProgramMapSection> *ptr);
	bool replaceDecodeDemux(const void *owner, int data, int before, int after);
	bool retryLiveStartup(const void *owner);
	sigc::signal<void(long long)> caPmtTrimis;

		/* for eDVBCAHandler (lib/dvb/cahandler.cpp): the CA PMT with the protocol 3 header (0xA5, message id), the list
		   management and the command changed only in the copy written */
	int writeCAPMTObject(ePMTClient *client, int list_management = -1, int cmd_id = -1);
	void notifyCapmtSent();
	static void notifyCapmtDelivered(uint32_t id);
	int getCAPMTVersion() const { return m_version; }
	uint32_t getId() const { return m_id; }
	std::string toString() const { return m_service.toString(); }
	static int numberOfServices() { return exist.size(); }
	static int numberOfBuiltServices();
	static void builtServices(std::vector<eDVBCAService*> &services);
	static int findById(uint32_t id, eServiceReferenceDVB &ref);
#if HDS_CALCULATOR
		/* LNX3112A: the demux the service is read from (lib/dvb/cahandler.cpp, the section filters of a module without a demux) */
	static int dataDemux(uint32_t id, ePtr<iDVBDemux> &demux);
#endif
		/* the last softcam left the new socket: the CA PMT of every service again on the old path */
	static void resendLegacy();
};

#endif

class eDVBServicePMTHandler: public sigc::trackable
{
#ifndef SWIG
	friend class eDVBCAService;
	eServiceReferenceDVB m_reference;
	ePtr<eDVBService> m_service;

	int m_last_channel_state;
	eDVBCAService *m_ca_servicePtr;
	ePtr<eDVBScan> m_dvb_scan; // for sdt scan

	eAUTable<eTable<ProgramMapSection> > m_PMT;
	eAUTable<eTable<ProgramAssociationSection> > m_PAT;

	eUsePtr<iDVBChannel> m_channel;
	eUsePtr<iDVBPVRChannel> m_pvr_channel;
	ePtr<iTsSource> m_pvr_init_source;
	std::shared_ptr<eFilePushStartup> m_pvr_init;
	void clearPvrInit();
	ePtr<eDVBResourceManager> m_resourceManager;
	ePtr<iDVBDemux> m_demux, m_pvr_demux_tmp;

	void channelStateChanged(iDVBChannel *);
	ePtr<eConnection> m_channelStateChanged_connection;
	void channelEvent(iDVBChannel *, int event);
	ePtr<eConnection> m_channelEvent_connection;
	void SDTScanEvent(int);
	ePtr<eConnection> m_scan_event_connection;

	void PMTready(int error);
	void PATready(int error);

	int m_pmt_pid;
		/* HDSatelit (0.7.4, zap speed): when signal is locked, on the live channel in the main window, the PMT filter starts
		   directly on the remembered PMT PID (cPMTPID, written by PATready), in parallel with the PAT verifying it upon arrival;
		   m_hds_pmt_devreme = that PID until the first PAT, otherwise -1 (PMT starts after PAT, as before). */
	int m_hds_pmt_devreme;
	void pornesteTabele(bool rapid);
		/* HDSatelit (0.8.0, PMT0412A): Transponder PAT without service SID (or empty, our forum 800: 13E 11895 V, TSID
		   1074): PMT is read from the remembered PID (cPMTPID, lamedb c:19), with the config.usage.hds_pmt_din_memorie
		   setting. m_hds_pmt_rezerva = the PID on which the PMT filter runs this way, otherwise -1; a PAT
		   update still without SID does not restart it. pidPmtRezerva(): the remembered PID good to use, or -1. */
	int m_hds_pmt_rezerva;
	/* TUR1212I: allocateChannel code at eventMisconfiguration (errChidNotFound, errNoChannelList, errChannelNotInList,
	   errNoSourceFound); 0 otherwise. The zap log writes the true cause from it, not "misconfiguration" for everything. */
	int m_hds_alocare;
	int pidPmtRezerva();
	void hdsPmtSosit(int error);
	
	uint32_t m_access_usage = 1;
	int m_use_decode_demux;
	uint8_t m_decode_demux_num;
	ePtr<eTimer> m_no_pat_entry_delay;
	ePtr<eTable<ServiceDescriptionSection> > m_hds_sdt_zap;
	bool m_hds_sid_in_sdt = false, m_hds_asteapta_sdt = false;
	void hdsVerificaSdt(int error);
	void hdsTermenSdt();

		/* HbbTV AIT (lib/dvb/hdsait.h), only when requested (eDVBServicePlay, on the played channel): PID comes from PMT,
		   the table is tracked while the channel is running (a new version is read automatically, eAUTable), applications
		   are kept here for getHbbtvInfo. */
	bool m_ait_wanted;
	int m_ait_pid;          /* The PID on which it is read: -1 nothing started, 0 PMT has no HbbTV AIT. */
	int m_ait_version;      /* -1 as long as it has not been read. */
	std::vector<hdsait::Aplicatie> m_ait_apps;
	ePtr<eTimer> m_ait_retry, m_ait_signal;
	eAUTable<eTable<eHdsAitSection> > m_AIT;
	void updateAIT();
	void AITready(int error);
	void AITretry();
	void AITsignal();

		/* HDSatelit: the channel uses of this handler give way to a zap (lib/dvb/hdscedare.h). While they are counted,
		   m_yielding_channel and m_yielding_uses say on which channel and how many: free() and every tune take them
		   back before the channel goes */
	bool m_yields_to_zap;
	eDVBChannel *m_yielding_channel;
	int m_yielding_uses;
	void updateYieldingUses();
	void clearYieldingUses();

		/* CA PMT of the live channel in the main window sent from memory: the last seen PMT of an encrypted service
		   is remembered (only in memory, pmt.cpp); at the next zap to it, when the decoder starts from the remembered
		   PIDs, the CA PMT goes immediately to the decryption program, without waiting for PAT and PMT. When the
		   actual PMT arrives, buildCAPMT does not resend the same CA PMT (PMT PID, mask, version) and sends an update
		   if it has changed. m_ca_din_memorie: allowed (setCaDinMemorie, from eDVBServicePlay::start);
		   m_ca_din_memorie_trimis: sent from memory, so at the first actual PMT the CI is re-verified, like the first
		   registration. */
	bool m_ca_din_memorie;
	bool m_ca_din_memorie_trimis;
	void trimiteCaDinMemorie();
	void tinePmtMinte(eTable<ProgramMapSection> *ptr);
	sigc::connection m_ca_timpi_connection;
	void urmaresteCaPmt();
	void caPmtTrimis(long long t);
	bool m_info_live_amana;
	void notificaInfoLive();

		/* "Decode later" recording (setDecodareMaiTarziu, from eDVBServiceRecord): the service is not registered
		   with the conditional access module nor with CI modules, so no one sends keys for its PIDs and
		   packets arrive on disk encrypted, unchanged. */
	bool m_decodare_mai_tarziu;

		/* A channel on a single path (lib/dvb_ci/hdscicale.h, config.cimisc.numai_ci option): m_ca_prin_ci = a CI module
		   took the service, so it is not registered with the access module; cleared at tune and free. */
	bool m_ca_prin_ci;
	void renuntaLaModululDeAcces();
public:
	eDVBServicePMTHandler();
	~eDVBServicePMTHandler();
#endif

#ifdef SWIG
private:
	eDVBServicePMTHandler();
public:
#endif

	enum
	{
		eventNoResources,  // a requested resource couldn't be allocated
		eventTuneFailed,   // tune failed
		eventNoPAT,        // no pat could be received (timeout)
		eventNoPATEntry,   // no pat entry for the corresponding SID could be found
		eventNoPMT,        // no pmt could be received (timeout)
		eventNewProgramInfo, // we just received a PMT
		eventTuned,        // a channel was sucessfully (re-)tuned in, you may start additional filters now
		
		eventPreStart,     // before start filepush thread
		eventSOF,          // seek pre start
		eventEOF,          // a file playback did end
		
		eventMisconfiguration, // a channel was not found in any list, or no frontend was found which could provide this channel

		eventHBBTVInfo,    // HbbTV AIT has been read, changed, or disappeared (getHbbtvInfo); it is not a tuning state.
	};
#ifndef SWIG
	sigc::signal<void(int)> serviceEvent;
	/* Live GUI only; serviceEvent maintains its order for others. */
	sigc::signal<void()> infoLiveReady;
	sigc::signal<void()> sdtApplied;
	void amanaInfoLive() { m_info_live_amana = true; }
	int hdsAlocare() const { return m_hds_alocare; }
	bool hdsSidInSdt() const { return m_hds_sid_in_sdt; }
	enum { zapPmtPrimit, zapCaPmtTrimis };
	sigc::signal<void(int, long long)> etapaZap;
		/* From lib/dvb_ci/dvbci.cpp, with the config.cimisc.numai_ci option: CI module received the service CA PMT
		   (service is removed from the access module) / CI module no longer has the service (re-registered, without zap). */
	void ciALuatCanalul();
	void ciAPlecat();

	struct videoStream
	{
		int pid;
		int component_tag;
		/* Driver numbering: value = VIDEO_SET_STREAMTYPE sent to the driver; equal to eDVBVideo from decoder.h
		   (servicedvb.cpp passes the type directly to setVideoPID and writes it to cVTYPE, c:05 in lamedb). */
		enum { vtMPEG2, vtMPEG4_H264, vtVC1 = 3, vtMPEG4_Part2, vtVC1_SM, vtMPEG1, vtH265_HEVC,
			/* AVS / AVS+ (stream_type 0x42): 16 is the AVS type of the HiSilicon decoder (table from showiframe). */
			vtCAVS = 16 };
		int type;
	};
	
	struct audioStream
	{
		int pid,
		    rdsPid; // hack for some radio services which transmit radiotext on different pid (i.e. harmony fm, HIT RADIO FFH, ...)
		enum { atMPEG, atAC3, atDTS, atAAC, atAACHE, atLPCM, atDTSHD, atDDP }; /* Equal to eDVBAudio from decoder.h. */
		int type; // mpeg2, ac3, dts, ...
		
		int component_tag;
		std::string language_code; /* iso-639, if available. */
	};

	struct subtitleStream
	{
		int pid;
		int subtitling_type;  	/*  see ETSI EN 300 468 table 26 component_type
									when stream_content is 0x03
									0x10..0x13, 0x20..0x23 is used for dvb subtitles
									0x01 is used for teletext subtitles */
		union
		{
			int composition_page_id;  // used for dvb subtitles
			int teletext_page_number;  // used for teletext subtitles
		};
		union
		{
			int ancillary_page_id;  // used for dvb subtitles
			int teletext_magazine_number;  // used for teletext subtitles
		};
		std::string language_code;
		bool operator<(const subtitleStream &s) const
		{
			if (pid != s.pid)
				return pid < s.pid;
			if (teletext_page_number != s.teletext_page_number)
				return teletext_page_number < s.teletext_page_number;
			return teletext_magazine_number < s.teletext_magazine_number;
		}
	};

	struct program
	{
		struct capid_pair
		{
			uint16_t caid;
			int capid;
			bool operator< (const struct capid_pair &t) const { return t.caid < caid; }
		};
		std::vector<videoStream> videoStreams;
		std::vector<audioStream> audioStreams;
		int defaultAudioStream;
		std::vector<subtitleStream> subtitleStreams;
		std::list<capid_pair> caids;
		int pcrPid;
		int pmtPid;
		int textPid;
		int aitPid;   /* HbbTV AIT from PMT: -1 PMT unread (program from cache), 0 no AIT, otherwise the PID. */
		/* Tracks from PMT that the kernel does not recognize (neither video, nor audio, nor subtitle or teletext):
		   PID, stream_type and format_identifier from registration_descriptor (0 if missing). They never reach the
		   decoder; Python reads them via iServiceInformation::sPisteNecunoscute, for the message with the format name
		   (AV1, H.266 VVC, AVS2, AVS3...). At most MAX_PISTE_NECUNOSCUTE. */
		struct pistaNecunoscuta
		{
			int pid;
			int stream_type;
			uint32_t inregistrare;
			/* Track descriptor labels (at most MAX_ETICHETE), only for the log row at zap (servicedvb.cpp,
			   updateDecoder); sPisteNecunoscute text remains "pid:stream_type:recording". */
			enum { MAX_ETICHETE = 6 };
			uint8_t etichete[MAX_ETICHETE];
			int nr_etichete;
		};
		enum { MAX_PISTE_NECUNOSCUTE = 8 };
		std::vector<pistaNecunoscuta> pisteNecunoscute;
		bool isCrypted() { return !caids.empty(); }
		PyObject *createPythonObject();
	};

	int getProgramInfo(program &program);
	int getDataDemux(ePtr<iDVBDemux> &demux);
	int getDecodeDemux(ePtr<iDVBDemux> &demux);
	int getFCCDecodeDemux(ePtr<iDVBDemux> &demux);
	/* HD Satelit (CI+, lib/dvb_ci/hdscica.h): CA number of the decoder demux, if already found (-1 otherwise); does not request demux. */
	int getDecodeDemuxNum() { return m_decode_demux_num == 0xFF ? -1 : (int)m_decode_demux_num; }
	PyObject *getCaIds(bool pair=false); // caid / ecmpid pair
	
	int getPVRChannel(ePtr<iDVBPVRChannel> &pvr_channel);
	int getServiceReference(eServiceReferenceDVB &service) { service = m_reference; return 0; }
	int getService(ePtr<eDVBService> &service) { service = m_service; return 0; }
	int getPMT(ePtr<eTable<ProgramMapSection> > &ptr) { return m_PMT.getCurrent(ptr); }
	int hdsPatTsid() const;
	int getChannel(eUsePtr<iDVBChannel> &channel);
	void resetCachedProgram() { m_have_cached_program = false; }
		/* HbbTV AIT reading (disabled by default); requested before tune / tuneExt. */
	void setAITReading(bool on) { m_ait_wanted = on; }
	/* A prepared service already has its PMT when it becomes the visible channel. */
	void refreshAITReading() { updateAIT(); }
		/* CA PMT from memory (see m_ca_din_memorie); disabled by default, requested before tune / tuneExt. */
	void setCaDinMemorie(bool on) { m_ca_din_memorie = on; }
#ifndef SWIG
	/* The SoftCSA receiver is registered before this request; let the CAM
	   work while the recorder and the hardware decoder are being prepared. */
	void startCachedCa() { trimiteCaDinMemorie(); }
#endif
		/* Without registration to the access module and CI (see m_decodare_mai_tarziu); requested before tune / tuneExt. */
	void setDecodareMaiTarziu(bool on) { m_decodare_mai_tarziu = on; }
	bool decodareMaiTarziu() const { return m_decodare_mai_tarziu; }
		/* the channel uses of this handler give way to a zap: a network stream that stops when the live service needs
		   the tuner (lib/dvb/hdscedare.h); before or after tune */
	void setYieldsToZap(bool yields);
	void setAccessUsage(uint32_t mask) { m_access_usage = mask; }
	bool retryCaStartup();
		/* {"pid", "version", "applications": [...]} for Python (iServiceInformation::sHBBTVAit), texts as bytes. */
	PyObject *getHbbtvInfo();
	void sendEventNoPatEntry();

	/* deprecated interface */
	int tune(eServiceReferenceDVB &ref, int use_decode_demux, eCueSheet *sg=0, bool simulate=false, eDVBService *service = 0);

	/* new interface */
	int tuneExt(eServiceReferenceDVB &ref, int use_decode_demux, ePtr<iTsSource> &, const char *streaminfo_file, eCueSheet *sg=0, bool simulate=false, eDVBService *service = 0);

	void free();
private:
	bool m_have_cached_program;
	program m_cached_program;
#endif
};

#endif
