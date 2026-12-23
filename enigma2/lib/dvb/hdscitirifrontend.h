/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdscitirifrontend.h: a single tuner status read per second, shared across all readers.
 *
 * WHY: on the original real Vu+ Solo SE (Broadcom BCM7241, MIPS, AVL6211 tuner on I2C), the enigma2 main thread kept
 * one core at 95-99%, half of it in the Linux kernel, with I2C controller interrupts (UPG_BSC) reaching hundreds per
 * second. All tuner status reads go through eDVBFrontend::readFrontendData (lib/dvb/frontend.cpp): FE_READ_BER, FE_READ_SNR,
 * FE_READ_SIGNAL_STRENGTH, FE_READ_STATUS, each triggering its own I2C transactions. Over ten Python readers
 * (FrontendStatus source, skin converters, blank screen, gathering, signal history, web interface, signal finder...) poll
 * them on independent timers, and getFrontendStatus was reading SNR and status twice per call.
 *
 * WHAT IT DOES: per tuner, caches the latest raw value of each read (BER, SNR, level, status) along with its timestamp.
 * A request within TTL of the previous read returns the cached value; otherwise the ioctl is issued. SNR for quality
 * and for dB comes from the same read, "locked" and "sync" from the same status. TTL: TTL_MS (one read per
 * second; on MIPS, one every two seconds); TTL_LENT_MS when an ioctl averages above PRAG_LENT_US (very slow I2C).
 * An ioctl error is also cached for TTL (with value 0, not the stale value), preventing a failing driver from being
 * queried on every single request. DIRECT reads (uncached, but counted): SEC tuning loop (rotor, IF_TUNER_LOCKED)
 * and timeout(). Cache is flushed on tune, on tuner open/close, and on driver status transitions (lock/lost), so
 * signal loss is reflected the moment the driver reports it.
 *
 * COUNTERS (all tuners): requests, cache hits, ioctls executed (and how many direct), errors, microseconds spent in ioctl.
 * 32-bit atomic (on 32-bit MIPS, 64-bit atomics are not atomic), making them safe to read from any thread; deltas
 * are used (modulo 2^32). Python reads them via enigma.getFrontendReadCounts() (frontend.h); the CPU report
 * (Components/HdsProcesorRaport.py) captures them at the start and end of its measurement window.
 *
 * UI readers use Asynchronous mode: ioctl on native worker thread, latest available result on
 * caller thread. Cached/direct paths remain for SEC direct reads and tests. Free of enigma2
 * dependencies: can be compiled and tested standalone with mock clock and ioctl implementations.
 *
 * Written from scratch for the HD Satelit image.
 */
#ifndef __lib_dvb_hdscitirifrontend_h
#define __lib_dvb_hdscitirifrontend_h

#include <atomic>
#include <condition_variable>
#include <functional>
#include <memory>
#include <mutex>
#include <pthread.h>
#include <string>
#include <fcntl.h>
#include <unistd.h>
#include <errno.h>
#include <time.h>

namespace hdscitiri
{

enum Fel { BER = 0, SNR = 1, NIVEL = 2, STARE = 3, NUMAR_FELURI = 4 };

#if defined(__mips__)
/* low-end receivers (Vu+ Solo SE and other MIPS): one read every two seconds, even with standard I2C. Cached values are
   only those displayed to the user (bars, values, web); tuning, SEC loop, and timeout() read directly without cache. */
static const int TTL_MS = 2000;
#else
static const int TTL_MS = 1000;              // one read per second
#endif
static const int TTL_LENT_MS = 2000;         // very slow I2C: one read every two seconds
static const unsigned int PRAG_LENT_US = 25000;  // ioctl averaging above 25 ms = very slow I2C

struct Valoare
{
	long long t_ms;
	unsigned int val;
	int err;
	bool are;
};

struct Memorie
{
	Valoare v[NUMAR_FELURI];
	unsigned int cost_us;   // moving average (1/8) of ioctl duration on this tuner; 0 = unmeasured

	Memorie(): cost_us(0) { goleste(); }

	void goleste()
	{
		for (int i = 0; i < NUMAR_FELURI; ++i)
		{
			v[i].t_ms = 0;
			v[i].val = 0;
			v[i].err = 0;
			v[i].are = false;
		}
	}

	int ttlMs() const { return cost_us > PRAG_LENT_US ? TTL_LENT_MS : TTL_MS; }

	bool proaspata(Fel f, long long acum_ms) const
	{
		const Valoare &x = v[f];
		return x.are && acum_ms >= x.t_ms && acum_ms - x.t_ms < ttlMs();
	}

	void pune(Fel f, long long acum_ms, unsigned int val, int err, unsigned int durata_us)
	{
		v[f].t_ms = acum_ms;
		v[f].val = val;
		v[f].err = err;
		v[f].are = true;
		cost_us = cost_us ? (unsigned int)(((unsigned long long)cost_us * 7 + durata_us) / 8) : (durata_us ? durata_us : 1);
	}
};

struct Contoare
{
	std::atomic<unsigned int> cereri, din_memorie, ioctl, ioctl_direct, erori, us_ioctl;
	Contoare(): cereri(0), din_memorie(0), ioctl(0), ioctl_direct(0), erori(0), us_ioctl(0) {}
};

/* counters of all tuners (only one in program) */
inline Contoare &contoare()
{
	static Contoare c;
	return c;
}

/* true monotonic clock (in tests: mock clock with ms() and us()) */
struct CeasMonoton
{
	long long ms() const { return us() / 1000; }
	long long us() const
	{
		struct timespec t;
		clock_gettime(CLOCK_MONOTONIC, &t);
		return (long long)t.tv_sec * 1000000LL + t.tv_nsec / 1000;
	}
};

/*
 * A read request. direct = bypass cache (SEC loop, timeout()). citeste(val) issues the ioctl and returns 0 or
 * errno (val remains 0 on error). err receives the read error (cached or fresh). Returns raw value.
 */
template <class Ceas, class Citeste>
unsigned int cere(Memorie &m, Fel f, bool direct, const Ceas &ceas, Citeste citeste, int &err)
{
	Contoare &c = contoare();
	c.cereri.fetch_add(1, std::memory_order_relaxed);
	long long acum = ceas.ms();
	if (!direct && m.proaspata(f, acum))
	{
		c.din_memorie.fetch_add(1, std::memory_order_relaxed);
		err = m.v[f].err;
		return m.v[f].val;
	}
	long long t0 = ceas.us();
	unsigned int val = 0;
	err = citeste(val);
	if (err)
		val = 0;
	long long d = ceas.us() - t0;
	unsigned int durata = d <= 0 ? 0 : (d > 0x7fffffffLL ? 0x7fffffffU : (unsigned int)d);
	c.ioctl.fetch_add(1, std::memory_order_relaxed);
	if (direct)
		c.ioctl_direct.fetch_add(1, std::memory_order_relaxed);
	if (err)
		c.erori.fetch_add(1, std::memory_order_relaxed);
	c.us_ioctl.fetch_add(durata, std::memory_order_relaxed);
	m.pune(f, acum, val, err, durata);
	return val;
}

/* UI reads never wait for the device. Only plain values and a device path
 * cross the thread boundary, never an eDVBFrontend pointer or its writer fd.
 * One worker and at most one request per field remain even if an ioctl hangs.
 * A tune/close invalidates all older results without joining that worker. */
template <class Context> class Asincron
{
public:
	struct Rezultat {
		unsigned int val = 0;
		int err = 0;
		long long cand = 0;
		bool are = false;
		Context context;
	};
	using Citeste = std::function<int(int, Context &, unsigned int &)>;
private:
	struct Descriptor {
		int fd;
		explicit Descriptor(int n): fd(n) {}
		~Descriptor() { if (fd >= 0) ::close(fd); }
	};
	struct Cerere {
		std::string cale;
		Citeste citeste;
		unsigned long generatie = 0;
	};
	struct Stare {
		std::mutex lacat;
		std::condition_variable trezeste;
		Rezultat rezultate[NUMAR_FELURI];
		Cerere cereri[NUMAR_FELURI];
		bool ocupat[NUMAR_FELURI] = {};
		bool pornit = false, inchis = false;
		unsigned long generatie = 1;
		unsigned int cost_us = 0;
	};
	std::shared_ptr<Stare> m_stare = std::make_shared<Stare>();
	static void lucru(std::shared_ptr<Stare> s)
	{
		Context context;
		unsigned long generatie = 0;
		for (;;)
		{
			Cerere cerere;
			int fel = -1;
			{
				std::unique_lock<std::mutex> l(s->lacat);
				s->trezeste.wait(l, [&] {
					if (s->inchis) return true;
					for (const auto &c : s->cereri) if (!c.cale.empty()) return true;
					return false;
				});
				if (s->inchis) return;
				const int ordine[] = {STARE, SNR, NIVEL, BER};
				for (int i : ordine)
					if (!s->cereri[i].cale.empty()) { fel = i; break; }
				cerere = std::move(s->cereri[fel]);
				s->cereri[fel] = Cerere();
			}
			if (generatie != cerere.generatie) { context = Context(); generatie = cerere.generatie; }
			Rezultat r;
			CeasMonoton ceas;
			long long inceput = ceas.us();
			// A duplicate of the original O_RDWR would keep DVB's exclusive
			// writer lease alive across closeFrontend. Use an independent reader.
			Descriptor descriptor(::open(cerere.cale.c_str(), O_RDONLY | O_NONBLOCK | O_CLOEXEC));
			r.err = descriptor.fd < 0 ? errno : cerere.citeste(descriptor.fd, context, r.val);
			if (r.err) r.val = 0;
			r.cand = ceas.ms(); // freshness starts when the read finished
			r.are = true;
			r.context = context;
			Contoare &c = contoare();
			c.ioctl.fetch_add(1, std::memory_order_relaxed);
			if (r.err) c.erori.fetch_add(1, std::memory_order_relaxed);
			long long durata = ceas.us() - inceput;
			c.us_ioctl.fetch_add(durata > 0x7fffffffLL ? 0x7fffffffU : (durata > 0 ? unsigned(durata) : 0), std::memory_order_relaxed);
			{
				std::lock_guard<std::mutex> l(s->lacat);
				if (s->generatie == cerere.generatie && !s->inchis)
				{
					s->rezultate[fel] = r;
					s->ocupat[fel] = false;
					unsigned int us = durata > 0x7fffffffLL ? 0x7fffffffU : (durata > 0 ? unsigned(durata) : 1);
					s->cost_us = s->cost_us ? unsigned(((unsigned long long)s->cost_us * 7 + us) / 8) : us;
				}
			}
		}
	}
	static void *pornire(void *argument)
	{
		auto *p = static_cast<std::shared_ptr<Stare> *>(argument);
		auto s = *p;
		delete p;
		lucru(s);
		return nullptr;
	}
public:
	Asincron() = default;
	Asincron(const Asincron &) = delete;
	Asincron &operator=(const Asincron &) = delete;
	~Asincron()
	{
		std::lock_guard<std::mutex> l(m_stare->lacat);
		m_stare->inchis = true;
		for (auto &c : m_stare->cereri) c = Cerere();
		m_stare->trezeste.notify_one();
	}
	void goleste()
	{
		std::lock_guard<std::mutex> l(m_stare->lacat);
		++m_stare->generatie;
		for (int i = 0; i < NUMAR_FELURI; ++i)
		{
			m_stare->rezultate[i] = Rezultat();
			m_stare->cereri[i] = Cerere();
			m_stare->ocupat[i] = false;
		}
	}
	Rezultat cere(const std::string &cale, Fel f, int ttl, Citeste citeste)
	{
		std::lock_guard<std::mutex> l(m_stare->lacat);
		Contoare &c = contoare();
		c.cereri.fetch_add(1, std::memory_order_relaxed);
		Rezultat r = m_stare->rezultate[f];
		long long varsta = CeasMonoton().ms() - r.cand;
		if (m_stare->cost_us > PRAG_LENT_US && ttl < TTL_LENT_MS) ttl = TTL_LENT_MS;
		if (r.are && varsta >= 0 && varsta < ttl)
		{
			c.din_memorie.fetch_add(1, std::memory_order_relaxed);
			return r;
		}
		if (!m_stare->ocupat[f] && !cale.empty())
		{
				auto &cerere = m_stare->cereri[f];
				cerere.cale = cale;
				cerere.citeste = std::move(citeste);
				cerere.generatie = m_stare->generatie;
				m_stare->ocupat[f] = true;
				if (!m_stare->pornit)
				{
					auto *argument = new std::shared_ptr<Stare>(m_stare);
					pthread_t fir;
					if (!pthread_create(&fir, nullptr, pornire, argument))
					{
						pthread_detach(fir);
						m_stare->pornit = true;
					}
					else { delete argument; cerere = Cerere(); m_stare->ocupat[f] = false; }
				}
				m_stare->trezeste.notify_one();
		}
		// Keep the last measurement while a new one waits. Real frontend
		// events and tune/close invalidate it; a slow read is not a lost lock.
		return r;
	}
};

}

#endif
