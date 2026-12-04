/* SoftCSA (software descrambling of CSA-ALT with libdvbcsa). GPL-2.0-only.
 * Authors: WXbet, Betacentauri, 2026.
 * Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#ifndef __dvbcwhandler_h
#define __dvbcwhandler_h

#include <lib/dvb/csaengine.h>
#include <map>
#include <mutex>
#include <atomic>  // for m_running
#include <vector>
#include <memory>
#include <lib/dvb/hdsdvbapistream.h>
#include <pthread.h>
#include <stdint.h>

/**
 * eDVBCWHandler - Socketpair proxy for MainLoop-independent CW delivery
 *
 * Sits between softcam socket and ePMTClient:
 * - Takes ownership of the original softcam fd
 * - Creates a socketpair, gives one end to ePMTClient
 * - Runs a poll() loop in a dedicated thread
 * - Forwards ALL data bidirectionally (ePMTClient sees no difference)
 * - Additionally intercepts CA_SET_DESCR packets and calls setKey() directly
 *
 * This ensures CW delivery continues even when the MainLoop is blocked.
 * The MainLoop still receives all packets (including CWs) for signal handling,
 * but setKey() is ONLY called from this thread, never from the MainLoop.
 */
class eDVBCWHandler
{
public:
	static eDVBCWHandler* getInstance();

	/**
	 * Register a CSA engine for direct CW delivery
	 * Called from CSASession::onCwReceived() on first CW (MainLoop context)
	 * @param serviceId Softcam's internal service ID (from CA_SET_DESCR msgid)
	 * @param engine The CSA engine to set keys on
	 * @param ecm_mode Current ecm_mode for key setting
	 * @param replay_after_ms Earliest reusable CW for a new live zap (CLOCK_MONOTONIC); 0 keeps shared playback
	 */
	void registerEngine(uint32_t serviceId, eDVBCSAEngine* engine, uint8_t ecm_mode, int64_t replay_after_ms = 0);

	/**
	 * Unregister a specific engine (called from CSASession destructor)
	 * Uses engine pointer to identify which registration to remove,
	 * so Live and Timeshift sessions don't interfere with each other.
	 */
	void unregisterEngine(uint32_t serviceId, eDVBCSAEngine* engine);

	/**
	 * Update ecm_mode for a specific registered engine
	 * Called from CSASession when ecm_mode changes
	 */
	void updateEcmMode(uint32_t serviceId, eDVBCSAEngine* engine, uint8_t ecm_mode);

	/**
	 * Take ownership of a softcam connection fd
	 * Creates socketpair, starts proxying
	 * @param softcam_fd The accepted socket fd from the softcam
	 * @return The fd for ePMTClient to use (socketpair end), or -1 on error
	 */
	int addConnection(int softcam_fd);

	/**
	 * Remove a connection (called when ePMTClient disconnects)
	 * @param client_fd The fd that was given to ePMTClient
	 */
	void removeConnection(int client_fd);
	bool acceptsCw(int client_fd, uint32_t serviceId);

private:
	eDVBCWHandler();
	~eDVBCWHandler();

	static eDVBCWHandler* instance;

	// Engine registry (all access protected by m_targets_mutex)
	// Multiple engines can be registered per serviceId (e.g. Live + Timeshift)
	struct CwTarget {
		eDVBCSAEngine* engine;
		uint8_t ecm_mode;
		int64_t replay_after_ms;
	};
	std::multimap<uint32_t, CwTarget> m_targets;

	// HDSatelit: the last control words of each serviceId (RAM only, never logged), given at once to an engine registered
	// later for the same service (the session of a recording, of a stream, of timeshift, or the live one coming back):
	// the softcam sends a control word only when it changes, so the new engine waited up to a whole cycle (null or
	// scrambled packets meanwhile). Only words younger than LAST_CW_MAX_AGE_MS are given. Under m_targets_mutex.
	struct LastCw {
		uint8_t cw[2][8];
		int64_t when_ms[2];  // CLOCK_MONOTONIC, 0 = none
		uint64_t connection = 0;
	};
	std::map<uint32_t, LastCw> m_last_cw;
	std::map<uint32_t, uint64_t> m_sources;
	static const int64_t LAST_CW_MAX_AGE_MS = 20000;
	std::mutex m_targets_mutex;

	// Connection tracking
	struct Connection {
		int softcam_fd;   // Original softcam socket
		int proxy_fd;     // Our end of socketpair (proxy_fd ↔ client_fd)
		int client_fd;    // ePMTClient's end of socketpair
		uint64_t serial;
		bool removed = false;
		int protocol = -1;
		std::vector<uint8_t> input;
		hdsdvbapi::Output toClient, toSoftcam;
		int64_t clientProgress = 0, softcamProgress = 0;
	};
	std::vector<std::shared_ptr<Connection>> m_connections;
	uint64_t m_nextConnection = 0;
	std::mutex m_connections_mutex;

	// Pipe for waking up poll() when connections change
	int m_wake_pipe[2];

	// Thread
	std::atomic<bool> m_running;
	pthread_t m_thread;
	static void* threadFunc(void* arg);
	void threadLoop();

	// Protocol parsing for CW interception
	bool processCwFromRawPacket(Connection &conn, const uint8_t* data, int len);
	void forgetConnection(uint64_t serial);
};

#endif // __dvbcwhandler_h
