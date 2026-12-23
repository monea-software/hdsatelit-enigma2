/* SoftCSA (software descrambling of CSA-ALT with libdvbcsa). GPL-2.0-only.
 * Authors: WXbet, Betacentauri, 2026.
 * Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <lib/dvb/cwhandler.h>
#include <lib/base/eerror.h>

#include <unistd.h>
#include <string.h>
#include <poll.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/socket.h>
#include <linux/dvb/ca.h>
#include <arpa/inet.h>
#include <time.h>

static int64_t monotonicMs()
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

eDVBCWHandler* eDVBCWHandler::instance = nullptr;

eDVBCWHandler* eDVBCWHandler::getInstance()
{
	if (!instance)
		instance = new eDVBCWHandler();
	return instance;
}

eDVBCWHandler::eDVBCWHandler()
	: m_running(false)
	, m_thread(0)
{
	m_wake_pipe[0] = -1;
	m_wake_pipe[1] = -1;

	if (pipe2(m_wake_pipe, O_NONBLOCK | O_CLOEXEC) != 0)
	{
		eWarning("[eDVBCWHandler] Failed to create wake pipe: %m");
		return;
	}

	m_running = true;
	if (pthread_create(&m_thread, nullptr, threadFunc, this) != 0)
	{
		eWarning("[eDVBCWHandler] Failed to create thread: %m");
		m_running = false;
		return;
	}

	eDebug("[eDVBCWHandler] Started");
}

eDVBCWHandler::~eDVBCWHandler()
{
	m_running = false;

	// Wake up poll
	if (m_wake_pipe[1] >= 0)
	{
		char c = 'q';
		ssize_t ret __attribute__((unused)) = ::write(m_wake_pipe[1], &c, 1);
	}

	if (m_thread)
		pthread_join(m_thread, nullptr);

	// Close all connections
	{
		std::lock_guard<std::mutex> lock(m_connections_mutex);
		for (auto& conn : m_connections)
		{
			if (conn->softcam_fd >= 0) ::close(conn->softcam_fd);
			if (conn->proxy_fd >= 0) ::close(conn->proxy_fd);
			// client_fd is owned by ePMTClient
		}
		m_connections.clear();
	}

	if (m_wake_pipe[0] >= 0) ::close(m_wake_pipe[0]);
	if (m_wake_pipe[1] >= 0) ::close(m_wake_pipe[1]);

	eDebug("[eDVBCWHandler] Stopped");
}

void eDVBCWHandler::registerEngine(uint32_t serviceId, eDVBCSAEngine* engine, uint8_t ecm_mode, int64_t replay_after_ms)
{
	std::lock_guard<std::mutex> lock(m_targets_mutex);

	// Check if this exact engine is already registered for this serviceId
	auto range = m_targets.equal_range(serviceId);
	for (auto it = range.first; it != range.second; ++it)
	{
		if (it->second.engine == engine)
		{
			// Already registered - just update ecm_mode
			it->second.ecm_mode = ecm_mode;
			eDebug("[eDVBCWHandler] Registered engine for serviceId %u, ecm_mode=0x%02X", serviceId, ecm_mode);
			return;
		}
	}

	// New engine for this serviceId (e.g. Timeshift alongside Live)
	CwTarget target;
	target.engine = engine;
	target.ecm_mode = ecm_mode;
	target.generation = ++m_nextTarget;
	target.registered_ms = monotonicMs();
	// An existing live/recording engine proves that this subscription continues.
	// A returning live zap must not feed words from its previous visit to the decoder.
	target.replay_after_ms = range.first == range.second ? replay_after_ms : 0;
	auto added = m_targets.insert({serviceId, target});
	eDebug("[eDVBCWHandler] diagnostic mono_ms=%lld generation=%llu reason=registered",
		(long long)target.registered_ms, (unsigned long long)target.generation);
	engine->allowInitialWait();
	eDebug("[eDVBCWHandler] Registered engine for serviceId %u, ecm_mode=0x%02X", serviceId, ecm_mode);

	// HDSatelit: the control words already received for this service, at once
	auto last = m_last_cw.find(serviceId);
	if (last != m_last_cw.end())
	{
		int64_t now = monotonicMs();
		for (int parity = 0; parity < 2; ++parity)
		{
			if (last->second.when_ms[parity] && last->second.when_ms[parity] >= target.replay_after_ms &&
				now - last->second.when_ms[parity] < LAST_CW_MAX_AGE_MS)
			{
				engine->setKey(parity, ecm_mode, last->second.cw[parity]);
				++added->second.replays;
				eDebug("[eDVBCWHandler] last control word of serviceId %u given (parity %d)", serviceId, parity);
			}
		}
	}
}

void eDVBCWHandler::unregisterEngine(uint32_t serviceId, eDVBCSAEngine* engine)
{
	std::lock_guard<std::mutex> lock(m_targets_mutex);
	auto range = m_targets.equal_range(serviceId);
	for (auto it = range.first; it != range.second; ++it)
	{
		if (it->second.engine == engine)
		{
			eDebug("[eDVBCWHandler] diagnostic mono_ms=%lld generation=%llu reason=unregistered words=%llu replays=%llu",
				(long long)monotonicMs(), (unsigned long long)it->second.generation,
				(unsigned long long)it->second.words, (unsigned long long)it->second.replays);
			m_targets.erase(it);
			eDebug("[eDVBCWHandler] Unregistered engine for serviceId %u", serviceId);
			return;
		}
	}
	eDebug("[eDVBCWHandler] Unregister: no engine found for serviceId %u", serviceId);
}

void eDVBCWHandler::updateEcmMode(uint32_t serviceId, eDVBCSAEngine* engine, uint8_t ecm_mode)
{
	std::lock_guard<std::mutex> lock(m_targets_mutex);
	auto range = m_targets.equal_range(serviceId);
	for (auto it = range.first; it != range.second; ++it)
	{
		if (it->second.engine == engine)
		{
			if (it->second.ecm_mode != ecm_mode)
			{
				eDebug("[eDVBCWHandler] Updated ecm_mode for serviceId %u to 0x%02X", serviceId, ecm_mode);
				it->second.ecm_mode = ecm_mode;
				auto last = m_last_cw.find(serviceId);
				if (last != m_last_cw.end())
					for (int parity = 0; parity < 2; ++parity)
						if (last->second.when_ms[parity] && last->second.when_ms[parity] >= it->second.replay_after_ms &&
							monotonicMs() - last->second.when_ms[parity] < LAST_CW_MAX_AGE_MS)
						{
							engine->setKey(parity, ecm_mode, last->second.cw[parity]);
							++it->second.replays;
						}
			}
			return;
		}
	}
}

int eDVBCWHandler::addConnection(int softcam_fd)
{
	int pair[2];
	if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0, pair) != 0)
	{
		eWarning("[eDVBCWHandler] socketpair failed: %m");
		return -1;
	}

#ifdef _WIN32
	// Windows socketpair() emulates a TCP pair; flags in its type are zero.
	// Both ends must preserve the nonblocking contract of the CW proxy.
	if (fcntl(pair[0], F_SETFL, O_NONBLOCK) < 0 || fcntl(pair[1], F_SETFL, O_NONBLOCK) < 0)
	{
		::close(pair[0]);
		::close(pair[1]);
		return -1;
	}
#endif
	// Set softcam_fd to non-blocking for our poll loop
	int flags = fcntl(softcam_fd, F_GETFL, 0);
	if (flags >= 0)
		fcntl(softcam_fd, F_SETFL, flags | O_NONBLOCK);

	auto conn = std::make_shared<Connection>();
	conn->softcam_fd = softcam_fd;
	conn->proxy_fd = pair[0];
	conn->client_fd = pair[1];
	{
		std::lock_guard<std::mutex> lock(m_connections_mutex);
		conn->serial = ++m_nextConnection;
		m_connections.push_back(conn);
	}

	// Wake up poll loop to pick up new connection
	char c = 'w';
	ssize_t ret __attribute__((unused)) = ::write(m_wake_pipe[1], &c, 1);

	eDebug("[eDVBCWHandler] Added connection: softcam_fd=%d, proxy_fd=%d, client_fd=%d", softcam_fd, pair[0], pair[1]);
	return pair[1]; // return the fd for ePMTClient
}

void eDVBCWHandler::finishPmtConnections()
{
#ifdef __linux__
	// Some pmt_mode 6 peers reset framing on read EOF but retain protocol 3
	// on POLLHUP. Let them read EOF before the last local descriptor closes.
	// Otherwise they skip five bytes of the next unwrapped CLIENT_INFO.
	std::vector<pollfd> pending;
	{
		std::lock_guard<std::mutex> lock(m_connections_mutex);
		for (const auto &c : m_connections)
		{
			if (c->removed || c->protocol != 3) continue;
			int fd = fcntl(c->softcam_fd, F_DUPFD_CLOEXEC, 0);
			if (fd < 0) continue;
			if (::shutdown(fd, SHUT_WR) == 0)
				pending.push_back({fd, 0, 0});
			else
				::close(fd);
		}
	}
	// The proxy still owns the original descriptors. Wait outside the lock,
	// with one deadline for all peers including any that ignore EOF.
	int64_t deadline = monotonicMs() + 250;
	while (!pending.empty())
	{
		int remaining = deadline - monotonicMs();
		if (remaining <= 0) break;
		if (::poll(pending.data(), pending.size(), remaining) < 0)
		{
			if (errno == EINTR) continue;
			break;
		}
		for (size_t i = pending.size(); i-- > 0; )
			if (pending[i].revents)
			{
				::close(pending[i].fd);
				pending[i] = pending.back();
				pending.pop_back();
			}
	}
	for (const auto &p : pending) ::close(p.fd);
#endif
}

void eDVBCWHandler::removeConnection(int client_fd)
{
	std::lock_guard<std::mutex> lock(m_connections_mutex);
	for (auto &conn : m_connections)
		if (conn->client_fd == client_fd)
		{
			conn->removed = true;
			forgetConnection(conn->serial);
		}
	char c = 'w';
	ssize_t ret __attribute__((unused)) = ::write(m_wake_pipe[1], &c, 1);
}

bool eDVBCWHandler::acceptsCw(int client_fd, uint32_t serviceId)
{
	std::lock_guard<std::mutex> lock(m_connections_mutex);
	for (const auto &conn : m_connections)
		if (conn->client_fd == client_fd && !conn->removed)
		{
			std::lock_guard<std::mutex> targets(m_targets_mutex);
			auto source = m_sources.find(serviceId);
			return source != m_sources.end() && source->second == conn->serial;
		}
	return false;
}

bool eDVBCWHandler::liveTiming(int client_fd, uint32_t serviceId, const eDVBCSAEngine *engine,
	int64_t &observed, int64_t &returned)
{
	// The UI sampler must never wait for the proxy or the engine.
	std::unique_lock<std::mutex> connections(m_connections_mutex, std::try_to_lock);
	if (!connections) return false;
	std::unique_lock<std::mutex> targets(m_targets_mutex, std::try_to_lock);
	if (!targets) return false;
	auto range = m_targets.equal_range(serviceId);
	for (auto it = range.first; it != range.second; ++it)
	{
		const auto &t = it->second;
		if (t.engine != engine || !t.last_connection) continue;
		for (const auto &c : m_connections)
			if (!c->removed && c->client_fd == client_fd && c->serial == t.last_connection)
			{
				observed = t.last_word_ms;
				returned = t.returned_ms;
				return true;
			}
	}
	return false;
}

bool eDVBCWHandler::diagnostic(uint32_t serviceId, eDVBCSAEngine *engine,
	uint64_t expected_generation, Diagnostic &result)
{
	// Same lock order as removeConnection/acceptsCw; no socket or GUI I/O.
	std::lock_guard<std::mutex> connections(m_connections_mutex);
	std::lock_guard<std::mutex> targets(m_targets_mutex);
	result = Diagnostic();
	auto range = m_targets.equal_range(serviceId);
	for (auto it = range.first; it != range.second; ++it)
	{
		const auto &t = it->second;
		if (t.engine != engine || (expected_generation && expected_generation != t.generation)) continue;
		result.generation = t.generation;
		result.now_ms = monotonicMs();
		result.registered_ms = t.registered_ms;
		result.words = t.words;
		result.replays = t.replays;
		result.word_age_ms = t.words ? result.now_ms - t.last_word_ms : -1;
		result.word_gap_ms = t.word_gap_ms;
		auto source = m_sources.find(serviceId);
		if (source != m_sources.end())
			for (const auto &c : m_connections)
				if (!c->removed && c->serial == source->second)
				{
					result.connection = c->serial;
					result.input_bytes = c->inputBytes;
					result.omitted_frames = c->omittedFrames;
					result.gui_pending = c->toClient.size();
					result.partial_input = c->input.size();
					result.gui_idle_ms = c->toClient.size() ? result.now_ms - c->clientProgress : 0;
					break;
				}
		return true;
	}
	return false;
}

void eDVBCWHandler::forgetConnection(uint64_t serial)
{
	std::lock_guard<std::mutex> lock(m_targets_mutex);
	for (auto it = m_sources.begin(); it != m_sources.end(); )
		if (it->second == serial)
		{
			auto range = m_targets.equal_range(it->first);
			for (auto target = range.first; target != range.second; ++target) target->second.engine->clearKeys();
			m_last_cw.erase(it->first);
			it = m_sources.erase(it);
		}
		else ++it;
}

void* eDVBCWHandler::threadFunc(void* arg)
{
	static_cast<eDVBCWHandler*>(arg)->threadLoop();
	return nullptr;
}

void eDVBCWHandler::threadLoop()
{
	uint8_t buf[4096];
	while (m_running)
	{
		std::vector<std::shared_ptr<Connection>> snapshot;
		std::vector<pollfd> pfds;
		pfds.push_back({m_wake_pipe[0], POLLIN, 0});
		{
			std::lock_guard<std::mutex> lock(m_connections_mutex);
			snapshot = m_connections;
			for (const auto &c : snapshot)
			{
				pfds.push_back({c->softcam_fd, short(POLLIN | (c->toSoftcam.size() ? POLLOUT : 0)), 0});
				pfds.push_back({c->proxy_fd, short(POLLIN | (c->toClient.size() ? POLLOUT : 0)), 0});
			}
		}
		int ret = ::poll(pfds.data(), pfds.size(), 250);
		if (ret < 0) { if (errno == EINTR) continue; break; }
		if (pfds[0].revents & POLLIN)
			while (::read(m_wake_pipe[0], buf, sizeof(buf)) > 0) {}
		for (size_t i = 0; i < snapshot.size(); ++i)
		{
			auto &c = *snapshot[i];
			// Only this thread closes proxy descriptors. A snapshot cannot use a recycled fd.
			std::lock_guard<std::mutex> lock(m_connections_mutex);
			bool dead = c.removed;
			const char *reason __attribute__((unused)) = "stop";
#ifdef __linux__
			if (c.closeAfterEof)
			{
				// No late SERVER_INFO may promote this half-closed socket.
				if (!dead && !pfds[1 + i * 2].revents && monotonicMs() < c.closeAfterEof)
					continue;
				dead = true;
				reason = "handshake-timeout";
			}
#endif
			for (int direction = 0; direction < 2 && !dead; ++direction)
			{
				short events = pfds[1 + i * 2 + direction].revents;
				int source = direction ? c.proxy_fd : c.softcam_fd;
				int destination = direction ? c.softcam_fd : c.proxy_fd;
				auto &queue = direction ? c.toSoftcam : c.toClient;
				auto &progress = direction ? c.softcamProgress : c.clientProgress;
				if (events & POLLIN)
				{
					ssize_t n;
					do { n = ::read(source, buf, sizeof(buf)); } while (n < 0 && errno == EINTR);
					if (n > 0)
					{
						if (!direction)
						{
							c.inputBytes += n;
							if (!processCwFromRawPacket(c, buf, n)) { dead = true; reason = "protocol"; }
						}
						if (direction)
						{
							if (!queue.size()) progress = monotonicMs();
							if (!queue.append(buf, n)) { dead = true; reason = "module-queue"; }
						}
					}
					else if (!n || (errno != EAGAIN && errno != EWOULDBLOCK))
					{ dead = true; reason = direction ? "gui-read" : "module-read"; }
				}
				if (!dead && queue.size())
				{
					size_t before = queue.size();
					if (queue.flush(destination) < 0)
					{ dead = true; reason = direction ? "module-write" : "gui-write"; }
					if (queue.size() < before) progress = monotonicMs();
					// The UI notification may wait while its main loop is busy.
					// Keys were already applied above. Only a stuck softcam peer
					// expires here; whole UI notifications are bounded below.
					bool wasDead = dead;
					if (direction && queue.size() && monotonicMs() - progress >= 5000) dead = true;
					if (!wasDead && dead) reason = "module-timeout";
					if (!direction && !queue.size() && c.guiPressure)
					{
						eDebug("[eDVBCWHandler] diagnostic mono_ms=%lld connection=%llu reason=gui-drained omitted_frames=%llu input_bytes=%llu",
							(long long)monotonicMs(), (unsigned long long)c.serial,
							(unsigned long long)c.omittedFrames, (unsigned long long)c.inputBytes);
						c.guiPressure = false;
					}
				}
				if (!dead && (events & (POLLHUP | POLLERR | POLLNVAL)))
				{ dead = true; reason = direction ? "gui-peer" : "module-peer"; }
			}
#ifdef __linux__
			// Recover even after an abrupt restart. Until SERVER_INFO the
			// only outgoing message is CLIENT_INFO. Never time out a legacy
			// client with no greeting, or an already negotiated connection.
			if (!dead && c.protocol < 0 && c.softcamProgress && !c.toSoftcam.size() &&
				monotonicMs() - c.softcamProgress >= 5000)
			{
				eDebug("[eDVBCWHandler] SERVER_INFO timeout, ending PMT negotiation");
				::shutdown(c.softcam_fd, SHUT_WR);
				c.closeAfterEof = monotonicMs() + 500;
			}
#endif
			if (dead)
			{
				eDebug("[eDVBCWHandler] diagnostic mono_ms=%lld connection=%llu reason=%s input_bytes=%llu gui_pending=%zu partial_input=%zu omitted_frames=%llu",
					(long long)monotonicMs(), (unsigned long long)c.serial, reason,
					(unsigned long long)c.inputBytes, c.toClient.size(), c.input.size(), (unsigned long long)c.omittedFrames);
				forgetConnection(c.serial);
				::close(c.softcam_fd); ::close(c.proxy_fd);
				for (auto it = m_connections.begin(); it != m_connections.end(); ++it)
					if (it->get() == &c) { m_connections.erase(it); break; }
			}
		}
	}
}

bool eDVBCWHandler::processCwFromRawPacket(Connection &conn, const uint8_t *data, int len)
{
	conn.input.insert(conn.input.end(), data, data + len);
	size_t consumed = 0;
	while (consumed < conn.input.size())
	{
		const uint8_t *frame = conn.input.data() + consumed;
		size_t header = 0;
		uint32_t tag = 0;
		int size = hdsdvbapi::frameSize(frame, conn.input.size() - consumed, conn.protocol, header, tag);
		if (!size) break;
		if (size < 0)
		{
			eDebug("[eDVBCWHandler] unsupported or malformed frame, reconnecting without scanning payload");
			return false;
		}
		if (tag == 0xFFFF0002)
			conn.protocol = std::min(3, (frame[header] << 8) | frame[header + 1]);
		if (tag == 0x40106F86 && header == 9 && conn.protocol >= 3)
		{
			uint32_t serviceId = hdsdvbapi::word(frame + 1);
			uint32_t parity = hdsdvbapi::word(frame + header + 5);
			const uint8_t *cw = frame + header + 9;
			if (parity < 2)
			{
				std::lock_guard<std::mutex> lock(m_targets_mutex);
				if (!serviceId || (m_sources.size() >= 1024 && !m_sources.count(serviceId))) return false;
				auto source = m_sources.emplace(serviceId, conn.serial).first;
				if (source->second == conn.serial)
				{
					LastCw &last = m_last_cw[serviceId];
					last.connection = conn.serial;
					memcpy(last.cw[parity], cw, 8);
					last.when_ms[parity] = monotonicMs();
					auto range = m_targets.equal_range(serviceId);
					for (auto it = range.first; it != range.second; ++it)
					{
						auto &t = it->second;
						t.word_gap_ms = t.words ? last.when_ms[parity] - t.last_word_ms : -1;
						t.last_word_ms = last.when_ms[parity];
						++t.words;
						t.engine->setKey(parity, t.ecm_mode, cw);
						t.returned_ms = monotonicMs();
						t.last_connection = conn.serial;
						// Rate-limited observations, never a claim of late ECM or
						// decoded frames. TS/PTS are outside this proxy.
						if (t.words == 1 || t.last_word_ms - t.reported_ms >= 5000)
						{
							eDebug("[eDVBCWHandler] diagnostic mono_ms=%lld generation=%llu connection=%llu reason=word-observed words=%llu replays=%llu word_gap_ms=%lld gui_pending=%zu omitted_frames=%llu",
								(long long)t.last_word_ms, (unsigned long long)t.generation, (unsigned long long)conn.serial,
								(unsigned long long)t.words, (unsigned long long)t.replays, (long long)t.word_gap_ms,
								conn.toClient.size(), (unsigned long long)conn.omittedFrames);
							t.reported_ms = t.last_word_ms;
						}
					}
				}
			}
		}
		// Notifications are framed before queuing. A busy UI must neither
		// stop key delivery nor receive a truncated protocol message: keep
		// the queued prefix intact, and omit only a whole new notification
		// when its bounded backlog is full. TS and keys do not use this queue.
		if (!conn.toClient.size()) conn.clientProgress = monotonicMs();
		bool queued = conn.toClient.append(frame, size);
		if (!queued)
		{
			++conn.omittedFrames;
			if (!conn.guiPressure)
				eDebug("[eDVBCWHandler] diagnostic mono_ms=%lld connection=%llu reason=gui-full gui_idle_ms=%lld gui_pending=%zu omitted_frames=%llu",
					(long long)monotonicMs(), (unsigned long long)conn.serial,
					(long long)(monotonicMs() - conn.clientProgress), conn.toClient.size(), (unsigned long long)conn.omittedFrames);
			conn.guiPressure = true;
		}
		consumed += size;
	}
	conn.input.erase(conn.input.begin(), conn.input.begin() + consumed);
	return conn.input.size() <= 2048;
}
