/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#ifndef __lib_base_filepush_h
#define __lib_base_filepush_h

#include <lib/base/thread.h>
#include <lib/base/ioprio.h>
#include <libsig_comp.h>
#include <lib/base/message.h>
#include <sys/types.h>
#include <lib/base/rawfile.h>
#include <atomic>
#include <memory>
#include <mutex>
#include <condition_variable>
#include <chrono>

/* A playback probe has a deadline for each of its three forward transitions. Only PMT handlers explicitly
   attach one; live demux readers and the descrambling loop never use it. */
class eFilePushStartup
{
public:
	enum { waiting = 0, pat = 1, pmt = 2, ready = 3 };
	enum { TIMEOUT_MS = 15000 };
	void advance(int phase, int pid = -1);
	void cancel();
	int phase();
	int wait(int previous, bool eof = false);
	int tables(unsigned char *buffer, int length, int blocksize);
	static std::shared_ptr<eFilePushStartup> attach(iTsSource *source);
	static std::shared_ptr<eFilePushStartup> find(iTsSource *source);
	static void detach(iTsSource *source);
private:
	std::mutex m_lock;
	std::condition_variable m_changed;
	int m_phase = waiting;
	int m_pid = -1;
	std::chrono::steady_clock::time_point m_deadline =
		std::chrono::steady_clock::now() + std::chrono::milliseconds(TIMEOUT_MS);
};

class iFilePushScatterGather
{
public:
	virtual void getNextSourceSpan(off_t current_offset, size_t bytes_read, off_t &start, size_t &size)=0;
	virtual ~iFilePushScatterGather() {}
};

class eFilePushThread: public eThread, public sigc::trackable
{
	int prio_class, prio;
public:
	eFilePushThread(int prio_class=IOPRIO_CLASS_BE, int prio_level=0, int blocksize=188);
	void thread();
	void stop();
	void start(int sourcefd, int destfd);
	int start(const char *filename, int destfd);

	void start(ePtr<iTsSource> &source, int destfd);

	void pause();
	void resume();
	
		/* flushes the internal readbuffer */ 
	void flush();
	void enablePVRCommit(int);
	
		/* stream mode will wait on EOF until more data is available. */
	void setStreamMode(int);
	
	void setScatterGather(iFilePushScatterGather *);

		/* playback into the dvr of a demux (scatter-gather set, a file as source): while the decoder is paused
		   (true), the HiSilicon thread stops writing once the TS buffer of the driver is full and waits outside the
		   driver until the hold is lifted or the thread is stopped (see HISI_DVR_WAIT_US in filepush.cpp). Other
		   boxes: only kept, nothing changes. */
	void setHoldWhenFull(bool hold);

		/* fast forward or rewind of the playback (eDVBChannel::setPlaybackTrick): on HiSilicon without libreader the
		   end of a growing file then sends evtEOF at once, as before, so a timeshift wound forward to the end still
		   returns to live; in normal play the thread first waits for the file to grow (hdsFinalRedareCrestere). */
	void setTrickPlay(bool trick) { m_trick_play = trick ? 1 : 0; }

		/* SoftCSA (lib/service/servicedvbsoftdecoder.h): the source is a live demux and the target the dvr of a playback
		   demux. Set before start(). On HiSilicon writes go in parts of at most DVR_LOOP_PART bytes; a part the driver has
		   no room for (EAGAIN) is dropped and the thread waits DVR_LOOP_FULL_US outside the driver before it reads on (a
		   live stream cannot wait, and a wait inside the driver is state D, which the watchdog of the image takes for a
		   hung thread). On every other receiver the generic path of filepush.cpp (LOOP_GATHER_BYTES) reads the demux
		   without blocking, gathers by size and age, writes parts of whole packets and drops what finds no room for
		   LOOP_DROP_MS. */
	void setDvrLoop(bool loop) { m_dvr_loop = loop ? 1 : 0; }
	bool dvrLoop() const { return m_dvr_loop != 0; }

		/* LOT2212C: the target is a scratch file, deleted when it ends (the timeshift buffer). Set before start(); 0 = off.
		   The thread stops writing, with evtTargetFull, once fewer than `keep_free` bytes are left on its storage: a stick
		   filled to the last byte holds the whole receiver. And it does not wait for the storage at its end (fdatasync):
		   stop() joins it on the main loop, where the rest of the memory still to be written took minutes on a slow stick. */
	void setScratchTarget(int64_t keep_free) { m_scratch_keep_free = keep_free; }

	enum { evtEOF, evtReadError, evtWriteError, evtUser };
		/* the SoftCSA loop on the generic path (SCB0112A): the dvr has taken nothing since the thread started (sent
		   about once a second while it lasts), and the first part it took after that. Far from evtUser + n, which the
		   playback of eDVBChannel uses for its own events. */
	enum { evtDvrRefused = evtUser + 100, evtDvrAccepted, evtTargetFull };
	sigc::signal<void(int)> m_event;

	void installSigUSR1Handler();
	void before_set_thread_alive();

		/* you can send private events if you want */
	void sendEvent(int evt);
protected:
	virtual int filterRecordData(const unsigned char *data, int len, size_t &current_span_remaining);
private:
	iFilePushScatterGather *m_sg;
	std::atomic<int> m_stop;
	/* READ_SIZE bytes per read; the recording of a demux on HiSilicon reads up to BUFFER_SIZE (5 blocks of the
	   recording buffer of the chip, 48128 bytes = 256 packets each), see eFilePushThread::thread */
	enum { READ_SIZE = 65536, BUFFER_SIZE = 5 * 48128 };
	unsigned char m_buffer[BUFFER_SIZE];
	int m_buf_start, m_buf_end, m_filter_end;
	int m_fd_dest;
	int m_send_pvr_commit;
	int m_stream_mode;
	int m_blocksize;
	off_t m_current_position;
	int m_fd_source; /* descriptor given to start(int, int), or -1: the thread may wait on it with poll */
	volatile int m_hold_when_full = 0; /* setHoldWhenFull */
	volatile int m_trick_play = 0; /* setTrickPlay */
	int m_dvr_loop = 0; /* setDvrLoop */
	enum { DVR_LOOP_PART = 348 * 188 }; /* 65424 bytes, whole packets, about the write of a playback (READ_SIZE) */
	int64_t m_scratch_keep_free = 0; /* setScratchTarget */
	enum { SCRATCH_CHECK = 4 * 1024 * 1024 }; /* bytes written between two looks at the free space */

	ePtr<iTsSource> m_source;
	std::shared_ptr<eFilePushStartup> m_startup;

	eFixedMessagePump<int> m_messagepump;

	void recvEvent(const int &evt);
};

#endif
