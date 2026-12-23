#ifndef __lib_base_hdsfir_h
#define __lib_base_hdsfir_h

/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
   SPDX-License-Identifier: GPL-2.0-only */

#include <pthread.h>
#include <string.h>
#include <utility>
#include <lib/base/eerror.h>

/*
 * LOT2212Q: a thread the system may refuse (little memory, a memory limit put inside the process by an extension).
 * std::thread throws std::system_error then; enigma2 is built with -fno-exceptions, so that is abort(). The equalizer ended the
 * interface like that at every start (signal 6, right after the Python line "can't start new thread"). Here porneste() says
 * false. As eThread::runAsync, it asks once more with a small stack before giving up.
 */
class eHdsFir
{
	pthread_t m_fir;
	bool m_pornit;

	template <class F> static void *intra(void *p)
	{
		F *f = static_cast<F *>(p);
		(*f)();
		delete f;
		return 0;
	}

	eHdsFir(const eHdsFir &);
	eHdsFir &operator=(const eHdsFir &);

public:
	eHdsFir(): m_fir(), m_pornit(false) {}

	template <class F> bool porneste(F f)
	{
		F *p = new F(std::move(f));
		pthread_attr_t attr;
		pthread_attr_init(&attr);
		int err = pthread_create(&m_fir, &attr, &intra<F>, p);
		if (err)
		{
			pthread_attr_setstacksize(&attr, 512 * 1024);
			err = pthread_create(&m_fir, &attr, &intra<F>, p);
		}
		pthread_attr_destroy(&attr);
		if (err)
		{
			delete p;
			eDebug("[eHdsFir] the system refused a thread: %s", strerror(err));
		}
		m_pornit = !err;
		return m_pornit;
	}

	bool joinable() const { return m_pornit; }
	void join()
	{
		if (m_pornit)
			pthread_join(m_fir, 0);
		m_pornit = false;
	}
	void detach()
	{
		if (m_pornit)
			pthread_detach(m_fir);
		m_pornit = false;
	}
};

#endif
