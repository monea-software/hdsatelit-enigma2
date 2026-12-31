/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <vector>
#include <atomic>
#include <lib/base/ebase.h>
#include <lib/dvb/dvbapi_compat.h>
#include <lib/base/eerror.h>
#include <lib/dvb/decoder.h>
#include <lib/dvb/hdsjurnaldecodor.h>
#include <lib/dvb/hdsvideoevent.h>
#if HAVE_HDS_PCDEC
#include <lib/dvb/hdspcsession.h>
#endif
#if HAVE_HISILICON
#include <string>
#include <lib/dvb/hdspazavideo.h>
#endif
#if HAVE_HISILICON_LIBREADER
#include <lib/dvb/hdspazaphi.h>
#endif
#if HAVE_DVB_API_VERSION < 3 
#define audioStatus audio_status
#define videoStatus video_status
#define pesType pes_type
#define playState play_state
#define audioStreamSource_t audio_stream_source_t
#define videoStreamSource_t video_stream_source_t
#define streamSource stream_source
#define dmxPesFilterParams dmx_pes_filter_params
#define DMX_PES_VIDEO0 DMX_PES_VIDEO
#define DMX_PES_AUDIO0 DMX_PES_AUDIO
#define DMX_PES_PCR0 DMX_PES_PCR
#define DMX_PES_TELETEXT0 DMX_PES_TELETEXT
#define DMX_PES_VIDEO1 DMX_PES_VIDEO
#define DMX_PES_AUDIO1 DMX_PES_AUDIO
#define DMX_PES_PCR1 DMX_PES_PCR
#define DMX_PES_TELETEXT1 DMX_PES_TELETEXT
#include <ost/dmx.h>
#include <ost/video.h>
#include <ost/audio.h>
#else
#include <linux/dvb/audio.h>
#include <linux/dvb/video.h>
#include <linux/dvb/dmx.h>
#endif

#include <unistd.h>
#include <fcntl.h>
#include <sys/ioctl.h>
#include <sys/types.h>
#include <sys/stat.h>
#include <errno.h>
#ifdef HAVE_HDS_DREAM_CADRU
#include <lib/dvb/hdsdreamcadru.h>
#include <lib/base/eenv.h>
#include <fstream>
#include <chrono>
#include <thread>
#include <poll.h>

static void hdsInchideCadrul(int fd)
{
	static const std::vector<unsigned char> pachet = [] {
		std::ifstream f(eEnv::resolve("${datadir}/enigma2/black.mvi"), std::ios::binary | std::ios::ate);
		if (!f || f.tellg() < 8 || f.tellg() > 131072)
			return std::vector<unsigned char>();
		std::vector<unsigned char> cadru(static_cast<size_t>(f.tellg()));
		f.seekg(0);
		if (!f.read(reinterpret_cast<char *>(cadru.data()), cadru.size()))
			return std::vector<unsigned char>();
		return hdsdreamcadru::pachet(cadru);
	}();
	int flags = fcntl(fd, F_GETFL);
	if (flags < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0)
	{
		eWarning("[HdsVideo] retained_frame flags failed (%m)");
		return;
	}
	struct Operatii {
		int fd;
		bool comanda(unsigned long cod, int argument) { return ::ioctl(fd, cod, argument) == 0; }
		bool scrie(const std::vector<unsigned char> &date) {
			size_t poz = 0;
			auto limita = std::chrono::steady_clock::now() + std::chrono::milliseconds(250);
			while (poz < date.size() && std::chrono::steady_clock::now() < limita) {
				ssize_t n = ::write(fd, date.data() + poz, date.size() - poz);
				if (n > 0) poz += n;
				else if (n < 0 && errno == EINTR) continue;
				else if (n < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
					pollfd gata = {fd, POLLOUT, 0};
					::poll(&gata, 1, 10);
				} else return false;
			}
			return poz == date.size();
		}
		void asteapta() { std::this_thread::sleep_for(std::chrono::milliseconds(150)); }
	} op = {fd};
	bool bun = hdsdreamcadru::inlocuieste(pachet, op);
	if (fcntl(fd, F_SETFL, flags) < 0)
		eWarning("[HdsVideo] retained_frame restore_flags failed (%m)");
	if (!bun)
		eWarning("[HdsVideo] retained_frame replacement failed");
}
#endif
#ifdef HAVE_DREAMBOX_MESON

/* Dreambox One and Two (configure.ac: HAVE_DREAMBOX_MESON; numbers and arithmetic in lib/dvb/hdsdreammeson.h). Everything
   here is an attempt: a command refused by the kernel is written to the decoder log (hdsjdecodor, with step)
   and the channel continues, like on other receivers. */
#include <lib/dvb/hdsdreammeson.h>
#include <lib/dvb/volume.h>
#include <string.h>
#ifdef HAVE_HDS_AMLOGIC
#include <lib/dvb/hdsamlogicframe.h>
#include <lib/dvb/hdsamlogicvideo.h>
#endif

static void hdsMesonPauza(int dev, bool pauza)
{
	if (dev != 0)
		return;
	int fd = ::open(hdsdreammeson::DISPOZITIV_AMVIDEO, O_RDWR | O_CLOEXEC);
	if (fd < 0)
		hdsjdecodor::eroare("video", dev, "amvideo deschiderea", errno);
	else
	{
		if (::ioctl(fd, HDS_AMSTREAM_IOC_VPAUSE, pauza ? 1UL : 0UL) < 0)
			hdsjdecodor::eroare("video", dev, "AMSTREAM_IOC_VPAUSE", errno);
		::close(fd);
	}
}

static bool hdsMesonScrie(const char *cale, const char *valoare)
{
	int fd = ::open(cale, O_WRONLY | O_CLOEXEC);
	if (fd < 0)
		return false;
	size_t n = strlen(valoare);
	bool bun = ::write(fd, valoare, n) == (ssize_t)n;
	int err = errno;
	::close(fd);
	errno = err;
	return bun;
}

/* a decimal number from a small driver file (sysfs, /proc/stb/vmpeg); -1 when missing */
static int hdsMesonCiteste(const char *cale)
{
	char text[32];
	int fd = ::open(cale, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return -1;
	ssize_t n = ::read(fd, text, sizeof(text) - 1);
	::close(fd);
	if (n <= 0)
		return -1;
	text[n] = 0;
	return hdsdreammeson::numarZecimal(text);
}
#ifdef HAVE_HDS_AMLOGIC
/* a hexadecimal number (or with 0x) from /proc/stb/vmpeg of GT Media boards; -1 when missing */
static int hdsAmlogicHex(const char *cale)
{
	char text[32];
	int fd = ::open(cale, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return -1;
	ssize_t n = ::read(fd, text, sizeof(text) - 1);
	::close(fd);
	if (n <= 0)
		return -1;
	text[n] = 0;
	char *capat = 0;
	long v = strtol(text, &capat, 16);
	return (capat == text || v <= 0 || v > 16384) ? -1 : (int)v;
}
#endif

/* kernel tsync clock on the channel PCR, before starting decoders (dreamaudiod matches audio to it):
   stopping the old clock, pcrmaster mode, image offset relative to PCR and service PIDs */
static void hdsMesonSincron(hdsdreammeson::Sincron ce, int vpid, int apid, int pcrpid, int demux)
{
	using namespace hdsdreammeson;
	if (ce == SINCRON_NIMIC)
		return;
	int fd = ::open(DISPOZITIV_TSYNC, O_RDWR | O_CLOEXEC);
	if (fd < 0)
		hdsjdecodor::eroare("video", 0, "tsync deschiderea", errno);
	else if (::ioctl(fd, HDS_TSYNC_IOC_STOP_TSYNC_PCR) < 0 && errno != EBUSY)
		hdsjdecodor::eroare("video", 0, "TSYNC_IOC_STOP_TSYNC_PCR", errno);
	if (ce == SINCRON_PORNESTE)
	{
		if (!hdsMesonScrie(FISIER_TSYNC_MOD, TSYNC_MOD_PCR))
			hdsjdecodor::eroare("video", 0, "tsync mode pcrmaster", errno);
		if (!hdsMesonScrie(FISIER_TSYNC_PORNIT, TSYNC_PORNIT))
			hdsjdecodor::eroare("video", 0, "tsync enable", errno);
#ifndef HAVE_HDS_AMLOGIC
		/* GT Media: /proc/stb/pcr_offset is only for the Dreambox kernel; the GTX kernel does not have it */
		if (!hdsMesonScrie(FISIER_PCR_DECALAJ, PCR_DECALAJ))
			hdsjdecodor::eroare("video", 0, "pcr_offset", errno);
		if (!hdsMesonScrie(FISIER_PCR_DECALAJ_AUTO, PCR_DECALAJ_AUTO))
			hdsjdecodor::eroare("video", 0, "auto_pcr_offset", errno);
#endif
		if (fd >= 0 && demux >= 0)
		{
			InfoDemux info = { demux, 0, pidSauNimic(vpid), pidSauNimic(apid), pidSauNimic(pcrpid) };
			if (::ioctl(fd, HDS_TSYNC_IOC_SET_DEMUX_INFO, &info) < 0)
				hdsjdecodor::eroare("video", 0, "TSYNC_IOC_SET_DEMUX_INFO", errno);
		}
		eDebug("[eTSMPEGDecoder] tsync pcrmaster: demux %d video %04x audio %04x pcr %04x", demux, pidSauNimic(vpid),
			pidSauNimic(apid), pidSauNimic(pcrpid));
	}
	else
		eDebug("[eTSMPEGDecoder] tsync oprit");
	if (fd >= 0)
		::close(fd);
}
#endif

	/* these are quite new... */
#ifndef AUDIO_GET_PTS
#define AUDIO_GET_PTS              _IOR('o', 19, __u64)
#define VIDEO_GET_PTS              _IOR('o', 57, __u64)
#endif

DEFINE_REF(eDVBAudio);

eDVBAudio::eDVBAudio(eDVBDemux *demux, int dev)
	:m_demux(demux), m_dev(dev)
{
	char filename[128];
#if HAVE_DVB_API_VERSION < 3
	sprintf(filename, "/dev/dvb/card%d/audio%d", demux->adapter, dev);
#else
	sprintf(filename, "/dev/dvb/adapter%d/audio%d", demux->adapter, dev);
#endif
#ifdef HAVE_DREAMBOX_MESON
	/* Dreambox One/Two: the SoC has no audio decoder; dreamaudio<N> takes the DVB audio API and dreamaudiod decodes
	   for it. audio<N> only when the kernel has no dreamaudio device (an older kernel than the one of the BSP). */
	char dreamaudio[128];
	hdsdreammeson::caleSunet(dreamaudio, sizeof(dreamaudio), demux->adapter, dev);
	m_fd = ::open(dreamaudio, O_RDWR | O_CLOEXEC);
	if (m_fd >= 0)
		strcpy(filename, dreamaudio);
	else
	{
		hdsjdecodor::eroare("audio", dev, "dreamaudio deschiderea", errno);
		m_fd = ::open(filename, O_RDWR);
	}
#else
	m_fd = ::open(filename, O_RDWR);
#endif
	if (m_fd < 0)
	{
		hdsjdecodor::eroare("audio", dev, "deschiderea", errno);
		eWarning("%s: %m", filename);
	}
#if HAVE_HISILICON_LIBREADER
	/* boards with libreader: the decoder takes its data from the demux, as the images made for these boards set it
	   when a decoder is opened (a player that ended without its last commands may have left source MEMORY) */
	else if (::ioctl(m_fd, AUDIO_SELECT_SOURCE, AUDIO_SOURCE_DEMUX) < 0)
	{
		hdsjdecodor::eroare("audio", dev, "AUDIO_SELECT_SOURCE DEMUX", errno);
		eDebug("AUDIO_SELECT_SOURCE DEMUX failed (%m)");
	}
	else
		hdsjdecodor::sursaDemux("audio", dev);
#elif HAVE_DVB_API_VERSION > 2
	/* Try DEMUX before the first STOP; unsupported drivers keep the old command sequence. */
	else if (::ioctl(m_fd, AUDIO_SELECT_SOURCE, AUDIO_SOURCE_DEMUX) < 0)
	{
		const int err = errno;
		static std::atomic_flag anuntat = ATOMIC_FLAG_INIT;
		if (!anuntat.test_and_set(std::memory_order_relaxed))
			hdsjdecodor::eroare("audio", dev, "AUDIO_SELECT_SOURCE DEMUX", err);
	}
	else
		hdsjdecodor::sursaDemux("audio", dev);
#endif
#if HAVE_DVB_API_VERSION < 3
	sprintf(filename, "/dev/dvb/card%d/demux%d", demux->adapter, demux->demux);
#else
	sprintf(filename, "/dev/dvb/adapter%d/demux%d", demux->adapter, demux->demux);
#endif
	m_fd_demux = ::open(filename, O_RDWR);
	if (m_fd_demux < 0)
		eWarning("%s: %m", filename);
}

#if HAVE_DVB_API_VERSION < 3
int eDVBAudio::setPid(int pid, int type)
{
	if ((m_fd < 0) || (m_fd_demux < 0))
		return -1;

	int bypass = 0;

	switch (type)
	{
	case aMPEG:
		bypass = 1;
		break;
	case aAC3:
		bypass = 0;
		break;
		/*
	case aDTS:
		bypass = 2;
		break;
		*/
	}

	if (::ioctl(m_fd, AUDIO_SET_BYPASS_MODE, bypass) < 0)
		eDebug("failed (%m)");

	dmx_pes_filter_params pes;
	memset(&pes, 0, sizeof(pes));

	pes.pid      = pid;
	pes.input    = DMX_IN_FRONTEND;
	pes.output   = DMX_OUT_DECODER;
	pes.pes_type = m_dev ? DMX_PES_AUDIO1 : DMX_PES_AUDIO0; /* FIXME */
#if defined(__sh__)
	pes.flags    = DMX_IMMEDIATE_START;
#else
	pes.flags    = 0;
#endif
	eDebugNoNewLine("DMX_SET_PES_FILTER(0x%02x) - audio - ", pid);
	if (::ioctl(m_fd_demux, DMX_SET_PES_FILTER, &pes) < 0)
	{
		hdsjdecodor::eroare("audio", m_dev, "DMX_SET_PES_FILTER", errno);
		eDebug("failed (%m)");
		return -errno;
	}
	eDebug("ok");

	return 0;
}

int eDVBAudio::startPid()
{
#if !defined(__sh__)
	eDebugNoNewLine("DEMUX_START - audio - ");
	if (::ioctl(m_fd_demux, DMX_START) < 0)
	{
		eDebug("failed (%m)");
		return -errno;
	}
	eDebug("ok");
#endif
	return 0;
}

int eDVBAudio::start()
{
	eDebugNoNewLine("AUDIO_PLAY - ");
	if (::ioctl(m_fd, AUDIO_PLAY) < 0)
	{
		eDebug("failed (%m)");
		return -errno;
	}
	eDebug("ok");
	return 0;
}

int eDVBAudio::stopPid()
{
	eDebugNoNewLine("DEMUX_STOP - audio - ");
	if (::ioctl(m_fd_demux, DMX_STOP) < 0)
	{
		eDebug("failed (%m)");
		return -errno;
	}
	eDebug("ok");
	return 0;
}

#endif

#if HAVE_DVB_API_VERSION < 3 || HAVE_HISILICON
int eDVBAudio::setAVSync(int val)
{
	eDebugNoNewLine("AUDIO_SET_AV_SYNC - ");
	if (::ioctl(m_fd, AUDIO_SET_AV_SYNC, val) < 0)
	{
		eDebug("failed (%m)");
		return -errno;
	}
	eDebug("ok");
	return 0;
}
#endif

#if HAVE_DVB_API_VERSION >= 3
int eDVBAudio::startPid(int pid, int type)
{
	if ((m_fd < 0) || (m_fd_demux < 0))
	{
		m_hds_start_failed = true;
		return -1;
	}
	m_hds_start_failed = true;

	// We stop the decoder and demuxer before changing the bypass mode
	::ioctl(m_fd, AUDIO_STOP);
	::ioctl(m_fd_demux, DMX_STOP);

	int bypass = 0;

	switch (type)
	{
	case aMPEG:
		bypass = 1;
		break;
	case aAC3:
		bypass = 0;
		break;
	case aDTS:
		bypass = 2;
		break;
	case aAAC:
		bypass = 8;
		break;
	case aAACHE:
		bypass = 9;
		break;
	case aLPCM:
		bypass = 6;
		break;
	case aDTSHD:
		bypass = 0x10;
		break;
	case aDDP:
#ifdef HAVE_DREAMBOX_AV
		bypass = 7; // E-AC-3 for the Dream audio driver (configure.ac: HAVE_DREAMBOX_AV)
#else
		bypass = 0x22; // E-AC-3; value expected by the driver on non-Dreambox devices (u57 included), same in dvbmediasink
#endif
		break;
	}

	eDebugNoNewLine("AUDIO_SET_BYPASS(%d) - ", bypass);
	if (::ioctl(m_fd, AUDIO_SET_BYPASS_MODE, bypass) < 0)
	{
		hdsjdecodor::eroare("audio", m_dev, "AUDIO_SET_BYPASS_MODE", errno, hdsjdecodor::numeAudio(type));
		eDebug("failed (%m)");
	}
	else
		eDebug("ok");

	dmx_pes_filter_params pes;
	memset(&pes, 0, sizeof(pes));

	pes.pid      = pid;
	pes.input    = DMX_IN_FRONTEND;
	pes.output   = DMX_OUT_DECODER;
	pes.pes_type = m_dev ? DMX_PES_AUDIO1 : DMX_PES_AUDIO0; /* FIXME */
#if defined(__sh__)
	pes.flags    = DMX_IMMEDIATE_START;
#else
	pes.flags    = 0;
#endif
	eDebugNoNewLine("DMX_SET_PES_FILTER(0x%02x) - audio - ", pid);
	if (::ioctl(m_fd_demux, DMX_SET_PES_FILTER, &pes) < 0)
	{
		const int err = errno;
		hdsjdecodor::eroare("audio", m_dev, "DMX_SET_PES_FILTER", err);
		errno = err;
		eDebug("failed (%m)");
		return -err;
	}
	eDebug("ok");
#if !defined(__sh__)
	eDebugNoNewLine("DEMUX_START - audio - ");
	if (::ioctl(m_fd_demux, DMX_START) < 0)
	{
		const int err = errno;
		hdsjdecodor::eroare("audio", m_dev, "DMX_START", err);
		errno = err;
		eDebug("failed (%m)");
		::ioctl(m_fd_demux, DMX_STOP);
		return -err;
	}
	eDebug("ok");
#endif

#if !defined(__sh__)
	freeze();
#endif

	eDebugNoNewLine("AUDIO_PLAY - ");
	if (::ioctl(m_fd, AUDIO_PLAY) < 0)
	{
		const int err = errno;
		hdsjdecodor::eroare("audio", m_dev, "AUDIO_PLAY", err);
		errno = err;
		eDebug("failed (%m)");
		::ioctl(m_fd_demux, DMX_STOP);
		return -err;
	}
	else
		eDebug("ok");
	m_hds_start_failed = false;
#ifdef HAVE_DREAMBOX_MESON
	/* the volume that did not reach ALSA "Master" yet (lib/dvb/volume.cpp) */
	eDVBVolumecontrol::getInstance()->reaplicaAlsa();
#endif
	return 0;

}
#endif

void eDVBAudio::stop()
{
	eDebugNoNewLine("AUDIO_STOP - ");
	if (::ioctl(m_fd, AUDIO_STOP) < 0)
		eDebug("failed (%m)");
	else
		eDebug("ok");
#if HAVE_DVB_API_VERSION > 2
	eDebugNoNewLine("DEMUX_STOP - audio - ");
	if (::ioctl(m_fd_demux, DMX_STOP) < 0)
		eDebug("failed (%m)");
	else
		eDebug("ok");
#endif
}

void eDVBAudio::flush()
{
	eDebugNoNewLine("AUDIO_CLEAR_BUFFER - ");
	if (::ioctl(m_fd, AUDIO_CLEAR_BUFFER) < 0)
		eDebug("failed (%m)");
	else
		eDebug("ok");
}

void eDVBAudio::freeze()
{
	eDebugNoNewLine("AUDIO_PAUSE - ");
	if (::ioctl(m_fd, AUDIO_PAUSE) < 0)
		eDebug("failed (%m)");
	else
		eDebug("ok");
}

void eDVBAudio::unfreeze()
{
	eDebugNoNewLine("AUDIO_CONTINUE - ");
	if (::ioctl(m_fd, AUDIO_CONTINUE) < 0)
		eDebug("failed (%m)");
	else
		eDebug("ok");
}

void eDVBAudio::setChannel(int channel)
{
	int val = AUDIO_STEREO;
	switch (channel)
	{
	case aMonoLeft: val = AUDIO_MONO_LEFT; break;
	case aMonoRight: val = AUDIO_MONO_RIGHT; break;
	default: break;
	}
	eDebugNoNewLine("AUDIO_CHANNEL_SELECT(%d) - ", val);
	if (::ioctl(m_fd, AUDIO_CHANNEL_SELECT, val) < 0)
		eDebug("failed (%m)");
	else
		eDebug("ok");
}

#if HAVE_HISILICON
// The shared player may latch a silent output when AUDIO_PLAY precedes CI+
// startup. Reapply the live mode without toggling it or saving a preference.
bool eDVBAudio::reapplyCiAc3()
{
	const char *path = "/proc/stb/audio/ac3";
	int fd = ::open(path, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return false;
	char mode[32];
	auto size = ::read(fd, mode, sizeof(mode));
	::close(fd);
	if (size <= 0 || static_cast<size_t>(size) == sizeof(mode))
		return false;
	while (size && (mode[size - 1] == '\r' || mode[size - 1] == '\n'))
		--size;
	const std::string value(mode, size);
	if (value != "passthrough" && value != "downmix")
		return false;
	fd = ::open(path, O_WRONLY | O_CLOEXEC);
	if (fd < 0)
		return false;
	const bool ok = ::write(fd, mode, size) == size;
	::close(fd);
	return ok;
}
#endif

int eDVBAudio::getPTS(pts_t &now)
{
	int result = 0;
	if (::ioctl(m_fd, AUDIO_GET_PTS, &now) < 0)
	{
#if HAVE_HISILICON
		// CI startup distinguishes a missing timestamp from an unsupported ioctl.
		result = -errno;
#endif
		/* the log line: eTSMPEGDecoder::hdsCeas */
	}
	return result;
}

eDVBAudio::~eDVBAudio()
{
	if (!m_hds_start_failed)
		unfreeze();
	if (m_fd >= 0)
		::close(m_fd);
	if (m_fd_demux >= 0)
		::close(m_fd_demux);
}

DEFINE_REF(eDVBVideo);

#if HAVE_HISILICON
/* The driver keeps one selected video source for all decoders. While a still picture is open (source 0xff), the video
   commands of every decoder go to the picture players. So at most one picture is open at a time, it is closed before
   any decoder starts real video, and no picture is shown while another decoder has video. */
static eTSMPEGDecoder *hisiPictureOwner = NULL; /* decoder whose still picture holds video0, or NULL */
static int hisiVideoCount = 0; /* live eDVBVideo objects, on all decoders */
static std::string hisiPictureFile; /* file of the open picture, kept while hisiPictureOwner is set */

#endif
#if HAVE_HISILICON_LIBREADER
// ==== HDS_ASPECT_DVB_INCEPUT ====
/* The aspect of a DVB picture that changes only its aspect (an SD channel at 720x576 going from 16:9 to 4:3 for the
   adverts and back): the driver of these boards sends no new VIDEO_EVENT_SIZE_CHANGED, so m_aspect, and with it sAspect
   and the 16:9 / 4:3 sign of the bar, stayed on the first event. /proc/stb/vmpeg/N/aspect follows the picture, as
   measured on the Octagon SF8008 on DVB (MPEG-2 and H.264 with a SAR, 16:9 -> 4:3 -> 16:9): it writes the ETSI code
   itself, 2 for 4:3 and 3 for 16:9, while xres and yres stay the same. So, after the first size event of the decoder,
   the file is read once every INTERVAL_MS and a change between 2 and 3, read the same twice in a row (a value read
   while the driver is still changing it is not told), is told as a size event with the size already known; anything
   else is left alone (the event of the driver stays the source of the size). Only plain arithmetic here, so the tests
   can read it alone. */
namespace hdsaspectdvb
{
enum { INTERVAL_MS = 1000 };
/* the new aspect to tell, or -1: only a change between the two ETSI codes this driver writes, seen on two reads in a
   row (pending keeps the first of them, -1 when there is none) */
inline int changed(int held, int proc, int &pending)
{
	if (!(held == 2 || held == 3) || !(proc == 2 || proc == 3) || proc == held)
	{
		pending = -1;
		return -1;
	}
	if (pending != proc)
	{
		pending = proc;
		return -1;
	}
	pending = -1;
	return proc;
}
}
// ==== HDS_ASPECT_DVB_SFARSIT ====
#endif
eDVBVideo::eDVBVideo(eDVBDemux *demux, int dev)
	: m_demux(demux), m_dev(dev),
	m_width(-1), m_height(-1), m_framerate(-1), m_aspect(-1), m_progressive(-1), m_gamma(-1)
{
#ifdef HAVE_HDS_AMLOGIC
	/* GT Media: the picture of decoder 0 goes through the Amlogic frame device (hdsamlogicvideo.cpp); video0 stays open
	   for the still pictures (VIDEO_SET_FRAME) and the players of files */
	m_hds_amlogic = (demux && dev == 0) ? new eHdsAmlogicVideo(demux->adapter, demux->demux) : 0;
#endif
#if HAVE_HISILICON
	hisiVideoCount++;
#endif
	char filename[128];
#if HAVE_DVB_API_VERSION < 3
	sprintf(filename, "/dev/dvb/card%d/video%d", demux->adapter, dev);
	m_fd_video = ::open("/dev/video", O_RDWR);
	if (m_fd_video < 0)
		eWarning("/dev/video: %m");
#else
	sprintf(filename, "/dev/dvb/adapter%d/video%d", demux->adapter, dev);
#endif
	m_fd = ::open(filename, O_RDWR);
	if (m_fd < 0)
	{
		hdsjdecodor::eroare("video", dev, "deschiderea", errno);
		eWarning("%s: %m", filename);
	}
	else
	{
		m_sn = eSocketNotifier::create(eApp, m_fd, eSocketNotifier::Priority);
		CONNECT(m_sn->activated, eDVBVideo::video_event);
#if HAVE_HISILICON_LIBREADER
		/* boards with libreader: showiframe there is a plain program that selects source MEMORY on video0, writes the
		   backdrop and exits without selecting the demux again. The images made for these boards select the demux
		   source when a decoder is opened; without it live video stays black on video0 (sound, the PiP decoder and
		   the media player, which sets the source itself, work). setState closes an open still picture first. */
		if (::ioctl(m_fd, VIDEO_SELECT_SOURCE, VIDEO_SOURCE_DEMUX) < 0)
		{
			hdsjdecodor::eroare("video", dev, "VIDEO_SELECT_SOURCE DEMUX", errno);
			eDebug("VIDEO_SELECT_SOURCE DEMUX failed (%m)");
		}
		else
			hdsjdecodor::sursaDemux("video", dev);
		/* the aspect followed from /proc (hdsaspectdvb): started by the first size event of this decoder (video_event),
		   stopped in stop() */
		m_hds_aspect_pending = -1;
		m_hds_aspect_timer = eTimer::create(eApp);
		CONNECT(m_hds_aspect_timer->timeout, eDVBVideo::hdsFollowAspect);
#elif defined(HAVE_DREAMBOX_MESON)
		/* Dreambox One/Two: no VIDEO_SELECT_SOURCE when a decoder is opened (the meson64 decoder takes the demux by
		   the PES filter; a player selects memory input itself). The size, rate and scan of the picture come from
		   sysfs and /proc/stb/vmpeg after the start (hdsMesonMarime), the driver sends no reliable events. */
		m_hds_meson_citiri = 0;
		m_hds_meson_marime_trimisa = false;
		m_hds_meson_timer = eTimer::create(eApp);
		CONNECT(m_hds_meson_timer->timeout, eDVBVideo::hdsMesonMarime);
#elif HAVE_DVB_API_VERSION > 2
		/* The other boards too (as the sound decoder above, and as OE-Alliance does at every open): a player that writes
		   to video0 itself (internet streams, films, plugins with their own player) selects source MEMORY and may end
		   without selecting the demux again; then every channel from the tuner stayed black until the interface was
		   restarted (Vu+ Duo 4K Lite: vmpeg/0/stream_source 1 while the audio decoders were back on 0). A refusal of the
		   driver is told once and nothing else changes. */
		if (::ioctl(m_fd, VIDEO_SELECT_SOURCE, VIDEO_SOURCE_DEMUX) < 0)
		{
			const int err = errno;
			static std::atomic_flag anuntat = ATOMIC_FLAG_INIT;
			if (!anuntat.test_and_set(std::memory_order_relaxed))
				hdsjdecodor::eroare("video", dev, "VIDEO_SELECT_SOURCE DEMUX", err);
		}
		else
			hdsjdecodor::sursaDemux("video", dev);
#endif
	}
	eDebug("Video Device: %s", filename);
#if HAVE_DVB_API_VERSION < 3
	sprintf(filename, "/dev/dvb/card%d/demux%d", demux->adapter, demux->demux);
#else
	sprintf(filename, "/dev/dvb/adapter%d/demux%d", demux->adapter, demux->demux);
#endif
	m_fd_demux = ::open(filename, O_RDWR);
	if (m_fd_demux < 0)
		eWarning("%s: %m", filename);
	eDebug("demux device: %s", filename);
}

// not finally values i think.. !!
#define VIDEO_STREAMTYPE_MPEG2 0
#define VIDEO_STREAMTYPE_MPEG4_H264 1
#define VIDEO_STREAMTYPE_VC1 3
#define VIDEO_STREAMTYPE_MPEG4_Part2 4
#define VIDEO_STREAMTYPE_VC1_SM 5
#define VIDEO_STREAMTYPE_MPEG1 6
/* H.265: 22 for the Dream video driver (configure.ac: HAVE_DREAMBOX_AV on DM7080, DM820, DM900, DM920, DM520),
   7 on every other receiver (STREAMTYPE_MPEG4_H265 of gstreamer1.0-plugin-dvbmediasink built for u57, without
   --with-dreambox). With 7 a DM900 played the sound of an H.265 channel (HotBird 4K1, 2160p) and showed no picture:
   no video event, no frame. Only the number given to the driver changes; the type H265_HEVC (decoder.h) stays 7 */
#ifdef HAVE_DREAMBOX_AV
#define VIDEO_STREAMTYPE_H265_HEVC 22
#else
#define VIDEO_STREAMTYPE_H265_HEVC 7
#endif
/* AVS / AVS+ (stream_type 0x42): 16 leads in showiframe (e2VideoType2Hisi) to the HiSilicon decoder AVS type */
#define VIDEO_STREAMTYPE_CAVS 16

#if HAVE_DVB_API_VERSION < 3
int eDVBVideo::setPid(int pid)
{
	if ((m_fd < 0) || (m_fd_demux < 0))
		return -1;
	dmx_pes_filter_params pes;
	memset(&pes, 0, sizeof(pes));

	pes.pid      = pid;
	pes.input    = DMX_IN_FRONTEND;
	pes.output   = DMX_OUT_DECODER;
	pes.pes_type = m_dev ? DMX_PES_VIDEO1 : DMX_PES_VIDEO0;
#if HAVE_DVB_API_VERSION >= 3
	if (m_dev == 2)
		pes.pes_type = DMX_PES_VIDEO2;
	else if (m_dev == 3)
		pes.pes_type = DMX_PES_VIDEO3;
#endif
#if defined(__sh__)
	pes.flags    = DMX_IMMEDIATE_START;
#else
	pes.flags    = 0;
#endif
	eDebugNoNewLine("DMX_SET_PES_FILTER(0x%02x) - video - ", pid);
	if (::ioctl(m_fd_demux, DMX_SET_PES_FILTER, &pes) < 0)
	{
		hdsjdecodor::eroare("video", m_dev, "DMX_SET_PES_FILTER", errno);
		eDebug("failed (%m)");
		return -errno;
	}
	eDebug("ok");
	return 0;
}

int eDVBVideo::startPid()
{
#if !defined(__sh__)
	eDebugNoNewLine("DEMUX_START - video - ");
	if (::ioctl(m_fd_demux, DMX_START) < 0)
	{
		eDebug("failed (%m)");
		return -errno;
	}
	eDebug("ok");
#endif
	return 0;
}

int eDVBVideo::start()
{
	eDebugNoNewLine("VIDEO_PLAY - ");
	if (::ioctl(m_fd, VIDEO_PLAY) < 0)
	{
		eDebug("failed (%m)");
		return -errno;
	}
	eDebug("ok");
	return 0;
}

int eDVBVideo::stopPid()
{
	eDebugNoNewLine("DEMUX_STOP - video - ");
	if (::ioctl(m_fd_demux, DMX_STOP) < 0)
	{
		eDebug("failed (%m)");
		return -errno;
	}
	eDebug("ok");
	return 0;
}
#else
int eDVBVideo::startPid(int pid, int type)
{
	if (m_fcc_video) return 0;
#ifdef HAVE_HDS_AMLOGIC
	/* GT Media, decoder 0: video0 would take the PES filter and show nothing (it decodes only frames of files); the
	   picture goes frame by frame from the demux into the Amlogic frame device. No freeze here: nothing to unfreeze. */
	if (m_hds_amlogic)
	{
		int r = m_hds_amlogic->start(pid, type);
		if (r < 0)
		{
			hdsjdecodor::eroare("video", m_dev, "pornirea imaginii Amlogic", -r, hdsjdecodor::numeVideo(type));
			return r;
		}
		if (m_hds_meson_timer)
		{
			m_hds_meson_citiri = 0;
			m_hds_meson_marime_trimisa = false;
			m_hds_meson_timer->start(hdsdreammeson::CITIRI_MARIME_MS[0], true);
		}
		return 0;
	}
#endif
	int streamtype = VIDEO_STREAMTYPE_MPEG2;

	if ((m_fd < 0) || (m_fd_demux < 0))
		return -1;
	dmx_pes_filter_params pes;
	memset(&pes, 0, sizeof(pes));

	switch(type)
	{
	default:
		/* a type the kernel does not know ends up on MPEG-2, as before; pmt.cpp does not give the decoder
		   unknown tracks (AV1, H.266 VVC, AVS2, AVS3), so none should come here */
		eWarning("[eDVBVideo] tip video necunoscut %d, trimis ca MPEG-2", type);
		break;
	case MPEG2:
		break;
	case MPEG4_H264:
		streamtype = VIDEO_STREAMTYPE_MPEG4_H264;
		break;
	case MPEG1:
		streamtype = VIDEO_STREAMTYPE_MPEG1;
		break;
	case MPEG4_Part2:
		streamtype = VIDEO_STREAMTYPE_MPEG4_Part2;
		break;
	case VC1:
		streamtype = VIDEO_STREAMTYPE_VC1;
		break;
	case VC1_SM:
		streamtype = VIDEO_STREAMTYPE_VC1_SM;
		break;
	case H265_HEVC:
		streamtype = VIDEO_STREAMTYPE_H265_HEVC;
		break;
	case CAVS:
		streamtype = VIDEO_STREAMTYPE_CAVS;
		break;
	}
#ifdef HAVE_DREAMBOX_MESON
	/* the numbers of the meson64 driver (hdsdreammeson::tipFlux): AVS 7, VC-1 SM 17, MPEG-1 on MPEG-2, H.265 22 */
	if (hdsdreammeson::tipFlux(type) >= 0)
		streamtype = hdsdreammeson::tipFlux(type);
#endif

	eDebugNoNewLine("VIDEO_SET_STREAMTYPE %d - ", streamtype);
	if (::ioctl(m_fd, VIDEO_SET_STREAMTYPE, streamtype) < 0)
	{
		const int err = errno;
		hdsjdecodor::eroare("video", m_dev, "VIDEO_SET_STREAMTYPE", err, hdsjdecodor::numeVideo(type));
		errno = err;
		eDebug("failed (%m)");
		/* Some drivers recognize the codec themselves and do not implement this ioctl. */
		if (err != ENOTTY && err != EOPNOTSUPP)
			return -err;
	}
	else
		eDebug("ok");

	pes.pid      = pid;
	pes.input    = DMX_IN_FRONTEND;
	pes.output   = DMX_OUT_DECODER;
	pes.pes_type = m_dev ? DMX_PES_VIDEO1 : DMX_PES_VIDEO0;
#if HAVE_DVB_API_VERSION >= 3
	if (m_dev == 2)
		pes.pes_type = DMX_PES_VIDEO2;
	else if (m_dev == 3)
		pes.pes_type = DMX_PES_VIDEO3;
#endif
#if defined(__sh__)
	pes.flags    = DMX_IMMEDIATE_START;
#else
	pes.flags    = 0;
#endif
	eDebugNoNewLine("DMX_SET_PES_FILTER(0x%02x) - video - ", pid);
	if (::ioctl(m_fd_demux, DMX_SET_PES_FILTER, &pes) < 0)
	{
		const int err = errno;
		hdsjdecodor::eroare("video", m_dev, "DMX_SET_PES_FILTER", err);
		errno = err;
		eDebug("failed (%m)");
		return -err;
	}
	eDebug("ok");
#if !defined(__sh__)
	eDebugNoNewLine("DEMUX_START - video - ");
	if (::ioctl(m_fd_demux, DMX_START) < 0)
	{
		const int err = errno;
		hdsjdecodor::eroare("video", m_dev, "DMX_START", err);
		errno = err;
		eDebug("failed (%m)");
		return -err;
	}
	eDebug("ok");
#endif
#if !defined(__sh__)
	freeze();  // why freeze here?!? this is a problem when only a pid change is requested... because of the unfreeze logic in Decoder::setState
#endif
	eDebugNoNewLine("VIDEO_PLAY - ");
	if (::ioctl(m_fd, VIDEO_PLAY) < 0)
	{
		const int err = errno;
		hdsjdecodor::eroare("video", m_dev, "VIDEO_PLAY", err);
		errno = err;
		eDebug("failed (%m)");
		/* The started filter does not remain active after a refused video start. */
		::ioctl(m_fd_demux, DMX_STOP);
		return -err;
	}
	else
		eDebug("ok");
#ifdef HAVE_DREAMBOX_MESON

	/* the size, rate and scan of the new picture, read again a few times (hdsMesonMarime) */
	if (m_hds_meson_timer)
	{
		m_hds_meson_citiri = 0;
		m_hds_meson_marime_trimisa = false;
		m_hds_meson_timer->start(hdsdreammeson::CITIRI_MARIME_MS[0], true);
	}
#endif
	return 0;
}
#endif

void eDVBVideo::stop()
{
	m_stopped = true;
	if (m_fcc_video) return;
#ifdef HAVE_HDS_AMLOGIC
	if (m_hds_amlogic)
		m_hds_amlogic->stop();
#endif
#if HAVE_DVB_API_VERSION > 2
	eDebugNoNewLine("DEMUX_STOP - video - ");
	if (::ioctl(m_fd_demux, DMX_STOP) < 0)
		eDebug("failed (%m)");
	else
		eDebug("ok");
#endif
	eDebugNoNewLine("VIDEO_STOP - ");
	if (::ioctl(m_fd, VIDEO_STOP, 1) < 0)
		eDebug("failed (%m)");
	else
		eDebug("ok");
#ifdef HAVE_HDS_DREAM_CADRU
	if (m_fd >= 0 && m_dev == 0 && m_demux && m_demux->adapter == 0)
		hdsInchideCadrul(m_fd);
#endif
#if HAVE_HISILICON_LIBREADER
	if (m_hds_aspect_timer)
		m_hds_aspect_timer->stop();
	m_hds_aspect_pending = -1;
#endif
#ifdef HAVE_DREAMBOX_MESON
	if (m_hds_meson_timer)
		m_hds_meson_timer->stop();
#endif
}

void eDVBVideo::flush()
{
#ifdef HAVE_HDS_AMLOGIC
	/* the frames already given to the Amlogic decoder go only by opening it again (seek in a recording) */
	if (m_hds_amlogic && m_hds_amlogic->activ())
	{
		m_hds_amlogic->reporneste();
		return;
	}
#endif
	eDebugNoNewLine("VIDEO_CLEAR_BUFFER - ");
	if (::ioctl(m_fd, VIDEO_CLEAR_BUFFER) < 0)
		eDebug("failed (%m)");
	else
		eDebug("ok");
}

void eDVBVideo::freeze()
{
	/* NEU1212A: on GT Media both are defined; Amlogic path (when active) before Meson pause on amvideo */
#ifdef HAVE_HDS_AMLOGIC
	if (m_hds_amlogic && m_hds_amlogic->activ())
	{
		m_hds_amlogic->pauza(true);
		return;
	}
#endif
#ifdef HAVE_DREAMBOX_MESON
	if (m_dev == 0)
	{
		hdsMesonPauza(m_dev, true);
		return;
	}
#endif
	eDebugNoNewLine("VIDEO_FREEZE - ");
	if (::ioctl(m_fd, VIDEO_FREEZE) < 0)
		eDebug("failed (%m)");
	else
		eDebug("ok");
}

void eDVBVideo::unfreeze()
{
	/* NEU1212A: on GT Media both are defined; Amlogic path (when active) before Meson pause on amvideo */
#ifdef HAVE_HDS_AMLOGIC
	if (m_hds_amlogic && m_hds_amlogic->activ())
	{
		m_hds_amlogic->pauza(false);
		return;
	}
#endif
#ifdef HAVE_DREAMBOX_MESON
	if (m_dev == 0)
	{
		hdsMesonPauza(m_dev, false);
		return;
	}
#endif
	eDebugNoNewLine("VIDEO_CONTINUE - ");
	if (::ioctl(m_fd, VIDEO_CONTINUE) < 0)
		eDebug("failed (%m)");
	else
		eDebug("ok");
}

#ifdef HAVE_DREAMBOX_MESON
void eDVBVideo::hdsMesonReiaDupaDerulare()
{
	if (::ioctl(m_fd, VIDEO_FREEZE) < 0)
		hdsjdecodor::eroare("video", m_dev, "VIDEO_FREEZE dupa derulare", errno);
	if (::ioctl(m_fd, VIDEO_PLAY) < 0)
		hdsjdecodor::eroare("video", m_dev, "VIDEO_PLAY dupa derulare", errno);
}
#endif

int eDVBVideo::setSlowMotion(int repeat)
{
	eDebugNoNewLine("VIDEO_SLOWMOTION(%d) - ", repeat);
	int ret = ::ioctl(m_fd, VIDEO_SLOWMOTION, repeat);
	if (ret < 0)
		eDebug("failed(%m)");
	else
		eDebug("ok");
	return ret;
}

int eDVBVideo::setFastForward(int skip)
{
	eDebugNoNewLine("VIDEO_FAST_FORWARD(%d) - ", skip);
	int ret = ::ioctl(m_fd, VIDEO_FAST_FORWARD, skip);
	if (ret < 0)
		eDebug("failed(%m)");
	else
		eDebug("ok");
	return ret;
}

long long eDVBVideo::getVideoFrameCount()
{
#if defined(VIDEO_GET_FRAME_COUNT) && HAVE_DVB_API_VERSION >= 3
#ifdef HAVE_HDS_AMLOGIC
	if (m_hds_amlogic && m_hds_amlogic->activ())
		return -1; // The frame device bypasses this DVB video descriptor.
#endif
	// Some drivers accept unknown requests without filling the result.
	unsigned long long count = ~0ULL;
	if (m_fd >= 0 && ::ioctl(m_fd, VIDEO_GET_FRAME_COUNT, &count) == 0 && count != ~0ULL)
		return static_cast<long long>(count);
#endif
	return -1;
}

int eDVBVideo::getPTS(pts_t &now)
{
#ifdef HAVE_HDS_AMLOGIC
	if (m_hds_amlogic && m_hds_amlogic->activ())
	{
		int64_t acum = 0;
		if (m_hds_amlogic->getPTS(acum) < 0)
		{
			errno = 0; /* no picture yet: not for the log */
			return -1;
		}
		now = acum;
		return 0;
	}
#endif
#if HAVE_DVB_API_VERSION < 3
	#define VIDEO_GET_PTS_OLD           _IOR('o', 1, unsigned int*)
	unsigned int pts;
	int ret = ::ioctl(m_fd_video, VIDEO_GET_PTS_OLD, &pts);
	now = pts;
	now *= 2;
#else
	int ret = ::ioctl(m_fd, VIDEO_GET_PTS, &now);
#endif
	return ret; /* the log line: eTSMPEGDecoder::hdsCeas */
}

eDVBVideo::~eDVBVideo()
{
#ifdef HAVE_HDS_AMLOGIC
	delete m_hds_amlogic;
	m_hds_amlogic = 0;
#endif
#if HAVE_HISILICON
	hisiVideoCount--;
#endif
	if (m_fd >= 0)
		::close(m_fd);
	if (m_fd_demux >= 0)
		::close(m_fd_demux);
#if HAVE_DVB_API_VERSION < 3
	if (m_fd_video >= 0)
		::close(m_fd_video);
#endif
}

void eDVBVideo::video_event(int)
{
#if HAVE_DVB_API_VERSION >= 3
	if (m_stopped)
		return;
	ePtr<eDVBVideo> keep(this);
	struct video_event evt;
	eDebugNoNewLine("VIDEO_GET_EVENT - ");
	/* HBC1112A: buffer larger than the structure (lib/dvb/hdsvideoevent.h), for drivers that write more */
	if (hdsvideoevent::citeste(evt, [this](void *tampon) { return ::ioctl(m_fd, VIDEO_GET_EVENT, tampon); }) < 0)
		eDebug("failed (%m)");
	else
	{
		eDebug("ok");
#ifdef HAVE_DREAMBOX_MESON
		/* PTS validity is informational. It carries no picture format. */
		if (evt.type == 32)
			return;
#endif
		if (evt.type == VIDEO_EVENT_SIZE_CHANGED)
		{
			struct iTSMPEGDecoder::videoEvent event;
			event.type = iTSMPEGDecoder::videoEvent::eventSizeChanged;
			m_aspect = event.aspect = evt.u.size.aspect_ratio == 0 ? 2 : 3;  // convert dvb api to etsi
			m_height = event.height = evt.u.size.h;
			m_width = event.width = evt.u.size.w;
			hdsjdecodor::evenimentVideo(m_dev, 1, m_width, m_height, m_aspect);
			/* emit */ m_event(event);
#if HAVE_HISILICON_LIBREADER
			if (!m_stopped && m_hds_aspect_timer && !m_hds_aspect_timer->isActive())
				m_hds_aspect_timer->start(hdsaspectdvb::INTERVAL_MS, false);
#endif
		}
		else if (evt.type == VIDEO_EVENT_FRAME_RATE_CHANGED)
		{
			struct iTSMPEGDecoder::videoEvent event;
			event.type = iTSMPEGDecoder::videoEvent::eventFrameRateChanged;
			m_framerate = event.framerate = evt.u.frame_rate;
			hdsjdecodor::evenimentVideo(m_dev, 2, m_framerate, 0, 0);
			/* emit */ m_event(event);
		}
		else if (evt.type == 16 /*VIDEO_EVENT_PROGRESSIVE_CHANGED*/)
		{
			struct iTSMPEGDecoder::videoEvent event;
			event.type = iTSMPEGDecoder::videoEvent::eventProgressiveChanged;
			m_progressive = event.progressive = evt.u.frame_rate;
			hdsjdecodor::evenimentVideo(m_dev, 16, m_progressive, 0, 0);
			/* emit */ m_event(event);
		}
		else if (evt.type == 17 /*VIDEO_EVENT_GAMMA_CHANGED*/)
		{
			/* after enigma2 (GPLv2). The value comes in the frame_rate field:
			   0 traditional SDR range, 1 traditional HDR range, 2 SMPTE ST 2084 (HDR10), 3 HLG */
			struct iTSMPEGDecoder::videoEvent event;
			event.type = iTSMPEGDecoder::videoEvent::eventGammaChanged;
			m_gamma = event.gamma = evt.u.frame_rate;
			eDebug("[eDVBVideo] gamma %d (0 SDR, 1 HDR, 2 HDR10, 3 HLG)", m_gamma);
			hdsjdecodor::evenimentVideo(m_dev, 17, m_gamma, 0, 0);
			/* emit */ m_event(event);
		}
		else
			eDebug("unhandled DVBAPI Video Event %d", evt.type);
	}
#else
#warning "FIXMEE!! Video Events not implemented for old api"
#endif
}

RESULT eDVBVideo::connectEvent(const sigc::slot<void(struct iTSMPEGDecoder::videoEvent)> &event, ePtr<eConnection> &conn)
{
	conn = new eConnection(this, m_event.connect(event));
	return 0;
}

#if HAVE_HISILICON
/* xres and yres are written in hexadecimal by the driver (2d0, 240); framerate is decimal, in thousandths of frames per
   second (25000): reading with %x would give 0x25000 = 151552, i.e., 152 frames on the bar until the first rate event */
static int readMpegProc(const char *str, int decoder, bool hex = true)
#else
static int readMpegProc(const char *str, int decoder)
#endif
{
	int val = -1;
	char tmp[64];
	sprintf(tmp, "/proc/stb/vmpeg/%d/%s", decoder, str);
	FILE *f = fopen(tmp, "r");
	if (f)
	{
#if HAVE_HISILICON
		if (fscanf(f, hex ? "%x" : "%d", &val) != 1)
#else
		if (fscanf(f, "%x", &val) != 1)
#endif
			val = -1;
		fclose(f);
	}
	return val;
}

#if HAVE_HISILICON_LIBREADER
/* the timer of hdsaspectdvb: a decoder without the file (no vmpeg/N for it) stops reading it */
void eDVBVideo::hdsFollowAspect()
{
	int proc = readMpegProc("aspect", m_dev);
	if (proc < 0)
	{
		m_hds_aspect_timer->stop();
		return;
	}
	int aspect = hdsaspectdvb::changed(m_aspect, proc, m_hds_aspect_pending);
	if (aspect < 0)
		return;
	struct iTSMPEGDecoder::videoEvent event;
	event.type = iTSMPEGDecoder::videoEvent::eventSizeChanged;
	m_aspect = event.aspect = aspect;
	event.width = m_width;
	event.height = m_height;
	eDebug("[eDVBVideo] aspect %d from /proc/stb/vmpeg/%d/aspect, no driver event", m_aspect, m_dev);
	hdsjdecodor::evenimentVideo(m_dev, 1, m_width, m_height, m_aspect);
	/* emit */ m_event(event);
}
#endif
static int readApiSize(int fd, int &xres, int &yres, int &aspect)
{
#if HAVE_DVB_API_VERSION >= 3
	video_size_t size;
	if (!::ioctl(fd, VIDEO_GET_SIZE, &size))
	{
		xres = size.w;
		yres = size.h;
		aspect = size.aspect_ratio == 0 ? 2 : 3;  // convert dvb api to etsi
		return 0;
	}
//	eDebug("VIDEO_GET_SIZE failed (%m)");
#endif
	return -1;
}

static int readApiFrameRate(int fd, int &framerate)
{
#if HAVE_DVB_API_VERSION >= 3
	unsigned int frate;
	if (!::ioctl(fd, VIDEO_GET_FRAME_RATE, &frate))
	{
		framerate = frate;	
		return 0;
	}
//	eDebug("VIDEO_GET_FRAME_RATE failed (%m)");
#endif
	return -1;
}

#ifdef HAVE_DREAMBOX_MESON
/* Dreambox One/Two: the meson64 driver sends no reliable size, rate or scan events, so they are read here after the
   start, on the steps of hdsdreammeson::CITIRI_MARIME_MS, and told as events when they change (the first good size
   always, even when getWidth read it before: the bar and the automatic resolution wait for the event). The size comes
   from /sys/class/video, the main video layer (decoder 0 only); rate and scan from /proc/stb/vmpeg/N, in decimal. The
   reads stop once all three are known and nothing changed; until then the last step repeats. */
void eDVBVideo::hdsMesonMarime()
{
	/* A synchronous format listener may stop the channel and drop the
	   decoder's last owner. Do not send more events or rearm after stop. */
	if (m_stopped)
		return;
	ePtr<eDVBVideo> keep(this);
	using namespace hdsdreammeson;
	char cale[64];
	int latime = m_dev == 0 ? hdsMesonCiteste(FISIER_LATIME) : -1;
	int inaltime = m_dev == 0 ? hdsMesonCiteste(FISIER_INALTIME) : -1;
	int cadenta = hdsMesonCiteste(fisierVmpeg(cale, sizeof(cale), m_dev, "frame_rate"));
#ifdef HAVE_HDS_AMLOGIC
	/* GT Media: when /sys/class/video has no size, /proc/stb/vmpeg/0/xres and yres (hexadecimal); the rate there is
	   "framerate" */
	if (m_dev == 0 && !marimeBuna(latime, inaltime))
	{
		latime = hdsAmlogicHex(hdsamlogic::FISIER_XRES);
		inaltime = hdsAmlogicHex(hdsamlogic::FISIER_YRES);
	}
	if (cadenta <= 0)
		cadenta = hdsMesonCiteste(fisierVmpeg(cale, sizeof(cale), m_dev, "framerate"));
#endif
	int progresiv = hdsMesonCiteste(fisierVmpeg(cale, sizeof(cale), m_dev, "progressive"));
	bool schimbat = false;
	if (marimeBuna(latime, inaltime) && (!m_hds_meson_marime_trimisa || latime != m_width || inaltime != m_height))
	{
		int w = -1, h = -1, a = -1;
		if (readApiSize(m_fd, w, h, a) == 0 && (a == 2 || a == 3))
			m_aspect = a;
		else if (m_aspect != 2 && m_aspect != 3)
			m_aspect = 3; /* no aspect from the driver: 16:9, as most pictures */
		struct iTSMPEGDecoder::videoEvent event;
		event.type = iTSMPEGDecoder::videoEvent::eventSizeChanged;
		m_width = event.width = latime;
		m_height = event.height = inaltime;
		event.aspect = m_aspect;
		hdsjdecodor::evenimentVideo(m_dev, 1, m_width, m_height, m_aspect);
		m_hds_meson_marime_trimisa = true;
		schimbat = true;
		/* emit */ m_event(event);
		if (m_stopped)
			return;
	}
	if (cadenta > 0 && cadenta != m_framerate)
	{
		struct iTSMPEGDecoder::videoEvent event;
		event.type = iTSMPEGDecoder::videoEvent::eventFrameRateChanged;
		m_framerate = event.framerate = cadenta;
		hdsjdecodor::evenimentVideo(m_dev, 2, m_framerate, 0, 0);
		schimbat = true;
		/* emit */ m_event(event);
		if (m_stopped)
			return;
	}
	if ((progresiv == 0 || progresiv == 1) && progresiv != m_progressive)
	{
		struct iTSMPEGDecoder::videoEvent event;
		event.type = iTSMPEGDecoder::videoEvent::eventProgressiveChanged;
		m_progressive = event.progressive = progresiv;
		hdsjdecodor::evenimentVideo(m_dev, 16, m_progressive, 0, 0);
		schimbat = true;
		/* emit */ m_event(event);
		if (m_stopped)
			return;
	}
	bool gata = (m_dev != 0 || m_hds_meson_marime_trimisa) && cadenta > 0 && (progresiv == 0 || progresiv == 1);
	if (gata && !schimbat)
		return;
	int pas = CITIRI_MARIME_MS[m_hds_meson_citiri < CITIRI_MARIME ? m_hds_meson_citiri : CITIRI_MARIME - 1];
	if (m_hds_meson_citiri < CITIRI_MARIME)
		m_hds_meson_citiri++;
	m_hds_meson_timer->start(pas, true);
}

#endif
int eDVBVideo::getWidth()
{
	if (m_width == -1)
		readApiSize(m_fd, m_width, m_height, m_aspect);
#ifdef HAVE_DREAMBOX_MESON
	if (m_width == -1 && m_dev == 0)
		m_width = hdsMesonCiteste(hdsdreammeson::FISIER_LATIME);
#endif
	if (m_width == -1)
		m_width = readMpegProc("xres", m_dev);
	return m_width;
}

int eDVBVideo::getHeight()
{
	if (m_height == -1)
		readApiSize(m_fd, m_width, m_height, m_aspect);
#ifdef HAVE_DREAMBOX_MESON
	if (m_height == -1 && m_dev == 0)
		m_height = hdsMesonCiteste(hdsdreammeson::FISIER_INALTIME);
#endif
	if (m_height == -1)
		m_height = readMpegProc("yres", m_dev);
	return m_height;
}

int eDVBVideo::getAspect()
{
	if (m_aspect == -1)
		readApiSize(m_fd, m_width, m_height, m_aspect);
	if (m_aspect == -1)
		m_aspect = readMpegProc("aspect", m_dev);
	return m_aspect;
}

int eDVBVideo::getProgressive()
{
#ifdef HAVE_DREAMBOX_MESON
	/* meson64: decimal in /proc/stb/vmpeg/N/progressive */
	char cale[64];
	if (m_progressive == -1)
		m_progressive = hdsMesonCiteste(hdsdreammeson::fisierVmpeg(cale, sizeof(cale), m_dev, "progressive"));
#endif
	if (m_progressive == -1)
		m_progressive = readMpegProc("progressive", m_dev);
	return m_progressive;
}

int eDVBVideo::getFrameRate()
{
	if (m_framerate == -1)
		readApiFrameRate(m_fd, m_framerate);
#ifdef HAVE_DREAMBOX_MESON
	/* meson64: decimal in /proc/stb/vmpeg/N/frame_rate (there is no "framerate" file) */
	char cale[64];
	if (m_framerate <= 0)
		m_framerate = hdsMesonCiteste(hdsdreammeson::fisierVmpeg(cale, sizeof(cale), m_dev, "frame_rate"));
#endif
	if (m_framerate == -1)
#if HAVE_HISILICON
		m_framerate = readMpegProc("framerate", m_dev, false);
#else
		m_framerate = readMpegProc("framerate", m_dev);
#endif
	return m_framerate;
}

int eDVBVideo::getGamma()
{
	/* until event 17 arrives, the driver file is read, in
	   hexadecimal (/proc/stb/vmpeg/0/gamma exists on u57 and gives 0 on an SDR channel) */
	if (m_gamma == -1)
		m_gamma = readMpegProc("gamma", m_dev);
	return m_gamma;
}

DEFINE_REF(eDVBPCR);

eDVBPCR::eDVBPCR(eDVBDemux *demux, int dev): m_demux(demux), m_dev(dev)
{
	char filename[128];
#if HAVE_DVB_API_VERSION < 3
	sprintf(filename, "/dev/dvb/card%d/demux%d", demux->adapter, demux->demux);
#else
	sprintf(filename, "/dev/dvb/adapter%d/demux%d", demux->adapter, demux->demux);
#endif
	m_fd_demux = ::open(filename, O_RDWR);
	if (m_fd_demux < 0)
		eWarning("%s: %m", filename);
}

#if HAVE_DVB_API_VERSION < 3
int eDVBPCR::setPid(int pid)
{
	if (m_fd_demux < 0)
		return -1;
	dmx_pes_filter_params pes;
	memset(&pes, 0, sizeof(pes));

	pes.pid      = pid;
	pes.input    = DMX_IN_FRONTEND;
	pes.output   = DMX_OUT_DECODER;
	pes.pes_type = DMX_PES_PCR;
#if defined(__sh__)
	pes.flags    = DMX_IMMEDIATE_START;
#else
	pes.flags    = 0;
#endif

	eDebugNoNewLine("DMX_SET_PES_FILTER(0x%02x) - pcr - ", pid);
	if (::ioctl(m_fd_demux, DMX_SET_PES_FILTER, &pes) < 0)
	{
		eDebug("failed (%m)");
		return -errno;
	}
	eDebug("ok");
	return 0;
}

int eDVBPCR::startPid()
{
	if (m_fd_demux < 0)
		return -1;
#if !defined(__sh__)
	eDebugNoNewLine("DEMUX_START - pcr - ");
	if (::ioctl(m_fd_demux, DMX_START) < 0)
	{
		eDebug("failed (%m)");
		return -errno;
	}
	eDebug("ok");
#endif
	return 0;
}
#else
int eDVBPCR::startPid(int pid)
{
	if (m_fd_demux < 0)
		return -1;
	dmx_pes_filter_params pes;
	memset(&pes, 0, sizeof(pes));

	pes.pid      = pid;
	pes.input    = DMX_IN_FRONTEND;
	pes.output   = DMX_OUT_DECODER;
	pes.pes_type = m_dev ? DMX_PES_PCR1 : DMX_PES_PCR0;
#if HAVE_DVB_API_VERSION >= 3
	if (m_dev == 2)
		pes.pes_type = DMX_PES_PCR2;
	else if (m_dev == 3)
		pes.pes_type = DMX_PES_PCR3;
#endif
#if defined(__sh__)
	pes.flags    = DMX_IMMEDIATE_START;
#else
	pes.flags    = 0;
#endif
	eDebugNoNewLine("DMX_SET_PES_FILTER(0x%02x) - pcr - ", pid);
	if (::ioctl(m_fd_demux, DMX_SET_PES_FILTER, &pes) < 0)
	{
		const int err = errno;
		hdsjdecodor::eroare("pcr", m_dev, "DMX_SET_PES_FILTER", err);
		return -err;
	}
	eDebug("ok");
#if !defined(__sh__)
	eDebugNoNewLine("DEMUX_START - pcr - ");
	if (::ioctl(m_fd_demux, DMX_START) < 0)
	{
		const int err = errno;
		hdsjdecodor::eroare("pcr", m_dev, "DMX_START", err);
		return -err;
	}
	eDebug("ok");
#endif
	return 0;
}
#endif

void eDVBPCR::stop()
{
	eDebugNoNewLine("DEMUX_STOP - pcr - ");
	if (::ioctl(m_fd_demux, DMX_STOP) < 0)
		eDebug("failed(%m)");
	else
		eDebug("ok");
}

eDVBPCR::~eDVBPCR()
{
	if (m_fd_demux >= 0)
		::close(m_fd_demux);
}

DEFINE_REF(eDVBTText);

eDVBTText::eDVBTText(eDVBDemux *demux, int dev)
    :m_demux(demux), m_dev(dev)
{
	char filename[128];
#if HAVE_DVB_API_VERSION < 3
	sprintf(filename, "/dev/dvb/card%d/demux%d", demux->adapter, demux->demux);
#else
	sprintf(filename, "/dev/dvb/adapter%d/demux%d", demux->adapter, demux->demux);
#endif
	m_fd_demux = ::open(filename, O_RDWR);
	if (m_fd_demux < 0)
		eWarning("%s: %m", filename);
}

int eDVBTText::startPid(int pid)
{
	if (m_fd_demux < 0)
		return -1;
	dmx_pes_filter_params pes;
	memset(&pes, 0, sizeof(pes));

	pes.pid      = pid;
	pes.input    = DMX_IN_FRONTEND;
	pes.output   = DMX_OUT_DECODER;
	pes.pes_type = m_dev ? DMX_PES_TELETEXT1 : DMX_PES_TELETEXT0; // FIXME
#if defined(__sh__)
	pes.flags    = DMX_IMMEDIATE_START;
#else
	pes.flags    = 0;
#endif

	eDebugNoNewLine("DMX_SET_PES_FILTER(0x%02x) - ttx - ", pid);
	if (::ioctl(m_fd_demux, DMX_SET_PES_FILTER, &pes) < 0)
	{
		eDebug("failed(%m)");
		return -errno;
	}
	eDebug("ok");
#if !defined(__sh__)
	eDebugNoNewLine("DEMUX_START - ttx - ");
	if (::ioctl(m_fd_demux, DMX_START) < 0)
	{
		eDebug("failed(%m)");
		return -errno;
	}
	eDebug("ok");
#endif
	return 0;
}

void eDVBTText::stop()
{
	eDebugNoNewLine("DEMUX_STOP - ttx - ");
	if (::ioctl(m_fd_demux, DMX_STOP) < 0)
		eDebug("failed(%m)");
	else
		eDebug("ok");
}

eDVBTText::~eDVBTText()
{
	if (m_fd_demux >= 0)
		::close(m_fd_demux);
}

DEFINE_REF(eTSMPEGDecoder);

#if HDS_CALCULATOR
void eTSMPEGDecoder::setHdsDescrambler(ePtr<iServiceScrambled> descrambler)
{
	m_hds_descrambler = descrambler;
	if (m_hds_pc)
		m_hds_pc->setDescrambler(descrambler);
}
#endif

int eTSMPEGDecoder::setState()
{
#if HAVE_HDS_PCDEC
	/* PCX1112A: the computer does not have a decoding board; the channel goes through the TS recorder to GStreamer (lib/dvb/hdspcsession.cpp).
	   Only the first decoder (the second, PiP, remains without image). Without pids or in stop, the session stops. */
	if (m_decoder == 0 && m_demux)
	{
		if (!m_hds_pc)
#if HDS_CALCULATOR
		{
			m_hds_pc = new eHdsPcSession(m_demux);
			m_hds_pc->setDescrambler(m_hds_descrambler);
		}
#else
			m_hds_pc = new eHdsPcSession(m_demux);
#endif
		bool lucreaza = (m_state == statePlay || m_state == stateDecoderFastForward || m_state == stateSlowMotion || m_state == stateTrickmode);
		if (lucreaza && (m_vpid >= 0 || m_apid >= 0))
			m_hds_pc->play(m_vpid, m_vtype, m_apid, m_atype, m_pcrpid);
		else if (m_state == statePause && (m_vpid >= 0 || m_apid >= 0))
			m_hds_pc->pause(true);
		else
			m_hds_pc->stop();
		m_changed = 0;
		return 0;
	}
#endif
	int res = 0;
	bool video_failed = false;
	bool audio_failed = false;

	int noaudio = (m_state != statePlay) && (m_state != statePause);
	int nott = noaudio; /* actually same conditions */

	if ((noaudio && m_audio) || (!m_audio && !noaudio))
		m_changed |= changeAudio | changeState;

	if ((nott && m_text) || (!m_text && !nott))
		m_changed |= changeText | changeState;

	const char *decoder_states[] = {"stop", "pause", "play", "decoderfastforward", "trickmode", "slowmotion"};
	eDebug("decoder state: %s, vpid=%d, apid=%d", decoder_states[m_state], m_vpid, m_apid);

#ifdef HAVE_DREAMBOX_MESON
	// PCR does not continue to advance during pause or scrubbing.
	if (m_hds_meson_state != m_state)
	{
		m_changed |= changePCR;
		m_hds_meson_state = m_state;
	}
#endif
	int changed = m_changed;
#if HAVE_DVB_API_VERSION < 3
	bool checkAVSync = m_changed & (changeAudio|changeVideo|changePCR);
	if (m_changed & changeAudio && m_audio)
		m_audio->stopPid();
	if (m_changed & changeVideo && m_video)
		m_video->stopPid();
	if (m_changed & changePCR && m_pcr)
	{
		m_pcr->stop();
		m_pcr=0;
		if (!(m_pcrpid >= 0 && m_pcrpid < 0x1ff))
			m_changed &= ~changePCR;
	}
	if (m_changed & changeAudio && m_audio)
	{
		m_audio->stop();
		m_audio=0;
		if (!(m_apid >= 0 && m_apid < 0x1ff))
			m_changed &= ~changeAudio;
	}
	if (m_changed & changeVideo && m_video)
	{
		m_video->stop();
		m_video=0;
		m_video_event_conn=0;
		if (!(m_vpid >= 0 && m_vpid < 0x1ff))
			m_changed &= ~changeVideo;
	}
	if (m_changed & changeVideo)
	{
		m_video = new eDVBVideo(m_demux, m_decoder);
		m_video->connectEvent(sigc::mem_fun(*this, &eTSMPEGDecoder::video_event), m_video_event_conn);
		if (m_video->setPid(m_vpid))
			res -1;
	}
	if (m_changed & changePCR)
	{
		m_pcr = new eDVBPCR(m_demux, m_decoder);
		if (m_pcr->setPid(m_pcrpid))
			res = -1;
	}
	if (m_changed & changeAudio)
	{
		m_audio = new eDVBAudio(m_demux, m_decoder);
		if (m_audio->setPid(m_apid, m_atype))
			res = -1;
	}
	if (m_changed & changePCR)
	{
		if (m_pcr->startPid())
			res = -1;
		m_changed &= ~changePCR;
	}
	else if (checkAVSync && m_audio && m_video)
	{
		if (m_audio->setAVSync(1))
			res = -1;
	}
	if (m_changed & changeVideo)
	{
		if (m_video->startPid() || m_video->start())
			res = -1;
		m_changed &= ~changeVideo;
	}
	if (m_changed & changeAudio)
	{
		if (m_audio->start() || m_audio->startPid())
			res = -1;
		m_changed &= ~changeAudio;
	}
#else
	if (m_changed & changePCR)
	{
		if (m_pcr)
			m_pcr->stop();
		m_pcr = 0;
	}
	if (m_changed & changeVideo)
	{
		if (m_video)
		{
			m_video->stop();
			m_video = 0;
			m_video_event_conn = 0;
		}
	}
	if (m_changed & changeAudio)
	{
		if (m_audio)
			m_audio->stop();
		m_audio = 0;
	}
	if (m_changed & changeText)
	{
		if (m_text)
			m_text->stop();
		m_text = 0;
	}
#ifdef HAVE_DREAMBOX_MESON
	/* Dreambox One/Two: the tsync clock of the kernel on the PCR of the service before the decoders start (dreamaudiod
	   paces the sound by it); stopped when the main decoder stops; left alone when only the sound changes */
	if (changed & (changeState|changeVideo|changePCR))
	{
		static hdsdreammeson::UltimSincron ultim;
		uint8_t demux = 0;
		int dmx = (m_demux && m_demux->getCADemuxID(demux) == 0) ? demux : -1;
		hdsMesonSincron(hdsdreammeson::ceSincron(m_decoder == 0, m_state == statePlay,
			(changed & (changeVideo|changePCR)) != 0, m_vpid, m_apid, m_pcrpid, dmx, ultim),
			m_vpid, m_apid, m_pcrpid, dmx);
	}
#endif
	if (m_changed & changePCR)
	{
		m_changed &= ~changePCR;
#ifdef HAVE_DREAMBOX_MESON
		if (m_state == statePlay)
#endif
		if ((m_pcrpid >= 0) && (m_pcrpid < 0x1FFF))
		{
			m_pcr = new eDVBPCR(m_demux, m_decoder);
			if (m_pcr->startPid(m_pcrpid))
			{
				// Retry the same PID on the next apply, even if the PMT did not change.
				m_pcr = 0;
				m_changed |= changePCR;
				res = -1;
			}
		}
	}
#if defined(__sh__)
	if (m_changed & changeAudio)
	{
		if ((m_apid >= 0) && (m_apid < 0x1FFF) && !noaudio)
		{
			m_audio = new eDVBAudio(m_demux, m_decoder);
			if (m_audio->startPid(m_apid, m_atype))
				res = -1;
		}
		m_changed &= ~changeAudio;
	}
#endif
	if (m_changed & changeVideo)
	{
		if ((m_vpid >= 0) && (m_vpid < 0x1FFF))
		{
#if HAVE_HISILICON
			/* The still picture stays on its own player until closed. The driver keeps the last selected source
			   for all decoders and applies it to every video command (VIDEO_SET_STREAMTYPE, VIDEO_FREEZE,
			   VIDEO_PLAY, VIDEO_CONTINUE, VIDEO_STOP), not only to a later VIDEO_STOP: with source 0xff the real
			   video would start on the picture player. So the open picture, of this decoder or of another one,
			   is closed first (VIDEO_STOP on the picture player, source back to demux). */
			if (hisiPictureOwner)
				hisiPictureOwner->finishShowSinglePic();
#else
			/* A late video PID can arrive while the audio-only picture still owns
			   video0. Its delayed VIDEO_STOP must never reach live playback. */
			if (m_video_clip_fd >= 0)
			{
				m_showSinglePicTimer->stop();
				finishShowSinglePic();
			}
#endif
			m_video = new eDVBVideo(m_demux, m_decoder);
			m_video->setFCCVideo(m_fcc_video);
			m_video->connectEvent(sigc::mem_fun(*this, &eTSMPEGDecoder::video_event), m_video_event_conn);
			if (m_video->startPid(m_vpid, m_vtype))
			{
				// Close the rejected filter now. An extra DMX_STOP is unsafe on playback demuxes.
				m_video_event_conn = 0;
				m_video = 0;
				res = -1;
				video_failed = true;
			}
		}
		m_changed &= ~changeVideo;
	}
#if !defined(__sh__)
	if (m_changed & changeAudio)
	{
		if ((m_apid >= 0) && (m_apid < 0x1FFF) && !noaudio)
		{
			m_audio = new eDVBAudio(m_demux, m_decoder);
			if (m_audio->startPid(m_apid, m_atype))
				res = -1;
		}
		m_changed &= ~changeAudio;
	}
#endif
	if (m_changed & changeText)
	{
		if ((m_textpid >= 0) && (m_textpid < 0x1FFF) && !nott)
		{
			m_text = new eDVBTText(m_demux, m_decoder);
			if (m_text->startPid(m_textpid))
				res = -1;
		}
		m_changed &= ~changeText;
	}
#endif

#if HAVE_DVB_API_VERSION > 2
	audio_failed = m_audio && m_audio->startFailed();
#endif
	if (changed & (changeState|changeVideo|changeAudio))
	{
					/* play, slowmotion, fast-forward */
		int state_table[6][4] = 
			{
				/* [stateStop] =                 */ {0, 0, 0},
				/* [statePause] =                */ {0, 0, 0},
				/* [statePlay] =                 */ {1, 0, 0},
				/* [stateDecoderFastForward] =   */ {1, 0, m_ff_sm_ratio},
				/* [stateHighspeedFastForward] = */ {1, 0, 1},
				/* [stateSlowMotion] =           */ {1, m_ff_sm_ratio, 0}
			};
		int *s = state_table[m_state];
		if (changed & (changeState|changeVideo) && m_video && !video_failed)
		{
			m_video->setSlowMotion(s[1]);
			m_video->setFastForward(s[2]);
			if (s[0])
				m_video->unfreeze();
			else
				m_video->freeze();
		}
		if (changed & (changeState|changeAudio) && m_audio && !audio_failed)
		{
			if (s[0])
				m_audio->unfreeze();
			else
				m_audio->freeze();
		}
		m_changed &= ~changeState;
	}

#if HAVE_HISILICON
	/* The picture player keeps the picture until it is closed, and neither audio commands nor state changes reach it
	   while this decoder has no video. Sending the same file again would only cost a VIDEO_STOP that blanks the
	   screen and a VIDEO_PLAY on the picture player, in which the driver sleeps about 200 ms on this thread. A zap
	   reaches this point twice (set, then play or the audio track choice), a track change or a pause once more. */
	if (changed && !audio_failed && !video_failed && !m_video && m_audio && m_radio_pic.length() && !(hisiPictureOwner == this && hisiPictureFile == m_radio_pic))
#else
	if (changed && !audio_failed && !video_failed && !m_video && m_audio && m_radio_pic.length())
#endif
		showSinglePic(m_radio_pic.c_str());

	/* The next application retries video; it cannot declare a previously refused decoder ready. */
	if (video_failed)
		m_changed |= changeVideo;
	/* A refused audio PLAY is not followed by CONTINUE; the next application rebuilds the decoder and filter. */
	if (audio_failed)
		m_changed |= changeAudio;
	return res;
}

int eTSMPEGDecoder::m_pcm_delay=-1,
	eTSMPEGDecoder::m_ac3_delay=-1;

#if HAVE_HISILICON_LIBREADER
/* boards with libreader: the driver stores a delay in a status memory that exists only while the platform daemon holds
   /dev/phi for reading (lib/dvb/hdspazaphi.h); without a holder the write is not made and the cached value stays as it
   was, so the next call (the next zap, a change of the setting) tries again */
static bool hdsIntarziereVoie(const char *nod)
{
	static hdspazaphi::Detinator detinator;
	if (hdspazaphi::stare("", detinator) != hdspazaphi::NETINUT)
		return true;
	eWarning("[eTSMPEGDecoder] %s not written: no process holds /dev/phi for reading (platform daemon not up yet or gone), tried again at the next zap", nod);
	hdsjdecodor::eroare("audio", 0, "audio_delay fara cititorul /dev/phi (amanat)", EAGAIN);
	return false;
}
#endif

RESULT eTSMPEGDecoder::setHwPCMDelay(int delay)
{
	if (delay != m_pcm_delay )
	{
#if HAVE_HISILICON_LIBREADER
		if (!hdsIntarziereVoie("audio_delay_pcm"))
			return -1;
#endif
		FILE *fp = fopen("/proc/stb/audio/audio_delay_pcm", "w");
		if (fp)
		{
			fprintf(fp, "%x", delay*90);
			fclose(fp);
			m_pcm_delay = delay;
			return 0;
		}
	}
	return -1;
}

RESULT eTSMPEGDecoder::setHwAC3Delay(int delay)
{
	if ( delay != m_ac3_delay )
	{
#if HAVE_HISILICON_LIBREADER
		if (!hdsIntarziereVoie("audio_delay_bitstream"))
			return -1;
#endif
		FILE *fp = fopen("/proc/stb/audio/audio_delay_bitstream", "w");
		if (fp)
		{
			fprintf(fp, "%x", delay*90);
			fclose(fp);
			m_ac3_delay = delay;
			return 0;
		}
	}
	return -1;
}


RESULT eTSMPEGDecoder::setPCMDelay(int delay)
{
	return m_decoder == 0 ? setHwPCMDelay(delay) : -1;
}

RESULT eTSMPEGDecoder::setAC3Delay(int delay)
{
	return m_decoder == 0 ? setHwAC3Delay(delay) : -1;
}

eTSMPEGDecoder::eTSMPEGDecoder(eDVBDemux *demux, int decoder)
	: m_demux(demux), 
		m_vpid(-1), m_vtype(-1), m_apid(-1), m_atype(-1), m_pcrpid(-1), m_textpid(-1),
		m_changed(0), m_decoder(decoder), m_video_clip_fd(-1), m_showSinglePicTimer(eTimer::create(eApp))
{
#if HAVE_HISILICON
	/* NULL: a decoder only for the still picture of a channel that starts no decoder (eDVBServicePlay::hdsEcranNegru,
	   lib/service/servicedvb.cpp): it never gets a PID, so setState never makes a video, audio or PCR object on it */
	if (demux)
#endif
	demux->connectEvent(sigc::mem_fun(*this, &eTSMPEGDecoder::demux_event), m_demux_event_conn);
	CONNECT(m_showSinglePicTimer->timeout, eTSMPEGDecoder::finishShowSinglePic);
	m_state = stateStop;
}

eTSMPEGDecoder::~eTSMPEGDecoder()
{
	finishShowSinglePic();
	m_vpid = m_apid = m_pcrpid = m_textpid = pidNone;
	m_changed = -1;
	setState();
#if HAVE_HDS_PCDEC
	delete m_hds_pc;
	m_hds_pc = nullptr;
#endif
}

/* A successful PLAY can leave AVPLAY stopped on the previous PID. A normal
   PMT update skips identical PIDs. Reopen just the verified failed path,
   using the current stream type and PID without retuning the frontend. */
int eTSMPEGDecoder::hdsReapplyPid(bool audio)
{
	const int pid = audio ? m_apid : m_vpid;
	if (m_decoder || m_fcc_video || m_state != statePlay || m_changed ||
		pid <= 0 || pid >= 0x1fff || (audio ? !m_audio : !m_video))
		return -1;
	m_changed |= audio ? changeAudio : changeVideo;
	return setState() == 0 ? 0 : 1;
}

RESULT eTSMPEGDecoder::setVideoPID(int vpid, int type)
{
	if ((m_vpid != vpid) || (m_vtype != type))
	{
		m_changed |= changeVideo;
		m_vpid = vpid;
		m_vtype = type;
	}
	return 0;
}

RESULT eTSMPEGDecoder::setAudioPID(int apid, int type)
{
	if ((m_apid != apid) || (m_atype != type))
	{
		m_changed |= changeAudio;
		m_atype = type;
		m_apid = apid;
	}
	return 0;
}

#if HAVE_HISILICON
RESULT eTSMPEGDecoder::restartCiAudio(int pid)
{
	// Reopen only the selected MPEG filter, as for a real track change.
	// Do not apply pending video, PCR or text changes on the shared player.
	if (m_decoder || m_state != statePlay || !m_video || !m_audio || (m_changed & ~changeAudio) ||
		pid <= 0 || pid >= 0x1fff || m_apid != pid || m_atype != eDVBAudio::aMPEG)
		return -1;
	m_audio->stop();
	m_audio = 0;
	m_audio = new eDVBAudio(m_demux, m_decoder);
	int result = m_audio->startPid(pid, m_atype);
	if (result)
	{
		m_changed |= changeAudio;
		return result;
	}
	m_changed &= ~changeAudio;
	// Re-arm sync on the fresh descriptor without ever disabling it.
	m_audio->setAVSync(1);
	m_audio->setChannel(getAudioChannel());
	m_audio->unfreeze();
	return 0;
}
#endif

int eTSMPEGDecoder::m_audio_channel = -1;

RESULT eTSMPEGDecoder::setAudioChannel(int channel)
{
	if (channel == -1)
		channel = ac_stereo;
	if (m_decoder == 0 && m_audio_channel != channel)
	{
		if (m_audio)
		{
			m_audio->setChannel(channel);
			m_audio_channel=channel;
		}
		else
			eDebug("eTSMPEGDecoder::setAudioChannel but no audio decoder exist");
	}
	return 0;
}

int eTSMPEGDecoder::getAudioChannel()
{
	return m_audio_channel == -1 ? ac_stereo : m_audio_channel;
}

RESULT eTSMPEGDecoder::setSyncPCR(int pcrpid)
{
	if (m_pcrpid != pcrpid)
	{
		m_changed |= changePCR;
		m_pcrpid = pcrpid;
	}
	return 0;
}

RESULT eTSMPEGDecoder::setTextPID(int textpid)
{
	if (m_textpid != textpid)
	{
		m_changed |= changeText;
		m_textpid = textpid;
	}
	return 0;
}

RESULT eTSMPEGDecoder::setSyncMaster(int who)
{
	return -1;
}

int eTSMPEGDecoder::hdsResumeAfterRaw(int vpid)
{
	if (m_decoder || m_fcc_video || !m_demux || m_state != statePlay ||
		vpid != m_vpid || vpid <= 0 || vpid >= 0x1fff)
		return -1;
	// setState releases this player's old filters before opening any replacements.
	m_changed |= changePCR | changeVideo | changeAudio;
	return setState();
}

RESULT eTSMPEGDecoder::set()
{
	return setState();
}

RESULT eTSMPEGDecoder::play()
{
#ifdef HAVE_DREAMBOX_MESON
	if (m_decoder == 0 && m_state >= stateDecoderFastForward && m_video)
	{
		if (m_demux)
			m_demux->flush();
		m_video->hdsMesonReiaDupaDerulare();
	}
#endif
	if (m_state == statePlay)
	{
		if (!m_changed)
			return 0;
	} else  
	{
		m_state = statePlay;
		m_changed |= changeState;
	}
	return setState();
}

RESULT eTSMPEGDecoder::pause()
{
	if (m_state == statePause)
		return 0;
	m_hds_pauza_video.incepe();
	m_hds_pauza_audio.incepe();
	m_state = statePause;
	m_changed |= changeState;
	return setState();
}

RESULT eTSMPEGDecoder::setFastForward(int frames_to_skip)
{
	if ((m_state == stateDecoderFastForward) && (m_ff_sm_ratio == frames_to_skip))
		return 0;

	m_state = stateDecoderFastForward;
	m_ff_sm_ratio = frames_to_skip;
	m_changed |= changeState;
	return setState();

//		return m_video->setFastForward(frames_to_skip);
}

RESULT eTSMPEGDecoder::setSlowMotion(int repeat)
{
	if ((m_state == stateSlowMotion) && (m_ff_sm_ratio == repeat))
		return 0;

	m_state = stateSlowMotion;
	m_ff_sm_ratio = repeat;
	m_changed |= changeState;
	return setState();
}

RESULT eTSMPEGDecoder::setTrickmode()
{
	if (m_state == stateTrickmode)
		return 0;

	m_state = stateTrickmode;
	m_changed |= changeState;
	return setState();
}

RESULT eTSMPEGDecoder::flush()
{
	m_hds_pauza_video.reia(hdsPozitiePauza::SALT_MS);
	m_hds_pauza_audio.reia(hdsPozitiePauza::SALT_MS);
	if (m_audio)
		m_audio->flush();
	if (m_video)
		m_video->flush();
	return 0;
}

void eTSMPEGDecoder::demux_event(int event)
{
	switch (event)
	{
	case eDVBDemux::evtFlush:
		flush();
		break;
	default:
		break;
	}
}

long long eTSMPEGDecoder::getVideoFrameCount()
{
	return m_video && !(m_changed & changeVideo) ? m_video->getVideoFrameCount() : -1;
}

/* the clock of a decoder; while it is paused the driver is not asked again and again (hdspozitiepauza.h) */
template<class T> RESULT eTSMPEGDecoder::hdsCeas(T &decodor, const char *comanda, int pid, int tip, hdsPozitiePauza &pauza, pts_t &pts)
{
	const bool sta = m_state == statePause;
	int cod = 0;
	if (sta)
		pauza.pista(pid, tip);
	if (sta && pauza.stiut(hdsPozitiePauza::acum(), pts, cod))
		return cod;
	errno = 0;
	cod = decodor.getPTS(pts);
	/* errno, not cod: eDVBAudio::getPTS hides a refusal, except on HiSilicon */
	if (errno && (!sta || pauza.primulRefuz()))
		eDebug("%s failed (%m)", comanda);
	if (sta)
		pauza.raspuns(hdsPozitiePauza::acum(), pts, cod);
	return cod;
}

RESULT eTSMPEGDecoder::getPTS(int what, pts_t &pts)
{
#if HAVE_HDS_PCDEC
	/* WIN1112E: pe calculator nu exista decodor de placa; PTS-ul video e al ultimului cadru predat ferestrei (altfel verificarea
	   „fara imagine” din hdsjurnalzap dadea mereu „PTS neconfirmat”, si pe canalele care au imagine) */
	if (m_hds_pc && !m_video && (what == 0 || what == 1))
	{
		long long p = hdsPcVideoPts();
		if (p > 0)
		{
			pts = p;
			return 0;
		}
		return -1;
	}
#endif
	if (what == 0) /* auto */
		what = m_video ? 1 : 2;

	if (what == 1) /* video */
	{
		if (m_video)
			return hdsCeas(*m_video, "VIDEO_GET_PTS", m_vpid, m_vtype, m_hds_pauza_video, pts);
		else
			return -1;
	}

	if (what == 2) /* audio */
	{
		if (m_audio)
			return hdsCeas(*m_audio, "AUDIO_GET_PTS", m_apid, m_atype, m_hds_pauza_audio, pts);
		else
			return -1;
	}

	return -1;
}

RESULT eTSMPEGDecoder::setRadioPic(const std::string &filename)
{
	m_radio_pic = filename;
	return 0;
}

#if HAVE_HISILICON
/* When this file exists, a picture file without its own PES header is sent with a header that carries a PTS field
   (value 0) instead of the header without PTS. The driver accepts both: it hands the frame to the picture player
   with "no PTS" (0xffffffff) in the first case and with PTS 0 in the second. */
#define HISI_PICTURE_PTS_FLAG "/etc/enigma2/hds-poza-radio-pts"

/* Video PES header (stream 0xE0, unbounded length) with only a PTS field, laid out as in ISO/IEC 13818-1 2.4.3.6:
   marker bits '10' and PTS_DTS_flags '10', header data length 5, then the 33-bit PTS split 3/15/15 bits, each part
   followed by a marker bit. Returns the header length. */
static size_t hisiPesHeaderWithPts(unsigned char *out, unsigned long long pts)
{
	out[0] = 0x00;
	out[1] = 0x00;
	out[2] = 0x01;
	out[3] = 0xE0;
	out[4] = 0x00;
	out[5] = 0x00;
	out[6] = 0x80;
	out[7] = 0x80;
	out[8] = 0x05;
	out[9] = 0x21 | ((pts >> 29) & 0x0E);
	out[10] = (pts >> 22) & 0xFF;
	out[11] = 0x01 | ((pts >> 14) & 0xFE);
	out[12] = (pts >> 7) & 0xFF;
	out[13] = 0x01 | ((pts << 1) & 0xFE);
	return 14;
}

/* Stream type of a still picture file: H.264 when its first NAL unit (after the PES header, if the file has one) is
   a sequence parameter set (7) or an access unit delimiter (9); MPEG-2 otherwise. An MPEG-2 sequence header
   (00 00 01 B3) never matches: read as a NAL header, 0xB3 has the forbidden bit set. */
static int hisiPictureStreamType(const unsigned char *data, size_t len)
{
	size_t pos = 0;
	if (len >= 9 && data[0] == 0x00 && data[1] == 0x00 && data[2] == 0x01 && (data[3] >> 4) == 0xE)
		pos = 9 + data[8];
	if (pos + 4 <= len && data[pos] == 0x00 && data[pos + 1] == 0x00 && data[pos + 2] == 0x00 && data[pos + 3] == 0x01)
		pos += 4;
	else if (pos + 3 <= len && data[pos] == 0x00 && data[pos + 1] == 0x00 && data[pos + 2] == 0x01)
		pos += 3;
	else
		return VIDEO_STREAMTYPE_MPEG2;
	if (pos >= len || (data[pos] & 0x80))
		return VIDEO_STREAMTYPE_MPEG2;
	int nal_type = data[pos] & 0x1F;
	return (nal_type == 7 || nal_type == 9) ? VIDEO_STREAMTYPE_MPEG4_H264 : VIDEO_STREAMTYPE_MPEG2;
}

/* The kernel lines that tell whether the picture player has the shared memory: when the daemon reports the player
   running after VIDEO_PLAY, the driver prints HISI_KMSG_REPORT and then, in the same call, HISI_KMSG_STARTED only when
   its pointer to the shared memory is set */
#define HISI_KMSG_REPORT "yyyyyyyyyyyyyyyyy"
#define HISI_KMSG_STARTED "-->video start"

/* One record of /dev/kmsg ("<level>,<seq>,<time>,<flags>;<text>\n", maybe followed by " KEY=value" lines) moves the
   state: 0 nothing seen, 1 the report without the start line after it, 2 the start line after the report */
static int hisiKmsgStep(int state, const char *record, size_t len)
{
	const char *text = (const char *)memchr(record, ';', len);
	if (!text)
		return state;
	++text;
	size_t n = (size_t)(record + len - text);
	const char *eol = (const char *)memchr(text, '\n', n);
	if (eol)
		n = (size_t)(eol - text);
	while (n && (text[n - 1] == ' ' || text[n - 1] == '\t' || text[n - 1] == '\r'))
		--n;
	if (n == sizeof(HISI_KMSG_REPORT) - 1 && !memcmp(text, HISI_KMSG_REPORT, n))
		return 1;
	if (state == 1 && n == sizeof(HISI_KMSG_STARTED) - 1 && !memcmp(text, HISI_KMSG_STARTED, n))
		return 2;
	return state;
}

/* Reads the records written to /dev/kmsg since kmsg was moved to its end, before VIDEO_PLAY on the picture player.
   0: the driver got the report of the player without its shared memory, a write() would crash the kernel; 1 otherwise
   (the start line came, or no report came yet: then the check of /proc/vmallocinfo made before opening video0 holds) */
static int hisiPictureStarted(int kmsg)
{
	if (kmsg < 0)
		return 1;
	int state = 0;
	char record[8192];
	for (int attempt = 0; attempt < 2; ++attempt)
	{
		for (int k = 0; k < 4096; ++k)
		{
			ssize_t n = read(kmsg, record, sizeof(record));
			if (n > 0)
				state = hisiKmsgStep(state, record, (size_t)n);
			else if (!(n < 0 && errno == EPIPE)) /* EPIPE: records overwritten meanwhile, the next read goes on */
				break;
		}
		if (state != 1)
			break;
		/* both lines come from one call of the driver: when only the first one is there, look once more */
		usleep(20000);
	}
	return state != 1;
}

#endif
RESULT eTSMPEGDecoder::showSinglePic(const char *filename)
{
	if (m_decoder == 0)
	{
		eDebug("showSinglePic %s", filename);
#if defined(__sh__)
		finishShowSinglePic();
#endif
		int f = open(filename, O_RDONLY);
		if (f >= 0)
		{
			struct stat s;
			fstat(f, &s);
#if HAVE_HISILICON
			/* video0 stays open after a picture (no timer below): close the open picture first, also when it
			   belongs to another decoder instance, so that at most one picture holds video0 */
			if (hisiPictureOwner)
				hisiPictureOwner->finishShowSinglePic();
			/* source 0xff would move the video commands of the other decoder to the picture players */
			if (hisiVideoCount > (m_video ? 1 : 0))
			{
				eDebug("[eTSMPEGDecoder] %s: video runs on another decoder, picture not shown", filename);
				close(f);
				return 0;
			}
			/* without the memory the driver shares with the platform daemon (hisiEsMemoryMapped, lib/dvb/hdspazavideo.h)
			   the first write() on video0 is a kernel oops: video0 is not even opened */
			int mapped = hisiEsMemoryMapped();
			if (mapped != 1)
			{
				eWarning("[eTSMPEGDecoder] %s: %s, a write on video0 would crash the kernel; picture not shown", filename,
					mapped == 0 ? "the video driver has no memory shared with the platform daemon (its mapping failed for "
					"lack of kernel vmalloc space; a restart of the receiver brings it back)" :
					"/proc/vmallocinfo cannot be read, so the memory of the video driver cannot be checked");
				close(f);
				return 0;
			}
#endif
			if (m_video_clip_fd == -1)
				m_video_clip_fd = open("/dev/dvb/adapter0/video0", O_WRONLY);
#if HAVE_HISILICON
			if (m_video_clip_fd >= 0)
				hisiPictureOwner = this;
#endif
			if (m_video_clip_fd >= 0)
			{
				bool seq_end_avail = false;
				size_t pos=0;
				unsigned char pes_header[] = { 0x00, 0x00, 0x01, 0xE0, 0x00, 0x00, 0x80, 0x00, 0x00 };
				unsigned char seq_end[] = { 0x00, 0x00, 0x01, 0xB7 };
				/* on the heap: a large file must not overflow the stack */
				std::vector<unsigned char> iframe(s.st_size > 0 ? s.st_size : 0);
				unsigned char stuffing[8192];
#if !defined(__sh__)
				int streamtype = VIDEO_STREAMTYPE_MPEG2;
#endif
				memset(stuffing, 0, 8192);
				ssize_t rd = s.st_size >= 4 ? read(f, iframe.data(), s.st_size) : -1;
				if (rd != s.st_size)
					eDebug("[eTSMPEGDecoder] %s: short or broken picture file, not shown", filename);
				else
				{
#if HAVE_HISILICON
					/* the picture counts as open (setState then does not send it again) only when VIDEO_PLAY and every
					   write reached the driver; after a failure the next setState sends it once more */
					bool hisiSent = true;
					/* false when the driver started the picture player without its shared memory: nothing is written */
					bool hisiWrite = true;
					auto writeAll = [this, &hisiSent, &hisiWrite](const unsigned char *data, size_t len)
					{
						if (!hisiWrite)
						{
							hisiSent = false;
							return;
						}
						if (write(m_video_clip_fd, data, len) < 0)
						{
							hisiSent = false;
							eDebug("[eTSMPEGDecoder] write picture to decoder failed (%m)");
						}
					};
					streamtype = hisiPictureStreamType(iframe.data(), s.st_size);
					const unsigned char *header = pes_header;
					size_t header_len = sizeof(pes_header);
					unsigned char header_pts[14];
					if (access(HISI_PICTURE_PTS_FLAG, F_OK) == 0)
					{
						header_len = hisiPesHeaderWithPts(header_pts, 0);
						header = header_pts;
					}
					eDebug("[eTSMPEGDecoder] picture %s: stream type %d, PES header %s", filename, streamtype,
						(iframe[3] >> 4) == 0xE ? "from the file" : (header == pes_header ? "without PTS" : "with PTS"));
					/* the kernel records written from here on tell whether VIDEO_PLAY could start the picture player
					   with the shared memory (hisiPictureStarted) */
					int kmsg = open("/dev/kmsg", O_RDONLY | O_NONBLOCK | O_CLOEXEC);
					if (kmsg >= 0 && lseek(kmsg, 0, SEEK_END) < 0)
					{
						close(kmsg);
						kmsg = -1;
					}
					/* video0 and audio0 share one player here: source 0xff puts the picture on the separate
					   picture player, source MEMORY would rebuild the shared player without audio */
					if (ioctl(m_video_clip_fd, VIDEO_SELECT_SOURCE, 0xff) < 0)
						eDebug("VIDEO_SELECT_SOURCE 0xff (picture player) failed (%m)");
#else
					auto writeAll = [this](const unsigned char *data, size_t len)
					{
						if (write(m_video_clip_fd, data, len) < 0)
							eDebug("[eTSMPEGDecoder] write picture to decoder failed (%m)");
					};
					if (ioctl(m_video_clip_fd, VIDEO_SELECT_SOURCE, VIDEO_SOURCE_MEMORY) < 0)
						eDebug("VIDEO_SELECT_SOURCE MEMORY failed (%m)");
#endif
#if !defined(__sh__)
					if (ioctl(m_video_clip_fd, VIDEO_SET_STREAMTYPE, streamtype) < 0)
						eDebug("VIDEO_SET_STREAMTYPE failed(%m)");
#endif
#if HAVE_HISILICON
					if (ioctl(m_video_clip_fd, VIDEO_PLAY) < 0)
					{
						hisiSent = false;
						eDebug("VIDEO_PLAY failed (%m)");
					}
#else
					if (ioctl(m_video_clip_fd, VIDEO_PLAY) < 0)
						eDebug("VIDEO_PLAY failed (%m)");
#endif
					if (ioctl(m_video_clip_fd, VIDEO_CONTINUE) < 0)
						eDebug("video: VIDEO_CONTINUE: %m");
					if (ioctl(m_video_clip_fd, VIDEO_CLEAR_BUFFER) < 0)
						eDebug("video: VIDEO_CLEAR_BUFFER: %m");
#if HAVE_HISILICON
					/* the last check before the first write(): did the driver have its shared memory when the daemon
					   reported the picture player running? */
					hisiWrite = hisiPictureStarted(kmsg);
					if (kmsg >= 0)
						close(kmsg);
					if (!hisiWrite)
						eWarning("[eTSMPEGDecoder] %s: the video driver started the picture player without the memory it "
							"shares with the platform daemon, a write on video0 would crash the kernel; picture not written",
							filename);
#endif
#ifdef HAVE_DREAMBOX_MESON
					/* Dreambox One/Two: the meson64 decoder refuses PES writes on video0; the picture goes in as one
					   elementary stream frame with VIDEO_SET_FRAME (a PES header of the file is left out), with the
					   sequence end when the file has none and the stuffing after it, as on the other receivers */
					(void)writeAll;
					(void)pos;
					(void)seq_end_avail;
					(void)pes_header;
					{
						size_t es = hdsdreammeson::inceputEs(iframe.data(), s.st_size);
						std::vector<unsigned char> cadru(iframe.begin() + es, iframe.end());
						if (!hdsdreammeson::areSfarsitSecventa(cadru.data(), cadru.size()))
							cadru.insert(cadru.end(), seq_end, seq_end + sizeof(seq_end));
						cadru.insert(cadru.end(), stuffing, stuffing + sizeof(stuffing));
						int fd = m_video_clip_fd;
						int ultima = 0;
						bool bun = hdsdreammeson::trimiteCadru(cadru.data(), cadru.size(),
							[fd, &ultima](hdsdreammeson::CadruVideo &c, int &eroare) -> long {
								long r = ::ioctl(fd, HDS_DREAM_VIDEO_SET_FRAME, &c);
								eroare = r < 0 ? errno : 0;
								ultima = eroare;
								return r;
							},
							[] { usleep(5000); }, 50,
#ifdef HAVE_HDS_AMLOGIC
							-1 /* GT Media: without PTS, tsync clock remains on the audio PCR */
#else
							0
#endif
							);
						if (!bun)
						{
							hdsjdecodor::eroare("video", 0, "VIDEO_SET_FRAME (poza)", ultima);
							eDebug("[eTSMPEGDecoder] picture %s: VIDEO_SET_FRAME failed (%d)", filename, ultima);
						}
					}
#else
					while(pos <= (size_t)(s.st_size-4) && !(seq_end_avail = (!iframe[pos] && !iframe[pos+1] && iframe[pos+2] == 1 && iframe[pos+3] == 0xB7)))
						++pos;
					if ((iframe[3] >> 4) != 0xE) // no pes header
#if HAVE_HISILICON
						writeAll(header, header_len);
#else
						writeAll(pes_header, sizeof(pes_header));
#endif
					else
						iframe[4] = iframe[5] = 0x00;
					writeAll(iframe.data(), s.st_size);
					if (!seq_end_avail)
						writeAll(seq_end, sizeof(seq_end));
					writeAll(stuffing, 8192);
#endif
#if HAVE_HISILICON
					/* no timer here: the picture stays on the picture player until it is closed by the next
					   picture, by the start of real video on any decoder or by the destructor (finishShowSinglePic) */
					if (hisiSent)
						hisiPictureFile = filename;
					else if (!hisiWrite)
						finishShowSinglePic(); /* picture player stopped and video0 closed; ioctls are safe there */
					else
						eDebug("[eTSMPEGDecoder] picture %s not fully sent, the next state change sends it again", filename);
#else
#if !defined(__sh__)
					m_showSinglePicTimer->start(150, true);
#endif
#endif
				}
#if HAVE_HISILICON
				/* nothing was sent for a short or broken file: close video0 without any command, so that no later
				   VIDEO_STOP goes out with source demux, which would reach the player that carries the audio */
				if (rd != s.st_size)
				{
					close(m_video_clip_fd);
					m_video_clip_fd = -1;
					hisiPictureOwner = NULL;
					hisiPictureFile.clear();
				}
#endif
			}
			close(f);
		}
		else
		{
			eDebug("couldnt open %s", filename);
			return -1;
		}
	}
	else
	{
		eDebug("only show single pics on first decoder");
		return -1;
	}
	return 0;
}

void eTSMPEGDecoder::finishShowSinglePic()
{
	if (m_video_clip_fd >= 0)
	{
		if (ioctl(m_video_clip_fd, VIDEO_STOP, 0) < 0)
			eDebug("VIDEO_STOP failed (%m)");
		if (ioctl(m_video_clip_fd, VIDEO_SELECT_SOURCE, VIDEO_SOURCE_DEMUX) < 0)
				eDebug("VIDEO_SELECT_SOURCE DEMUX failed (%m)");
		close(m_video_clip_fd);
		m_video_clip_fd = -1;
	}
#if HAVE_HISILICON
	if (hisiPictureOwner == this)
	{
		hisiPictureOwner = NULL;
		hisiPictureFile.clear();
	}
#endif
}

RESULT eTSMPEGDecoder::connectVideoEvent(const sigc::slot<void(struct videoEvent)> &event, ePtr<eConnection> &conn)
{
	conn = new eConnection(this, m_video_event.connect(event));
	return 0;
}

void eTSMPEGDecoder::video_event(struct videoEvent event)
{
	/* emit */ m_video_event(event);
}

int eTSMPEGDecoder::getVideoWidth()
{
	if (m_video)
		return m_video->getWidth();
#if HAVE_HDS_PCDEC
	if (m_hds_pc && hdsPcVideoWidth() > 0)
		return hdsPcVideoWidth();
#endif
	return -1;
}

int eTSMPEGDecoder::getVideoHeight()
{
	if (m_video)
		return m_video->getHeight();
#if HAVE_HDS_PCDEC
	if (m_hds_pc && hdsPcVideoHeight() > 0)
		return hdsPcVideoHeight();
#endif
	return -1;
}

int eTSMPEGDecoder::getVideoProgressive()
{
	if (m_video)
		return m_video->getProgressive();
#if HAVE_HDS_PCDEC
	if (m_hds_pc && hdsPcVideoWidth() > 0)
		return 1;
#endif
	return -1;
}

int eTSMPEGDecoder::getVideoFrameRate()
{
	if (m_video)
		return m_video->getFrameRate();
	return -1;
}

int eTSMPEGDecoder::getVideoAspect()
{
	if (m_video)
		return m_video->getAspect();
	return -1;
}

int eTSMPEGDecoder::getVideoGamma()
{
	if (m_video)
		return m_video->getGamma();
	return -1;
}
