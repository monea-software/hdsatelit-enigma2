/* SoftCSA (software descrambling of CSA-ALT with libdvbcsa). GPL-2.0-only.
 * Authors: WXbet, Betacentauri, 2026.
 * Modified by moneasoftware.com and hdsatelit.com, 2026 */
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
 * - Forwards requests to the softcam in FIFO order
 * - Additionally intercepts CA_SET_DESCR packets and calls setKey() directly
 *
 * This ensures CW delivery continues even when the MainLoop is blocked.
 * The MainLoop receives complete notifications for signal handling. If its
 * bounded backlog fills, only whole new notifications are omitted, after CW
 * delivery. No incomplete message is removed from its FIFO. setKey() is called
 * from this thread, independently of notification delivery.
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
	// Server shutdown only, after the listener has stopped accepting clients.
	void finishPmtConnections();
	bool acceptsCw(int client_fd, uint32_t serviceId);
	// Fresh dispatch only, excluding cache replays and other engines on this service.
	bool liveTiming(int client_fd, uint32_t serviceId, const eDVBCSAEngine *engine,
		int64_t &observed, int64_t &returned);

	// Numeric observations only. A word interval is not a measured wait for a
	// key, and neither a received word nor a GUI notification proves playback.
	struct Diagnostic {
		uint64_t generation = 0, connection = 0, words = 0, replays = 0;
		uint64_t input_bytes = 0, omitted_frames = 0;
		int64_t now_ms = 0, registered_ms = 0, word_age_ms = -1, word_gap_ms = -1;
		int64_t gui_idle_ms = 0;
		size_t gui_pending = 0, partial_input = 0;
	};
	// expected_generation=0 obtains the current token. A delayed observer must
	// pass that token: a stop/zap/re-registration invalidates its observation.
	bool diagnostic(uint32_t serviceId, eDVBCSAEngine *engine,
		uint64_t expected_generation, Diagnostic &result);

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
		uint64_t generation = 0, words = 0, replays = 0;
		int64_t registered_ms = 0, last_word_ms = 0, word_gap_ms = -1, reported_ms = 0;
		uint64_t last_connection = 0;
		int64_t returned_ms = 0;
	};
	std::multimap<uint32_t, CwTarget> m_targets;
	uint64_t m_nextTarget = 0;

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
		int64_t closeAfterEof = 0;
		uint64_t inputBytes = 0, omittedFrames = 0;
		bool guiPressure = false;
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
