#include <lib/base/thread.h>

#include <stdio.h>
#include <unistd.h>
#include <lib/base/eerror.h>

void eThread::thread_completed(void *ptr)
{
	eThread *p = (eThread*) ptr;
	p->m_alive = 0;

		/* recover state in case thread was cancelled before calling hasStarted */
	if (!p->m_started)
		p->hasStarted();

	p->thread_finished();
}

void *eThread::wrapper(void *ptr)
{
	eThread *p = (eThread*)ptr;
	pthread_cleanup_push(thread_completed, (void*)p);
	p->thread();
#ifdef _WIN32
	/* WIN1112H: pthread_exit() din winpthreads NU ruleaza handlerele pthread_cleanup_push: m_alive ramanea 1 si orice a doua pornire a aceluiasi fir
	   (ePicLoad: miniaturile YouTube, previzualizarile) cadea in runAsync()/sync(); pop(1) executa handlerul, deci fara pthread_exit */
#else
	pthread_exit(0);
#endif
	pthread_cleanup_pop(1);
	return 0;
}

eThread::eThread()
	: the_thread(0), m_alive(0)
{
}

int eThread::runAsync(int prio, int policy)
{
	eDebug("before: %d", m_state.value());
		/* the thread might already run. */
	if (sync())
		return -1;
	
	eDebug("after: %d", m_state.value());
	ASSERT(m_state.value() == 1); /* sync postconditions */
	ASSERT(!m_alive);
	m_state.down();
	ASSERT(m_state.value() == 0);
	
	m_alive = 1;
	m_started = 0;

		/* start thread. */
	pthread_attr_t attr;
	pthread_attr_init(&attr);
	
	if (prio || policy)
	{
		struct sched_param p;
		p.sched_priority=prio;
		pthread_attr_setschedpolicy(&attr, policy);
		pthread_attr_setschedparam(&attr, &p);
	}

	if (the_thread) {
		eDebug("old thread joined %d", pthread_join(the_thread, 0));
		the_thread = 0;
	}

	int err = pthread_create(&the_thread, &attr, wrapper, this);
	if (err)
	{
		/* LOT2212A: the system refused the 8 MB of address space of the default stack (process with a memory limit, small
		   receiver); the thread is asked for once more with a small one, as Tools/HdsFirRezerva.py does for Python. */
		pthread_attr_setstacksize(&attr, 512 * 1024);
		err = pthread_create(&the_thread, &attr, wrapper, this);
	}
	if (err)
	{
		pthread_attr_destroy(&attr);
		m_alive = 0;
		the_thread = 0;
		hasStarted(); /* release sync() also when there is no worker to initialize it */
		eDebug("couldn't create new thread");
		return -1;
	}
	
	pthread_attr_destroy(&attr);
	return 0;
}

int eThread::run(int prio, int policy)
{
	if (runAsync(prio, policy))
		return -1;
	sync();
	return 0;
}

eThread::~eThread()
{
	kill();
}

int eThread::sync(void)
{
	int res;
	int debug_val_before = m_state.value();
	m_state.down(); /* this might block */
	res = m_alive;
	if (m_state.value() != 0)
		eFatal("eThread::sync: m_state.value() == %d - was %d before", m_state.value(), debug_val_before);
	ASSERT(m_state.value() == 0);
	m_state.up();
	return res; /* 0: thread is guaranteed not to run. 1: state unknown. */
}

int eThread::sendSignal(int sig)
{
	if (m_alive)
		return pthread_kill(the_thread, sig);
	else
		eDebug("send signal to non running thread");
	return -1;
}

void eThread::kill(bool sendcancel)
{
	if (!the_thread) /* already joined */
		return;

	if (sync() && sendcancel)
	{
		eDebug("send cancel to thread");
		pthread_cancel(the_thread);
	}
	eDebug("thread joined %d", pthread_join(the_thread, 0));
	the_thread = 0;
}

/* The symbol _ZN7eThread4killEv (eThread::kill() without arguments), needed by plugins compiled against other enigma2
   trees (see thread.h). A non-virtual member function gets `this` as its first argument (Itanium C++ ABI, ARM EABI and
   MIPS o32), so a free function taking eThread * under that assembler name is the same entry point. It is not declared
   in thread.h, so code compiled against our headers keeps asking for kill(bool) (_ZN7eThread4killEb). */
void hds_eThread_kill_fara_argumente(eThread *self) __asm__("_ZN7eThread4killEv");
void hds_eThread_kill_fara_argumente(eThread *self)
{
	self->kill(false);
}

void eThread::hasStarted()
{
	ASSERT(!m_state.value());
	m_started = 1;
	m_state.up();
}
