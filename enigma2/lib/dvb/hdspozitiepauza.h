/* HD Satelit (hdsatelit.com, moneasoftware.com), 2026
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * The clock of a paused decoder (eTSMPEGDecoder::getPTS). It stands still, but the bar, the timeshift sign, the subtitles and the
 * logs go on asking for it, about 4 times a second. A HiSilicon driver without a picture (a timeshift opened in pause, before its
 * first picture) sleeps ~90 ms (msleep, state D) and refuses: the main loop spent 37% of a pause in the driver, the log got 2505 lines
 * in 9 pauses, and the watchdog took it for a hung receiver (Viper 4K V20, CAN2212A, 22.12.2026).
 *
 * So the driver is asked at the beginning of a pause, as before, and then no more:
 *  - it gave a clock: asked freely for ASEZARE_MS more (the pictures already decoded still come out), then the last one is kept;
 *    after a jump for SALT_MS, because a slow disk or network brings the new picture late and until then the old clock is given;
 *  - it refuses: asked again at 250 ms, 500 ms, 1 s, 2 s, 4 s, then its answer is kept (6 calls a pause).
 * PLAY, winding, another PID and a jump while paused (the flush of the decoder) start from the beginning.
 *
 * Asked only in pause. Only the decision is here, without enigma2, so a test compiles it alone (teste/test_lot2212c_pauza_pts.py). getPTS is also called
 * by the playback thread (relative jumps), hence the lock; it is never held while the driver works.
 */
#ifndef __lib_dvb_hdspozitiepauza_h
#define __lib_dvb_hdspozitiepauza_h

#include <mutex>
#include <stdint.h>
#include <time.h>

class hdsPozitiePauza
{
public:
	enum { ASEZARE_MS = 1500, SALT_MS = 10000, REFUZ_MS = 1000, PAS_MS = 250, INCERCARI = 6 };

	static int64_t acum()
	{
		struct timespec t;
		clock_gettime(CLOCK_MONOTONIC, &t);
		return (int64_t)t.tv_sec * 1000 + t.tv_nsec / 1000000;
	}

		/* the decoder goes into pause */
	void incepe()
	{
		reia();
		std::lock_guard<std::mutex> l(m_lock);
		m_spus = false;
	}

		/* the PID and the type the clock belongs to: another one starts from the beginning */
	void pista(int pid, int tip)
	{
		std::lock_guard<std::mutex> l(m_lock);
		if (pid == m_pid && tip == m_tip)
			return;
		m_pid = pid;
		m_tip = tip;
		sterge();
	}

		/* from the beginning; SALT_MS: a jump during the pause (the flush of the decoder) */
	void reia(int asezare = ASEZARE_MS)
	{
		std::lock_guard<std::mutex> l(m_lock);
		m_asezare = asezare;
		sterge();
	}

		/* true: `cod` (and `pts`, when it is a clock) is the answer, the driver is not asked */
	bool stiut(int64_t acum, long long &pts, int &cod)
	{
		std::lock_guard<std::mutex> l(m_lock);
		if (!m_incercari)
			return false;
		if (m_are)
		{
			if (acum - m_are_de_la < m_asezare && (!m_refuzat || acum - m_ultima >= REFUZ_MS))
				return false;
		}
		else if (m_incercari < INCERCARI && acum - m_ultima >= ((int64_t)PAS_MS << (m_incercari - 1)))
			return false;
		if (!m_cod)
			pts = m_pts;
		cod = m_cod;
		return true;
	}

		/* true once a pause: the refusal for the log */
	bool primulRefuz()
	{
		std::lock_guard<std::mutex> l(m_lock);
		const bool prima = !m_spus;
		m_spus = true;
		return prima;
	}

		/* the answer of the driver; a refusal after a clock in the same pause becomes that clock */
	void raspuns(int64_t acum, long long &pts, int &cod)
	{
		std::lock_guard<std::mutex> l(m_lock);
		const bool bun = !cod && pts > 0;
		m_ultima = acum;
		m_refuzat = !bun;
		if (!bun && m_are)
		{
			pts = m_pts;
			cod = m_cod;
			return;
		}
		if (bun && !m_are)
		{
			m_are_de_la = acum;
			m_are = true;
		}
		m_pts = pts;
		m_cod = cod;
		++m_incercari;
	}

private:
	void sterge()
	{
		m_are = m_refuzat = false;
		m_incercari = m_cod = 0;
		m_pts = m_ultima = m_are_de_la = 0;
	}

	std::mutex m_lock;
	int m_pid = -1, m_tip = -1;
	bool m_are = false, m_refuzat = false, m_spus = false;
	int m_asezare = ASEZARE_MS, m_incercari = 0, m_cod = 0;
	long long m_pts = 0;
	int64_t m_ultima = 0, m_are_de_la = 0;
};

#endif
