/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 * FCC driver interface. Command numbers are ABI, arguments are values, not addresses.
 * Preparation does not touch the audio/video decoders of the displayed channel.
 */
#ifndef HDS_FCC_DRIVER_H
#define HDS_FCC_DRIVER_H

#include <cerrno>
#include <cstdio>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

namespace hdsfcc {
struct System {
	virtual ~System() {}
	virtual bool device(int index) {
		char path[32]; std::snprintf(path, sizeof(path), "/dev/fcc%d", index);
		struct stat st;
		return !::stat(path, &st) && S_ISCHR(st.st_mode);
	}
	virtual int open(int index) {
		char path[32]; std::snprintf(path, sizeof(path), "/dev/fcc%d", index);
		return ::open(path, O_RDWR | O_CLOEXEC);
	}
	virtual int command(int fd, unsigned long op, unsigned long value) { return ::ioctl(fd, op, value); }
	virtual void close(int fd) { ::close(fd); }
};

class Pool {
	System &sys;
	std::vector<int> nodes;
	std::vector<bool> used;
public:
	explicit Pool(System &s): sys(s) {
		/* Bounded, including sparse device numbering. Never open devices to probe support. */
		for (int n = 0; n < 32; ++n)
			if (sys.device(n)) { nodes.push_back(n); used.push_back(false); }
	}
	int count() const { return nodes.size(); }
	int acquire(int &slot) {
		slot = -1;
		for (unsigned n = 0; n < nodes.size(); ++n)
			if (!used[n]) {
				int fd = sys.open(nodes[n]);
				if (fd >= 0) { used[n] = true; slot = n; return fd; }
			}
		return -1;
	}
	void release(int slot, int fd) {
		if (slot >= 0 && unsigned(slot) < used.size() && used[slot]) {
			sys.close(fd); used[slot] = false;
		}
	}
	int command(int fd, unsigned long op, unsigned long value = 0) {
		int r;
		do { r = sys.command(fd, op, value); } while (r < 0 && errno == EINTR);
		return r;
	}
};

class Session {
	Pool &pool;
	int fd = -1, slot = -1;
	bool prepared = false, decoding = false;
	int frontend = -1, video = -1, codec = -1, pcr = -1;
	Session(const Session &) = delete;
	Session &operator=(const Session &) = delete;
public:
	enum Command { videoPid = 100, pcrPid = 102, videoCodec = 103, frontendId = 105,
		prepare = 106, stop = 107, decode = 108, stopDecode = 109 };
	explicit Session(Pool &p): pool(p) {}
	~Session() { reset(); }
	bool ready() const { return prepared; }
	bool showing() const { return decoding; }
	int configure(int fe, int vp, int type, int pp) {
		if (fe < 0 || vp <= 0 || vp >= 0x1fff || pp < 0 || pp >= 0x1fff)
			return -1;
		/* The FCC ABI uses the video stream type numbering of the DVB driver. */
		if (type != 0 && type != 1 && type != 3 && type != 4 && type != 5 && type != 6 && type != 7)
			return -1;
		if (prepared && frontend == fe && video == vp && codec == type && pcr == pp)
			return 0;
		reset();
		fd = pool.acquire(slot);
		if (fd < 0) return -1;
		if (pool.command(fd, frontendId, fe) < 0 || pool.command(fd, pcrPid, pp) < 0 ||
			pool.command(fd, videoPid, vp) < 0 || pool.command(fd, videoCodec, type) < 0 ||
			pool.command(fd, prepare) < 0) {
			/* Also stop a partially configured driver, before giving the slot back. */
			pool.command(fd, stop); pool.release(slot, fd); fd = slot = -1;
			return -1;
		}
		frontend = fe; video = vp; codec = type; pcr = pp; prepared = true;
		return 0;
	}
	int show() {
		if (!prepared) return -1;
		if (!decoding) {
			if (pool.command(fd, decode) < 0) return -1;
			decoding = true;
		}
		return 0;
	}
	void reset() {
		if (fd >= 0) {
			if (decoding) pool.command(fd, stopDecode);
			pool.command(fd, stop);
			pool.release(slot, fd);
		}
		fd = slot = -1; prepared = decoding = false;
		frontend = video = codec = pcr = -1;
	}
};
}
#endif
