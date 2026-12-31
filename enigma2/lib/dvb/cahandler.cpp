/* SoftCSA: the CA PMT server socket and the softcam protocol 3 (control words over the socket). GPL-2.0-only.
 * Protocol 3 client code by WXbet, Betacentauri, 2026; the CA PMT list logic comes from the enigma2 CA handler.
 * Modified by moneasoftware.com and hdsatelit.com, 2026: a server of its own (no lib/network in this tree), next to
 * the eDVBCAService of lib/dvb/pmt.cpp, which keeps its old client path to /tmp/camd.socket. */
#include <unistd.h>
#include <string.h>
#include <stdint.h>
#include <fcntl.h>
#include <errno.h>
#include <poll.h>
#include <strings.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <arpa/inet.h>
#include <linux/dvb/ca.h>
#include <lib/base/hdscalculator.h>
#if HDS_CALCULATOR
#include <map>
#include <memory>
#include <set>
#endif
#include <string>
#include <vector>
#include <mutex>
#include <time.h>

#include <lib/dvb/cahandler.h>
#include <lib/dvb/pmt.h>
#if HDS_CALCULATOR
#include <lib/dvb/demux.h>
#endif
#include <lib/dvb/cwhandler.h>
#include <lib/dvb/csaengine.h>
#include <lib/dvb/csasession.h>
#include <lib/base/eerror.h>
#include <lib/base/nconfig.h>
#include <lib/base/init.h>
#include <lib/base/init_num.h>
#include <lib/python/python.h>

namespace {
int64_t accessNowMs()
{
	timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return int64_t(ts.tv_sec) * 1000 + ts.tv_nsec / 1000000;
}

#if HDS_CALCULATOR
/* AS2807 (29.12.2026), LNX3112A (31.12.2026): an access module set to "pc-nodmx" has no demux of its own (HD Satelit Windows, Linux and OS). It asks for the ECM and EMM
 * sections with DMX_SET_FILTER on this connection and waits for them as FILTER_DATA; the request was skipped, so the module never saw an ECM. Each filter is a section
 * reader on the data demux of the service. The state is kept here, by client: the classes of the header are the same everywhere. */
struct NetFilter: public sigc::trackable
{
	ePMTClient *client = nullptr;
	uint32_t service = 0;
	uint8_t demux = 0, number = 0;
	ePtr<iDVBDemux> device;
	ePtr<iDVBSectionReader> reader;
	ePtr<eConnection> conn;
	~NetFilter()
	{
		if (reader) reader->stop();
		conn = nullptr;
		reader = nullptr;
	}
	void section(const uint8_t *data)
	{
		if (!data || client->closed()) return;
		size_t len = (((data[1] & 0x0F) << 8) | data[2]) + 3;
		if (len > 4096) return;
		std::vector<uint8_t> p{0xA5, uint8_t(service >> 24), uint8_t(service >> 16), uint8_t(service >> 8), uint8_t(service),
			0xFF, 0xFF, 0x00, 0x00, demux, number};
		p.insert(p.end(), data, data + len);
		client->writeBlock(reinterpret_cast<const char*>(p.data()), p.size());
	}
};

struct NetLink
{
	bool used = false; // the module asked for a filter: it has no demux and sends every key here
	uint32_t last = 0;
	std::map<uint32_t, std::set<uint16_t>> services; // the ECM PIDs of its CA PMT
	std::map<uint8_t, uint32_t> demuxes; // demux number of the module -> service, learned from the ECM filters
	std::map<uint16_t, std::unique_ptr<NetFilter>> filters;
};
std::map<const ePMTClient*, NetLink> netLinks;

bool netUsed(const ePMTClient *client)
{
	auto it = netLinks.find(client);
	return it != netLinks.end() && it->second.used;
}

void netForget(NetLink &link, uint32_t id)
{
	for (auto f = link.filters.begin(); f != link.filters.end(); )
		if (f->second->service == id) f = link.filters.erase(f);
		else ++f;
	for (auto d = link.demuxes.begin(); d != link.demuxes.end(); )
		if (d->second == id) d = link.demuxes.erase(d);
		else ++d;
	link.services.erase(id);
	if (link.last == id) link.last = link.services.empty() ? 0 : link.services.rbegin()->first;
}

/* p: the 5 bytes of protocol 3, then the CA PMT object; keeps the ECM PIDs of the service */
void netCapmt(const ePMTClient *client, const uint8_t *p, size_t n)
{
	if (n < 5 + 4 + 7) return;
	const uint32_t id = hdsdvbapi::word(p + 1);
	size_t pos = 5 + 3, len = p[pos++];
	if (len & 0x80)
	{
		size_t count = len & 0x7F;
		if (!count || count > 3 || pos + count > n) return;
		for (len = 0; count--; ) len = (len << 8) | p[pos++];
	}
	if (len < 7 || pos + len > n) return;
	const size_t stop = pos + len;
	size_t info = ((p[pos + 4] & 0x0F) << 8) | p[pos + 5];
	pos += 6;
	if (!info || pos + info > stop) return;
	NetLink &link = netLinks[client];
	if (p[pos] == CMD_NOT_SELECTED)
	{
		netForget(link, id);
		return;
	}
	std::set<uint16_t> pids;
	auto descriptors = [&](size_t from, size_t to) {
		while (from + 2 <= to && from + 2 + p[from + 1] <= to)
		{
			if (p[from] == 0x09 && p[from + 1] >= 4) pids.insert(((p[from + 4] & 0x1F) << 8) | p[from + 5]);
			from += 2 + p[from + 1];
		}
	};
	descriptors(pos + 1, pos + info);
	pos += info;
	while (pos + 5 <= stop)
	{
		size_t es = ((p[pos + 3] & 0x0F) << 8) | p[pos + 4];
		pos += 5;
		if (pos + es > stop) break;
		if (es) descriptors(pos + 1, pos + es);
		pos += es;
	}
	link.services[id] = pids;
	link.last = id;
}

/* p: demux number of the module, filter number, then PID, filter, mask and mode (16 bytes each), timeout, flags */
void netSetFilter(ePMTClient *client, const uint8_t *p)
{
	NetLink &link = netLinks[client];
	link.used = true;
	const uint16_t pid = ((p[2] & 0x1F) << 8) | p[3];
	const uint16_t key = (p[0] << 8) | p[1];
	link.filters.erase(key);
	uint32_t id = 0;
	auto learned = link.demuxes.find(p[0]);
	if (learned != link.demuxes.end() && link.services.count(learned->second)) id = learned->second;
	if (!id || !link.services[id].count(pid))
	{
		/* the service just announced first: two transponders can use the same ECM PID */
		auto last = link.services.find(link.last);
		if (last != link.services.end() && last->second.count(pid)) id = link.last;
		else
			for (auto &s : link.services)
				if (s.second.count(pid)) id = s.first;
	}
	if (!id) id = link.last; // CAT and EMM: not in the CA PMT
	auto service = link.services.find(id);
	if (!id || service == link.services.end()) return;
	if (service->second.count(pid)) link.demuxes[p[0]] = id;

	std::unique_ptr<NetFilter> f(new NetFilter);
	f->client = client;
	f->service = id;
	f->demux = p[0];
	f->number = p[1];
	/* the demux of the service itself, not its number: every card of the computer has a demux0 */
	if (eDVBCAService::dataDemux(id, f->device) || f->device->createSectionReader(eApp, f->reader) || !f->reader)
	{
		eDebug("[ePMTClient] section filter %u/%u: PID %04X, no data demux for service %u", p[0], p[1], pid, id);
		return;
	}
	f->reader->connectRead(sigc::mem_fun(*f, &NetFilter::section), f->conn);
	eDVBSectionFilterMask mask;
	memset(&mask, 0, sizeof(mask));
	mask.pid = pid;
	for (int i = 0; i < DMX_FILTER_SIZE && i < 16; ++i)
	{
		mask.data[i] = p[4 + i];
		mask.mask[i] = p[20 + i];
		mask.mode[i] = p[36 + i];
	}
	if (f->reader->start(mask))
	{
		eDebug("[ePMTClient] section filter %u/%u: PID %04X refused", p[0], p[1], pid);
		return;
	}
	eDebug("[ePMTClient] section filter %u/%u: PID %04X service %u", p[0], p[1], pid, id);
	link.filters[key] = std::move(f);
}

void netStopFilter(const ePMTClient *client, const uint8_t *p)
{
	auto it = netLinks.find(client);
	if (it != netLinks.end()) it->second.filters.erase(uint16_t((p[0] << 8) | p[1]));
}
#endif
}

eHdsAccesEvents *eHdsAccesEvents::getInstance()
{
	static eHdsAccesEvents *events = new eHdsAccesEvents;
	return events;
}

void eHdsAccesEvents::retryLive(const char *ref, int pts)
{
	// Deliver synchronously on the main loop, without retaining a player across a zap.
	if (ref && *ref && pts > 0)
		liveStall(ref, pts);
}

ePMTClient::ePMTClient(eDVBCAHandler *handler, int fd)
	: parent(handler), m_fd(fd), m_in(1024), receivedLength(0), receivedData(NULL), m_protocolVersion(-1),
	m_serverInfoReceived(false), m_closed(false)
{
	receivedTag[0] = 0;
	memset(receivedHeader, 0, sizeof(receivedHeader));
	int flags = fcntl(m_fd, F_GETFL, 0);
	if (flags >= 0)
		fcntl(m_fd, F_SETFL, flags | O_NONBLOCK);
	m_sn = eSocketNotifier::create(eApp, m_fd, eSocketNotifier::Read | eSocketNotifier::Priority |
		eSocketNotifier::Error | eSocketNotifier::Hungup);
	CONNECT(m_sn->activated, ePMTClient::notifier);
	m_write_timeout = eTimer::create(eApp);
	CONNECT(m_write_timeout->timeout, ePMTClient::closeClient);
}

ePMTClient::~ePMTClient()
{
#if HDS_CALCULATOR
	netLinks.erase(this);
#endif
	m_write_timeout->stop();
	m_sn = 0;
	eDVBCWHandler::getInstance()->removeConnection(m_fd);
	/* only our end of the socket pair: the thread of eDVBCWHandler sees it closed and closes the softcam socket itself
	   (closing that one from here could hit a descriptor number already reused while the thread still polls it) */
	if (m_fd >= 0)
		::close(m_fd);
	delete[] receivedData;
}

void ePMTClient::notifier(int what)
{
	if (m_closed)
		return;
	if (what & eSocketNotifier::Write)
		flushOutput();
	if (what & (eSocketNotifier::Read | eSocketNotifier::Priority))
	{
		char buf[4096];
		while (true)
		{
			ssize_t n = ::read(m_fd, buf, sizeof(buf));
			if (n > 0)
			{
				m_in.write(buf, n);
				if (n < (ssize_t)sizeof(buf))
					break;
				continue;
			}
			if (n == 0)
				what |= eSocketNotifier::Hungup;
			else if (errno != EAGAIN && errno != EINTR)
				what |= eSocketNotifier::Error;
			break;
		}
		if (m_in.size())
			dataAvailable();
	}
	if (what & (eSocketNotifier::Hungup | eSocketNotifier::Error))
		closeClient();
}

void ePMTClient::closeClient()
{
	if (m_closed) return;
	m_closed = true;
	m_write_timeout->stop();
	m_sn->stop();
	::shutdown(m_fd, SHUT_RDWR);
	if (parent) parent->connectionLost(this);
}

void ePMTClient::dataAvailable()
{
	while (!m_closed && m_in.size())
	{
		uint8_t frame[2048];
		int n = std::min(m_in.size(), int(sizeof(frame)));
		m_in.peek(frame, n);
		size_t header = 0;
		uint32_t tag = 0;
		int size = hdsdvbapi::frameSize(frame, n, m_protocolVersion, header, tag);
		if (!size) return;
		if (size < 0) { closeClient(); return; }
		m_in.skip(header);
		memset(receivedHeader, 0, sizeof(receivedHeader));
		if (header == 9) memcpy(receivedHeader, frame + 1, 4);
		receivedLength = 4;
		if (tag == 0x40106F86) processCaSetDescrPacket();
		else if (tag == 0xFFFF0002) processServerInfoPacket();
		else if (tag == 0xFFFF0003) processEcmInfoPacket();
#if HDS_CALCULATOR
		else if (tag == 0x403C6F2B || tag == 0x00006F2A)
		{
			uint8_t request[61]; // adapter number, then the request itself
			memset(request, 0, sizeof(request));
			int length = std::min<int>(size - header, sizeof(request));
			readBlock(reinterpret_cast<char*>(request), length);
			m_in.skip(size - header - length);
			if (tag == 0x403C6F2B) netSetFilter(this, request + 1);
			else netStopFilter(this, request + 1);
		}
		else if (netUsed(this) && tag == 0x400C6F88 && header == 9)
		{
			auto it = parent->m_service_state.find(hdsdvbapi::word(receivedHeader));
			if (it != parent->m_service_state.end() && it->second.generation == m_generation)
			{
				frame[header] = 0; // without a demux of its own the module counts our data demux as the adapter
				it->second.mode.set(frame + header);
			}
			m_in.skip(size - header);
		}
#endif
		else
		{
			if (m_pc_demux && tag == 0x400C6F88 && header == 9)
			{
				auto it = parent->m_service_state.find(hdsdvbapi::word(receivedHeader));
				if (it != parent->m_service_state.end() && it->second.generation == m_generation)
					it->second.mode.set(frame + header);
			}
			m_in.skip(size - header);
		}
		delete[] receivedData;
		receivedData = NULL;
		receivedLength = 0;
	}
}

int ePMTClient::writeBlock(const char *data, int len)
{
	return enqueue(data, len);
}

int ePMTClient::enqueue(const char *data, int len, uint32_t service)
{
	if (m_closed || len <= 0) return -1;
	if (size_t(len) > hdsdvbapi::Output::limit - m_output_size)
	{
		closeClient();
		return -1;
	}
	int sent = 0;
	if (m_output.empty())
	{
		// A writable local socket needs neither a heap queue nor GUI timer changes.
		// Keep only an unsent tail; a previous block always keeps FIFO ownership.
		while (sent < len)
		{
			ssize_t n = ::send(m_fd, data + sent, len - sent, MSG_NOSIGNAL);
			if (n > 0) { sent += n; continue; }
			if (n < 0 && errno == EINTR) continue;
			if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) break;
			closeClient();
			return -1;
		}
		if (sent == len)
		{
			if (service)
			{
				if (parent) parent->noteCapmt(this, service);
				eDVBCAService::notifyCapmtDelivered(service);
			}
			return m_closed ? -1 : len;
		}
	}
	OutputBlock block;
	block.service = service;
	block.bytes.append(data + sent, len - sent);
	m_output.push_back(std::move(block));
	m_output_size += len - sent;
	if (m_output.size() == 1) m_write_timeout->start(5000, true);
	flushOutput();
	return m_closed ? -1 : len; // accepted in the bounded queue, completion is signalled below
}

void ePMTClient::flushOutput()
{
	if (m_closed) return;
	while (!m_output.empty())
	{
		auto &block = m_output.front();
		size_t before = block.bytes.size();
		int result = block.bytes.flush(m_fd);
		m_output_size -= before - block.bytes.size();
		if (block.bytes.size() < before) m_write_timeout->start(5000, true);
		if (result < 0) { closeClient(); return; }
		if (result > 0) break;
		uint32_t service = block.service;
		m_output.pop_front();
		if (service)
		{
			if (parent) parent->noteCapmt(this, service);
			eDVBCAService::notifyCapmtDelivered(service);
		}
	}
	m_sn->setRequested(eSocketNotifier::Read | eSocketNotifier::Priority | eSocketNotifier::Error |
		eSocketNotifier::Hungup | (m_output.empty() ? 0 : eSocketNotifier::Write));
	if (m_output.empty()) m_write_timeout->stop();
}

void ePMTClient::sendClientInfo()
{
	// Send CLIENT_INFO to request Protocol 3 from the softcam
	// Note: CLIENT_INFO is sent WITHOUT 0xA5 wrapper - the protocol version
	// field (0x0003) tells the softcam we want Protocol 3 responses
	char data[20];
	memset(data, 0, sizeof(data));
	data[0] = 0xFF; // DVBAPI_CLIENT_INFO 0xFFFF0001
	data[1] = 0xFF;
	data[2] = 0x00;
	data[3] = 0x01;
	data[4] = 0x00; // DVBAPI_PROTOCOL_VERSION 3
	data[5] = 0x03;
	memcpy(data + 7, "Enigma2", 7);
	data[6] = 7;    // Text length

	eDebug("[ePMTClient] sendClientInfo");
	writeBlock((const char*)data, 14);
}

bool ePMTClient::processCaSetDescrPacket()
{
	// CA_SET_DESCR packet structure (Protocol 3):
	// - adapter index: 1 byte
	// - ca_descr_t: index(4) + parity(4) + cw(8) = 16 bytes
	// Total: 17 bytes after tag
	// Note: serviceId is in msgid (receivedHeader[0-3])
	int readDataLength = receivedLength - 4;
	int fixDataLength = 17;
	int read;
	uint32_t serviceId;

	if (receivedData == NULL)
		receivedData = new unsigned char[fixDataLength];
	if (bytesAvailable() < fixDataLength - readDataLength) return false;
	read = readBlock((char*)receivedData + readDataLength, fixDataLength - readDataLength);
	receivedLength += read;
	readDataLength += read;
	if (readDataLength == fixDataLength)
	{
		ca_descr_t descr;
		memcpy(&descr, receivedData + 1, sizeof(ca_descr_t));
		descr.index = ntohl(descr.index);
		descr.parity = ntohl(descr.parity);
		memcpy(&serviceId, receivedHeader, sizeof(uint32_t)); // msgid
		serviceId = ntohl(serviceId);
		if (descr.parity >= 2 || !eDVBCWHandler::getInstance()->acceptsCw(m_fd, serviceId))
			return true;
		parent->m_cw_count++;

		eServiceReferenceDVB service;
		if (parent->getServiceReference(service, serviceId) == 0)
		{
			/* the control word itself is never written to the log */
			eDebug("[ePMTClient] CaSetDescr: ServiceId %u, Parity %u, service %s", serviceId, descr.parity, service.toString().c_str());
			// Get CAID from ECM_INFO (if available)
			uint16_t caid = 0;
			std::map<uint32_t, uint16_t>::const_iterator it = m_caids.find(serviceId);
			if (it != m_caids.end())
				caid = it->second;
			parent->noteCw(service);
			auto &state = parent->m_service_state[serviceId];
			if (state.generation != m_generation) state = eDVBCAHandler::ServiceState();
			state.fd = m_fd; state.generation = m_generation;
			state.cw_at = accessNowMs(); ++state.words;
			state.caid = caid;
			bool wasStandard = state.standard;
			state.standard = m_pc_demux && receivedData[0] == 0 && state.mode.accepts(descr.index);
#if HDS_CALCULATOR
			state.standard = state.standard || (netUsed(this) && state.mode.accepts(descr.index));
#endif
			bool notify = state.standard && !wasStandard;
			state.mode = hdsdvbapi::StandardMode();
			eHdsAccesEvents::getInstance()->changed();
			parent->receivedCw(service, descr.parity, (const char*)descr.cw, caid, serviceId);
			if (notify) parent->standardReady(service);
		}
		else
			eDebug("[ePMTClient] CaSetDescr: ServiceId %u, Parity %u, no service", serviceId, descr.parity);
		return true;
	}
	return false;
}

bool ePMTClient::processServerInfoPacket()
{
	// SERVER_INFO packet structure:
	// - protocol version: 2 bytes (network byte order)
	// - info string length: 1 byte
	// - info string: variable
	int readDataLength = receivedLength - 4;
	int fixDataLength = 3; // 2 byte protocol version + 1 byte info len
	int read;

	if (receivedData == NULL)
		receivedData = new unsigned char[260]; // max 256 byte info + 3 bytes header + 1 NULL byte

	if (readDataLength < fixDataLength)
	{
		if (bytesAvailable() < fixDataLength - readDataLength) return false;
		read = readBlock((char*)receivedData + readDataLength, fixDataLength - readDataLength);
		receivedLength += read;
		readDataLength += read;
	}
	if (readDataLength >= fixDataLength)
	{
		readDataLength -= fixDataLength;
		int infoLength = receivedData[2];
		if (bytesAvailable() < infoLength - readDataLength) return false;
		read = readBlock((char*)receivedData + fixDataLength + readDataLength, infoLength - readDataLength);
		receivedLength += read;
		readDataLength += read;
		if (readDataLength == infoLength)
		{
			uint16_t serverProtocolVersion;
			memcpy(&serverProtocolVersion, receivedData, sizeof(uint16_t));
			serverProtocolVersion = ntohs(serverProtocolVersion);
			if (serverProtocolVersion < 3)
				m_protocolVersion = serverProtocolVersion;
			else
				m_protocolVersion = 3;
			receivedData[fixDataLength + infoLength] = '\0';
			m_serverInfo = std::string((const char*)receivedData + fixDataLength);
			eDebug("[ePMTClient] ServerInfo: Protocol %u, Info: %s", serverProtocolVersion, m_serverInfo.c_str());

			m_pc_demux = m_protocolVersion == 3 && !::access("/run/hds-csa-pc", F_OK);
			m_serverInfoReceived = true;
			if (parent)
				parent->serverInfoReceived(this);
			return true;
		}
	}
	return false;
}

bool ePMTClient::processEcmInfoPacket()
{
	// dataAvailable has already checked the complete frame, including all four strings.
	uint8_t data[15];
	if (bytesAvailable() < int(sizeof(data))) return false;
	readBlock(reinterpret_cast<char*>(data), sizeof(data));
	for (int i = 0; i < 4; ++i)
	{
		uint8_t length;
		readBlock(reinterpret_cast<char*>(&length), 1);
		m_in.skip(length); // Reader/source names are neither retained nor logged.
	}
	m_in.skip(1); // hops
	uint32_t serviceId = hdsdvbapi::word(receivedHeader);
	uint16_t program = (uint16_t(data[1]) << 8) | data[2];
	uint16_t caid = (uint16_t(data[3]) << 8) | data[4];
	uint16_t pid = (uint16_t(data[5]) << 8) | data[6];
	uint32_t provider = hdsdvbapi::word(data + 7);
	uint32_t ms = hdsdvbapi::word(data + 11);
	++parent->m_ecm_info_count;
	eServiceReferenceDVB service;
	if (m_protocolVersion == 3 && !parent->getServiceReference(service, serviceId) && service.getServiceID().get() == program)
	{
		m_caids[serviceId] = caid;
		parent->noteEcm(this, serviceId, program, caid, pid, provider, ms);
		eDebug("[ePMTClient] ECM Info msgid %u sid %04X caid %04X pid %04X prov %06X %ums",
			serviceId, program, caid, pid, provider, ms);
	}
	return true;
}

int ePMTClient::writeCAPMTObject(const char* capmt, int len, uint32_t service)
{
#if HDS_CALCULATOR
	if (m_protocolVersion == 3) netCapmt(this, reinterpret_cast<const uint8_t*>(capmt), size_t(len) + 5);
#endif
	if (m_pc_demux)
	{
		std::vector<uint8_t> copy(capmt, capmt + 5 + len);
		if (!hdsdvbapi::pcDemux(copy.data() + 5, len)) return -1;
		return enqueue(reinterpret_cast<const char*>(copy.data()), len + 5, service);
	}
	if (m_protocolVersion == 3)
		return enqueue(capmt, len + 5, service);
	return enqueue(capmt + 5, len, service); // skip the protocol 3 header
}

/*
 * Identify whether the connecting client is capable of dvbapi Protocol 3.
 * Uses SO_PEERCRED to get the PID, then reads /proc/<pid>/exe (or /proc/<pid>/comm) to
 * determine the binary. Old softcams which crash on CLIENT_INFO are left out; all the
 * others are assumed Protocol 3 capable.
 */
static bool isProtocol3CapableClient(int socket_fd)
{
#ifdef _WIN32
	// This listener is the loopback transport of the bundled Protocol 3 modules.
	struct sockaddr_in peer;
	socklen_t peer_len = sizeof(peer);
	return !getpeername(socket_fd, (struct sockaddr *)&peer, &peer_len) &&
		peer.sin_family == AF_INET && peer.sin_addr.s_addr == htonl(INADDR_LOOPBACK);
#else
	struct ucred cred;
	socklen_t len = sizeof(cred);
	if (getsockopt(socket_fd, SOL_SOCKET, SO_PEERCRED, &cred, &len) != 0)
	{
		eDebug("[eDVBCAHandler] SO_PEERCRED failed: %m, treating as legacy client");
		return false;
	}

	char exe_path[256];
	std::string proc_path = "/proc/" + std::to_string(cred.pid) + "/exe";
	ssize_t n = readlink(proc_path.c_str(), exe_path, sizeof(exe_path) - 1);
	if (n <= 0)
	{
		proc_path = "/proc/" + std::to_string(cred.pid) + "/comm";
		int fd = ::open(proc_path.c_str(), O_RDONLY | O_CLOEXEC);
		if (fd < 0)
		{
			eDebug("[eDVBCAHandler] open(%s) failed: %m, treating as legacy client", proc_path.c_str());
			return false;
		}
		n = ::read(fd, exe_path, sizeof(exe_path) - 1);
		::close(fd);
		if (n <= 0)
		{
			eDebug("[eDVBCAHandler] read(%s) failed: %m, treating as legacy client", proc_path.c_str());
			return false;
		}
		while (n > 0 && (exe_path[n - 1] == '\n' || exe_path[n - 1] == '\r'))
			--n;
	}
	exe_path[n] = '\0';

	const char* basename = strrchr(exe_path, '/');
	basename = basename ? basename + 1 : exe_path;

	/* softcams which do not know Protocol 3 */
	static const char* const legacy_softcams[] = {
		"cccam", "doscam", "evocamd", "gbox", "mgcamd",
		"newcs", "rqcamd", "scam", "wicardd", nullptr
	};

	for (const char* const* p = legacy_softcams; *p; ++p)
	{
		if (strncasecmp(basename, *p, strlen(*p)) == 0)
		{
			eDebug("[eDVBCAHandler] Legacy client identified: %s (pid %d), skipping Protocol 3", basename, cred.pid);
			return false;
		}
	}

	eDebug("[eDVBCAHandler] Protocol 3 capable client: %s (pid %d)", basename, cred.pid);
	return true;
#endif
}

eDVBCAHandler *eDVBCAHandler::instance = NULL;

/* HDSatelit 0.7.4: the verdicts on the keys (eDVBCSAEngine::checkKey, recorder thread) waiting for the main thread.
   A small ring under a lock and a non-blocking pipe: the recorder thread never waits for the main loop (a full ring or
   pipe loses the verdict and counts it). */
namespace
{
	struct KeyVerdict
	{
		uint8_t cw[8];
		uint8_t parity;
		uint8_t works;
	};
	const int VERDICTS_MAX = 32;
	std::mutex g_verdicts_lock;
	KeyVerdict g_verdicts[VERDICTS_MAX];
	int g_verdicts_count = 0;
	int g_verdict_wake = -1;  // write end of eDVBCAHandler::m_verdict_pipe

	void queueKeyVerdict(const uint8_t *cw, int parity, bool works)
	{
		{
			std::lock_guard<std::mutex> l(g_verdicts_lock);
			if (g_verdicts_count >= VERDICTS_MAX)
			{
				g_csa_counters.verdicts_lost.fetch_add(1, std::memory_order_relaxed);
				return;
			}
			KeyVerdict &v = g_verdicts[g_verdicts_count++];
			memcpy(v.cw, cw, 8);
			v.parity = parity ? 1 : 0;
			v.works = works ? 1 : 0;
		}
		const char c = 1;
		ssize_t w __attribute__((unused)) = ::write(g_verdict_wake, &c, 1);  // EAGAIN: a wake is pending already
	}

	/* "hdsk1" in the capabilities after "; " of the SERVER_INFO text: the softcam reads DVBAPI_HDS_CW_REPORT */
	bool takesKeyVerdicts(const std::string &info)
	{
		size_t p = info.rfind("; ");
		if (p == std::string::npos)
			return false;
		std::string caps = "," + info.substr(p + 2) + ",";
		return caps.find(",hdsk1,") != std::string::npos;
	}
}

void eDVBCAHandler::sendVerdicts(int)
{
	char buf[64];
	while (::read(m_verdict_pipe[0], buf, sizeof(buf)) > 0)
		;
	KeyVerdict v[VERDICTS_MAX];
	int n;
	{
		std::lock_guard<std::mutex> l(g_verdicts_lock);
		n = g_verdicts_count;
		memcpy(v, g_verdicts, n * sizeof(KeyVerdict));
		g_verdicts_count = 0;
	}
	for (int i = 0; i < n; ++i)
	{
		/* protocol 3: 0xA5, message id (4), DVBAPI_HDS_CW_REPORT 0xFFFF0F01, length (1), then version 1, verdict
		   (1 = the key worked), parity, the control word half (8) */
		unsigned char msg[21] = { 0xA5, 0, 0, 0, 0, 0xFF, 0xFF, 0x0F, 0x01, 11, 1 };
		msg[11] = v[i].works;
		msg[12] = v[i].parity;
		memcpy(msg + 13, v[i].cw, 8);
		bool sent = false;
		for (std::list<ePMTClient*>::iterator it = clients.begin(); it != clients.end(); ++it)
			if ((*it)->ready() && (*it)->protocolVersion() == 3 && takesKeyVerdicts((*it)->serverInfo()) &&
				(*it)->writeBlock((const char*)msg, sizeof(msg)) == (int)sizeof(msg))
				sent = true;
		(sent ? g_csa_counters.verdicts_sent : g_csa_counters.verdicts_lost).fetch_add(1, std::memory_order_relaxed);
	}
}

eDVBCAHandler::eDVBCAHandler()
	: m_listen_fd(-1), serviceLeft(eTimer::create(eApp)), m_cleanup(eTimer::create(eApp)), serviceIdCounter(1),
	m_protocol3_established(false), m_cw_count(0), m_ecm_info_count(0), m_connection(0), m_cw_connection(0)
{
	if (instance == NULL)
		instance = this;
	CONNECT(serviceLeft->timeout, eDVBCAHandler::serviceGone);
	CONNECT(m_cleanup->timeout, eDVBCAHandler::cleanupClients);
	m_stat_timer = eTimer::create(eApp);
	CONNECT(m_stat_timer->timeout, eDVBCAHandler::writeStat);
	m_stat_timer->start(2000, false);

	m_verdict_pipe[0] = m_verdict_pipe[1] = -1;
	if (instance == this && ::pipe2(m_verdict_pipe, O_NONBLOCK | O_CLOEXEC) == 0)
	{
		m_verdict_sn = eSocketNotifier::create(eApp, m_verdict_pipe[0], eSocketNotifier::Read);
		CONNECT(m_verdict_sn->activated, eDVBCAHandler::sendVerdicts);
		g_verdict_wake = m_verdict_pipe[1];
		g_csa_key_verdict.store(queueKeyVerdict, std::memory_order_release);
	}

#ifndef _WIN32
	// Only startup may remove a stale socket from a previous process.
	::unlink(PMT_SERVER_SOCKET);
#endif
	openListener();
}

void eDVBCAHandler::openListener()
{
#ifdef _WIN32
	m_listen_fd = ::socket(AF_INET, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
#else
	m_listen_fd = ::socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
#endif
	if (m_listen_fd < 0)
	{
		eWarning("[eDVBCAHandler] socket failed (%m)");
		return;
	}
#ifdef _WIN32
	// The native compatibility headers cannot express SOCK_NONBLOCK in socket().
	if (fcntl(m_listen_fd, F_SETFL, O_NONBLOCK) < 0)
	{
		::close(m_listen_fd);
		m_listen_fd = -1;
		return;
	}
#endif
#ifdef _WIN32
	struct sockaddr_in addr;
	memset(&addr, 0, sizeof(addr));
	addr.sin_family = AF_INET;
	addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
	addr.sin_port = htons(19006);
#else
	struct sockaddr_un addr;
	memset(&addr, 0, sizeof(addr));
	addr.sun_family = AF_UNIX;
	strncpy(addr.sun_path, PMT_SERVER_SOCKET, sizeof(addr.sun_path) - 1);
#endif
	bool bound = ::bind(m_listen_fd, (struct sockaddr *)&addr, sizeof(addr)) == 0;
	if (!bound || ::listen(m_listen_fd, 5) < 0)
	{
		eWarning("[eDVBCAHandler] cannot listen on %s (%m)", PMT_SERVER_SOCKET);
#ifndef _WIN32
		if (bound)
			::unlink(PMT_SERVER_SOCKET);
#endif
		::close(m_listen_fd);
		m_listen_fd = -1;
		return;
	}
#ifndef _WIN32
	::chmod(PMT_SERVER_SOCKET, 0666);
#endif
	m_listen_sn = eSocketNotifier::create(eApp, m_listen_fd, eSocketNotifier::Read);
	CONNECT(m_listen_sn->activated, eDVBCAHandler::listenActivated);
	eDebug("[eDVBCAHandler] listening on %s", PMT_SERVER_SOCKET);
}

bool eDVBCAHandler::ensureListener()
{
#ifndef _WIN32
	// A package script may unlink the name while the kernel still has the
	// listening descriptor. Leave accepted connections and service state alone.
	struct stat st;
	if (::lstat(PMT_SERVER_SOCKET, &st) == 0)
		return S_ISSOCK(st.st_mode) && m_listen_fd >= 0;
	if (errno != ENOENT)
		return false;
	if (m_listen_fd >= 0)
	{
		if (m_listen_sn)
			m_listen_sn->stop();
		m_listen_sn = 0;
		::close(m_listen_fd);
		m_listen_fd = -1;
		eWarning("[eDVBCAHandler] missing %s, reopening listener", PMT_SERVER_SOCKET);
	}
	openListener();
#endif
	return m_listen_fd >= 0;
}

// Called on the main loop after package scripts have finished.
bool hdsCheckCAPMTListener()
{
	eDVBCAHandler *handler = eDVBCAHandler::getInstance();
	return handler && handler->ensureListener();
}

eDVBCAHandler::~eDVBCAHandler()
{
	if (instance == this)
		instance = NULL;
	if (m_verdict_pipe[0] >= 0)
	{
		/* a verdict already in queueKeyVerdict may still write one byte: the pipe is left open (one per process) */
		g_csa_key_verdict.store(nullptr, std::memory_order_release);
		m_verdict_sn = 0;
	}
	m_listen_sn = 0;
	if (m_listen_fd >= 0)
	{
		::close(m_listen_fd);
		::unlink(PMT_SERVER_SOCKET);
	}
	if (!clients.empty())
		eDVBCWHandler::getInstance()->finishPmtConnections();
	for (auto client : clients)
		delete client;
	clients.clear();
}

void eDVBCAHandler::listenActivated(int what)
{
	while (true)
	{
		int fd = ::accept4(m_listen_fd, NULL, NULL, SOCK_CLOEXEC);
		if (fd < 0)
			break;
		newConnection(fd);
	}
}

void eDVBCAHandler::newConnection(int socket)
{
	/* SO_PEERCRED must be called on the original accept() fd */
	bool protocol3_capable = isProtocol3CapableClient(socket);

	// Route through eDVBCWHandler proxy for MainLoop-independent CW delivery
	int client_fd = eDVBCWHandler::getInstance()->addConnection(socket);
	if (client_fd < 0)
	{
		eWarning("[eDVBCAHandler] eDVBCWHandler proxy failed, rejecting connection");
		::close(socket);
		return;
	}
	ePMTClient *client = new ePMTClient(this, client_fd);
	clients.push_back(client);

	/* nothing is sent before the SERVER_INFO answer: the softcam takes the protocol of a demux from the first CA PMT */
	if (protocol3_capable && !eDVBCSAEngine::dmxCsa.load())
		client->sendClientInfo();
	/* old softcams get nothing here: they have the old path (/tmp/camd.socket) */
}

void eDVBCAHandler::connectionLost(ePMTClient *client)
{
	for (auto it = m_service_state.begin(); it != m_service_state.end(); )
		if (it->second.fd == client->fd()) it = m_service_state.erase(it);
		else ++it;
	eHdsAccesEvents::getInstance()->changed();
	eHdsAccesEvents::getInstance()->lost();
	eDebug("[eDVBCAHandler] client disconnected");
	/* deleted from the main loop, outside the callback of its own socket notifier */
	m_cleanup->start(0, true);
}

void eDVBCAHandler::cleanupClients()
{
	bool had = m_protocol3_established;
	for (std::list<ePMTClient*>::iterator it = clients.begin(); it != clients.end(); )
	{
		if ((*it)->closed())
		{
			delete *it;
			it = clients.erase(it);
		}
		else
			++it;
	}
	bool any = false;
	for (std::list<ePMTClient*>::iterator it = clients.begin(); it != clients.end(); ++it)
		if ((*it)->ready())
			any = true;
	m_protocol3_established = any;
	if (had && !any)
	{
		m_cw_connection = 0;
		m_cw_services.clear();
		eDebug("[eDVBCAHandler] last Protocol 3 client disconnected, falling back to legacy sendCAPMT");
		eDVBCAService::resendLegacy();
	}
}

static uint64_t tripletKey(const eServiceReferenceDVB &ref)
{
	return ((uint64_t)ref.getOriginalNetworkID().get() << 32) | ((uint64_t)ref.getTransportStreamID().get() << 16) |
		(uint64_t)ref.getServiceID().get();
}

void eDVBCAHandler::noteCw(const eServiceReferenceDVB &service)
{
	if (!m_cw_connection++)
		eDebug("[eDVBCAHandler] the softcam delivers control words over the socket (software descrambling works)");
	m_cw_services.insert(tripletKey(service));
}

void eDVBCAHandler::writeStat()
{
	ensureListener();
	char text[2048];
	/* 0.7.4: schimbari_paritate, chei_intarziate (the word received after the change), expectations, asteptare_ms
	   (total), asteptare_max_ms, asteptari_expirate (eDVBCSAEngine::releaseHolds); chei_verificate,
	   chei_gresite (the key of a new period that does not decrypt a PES start: the module line gave a wrong word) */
	int n = snprintf(text, sizeof(text),
		"biblioteca=%d\nclient=%d\nprotocol=%d\ngata=%d\nconexiune=%lu\ndovedit=%d\ncuvinte=%lu\ncuvinte_legatura=%lu\n"
		"ecm=%lu\nservicii_cu_cuvinte=%zu\nactive=%d\ndescifrate=%llu\nanulate=%llu\nchei=%llu\n"
		"schimbari_paritate=%llu\nchei_intarziate=%llu\nasteptari=%llu\nasteptare_ms=%llu\nasteptare_max_ms=%llu\n"
		"asteptari_expirate=%llu\nchei_verificate=%llu\nchei_gresite=%llu\nverdicte_trimise=%llu\nverdicte_pierdute=%llu\n"
		"anulate_fara_cheie=%llu\nanulate_payload_invalid=%llu\nanulate_start_video=%llu\nanulate_decodor=%llu\n",
		eDVBCSAEngine::isAvailable() ? 1 : 0, m_protocol3_established ? 1 : 0, protocolVersion(), softCsaReady() ? 1 : 0,
		m_connection, (m_protocol3_established && m_cw_connection) ? 1 : 0, m_cw_count, m_cw_connection, m_ecm_info_count,
		m_cw_services.size(), eDVBCSASession::activeCount(), g_csa_counters.descrambled.load(),
		g_csa_counters.nulled.load(), g_csa_counters.keys.load(), g_csa_counters.flips.load(),
		g_csa_counters.late.load(), g_csa_counters.waits.load(), g_csa_counters.wait_ms.load(),
		g_csa_counters.wait_max_ms.load(), g_csa_counters.wait_expired.load(), g_csa_counters.key_checks.load(),
		g_csa_counters.bad_keys.load(), g_csa_counters.verdicts_sent.load(), g_csa_counters.verdicts_lost.load(),
		g_csa_counters.nulled_no_key.load(), g_csa_counters.nulled_bad_payload.load(),
		g_csa_counters.nulled_video_start.load(), g_csa_counters.nulled_decoder.load());
	if (n <= 0 || n >= (int)sizeof(text) || m_stat_last == text)
		return;
	m_stat_last = text;
	const char *tmp = "/tmp/hds-softcsa.stat.tmp";
	int fd = ::open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
	if (fd < 0)
		return;
	bool ok = ::write(fd, text, n) == n;
	::close(fd);
	if (!ok || ::rename(tmp, "/tmp/hds-softcsa.stat") < 0)
		::unlink(tmp);
}

bool eDVBCAHandler::cwReceivedFor(const eServiceReferenceDVB &service) const
{
	auto id = m_service_ids.find(service);
	if (id == m_service_ids.end()) return false;
	auto state = m_service_state.find(id->second);
	return state != m_service_state.end() && state->second.cw_at &&
		accessNowMs() - state->second.cw_at < 20000;
}

void eDVBCAHandler::serverInfoReceived(ePMTClient *client)
{
	client->setGeneration(++m_connection);
	m_protocol3_established = true;
	distributeCAPMT(client);
	softcamConnected();
	eHdsAccesEvents::getInstance()->changed();
}

uint32_t eDVBCAHandler::serviceId(const eServiceReferenceDVB &ref)
{
	/* the same id for a service every time, so the softcam always sees the same message id for it */
	std::map<eServiceReferenceDVB, uint32_t>::const_iterator it = m_service_ids.find(ref);
	if (it != m_service_ids.end())
		return it->second;
	uint32_t id = serviceIdCounter++;
	m_service_ids[ref] = id;
	return id;
}

void eDVBCAHandler::serviceRegistered()
{
	serviceLeft->stop();
}

void eDVBCAHandler::capmtBuilt(eDVBCAService *service, bool isUpdate)
{
	if (!m_protocol3_established)
		return;
	int list_management = isUpdate ? LIST_UPDATE : (eDVBCAService::numberOfBuiltServices() == 1 ? LIST_ONLY : LIST_ADD);
	for (std::list<ePMTClient*>::iterator it = clients.begin(); it != clients.end(); ++it)
		if ((*it)->ready())
			service->writeCAPMTObject(*it, list_management);
}

bool eDVBCAHandler::retryServiceStartup(eDVBCAService *service)
{
	if (!service || !m_protocol3_established || clients.size() != 1)
		return false;
	ePMTClient *client = clients.front();
	if (!client->ready() || client->protocolVersion() != 3)
		return false;
	// Recreate only this subscription. The bounded output queue preserves the
	// stop/start order, including a partial write; other services keep playing.
	if (service->writeCAPMTObject(client, LIST_UPDATE, CMD_NOT_SELECTED) < 0)
		return false;
	int list = eDVBCAService::numberOfServices() == 1 ? LIST_ONLY : LIST_ADD;
	return service->writeCAPMTObject(client, list) >= 0;
}

void eDVBCAHandler::serviceRemoved(eDVBCAService *service)
{
	m_service_state.erase(service->getId());
	eServiceReferenceDVB ref;
	if (!getServiceReference(ref, service->getId())) m_cw_services.erase(tripletKey(ref));
	/* the softcam stops descrambling this service (switching to a free service would leave it descrambling) */
	if (!m_protocol3_established || service->getCAPMTVersion() < 0)
		return;
	for (std::list<ePMTClient*>::iterator it = clients.begin(); it != clients.end(); ++it)
	{
		if ((*it)->ready())
		{
			eDebug("[eDVBCAHandler] sending CMD_NOT_SELECTED for service %s", service->toString().c_str());
			service->writeCAPMTObject(*it, LIST_UPDATE, CMD_NOT_SELECTED);
		}
	}
}

void eDVBCAHandler::serviceListChanged()
{
	distributeCAPMT();
	/* the clients close only when no service comes back for a while (a standby cycle); 10 s, not 2: a zap with a slow
	   PMT left the list empty for more than 2 s and the softcam was dropped in the middle of the zap */
	serviceLeft->startLongTimer(10);
}

void eDVBCAHandler::serviceGone()
{
	if (eDVBCAService::numberOfServices())
		return;
	// A standby cycle removes the last service and later starts the same one
	// again. Drop Protocol 3 clients here so the softcam cannot retain the old
	// demux/descrambler association across that cycle. The client reconnects
	// and receives a fresh CAPMT when playback resumes.
	if (!clients.empty())
		eDebug("[eDVBCAHandler] no more services, closing %zu client connections", clients.size());
	for (std::list<ePMTClient*>::iterator it = clients.begin(); it != clients.end(); ++it)
		delete *it;
	clients.clear();
	m_protocol3_established = false;
	m_service_state.clear();
	m_cw_services.clear();
	m_cw_connection = 0;
}

void eDVBCAHandler::distributeCAPMT(ePMTClient *only)
{
	/* the list of CA PMT objects to each connected client; only services with a CA PMT built */
	std::vector<eDVBCAService*> ready_services;
	eDVBCAService::builtServices(ready_services);
	if (ready_services.empty())
		return;
	for (std::list<ePMTClient*>::iterator it = clients.begin(); it != clients.end(); ++it)
	{
		if (!(*it)->ready() || (only && *it != only))
			continue;
		for (size_t idx = 0; idx < ready_services.size(); ++idx)
		{
			unsigned char list_management = (idx == 0) ? LIST_FIRST : LIST_MORE;
			if (idx == ready_services.size() - 1)
				list_management |= LIST_LAST;
			ready_services[idx]->writeCAPMTObject(*it, list_management);
		}
	}
}

int eDVBCAHandler::getServiceReference(eServiceReferenceDVB &service, uint32_t serviceId)
{
	return eDVBCAService::findById(serviceId, service);
}

int eDVBCAHandler::protocolVersion() const
{
	int v = -1;
	for (std::list<ePMTClient*>::const_iterator it = clients.begin(); it != clients.end(); ++it)
		if ((*it)->ready() && (*it)->protocolVersion() > v)
			v = (*it)->protocolVersion();
	return v;
}

std::string eDVBCAHandler::serverInfo() const
{
	for (std::list<ePMTClient*>::const_iterator it = clients.begin(); it != clients.end(); ++it)
		if ((*it)->ready())
			return (*it)->serverInfo();
	return "";
}

static bool extendedCw(const std::string &info)
{
	/* the capabilities after "; " in the info text: e1... = extended CW api, the key follows the mode */
	size_t p = info.rfind("; ");
	if (p == std::string::npos)
		return false;
	std::string caps = "," + info.substr(p + 2) + ",";
	return caps.find(",e1") != std::string::npos;
}

/* defined only where the recorder can descramble (lib/dvb/demux.cpp, every receiver since 0.7.4): elsewhere the weak symbol
   stays 0 and software descrambling is not offered (the relay goes on as before) */
extern bool hdsSoftCsaInRecorder __attribute__((weak));

// Applied at configuration initialization, before the first service.
void hdsAlegeDmxCsa(bool activ)
{
	eDVBCSAEngine::dmxCsa.store(activ);
}

static bool recorderCanDescramble()
{
	std::string setare;
	if (!ePythonConfigQuery::getConfigValue("config.misc.hds_softcsa", setare) &&
		(setare == "true" || setare == "false" || setare == "dmxcsa"))
		ePythonConfigQuery::getConfigValue("config.misc.hds_softcsa_pornire", setare);
	if (setare == "False")
		return false;
	return &hdsSoftCsaInRecorder != 0 && hdsSoftCsaInRecorder;
}

bool eDVBCAHandler::softCsaReady() const
{
	if (!recorderCanDescramble() || !eDVBCSAEngine::isAvailable())
		return false;
	for (std::list<ePMTClient*>::const_iterator it = clients.begin(); it != clients.end(); ++it)
		if ((*it)->ready() && (*it)->protocolVersion() >= 3 && extendedCw((*it)->serverInfo()))
			return true;
	return false;
}

extern void PutToDict(ePyObject &dict, const char*key, long value); // defined in dvb/frontend.cpp
extern void PutToDict(ePyObject &dict, const char*key, const char *value);

PyObject *hdsSoftCsaStare()
{
	ePyObject r = PyDict_New();
	eDVBCAHandler *h = eDVBCAHandler::getInstance();
	bool lib = eDVBCSAEngine::isAvailable();
	PutToDict(r, "dmxcsa", (long)eDVBCSAEngine::dmxCsa.load());
	PutToDict(r, "biblioteca", (long)lib);
	PutToDict(r, "diagnostic", 1L);
	PutToDict(r, "receptor", (long)recorderCanDescramble());
	PutToDict(r, "versiune", lib ? eDVBCSAEngine::getLibraryVersion().c_str() : "");
	PutToDict(r, "cale_biblioteca", lib ? eDVBCSAEngine::getLibraryPath().c_str() : "");
	PutToDict(r, "lot", (long)(lib ? eDVBCSAEngine::getBatchSize() : 0));
	PutToDict(r, "client", (long)(h && h->clientConnected()));
	PutToDict(r, "protocol", (long)(h ? h->protocolVersion() : -1));
	std::string info = h ? h->serverInfo() : std::string();
	PutToDict(r, "modul", info.c_str());
	PutToDict(r, "extins", (long)extendedCw(info));
	PutToDict(r, "gata", (long)(h && h->softCsaReady()));
	PutToDict(r, "cuvinte", (long)(h ? h->cwCount() : 0));
	PutToDict(r, "ecm", (long)(h ? h->ecmInfoCount() : 0));
	PutToDict(r, "descifrate", (long)g_csa_counters.descrambled.load());
	PutToDict(r, "anulate", (long)g_csa_counters.nulled.load());
	PutToDict(r, "anulate_fara_cheie", (long)g_csa_counters.nulled_no_key.load());
	PutToDict(r, "anulate_payload_invalid", (long)g_csa_counters.nulled_bad_payload.load());
	PutToDict(r, "anulate_start_video", (long)g_csa_counters.nulled_video_start.load());
	PutToDict(r, "anulate_decodor", (long)g_csa_counters.nulled_decoder.load());
	PutToDict(r, "chei", (long)g_csa_counters.keys.load());
	PutToDict(r, "chei_verificate", (long)g_csa_counters.key_checks.load());
	PutToDict(r, "chei_gresite", (long)g_csa_counters.bad_keys.load());
	PutToDict(r, "active", (long)eDVBCSASession::activeCount());
	PutToDict(r, "conexiune", (long)(h ? h->connection() : 0));
	PutToDict(r, "dovedit", (long)(h && h->clientConnected() && h->cwProven()));
	return r;
}

unsigned long eDVBCAHandler::cwGeneration(uint32_t id) const
{
	auto it = m_service_state.find(id);
	if (it != m_service_state.end() && it->second.cw_at && accessNowMs() - it->second.cw_at < 20000 &&
		eDVBCWHandler::getInstance()->acceptsCw(it->second.fd, id)) return it->second.generation;
	return 0;
}

uint32_t eDVBCAHandler::standardId(const eServiceReferenceDVB &ref) const
{
	auto id = m_service_ids.find(ref);
	if (id == m_service_ids.end()) return 0;
	auto it = m_service_state.find(id->second);
	return it != m_service_state.end() && it->second.standard &&
		cwGeneration(id->second) && softCsaReady() ? id->second : 0;
}

bool eDVBCAHandler::cwProven() const
{
	for (const auto &entry : m_service_state)
		if (entry.second.cw_at && accessNowMs() - entry.second.cw_at < 20000) return true;
	return false;
}

void eDVBCAHandler::noteCapmt(ePMTClient *client, uint32_t id)
{
	eServiceReferenceDVB ref;
	if (getServiceReference(ref, id)) return;
	auto &state = m_service_state[id];
	if (state.fd != client->fd() && state.cw_at) return;
	if (state.generation != client->generation()) state = ServiceState();
	state.fd = client->fd(); state.generation = client->generation();
	state.capmt_at = accessNowMs();
	eHdsAccesEvents::getInstance()->changed();
}

void eDVBCAHandler::noteEcm(ePMTClient *client, uint32_t id, uint16_t program, uint16_t caid,
	uint16_t pid, uint32_t provider, uint32_t ms)
{
	eServiceReferenceDVB ref;
	if (client->protocolVersion() != 3 || getServiceReference(ref, id) || ref.getServiceID().get() != program)
		return;
	auto old = m_service_state.find(id);
	if (old != m_service_state.end() && old->second.fd != client->fd() && old->second.cw_at)
		return;
	auto &state = m_service_state[id];
	if (state.generation != client->generation()) state = ServiceState();
	state.fd = client->fd(); state.generation = client->generation();
	state.caid = caid; state.pid = pid; state.provider = provider;
	state.ecm_ms = ms; state.ecm_at = accessNowMs();
	eHdsAccesEvents::getInstance()->changed();
}

PyObject *eDVBCAHandler::accessTiming(const eServiceReferenceDVB &ref, const eDVBCSASession *live) const
{
	auto id = m_service_ids.find(ref);
	if (id == m_service_ids.end()) Py_RETURN_NONE;
	auto it = m_service_state.find(id->second);
	if (it == m_service_state.end()) Py_RETURN_NONE;
	const auto &s = it->second;
	// CW notification on the main loop and delivery on the proxy thread are
	// independent. Direct hardware writes by the module are invisible here.
	int64_t observed = 0, returned = 0;
	if (live && live->isActive())
		eDVBCWHandler::getInstance()->liveTiming(s.fd, id->second, live->timingEngine(), observed, returned);
	return Py_BuildValue("(kLLLiLL)", s.generation, (long long)s.capmt_at,
		(long long)s.ecm_at, (long long)s.cw_at, live ? 1 : 0,
		(long long)observed, (long long)returned);
}

PyObject *eDVBCAHandler::serviceState(const eServiceReferenceDVB &ref) const
{
	ePyObject result = PyDict_New();
	PutToDict(result, "ref", ref.toString().c_str());
	PutToDict(result, "sid", (long)ref.getServiceID().get());
	PutToDict(result, "tsid", (long)ref.getTransportStreamID().get());
	PutToDict(result, "onid", (long)ref.getOriginalNetworkID().get());
	unsigned long packets, good, bad;
	eDVBCSASession::serviceProgress(ref, packets, good, bad);
	PutToDict(result, "pachete", (long)packets);
	PutToDict(result, "pes_bune", (long)good);
	PutToDict(result, "pes_gresite", (long)bad);
	auto id = m_service_ids.find(ref);
	if (id != m_service_ids.end())
	{
		auto it = m_service_state.find(id->second);
		if (it != m_service_state.end())
		{
			const auto &state = it->second;
			PutToDict(result, "conexiune", (long)state.generation);
			PutToDict(result, "caid", (long)state.caid);
			PutToDict(result, "pid", (long)state.pid);
			PutToDict(result, "provid", (long)state.provider);
			PutToDict(result, "ecm_ms", (long)state.ecm_ms);
			PutToDict(result, "capmt_varsta_ms", (long)(state.capmt_at ? accessNowMs() - state.capmt_at : -1));
			PutToDict(result, "ecm_varsta_ms", (long)(state.ecm_at ? accessNowMs() - state.ecm_at : -1));
			PutToDict(result, "cw_varsta_ms", (long)(state.cw_at ? accessNowMs() - state.cw_at : -1));
			PutToDict(result, "cuvinte", (long)state.words);
		}
	}
	return result;
}

PyObject *hdsAccesServiciu(const char *text)
{
	if (text && *text)
	{
		eServiceReference ref{std::string(text)};
		auto handler = eDVBCAHandler::getInstance();
		if (handler && ref.type == eServiceReference::idDVB)
			return handler->serviceState(static_cast<const eServiceReferenceDVB&>(ref));
	}
	return PyDict_New();
}

int hdsSoftCsaCanal(const char *ref)
{
	if (!ref || !*ref)
		return -1;
	eServiceReference r{std::string(ref)};
	if (r.type != eServiceReference::idDVB)
		return -1;
	eDVBCAHandler *h = eDVBCAHandler::getInstance();
	if (h && h->cwReceivedFor((eServiceReferenceDVB&)r))
		return 2;
	return eDVBCSASession::cachedCsaAlt((eServiceReferenceDVB&)r);
}

eAutoInitP0<eDVBCAHandler> init_eDVBCAHandler(eAutoInitNumbers::dvb, "CA handler (softcam socket)");
