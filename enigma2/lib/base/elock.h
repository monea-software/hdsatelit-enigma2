#ifndef __elock_h
#define __elock_h

#include <pthread.h>

class singleLock
{
	pthread_mutex_t &lock;
public:
	singleLock(pthread_mutex_t &m )
		:lock(m)
	{
		pthread_mutex_lock(&lock);
	}
	~singleLock()
	{
		pthread_mutex_unlock(&lock);
	}
};

class eRdWrLock
{
	friend class eRdLocker;
	friend class eWrLocker;
	pthread_rwlock_t m_lock;
	eRdWrLock(eRdWrLock &);
public:
	eRdWrLock()
	{
		pthread_rwlock_init(&m_lock, 0);
	}
	~eRdWrLock()
	{
		pthread_rwlock_destroy(&m_lock);
	}
	void RdLock()
	{
		pthread_rwlock_rdlock(&m_lock);
	}
	void WrLock()
	{
		pthread_rwlock_wrlock(&m_lock);
	}
	void Unlock()
	{
		pthread_rwlock_unlock(&m_lock);
	}
};

class eRdLocker
{
	eRdWrLock &m_lock;
public:
	eRdLocker(eRdWrLock &m)
		: m_lock(m)
	{
		pthread_rwlock_rdlock(&m_lock.m_lock);
	}
	~eRdLocker()
	{
		pthread_rwlock_unlock(&m_lock.m_lock);
	}
};

class eWrLocker
{
	eRdWrLock &m_lock;
public:
	eWrLocker(eRdWrLock &m)
		: m_lock(m)
	{
		pthread_rwlock_wrlock(&m_lock.m_lock);
	}
	~eWrLocker()
	{
		pthread_rwlock_unlock(&m_lock.m_lock);
	}
};

class eSingleLock
{
	friend class eSingleLocker;
	pthread_mutex_t m_lock;
	eSingleLock(eSingleLock &);
public:
	eSingleLock(bool recursive=false)
	{
		if (recursive)
		{
			pthread_mutexattr_t attr;
			pthread_mutexattr_init(&attr);
			pthread_mutexattr_settype(&attr, PTHREAD_MUTEX_RECURSIVE);
			pthread_mutex_init(&m_lock, &attr);
			pthread_mutexattr_destroy(&attr);
		}
		else
			pthread_mutex_init(&m_lock, 0);
	}
	~eSingleLock()
	{
		pthread_mutex_destroy(&m_lock);
	}
};

class eSingleLocker
{
	eSingleLock &m_lock;
public:
	eSingleLocker(eSingleLock &m)
		: m_lock(m)
	{
		pthread_mutex_lock(&m_lock.m_lock);
	}
	~eSingleLocker()
	{
		pthread_mutex_unlock(&m_lock.m_lock);
	}
};

class eLock
{
	pthread_mutex_t mutex;
	pthread_cond_t cond;

	int pid;
	int counter, max;
public:
	void lock(int res=100);
	void unlock(int res=100);

	eLock(int max=100);
	~eLock();
};

class eLocker
{
	eLock &lock;
	int res;
public:
	eLocker(eLock &lock, int res=100);
	~eLocker();
};

class eSemaphore
{
	int v;
	pthread_mutex_t mutex;
	pthread_cond_t cond;
public:
	eSemaphore();
	~eSemaphore();
	
	int down();
	int decrement();
	int up();
	int value();
};

/*
 * HDSatelit (SPK0512B, 05.12.2026): PTHREAD_RECURSIVE_MUTEX_INITIALIZER_NP si PTHREAD_ADAPTIVE_MUTEX_INITIALIZER_NP sunt
 * numai in glibc; pe glibc numele de mai jos sunt chiar ele, deci nimic nu se schimba. Pe musl (linia veche: Dreambox
 * DM800, GI S8120):
 * - mutexul adaptiv e un mutex obisnuit: acelasi inteles (nerecursiv), fara rotirea scurta a glibc inainte de asteptare;
 * - mutexul recursiv ramane RECURSIV, facut cu pthread_mutexattr_settype la pornirea programului (musl n-are
 *   initializator static pentru el). Cele din enigma2 (epgcache.cpp) se folosesc abia dupa main().
 */
#ifdef PTHREAD_ADAPTIVE_MUTEX_INITIALIZER_NP
#define HDS_MUTEX_ADAPTIV PTHREAD_ADAPTIVE_MUTEX_INITIALIZER_NP
#else
#define HDS_MUTEX_ADAPTIV PTHREAD_MUTEX_INITIALIZER
#endif
#ifdef PTHREAD_RECURSIVE_MUTEX_INITIALIZER_NP
#define HDS_MUTEX_RECURSIV PTHREAD_RECURSIVE_MUTEX_INITIALIZER_NP
#else
static inline pthread_mutex_t hdsMutexRecursiv()
{
	pthread_mutex_t m;
	pthread_mutexattr_t a;
	pthread_mutexattr_init(&a);
	pthread_mutexattr_settype(&a, PTHREAD_MUTEX_RECURSIVE);
	pthread_mutex_init(&m, &a);
	pthread_mutexattr_destroy(&a);
	return m;
}
#define HDS_MUTEX_RECURSIV hdsMutexRecursiv()
#endif

#endif
