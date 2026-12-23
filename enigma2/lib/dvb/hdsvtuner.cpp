/*
 * hdsvtuner.cpp: vtuner bridge, eDVBUsbAdapter (DVB tuners on USB in Tuner settings and while watching).
 *
 * Dupa enigma2 OE-Alliance, lib/dvb/dvb.cpp (eDVBUsbAdapter, vtunerPump; GPL-2.0, autorii enigma2).
 * Modificat de moneasoftware.com si hdsatelit.com, 2026:
 *  - USB tuners are remembered in the bridge map and in /tmp/hds_tunere_usb (not by the "VTUNER" string from nim_sockets);
 *  - the pump thread (poll) stops itself when the stick disappears and closes its demux, so that the USB disconnection finishes;
 *  - parts without enigma2 are in hdsvtuner.h, tested on PC;
 *  - ATS0612A (06.12.2026, SF8008 with HVR-950Q, ATSC: search worked, watching gave black): on the vtunerc 1.x driver of
 *    HiSilicon boards the pump gives the board the entire stick stream as long as the board requests something and the USB
 *    tuner is open (why: lib/dvb/hdsvtunerflux.h); writes only full packets, in small chunks; a failed write no longer stops the
 *    pump; vtuner messages are read even while the stick demux is missing; the log says where the data stops.
 *
 * How it works: the stick has /dev/dvb/adapterN with frontend0 and demux0. The bridge opens the first available /dev/misc/vtunerK
 * of the tuner and tells it the name, type, FE_INFO, systems, and adapter; the vtuner driver creates a virtual frontend on adapter0.
 * When searching for adapter0 frontends (eDVBAdapterLinux), the virtual frontend receives the USB frontend as a device (mappedFrontendName
 * map), so enigma2 tunes the stick directly, and the tuner demux receives the virtual frontend as a source. The vtunerPump
 * thread listens for which PIDs the tuner requests (MSG_PIDLIST), puts them on the stick's demux, and moves the TS stream from it
 * into the vtuner.
 */
#include <lib/base/eerror.h>
#include <lib/dvb/dvb.h>
#include <lib/dvb/hdsvtuner.h>
#include <lib/dvb/hdsvtunerflux.h>

#include <linux/ioctl.h>
#include <linux/dvb/frontend.h>
#include <linux/dvb/dmx.h>

#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <poll.h>
#include <time.h>

/* The ioctl numbers of the vtuner drivers are in lib/dvb/hdsvtuner.h (comenziVtuner, RTL2012A). */

#define MSG_PIDLIST            14

/* RTL2012A: the commands of this receiver's vtuner driver (lib/dvb/hdsvtuner.h comenziVtuner); the Dreambox One/Two
   aml_vtuner speaks the plain 1..8 protocol even on ARM. HAVE_HDS_DREAM_VTUNER (configure.ac) is set on dreamone and
   dreamtwo only: HAVE_DREAMBOX_MESON also covers the GT Media boards, whose vtuner is another driver. */
#if defined(HAVE_HDS_DREAM_VTUNER) && HAVE_HDS_DREAM_VTUNER
static const hdsvtuner::Comenzi s_vt = hdsvtuner::comenziVtuner(true, false);
#else
static const hdsvtuner::Comenzi s_vt = hdsvtuner::comenziVtuner(false, _IOC_NONE > 0);
#endif

std::map<std::string, std::string> eDVBAdapterLinux::mappedFrontendName;
std::vector<hdsvtuner::Legatura> eDVBUsbAdapter::s_legaturi;
std::vector<eDVBUsbAdapter *> eDVBUsbAdapter::s_adaptoare;

bool eDVBAdapterLinux::isusb(int nr)
{
	return hdsvtuner::esteUsb("", nr);
}

static ssize_t hdsCitesteO(int fd, void *buf, size_t n)
{
	ssize_t r;
	do
		r = ::read(fd, buf, n);
	while (r < 0 && errno == EINTR);
	return r;
}

static ssize_t hdsScrieTot(int fd, const unsigned char *buf, size_t n)
{
	size_t scris = 0;
	while (scris < n)
	{
		ssize_t r = ::write(fd, buf + scris, n - scris);
		if (r < 0)
		{
			if (errno == EINTR)
				continue;
			return -1;
		}
		if (r == 0)
			return scris;
		scris += r;
	}
	return scris;
}

/* ATS0612A: pump clock, in ms (monotonic) */
static long long hdsCeasMs()
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return (long long)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* ATS0612A: "TS data" from /proc/vtuner<N> (vtunerc 1.x: bytes received by the tuner demux linked to the vtuner); -1 without file */
static long long hdsTsDataVtuner(int vtunerid)
{
	char cale[64];
	snprintf(cale, sizeof(cale), "/proc/vtuner%d", vtunerid);
	int fd = ::open(cale, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return -1;
	char text[1024];
	ssize_t n = hdsCitesteO(fd, text, sizeof(text) - 1);
	::close(fd);
	if (n <= 0)
		return -1;
	text[n] = 0;
	return hdsvtuner::tsDataDinProc(text);
}

DEFINE_REF(eDVBUsbAdapter);

/* Probe read-only before opening frontend0 for writing. Starting the first
   frontend's worker can delay a second open on shared DVB adapters. */
static std::string hdsProbeSatellite(int nr)
{
	char path[80];
	snprintf(path, sizeof(path), "/dev/dvb/adapter%d/frontend1", nr);
	int fd = ::open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
	if (fd < 0)
		return "";
	dtv_property prop = {};
	prop.cmd = DTV_ENUM_DELSYS;
	dtv_properties props = {};
	props.num = 1;
	props.props = &prop;
	int result = ::ioctl(fd, FE_GET_PROPERTY, &props);
	::close(fd);
	if (result < 0 || prop.u.buffer.len > sizeof(prop.u.buffer.data))
		return "";
	for (unsigned int i = 0; i < prop.u.buffer.len; ++i)
		if (prop.u.buffer.data[i] == SYS_DVBS2)
			return path;
	return "";
}

eDVBUsbAdapter::eDVBUsbAdapter(int nr)
	: eDVBAdapterLinux(nr, false), m_running(false), m_pumpThread(0), m_pumpStarted(false), m_demuxFd(-1), m_vtunerFd(-1),
	m_vtunerId(-1), m_fluxIntreg(false), m_tunerDeschis(false)
{
	m_pipeFd[0] = m_pipeFd[1] = -1;
	memset(m_pidList, 0xff, sizeof(m_pidList));

	struct dvb_frontend_info fe_info;
	memset(&fe_info, 0, sizeof(fe_info));
	struct dtv_property prop[1];
	memset(prop, 0, sizeof(prop));
	struct dtv_properties props;
	memset(&props, 0, sizeof(props));
	char filename[256];
	char name[128] = {0};
	int vtunerid = nr - 1;
	const char *type = 0;

	/* the virtual frontend that the vtuner will create: the next free index on adapter0 */
	int virtual_fe = hdsvtuner::numaraFrontenduri("", 0);
	snprintf(filename, sizeof(filename), "/dev/dvb/adapter0/frontend%d", virtual_fe);
	m_virtualFrontendName = filename;

	/* stick name */
	snprintf(filename, sizeof(filename), "/sys/class/dvb/dvb%d.frontend0/device/product", nr);
	int file = ::open(filename, O_RDONLY | O_CLOEXEC);
	if (file < 0)
	{
		snprintf(filename, sizeof(filename), "/sys/class/dvb/dvb%d.frontend0/device/manufacturer", nr);
		file = ::open(filename, O_RDONLY | O_CLOEXEC);
	}
	if (file >= 0)
	{
		ssize_t len = hdsCitesteO(file, name, sizeof(name) - 1);
		name[len > 0 ? len : 0] = 0;
		::close(file);
	}

	/* Two inputs but only one transport stream, e.g. TBS5580. */
	if (hdsvtuner::frontendExista("", nr, 1) && !hdsvtuner::frontendExista("", nr, 2))
	{
		snprintf(filename, sizeof(filename), "/dev/dvb/adapter%d/demux1", nr);
		if (::access(filename, F_OK) < 0)
			m_usbSatelliteName = hdsProbeSatellite(nr);
	}
	snprintf(filename, sizeof(filename), "/dev/dvb/adapter%d/frontend0", nr);
	int frontend = ::open(filename, O_RDWR | O_CLOEXEC);
	if (frontend < 0)
	{
		eWarning("[eDVBUsbAdapter] adapter%d: frontend0 nu se deschide (%m)", nr);
		return;
	}
	if (::ioctl(frontend, FE_GET_INFO, &fe_info) < 0)
	{
		eWarning("[eDVBUsbAdapter] adapter%d: FE_GET_INFO (%m)", nr);
		::close(frontend);
		return;
	}
	prop[0].cmd = DTV_ENUM_DELSYS;
	props.num = 1;
	props.props = prop;
	if (::ioctl(frontend, FE_GET_PROPERTY, &props) < 0)
	{
		eDebug("[eDVBUsbAdapter] adapter%d: DTV_ENUM_DELSYS (%m)", nr);
		prop[0].u.buffer.len = 0;
	}
	::close(frontend);
	m_usbFrontendName = filename;

	std::string nume = hdsvtuner::curataNume(name);
	if (nume.empty())
	{
		char din_info[sizeof(fe_info.name) + 1];
		memcpy(din_info, fe_info.name, sizeof(fe_info.name));
		din_info[sizeof(fe_info.name)] = 0;
		nume = hdsvtuner::curataNume(din_info);
	}
	if (nume.empty())
		nume = "USB frontend";

	type = hdsvtuner::tipVtuner(fe_info.type, (fe_info.caps & FE_CAN_2G_MODULATION) != 0,
		prop[0].u.buffer.data, prop[0].u.buffer.len < sizeof(prop[0].u.buffer.data) ?
		prop[0].u.buffer.len : sizeof(prop[0].u.buffer.data));
	if (!type)
	{
		eWarning("[eDVBUsbAdapter] adapter%d: tipul 0x%x nu e suportat", nr, fe_info.type);
		return;
	}

	snprintf(filename, sizeof(filename), "/dev/dvb/adapter%d/demux0", nr);
	m_demuxFd = ::open(filename, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
	if (m_demuxFd < 0)
	{
		eWarning("[eDVBUsbAdapter] adapter%d: demux0 nu se deschide (%m)", nr);
		return;
	}

	while (m_vtunerFd < 0 && vtunerid >= 0)
	{
		snprintf(filename, sizeof(filename), "/dev/misc/vtuner%d", vtunerid);
		if (::access(filename, F_OK) < 0)
			break;
		m_vtunerFd = ::open(filename, O_RDWR | O_CLOEXEC);
		if (m_vtunerFd < 0)
			vtunerid++;
	}
	if (m_vtunerFd < 0)
	{
		eWarning("[eDVBUsbAdapter] adapter%d (%s): placa nu are vtuner liber (/dev/misc/vtuner%d); tunerul USB nu se poate folosi",
			nr, nume.c_str(), vtunerid);
		::close(m_demuxFd);
		m_demuxFd = -1;
		return;
	}

	eDebug("[eDVBUsbAdapter] adapter%d/frontend0 (%s, %s) legat de vtuner%d, frontend virtual %s",
		nr, nume.c_str(), type, vtunerid, m_virtualFrontendName.c_str());

	/* ATS0612A: vtunerc 1.x (HiSilicon tuners; creates /proc/vtuner<N>): its PID table can remain full or with old
	   PIDs (lib/dvb/hdsvtunerflux.h), so the tuner receives the entire stick stream and chooses the PIDs itself */
	m_vtunerId = vtunerid;
	{
		char proc[64];
		snprintf(proc, sizeof(proc), "/proc/vtuner%d", vtunerid);
#if defined(HAVE_HISILICON) && HAVE_HISILICON
		m_fluxIntreg = true;
#else
		m_fluxIntreg = hdsvtuner::existaCale(proc);
#endif
		eDebug("[eDVBUsbAdapter] adapter%d: %s", nr, m_fluxIntreg ?
			"placa primeste tot fluxul stickului cat timp cere ceva si tunerul e deschis (vtunerc 1.x)" :
			"placa primeste numai PID-urile cerute");
	}

	/* RTL2012A: the strings are whole buffers of TEXT_VTUNER bytes: the Dreambox driver copies 31 bytes whatever the length */
	char nume_ioctl[128];
	snprintf(nume_ioctl, sizeof(nume_ioctl), "%s", nume.c_str());
	char tip_ioctl[hdsvtuner::TEXT_VTUNER] = {0};
	snprintf(tip_ioctl, sizeof(tip_ioctl), "%s", type);
	char iesiri_ioctl[hdsvtuner::TEXT_VTUNER] = "no";
	int rez_nume = ::ioctl(m_vtunerFd, s_vt.set_name, nume_ioctl);
	int rez_tip = ::ioctl(m_vtunerFd, s_vt.set_type, tip_ioctl);
	int rez_info = ::ioctl(m_vtunerFd, s_vt.set_fe_info, &fe_info);
	if (prop[0].u.buffer.len > 0 && s_vt.set_delsys >= 0)
		::ioctl(m_vtunerFd, s_vt.set_delsys, prop[0].u.buffer.data);
	::ioctl(m_vtunerFd, s_vt.set_has_outputs, iesiri_ioctl);
	if (s_vt.set_adapter >= 0)
		::ioctl(m_vtunerFd, s_vt.set_adapter, nr);
	if (rez_nume < 0 || rez_tip < 0 || rez_info < 0)
		eWarning("[eDVBUsbAdapter] vtuner%d: driverul a refuzat numele/tipul/FE_INFO (%d/%d/%d, %m)%s", vtunerid,
			rez_nume, rez_tip, rez_info, s_vt.dream ? " (protocol Dreambox)" : "");

	if ((m_usbSatelliteName.empty() ? ::pipe(m_pipeFd) :
		::socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, m_pipeFd)) == -1)
	{
		eWarning("[eDVBUsbAdapter] pipe (%m)");
		m_pipeFd[0] = m_pipeFd[1] = -1;
		::close(m_vtunerFd);
		m_vtunerFd = -1;
		::close(m_demuxFd);
		m_demuxFd = -1;
		return;
	}

	mappedFrontendName[m_virtualFrontendName] = m_usbFrontendName;
	hdsvtuner::Legatura legatura;
	legatura.virtual_fe = virtual_fe;
	legatura.usb = m_usbFrontendName;
	legatura.nume = nume;
	legatura.sisteme = hdsvtuner::textSisteme(prop[0].u.buffer.data,
		prop[0].u.buffer.len < sizeof(prop[0].u.buffer.data) ? prop[0].u.buffer.len : sizeof(prop[0].u.buffer.data), type);
	if (!m_usbSatelliteName.empty() && (fe_info.type == FE_OFDM || fe_info.type == FE_QAM)
		&& legatura.sisteme.find("DVB-S") == std::string::npos)
	{
		legatura.satellite = m_usbSatelliteName;
		legatura.sisteme += ",DVB-S,DVB-S2";
		eDebug("[eDVBUsbAdapter] %s shares vtuner%d with %s", m_usbSatelliteName.c_str(), vtunerid, m_usbFrontendName.c_str());
	}
	else
		m_usbSatelliteName.clear();
	s_legaturi.push_back(legatura);
	s_adaptoare.push_back(this);

	m_running = true;
	if (pthread_create(&m_pumpThread, NULL, threadproc, (void*)this) == 0)
		m_pumpStarted = true;
	else
	{
		m_running = false;
		eWarning("[eDVBUsbAdapter] firul pompei nu porneste (%m)");
	}
}

eDVBUsbAdapter::~eDVBUsbAdapter()
{
	for (size_t i = 0; i < s_adaptoare.size(); ++i)
		if (s_adaptoare[i] == this)
		{
			/* The two lists are populated together after a successful bind. */
			s_legaturi.erase(s_legaturi.begin() + i);
			mappedFrontendName.erase(m_virtualFrontendName);
			s_adaptoare.erase(s_adaptoare.begin() + i);
			break;
		}
	m_running = false;
	if (m_pipeFd[1] >= 0 && !m_usbSatelliteName.empty())
		::shutdown(m_pipeFd[1], SHUT_WR); // Keep the read side alive for a pending acknowledgement.
	else if (m_pipeFd[1] >= 0)
	{
		::close(m_pipeFd[1]);
		m_pipeFd[1] = -1;
	}
	if (m_pumpStarted)
		pthread_join(m_pumpThread, NULL);
	if (m_pipeFd[1] >= 0)
		::close(m_pipeFd[1]);
	if (m_pipeFd[0] >= 0)
		::close(m_pipeFd[0]);
	if (m_vtunerFd >= 0)
		::close(m_vtunerFd);
	if (m_demuxFd >= 0)
		::close(m_demuxFd);
}

void *eDVBUsbAdapter::threadproc(void *arg)
{
	eDVBUsbAdapter *user = (eDVBUsbAdapter*)arg;
	return user->vtunerPump();
}

void *eDVBUsbAdapter::vtunerPump()
{
	/* on PIDs: how many PIDs the filter on the stick's demux has; with full stream: 1 = filter on 0x2000 enabled */
	int pidcount = 0;
	if (m_vtunerFd < 0 || m_pipeFd[0] < 0)
		return NULL;

	/* RTL2012A: room for the Dreambox format too (MSG_PIDLIST with 36 slots, frontend messages of 80 bytes) */
	struct vtuner_message
	{
		int type;
		unsigned short int pidlist[hdsvtuner::PIDURI_DREAM];
		unsigned char pad[64]; /* the driver can copy more than we know: extra space */
	};
	bool piduri_peste = false;           /* RTL2012A: the Dreambox list asked more PIDs than the pump keeps (logged once) */

#define DEMUX_BUFFER_SIZE (16 * 1024 * 188) /* 3 MB */
	if (m_demuxFd >= 0)
		::ioctl(m_demuxFd, DMX_SET_BUFFER_SIZE, DEMUX_BUFFER_SIZE);

	std::vector<unsigned short> scoase, puse;
	hdsvtuner::Sanatate san;
	size_t rest = 0;                     /* bytes of an unfinished packet, at the beginning of m_buffer */
	long long redeschide_ms = 0;         /* when the stick's demux is retried after it has disappeared */
	long long eroare_scriere_ms = -100000; /* last log line for a failed write (at most one per 10 s) */
	bool tabel_plin = false;
	bool paused = false;

	/* all PIDs from m_pidList on the stick's demux, from zero (PID pump) */
	auto punePiduri = [&]() {
		pidcount = 0;
		for (int i = 0; i < hdsvtuner::PIDURI; ++i)
		{
			unsigned short pid = m_pidList[i];
			if (pid > 0x2000)
				continue;
			if (pidcount)
			{
				if (::ioctl(m_demuxFd, DMX_ADD_PID, &pid) >= 0)
					++pidcount;
			}
			else
			{
				struct dmx_pes_filter_params filter;
				memset(&filter, 0, sizeof(filter));
				filter.pid = pid;
				filter.input = DMX_IN_FRONTEND;
				filter.output = DMX_OUT_TSDEMUX_TAP;
				filter.pes_type = DMX_PES_OTHER;
				if (::ioctl(m_demuxFd, DMX_SET_PES_FILTER, &filter) >= 0 && ::ioctl(m_demuxFd, DMX_START) >= 0)
					pidcount = 1;
			}
		}
	};

	/* entire stick stream: filter on 0x2000 from zero; false = refused */
	auto pornesteTot = [&]() -> bool {
		struct dmx_pes_filter_params filter;
		memset(&filter, 0, sizeof(filter));
		filter.pid = hdsvtuner::PID_TOT_FLUXUL;
		filter.input = DMX_IN_FRONTEND;
		filter.output = DMX_OUT_TSDEMUX_TAP;
		filter.pes_type = DMX_PES_OTHER;
		return ::ioctl(m_demuxFd, DMX_SET_PES_FILTER, &filter) >= 0 && ::ioctl(m_demuxFd, DMX_START) >= 0;
	};

	/* the full stream starts when the tuner requests something and enigma2 keeps the USB tuner open, it stops when one is missing */
	auto aplicaFluxIntreg = [&](long long acum) {
		if (paused || !m_fluxIntreg || m_demuxFd < 0)
			return;
		bool cereri = hdsvtuner::areCereri(m_pidList, hdsvtuner::PIDURI);
		bool deschis = m_tunerDeschis.load();
		hdsvtuner::Actiune actiune = hdsvtuner::actiuneFluxIntreg(pidcount > 0, cereri, deschis);
		if (actiune == hdsvtuner::PORNESTE)
		{
			if (pornesteTot())
			{
				pidcount = 1;
				rest = 0;
				san.porneste(acum);
				san.proc_ts_data = hdsTsDataVtuner(m_vtunerId);
				san.scris_la_proc = san.scris;
				eDebug("[eDVBUsbAdapter] %s: tot fluxul stickului spre placa (placa cere %s)", m_usbFrontendName.c_str(),
					hdsvtuner::textPiduri(m_pidList, hdsvtuner::PIDURI).c_str());
			}
			else
			{
				eWarning("[eDVBUsbAdapter] %s: fluxul intreg (PID 0x2000) refuzat de demuxul stickului (%m); trec pe PID-urile cerute",
					m_usbFrontendName.c_str());
				m_fluxIntreg = false;
				punePiduri();
			}
		}
		else if (actiune == hdsvtuner::OPRESTE)
		{
			::ioctl(m_demuxFd, DMX_STOP);
			pidcount = 0;
			san.opreste();
			eDebug("[eDVBUsbAdapter] %s: fluxul stickului oprit (%s); citit %llu, scris %llu, aruncat %llu octeti",
				m_usbFrontendName.c_str(), cereri ? "tunerul USB inchis" : "placa nu mai cere nimic",
				san.citit, san.scris, san.aruncat);
		}
	};

	while (m_running)
	{
		long long acum = hdsCeasMs();
		if (m_demuxFd < 0 && acum >= redeschide_ms)
		{
			std::string demuxName = m_usbFrontendName.substr(0, m_usbFrontendName.rfind('/')) + "/demux0";
			m_demuxFd = ::open(demuxName.c_str(), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
			if (m_demuxFd < 0)
				redeschide_ms = acum + 1000;
			else
			{
				::ioctl(m_demuxFd, DMX_SET_BUFFER_SIZE, DEMUX_BUFFER_SIZE);
				pidcount = 0;
				rest = 0;
				san.opreste();
				/* Restore every PID still requested by the virtual frontend, even without a new MSG_PIDLIST. */
				if (!paused && !m_fluxIntreg)
					punePiduri();
				eDebug("[eDVBUsbAdapter] %s: USB demux reopened, %d PID filters restored", m_usbFrontendName.c_str(), pidcount);
			}
		}
		aplicaFluxIntreg(acum);

		/* vtuner messages are read even without the stick's demux: an unread MSG_PIDLIST holds the driver semaphore, and
		   the next DMX_START/DMX_STOP on the tuner's demux would block in the kernel */
		struct pollfd pfd[3];
		pfd[0].fd = m_pipeFd[0];
		pfd[0].events = POLLIN;
		pfd[1].fd = m_vtunerFd;
		pfd[1].events = POLLPRI;        /* tuner requests (MSG_PIDLIST) */
		pfd[2].fd = m_demuxFd;
		pfd[2].events = paused ? 0 : POLLIN;
		pfd[0].revents = pfd[1].revents = pfd[2].revents = 0;
		int numar = m_demuxFd >= 0 ? 3 : 2;
		int asteptare = -1;
		if (m_demuxFd < 0)
			asteptare = redeschide_ms > acum ? (int)(redeschide_ms - acum) : 0;
		else if (m_fluxIntreg)
			asteptare = 500;            /* tuner open/closed status and stream health are checked even without events */
		int gata = ::poll(pfd, numar, asteptare);
		if (gata < 0)
		{
			if (errno == EINTR)
				continue;
			eWarning("[eDVBUsbAdapter] %s: poll (%m), pompa se opreste", m_usbFrontendName.c_str());
			break;
		}
		/* The shared USB demux starts the stream on the currently awake
		   frontend. Stop it before changing inputs, retaining the PID list. */
		if (pfd[0].revents == POLLIN)
		{
			unsigned char cmd;
			if (hdsCitesteO(m_pipeFd[0], &cmd, 1) == 1)
			{
				if (!cmd)
				{
					paused = true;
					if (m_demuxFd >= 0 && pidcount)
						::ioctl(m_demuxFd, DMX_STOP);
					pidcount = 0;
					rest = 0;
					san.opreste();
					hdsScrieTot(m_pipeFd[0], &cmd, 1);
				}
				else if (paused)
				{
					paused = false;
					if (!m_fluxIntreg && m_demuxFd >= 0)
						punePiduri();
				}
				continue;
			}
		}
		if (pfd[0].revents)
			break; /* stop requested (destructor closed the write end) */
		if (pfd[1].revents & (POLLERR | POLLHUP | POLLNVAL))
		{
			eWarning("[eDVBUsbAdapter] %s: vtuner raspunde cu eroare (0x%x), pompa se opreste", m_usbFrontendName.c_str(),
				pfd[1].revents);
			break;
		}
		/* stick removed or detached from driver: dvb-core (dmxdev) only gives POLLERR, no POLLIN, and non-blocking read
		   gives EAGAIN; with POLLERR and POLLIN it is only buffer overflow (read gives EOVERFLOW, it continues) */
		if (numar == 3 && ((pfd[2].revents & (POLLHUP | POLLNVAL)) || ((pfd[2].revents & POLLERR) && !(pfd[2].revents & POLLIN))))
		{
			eWarning("[eDVBUsbAdapter] %s: USB demux removed (0x%x), waiting for its return", m_usbFrontendName.c_str(), pfd[2].revents);
			::close(m_demuxFd);
			m_demuxFd = -1;
			pidcount = 0;
			san.opreste();
			redeschide_ms = hdsCeasMs() + 1000;
			continue;
		}
		if (pfd[1].revents & POLLPRI)
		{
			struct vtuner_message message;
			memset(&message, 0, sizeof(message));
			memset(message.pidlist, 0xff, sizeof(message.pidlist));
			message.type = -1;
			int rez_mesaj = ::ioctl(m_vtunerFd, s_vt.get_message, &message);
			hdsvtuner::FelMesaj fel = hdsvtuner::felMesaj(rez_mesaj, message.type, s_vt.dream, MSG_PIDLIST);
			if (fel == hdsvtuner::MESAJ_NIMIC && rez_mesaj < 0 && s_vt.dream)
				usleep(20000); /* RTL2012A: Dreambox: a refused GET_MESSAGE leaves POLLPRI set; do not spin on it */
			else if (fel == hdsvtuner::MESAJ_RASPUNDE)
			{
				/* RTL2012A: Dreambox: a frontend message for the virtual frontend (enigma2 tunes the stick itself) is
				   answered at once, so it does not hold back MSG_PIDLIST for its 2.5 s timeout */
				::ioctl(m_vtunerFd, s_vt.set_response, &message);
			}
			else if (fel == hdsvtuner::MESAJ_PIDURI && s_vt.dream)
			{
				unsigned short compact[hdsvtuner::PIDURI];
				int cerute = hdsvtuner::compacteazaPiduri(message.pidlist, hdsvtuner::PIDURI_DREAM, compact);
				if (cerute > hdsvtuner::PIDURI && !piduri_peste)
					eWarning("[eDVBUsbAdapter] %s: placa cere %d PID-uri, pompa tine %d", m_usbFrontendName.c_str(), cerute,
						(int)hdsvtuner::PIDURI);
				piduri_peste = cerute > hdsvtuner::PIDURI;
				memset(message.pidlist, 0xff, sizeof(message.pidlist));
				memcpy(message.pidlist, compact, sizeof(compact));
			}

			if (fel == hdsvtuner::MESAJ_PIDURI)
			{
				if (memcmp(m_pidList, message.pidlist, sizeof(m_pidList)))
				{
					eDebug("[eDVBUsbAdapter] %s: placa cere %s", m_usbFrontendName.c_str(),
						hdsvtuner::textPiduri(message.pidlist, hdsvtuner::PIDURI).c_str());
					bool plin = hdsvtuner::numarCereri(message.pidlist, hdsvtuner::PIDURI) >= hdsvtuner::PIDURI;
					if (plin && !tabel_plin)
						eWarning("[eDVBUsbAdapter] %s: tabelul de PID-uri al vtuner-ului e plin (%d); un PID nou nu mai intra%s",
							m_usbFrontendName.c_str(), (int)hdsvtuner::PIDURI,
							m_fluxIntreg ? ", dar placa primeste tot fluxul" : "");
					tabel_plin = plin;
				}
				if (!paused && !m_fluxIntreg && m_demuxFd >= 0)
				{
					hdsvtuner::schimbariPid(m_pidList, message.pidlist, scoase, puse);
					for (size_t i = 0; i < scoase.size(); ++i)
					{
						if (pidcount > 1)
						{
							::ioctl(m_demuxFd, DMX_REMOVE_PID, &scoase[i]);
							pidcount--;
						}
						else if (pidcount == 1)
						{
							::ioctl(m_demuxFd, DMX_STOP);
							pidcount = 0;
						}
					}
					for (size_t i = 0; i < puse.size(); ++i)
					{
						if (pidcount)
						{
							::ioctl(m_demuxFd, DMX_ADD_PID, &puse[i]);
							pidcount++;
						}
						else
						{
							struct dmx_pes_filter_params filter;
							memset(&filter, 0, sizeof(filter));
							filter.input = DMX_IN_FRONTEND;
							filter.flags = 0;
							filter.pid = puse[i];
							filter.output = DMX_OUT_TSDEMUX_TAP;
							filter.pes_type = DMX_PES_OTHER;
							if (::ioctl(m_demuxFd, DMX_SET_PES_FILTER, &filter) >= 0 && ::ioctl(m_demuxFd, DMX_START) >= 0)
								pidcount = 1;
						}
					}
				}
				/* without the stick's demux, only the request is remembered: it is applied upon reopening */
				memcpy(m_pidList, message.pidlist, sizeof(m_pidList));
				aplicaFluxIntreg(hdsCeasMs());
			}
		}
		if (!paused && numar == 3 && m_demuxFd >= 0 && (pfd[2].revents & (POLLIN | POLLERR)))
		{
			ssize_t size = hdsCitesteO(m_demuxFd, m_buffer + rest, sizeof(m_buffer) - rest);
			if (size > 0)
			{
				long long t = hdsCeasMs();
				if (san.date(t, size))
					eDebug("[eDVBUsbAdapter] %s: primul TS de pe stick la %lld ms dupa pornirea fluxului", m_usbFrontendName.c_str(),
						t - san.pornit_ms);
				/* only full packets and small chunks: vtunerc cuts what is not a multiple of 188, gives EINVAL under 188 bytes and takes
				   a kmalloc buffer of the write size. A failed write does not stop the pump: if stopped, MSG_PIDLIST would no longer be
				   read, and the tuner's demux would block. */
				size_t total = rest + (size_t)size, trimis = 0;
				while (total - trimis >= (size_t)hdsvtuner::PACHET)
				{
					size_t bucata = hdsvtuner::bucataScriere(total - trimis);
					ssize_t r = hdsScrieTot(m_vtunerFd, m_buffer + trimis, bucata);
					if (r > 0)
						san.scris += (unsigned long long)r;
					if (r < (ssize_t)bucata)
					{
						san.aruncat += (unsigned long long)(r > 0 ? bucata - r : bucata);
						san.erori_scriere++;
						if (t - eroare_scriere_ms >= 10000)
						{
							eWarning("[eDVBUsbAdapter] %s: scrierea in vtuner (%m): %zu octeti aruncati (%lu erori pana acum)",
								m_usbFrontendName.c_str(), bucata, san.erori_scriere);
							eroare_scriere_ms = t;
						}
					}
					trimis += bucata;
				}
				rest = total - trimis;
				if (rest && trimis)
					memmove(m_buffer, m_buffer + trimis, rest);
			}
			else if (size < 0 && errno == EOVERFLOW)
			{
				rest = 0; /* stick buffer emptied: the unfinished packet has no continuation */
				san.depasiri++;
			}
			else if (size == 0 || errno != EAGAIN)
			{
				eWarning("[eDVBUsbAdapter] %s: USB demux read stopped (%s), waiting for its return",
					m_usbFrontendName.c_str(), size == 0 ? "end of stream" : strerror(errno));
				::close(m_demuxFd);
				m_demuxFd = -1;
				pidcount = 0;
				san.opreste();
				redeschide_ms = hdsCeasMs() + 1000;
			}
		}
		/* full stream health: a caught 8VSB/QAM always gives packets (even null ones); nothing = stick is not sending */
		if (m_fluxIntreg && m_demuxFd >= 0 && pidcount > 0)
		{
			long long t = hdsCeasMs();
			if (san.cereRepornire(t))
			{
				eWarning("[eDVBUsbAdapter] %s: niciun TS de pe stick de %d ms cu fluxul pornit; il pornesc din nou",
					m_usbFrontendName.c_str(), (int)hdsvtuner::FARA_DATE_MS);
				::ioctl(m_demuxFd, DMX_STOP);
				if (!pornesteTot())
					eWarning("[eDVBUsbAdapter] %s: repornirea fluxului (%m)", m_usbFrontendName.c_str());
				san.repornit(t);
			}
			else if (san.cereAvertisment(t))
				eWarning("[eDVBUsbAdapter] %s: nici dupa repornire niciun TS de pe stick (tunerul fara semnal sau stickul nu "
					"trimite; dmesg: au0828, xc5000)", m_usbFrontendName.c_str());
			if (san.eTimpulStatisticii(t))
			{
				int placa = san.placaPrimeste(hdsTsDataVtuner(m_vtunerId));
				eDebug("[eDVBUsbAdapter] %s: citit %llu, scris %llu, aruncat %llu octeti, %lu erori de scriere, %lu depasiri ale "
					"tamponului stickului; placa %s",
					m_usbFrontendName.c_str(), san.citit, san.scris, san.aruncat, san.erori_scriere, san.depasiri,
					placa == 1 ? "primeste fluxul" : placa == 0 ?
					"NU primeste nimic (demuxul placii nu e legat de vtuner, 'chan null' in dmesg)" : "(fara /proc/vtuner)");
				san.statistica_ms = t;
			}
		}
	}
	/* the stick's demux closes on any exit: when the stick is removed, the kernel (dvb_dmxdev_release) waits until everyone closes
	   it, and until then the USB disconnection (and detachment done by librtlsdr for DAB+) would remain hung. The vtuner remains
	   open so that the virtual frontend and the row in nim_sockets do not disappear from under the interface. */
	if (m_demuxFd >= 0)
	{
		::close(m_demuxFd);
		m_demuxFd = -1;
	}
	m_running = false;
	return NULL;
}

/* ATS0612A: enigma2 opened or closed the USB frontend (main thread); the full stream pump reads the status */
void eDVBUsbAdapter::tunerDeschis(const char *usb, bool deschis)
{
	if (!usb)
		return;
	for (auto *adapter : s_adaptoare)
	{
		if (adapter->m_usbFrontendName != usb && adapter->m_usbSatelliteName != usb)
			continue;
		adapter->m_tunerDeschis = deschis;
		if (adapter->m_usbSatelliteName.empty() || !adapter->m_running)
			continue;
		int fd = adapter->m_pipeFd[1];
		unsigned char cmd = deschis ? 1 : 0;
		if (::send(fd, &cmd, 1, MSG_NOSIGNAL | MSG_DONTWAIT) != 1)
			eWarning("[eDVBUsbAdapter] %s: pump command failed (%m)", usb);
		else if (!deschis)
		{
			/* Bound the wait if a device disappears during a transfer. */
			pollfd ack = {fd, POLLIN, 0};
			if (::poll(&ack, 1, 250) <= 0 || hdsCitesteO(fd, &cmd, 1) != 1)
				eWarning("[eDVBUsbAdapter] %s: no demux stop acknowledgement", usb);
		}
	}
}

std::string eDVBUsbAdapter::satelliteInput(const char *usb)
{
	for (const auto *adapter : s_adaptoare)
		if (adapter->m_usbFrontendName == usb)
			return adapter->m_usbSatelliteName;
	return "";
}

void eDVBUsbAdapter::scrieLista()
{
	if (hdsvtuner::scrieLista(hdsvtuner::LISTA, s_legaturi) < 0)
		eWarning("[eDVBUsbAdapter] lista %s nu se scrie (%m)", hdsvtuner::LISTA);
}
