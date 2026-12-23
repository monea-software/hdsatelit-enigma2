/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#ifndef __lib_components_file_eraser_h
#define __lib_components_file_eraser_h

#include <lib/base/thread.h>
#include <lib/base/message.h>
#include <lib/base/ebase.h>
#include <vector>

class eBackgroundFileEraser: public eMainloop, private eThread, public sigc::trackable
{
	struct Message
	{
		int type;
		const char *filename;
		int fd;
		enum
		{
			erase,
			quit
		};
		Message(int type=0, const char *filename=0, int fd=-1)
			:type(type), filename(filename), fd(fd)
		{}
	};
	eFixedMessagePump<Message> messages;
	static eBackgroundFileEraser *instance;
	enum { HOLD_MS = 2000 };
	void gotMessage(const Message &message);
	void thread();
	void idle();
	void closeHeld();
	ePtr<eTimer> stop_thread_timer, m_close_timer;
	std::vector<int> m_held; /* eraseOpen: removed files, still open; used only by the thread */
#ifndef SWIG
public:
#endif
	eBackgroundFileEraser();
	~eBackgroundFileEraser();
#ifdef SWIG
public:
#endif
	void erase(const char * filename);
#ifndef SWIG
		/* LOT2212C: a file of our own nobody looks for any more (the timeshift buffer), still open as `fd`: closed and
		   removed on the thread, nothing of its storage is touched on the main loop, not even the name. Whoever closes the
		   last descriptor of a removed file waits until the storage took what is still being written, so `fd` is closed
		   HOLD_MS later: what plays or reads the file has that long to close it. */
	void eraseOpen(const char *filename, int fd);
#endif
	static eBackgroundFileEraser *getInstance() { return instance; }
};

#endif
