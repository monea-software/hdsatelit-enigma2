/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <stdio.h>
#include <lib/dvb/dvbapi_compat.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <errno.h>
#include <unistd.h>
#include <signal.h>
#include <sys/eventfd.h>
#include <poll.h>
#include <time.h>
#include <atomic>
#include <lib/dvb/csaengine.h>

// #define FUZZING 1

#if FUZZING
		/* change every 1:FUZZING_PROPABILITY byte */
#define FUZZING_PROPABILITY 100
#endif

#if HAVE_DVB_API_VERSION < 3
#include <ost/dmx.h>

#ifndef DMX_SET_NEGFILTER_MASK
	#define DMX_SET_NEGFILTER_MASK   _IOW('o',48,uint8_t *)
#endif

#ifndef DMX_GET_STC
	struct dmx_stc
	{
		unsigned int num;	/* input : which STC? O..N */
		unsigned int base;	/* output: divisor for stc to get 90 kHz clock */
		unsigned long long stc; /* output: src in 'base'*90 kHz units */
	};
	#define DMX_GET_STC		_IOR('o', 50, struct dmx_stc)
#endif

#else
#include <linux/dvb/dmx.h>

#define HAVE_ADD_PID

#ifdef HAVE_ADD_PID

#if HAVE_DVB_API_VERSION > 3
#ifndef DMX_ADD_PID
#define DMX_ADD_PID		_IOW('o', 51, __u16)
#define DMX_REMOVE_PID		_IOW('o', 52, __u16)
#endif
#else
#define DMX_ADD_PID              _IO('o', 51)
#define DMX_REMOVE_PID           _IO('o', 52)

typedef enum {
	DMX_TAP_TS = 0,
	DMX_TAP_PES = DMX_PES_OTHER, /* for backward binary compat. */
} dmx_tap_type_t;
#endif

#endif

#endif

#include "crc32.h"

#include <lib/base/eerror.h>
#include <lib/base/filepush.h>
#include <lib/dvb/idvb.h>
#include <lib/dvb/demux.h>
#include <lib/dvb/hdsvorbirets.h>
#include <mutex>
#include <lib/dvb/esection.h>
#include <lib/dvb/decoder.h>
#include <lib/dvb/pvrparse.h>
#if HAVE_HISILICON
#include <sys/stat.h>
#endif
#if HAVE_HISILICON
#include <lib/dvb/hdspazademux.h>
#endif

eDVBDemux::eDVBDemux(int adapter, int demux): adapter(adapter), demux(demux)
{
	m_dvr_busy = 0;
}

eDVBDemux::~eDVBDemux()
{
}

int eDVBDemux::openDemux(void)
{
	char filename[128];
#if HAVE_DVB_API_VERSION < 3
	snprintf(filename, 128, "/dev/dvb/card%d/demux%d", adapter, demux);
#else
	snprintf(filename, 128, "/dev/dvb/adapter%d/demux%d", adapter, demux);
#endif
	return ::open(filename, O_RDWR);
}

int eDVBDemux::openDVR(int flags)
{
	char filename[128];
	snprintf(filename, 128, "/dev/dvb/adapter%d/dvr%d", adapter, demux);
	return ::open(filename, flags);
}

#if defined(__sh__)
int eDVBDemux::openDVRLast(int flags, int count)
{
	if (count < 1)
		return -1;
	char path[128];
	snprintf(path, sizeof(path), "/dev/dvb/adapter%d/dvr%d", adapter, count - 1);
	eDebug("[hdsdemux] playback write %s", path);
	return ::open(path, flags);
}
#endif

DEFINE_REF(eDVBDemux)

RESULT eDVBDemux::setSourceFrontend(int fenum)
{
#if HAVE_DVB_API_VERSION >= 3
	int fd = openDemux();
	int n = DMX_SOURCE_FRONT0 + fenum;
	int res = ::ioctl(fd, DMX_SET_SOURCE, &n);
#if defined(__sh__)
	const int saved_errno = errno;
	eDebug("[hdsdemux] demux%d source=%d DMX_SET_SOURCE result=%d errno=%d", demux, n, res, res < 0 ? saved_errno : 0);
	errno = saved_errno;
#endif
#if HDS_CALCULATOR
	/* LNX3112A: a card of a computer: the demux belongs to its adapter and the kernel has no DMX_SET_SOURCE (gone since 4.16). It is fed by the tuner of the
	   card without asking, so the number is kept: eDVBResourceManager::allocateDemux shares the demux by it. The virtual tuner takes the request. */
	source = fenum;
	m_hds_placa_pc = res != 0;
	if (res)
		eDebug("[eDVBDemux] adapter%d demux%d belongs to its card (DMX_SET_SOURCE: %m)", adapter, demux);
#else
	if (res)
		eDebug("DMX_SET_SOURCE failed! - %m");
	else
		source = fenum;
#endif
	::close(fd);
	return res;
#endif
	return 0;
}

/* ==== SCB0212A (02.12.2026, Vu+ Duo 4K Lite, assistance sessions AS345 and AS356): the first source number the driver
   takes as a dvr. The Broadcom drivers of these boards read a DMX_SET_SOURCE number below the one in
   /proc/stb/frontend/dvr_source_offset as a tuner, and from it up as the playback of the demux (read in the driver: 24 on
   the Lite, whose FBC inputs go up to 23; 18 on gb7252). There DMX_SOURCE_DVR0 + N (16..23) was a tuner: the dvr took no
   write, and the picture of the SoftCSA loop (and of recordings and timeshift) never came. The Vu+ 4K drivers give "32"
   there and take as playback everything above 4, 11, 13, 19 or 21 (by model), so DMX_SOURCE_DVR0 + N was a tuner on the
   Duo 4K, Duo 4K SE and Ultimo 4K too, and stays playback on the others. Without the file (Duo2, Solo SE, Dreambox)
   the number stays DMX_SOURCE_DVR0 + N. The HiSilicon drivers have a writable file of the same name whose meaning
   was never read in their code; their playback works with DMX_SOURCE_DVR0 + N, so there the file is not read at all.
   On these Broadcom drivers the number above the offset only says "playback": each demux takes the writes of its own dvr
   (measured on the Lite: demux4 with 40 and 44, demux8 with 24), so two dvr numbers may get the same source number. ==== */
#if HAVE_DVB_API_VERSION >= 3
#if !HAVE_HISILICON
static const char HDS_DVR_SOURCE_OFFSET[] = "/proc/stb/frontend/dvr_source_offset";
static const int HDS_DVR_SOURCE_OFFSET_MAX = 64;

/* the number in the file of the driver, or -1 without the file or when it holds no sane number */
static int hdsReadDvrSourceOffset(const char *path)
{
	FILE *f = fopen(path, "r");
	if (!f)
		return -1;
	int offset = -1;
	if (fscanf(f, "%d", &offset) != 1 || offset <= 0 || offset > HDS_DVR_SOURCE_OFFSET_MAX)
		offset = -1;
	fclose(f);
	return offset;
}
#endif

/* the DMX_SET_SOURCE number for dvr<pvrnum>: DMX_SOURCE_DVR0 + pvrnum as on every board, unless the driver would read
   that number as a tuner (below its offset); then the same dvr counted from the offset */
static int hdsDvrSourceNumber(int pvrnum, int offset)
{
	int n = DMX_SOURCE_DVR0 + pvrnum;
	if (offset > 0 && n < offset)
		n = offset + pvrnum;
	return n;
}

static int hdsDvrSourceOffset()
{
#if HAVE_HISILICON
	return -1;
#else
	/* a constant of the driver: read once per process */
	static const int offset = hdsReadDvrSourceOffset(HDS_DVR_SOURCE_OFFSET);
	return offset;
#endif
}
#endif
/* ==== end SCB0212A ==== */

RESULT eDVBDemux::setSourcePVR(int pvrnum)
{
#if HAVE_DVB_API_VERSION >= 3
	int fd = openDemux();
	int offset = hdsDvrSourceOffset();
	int n = hdsDvrSourceNumber(pvrnum, offset);
	int res = ::ioctl(fd, DMX_SET_SOURCE, &n);
#if defined(__sh__)
	const int saved_errno = errno;
	eDebug("[hdsdemux] demux%d source=%d DMX_SET_SOURCE result=%d errno=%d", demux, n, res, res < 0 ? saved_errno : 0);
	errno = saved_errno;
#endif
	if (n != DMX_SOURCE_DVR0 + pvrnum)
	{
		/* one line per allocation, only on the boards with the offset: the log of one zap says what the driver got */
		if (res)
		{
			eDebug("[eDVBDemux] demux%d from dvr%d: DMX_SET_SOURCE %d (dvr_source_offset %d) refused: %m, %d as before",
				demux, pvrnum, n, offset, DMX_SOURCE_DVR0 + pvrnum);
			n = DMX_SOURCE_DVR0 + pvrnum;
			res = ::ioctl(fd, DMX_SET_SOURCE, &n);
#if defined(__sh__)
			const int retry_errno = errno;
			eDebug("[hdsdemux] demux%d source=%d DMX_SET_SOURCE retry result=%d errno=%d", demux, n, res, res < 0 ? retry_errno : 0);
			errno = retry_errno;
#endif
		}
		else
			eDebug("[eDVBDemux] demux%d from dvr%d: DMX_SET_SOURCE %d (dvr_source_offset %d)", demux, pvrnum, n, offset);
	}
	source = -1;
	::close(fd);
	return res;
#endif
	return 0;
}

RESULT eDVBDemux::createSectionReader(eMainloop *context, ePtr<iDVBSectionReader> &reader)
{
	RESULT res;
	reader = new eDVBSectionReader(this, context, res);
	if (res)
		reader = 0;
	return res;
}

RESULT eDVBDemux::createPESReader(eMainloop *context, ePtr<iDVBPESReader> &reader)
{
	RESULT res;
	reader = new eDVBPESReader(this, context, res);
	if (res)
		reader = 0;
	return res;
}

RESULT eDVBDemux::createTSRecorder(ePtr<iDVBTSRecorder> &recorder)
{
	if (m_dvr_busy)
		return -EBUSY;
	recorder = new eDVBTSRecorder(this);
	return 0;
}

RESULT eDVBDemux::createBitrateCounter(ePtr<iDVBBitrateCounter> &counter)
{
#if HAVE_DVB_API_VERSION < 3
	(void)counter;
	return -1;
#else
	counter = new eDVBBitrateCounter(this);
	return 0;
#endif
}

/* The bitrate of an encrypted service on HiSilicon (BR2, 16.11.2026, lib/service/servicedvb.cpp getLiveBitrate): there
 * a TS tap of one PID gets nothing of its own. The record path of the driver has groups (at most 3 per demux); only PID 0
 * opens one, the other PIDs join the group opened last, and the data of a group goes to the filter of its PID 0
 * (the guard of the record channel, in the HiSilicon parts of eDVBTSRecorder). So the TS packets come only to a recording that
 * starts with PID 0: the caller adds PID 0 and its PIDs, sets the counting slots and a target that takes everything
 * (/dev/null). For the driver it is one more recording, with the guard of the record channel like every recording
 * (eDVBTSRecorder::start / stop), so no buffer is lost. Only on a covered demux (0 and 1 of adapter 0) where nothing
 * else records: the recordings, the streams and the timeshift keep their record groups. */
RESULT eDVBDemux::createCountingRecorder(ePtr<iDVBTSRecorder> &recorder)
{
#if HAVE_HISILICON
	if (hdsPazaRecorders(adapter, demux) != 0)
		return -1;
	recorder = new eDVBTSRecorder(this);
	return 0;
#else
	(void)recorder;
	return -1;
#endif
}

/* ==== eDVBBitrateCounter (see demux.h): from the GPL-2.0 sources of a public enigma2, commits 2d5bc2b55524 and
   ce2af803e20f (Huevos, 10.2026); here without the TS tap on HiSilicon, and with the packets mode for encrypted services
   (BR2, 16.11.2026). The SoftCSA loop counts in its own recorder (eDVBRecordFileThread::countPIDs). ==== */

static int64_t bitrateMonotonicUs()
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (int64_t)ts.tv_sec * 1000000 + ts.tv_nsec / 1000;
}

eDVBBitrateCounter::eDVBBitrateCounter(eDVBDemux *demux):
	m_demux(demux), m_pid(-1), m_packets(false), m_part_len(0), m_fd(-1), m_wake_fd(-1), m_buf(188 * 512),
	m_bytes(0), m_last_query_us(0), m_exited(true), m_ts_tap(false),
	m_win_bytes(0), m_win_us(0), m_kbps(0)
{
}

DEFINE_REF(eDVBBitrateCounter)

eDVBBitrateCounter::~eDVBBitrateCounter()
{
	stop();
}

bool eDVBBitrateCounter::tsTapAllowed()
{
	/* two plain blocks, not one #if with ||: the source checks of the HiSilicon parts (teste/test_verif_radio_regresii.py
	   rezolva_hisilicon) read only a plain #if HAVE_HISILICON */
#if HAVE_HISILICON
	/* HiSilicon: a TS tap is a record channel of the driver (see demux.h) */
	return false;
#else
#if HAVE_DVB_API_VERSION <= 3
	/* old API: no DMX_OUT_TSDEMUX_TAP */
	return false;
#else
	return true;
#endif
#endif
}

/* Demux filter of one PID. ts == false: PES tap, the payload of the PID. ts == true: TS tap, the raw packets of the
 * PID, opened the way the recorder opens it. Which of the two a driver delivers differs between boxes. */
int eDVBBitrateCounter::openFilter(int pid, bool ts)
{
#if HAVE_DVB_API_VERSION < 3
	(void)pid;
	(void)ts;
	return -1;
#else
	if (ts && !tsTapAllowed())
		return -1;
	/* read-only, the way the recorder opens its TS tap (openDemux() would give O_RDWR) */
	char filename[32] = {};
	snprintf(filename, sizeof(filename), "/dev/dvb/adapter%d/demux%d", m_demux->adapter, m_demux->demux);
	int fd = ::open(filename, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
	{
		eDebug("[eDVBBitrateCounter] open %s failed: %m", filename);
		return -1;
	}
	::fcntl(fd, F_SETFL, O_NONBLOCK);
	if (::ioctl(fd, DMX_SET_BUFFER_SIZE, BUFFER_SIZE) < 0)
		eDebug("[eDVBBitrateCounter] DMX_SET_BUFFER_SIZE failed: %m");

	dmx_pes_filter_params flt = {};
	flt.pes_type = DMX_PES_OTHER;
#if HAVE_DVB_API_VERSION > 3
	flt.output = ts ? DMX_OUT_TSDEMUX_TAP : DMX_OUT_TAP;
#else
	flt.output = DMX_OUT_TAP;
#endif
	flt.pid = pid;
	flt.input = DMX_IN_FRONTEND;
	flt.flags = ts ? 0 : DMX_IMMEDIATE_START;
	if (::ioctl(fd, DMX_SET_PES_FILTER, &flt) < 0 || (ts && ::ioctl(fd, DMX_START) < 0))
	{
		eDebug("[eDVBBitrateCounter] cannot filter pid=%04x (%s tap on %s): %m", pid, ts ? "TS" : "PES", filename);
		::close(fd);
		return -1;
	}
	return fd;
#endif
}

/* The payload of the TS packets of m_pid in buf (tsPayloadBytes), on the counting thread. A read may end inside a
 * packet: the part is kept and finished by the next read; a lost sync is found again on 0x47. */
uint64_t eDVBBitrateCounter::countTs(const unsigned char *buf, int len)
{
	uint64_t bytes = 0;
	int i = 0;
	if (m_part_len)
	{
		const int need = 188 - m_part_len;
		if (len < need)
		{
			memcpy(m_part + m_part_len, buf, len);
			m_part_len += len;
			return 0;
		}
		memcpy(m_part + m_part_len, buf, need);
		m_part_len = 0;
		if (m_part[0] == 0x47 && (((m_part[1] & 0x1f) << 8) | m_part[2]) == m_pid)
			bytes += tsPayloadBytes(m_part);
		i = need;
	}
	while (i + 188 <= len)
	{
		if (buf[i] != 0x47)
		{
			++i;
			continue;
		}
		if ((((buf[i + 1] & 0x1f) << 8) | buf[i + 2]) == m_pid)
			bytes += tsPayloadBytes(buf + i);
		i += 188;
	}
	if (i < len && buf[i] == 0x47)
	{
		m_part_len = len - i;
		memcpy(m_part, buf + i, m_part_len);
	}
	return bytes;
}

int eDVBBitrateCounter::startThread()
{
	/* always start on the PES tap: a TS tap that was needed once is not trusted for the next start. In the packets mode
	   (encrypted service) only the TS tap: the PES tap would count wrong there */
	bool ts = m_packets;
	int fd = openFilter(m_pid, ts);
	if (fd < 0 && !m_packets && tsTapAllowed())
	{
		/* the driver does not take a PES filter on this PID: the TS tap is the only way */
		ts = true;
		fd = openFilter(m_pid, true);
	}
	if (fd < 0)
		return -1;
	m_ts_tap = ts;
	int wake = ::eventfd(0, EFD_CLOEXEC);
	if (wake < 0)
	{
		eDebug("[eDVBBitrateCounter] eventfd failed: %m");
		::ioctl(fd, DMX_STOP);
		::close(fd);
		return -1;
	}
	m_fd = fd;
	m_wake_fd = wake;
	m_part_len = 0;
	m_bytes = 0;
	m_last_query_us = bitrateMonotonicUs();
	m_win_bytes = 0;
	m_win_us = 0;
	m_kbps = 0;
	m_exited = false;
	if (run())
	{
		::ioctl(m_fd, DMX_STOP);
		::close(m_fd);
		::close(m_wake_fd);
		m_fd = m_wake_fd = -1;
		m_exited = true;
		return -1;
	}
	return 0;
}

void eDVBBitrateCounter::stopThread()
{
	if (m_wake_fd >= 0)
	{
		uint64_t one = 1;
		ssize_t w = ::write(m_wake_fd, &one, sizeof(one));
		(void)w;
	}
	kill(); /* joins the thread; nothing to do when it never ran or ended already */
	if (m_fd >= 0)
	{
		::ioctl(m_fd, DMX_STOP);
		::close(m_fd);
		m_fd = -1;
	}
	if (m_wake_fd >= 0)
	{
		::close(m_wake_fd);
		m_wake_fd = -1;
	}
}

RESULT eDVBBitrateCounter::start(int pid, bool packets)
{
	stop();
	if (pid <= 0 || pid >= 0x2000)
		return -1;
	if (packets && !tsTapAllowed())
		return -1; /* no TS packets of one PID here, and a PES tap counts wrong on a scrambled PID */
	m_pid = pid;
	m_packets = packets;
	m_ts_tap = false; /* a new PID starts on the PES tap again (the packets mode on the TS tap) */
	if (startThread())
	{
		m_pid = -1;
		return -1;
	}
	return 0;
}

RESULT eDVBBitrateCounter::stop()
{
	stopThread();
	m_pid = -1;
	return 0;
}

/* Runs on the counting thread: read what the filter has and add it up, nothing else. */
void eDVBBitrateCounter::thread()
{
	hasStarted();

	struct pollfd pfd[2] = {};
	pfd[0].fd = m_fd;
	pfd[0].events = POLLIN;
	pfd[1].fd = m_wake_fd;
	pfd[1].events = POLLIN;

	/* progress watchdog: a filter that stays silent for TAP_FALLBACK_US is opened again. If it never delivered a
	 * byte since it was opened, the other kind of tap is tried (where it is allowed), otherwise the same kind again;
	 * in the packets mode always the TS tap */
	int64_t progress_us = bitrateMonotonicUs();
	uint64_t seen_bytes = 0;
	bool delivered = false;

	while (true)
	{
		int r = ::poll(pfd, 2, POLL_TIMEOUT_MS);
		if (r < 0)
		{
			if (errno == EINTR)
				continue;
			eDebug("[eDVBBitrateCounter] poll failed: %m");
			break;
		}
		if (pfd[1].revents)
			break; /* stop() */
		if (pfd[0].revents & POLLNVAL)
			break;
		if (pfd[0].revents & (POLLIN | POLLERR))
		{
			bool failed = false;
			for (int n = 0; n < 16; ++n)
			{
				ssize_t len = ::read(m_fd, m_buf.data(), m_buf.size());
				if (len > 0)
				{
					/* a TS tap: the payload of its packets, the same scrambled or clear; a PES tap: the payload as read */
					const uint64_t got = m_ts_tap.load() ? countTs(m_buf.data(), (int)len) : (uint64_t)len;
					if (got)
						m_bytes.fetch_add(got, std::memory_order_relaxed);
					continue;
				}
				/* EOVERFLOW: the filter buffer ran full and bytes were dropped, keep counting */
				if (len < 0 && (errno == EOVERFLOW || errno == EINTR))
					continue;
				if (len < 0 && errno != EAGAIN)
				{
					eDebug("[eDVBBitrateCounter] read failed: %m");
					failed = true;
				}
				break;
			}
			if (failed)
				break;
		}
		const int64_t now_us = bitrateMonotonicUs();
		const uint64_t bytes_now = m_bytes.load(std::memory_order_relaxed);
		if (bytes_now != seen_bytes)
		{
			seen_bytes = bytes_now;
			progress_us = now_us;
			delivered = true;
		}
		else if (now_us - progress_us >= TAP_FALLBACK_US)
		{
			/* only this thread touches m_fd while it runs */
			const bool ts = m_packets ? true : (delivered || !tsTapAllowed()) ? m_ts_tap.load() : !m_ts_tap.load();
			::ioctl(m_fd, DMX_STOP);
			::close(m_fd);
			m_part_len = 0;
			m_fd = openFilter(m_pid, ts);
			if (m_fd < 0)
				break;
			pfd[0].fd = m_fd;
			m_ts_tap = ts;
			delivered = false;
			progress_us = now_us;
		}
		if (bitrateMonotonicUs() - m_last_query_us.load(std::memory_order_relaxed) > IDLE_US)
			break; /* nobody asks any more: give the demux filter back */
	}

	if (m_fd >= 0)
	{
		::ioctl(m_fd, DMX_STOP);
		::close(m_fd);
		m_fd = -1;
	}
	m_exited = true;
}

int eDVBBitrateCounter::getKbps()
{
	if (m_pid < 0)
		return -1;

	const int64_t now = bitrateMonotonicUs();
	m_last_query_us.store(now, std::memory_order_relaxed);

	if (m_exited)
	{
		/* the counting thread gave up while nobody asked: start over, the first window is measured from now */
		stopThread();
		if (startThread())
		{
			m_pid = -1;
			return -1;
		}
	}

	const uint64_t bytes = m_bytes.load(std::memory_order_relaxed);
	if (!m_win_us)
	{
		m_win_us = now;
		m_win_bytes = bytes;
		return m_kbps;
	}
	const int64_t delta_us = now - m_win_us;
	if (delta_us >= MIN_WINDOW_US)
	{
		/* bytes * 8 / 1000 / (us / 1e6) == bytes * 8000 / us; payload in both taps (a TS tap counts tsPayloadBytes) */
		m_kbps = (int)((bytes - m_win_bytes) * 8000ULL / (uint64_t)delta_us * PES_PAYLOAD_PERCENT / 100);
		m_win_us = now;
		m_win_bytes = bytes;
	}
	return m_kbps;
}

RESULT eDVBDemux::getMPEGDecoder(ePtr<iTSMPEGDecoder> &decoder, int primary)
{
	/* 0/1 keep their original meaning. -2/-3 select extra live windows. */
	if (primary < -3)
		return -1;
	decoder = new eTSMPEGDecoder(this, primary < 0 ? -primary : (primary ? 0 : 1));
	return 0;
}

RESULT eDVBDemux::getSTC(pts_t &pts, int num)
{
	int fd = openDemux();
	
	if (fd < 0)
		return -ENODEV;

	struct dmx_stc stc;
	stc.num = num;
	stc.base = 1;
	
	if (ioctl(fd, DMX_GET_STC, &stc) < 0)
	{
		eDebug("DMX_GET_STC failed!");
		::close(fd);
		return -1;
	}
	
	pts = stc.stc;
	
	eDebug("DMX_GET_STC - %lld", pts);
	
	::close(fd);
	return 0;
}

RESULT eDVBDemux::flush()
{
	// FIXME: implement flushing the PVR queue here.
	
	m_event(evtFlush);
	return 0;
}

RESULT eDVBDemux::connectEvent(const sigc::slot<void(int)> &event, ePtr<eConnection> &conn)
{
	conn = new eConnection(this, m_event.connect(event));
	return 0;
}

void eDVBSectionReader::data(int)
{
	__u8 data[4096]; // max. section size
	int r;
	r = ::read(fd, data, 4096);
#if FUZZING
	int j;
	for (j = 0; j < r; ++j)
	{
		if (!(rand()%FUZZING_PROPABILITY))
			data[j] ^= rand();
	}
#endif	
	if(r < 0)
	{
		eWarning("ERROR reading section - %m\n");
		return;
	}
	if (checkcrc)
	{
			// this check should never happen unless the driver is crappy!
		unsigned int c;
		if ((c = crc32((unsigned)-1, data, r)))
		{
			eDebug("crc32 failed! is %x\n", c);
			return;
		}
	}
	if (active)
		read(data);
	else
		eDebug("data.. but not active");
}

eDVBSectionReader::eDVBSectionReader(eDVBDemux *demux, eMainloop *context, RESULT &res): demux(demux)
{
	char filename[128];
	fd = demux->openDemux();
	
	if (fd >= 0)
	{
		notifier=eSocketNotifier::create(context, fd, eSocketNotifier::Read, false);
		CONNECT(notifier->activated, eDVBSectionReader::data);
		res = 0;
	} else
	{
		perror(filename);
		res = errno;
	}
}

DEFINE_REF(eDVBSectionReader)

eDVBSectionReader::~eDVBSectionReader()
{
	/* HD Satelit (VDL1112B): on Zgemma H8 the h8_4 driver can call dvb_dmxdev_section_callback from the dmx_work thread
	 * on an already closed filter (kernel oops NULL pointer, 11.12.2026 09:16 and 17:50, then hard reboot via watchdog).
	 * The active filter is stopped explicitly, before close, so it does not receive sections during closing. */
	if (fd >= 0 && active)
	{
		::ioctl(fd, DMX_STOP);
		active = 0;
	}
	if (fd >= 0)
		::close(fd);
}

RESULT eDVBSectionReader::setBufferSize(int size)
{
	int res=::ioctl(fd, DMX_SET_BUFFER_SIZE, size);
	if (res < 0)
		eDebug("eDVBSectionReader DMX_SET_BUFFER_SIZE failed(%m)");
	return res;
}

RESULT eDVBSectionReader::start(const eDVBSectionFilterMask &mask)
{
	RESULT res;
	if (fd < 0)
		return -ENODEV;

	notifier->start();
#if HAVE_DVB_API_VERSION < 3
	dmxSctFilterParams sct;
#else
	dmx_sct_filter_params sct;
#endif
	sct.pid     = mask.pid;
	sct.timeout = 0;
#if HAVE_DVB_API_VERSION < 3
	sct.flags   = 0;
#else
	sct.flags   = DMX_IMMEDIATE_START;
#endif
#if !FUZZING
	if (mask.flags & eDVBSectionFilterMask::rfCRC)
	{
		sct.flags |= DMX_CHECK_CRC;
		checkcrc = 1;
	} else
#endif
		checkcrc = 0;
	
	memcpy(sct.filter.filter, mask.data, DMX_FILTER_SIZE);
	memcpy(sct.filter.mask, mask.mask, DMX_FILTER_SIZE);
#if HAVE_DVB_API_VERSION >= 3
	memcpy(sct.filter.mode, mask.mode, DMX_FILTER_SIZE);
	setBufferSize(8192*8);
#endif
	
	res = ::ioctl(fd, DMX_SET_FILTER, &sct);
	if (!res)
	{
#if HAVE_DVB_API_VERSION < 3
		res = ::ioctl(fd, DMX_SET_NEGFILTER_MASK, mask.mode);
		if (!res)
		{
			res = ::ioctl(fd, DMX_START, 0);
			if (!res)
				active = 1;
		}
#else
		active = 1;
#endif
	}
	return res;
}

RESULT eDVBSectionReader::stop()
{
	if (!active)
		return -1;

	active=0;
	::ioctl(fd, DMX_STOP);
	notifier->stop();

	return 0;
}

RESULT eDVBSectionReader::connectRead(const sigc::slot<void(const __u8*)> &r, ePtr<eConnection> &conn)
{
	conn = new eConnection(this, read.connect(r));
	return 0;
}

void eDVBPESReader::data(int)
{
	int total = 0;
	bool overflow = false;
	/* PRF0212E: when this pass came, measured from the previous one (see the learning of the interval below) */
	int64_t now_us = bitrateMonotonicUs();
	int64_t since_us = m_last_read_us ? now_us - m_last_read_us : -1;
	m_last_read_us = now_us;
	while (1)
	{
		__u8 buffer[16384];
		int r;
		r = ::read(m_fd, buffer, 16384);
		if (!r)
			break;
		if(r < 0)
		{
			if (errno == EAGAIN) /* the queue was drained */
				break;
			/* An interrupted/failed drain may leave old data in the driver. The next
			   pass cannot attribute that backlog to its own read interval. */
			m_last_read_us = 0;
			if (errno == EINTR)
				break;
			if (errno == EOVERFLOW)
			{
				/* The lost bytes are gone. Pick up fresh data without waiting another
				   tick, but never spin on a driver that keeps reporting overflow. */
				if (overflow)
					break;
				overflow = true;
				eWarning("[eDVBPESReader] overflow fd=%d pid=0x%04x buffer=%d interval=%d ms elapsed=%lld us",
					m_fd, m_pid, m_buffer_bytes, m_interval_ms, (long long)since_us);
				continue;
			}
			eWarning("ERROR reading PES (fd=%d pid=0x%04x) - %m", m_fd, m_pid);
			break;
		}

		total += r;
		if (m_active)
			m_read(buffer, r);
		else
			eWarning("PES reader not active");
		/* PRF0212D: with a read interval nothing wakes the reader before the next tick, so it reads until the driver
		   has nothing left (EAGAIN), not only until a short read (a driver may give one PES at a time) */
		if (r != 16384 && !(m_interval_ms > 0 && m_interval_timer && m_interval_timer->isActive()))
			break;
	}
	/* PRF0212D: a read interval that lets the buffer fill to half (or over it) is halved, down to
	   HDS_PES_INTERVAL_MIN_MS: a heavier stream than expected, or a driver that kept its small default buffer.
	   PRF0212E (ZGEMMA H8.2H Plus, 03.12.2026): only from a pass that came on time (at most twice the interval after the
	   previous one). A late tick means the main loop itself was stopped (the start of the interface holds it for seconds,
	   and then the driver overflows at every read interval, as it does at every packet): there the interval was halved
	   three times in 10 s and stayed at 40 ms, although the driver keeps the 64 KB (a second filter on the same teletext,
	   read every 250 ms outside the interface: 9.5 KB a read, no overflow in 15 s). */
	bool on_time = since_us >= 0 && since_us <= (int64_t)m_interval_ms * 2000;
	if (m_interval_ms > HDS_PES_INTERVAL_MIN_MS && m_interval_timer && on_time &&
		(overflow || total >= m_buffer_bytes / 2))
	{
		m_interval_ms = m_interval_ms / 2 < HDS_PES_INTERVAL_MIN_MS ? HDS_PES_INTERVAL_MIN_MS : m_interval_ms / 2;
		m_interval_learned = m_interval_ms;     /* kept for the next setReadInterval (a subtitle page off again) */
		eDebug("[eDVBPESReader] %d bytes in one read%s (buffer %d): read interval %d ms", total,
			overflow ? ", overflow" : "", m_buffer_bytes, m_interval_ms);
		if (m_active)
			m_interval_timer->start(m_interval_ms, false);
	}
}

eDVBPESReader::eDVBPESReader(eDVBDemux *demux, eMainloop *context, RESULT &res): m_demux(demux), m_active(0),
	m_context(context), m_interval_ms(0), m_interval_learned(0), m_buffer_bytes(8192), m_last_read_us(0)
{
	char filename[128];
	m_fd = m_demux->openDemux();
	
	if (m_fd >= 0)
	{
		/* Allow for main-loop stalls: 64 KiB holds less than two seconds of dense
		   teletext. Reserve before starting the filter, keeping the old size as a
		   fallback and the DVB default (8 KiB) if both requests fail. */
		if (setBufferSize(256*1024) < 0)
			setBufferSize(64*1024);
		::fcntl(m_fd, F_SETFL, O_NONBLOCK);
		m_notifier = eSocketNotifier::create(context, m_fd, eSocketNotifier::Read, false);
		CONNECT(m_notifier->activated, eDVBPESReader::data);
		res = 0;
	} else
	{
		perror(filename);
		res = errno;
	}
}

RESULT eDVBPESReader::setBufferSize(int size)
{
	int res = ::ioctl(m_fd, DMX_SET_BUFFER_SIZE, size);
	if (res < 0)
		eDebug("eDVBPESReader DMX_SET_BUFFER_SIZE failed(%m)");
	else
		m_buffer_bytes = size;
	return res;
}

DEFINE_REF(eDVBPESReader)

eDVBPESReader::~eDVBPESReader()
{
	/* see eDVBSectionReader::~eDVBSectionReader (VDL1112B): explicit stop before close */
	if (m_fd >= 0 && m_active)
	{
		::ioctl(m_fd, DMX_STOP);
		m_active = 0;
	}
	if (m_fd >= 0)
		::close(m_fd);
}

RESULT eDVBPESReader::start(int pid)
{
	RESULT res;
	if (m_fd < 0)
		return -ENODEV;

	/* pid -1: the service does not have the stream (no teletext; no audio for radiotext). The filter is not requested,
	   the driver would refuse it with EINVAL and the log would receive a warning on every switch. A
	   filter started before on another pid is stopped: its stream no longer exists in the PMT. */
	if (pid < 0 || pid >= 0x1fff)
	{
		if (m_active)
			stop();
		return -EINVAL;
	}

	/* PRF0212D: with a read interval, the timer reads instead of the notifier (see setReadInterval) */
	m_last_read_us = 0;	/* PRF0212E: the first pass of a new filter teaches nothing (no previous pass) */
	if (m_interval_ms > 0 && m_interval_timer)
	{
		m_notifier->stop();
		m_interval_timer->start(m_interval_ms, false);
	}
	else
	{
		if (m_interval_timer)
			m_interval_timer->stop();
		m_notifier->start();
	}

#if HAVE_DVB_API_VERSION < 3
	dmxPesFilterParams flt;
	
	flt.pesType = DMX_PES_OTHER;
#else
	dmx_pes_filter_params flt;
	
	flt.pes_type = DMX_PES_OTHER;
#endif

	flt.pid     = pid;
	flt.input   = DMX_IN_FRONTEND;
	flt.output  = DMX_OUT_TAP;
	
	flt.flags   = DMX_IMMEDIATE_START;

	res = ::ioctl(m_fd, DMX_SET_PES_FILTER, &flt);
	
	if (res)
	{
		eWarning("PES filter: DMX_SET_PES_FILTER - %m");
		/* PRF0212D: no filter, nothing to read: the interval timer would only log read errors */
		if (m_interval_timer)
			m_interval_timer->stop();
	}
	else
	{
		m_pid = pid;
		m_active = 1;
	}
	return res;
}

RESULT eDVBPESReader::stop()
{
	if (!m_active)
		return -1;

	m_active=0;
	::ioctl(m_fd, DMX_STOP);
	m_notifier->stop();
	if (m_interval_timer)
		m_interval_timer->stop();

	return 0;
}

/*
 * HDSatelit (PRF0212D, 02.12.2026; the goal: faster than any other image): the teletext of the channel being watched
 * woke the main loop ~48 times a second (one PES or half of one per wake-up, ZGEMMA H8.2H Plus, ZDFinfo HD), all of it
 * needed only when a teletext subtitle is on screen. The filter buffers data between timer ticks. With every VBI
 * line used, teletext brings ~37 KB/s, so the timer reads ~9 KB at once every 250 ms;
 * the parser gets the same bytes in the same order, only grouped. 0 puts the notifier back: the demux is readable while
 * its buffer holds anything, so what was gathered is read at the next pass of the main loop and a subtitle page asked
 * for now does not wait for the next tick.
 * REV-UNI-R8 (03.12.2026): not read here, from inside the call. setPageAndMagazine comes from enableSubtitles, and the
 * caller in Python (Screens/InfoBarGenerics.py setSubtitlesEnable) sets the new track for the translation and OCR
 * (pistaAleasa) only after that returns; a page read here reached newSubtitlePage -> prefetchText / the translation
 * with the state of the track before. Through the notifier the first page comes after it, as before the grouping.
 */
RESULT eDVBPESReader::setReadInterval(int ms)
{
	if (ms < 0)
		ms = 0;
	if (m_fd < 0 || !m_notifier)
		return -ENODEV;
	if (ms > 0 && m_interval_learned > 0 && m_interval_learned < ms)
		ms = m_interval_learned;
	/* the driver kept its small default buffer (8 KB): 100 ms of the fullest teletext (~37 KB/s) still fit in half of it */
	if (ms > HDS_PES_INTERVAL_PE_TAMPON_MIC_MS && m_buffer_bytes < 64*1024)
		ms = HDS_PES_INTERVAL_PE_TAMPON_MIC_MS;
	if (ms > 0 && !m_interval_timer)
	{
		m_interval_timer = eTimer::create(m_context);
		CONNECT(m_interval_timer->timeout, eDVBPESReader::intervalRead);
	}
	m_interval_ms = ms;
	if (!m_active)
		return 0;
	if (ms > 0)
	{
		m_notifier->stop();
		m_last_read_us = 0; /* a restarted timer has no preceding drain at this cadence */
		m_interval_timer->start(ms, false);
	}
	else
	{
		if (m_interval_timer)
			m_interval_timer->stop();
		m_notifier->start();
	}
	return 0;
}

RESULT eDVBPESReader::connectRead(const sigc::slot<void(const __u8*, int)> &r, ePtr<eConnection> &conn)
{
	conn = new eConnection(this, m_read.connect(r));
	return 0;
}

class eDVBRecordFileThread: public eFilePushThread
{
public:
	eDVBStreamObservation m_stream_observation;
	eDVBRecordFileThread();
	const std::shared_ptr<HdsVorbireTs> speech = std::make_shared<HdsVorbireTs>();
		/* IAT2112A: made when a subtitle parser asks for them (main thread, before the first byte it needs) */
	std::shared_ptr<HdsVorbireTs> subtitles[2];
	std::atomic<bool> subtitles_on{false};
	void setTimingPID(int pid, int type);
		/* SoftCSA: descramble in place before parsing and writing (iDVBTSRecorder::setDescrambler) */
	void setDescrambler(ePtr<iServiceScrambled> descrambler)
	{
		std::lock_guard<std::mutex> lock(m_descrambler_lock);
		if ((iServiceScrambled*)m_descrambler != (iServiceScrambled*)descrambler)
			m_stream_observation.engine(0);
		m_descrambler = descrambler;
	}
	
	void startSaveMetaInformation(const std::string &filename);
	void stopSaveMetaInformation();
	int getLastPTS(pts_t &pts);
#if HAVE_HISILICON
	void setParseStream(bool parse) { m_parse = parse; }
#endif
		/* iDVBTSRecorder::setCountPID (the bitrate of a live service, BR2): slot 0 or 1; set by the main thread */
	void setCountPID(int slot, int pid);
	int getCountPID(int slot) { return m_count_pid[slot].load(std::memory_order_relaxed); }
	uint64_t getCountedBytes(int slot) { return m_count_bytes[slot].load(std::memory_order_relaxed); }
protected:
	int filterRecordData(const unsigned char *data, int len, size_t &current_span_remaining);
private:
		/* the TS payload of up to two PIDs (setCountPID): written by this thread, read by the main thread */
	std::atomic<int> m_count_pid[2];
	std::atomic<uint64_t> m_count_bytes[2];
	void countPIDs(const unsigned char *data, int len);
#if HAVE_HISILICON
	bool m_parse; /* parse the TS (access points, PTS); not for a pipe or a socket target */
#endif
	eMPEGStreamParserTS m_ts_parser;
	eMPEGStreamInformation m_stream_info;
	off_t m_current_offset;
	pts_t m_last_pcr; /* very approximate.. */
	int m_pid;
		/* held while descrambling: replacing the descrambler waits for the thread, so the old one is released (and maybe
		   destroyed) by the main loop, never by this thread */
	std::mutex m_descrambler_lock;
	ePtr<iServiceScrambled> m_descrambler;
};

eDVBRecordFileThread::eDVBRecordFileThread()
	:eFilePushThread(IOPRIO_CLASS_RT, 7), m_ts_parser(m_stream_info)
{
	for (int i = 0; i < 2; ++i)
	{
		m_count_pid[i] = -1;
		m_count_bytes[i] = 0;
	}
	m_current_offset = 0;
#if HAVE_HISILICON
	m_parse = true;
#endif
}

void eDVBRecordFileThread::setTimingPID(int pid, int type)
{
	m_ts_parser.setPid(pid, type);
}

void eDVBRecordFileThread::startSaveMetaInformation(const std::string &filename)
{
	m_stream_info.startSave(filename.c_str());
}

void eDVBRecordFileThread::stopSaveMetaInformation()
{
	m_stream_info.stopSave();
}

int eDVBRecordFileThread::getLastPTS(pts_t &pts)
{
	return m_ts_parser.getLastPTS(pts);
}

void eDVBRecordFileThread::setCountPID(int slot, int pid)
{
	if (slot < 0 || slot > 1)
		return;
	/* stopped first, so no byte of the old PID is added to the new one */
	m_count_pid[slot].store(-1, std::memory_order_relaxed);
	m_count_bytes[slot].store(0, std::memory_order_relaxed);
	if (pid > 0 && pid < 0x1fff)
		m_count_pid[slot].store(pid, std::memory_order_relaxed);
}

/* The payload of the counted PIDs (tsPayloadBytes, lib/dvb/demux.h) in the data of this thread: only read, from the
 * thread that owns the buffer. The data comes in whole packets (the descrambler needs them so); a lost sync is found
 * again on 0x47. The idea of counting in the recorder comes from the GPL-2.0 sources of a public enigma2 (commit
 * 2d5bc2b55524, Huevos, 10.2026: setCountPID / countPIDs), written again here for this recorder. */
void eDVBRecordFileThread::countPIDs(const unsigned char *data, int len)
{
	const int pid0 = m_count_pid[0].load(std::memory_order_relaxed);
	const int pid1 = m_count_pid[1].load(std::memory_order_relaxed);
	if (pid0 < 0 && pid1 < 0)
		return;
	uint64_t bytes0 = 0, bytes1 = 0;
	int i = 0;
	while (i + 188 <= len)
	{
		const unsigned char *p = data + i;
		if (p[0] != 0x47)
		{
			++i;
			continue;
		}
		const int pid = ((p[1] & 0x1f) << 8) | p[2];
		if (pid == pid0)
			bytes0 += tsPayloadBytes(p);
		else if (pid == pid1)
			bytes1 += tsPayloadBytes(p);
		i += 188;
	}
	if (bytes0)
		m_count_bytes[0].fetch_add(bytes0, std::memory_order_relaxed);
	if (bytes1)
		m_count_bytes[1].fetch_add(bytes1, std::memory_order_relaxed);
}

int eDVBRecordFileThread::filterRecordData(const unsigned char *data, int len, size_t &current_span_remaining)
{
	// Before descrambling: includes encrypted input held while waiting for a CW.
	m_stream_observation.input(len);
	eDVBStreamObservationScope observation(m_stream_observation);
	/* SoftCSA: the packets are in our own buffer (eFilePushThread::m_buffer), whole and aligned; descrambled in place, so
	   the parser below sees the clear stream (access points of a recording) */
	if (len > 0)
	{
		std::lock_guard<std::mutex> lock(m_descrambler_lock);
		if (m_descrambler)
			m_descrambler->descramble(const_cast<unsigned char*>(data), len);
	}
	// The passive speech copy sees only payload whose scrambling bits are clear.
	speech->feed(data, len);
	if (subtitles_on.load(std::memory_order_acquire))
		for (const std::shared_ptr<HdsVorbireTs> &copy : subtitles)
			copy->feed(data, len);
	/* the bitrate of a live service (setCountPID): the payload of one or two PIDs, nothing written */
	if (len > 0)
		countPIDs(data, len);
#if HAVE_HISILICON
	if (m_parse)
#else
	/* nor the SoftCSA loop into a dvr (setDvrLoop): the decoder reads it, nobody asks it for access points, and the
	   parser would only cost processor time */
	if (!dvrLoop())
#endif
	m_ts_parser.parseData(m_current_offset, data, len);
	
	m_current_offset += len;
	
	return len;
}

DEFINE_REF(eDVBTSRecorder);

// Only known native recorders are queried; no downcast of a plugin recorder.
static std::mutex s_stream_observers_mutex;
static std::map<iDVBTSRecorder*, eDVBStreamObservation*> s_stream_observers;

bool hdsRecorderStreamHealth(iDVBTSRecorder *recorder, eDVBStreamHealth &health)
{
	health = eDVBStreamHealth();
	std::lock_guard<std::mutex> lock(s_stream_observers_mutex);
	auto found = s_stream_observers.find(recorder);
	return found != s_stream_observers.end() && found->second->snapshot(health);
}

eDVBTSRecorder::eDVBTSRecorder(eDVBDemux *demux): m_demux(demux)
{
	m_running = 0;
	m_target_fd = -1;
	m_source_fd = -1;
	m_buffer_size = 1024*1024; /* HDSatelit 0.7.4: setBufferSize before start keeps another size */
	m_thread = new eDVBRecordFileThread();
	{
		std::lock_guard<std::mutex> lock(s_stream_observers_mutex);
		s_stream_observers[this] = &m_thread->m_stream_observation;
	}
	CONNECT(m_thread->m_event, eDVBTSRecorder::filepushEvent);
#ifndef HAVE_ADD_PID
	m_demux->m_dvr_busy = 1;
#endif
}

eDVBTSRecorder::~eDVBTSRecorder()
{
	{
		std::lock_guard<std::mutex> lock(s_stream_observers_mutex);
		s_stream_observers.erase(this);
	}
	stop();
	delete m_thread;
#ifndef HAVE_ADD_PID
	m_demux->m_dvr_busy = 0;
#endif
}

RESULT eDVBTSRecorder::start()
{
	std::map<int,int>::iterator i(m_pids.begin());

	if (m_running)
		return -1;
	
	if (m_target_fd == -1)
		return -2;

	if (i == m_pids.end())
		return -3;

	char filename[128];
#ifndef HAVE_ADD_PID
#if HAVE_DVB_API_VERSION < 3
	snprintf(filename, 128, "/dev/dvb/card%d/dvr%d", m_demux->adapter, m_demux->demux);
#else
	snprintf(filename, 128, "/dev/dvb/adapter%d/dvr%d", m_demux->adapter, m_demux->demux);
#endif
	m_source_fd = ::open(filename, O_RDONLY);
	
	if (m_source_fd < 0)
	{
		eDebug("FAILED to open dvr (%s) in ts recoder (%m)", filename);
		return -3;
	}
#else
	snprintf(filename, 128, "/dev/dvb/adapter%d/demux%d", m_demux->adapter, m_demux->demux);

#if HAVE_HISILICON
	/* Read without blocking: here a blocking read of the demux returns only when the whole request is filled
	   (64 KB, several seconds of a radio service), and the part read when the recording stops is not written.
	   The recording thread waits for data with poll and writes it as it comes (eFilePushThread). */
	m_source_fd = ::open(filename, O_RDONLY | O_NONBLOCK);
#else
	m_source_fd = ::open(filename, O_RDONLY);
#endif
	
	if (m_source_fd < 0)
	{
		eDebug("FAILED to open demux (%s) in ts recoder (%m)", filename);
		return -3;
	}

	setBufferSize(m_buffer_size);

	dmx_pes_filter_params flt;
#if HAVE_DVB_API_VERSION > 3
	flt.pes_type = DMX_PES_OTHER;
	flt.output  = DMX_OUT_TSDEMUX_TAP;
#else
	flt.pes_type = (dmx_pes_type_t)DMX_TAP_TS;
	flt.output  = DMX_OUT_TAP;
#endif
	flt.pid     = i->first;
	++i;
	flt.input   = DMX_IN_FRONTEND;
	flt.flags   = 0;
	int res = ::ioctl(m_source_fd, DMX_SET_PES_FILTER, &flt);
	if (res)
	{
		eDebug("DMX_SET_PES_FILTER: %m");
		::close(m_source_fd);
		return -3;
	}
	
	::ioctl(m_source_fd, DMX_START);
	
#if HAVE_HISILICON
	/* The first PID of this recording holds the record channel of the demux in the driver now: a guard filter left
	   by the last recording is closed before the other PIDs come (lib/dvb/hdspazademux.h). */
	hdsPazaRecorderStarted(m_demux->adapter, m_demux->demux);
#endif
#endif

#if HAVE_HISILICON
	/* A pipe or a socket target (the local stream server: /proc/self/fd/N of a pipe) gets no .ap/.sc files and
	   nobody asks it for the PTS: the thread does not parse the stream for it, it only moves the data. */
	{
		struct stat st;
		bool stream = fstat(m_target_fd, &st) == 0 && (S_ISFIFO(st.st_mode) || S_ISSOCK(st.st_mode));
		m_thread->setParseStream(!stream);
		/* nor the SoftCSA loop into a dvr (setDvrLoop): the decoder reads it, nobody asks it for access points */
		if (m_thread->dvrLoop())
			m_thread->setParseStream(false);
	}
#endif
	if (m_target_filename != "")
		m_thread->startSaveMetaInformation(m_target_filename);
	
	m_thread->start(m_source_fd, m_target_fd);
	m_running = 1;

	while (i != m_pids.end()) {
		startPID(i->first);
		++i;
	}

	return 0;
}

RESULT eDVBTSRecorder::setBufferSize(int size)
{
	/* HDSatelit 0.7.4: before start (no demux open yet) the size is kept for start(); after it the driver may refuse a
	   change while the filter runs (HiSilicon, 11.11.2026) */
	m_buffer_size = size;
	if (m_source_fd < 0)
		return 0;
	int res = ::ioctl(m_source_fd, DMX_SET_BUFFER_SIZE, size);
	if (res < 0)
		eDebug("eDVBTSRecorder DMX_SET_BUFFER_SIZE failed(%m)");
	return res;
}

RESULT eDVBTSRecorder::addPID(int pid)
{
	if (m_pids.find(pid) != m_pids.end())
		return -1;
	
	m_pids.insert(std::pair<int,int>(pid, -1));
	if (m_running)
		startPID(pid);
	return 0;
}

RESULT eDVBTSRecorder::removePID(int pid)
{
	if (m_pids.find(pid) == m_pids.end())
		return -1;
		
	if (m_running)
		stopPID(pid);
	
	m_pids.erase(pid);
	return 0;
}

RESULT eDVBTSRecorder::setTimingPID(int pid, int type)
{
	m_thread->setTimingPID(pid, type);
	return 0;
}

RESULT eDVBTSRecorder::setTargetFD(int fd)
{
	m_target_fd = fd;
	return 0;
}

RESULT eDVBTSRecorder::setTargetFilename(const char *filename)
{
	m_target_filename = filename;
	return 0;
}

RESULT eDVBTSRecorder::setBoundary(off_t max)
{
	return -1; // not yet implemented
}

RESULT eDVBTSRecorder::stop()
{
#if HAVE_HISILICON
	/* the stop workaround below is not used on HiSilicon, so it needs no state */
#else
	int state=3;
#endif

	for (std::map<int,int>::iterator i(m_pids.begin()); i != m_pids.end(); ++i)
		stopPID(i->first);

	if (!m_running)
		return -1;

#if HAVE_HISILICON
	/* The driver destroys the record channel of the demux, and keeps its 4 MB buffer until the next boot, when the
	   last PID of the last recording leaves. The other PIDs of this recording are out now and its first PID is
	   stopped below: when this is the last recording of the demux, a guard filter takes the channel over first
	   (lib/dvb/hdspazademux.h). */
	hdsPazaRecorderStopping(m_demux->adapter, m_demux->demux);
	/* The thread waits in poll for at most 100 ms and ends by itself: stop it first, then stop and close the
	   demux. Closing first (the workaround below) would let the thread poll or read a descriptor number that
	   another thread may reuse in the meantime. */
	m_thread->stop();
	if (::ioctl(m_source_fd, DMX_STOP) < 0)
		perror("DMX_STOP");
	if (::close(m_source_fd) < 0)
		perror("close");
#else
	if (m_thread->dvrLoop())
	{
		/* SoftCSA loop into a dvr: its thread waits in poll (100 ms at most) and outside the driver
		   (lib/base/filepush.cpp), so it ends by itself; stop it before the demux is closed, which would let it poll or
		   read a descriptor number another thread may reuse meanwhile. The workaround below then only stops and closes
		   the demux (a second DMX_STOP does nothing), and m_thread->stop() returns at once. */
		if (::ioctl(m_source_fd, DMX_STOP) < 0)
			perror("DMX_STOP");
		m_thread->stop();
	}
#if HAVE_DVB_API_VERSION >= 5
	/* workaround for record thread stop */
	if (::ioctl(m_source_fd, DMX_STOP) < 0)
		perror("DMX_STOP");
	else
		state &= ~1;

	if (::close(m_source_fd) < 0)
		perror("close");
	else
		state &= ~2;
#endif

	m_thread->stop();

	if (state & 3)
		::close(m_source_fd);
#endif

	m_running = 0;
	m_source_fd = -1;

	m_thread->stopSaveMetaInformation();
	return 0;
}

RESULT eDVBTSRecorder::getCurrentPCR(pts_t &pcr)
{
	if (!m_running)
		return 0;
	if (!m_thread)
		return 0;
		/* XXX: we need a lock here */

			/* we don't filter PCR data, so just use the last received PTS, which is not accurate, but better than nothing */
	return m_thread->getLastPTS(pcr);
}

RESULT eDVBTSRecorder::connectEvent(const sigc::slot<void(int)> &event, ePtr<eConnection> &conn)
{
	conn = new eConnection(this, m_event.connect(event));
	return 0;
}

RESULT eDVBTSRecorder::startPID(int pid)
{
#ifndef HAVE_ADD_PID
	int fd = m_demux->openDemux();
	if (fd < 0)
	{
		eDebug("FAILED to open demux in ts recoder (%m)");
		return -1;
	}

#if HAVE_DVB_API_VERSION < 3
	dmxPesFilterParams flt;
	
	flt.pesType = DMX_PES_OTHER;
#else
	dmx_pes_filter_params flt;
	
	flt.pes_type = DMX_PES_OTHER;
#endif

	flt.pid     = pid;
	flt.input   = DMX_IN_FRONTEND;
	flt.output  = DMX_OUT_TS_TAP;
	
	flt.flags   = DMX_IMMEDIATE_START;

	int res = ::ioctl(fd, DMX_SET_PES_FILTER, &flt);
	if (res < 0)
	{
		eDebug("set pes filter failed!");
		::close(fd);
		return -1;
	}
	m_pids[pid] = fd;
#else
	while(true) {
#if HAVE_DVB_API_VERSION > 3
		__u16 p = pid;
		if (::ioctl(m_source_fd, DMX_ADD_PID, &p) < 0) {
#else
		if (::ioctl(m_source_fd, DMX_ADD_PID, pid) < 0) {
#endif
			perror("DMX_ADD_PID");
			if (errno == EAGAIN || errno == EINTR) {
				eDebug("retry!");
				continue;
			}
		} else
			m_pids[pid] = 1;
		break;
	}
#endif
	return 0;
}

void eDVBTSRecorder::stopPID(int pid)
{
#ifndef HAVE_ADD_PID
	if (m_pids[pid] != -1)
		::close(m_pids[pid]);
#else
	if (m_pids[pid] != -1)
	{
		while(true) {
#if HAVE_DVB_API_VERSION > 3
			__u16 p = pid;
			if (::ioctl(m_source_fd, DMX_REMOVE_PID, &p) < 0) {
#else
			if (::ioctl(m_source_fd, DMX_REMOVE_PID, pid) < 0) {
#endif
				perror("DMX_REMOVE_PID");
				if (errno == EAGAIN || errno == EINTR) {
					eDebug("retry!");
					continue;
				}
			}
			break;
		}
	}
#endif
	m_pids[pid] = -1;
}

/* SoftCSA: the recorder can descramble and loop into a dvr on this receiver (lib/dvb/cahandler.cpp reads it) */
bool hdsSoftCsaInRecorder = true;

RESULT eDVBTSRecorder::setDescrambler(ePtr<iServiceScrambled> descrambler)
{
	m_thread->setDescrambler(descrambler);
	return 0;
}

RESULT eDVBTSRecorder::setDvrLoop(bool loop)
{
	m_thread->setDvrLoop(loop);
	return 0;
}

RESULT eDVBTSRecorder::setScratchTarget(int64_t keep_free)
{
	m_thread->setScratchTarget(keep_free);
	return 0;
}

RESULT eDVBTSRecorder::setCountPID(int slot, int pid)
{
	if (!m_thread || slot < 0 || slot > 1)
		return -1;
	m_thread->setCountPID(slot, pid);
	return 0;
}

int eDVBTSRecorder::getCountPID(int slot)
{
	if (!m_thread || slot < 0 || slot > 1)
		return -1;
	return m_thread->getCountPID(slot);
}

uint64_t eDVBTSRecorder::getCountedBytes(int slot)
{
	if (!m_thread || slot < 0 || slot > 1)
		return 0;
	return m_thread->getCountedBytes(slot);
}

void eDVBTSRecorder::filepushEvent(int event)
{
	switch (event)
	{
	case eFilePushThread::evtWriteError:
		m_event(eventWriteError);
		break;
	case eFilePushThread::evtDvrRefused:
		m_event(eventDvrRefused);
		break;
	case eFilePushThread::evtDvrAccepted:
		m_event(eventDvrAccepted);
		break;
	case eFilePushThread::evtTargetFull:
		m_event(eventTargetFull);
		break;
	}
}

std::shared_ptr<HdsVorbireTs> eDVBTSRecorder::subtitleCopy(int slot)
{
	if (slot < 0 || slot > 1)
		return {};
	if (!m_thread->subtitles_on.load())
	{
		m_thread->subtitles[0] = std::make_shared<HdsVorbireTs>();
		m_thread->subtitles[1] = std::make_shared<HdsVorbireTs>();
		m_thread->subtitles_on.store(true, std::memory_order_release);
	}
	return m_thread->subtitles[slot];
}

std::shared_ptr<HdsVorbireTs> eDVBTSRecorder::speechAudio()
{
	return m_thread->speech;
}
