/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#ifndef __lib_base_message_h
#define __lib_base_message_h

#include <lib/base/ebase.h>
#include <lib/python/connections.h>
#include <lib/python/swig.h>
#include <unistd.h>
#include <lib/base/elock.h>


/**
 * \brief A generic messagepump.
 *
 * You can send and receive messages with this class. Internally a fifo is used,
 * so you can use them together with a \c eMainloop.
 */
#ifndef SWIG
class eMessagePump
{
	int fd[2];
	eLock content;
	int ismt;
public:
	eMessagePump(int mt=0);
	eMessagePump(int mt, bool lazy);
	virtual ~eMessagePump();
protected:
	bool openPipe();
	void closePipe(); /* only after all senders have stopped */
	int send(const void *data, int len);
	int recv(void *data, int len); // blockierend
	int getInputFD() const;
	int getOutputFD() const;
};

/**
 * \brief A messagepump with fixed-length packets.
 *
 * Based on \ref eMessagePump, with this class you can send and receive fixed size messages.
 * Automatically creates a eSocketNotifier and gives you a callback.
 */
template<class T>
class eFixedMessagePump: private eMessagePump, public sigc::trackable
{
	ePtr<eSocketNotifier> sn;
	void do_recv(int)
	{
		T msg;
		recv(&msg, sizeof(msg));
		/*emit*/ recv_msg(msg);
	}
public:
	sigc::signal<void(const T&)> recv_msg;
	void send(const T &msg)
	{
		eMessagePump::send(&msg, sizeof(msg));
	}
	/* this constructor stays exactly as before: a plugin built on these headers that only uses it asks enigma2 for
	   eMessagePump(int) alone, which every version has; only the lazy one below needs the symbols added in 0.8.0 */
	eFixedMessagePump(eMainloop *context, int mt): eMessagePump(mt)
	{
		/* HDSatelit (FXC1): pipe() cazut (EMFILE) = fd -1; fara notificator pe -1 (al doilea dadea ASSERT in ebase.cpp).
		   Pompa ramane muta (send scrie in -1 si intoarce eroare), ca in eMessagePump. */
		if (getOutputFD() < 0)
			return;
		sn=eSocketNotifier::create(context, getOutputFD(), eSocketNotifier::Read);
		CONNECT(sn->activated, eFixedMessagePump<T>::do_recv);
		sn->start();
	}
	/* lazy: no pipe until openPump(); closePump() gives the two descriptors back while the pump is idle */
	eFixedMessagePump(eMainloop *context, int mt, bool lazy): eMessagePump(mt, lazy)
	{
		if (!lazy)
			openPump(context);
	}
	bool openPump(eMainloop *context)
	{
		if (sn)
			return true;
		if (!openPipe())
			return false;
		/* HDSatelit (FXC1): pipe() cazut (EMFILE) = fd -1; fara notificator pe -1 (al doilea dadea ASSERT in ebase.cpp).
		   Pompa ramane muta (send scrie in -1 si intoarce eroare), ca in eMessagePump. */
		if (getOutputFD() < 0)
			return false;
		sn=eSocketNotifier::create(context, getOutputFD(), eSocketNotifier::Read);
		CONNECT(sn->activated, eFixedMessagePump<T>::do_recv);
		sn->start();
		return true;
	}
	void closePump() { if (sn) sn->stop(); sn = 0; closePipe(); } /* only after all senders have stopped */
	void start() { if (sn) sn->start(); }
	void stop() { if (sn) sn->stop(); }
	bool merge() const { return sn; } /* HDSatelit (FXC1): false = pipe() a cazut, pompa nu duce niciun mesaj */
};
#endif

class ePythonMessagePump: public eMessagePump, public sigc::trackable
{
	ePtr<eSocketNotifier> sn;
	void do_recv(int)
	{
		int msg;
		recv(&msg, sizeof(msg));
		/*emit*/ recv_msg(msg);
	}
public:
	PSignal1<void,int> recv_msg;
	void send(int msg)
	{
		eMessagePump::send(&msg, sizeof(msg));
	}
	ePythonMessagePump()
		:eMessagePump(1)
	{
		if (getOutputFD() < 0) /* HDSatelit (FXC1): pipe() cazut, ca la eFixedMessagePump */
			return;
		sn=eSocketNotifier::create(eApp, getOutputFD(), eSocketNotifier::Read);
		CONNECT(sn->activated, ePythonMessagePump::do_recv);
		sn->start();
	}
	void start() { if (sn) sn->start(); }
	void stop() { if (sn) sn->stop(); }
};

#endif
