/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com. GPL-2.0-only.
 * Framing for the local DVBAPI byte stream. No search inside payloads. */
#ifndef HDS_DVBAPI_STREAM_H
#define HDS_DVBAPI_STREAM_H
#include <cstddef>
#include <cstdint>
#include <vector>
#include <sys/socket.h>
#include <errno.h>

namespace hdsdvbapi {
inline uint32_t word(const uint8_t *p)
{
	return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}

/* Add descriptor 0x85 to a serialized CA PMT copy. The stored legacy object
 * stays byte-for-byte unchanged. Type bits follow the DVBAPI wire contract:
 * viewing (including PiP) = 0, recording = 1, stream server = 7. */
inline std::vector<uint8_t> withUsage(const uint8_t *p, size_t n, uint32_t mask)
{
	if (n < 10 || p[0] != 0x9f || p[1] != 0x80 || p[2] != 0x32) return {};
	size_t start = 4;
	size_t length = p[3];
	if (p[3] & 0x80)
	{
		size_t count = p[3] & 0x7f;
		if (!count || count > 3 || n < 4 + count) return {};
		length = 0;
		for (size_t i = 0; i < count; ++i) length = (length << 8) | p[start++];
	}
	if (length < 7 || start + length != n || length + 6 > 65535) return {};
	size_t info = ((p[start + 4] & 15) << 8) | p[start + 5];
	if (!info || info + 6 > length || info + 6 > 4095) return {};
	std::vector<uint8_t> out{0x9f, 0x80, 0x32};
	size_t total = length + 6;
	if (total < 128) out.push_back(total);
	else if (total < 256) { out.push_back(0x81); out.push_back(total); }
	else { out.push_back(0x82); out.push_back(total >> 8); out.push_back(total); }
	size_t base = out.size();
	out.insert(out.end(), p + start, p + start + 6 + info);
	out[base + 4] = (out[base + 4] & 0xf0) | ((info + 6) >> 8);
	out[base + 5] = info + 6;
	out.insert(out.end(), {0x85, 4, uint8_t(mask >> 24), uint8_t(mask >> 16), uint8_t(mask >> 8), uint8_t(mask)});
	out.insert(out.end(), p + start + 6 + info, p + n);
	return out;
}

/* Only on the private protocol 3 copy, after withUsage has validated
 * the envelope. The PC interface addresses local filters by demux and
 * adapter, whereas the receiver interface uses CA mask and demux. */
inline bool pcDemux(uint8_t *p, size_t n)
{
	if (n < 11 || p[0] != 0x9f || p[1] != 0x80 || p[2] != 0x32) return false;
	size_t pos = 4;
	size_t len = p[3];
	if (len & 128)
	{
		size_t count = len & 127;
		if (!count || count > 3 || n < pos + count + 7) return false;
		len = 0;
		while (count--) len = (len << 8) | p[pos++];
	}
	if (pos + len != n) return false;
	size_t info = ((p[pos + 4] & 15) << 8) | p[pos + 5];
	pos += 6;
	if (!info || pos + info > n) return false;
	size_t end = pos + info;
	++pos; // ca_pmt_cmd_id
	while (pos + 2 <= end)
	{
		size_t next = pos + 2 + p[pos + 1];
		if (next > end) return false;
		if (p[pos] == 0x82)
		{
			if (p[pos + 1] != 2) return false;
			p[pos + 2] = p[pos + 3];
			p[pos + 3] = 0; // the integrated SM1 tuners share adapter0
			return true;
		}
		pos = next;
	}
	return false;
}

/* Per service and connection. A handshake or a word for another
 * descrambler slot is not evidence that the module selected DVB-CSA. */
struct StandardMode {
	uint32_t slot = 0;
	bool standard = false;
	void set(const uint8_t *mode)
	{
		slot = word(mode + 1);
		standard = mode[0] == 0 && word(mode + 5) == 0;
	}
	bool accepts(uint32_t index) const { return standard && slot == index; }
};

/* 0: incomplete, -1: unknown/malformed, positive: complete frame length.
 * SERVER_INFO can be unwrapped before protocol 3 has been negotiated. */
inline int frameSize(const uint8_t *p, size_t n, int protocol, size_t &header, uint32_t &tag)
{
	if (!n) return 0;
	bool wrapped = p[0] == 0xA5;
	if (protocol == 3 && !wrapped) return -1;
	header = wrapped ? 9 : 4;
	if (n < header) return 0;
	tag = word(p + header - 4);
	size_t end = header;
	switch (tag)
	{
		case 0x40106F86: end += 17; break; // CA_SET_DESCR
		case 0x400C6F88: end += 13; break; // CA_SET_DESCR_MODE
		case 0x40086F87: end += 9; break;  // CA_SET_PID
		case 0x403C6F2B: end += 61; break; // DMX_SET_FILTER
		case 0x00006F2A: end += 5; break;  // DMX_STOP
		case 0xFFFF0002: // SERVER_INFO
			if (n < end + 3) return 0;
			end += 3 + p[end + 2];
			break;
		case 0xFFFF0003: // ECM_INFO, four length-prefixed strings, then hops
			end += 15;
			for (int i = 0; i < 4; ++i)
			{
				if (n <= end) return 0;
				end += 1 + p[end];
			}
			++end;
			break;
		default: return -1;
	}
	return n < end ? 0 : int(end);
}

/* A bounded byte queue shared by the proxy and the main-loop client.
 * A blocked peer retains every byte. A caller supplies its own timeout. */
class Output {
	std::vector<uint8_t> bytes;
	size_t offset = 0;
public:
	static constexpr size_t limit = 256 * 1024;
	size_t size() const { return bytes.size() - offset; }
	bool append(const void *data, size_t len)
	{
		if (len > limit - size()) return false;
		if (offset) { bytes.erase(bytes.begin(), bytes.begin() + offset); offset = 0; }
		const uint8_t *p = static_cast<const uint8_t*>(data);
		bytes.insert(bytes.end(), p, p + len);
		return true;
	}
	/* -1 fatal, 0 drained, 1 blocked. EINTR never consumes a byte. */
	int flush(int fd)
	{
		while (size())
		{
			ssize_t n = ::send(fd, bytes.data() + offset, size(), MSG_NOSIGNAL);
			if (n > 0) { offset += n; continue; }
			if (n < 0 && errno == EINTR) continue;
			if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return 1;
			return -1;
		}
		bytes.clear(); offset = 0;
		return 0;
	}
};
}
#endif
