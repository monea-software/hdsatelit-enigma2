/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#include <lib/base/filepush.h>
#include <lib/base/eerror.h>
#include <errno.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/statvfs.h>
#include <map>
#include <algorithm>
#include <string.h>

namespace
{
	std::mutex startup_lock;
	std::map<iTsSource *, std::weak_ptr<eFilePushStartup> > startups;
}

std::shared_ptr<eFilePushStartup> eFilePushStartup::attach(iTsSource *source)
{
	std::lock_guard<std::mutex> lock(startup_lock);
	std::shared_ptr<eFilePushStartup> result(new eFilePushStartup);
	startups[source] = result;
	return result;
}

std::shared_ptr<eFilePushStartup> eFilePushStartup::find(iTsSource *source)
{
	std::lock_guard<std::mutex> lock(startup_lock);
	auto entry = startups.find(source);
	return entry == startups.end() ? std::shared_ptr<eFilePushStartup>() : entry->second.lock();
}

void eFilePushStartup::detach(iTsSource *source)
{
	std::lock_guard<std::mutex> lock(startup_lock);
	startups.erase(source);
}

void eFilePushStartup::advance(int phase, int pid)
{
	std::lock_guard<std::mutex> lock(m_lock);
	if (m_phase >= 0 && phase > m_phase)
	{
		m_phase = phase;
		m_pid = pid;
		m_deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(TIMEOUT_MS);
	}
	m_changed.notify_all();
}

void eFilePushStartup::cancel()
{
	std::lock_guard<std::mutex> lock(m_lock);
	m_phase = -2;
	m_changed.notify_all();
}

int eFilePushStartup::phase()
{
	std::lock_guard<std::mutex> lock(m_lock);
	if (m_phase >= 0 && m_phase < ready && std::chrono::steady_clock::now() >= m_deadline)
		m_phase = -1;
	return m_phase;
}

int eFilePushStartup::wait(int previous, bool eof)
{
	std::unique_lock<std::mutex> lock(m_lock);
	/* At EOF a timeshift file may gain the missing table. Recheck that offset
	   without rewinding, under the same deadline; stop/phase changes wake early. */
	auto until = m_deadline;
	if (eof)
		until = std::min(until, std::chrono::steady_clock::now() + std::chrono::milliseconds(100));
	m_changed.wait_until(lock, until, [this, previous] { return m_phase != previous; });
	if (m_phase == previous && std::chrono::steady_clock::now() >= m_deadline)
		m_phase = -1;
	return m_phase;
}

int eFilePushStartup::tables(unsigned char *buffer, int length, int blocksize)
{
	std::lock_guard<std::mutex> lock(m_lock);
	int kept = 0;
	/* Probe only PSI. Queuing PES before the decoder exists would show the end
	   of a small clip before its replayed beginning. No useful payload is queued. */
	if (blocksize != 188)
		return 0;
	for (int at = 0; at + 188 <= length; at += 188)
	{
		int pid = ((buffer[at + 1] & 0x1f) << 8) | buffer[at + 2];
		if (buffer[at] == 0x47 && (pid == 0 || pid == m_pid))
		{
			if (kept != at)
				memmove(buffer + kept, buffer + at, 188);
			kept += 188;
		}
	}
	return kept;
}
#if HAVE_HISILICON
/* the end of a file that grows (timeshift) on HiSilicon without libreader: hdsFinalRedareCrestere */
#else
/* the end of a file played into the dvr (Broadcom and the others): hdsFinalRedare */
#endif
#include <lib/base/hdsfinalredare.h>

#define PVR_COMMIT 1

//FILE *f = fopen("/log.ts", "wb");

eFilePushThread::eFilePushThread(int io_prio_class, int io_prio_level, int blocksize)
	:prio_class(io_prio_class), prio(io_prio_level), m_messagepump(eApp, 0)
{
	m_stop = 0;
	m_sg = 0;
	m_send_pvr_commit = 0;
	m_stream_mode = 0;
	m_blocksize = blocksize;
	m_fd_source = -1;
	flush();
	enablePVRCommit(0);
	CONNECT(m_messagepump.recv_msg, eFilePushThread::recvEvent);
}

static void signal_handler(int x)
{
}

#if HAVE_HISILICON
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/syscall.h>

/* Waits until fd has data to read, for at most timeout_ms. SIGUSR1 from stop() ends the wait early (the handler is
   installed without SA_RESTART), and a closed descriptor returns at once (POLLNVAL). */
static void hisiWaitReadable(int fd, int timeout_ms)
{
	struct pollfd pfd;
	pfd.fd = fd;
	pfd.events = POLLIN;
	pfd.revents = 0;
	poll(&pfd, 1, timeout_ms);
}

/* Pause before the next read of the recording demux, once the driver has no more data: without it the thread reads
   and writes as soon as the driver has queued anything, down to one packet per wake-up, which is thousands of small
   writes per second. The pause lasts about the time the service needs for HISI_GATHER_BYTES (from the rate read so
   far), between HISI_GATHER_MIN_MS and HISI_GATHER_MS: 14 ms at 37 Mbit/s, the longest one for radio. The demux
   buffer of a recording holds 1 MB (eDVBTSRecorder::start), 220 ms at 37 Mbit/s. */
#define HISI_GATHER_MS 40
#define HISI_GATHER_MIN_MS 4
#define HISI_GATHER_BYTES 65536

/* A read that did not fill the buffer is followed at once by the next one when the demux still has data (poll without
   waiting): a read of the demux can end at the end of a block or of the ring of the driver while more data waits
   behind it. After a read below HISI_FULL_READ this happens only once in a row, so a fast service where every look
   finds one new packet does not turn into one read per packet. */
#define HISI_FULL_READ 16384

/* Counters of a recording thread, written to /tmp/hds-inregistrare-<thread id>.stat at most every HISI_STAT_MS while
   it runs; at the end the file becomes /tmp/hds-inregistrare-ultima.stat (the last recording that ended). */
#define HISI_STAT_MS 2000

/* A read of the recording demux that fails (an error other than EAGAIN, EINTR, EBUSY, EOVERFLOW) or returns 0 is
   repeated after HISI_RETRY_MS instead of ending the thread: the demux of a live service has no end, and the end of the
   thread is not reported to the recording or to the stream server (eDVBTSRecorder::filepushEvent passes on only the
   write errors), so one failed read used to stop the data of a recording or of a 8001 session for good. The thread
   ends as before only after HISI_FAIL_MS of failed reads with no data between them. */
#define HISI_RETRY_MS 20
#define HISI_FAIL_MS 10000

/* Playback into the dvr of a demux (a file as source, the scatter-gather of eDVBChannel). The driver of these boxes keeps
   a TS buffer of 12 MB per RAM port, and its write never waits in an interruptible way: with less than 1 MB free it
   sleeps 100 ms (msleep, state D) and returns EAGAIN; after a write that leaves the buffer more than half used it
   sleeps 10 ms (msleep). The thread reads the file much faster than the decoder plays it, so the buffer is soon full;
   retrying at once, the thread spent almost all its time in those sleeps, in state D at every look (the watchdog of
   the image takes a thread that stays in D for a hung one and restarts the receiver) and with a kernel line 10 times a
   second. Now a write that comes back EAGAIN, or that took HISI_DVR_SLOW_US or more (the 10 ms sleep), means "full":
   the thread waits HISI_DVR_WAIT_US outside the driver (nanosleep, state S) while the decoder still has half of the
   buffer at least (6 MB, more than a second even at 40 Mbit/s), then fills it again. While the decoder is paused
   (setHoldWhenFull) it writes nothing more once the buffer is full: it waits in steps of HISI_DVR_HOLD_US until the
   hold is lifted. stop() and setHoldWhenFull(false) end the wait at once (SIGUSR1, the handler is installed without
   SA_RESTART). */
#define HISI_DVR_SLOW_US 5000

/* SoftCSA loop into a dvr (setDvrLoop): the pause after a part dropped because the driver had no room. As long as
   HISI_DVR_WAIT_US: each refused write already slept 100 ms in the driver (state D), so a short pause would keep the
   thread mostly in D; the live demux buffer (1 MB) holds about a second meanwhile, what overflows is dropped too. */
#define DVR_LOOP_FULL_US HISI_DVR_WAIT_US
#define HISI_DVR_WAIT_US 400000L
#define HISI_DVR_HOLD_US 200000L

/* Sleeps for us microseconds; SIGUSR1 from stop() ends the sleep early (nanosleep is not restarted after a signal
   handler, it returns EINTR). */
static void hisiPause(long us)
{
	struct timespec t;
	t.tv_sec = us / 1000000L;
	t.tv_nsec = (us % 1000000L) * 1000L;
	nanosleep(&t, NULL);
}

/* the descriptor has data to read now (a look without waiting) */
static bool hisiReadable(int fd)
{
	struct pollfd pfd;
	pfd.fd = fd;
	pfd.events = POLLIN;
	pfd.revents = 0;
	return poll(&pfd, 1, 0) > 0 && (pfd.revents & POLLIN);
}

static int64_t hisiNowUs()
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

struct hisiRecordStats
{
	int64_t start_us, saved_us;
	unsigned long long bytes;
	unsigned long reads, full, short_big, small, at_once, eagain, eoverflow, errors, zero_reads, retries, skipped, pauses,
		writes, max_read, loop_full, loop_slow;
	unsigned long long loop_dropped;
	int64_t read_us, read_max_us, pause_us, write_us, write_max_us;
	long last_pause_us;
	int last_errno;
	const char *target;
	char path[64];

	void begin(int fd_dest)
	{
		*this = hisiRecordStats();
		start_us = saved_us = hisiNowUs();
		struct stat st;
		target = "other";
		if (fstat(fd_dest, &st) == 0)
			target = S_ISFIFO(st.st_mode) ? "pipe" : S_ISREG(st.st_mode) ? "file" : S_ISSOCK(st.st_mode) ? "socket" :
				S_ISCHR(st.st_mode) ? "dvr" : "other";
		snprintf(path, sizeof(path), "/tmp/hds-inregistrare-%ld.stat", (long)syscall(SYS_gettid));
	}
	void readDone(int64_t us, int n, size_t maxread)
	{
		read_us += us;
		if (us > read_max_us)
			read_max_us = us;
		if (n > 0)
		{
			reads++;
			bytes += n;
			if ((unsigned long)n > max_read)
				max_read = n;
			if ((size_t)n >= maxread)
				full++;
			else if (n >= HISI_FULL_READ)
				short_big++;
			else
				small++;
		}
		else if (n < 0 && errno == EAGAIN)
			eagain++;
		else if (n < 0 && errno == EOVERFLOW)
			eoverflow++;
		else if (n < 0 && errno != EINTR)
		{
			errors++;
			last_errno = errno;
		}
		else if (n == 0)
			zero_reads++;
	}
	void wrote(int64_t us)
	{
		writes++;
		write_us += us;
		if (us > write_max_us)
			write_max_us = us;
	}
	/* key=value lines, written to a temporary file and renamed, so a reader never sees half a file */
	void save(bool final)
	{
		int64_t now = hisiNowUs();
		if (!final && now - saved_us < HISI_STAT_MS * 1000)
			return;
		saved_us = now;
		int64_t run = now - start_us;
		char text[1280];
		int n = snprintf(text, sizeof(text),
			"target=%s\nrunning=%d\nseconds=%.1f\nbytes=%llu\nmbit_s=%.2f\nreads=%lu\nreads_full=%lu\nreads_short=%lu\n"
			"reads_small=%lu\nread_at_once=%lu\nmax_read=%lu\neagain=%lu\neoverflow=%lu\nread_errors=%lu\n"
			"last_errno=%d\nzero_reads=%lu\nretries=%lu\nskipped=%lu\n"
			"read_ms=%lld\nread_max_ms=%.1f\npauses=%lu\npause_ms=%lld\nlast_pause_ms=%.1f\nwrites=%lu\nwrite_ms=%lld\n"
			"write_max_ms=%.1f\nloop_full=%lu\nloop_dropped=%llu\nloop_slow=%lu\n",
			target, final ? 0 : 1, run / 1e6, bytes, run > 0 ? bytes * 8.0 / run : 0.0, reads, full, short_big, small,
			at_once, max_read, eagain, eoverflow, errors, last_errno, zero_reads, retries, skipped,
			(long long)(read_us / 1000), read_max_us / 1000.0, pauses, (long long)(pause_us / 1000),
			last_pause_us / 1000.0, writes, (long long)(write_us / 1000), write_max_us / 1000.0, loop_full, loop_dropped,
			loop_slow);
		if (n <= 0 || n >= (int)sizeof(text))
			return;
		char tmp[80];
		snprintf(tmp, sizeof(tmp), "%s.tmp", path);
		int fd = ::open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
		if (fd < 0)
			return;
		bool ok = ::write(fd, text, n) == n;
		::close(fd);
		if (!ok || ::rename(tmp, final ? "/tmp/hds-inregistrare-ultima.stat" : path) < 0)
			::unlink(tmp);
		else if (final)
			::unlink(path);
	}
};

#else
#include <poll.h>
#include <sys/stat.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/syscall.h>

/* SoftCSA loop into a dvr on the generic path (setDvrLoop, lib/service/servicedvbsoftdecoder.h): every receiver that is
   not HiSilicon (Broadcom ARM and MIPS, and any machine added later). The source is the live demux of the service, read
   without blocking (the thread sets O_NONBLOCK) after poll: a blocking read of a demux can return only once the whole
   request is filled, which at a low rate holds the data back for a long time. The target is the dvr of a playback demux.
   Reading: the thread gathers up to LOOP_GATHER_BYTES, but does not keep the first byte of a gather longer than
   LOOP_GATHER_MS: parts large enough for the descrambler (it works on batches of packets) at a high rate, and data for
   the decoder at least every LOOP_GATHER_MS at a low one (radio; MPEG audio decoders want frequent writes). A read that
   ends inside a TS packet keeps the start of that packet for the next read, so the stream stays aligned.
   Writing: parts of at most LOOP_PART bytes (a large write needs one large contiguous buffer in the driver, which can fail
   with ENOMEM on fragmented memory). While the buffer of the driver is full it may refuse a write (EAGAIN, ENOMEM) or
   wait in it; after a refusal the thread waits LOOP_RETRY_US outside the driver and tries again, and after LOOP_DROP_MS
   without room it drops the rest of the gather (a live stream cannot wait for a decoder that takes nothing).
   Every wait is bounded, so the thread sees m_stop within LOOP_POLL_MS even when the signal of stop() comes too early. */
#define LOOP_GATHER_BYTES (174 * 188)
#define LOOP_GATHER_MS 15
#define LOOP_POLL_MS 100
#define LOOP_PART (174 * 188)
#define LOOP_RETRY_US 2000L
#define LOOP_DROP_MS 1000
#define LOOP_ERROR_US 20000L
/* a write that took this long waited in the driver (loop_slow) */
#define LOOP_SLOW_US 5000
/* counters written to /tmp/hds-inregistrare-<thread id>.stat at most every LOOP_STAT_MS (the same file and keys as the
   HiSilicon path); at the end the file becomes /tmp/hds-inregistrare-ultima.stat */
#define LOOP_STAT_MS 2000

static int64_t loopNowUs()
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}

/* sleeps outside the driver; SIGUSR1 from stop() ends it early (EINTR, the handler is installed without SA_RESTART) */
static void loopPause(long us)
{
	struct timespec t;
	t.tv_sec = us / 1000000L;
	t.tv_nsec = (us % 1000000L) * 1000L;
	nanosleep(&t, NULL);
}

struct genericLoop
{
	unsigned char tail[188]; /* the start of a packet whose rest the demux has not given yet */
	int tail_len;
	int pending_error; /* report a recording error after writing the whole packets already gathered */
	int64_t start_us, saved_us, read_end_us;
	unsigned long long bytes, loop_dropped, resync;
	unsigned long reads, gathers, eagain, eoverflow, errors, writes, loop_full, loop_slow, loop_retries;
	int64_t write_us, write_max_us, filter_us, filter_max_us;
	int last_errno;
	/* SCB0112A (01.12.2026, Vu+ Duo 4K Lite, asistenta AS345): the dvr refused every write of the loop for 18 minutes
	   (writes=0, loop_full = reads) and the .stat could not say how. Each refused write is counted by its answer: 0
	   bytes, EAGAIN/EWOULDBLOCK, EBUSY, ENOMEM. refused_report: a whole part was dropped and the dvr has taken nothing
	   since the thread started (the thread tells eDVBSoftDecoder, which can change the source of the playback demux);
	   accepted_report: the first write taken after such a report. */
	unsigned long refused_zero, refused_eagain, refused_ebusy, refused_enomem;
	bool refused_report, accepted_report, reported;
	char path[64];

	void begin()
	{
		*this = genericLoop();
		start_us = saved_us = loopNowUs();
		snprintf(path, sizeof(path), "/tmp/hds-inregistrare-%ld.stat", (long)syscall(SYS_gettid));
	}

	/* key=value lines, written to a temporary file and renamed, so a reader never sees half a file */
	void save(bool final)
	{
		int64_t now = loopNowUs();
		if (!final && now - saved_us < LOOP_STAT_MS * 1000)
			return;
		saved_us = now;
		int64_t run = now - start_us;
		char text[1280];
		int n = snprintf(text, sizeof(text),
			"target=dvr\npath=generic\nrunning=%d\nseconds=%.1f\nbytes=%llu\nmbit_s=%.2f\nreads=%lu\ngathers=%lu\n"
			"eagain=%lu\neoverflow=%lu\nread_errors=%lu\nlast_errno=%d\nresync=%llu\nwrites=%lu\nwrite_ms=%lld\n"
			"write_max_ms=%.1f\nloop_full=%lu\nloop_dropped=%llu\nloop_slow=%lu\nloop_retries=%lu\nfilter_ms=%lld\n"
			"filter_max_ms=%.1f\nfilter_pct=%.1f\nrefused_zero=%lu\nrefused_eagain=%lu\nrefused_ebusy=%lu\n"
			"refused_enomem=%lu\n",
			final ? 0 : 1, run / 1e6, bytes, run > 0 ? bytes * 8.0 / run : 0.0, reads, gathers, eagain, eoverflow, errors,
			last_errno, resync, writes, (long long)(write_us / 1000), write_max_us / 1000.0, loop_full, loop_dropped,
			loop_slow, loop_retries, (long long)(filter_us / 1000), filter_max_us / 1000.0,
			run > 0 ? filter_us * 100.0 / run : 0.0, refused_zero, refused_eagain, refused_ebusy, refused_enomem);
		if (n <= 0 || n >= (int)sizeof(text))
			return;
		char tmp[80];
		snprintf(tmp, sizeof(tmp), "%s.tmp", path);
		int fd = ::open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
		if (fd < 0)
			return;
		bool ok = ::write(fd, text, n) == n;
		::close(fd);
		if (!ok || ::rename(tmp, final ? "/tmp/hds-inregistrare-ultima.stat" : path) < 0)
			::unlink(tmp);
		else if (final)
			::unlink(path);
	}

	/* Fills buf with whole packets from the live demux (descriptor without blocking): first the start of a packet kept
	   from the last call, then reads until LOOP_GATHER_BYTES or until the first new byte is LOOP_GATHER_MS old. Returns
	   the bytes in buf, a multiple of blocksize starting with a sync byte, or 0 when the thread stops. */
	template<typename Stop>
	int read(int fd, unsigned char *buf, int maxread, int blocksize, const Stop &stop, bool retryErrors = true)
	{
		if (pending_error && !retryErrors)
		{
			errno = pending_error;
			pending_error = 0;
			return -1;
		}
		int have = 0;
		if (tail_len > 0 && tail_len < blocksize && tail_len < maxread)
		{
			memcpy(buf, tail, tail_len);
			have = tail_len;
		}
		tail_len = 0;
		int64_t first_us = 0; /* when the first new bytes of this gather came */
		while (!stop)
		{
			int whole = have - have % blocksize;
			if (whole >= LOOP_GATHER_BYTES || maxread - have < blocksize)
				break;
			int wait_ms = LOOP_POLL_MS;
			if (whole > 0)
			{
				int64_t left_us = first_us + LOOP_GATHER_MS * 1000LL - loopNowUs();
				if (left_us <= 0)
					break;
				wait_ms = (int)((left_us + 999) / 1000);
			}
			struct pollfd pfd;
			pfd.fd = fd;
			pfd.events = POLLIN;
			pfd.revents = 0;
			int p = poll(&pfd, 1, wait_ms);
			if (stop)
				break;
			if (p == 0)
				continue; /* the checks above decide: send what was gathered, or wait again */
			if (p < 0)
			{
				if (!retryErrors && errno != EINTR)
				{
					if (whole > 0)
					{
						pending_error = errno;
						break;
					}
					return -1;
				}
				if (errno != EINTR)
					loopPause(LOOP_ERROR_US);
				continue;
			}
			ssize_t r = ::read(fd, buf + have, maxread - have);
			if (r > 0)
			{
				if (!first_us)
					first_us = loopNowUs();
				have += r;
				bytes += r;
				reads++;
				continue;
			}
			if (r < 0 && errno == EINTR)
				continue;
			if (r < 0 && (errno == EAGAIN || errno == EWOULDBLOCK || errno == EBUSY))
			{
				/* poll said there is data and the read found none: a driver whose poll does not wait; a pause, so the
				   thread does not keep a core busy */
				eagain++;
				loopPause(LOOP_RETRY_US);
				continue;
			}
			if (r < 0 && errno == EOVERFLOW)
			{
				/* the driver dropped data (its buffer was full); the next bytes start a new packet, so a started packet
				   is dropped too */
				eoverflow++;
				resync += have % blocksize;
				have -= have % blocksize;
				continue;
			}
			/* Ordinary recordings still report fatal errors/EOF to their caller. Only the loop retries them. */
			if (!retryErrors)
			{
				if (have - have % blocksize > 0)
				{
					pending_error = r < 0 ? errno : 0;
					break;
				}
				return r < 0 ? -1 : 0;
			}
			/* The loop has no end; read again after a pause. */
			errors++;
			last_errno = r < 0 ? errno : 0;
			loopPause(LOOP_ERROR_US);
		}
		if (stop)
			return 0;
		/* the stream must start with a sync byte (descrambler, decoder): after anything unusual from the driver, drop the
		   bytes before the first place where two packets in a row start with one */
		int k = 0;
		while (k < have && !(buf[k] == 0x47 && (k + blocksize >= have || buf[k + blocksize] == 0x47)))
			k++;
		if (k)
		{
			resync += k;
			memmove(buf, buf + k, have - k);
			have -= k;
		}
		int whole = have - have % blocksize;
		tail_len = have - whole;
		if (tail_len)
			memcpy(tail, buf + whole, tail_len);
		if (whole)
		{
			gathers++;
			read_end_us = loopNowUs();
		}
		save(false);
		return whole;
	}

	/* Writes len bytes (whole packets) into the dvr in parts of at most LOOP_PART. 0 when everything is written, or what
	   is left was dropped after LOOP_DROP_MS without room; -1 (errno set) on an error after which nothing more can be
	   written. The time since the end of the read is the filter (descrambling) time of this gather. */
	template<typename Stop>
	int write(int fd, const unsigned char *data, int len, const Stop &stop)
	{
		int64_t now = loopNowUs();
		if (read_end_us)
		{
			int64_t f = now - read_end_us;
			filter_us += f;
			if (f > filter_max_us)
				filter_max_us = f;
			read_end_us = 0;
		}
		int done = 0;
		int64_t refused_us = 0; /* start of the current run of refused writes */
		while (done < len && !stop)
		{
			int part = len - done < LOOP_PART ? len - done : LOOP_PART;
			int64_t w0 = loopNowUs();
			ssize_t w = ::write(fd, data + done, part);
			int err = errno;
			int64_t t = loopNowUs();
			if (w > 0)
			{
				if (!writes && reported)
					accepted_report = true; /* the first write taken after the dvr refused everything */
				writes++;
				write_us += t - w0;
				if (t - w0 > write_max_us)
					write_max_us = t - w0;
				if (t - w0 >= LOOP_SLOW_US)
					loop_slow++;
				done += w;
				refused_us = 0;
				continue;
			}
			if (w < 0 && err == EINTR)
				continue; /* stop(): the loop condition looks at stop */
			if (w == 0 || err == EAGAIN || err == EWOULDBLOCK || err == EBUSY || err == ENOMEM)
			{
				if (w == 0)
					refused_zero++;
				else if (err == EBUSY)
					refused_ebusy++;
				else if (err == ENOMEM)
					refused_enomem++;
				else
					refused_eagain++;
				if (!refused_us)
					refused_us = t;
				if (t - refused_us >= LOOP_DROP_MS * 1000LL)
				{
					loop_full++;
					loop_dropped += len - done;
					if (!writes)
						refused_report = reported = true; /* nothing taken since the start: not a slow decoder */
					break;
				}
				loop_retries++;
				loopPause(LOOP_RETRY_US);
				continue;
			}
			last_errno = err;
			save(false);
			errno = err;
			return -1;
		}
		save(false);
		return 0;
	}
};

#endif
void eFilePushThread::thread()
{
	setIoPrio(prio_class, prio);

	off_t dest_pos = 0;
	size_t bytes_read = 0;
	
	off_t current_span_offset = 0;
	size_t current_span_remaining = 0;
	
	size_t written_since_last_sync = 0;
	size_t scratch_written = 0; /* since the last look at the free space (setScratchTarget) */
	/* Save the first scatter/gather span, including a resume position selected by
	   the caller. Probe bytes are replayed only after a filter/decoder transition,
	   with no PES queued before that. A seek calls stop/flush and cancels this handshake. */
	std::shared_ptr<eFilePushStartup> startup = m_startup;
	int startup_phase = eFilePushStartup::waiting;
	off_t startup_offset = 0;
	size_t startup_span = 0;
	bool startup_span_saved = false;
#if HAVE_HISILICON
	bool hisi_gather = true; /* the last read of a descriptor source did not fill the buffer */
	bool hisi_small = true;   /* ... and it brought less than HISI_FULL_READ (or nothing) */
	bool hisi_at_once = false; /* the last read came at once after a short one, without a pause */
	int64_t hisi_cycle_us = 0; /* start of the last pause */
	unsigned long long hisi_cycle_bytes = 0; /* bytes read since then */
	double hisi_rate = 0;      /* bytes per microsecond, smoothed over the pauses */
	int hisi_skip = 0;         /* bytes of a broken packet still to drop from the next reads (alignment) */
	int64_t hisi_fail_us = 0;  /* start of the current run of failed reads, 0 = the last read brought data */
	bool hisi_live = m_fd_source >= 0 && !m_sg; /* the source is the demux of a live service */
	bool hisi_dvr = m_fd_source < 0 && m_sg; /* playback into the dvr (see HISI_DVR_WAIT_US) */
	bool hisi_dvr_full = false; /* the last write into the dvr found the TS buffer of the driver full */
	hisiRecordStats hisi_stats;
	if (m_fd_source >= 0)
	{
		hisi_stats.begin(m_fd_dest);
		hisi_cycle_us = hisiNowUs();
	}
#if HAVE_HISILICON_LIBREADER
#else
	hdsFinalRedareCrestere final_crestere; /* end of a file that grows (timeshift): see lib/base/hdsfinalredare.h */
	/* The writer can stall at the very first empty read, before we observe any growth. */
	if (hisi_dvr && m_source->isTimeshiftRecording())
		final_crestere.creste = true;
#endif
#else
	/* Live recordings need the same bounded demux reads as the loop: a small PAT/PMT filter must not wait
	   for READ_SIZE bytes. File playback keeps its source and scatter/gather path. */
	bool loop = m_dvr_loop && m_fd_source >= 0;
	bool live = m_fd_source >= 0 && !m_sg && m_blocksize == 188;
	genericLoop loop_state;
	if (live || loop)
	{
		loop_state.begin();
		int fl = fcntl(m_fd_source, F_GETFL, 0);
		if (fl < 0 || fcntl(m_fd_source, F_SETFL, fl | O_NONBLOCK) < 0)
			eWarning("[eFilePushThread] live demux stays blocking (%m)");
	}
	hdsFinalRedare final_redare; /* end of file: the decoder plays out its buffer before evtEOF */
#endif

	eDebug("FILEPUSH THREAD START");
	
		/* we set the signal to not restart syscalls, so we can detect our signal. */
	struct sigaction act;
	act.sa_handler = signal_handler; // no, SIG_IGN doesn't do it. we want to receive the -EINTR
	act.sa_flags = 0;
	sigaction(SIGUSR1, &act, 0);
	
	hasStarted();

	/* A relay can stop reading just before a zap. stop() joins this thread on
	   the main loop, and its single SIGUSR1 may arrive before write(). Set
	   O_NONBLOCK here, on the writer reopened via /proc/self/fd, not on the
	   original pipe descriptor held by the server. */
	struct stat target;
	const bool pipe_output = m_fd_source >= 0 && !m_sg && !m_dvr_loop
		&& fstat(m_fd_dest, &target) == 0 && S_ISFIFO(target.st_mode);
	if (pipe_output)
	{
		int flags = fcntl(m_fd_dest, F_GETFL, 0);
		if (flags < 0 || fcntl(m_fd_dest, F_SETFL, flags | O_NONBLOCK) < 0)
		{
			eWarning("[eFilePushThread] cannot set nonblocking pipe output (%m)");
			sendEvent(evtWriteError);
			return;
		}
	}
	bool pipe_full = false;

		/* m_stop must be evaluated after each syscall. */
	while (!m_stop)
	{
		if (pipe_full)
		{
			/* Keep the unwritten bytes. Even without a signal, check stop
			   after at most 20 ms. A closed reader gives EPIPE on retry. */
			pollfd out = {m_fd_dest, POLLOUT, 0};
			int ready = poll(&out, 1, 20);
			if (ready < 0 && errno != EINTR)
			{
				sendEvent(evtWriteError);
				break;
			}
			pipe_full = ready <= 0;
			continue;
		}
		if (startup)
		{
			int phase = startup->phase();
			if (phase == eFilePushStartup::waiting)
				phase = startup->wait(phase);
			if (phase < 0)
			{
				if (phase == -1 && !m_stop)
				{
					eWarning("[eFilePushThread] playback tables did not progress for %d ms", eFilePushStartup::TIMEOUT_MS);
					sendEvent(evtReadError);
				}
				break;
			}
			if (startup_span_saved && (phase != startup_phase))
			{
				m_current_position = startup_offset;
				current_span_offset = startup_offset;
				current_span_remaining = startup_span;
				bytes_read = 0;
				flush();
			}
			startup_phase = phase;
			if (phase == eFilePushStartup::ready)
				startup.reset();
			if (m_stop)
				break;
		}
#if HAVE_HISILICON
		if (hisi_dvr_full)
		{
			hisi_dvr_full = false;
			if (m_hold_when_full)
			{
				eDebug("[eFilePushThread] playback paused, the buffer of the driver is full: waiting outside the driver");
				while (m_hold_when_full && !m_stop)
					hisiPause(HISI_DVR_HOLD_US);
				eDebug("[eFilePushThread] playback goes on");
			}
			else
				hisiPause(HISI_DVR_WAIT_US);
			continue; /* m_stop is checked by the loop */
		}
#endif
			/* first try flushing the bufptr */
		if (m_buf_start != m_buf_end)
		{
				/* filterRecordData wants to work on multiples of blocksize.
				   if it returns a negative result, it means that this many bytes should be skipped
				   *in front* of the buffer. Then, it will be called again. with the newer, shorter buffer.
				   if filterRecordData wants to skip more data then currently available, it must do that internally.
				   Skipped bytes will also not be output.

				   if it returns a positive result, that means that only these many bytes should be used
				   in the buffer. 
				   
				   In either case, current_span_remaining is given as a reference and can be modified. (Of course it 
				   doesn't make sense to decrement it to a non-zero value unless you return 0 because that would just
				   skip some data). This is probably a very special application for fast-forward, where the current
				   span is to be cancelled after a complete iframe has been output.

				   we always call filterRecordData with our full buffer (otherwise we couldn't easily strip from the end)
				   
				   we filter data only once, of course, but it might not get immediately written.
				   that's what m_filter_end is for - it points to the start of the unfiltered data.
				*/
			
			int filter_res;
			
			do
			{
				filter_res = filterRecordData(m_buffer + m_filter_end, m_buf_end - m_filter_end, current_span_remaining);

				if (filter_res < 0)
				{
					eDebug("[eFilePushThread] filterRecordData re-syncs and skips %d bytes", -filter_res);
					m_buf_start = m_filter_end + -filter_res;  /* this will also drop unwritten data */
					ASSERT(m_buf_start <= m_buf_end); /* otherwise filterRecordData skipped more data than available. */
					continue; /* try again */
				}
				
					/* adjust end of buffer to strip dropped tail bytes */
				m_buf_end = m_filter_end + filter_res;
					/* mark data as filtered. */
				m_filter_end = m_buf_end;
			} while (0);
			
			ASSERT(m_filter_end == m_buf_end);
			
			if (m_buf_start == m_buf_end)
				continue;

				/* now write out data. it will be 'aligned' (according to filterRecordData). 
				   absolutely forbidden is to return EINTR and consume a non-aligned number of bytes. 
				*/
#if HAVE_HISILICON
			int to_write = m_buf_end - m_buf_start;
			if (m_dvr_loop && to_write > DVR_LOOP_PART)
				to_write = DVR_LOOP_PART; /* SoftCSA loop into a dvr: parts of whole packets */
			int64_t hisi_w0 = (m_fd_source >= 0 || hisi_dvr) ? hisiNowUs() : 0;
			int w = write(m_fd_dest, m_buffer + m_buf_start, to_write);
#else
			if (loop)
			{
				if (loop_state.write(m_fd_dest, m_buffer + m_buf_start, m_buf_end - m_buf_start, m_stop) < 0)
				{
					eWarning("[eFilePushThread] SoftCSA loop: write error on the dvr (%m)");
					sendEvent(evtWriteError);
					break;
				}
				m_buf_start = m_buf_end; /* written, or dropped when the dvr had no room */
				/* SCB0112A: the dvr has taken nothing since the start (each second while that lasts), or took the first
				   part after that; eDVBSoftDecoder decides (iDVBTSRecorder::eventDvrRefused / eventDvrAccepted) */
				if (loop_state.refused_report)
				{
					loop_state.refused_report = false;
					if (loop_state.loop_full <= 3 || loop_state.loop_full % 60 == 0) /* not a line every second */
						eWarning("[eFilePushThread] SoftCSA loop: the dvr has taken nothing for %lu s (refused: 0 bytes "
							"%lu, EAGAIN %lu, EBUSY %lu, ENOMEM %lu)", loop_state.loop_full, loop_state.refused_zero,
							loop_state.refused_eagain, loop_state.refused_ebusy, loop_state.refused_enomem);
					sendEvent(evtDvrRefused);
				}
				if (loop_state.accepted_report)
				{
					loop_state.accepted_report = false;
					eDebug("[eFilePushThread] SoftCSA loop: the dvr takes the stream now, after %lu refused parts",
						loop_state.loop_full);
					sendEvent(evtDvrAccepted);
				}
				continue;
			}
			int w = write(m_fd_dest, m_buffer + m_buf_start, m_buf_end - m_buf_start);
#endif
#if HAVE_HISILICON
			int hisi_errno = errno; /* the checks below look at errno: the statistics write files */
			if (m_fd_source >= 0)
			{
				int64_t hisi_wus = hisiNowUs() - hisi_w0;
				hisi_stats.wrote(hisi_wus);
				if (m_dvr_loop && w > 0 && hisi_wus >= HISI_DVR_SLOW_US)
					hisi_stats.loop_slow++; /* the driver slept after the write: its buffer is more than half used */
				if (m_dvr_loop && w < 0 && hisi_errno == EAGAIN)
				{
					hisi_stats.loop_full++;
					hisi_stats.loop_dropped += m_buf_end - m_buf_start;
				}
				hisi_stats.save(false);
			}
			else if (hisi_dvr)
				hisi_dvr_full = (w < 0 && hisi_errno == EAGAIN) || (w > 0 && hisiNowUs() - hisi_w0 >= HISI_DVR_SLOW_US);
			errno = hisi_errno;
#endif
//			fwrite(m_buffer + m_buf_start, 1, m_buf_end - m_buf_start, f);
//			eDebug("wrote %d bytes", w);
			if (w <= 0)
			{
#if HAVE_HISILICON
				if (m_dvr_loop && w < 0 && errno == EAGAIN)
				{
					/* the dvr has no room (the decoder stopped taking data): drop what waits and read on after a pause
					   outside the driver; a live stream cannot wait for the decoder */
					m_buf_start = m_buf_end;
					hisiPause(DVR_LOOP_FULL_US);
					continue;
				}
#endif
				if (pipe_output && w < 0 && errno == EAGAIN)
					pipe_full = true;
				if (errno == EINTR || errno == EAGAIN || errno == EBUSY)
					continue;
				eDebug("eFilePushThread WRITE ERROR");
				sendEvent(evtWriteError);
				break;
				// ... we would stop the thread
			}

			written_since_last_sync += w;

			if (written_since_last_sync >= 512*1024)
			{
				int toflush = written_since_last_sync > 2*1024*1024 ?
					2*1024*1024 : written_since_last_sync &~ 4095; // write max 2MB at once
				dest_pos = lseek(m_fd_dest, 0, SEEK_CUR);
				dest_pos -= toflush;
				posix_fadvise(m_fd_dest, dest_pos, toflush, POSIX_FADV_DONTNEED);
				written_since_last_sync -= toflush;
			}

//			printf("FILEPUSH: wrote %d bytes\n", w);
			m_buf_start += w;

			if (m_scratch_keep_free > 0 && (scratch_written += w) >= SCRATCH_CHECK)
			{
				scratch_written = 0;
				struct statvfs st;
				if (fstatvfs(m_fd_dest, &st) == 0 && (int64_t)st.f_bavail * (int64_t)st.f_frsize < m_scratch_keep_free)
				{
					eWarning("[eFilePushThread] the storage of the scratch file is almost full: writing stops");
					sendEvent(evtTargetFull);
					break;
				}
			}
			continue;
		}

			/* now fill our buffer. */
			
		if (m_sg && !current_span_remaining)
		{
			m_sg->getNextSourceSpan(m_current_position, bytes_read, current_span_offset, current_span_remaining);
			ASSERT(!(current_span_remaining % m_blocksize));
			m_current_position = current_span_offset;
			bytes_read = 0;
		}
		if (startup && !startup_span_saved)
		{
			startup_offset = m_current_position;
			startup_span = current_span_remaining;
			startup_span_saved = true;
		}

		size_t maxread = READ_SIZE;
#if HAVE_HISILICON
		/* the demux of a recording: up to 5 blocks of the recording buffer of the chip in one read, so one read takes
		   what the driver gathered during a pause */
		if (m_fd_source >= 0 && !m_sg)
			maxread = sizeof(m_buffer);
#endif
		
			/* if we have a source span, don't read past the end */
		if (m_sg && maxread > current_span_remaining)
			maxread = current_span_remaining;

			/* align to blocksize */
		maxread -= maxread % m_blocksize;

		m_buf_start = 0;
		m_filter_end = 0;
		m_buf_end = 0;

#if HAVE_HISILICON
		/* gather: a read that filled the buffer is followed at once by the next one; after a short read of the demux
		   (read without blocking) the next one also comes at once while the demux still has data (HISI_FULL_READ),
		   otherwise the thread lets it fill for a pause sized by the rate (HISI_GATHER_BYTES) */
		bool hisi_now = false; /* this read comes at once after a short one */
		if (m_fd_source >= 0 && hisi_gather && maxread)
		{
			hisi_now = !(hisi_small && hisi_at_once) && hisiReadable(m_fd_source);
			if (hisi_now)
				hisi_stats.at_once++;
			else
			{
				int64_t t0 = hisiNowUs();
				if (t0 > hisi_cycle_us && hisi_cycle_bytes)
				{
					double r = (double)hisi_cycle_bytes / (t0 - hisi_cycle_us);
					hisi_rate = hisi_rate > 0 ? 0.75 * hisi_rate + 0.25 * r : r;
				}
				long us = HISI_GATHER_MS * 1000L;
				if (hisi_rate > 0 && HISI_GATHER_BYTES / hisi_rate < us)
					us = HISI_GATHER_BYTES / hisi_rate < HISI_GATHER_MIN_MS * 1000L ? HISI_GATHER_MIN_MS * 1000L
						: (long)(HISI_GATHER_BYTES / hisi_rate);
				hisiPause(us);
				hisi_stats.pauses++;
				hisi_stats.pause_us += hisiNowUs() - t0;
				hisi_stats.last_pause_us = us;
				hisi_stats.save(false);
				hisi_cycle_us = t0;
				hisi_cycle_bytes = 0;
				if (m_stop)
					break;
			}
		}
		hisi_at_once = hisi_now;
		int64_t hisi_r0 = m_fd_source >= 0 ? hisiNowUs() : 0;
#else
		if (live || loop)
		{
			m_buf_end = maxread ? loop_state.read(m_fd_source, m_buffer, maxread, m_blocksize, m_stop, loop) : 0;
			if ((loop || m_stop) && m_buf_end <= 0)
				continue; /* only when stopping: a live demux has no end, so no EOF event */
		}
		else
#endif
		if (maxread)
			m_buf_end = m_source->read(m_current_position, m_buffer, maxread);
#if HAVE_HISILICON
		hisi_gather = m_buf_end < (int)maxread;
		hisi_small = m_buf_end < HISI_FULL_READ;
		if (m_fd_source >= 0 && maxread)
			hisi_stats.readDone(hisiNowUs() - hisi_r0, m_buf_end, maxread);
#endif

		if (m_buf_end < 0)
		{
			m_buf_end = 0;
#if HAVE_HISILICON
			/* the demux of a recording is read without blocking here: with no data yet, wait for it instead of
			   reading again at once (which would keep one core busy); m_stop is checked right after the wait */
			if (errno == EAGAIN && m_fd_source >= 0)
			{
				hisi_fail_us = 0; /* the demux answers, it only has no data yet */
				hisiWaitReadable(m_fd_source, 100);
				hisi_at_once = true; /* the first packets wake the thread: let them gather before the next read */
				continue;
			}
#endif
			if (errno == EINTR || errno == EBUSY || errno == EAGAIN)
				continue;
			if (errno == EOVERFLOW)
			{
				eWarning("OVERFLOW while recording");
				continue;
			}
#if HAVE_HISILICON
			if (hisi_live)
			{
				if (!hisi_fail_us)
					eWarning("[eFilePushThread] read error on the recording demux (%m), reading again");
			}
			else
#endif
			eDebug("eFilePushThread *read error* (%m) - not yet handled");
		}

#if HAVE_HISILICON
		if (hisi_live && maxread)
		{
			if (m_buf_end > 0)
				hisi_fail_us = 0;
			else
			{
				int64_t now = hisiNowUs();
				if (!hisi_fail_us)
					hisi_fail_us = now;
				if (now - hisi_fail_us < HISI_FAIL_MS * 1000LL)
				{
					hisi_stats.retries++;
					hisi_stats.save(false);
					hisiPause(HISI_RETRY_MS * 1000L);
					hisi_at_once = true;
					continue;
				}
				eWarning("[eFilePushThread] no data from the recording demux for %d ms, stopping", HISI_FAIL_MS);
			}
		}
		/* the rest of a packet whose start was dropped (its completion failed): drop it from this read too, before the
		   completion below, so the output stays aligned; the position follows every byte taken from the demux, so the
		   source is never asked to seek */
		bool hisi_dropped = false;
		if (hisi_live && hisi_skip > 0 && m_buf_end > 0)
		{
			int k = hisi_skip < m_buf_end ? hisi_skip : m_buf_end;
			memmove(m_buffer, m_buffer + k, m_buf_end - k);
			m_buf_end -= k;
			hisi_skip -= k;
			m_current_position += k;
			hisi_stats.skipped += k;
			hisi_dropped = true;
		}
		/* A read without blocking can end inside a TS packet, when it meets the demux buffer while the driver is
		   still copying into it. The part already read is gone from the demux: read the rest of that packet, which
		   follows at once, instead of dropping the part below (the recording would lose its packet alignment). */
		if (m_fd_source >= 0 && m_buf_end > 0)
		{
			int missing = (m_blocksize - m_buf_end % m_blocksize) % m_blocksize;
			int waits = 0; /* at most 50 waits for the rest: then the packet is dropped (hisi_skip) */
			while (missing > 0 && !m_stop)
			{
				ssize_t r = m_source->read(m_current_position + m_buf_end, m_buffer + m_buf_end, missing);
				if (r > 0)
				{
					m_buf_end += r;
					missing -= r;
					hisi_stats.bytes += r;
				}
				else if (((r < 0 && errno == EAGAIN) || r == 0) && ++waits <= 50)
					hisiWaitReadable(m_fd_source, 100);
				else if (r < 0 && errno == EINTR)
					continue; /* m_stop is checked by the loop */
				else
					break;
			}
		}
		if (m_fd_source >= 0 && m_buf_end > 0)
			hisi_cycle_bytes += m_buf_end;
#endif
			/* a read might be mis-aligned in case of a short read. */
		int d = m_buf_end % m_blocksize;
		if (d)
		{
			m_buf_end -= d;
#if HAVE_HISILICON
			if (hisi_live)
			{
				hisi_skip = m_blocksize - d;
				m_current_position += d;
				hisi_stats.skipped += d;
				hisi_dropped = true;
			}
#endif
		}
#if HAVE_HISILICON
		/* this read brought only bytes of a broken packet, now dropped: read again, it is not the end */
		if (hisi_dropped && m_buf_end == 0 && !m_stop)
			continue;
#endif

		if (m_buf_end == 0)
		{
			if (startup)
			{
				startup->wait(startup_phase, true);
				continue;
			}
#if HAVE_HISILICON
#if HAVE_HISILICON_LIBREADER
#else
			final_crestere.capat();
#endif
#endif
				/* on EOF, try COMMITting once. */
			if (m_send_pvr_commit)
			{
				struct pollfd pfd;
				pfd.fd = m_fd_dest;
				pfd.events = POLLIN;
				switch (poll(&pfd, 1, 250)) // wait for 250ms
				{
					case 0:
						eDebug("wait for driver eof timeout");
						continue;
					case 1:
						eDebug("wait for driver eof ok");
#if HAVE_HISILICON
#if HAVE_HISILICON_LIBREADER
#else
						/* The decoder can still hold seconds of video. Give a known timeshift source the
						   full retry window from the first empty read, even if no growth was seen yet.
						   Winding to the end still means "back to live". */
						if (hisi_dvr && !m_trick_play && final_crestere.maiAsteapta())
						{
							hisiPause(hdsFinalRedareCrestere::PAS_MS * 1000L); /* SIGUSR1 from stop() ends it early */
							continue; /* m_stop is checked by the while */
						}
#endif
#else
						/* the driver has taken everything, but the decoder still holds a few seconds of picture
						   and sound: read the file again every second (a timeshift file can still grow), and
						   send evtEOF only when nothing new came for hdsFinalRedare::PASI_MAX seconds */
						if (final_redare.maiAsteapta())
						{
							loopPause(hdsFinalRedare::PAS_MS * 1000L); /* SIGUSR1 from stop() ends it early */
							continue; /* m_stop is checked by the while */
						}
#endif
						break;
					default:
						eDebug("wait for driver eof aborted by signal");
						continue;
				}
			}
			
				/* in stream_mode, we are sending EOF events 
				   over and over until somebody responds.
				   
				   in stream_mode, think of evtEOF as "buffer underrun occured". */
			sendEvent(evtEOF);

			if (m_stream_mode)
			{
				eDebug("reached EOF, but we are in stream mode. delaying 1 second.");
				sleep(1);
				continue;
			}
			break;
		} else
		{
#if HAVE_HISILICON
#if HAVE_HISILICON_LIBREADER
#else
			final_crestere.dateNoi();
#endif
#else
			final_redare.dateNoi();
#endif
			m_current_position += m_buf_end;
			bytes_read += m_buf_end;
			if (m_sg)
				current_span_remaining -= m_buf_end;
			if (startup)
				m_buf_end = startup->tables(m_buffer, m_buf_end, m_blocksize);
		}
//		printf("FILEPUSH: read %d bytes\n", m_buf_end);
	}
	if (m_scratch_keep_free <= 0)
		fdatasync(m_fd_dest);
#if HAVE_HISILICON
	if (m_fd_source >= 0)
		hisi_stats.save(true);
#else
	if (loop)
		loop_state.save(true);
#endif

	eDebug("FILEPUSH THREAD STOP");
}

void eFilePushThread::start(int fd, int fd_dest)
{
	eRawFile *f = new eRawFile();
	ePtr<iTsSource> source = f;
	f->setfd(fd);
	m_fd_source = fd;
	start(source, fd_dest);
}

int eFilePushThread::start(const char *file, int fd_dest)
{
	eRawFile *f = new eRawFile();
	ePtr<iTsSource> source = f;
	if (f->open(file) < 0)
		return -1;
	m_fd_source = -1;
	start(source, fd_dest);
	return 0;
}

void eFilePushThread::start(ePtr<iTsSource> &source, int fd_dest)
{
	m_source = source;
	m_startup = m_sg && !m_dvr_loop ? eFilePushStartup::find(source.operator->()) : std::shared_ptr<eFilePushStartup>();
	m_fd_dest = fd_dest;
	m_current_position = 0;
	resume();
}

void eFilePushThread::stop()
{
	if (m_startup)
		m_startup->cancel();
		/* if we aren't running, don't bother stopping. */
	if (!sync())
	{
		m_startup.reset();
		return;
	}

	m_stop = 1;

	eDebug("stopping thread."); /* just do it ONCE. it won't help to do this more than once. */
	sendSignal(SIGUSR1);
	kill(0);
	m_startup.reset();
}

void eFilePushThread::pause()
{
	stop();
}

void eFilePushThread::resume()
{
	m_stop = 0;
	run();
}

void eFilePushThread::flush()
{
	m_buf_start = m_buf_end = m_filter_end = 0;
}

#if HAVE_HISILICON
void eFilePushThread::setHoldWhenFull(bool hold)
{
	m_hold_when_full = hold ? 1 : 0;
	/* a thread waiting outside the driver goes on at once */
	if (!hold && sync())
		sendSignal(SIGUSR1);
}

#endif
void eFilePushThread::enablePVRCommit(int s)
{
	m_send_pvr_commit = s;
}

void eFilePushThread::setStreamMode(int s)
{
	m_stream_mode = s;
}

void eFilePushThread::setScatterGather(iFilePushScatterGather *sg)
{
	m_sg = sg;
}

void eFilePushThread::sendEvent(int evt)
{
	m_messagepump.send(evt);
}

void eFilePushThread::recvEvent(const int &evt)
{
	m_event(evt);
}

int eFilePushThread::filterRecordData(const unsigned char *data, int len, size_t &current_span_remaining)
{
	return len;
}
