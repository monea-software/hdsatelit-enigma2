/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef __lib_dvb_hdsepgpoarta_h
#define __lib_dvb_hdsepgpoarta_h

/*
 * HDSatelit 0.7.8: guide importer gate (eEPGCache::importEvents, from IPTV and XMLTV Python import
 * threads) against cache destruction at interface exit.
 *
 * On exit, ~eMain releases the last ePtr of eEPGCache, so ~eEPGCache runs on the main thread, with GIL held. A Python
 * thread importing the guide holds only the pointer given by eEPGCache.getInstance() (no reference): if it is in importEvents,
 * with GIL released (Py_BEGIN_ALLOW_THREADS), or enters there later, in Py_Finalize (atexit functions release GIL to
 * other threads), it writes to the eventDB of a destroyed object. This is how enigma2 crashed on exit with signal 11
 * in unordered_map<uniqueEPGKey>::operator[] called from importIptvRows (0.7.6 and 0.7.7, after "reached rl -1").
 *
 * The gate is static (lives as long as the process, not the object) and holds no lock:
 *  - the importer counts BEFORE reading the gate (Import), and closing sets the gate BEFORE reading the
 *    count (close); with the sequential order of atomics, an importer that found the gate open is
 *    counted when closing reads, so destruction waits for it;
 *  - the importer exits the count before asking for the GIL back (the destructor, which waits for it, holds the GIL);
 *  - shutdown waits at most `pasi` x 10 ms; after kill, the destructor takes import_lock before releasing members; each
 *    reading of members from the block without GIL takes the same static lock and checks the gate again. Thus a thread
 *    stopped longer than the deadline cannot read the freed object when it returns;
 *  - import_lock is not held while waiting: the last guide save, on the EPG thread, also takes it.
 * An importer that finds the door closed returns 0 (nothing imported) without touching the object.
 */

#include <atomic>
#include <chrono>
#include <thread>

namespace hdsepg
{

inline std::atomic<bool> &inchisa()
{
	static std::atomic<bool> v(false);
	return v;
}

inline std::atomic<int> &inLucru()
{
	static std::atomic<int> v(0);
	return v;
}

/* as long as the object lives, the importer is counted; open() says if it is allowed to touch the cache */
class Import
{
public:
	Import(): m_deschisa(false)
	{
		inLucru().fetch_add(1);
		m_deschisa = !inchisa().load();
	}
	~Import()
	{
		inLucru().fetch_sub(1);
	}
	bool deschisa() const { return m_deschisa; }
private:
	bool m_deschisa;
	Import(const Import &);
	Import &operator=(const Import &);
};

inline bool eInchisa()
{
	return inchisa().load();
}

/* ~eEPGCache: no one enters anymore; waits for active importers, at most steps x 10 ms. Returns how many remain. */
inline int inchide(int pasi = 500)
{
	inchisa().store(true);
	int ramasi = inLucru().load();
	for (int i = 0; ramasi > 0 && i < pasi; ++i)
	{
		std::this_thread::sleep_for(std::chrono::milliseconds(10));
		ramasi = inLucru().load();
	}
	return ramasi;
}

}

#endif
