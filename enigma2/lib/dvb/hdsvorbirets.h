/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * Bounded, passive clear-audio copy after descrambling. No decoder or driver operations. */
#ifndef HDS_VORBIRE_TS_H
#define HDS_VORBIRE_TS_H
#include <atomic>
#include <chrono>
#include <cstring>
#include <mutex>
#include <vector>

class HdsVorbireTs
{
	std::atomic<int> wanted{-1};
	std::atomic<long long> access{0};
	std::atomic<bool> dropped{false};
	std::mutex mutex;
	unsigned char bytes[65536];
	size_t used = 0;
	int continuity = -1;
	bool gap = true, started = false;
	static long long now()
	{
		return std::chrono::duration_cast<std::chrono::milliseconds>(
			std::chrono::steady_clock::now().time_since_epoch()).count();
	}
	void reset() { used = 0; continuity = -1; gap = true; started = false; }
public:
	void stop()
	{
		wanted.store(-1);
		std::lock_guard<std::mutex> lock(mutex);
		reset();
	}
	bool take(int pid, std::vector<unsigned char> &out, bool &discontinuity)
	{
		if (pid <= 0 || pid >= 8191) return false;
		std::unique_lock<std::mutex> lock(mutex, std::try_to_lock);
		if (!lock.owns_lock()) return false;
		if (wanted.load() != pid || now() - access.load() > 1000 || dropped.exchange(false)) reset();
		wanted.store(pid);
		access.store(now());
		out.assign(bytes, bytes + used);
		discontinuity = gap;
		used = 0; gap = false;
		return true;
	}
	void feedPes(const unsigned char *data, size_t size)
	{
		if (wanted.load() < 0 || now() - access.load() > 1000) return;
		std::unique_lock<std::mutex> lock(mutex, std::try_to_lock);
		if (!lock.owns_lock()) { dropped.store(true); return; }
		if (dropped.exchange(false) || used + size > sizeof(bytes)) reset();
		if (size > sizeof(bytes)) return;
		std::memcpy(bytes + used, data, size);
		used += size;
	}
	void feed(const unsigned char *data, size_t size)
	{
		int pid = wanted.load();
		if (pid < 0 || now() - access.load() > 1000) return;
		std::unique_lock<std::mutex> lock(mutex, std::try_to_lock);
		if (!lock.owns_lock()) { dropped.store(true); return; }
		if (wanted.load() != pid) return;
		if (dropped.exchange(false)) reset();
		for (size_t pos = 0; pos + 188 <= size; pos += 188)
		{
			const unsigned char *p = data + pos;
			if (p[0] != 0x47) { reset(); return; }
			if ((((p[1] & 31) << 8) | p[2]) != pid) continue;
			if ((p[1] & 0x80) || (p[3] & 0xc0)) { reset(); continue; }
			int afc = (p[3] >> 4) & 3;
			if (!afc) { reset(); continue; }
			int offset = 4;
			if (afc & 2)
			{
				if (p[4] > 183 || ((afc & 1) && p[4] > 182)) { reset(); continue; }
				if (p[4] && (p[5] & 0x80)) reset();
				offset += 1 + p[4];
			}
			if (!(afc & 1)) continue;
			int cc = p[3] & 15;
			if (cc == continuity) continue;  // duplicate packet
			if (continuity >= 0 && cc != ((continuity + 1) & 15)) reset();
			continuity = cc;
			if (p[1] & 0x40) started = true;
			if (!started) continue;  // wait for a complete PES after every loss
			size_t n = 188 - offset;
			if (used + n > sizeof(bytes))
			{
				reset();
				if (!(p[1] & 0x40)) continue;
				started = true; continuity = cc;
			}
			std::memcpy(bytes + used, p + offset, n);
			used += n;
		}
	}
};
#endif
