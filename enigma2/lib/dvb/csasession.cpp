/* SoftCSA (software descrambling of CSA-ALT with libdvbcsa). GPL-2.0-only.
 * Authors: WXbet, Betacentauri, 2026.
 * Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <lib/dvb/csasession.h>
#include <lib/dvb/csaengine.h>
#include <lib/dvb/cahandler.h>
#include <lib/dvb/cwhandler.h>
#include <lib/base/eerror.h>
#include <lib/base/nconfig.h>
#include <string.h>
#include <map>
#include <set>

DEFINE_REF(eDVBCSASession);

int eDVBCSASession::s_active_count = 0;

static std::set<eDVBCSASession*> s_sessions;

static const uint8_t DEFAULT_ECM_MODE = 0x04;

// Static cache: Service -> CSA-ALT + ecm_mode + serviceId; survives session changes for faster channel switching
// Key: (onid << 32) | (tsid << 16) | sid
struct ServiceCsaInfo {
	bool is_csa_alt;      // true if CSA-ALT detected
	uint8_t ecm_mode;     // Lower nibble of ECM[len-1]
	bool valid;           // true if info has been detected
	uint32_t serviceId;   // Softcam's internal service ID (for CWHandler pre-registration)
	bool serviceId_valid; // true if serviceId has been seen
};
static std::map<uint64_t, ServiceCsaInfo> s_csa_cache;

// Helper: Check if CAID is VideoGuard
static bool caid_is_videoguard(uint16_t caid)
{
	return (caid >> 8) == 0x09;
}

// Helper: Detect CSA-ALT from ECM data
static bool detect_csa_alt_from_ecm(const uint8_t *ecm, uint16_t caid)
{
	if (!ecm)
		return false;

	return (caid_is_videoguard(caid)
	        && ecm[4] != 0
	        && (ecm[2] - ecm[4]) == 4);
}

// Helper: Create cache key from DVB triplet (SID/TSID/ONID - ignore namespace)
// This allows cache sharing between sessions with different namespaces
static uint64_t makeServiceKey(const eServiceReferenceDVB& ref)
{
	return ((uint64_t)ref.getOriginalNetworkID().get() << 32) |
	       ((uint64_t)ref.getTransportStreamID().get() << 16) |
	       (uint64_t)ref.getServiceID().get();
}

// Helper: Compare services by DVB triplet (SID/TSID/ONID - ignore namespace)
// This enables CW sharing between sessions with different namespaces
static bool dvbTripletMatch(const eServiceReferenceDVB& ref1, const eServiceReferenceDVB& ref2)
{
	return ref1.getServiceID() == ref2.getServiceID() &&
	       ref1.getTransportStreamID() == ref2.getTransportStreamID() &&
	       ref1.getOriginalNetworkID() == ref2.getOriginalNetworkID();
}

void eDVBCSASession::serviceProgress(const eServiceReferenceDVB &ref, unsigned long &packets, unsigned long &good, unsigned long &bad)
{
	packets = good = bad = 0;
	for (const auto session : s_sessions)
		if (session->m_active && session->m_engine && dvbTripletMatch(ref, session->m_service_ref))
		{
			packets += session->m_engine->packetsProcessed();
			good += session->m_engine->pesVerified();
			bad += session->m_engine->pesRejected();
		}
}

int eDVBCSASession::cachedCsaAlt(const eServiceReferenceDVB& ref)
{
	auto it = s_csa_cache.find(makeServiceKey(ref));
	if (it == s_csa_cache.end() || !it->second.valid)
		return -1;
	return it->second.is_csa_alt ? 1 : 0;
}

bool eDVBCSASession::activateFromCache()
{
	if (m_active)
		return true;
	auto it = s_csa_cache.find(makeServiceKey(m_service_ref));
	if (it == s_csa_cache.end() || !it->second.valid || !it->second.is_csa_alt)
		return false;
	if (shouldSuppressActivation && shouldSuppressActivation())
	{
		eDebug("[eDVBCSASession] CSA-ALT cached but activation suppressed (CI module)");
		return false;
	}
	// as the cache hit of startECMMonitor: the ecm_mode of the last ECM analyzed, before setActive (the engine
	// pre-registered there and the last control word given to it take this mode)
	m_ecm_mode = it->second.ecm_mode;
	m_ecm_mode_detected = true;
	m_ecm_analyzed = true;
	m_csa_alt = true;
	eDebug("[eDVBCSASession] Activating from cache before the PMT (CSA-ALT, ecm_mode=0x%02X)", m_ecm_mode);
	m_activated_from_cache = true;
	setActive(true);
	return m_active;
}

void eDVBCSASession::releaseHolds()
{
	if (m_engine)
		m_engine->releaseHolds();
}

void eDVBCSASession::setInitialVideoPid(int pid)
{
	if (m_engine)
		m_engine->setInitialVideoPid(pid);
}

void eDVBCSASession::armHolds()
{
	if (m_engine)
		m_engine->armHolds();
}

void eDVBCSASession::holdForDecoder()
{
	if (m_engine)
		m_engine->holdForDecoder();
}

void eDVBCSASession::decoderReady()
{
	if (m_engine)
		m_engine->decoderReady();
}

eDVBCSASession::eDVBCSASession(const eServiceReferenceDVB& ref, int64_t replay_after_ms)
	: m_service_ref(ref)
	, m_active(false)
	, m_ecm_pid(0)
	, m_caid(0)
	, m_ecm_mode(DEFAULT_ECM_MODE)
	, m_ecm_tail{}
	, m_ecm_mode_detected(false)
	, m_ecm_analyzed(false)
	, m_csa_alt(false)
	, m_activated_from_cache(false)
	, m_cw_service_id(0)
	, m_cw_alt_service_id(0)
	, m_cw_handler_registered(false)
	, m_replay_after_ms(replay_after_ms)
	, m_first_cw_signaled(false)
	, m_pending_cw{}
{
	s_sessions.insert(this);
	eDebug("[eDVBCSASession] Created for service %s", ref.toString().c_str());
}

eDVBCSASession::~eDVBCSASession()
{
	s_sessions.erase(this);
	eDebug("[eDVBCSASession] Destroyed for service %s", m_service_ref.toString().c_str());
	if (m_active)
		s_active_count--;

	if (m_cw_handler_registered)
	{
		eDVBCWHandler::getInstance()->unregisterEngine(m_cw_service_id, m_engine);
		if (m_cw_alt_service_id)
			eDVBCWHandler::getInstance()->unregisterEngine(m_cw_alt_service_id, m_engine);
	}

	stopECMMonitor();
}

bool eDVBCSASession::init()
{
	// Create engine
	m_engine = new eDVBCSAEngine();
	if (!m_engine->init())
	{
		eWarning("[eDVBCSASession] Failed to initialize CSA engine");
		m_engine = nullptr;
		return false;
	}

	// Connect to eDVBCAHandler for CW reception
	eDVBCAHandler* ca = eDVBCAHandler::getInstance();
	if (!ca)
	{
		eWarning("[eDVBCSASession] eDVBCAHandler not available");
		return false;
	}

	CONNECT(ca->receivedCw, eDVBCSASession::onCwReceived);

	eDebug("[eDVBCSASession] Initialized - CSA-ALT detection via ECM analysis");
	return true;
}

// Standard CSA has no CSA-ALT ECM mode. Register the exact active CA PMT
// instead of using the triplet cache, which can span different satellites.
bool eDVBCSASession::activateStandard(uint32_t serviceId)
{
	if (!serviceId || !m_engine || m_active || m_cw_handler_registered)
		return false;
	auto handler = eDVBCWHandler::getInstance();
	handler->registerEngine(serviceId, m_engine, 0, m_replay_after_ms);
	if (!hasKeys())
	{
		handler->unregisterEngine(serviceId, m_engine);
		return false;
	}
	m_cw_service_id = serviceId;
	m_cw_handler_registered = true;
	m_ecm_mode = 0;
	m_standard = m_active = true;
	++s_active_count;
	eDebug("[eDVBCSASession] standard CSA active for serviceId %u", serviceId);
	return true;
}

// ==================== ECM Monitor ====================

void eDVBCSASession::startECMMonitor(iDVBDemux *demux, uint16_t ecm_pid, uint16_t caid)
{
	if (!demux || ecm_pid == 0 || ecm_pid == 0xFFFF)
		return;

	stopECMMonitor();

	m_ecm_pid = ecm_pid;
	m_caid = caid;

	// Cache-driven early activation: skip ECM section reader only if CSA-ALT
	// for this service is already known. A cache hit with non-CSA-ALT must
	// still fall through and create the ECM section reader, otherwise a later
	// CSA-ALT transition can never be detected.
	const bool cache_early_activate_disabled = false; // HDSatelit: no "Aggressive" decoder release (Dreambox only)

	if (!cache_early_activate_disabled)
	{
		uint64_t svc_key = makeServiceKey(m_service_ref);
		if (auto cache_it = s_csa_cache.find(svc_key); cache_it != s_csa_cache.end() && cache_it->second.valid)
		{
			const ServiceCsaInfo& info = cache_it->second;
			eDebug("[eDVBCSASession] ECM Monitor: Found cached info - CSA-ALT=%d, ecm_mode=0x%02X",
				info.is_csa_alt, info.ecm_mode);

			// Pre-load ecm_mode from cache
			m_ecm_mode = info.ecm_mode;
			m_ecm_mode_detected = true;

			m_ecm_analyzed = true;
			m_csa_alt = info.is_csa_alt;

			if (info.is_csa_alt)
			{
				if (!m_active)
				{
					if (shouldSuppressActivation && shouldSuppressActivation())
					{
						eDebug("[eDVBCSASession] ECM Monitor: CSA-ALT cached but activation suppressed (CI module)");
					}
					else
					{
						eDebug("[eDVBCSASession] ECM Monitor: Activating from cache (CSA-ALT)");
						setActive(true);
					}
				}
				return;
			}
			// non-CSA-ALT cache hit: keep cached ecm_mode, fall through and
			// create the section reader so a later CSA-ALT transition is seen.
		}
	}

	// Create section reader
	ePtr<iDVBSectionReader> reader;
	if (demux->createSectionReader(eApp, reader) != 0 || !reader)
	{
		eWarning("[eDVBCSASession] ECM Monitor: Failed to create section reader");
		return;
	}

	m_ecm_reader = reader;

	// Connect callback
	m_ecm_reader->connectRead(sigc::mem_fun(*this, &eDVBCSASession::ecmDataReceived), m_ecm_conn);

	// Setup filter for ECM (table_id 0x80 and 0x81)
	eDVBSectionFilterMask mask;
	memset(&mask, 0, sizeof(mask));
	mask.pid = ecm_pid;
	mask.data[0] = 0x80;  // Match table_id 0x80 (even) and 0x81 (odd)
	mask.mask[0] = 0xFE;  // Mask to match both 0x80 and 0x81
	mask.flags = 0;       // No CRC check for ECM

	if (m_ecm_reader->start(mask) != 0)
	{
		eWarning("[eDVBCSASession] ECM Monitor: Failed to start filter on PID %d", ecm_pid);
		m_ecm_reader = nullptr;
		return;
	}

	eDebug("[eDVBCSASession] ECM Monitor started on PID %d", ecm_pid);
}

void eDVBCSASession::stopECMMonitor()
{
	if (m_ecm_reader)
	{
		m_ecm_reader->stop();
		m_ecm_reader = nullptr;
		eDebug("[eDVBCSASession] ECM Monitor stopped");
	}
	m_ecm_conn = nullptr;
}

void eDVBCSASession::ecmDataReceived(const uint8_t *data)
{
	if (!data)
		return;

	// Parse ECM section length
	// ECM format: table_id (1) + section_syntax_indicator/length (2) + data...
	uint16_t section_length = ((data[1] & 0x0F) << 8) | data[2];
	uint16_t total_length = section_length + 3;  // +3 for header bytes

	if (total_length < 8 || total_length > 4096)
		return;

	// Store last 4 bytes for debugging
	memcpy(m_ecm_tail, &data[total_length - 4], 4);

	// Read last byte and extract lower nibble as ecm_mode
	uint8_t new_ecm_mode = m_ecm_tail[3] & 0x0F;

	if (!m_ecm_mode_detected || m_ecm_mode != new_ecm_mode)
	{
		m_ecm_mode = new_ecm_mode;
		m_ecm_mode_detected = true;
	}

	// Detect CSA-ALT from ECM
	if (!m_ecm_analyzed)
	{
		bool is_csa_alt = detect_csa_alt_from_ecm(data, m_caid);

		eDebug("[eDVBCSASession] ECM received (PMT): caid=0x%04X, ecm[2]=0x%02X, ecm[4]=0x%02X, ecm_mode=0x%02X, CSA-ALT=%d",
			m_caid, data[2], data[4], new_ecm_mode, is_csa_alt);

		// Update unified cache (preserve serviceId if already known)
		uint64_t svc_key = makeServiceKey(m_service_ref);
		auto& cached = s_csa_cache[svc_key];
		cached.is_csa_alt = is_csa_alt;
		cached.ecm_mode = new_ecm_mode;
		cached.valid = true;

		m_ecm_analyzed = true;
		m_csa_alt = is_csa_alt;

		if (is_csa_alt)
		{
			eDebug("[eDVBCSASession] CSA-ALT detected from ECM! Activating software descrambling");
			if (!m_active)
			{
				if (shouldSuppressActivation && shouldSuppressActivation())
				{
					eDebug("[eDVBCSASession] Activation suppressed (CI module handles decryption)");
				}
				else
				{
					setActive(true);
				}
			}
		}
		else
		{
			eDebug("[eDVBCSASession] ECM analyzed: Not CSA-ALT, hardware descrambling will be used");
		}

		stopECMMonitor();
	}
}

// ==================== Service Matching ====================

bool eDVBCSASession::matchesService(const eServiceReferenceDVB& ref) const
{
	return dvbTripletMatch(ref, m_service_ref);
}

void eDVBCSASession::setActive(bool active)
{
	if (m_active == active)
		return;

	m_active = active;
	s_active_count += m_active ? 1 : -1;

	if (m_active)
	{
		eDebug("[eDVBCSASession] ACTIVATED - CSA-ALT detected, SW-Descrambling active");
		// Pre-register the fast receiver before starting the recorder.
		// This closes the CW gap during PiP swap: when the old session is
		// destroyed (unregistering its engine), the new session's engine is
		// already registered and receives CWs without interruption.
		if (!m_cw_handler_registered && m_engine)
		{
			uint64_t svc_key = makeServiceKey(m_service_ref);
			auto cache_it = s_csa_cache.find(svc_key);
			uint32_t service_id = 0;
			auto handler = eDVBCAHandler::getInstance();
			// A live CA PMT already has an id on its first visit. Register before
			// starting the recorder, so its first buffer can wait for the fast CW
			// receiver without depending on a later GUI callback.
			if (m_replay_after_ms > 0 && handler)
				service_id = handler->serviceId(m_service_ref);
			else if (cache_it != s_csa_cache.end() && cache_it->second.serviceId_valid)
				service_id = cache_it->second.serviceId;
			if (service_id)
			{
				m_cw_service_id = service_id;
				eDVBCWHandler::getInstance()->registerEngine(m_cw_service_id, m_engine, m_ecm_mode, m_replay_after_ms);
				m_cw_handler_registered = true;
				auto &cached = s_csa_cache[svc_key];
				cached.serviceId = service_id;
				cached.serviceId_valid = true;
				eDebug("[eDVBCSASession] Pre-registered engine at CWHandler (serviceId=%u)", m_cw_service_id);
			}
		}

		// Replay buffered CW that arrived before activation
		if (m_pending_cw.valid && eDVBCAHandler::getInstance() && m_pending_cw.generation &&
			eDVBCAHandler::getInstance()->cwGeneration(m_pending_cw.serviceId) == m_pending_cw.generation)
		{
			eDebug("[eDVBCSASession] Replaying buffered CW: parity=%d", m_pending_cw.parity);
			onCwReceived(m_service_ref, m_pending_cw.parity, m_pending_cw.cw,
				m_pending_cw.caid, m_pending_cw.serviceId);
			m_pending_cw.valid = false;
		}
	}
	else
	{
		eDebug("[eDVBCSASession] DEACTIVATED - HW-Descrambling (passthrough)");
		if (m_cw_handler_registered)
		{
			eDVBCWHandler::getInstance()->unregisterEngine(m_cw_service_id, m_engine);
			if (m_cw_alt_service_id)
			{
				eDVBCWHandler::getInstance()->unregisterEngine(m_cw_alt_service_id, m_engine);
				m_cw_alt_service_id = 0;
			}
			m_cw_handler_registered = false;
		}
		m_first_cw_signaled = false;
		m_pending_cw.valid = false;
		if (m_engine)
			m_engine->clearKeys();
		// Reset ECM analysis state
		m_ecm_mode_detected = false;
		m_ecm_mode = DEFAULT_ECM_MODE;
		m_ecm_analyzed = false;
		m_csa_alt = false;
		m_activated_from_cache = false;
	}

	// Signal to parent (e.g. eDVBServicePlay for decoder setup)
	activated(m_active);
}

void eDVBCSASession::onCwReceived(eServiceReferenceDVB ref, int parity, const char* cw, uint16_t caid, uint32_t serviceId)
{
	// Only for our service
	// Standard sessions receive updates directly from their registered engine.
	if (m_standard || !matchesService(ref))
		return;

	if (!m_cw_handler_registered)
		eDebug("[eDVBCSASession] onCwReceived: parity=%d for service %s", parity, ref.toString().c_str());

	// Buffer CW if session not yet active (activation pending on ECM analysis)
	if (!m_active)
	{
		if (cw)
		{
			m_pending_cw.parity = parity;
			memcpy(m_pending_cw.cw, cw, 8);
			m_pending_cw.caid = caid;
			m_pending_cw.serviceId = serviceId;
			auto handler = eDVBCAHandler::getInstance();
			m_pending_cw.generation = handler ? handler->cwGeneration(serviceId) : 0;
			m_pending_cw.valid = m_pending_cw.generation != 0;
			eDebug("[eDVBCSASession] CW buffered (session not yet active): parity=%d", parity);
		}
		return;
	}

	if (!cw || !m_engine)
		return;

	// Get ecm_mode: prefer detected, then cached, then default
	uint8_t ecm_mode;
	const char *source = "default";
	uint64_t svc_key = makeServiceKey(m_service_ref);

	if (m_ecm_mode_detected)
	{
		ecm_mode = m_ecm_mode;
		source = "detected";
	}
	else
	{
		auto cache_it = s_csa_cache.find(svc_key);
		if (cache_it != s_csa_cache.end() && cache_it->second.valid)
		{
			ecm_mode = cache_it->second.ecm_mode;
			source = "cached";
		}
		else
		{
			ecm_mode = DEFAULT_ECM_MODE;
		}
	}

	// Register/update eDVBCWHandler - it handles setKey() directly from its thread
	if (!m_cw_handler_registered)
	{
		m_cw_service_id = serviceId;
		eDVBCWHandler::getInstance()->registerEngine(serviceId, m_engine, ecm_mode, m_replay_after_ms);
		m_cw_handler_registered = true;
		// The first CW packet was already intercepted by eDVBCWHandler BEFORE this
		// registration, so the engine missed it. Apply it now to avoid waiting
		// for the next CW cycle.
		// registerEngine replays only the current connection's fresh words.
		eDebug("[eDVBCSASession] CW set: caid=0x%04X, parity=%d, hasEven=%d, hasOdd=%d",
			caid, parity, m_engine->hasEvenKey(), m_engine->hasOddKey());

		// Cache serviceId for future sessions (enables pre-registration on PiP swap)
		auto& cached = s_csa_cache[svc_key];
		cached.serviceId = serviceId;
		cached.serviceId_valid = true;
	}
	else if (serviceId != 0 && serviceId != m_cw_service_id &&
		serviceId != m_cw_alt_service_id &&
		ref.getDVBNamespace() == m_service_ref.getDVBNamespace())
	{
		// ServiceId mismatch: pre-registration used cached serviceId from a different
		// namespace variant of the same DVB triplet (e.g. C02ED8 vs C00000 for fallback
		// tuner streams). Register ADDITIONALLY for the actual serviceId so the engine
		// receives CWs from both connections - OScam alternates CW delivery between them.
		eDebug("[eDVBCSASession] Additional serviceId %u registered (primary=%u)", serviceId, m_cw_service_id);
		m_cw_alt_service_id = serviceId;
		eDVBCWHandler::getInstance()->registerEngine(serviceId, m_engine, ecm_mode, m_replay_after_ms);
		// Apply this CW directly - CWHandler already intercepted and missed it
		// registerEngine replays only the current connection's fresh words.
		eDebug("[eDVBCSASession] CW set: caid=0x%04X, parity=%d, hasEven=%d, hasOdd=%d",
			caid, parity, m_engine->hasEvenKey(), m_engine->hasOddKey());
	}
	else
	{
		eDVBCWHandler::getInstance()->updateEcmMode(m_cw_service_id, m_engine, ecm_mode);

	}

	if (m_ecm_mode != ecm_mode)
		eDebug("[eDVBCSASession] ECM Mode 0x%02X (%s, tail: %02X %02X %02X %02X)",
			ecm_mode, source, m_ecm_tail[0], m_ecm_tail[1], m_ecm_tail[2], m_ecm_tail[3]);

	// Signal firstCwReceived once (for SoftDecoder start)
	if (!m_first_cw_signaled && m_engine->hasAnyKey())
	{
		eDebug("[eDVBCSASession] First CW received - signaling");
		m_first_cw_signaled = true;
		firstCwReceived();
	}
}

bool eDVBCSASession::hasKeys() const
{
	return m_engine && m_engine->hasAnyKey();
}

void eDVBCSASession::descramble(unsigned char* packets, int len)
{
	// Not active = Passthrough (CI+, StreamRelay, FTA, or detection pending)
	if (!m_active)
		return;

	if (!m_engine)
		return;

	// The active software route must also filter packets before its first word.
	// The engine preserves clear PSI/PCR and nulls scrambled payload without a key;
	// feeding that payload to the decoder can delay recovery until a later period.
	m_engine->descramble(packets, len);
}
