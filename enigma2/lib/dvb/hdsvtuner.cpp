/*
 * hdsvtuner.cpp: puntea vtuner, eDVBUsbAdapter (tunerele DVB pe USB in Setari tunere si la vizionare).
 *
 * Dupa enigma2 OE-Alliance, lib/dvb/dvb.cpp (eDVBUsbAdapter, vtunerPump; GPL-2.0, autorii enigma2).
 * Modificat de moneasoftware.com si hdsatelit.com, 2026:
 *  - tunerele USB se tin minte in harta puntii si in /tmp/hds_tunere_usb (nu dupa sirul "VTUNER" din nim_sockets);
 *  - firul pompei (poll) se opreste singur cand stickul dispare si inchide demuxul lui, ca deconectarea USB sa se termine;
 *  - partile fara enigma2 sunt in hdsvtuner.h, probate pe PC;
 *  - ATS0612A (06.12.2026, SF8008 cu HVR-950Q, ATSC: cautarea mergea, vizionarea dadea negru): pe driverul vtunerc 1.x
 *    al placilor HiSilicon pompa da placii tot fluxul stickului cat timp placa cere ceva si tunerul USB e deschis (de
 *    ce: lib/dvb/hdsvtunerflux.h); scrie numai pachete intregi, in bucati mici; o scriere cazuta nu mai opreste pompa;
 *    mesajele vtuner se citesc si cat lipseste demuxul stickului; jurnalul spune unde se opresc datele.
 *
 * Cum merge: stickul are /dev/dvb/adapterN cu frontend0 si demux0. Puntea deschide primul /dev/misc/vtunerK liber al
 * placii si ii spune numele, tipul, FE_INFO, sistemele si adaptorul; driverul vtuner face un frontend virtual pe adapter0.
 * La cautarea frontend-urilor adapter0 (eDVBAdapterLinux), frontend-ul virtual primeste ca dispozitiv frontend-ul USB
 * (harta mappedFrontendName), deci enigma2 acordeaza stickul direct, iar demuxul placii primeste ca sursa frontend-ul
 * virtual. Firul vtunerPump asculta ce PID-uri cere placa (MSG_PIDLIST), le pune pe demuxul stickului si muta fluxul TS
 * din el in vtuner.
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
#include <poll.h>
#include <time.h>

#if _IOC_NONE > 0               /* MIPS (Vu+ Solo SE): _IOC_NONE = 1 */
#define VTUNER_GET_MESSAGE      1
#define VTUNER_SET_RESPONSE     2
#define VTUNER_SET_NAME         3
#define VTUNER_SET_TYPE         4
#define VTUNER_SET_HAS_OUTPUTS  5
#define VTUNER_SET_FE_INFO      6
#define VTUNER_SET_NUM_MODES    7
#define VTUNER_SET_MODES        8
#else                           /* ARM: _IOC_NONE = 0 */
#define VTUNER_GET_MESSAGE     11
#define VTUNER_SET_RESPONSE    12
#define VTUNER_SET_NAME        13
#define VTUNER_SET_TYPE        14
#define VTUNER_SET_HAS_OUTPUTS 15
#define VTUNER_SET_FE_INFO     16
#define VTUNER_SET_NUM_MODES   17
#define VTUNER_SET_MODES       18
#endif
#define VTUNER_SET_DELSYS      32
#define VTUNER_SET_ADAPTER     33

#define MSG_PIDLIST            14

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

/* ATS0612A: ceasul pompei, in ms (monoton) */
static long long hdsCeasMs()
{
	struct timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return (long long)t.tv_sec * 1000 + t.tv_nsec / 1000000;
}

/* ATS0612A: „TS data” din /proc/vtuner<N> (vtunerc 1.x: octetii primiti de demuxul placii legat de vtuner); -1 fara fisier */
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

	/* frontend-ul virtual pe care il va face vtuner: urmatorul indice liber de pe adapter0 */
	int virtual_fe = hdsvtuner::numaraFrontenduri("", 0);
	snprintf(filename, sizeof(filename), "/dev/dvb/adapter0/frontend%d", virtual_fe);
	m_virtualFrontendName = filename;

	/* numele stickului */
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

	/* ATS0612A: vtunerc 1.x (placile HiSilicon; face /proc/vtuner<N>): tabelul lui de PID-uri poate ramane plin sau cu
	   PID-uri vechi (lib/dvb/hdsvtunerflux.h), deci placa primeste tot fluxul stickului si isi alege singura PID-urile */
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

	char nume_ioctl[128];
	snprintf(nume_ioctl, sizeof(nume_ioctl), "%s", nume.c_str());
	char tip_ioctl[8] = {0};
	snprintf(tip_ioctl, sizeof(tip_ioctl), "%s", type);
	::ioctl(m_vtunerFd, VTUNER_SET_NAME, nume_ioctl);
	::ioctl(m_vtunerFd, VTUNER_SET_TYPE, tip_ioctl);
	::ioctl(m_vtunerFd, VTUNER_SET_FE_INFO, &fe_info);
	if (prop[0].u.buffer.len > 0)
		::ioctl(m_vtunerFd, VTUNER_SET_DELSYS, prop[0].u.buffer.data);
	::ioctl(m_vtunerFd, VTUNER_SET_HAS_OUTPUTS, "no");
	::ioctl(m_vtunerFd, VTUNER_SET_ADAPTER, nr);

	if (::pipe(m_pipeFd) == -1)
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
			s_adaptoare.erase(s_adaptoare.begin() + i);
			break;
		}
	m_running = false;
	if (m_pipeFd[1] >= 0)
	{
		::close(m_pipeFd[1]);
		m_pipeFd[1] = -1;
	}
	if (m_pumpStarted)
		pthread_join(m_pumpThread, NULL);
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
	/* pe PID-uri: cate PID-uri are filtrul de pe demuxul stickului; cu flux intreg: 1 = filtrul pe 0x2000 pornit */
	int pidcount = 0;
	if (m_vtunerFd < 0 || m_pipeFd[0] < 0)
		return NULL;

	struct vtuner_message
	{
		int type;
		unsigned short int pidlist[hdsvtuner::PIDURI];
		unsigned char pad[64]; /* driverul poate copia mai mult decat stim: loc in plus */
	};

#define DEMUX_BUFFER_SIZE (16 * 1024 * 188) /* 3 MB */
	if (m_demuxFd >= 0)
		::ioctl(m_demuxFd, DMX_SET_BUFFER_SIZE, DEMUX_BUFFER_SIZE);

	std::vector<unsigned short> scoase, puse;
	hdsvtuner::Sanatate san;
	size_t rest = 0;                     /* octetii unui pachet neterminat, la inceputul lui m_buffer */
	long long redeschide_ms = 0;         /* cand se incearca din nou demuxul stickului, dupa ce a disparut */
	long long eroare_scriere_ms = -100000; /* ultimul rand de jurnal pentru o scriere cazuta (cel mult unul la 10 s) */
	bool tabel_plin = false;

	/* toate PID-urile din m_pidList pe demuxul stickului, de la zero (pompa pe PID-uri) */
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

	/* tot fluxul stickului: filtrul pe 0x2000 de la zero; false = refuzat */
	auto pornesteTot = [&]() -> bool {
		struct dmx_pes_filter_params filter;
		memset(&filter, 0, sizeof(filter));
		filter.pid = hdsvtuner::PID_TOT_FLUXUL;
		filter.input = DMX_IN_FRONTEND;
		filter.output = DMX_OUT_TSDEMUX_TAP;
		filter.pes_type = DMX_PES_OTHER;
		return ::ioctl(m_demuxFd, DMX_SET_PES_FILTER, &filter) >= 0 && ::ioctl(m_demuxFd, DMX_START) >= 0;
	};

	/* fluxul intreg porneste cand placa cere ceva si enigma2 tine tunerul USB deschis, se opreste cand lipseste una */
	auto aplicaFluxIntreg = [&](long long acum) {
		if (!m_fluxIntreg || m_demuxFd < 0)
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
				if (!m_fluxIntreg)
					punePiduri();
				eDebug("[eDVBUsbAdapter] %s: USB demux reopened, %d PID filters restored", m_usbFrontendName.c_str(), pidcount);
			}
		}
		aplicaFluxIntreg(acum);

		/* mesajele vtuner se citesc si fara demuxul stickului: un MSG_PIDLIST necitit tine semaforul driverului, iar
		   urmatorul DMX_START/DMX_STOP de pe demuxul placii s-ar bloca in nucleu */
		struct pollfd pfd[3];
		pfd[0].fd = m_pipeFd[0];
		pfd[0].events = POLLIN;
		pfd[1].fd = m_vtunerFd;
		pfd[1].events = POLLPRI;        /* cererile placii (MSG_PIDLIST) */
		pfd[2].fd = m_demuxFd;
		pfd[2].events = POLLIN;
		pfd[0].revents = pfd[1].revents = pfd[2].revents = 0;
		int numar = m_demuxFd >= 0 ? 3 : 2;
		int asteptare = -1;
		if (m_demuxFd < 0)
			asteptare = redeschide_ms > acum ? (int)(redeschide_ms - acum) : 0;
		else if (m_fluxIntreg)
			asteptare = 500;            /* tunerul deschis/inchis si sanatatea fluxului se verifica si fara evenimente */
		int gata = ::poll(pfd, numar, asteptare);
		if (gata < 0)
		{
			if (errno == EINTR)
				continue;
			eWarning("[eDVBUsbAdapter] %s: poll (%m), pompa se opreste", m_usbFrontendName.c_str());
			break;
		}
		if (pfd[0].revents)
			break; /* oprire ceruta (destructorul a inchis capatul de scriere) */
		if (pfd[1].revents & (POLLERR | POLLHUP | POLLNVAL))
		{
			eWarning("[eDVBUsbAdapter] %s: vtuner raspunde cu eroare (0x%x), pompa se opreste", m_usbFrontendName.c_str(),
				pfd[1].revents);
			break;
		}
		/* stickul scos sau desprins de driver: dvb-core (dmxdev) da numai POLLERR, fara POLLIN, iar citirea fara blocare
		   da EAGAIN; cu POLLERR si POLLIN e numai depasirea tamponului (citirea da EOVERFLOW, merge mai departe) */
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
			::ioctl(m_vtunerFd, VTUNER_GET_MESSAGE, &message);

			if (message.type == MSG_PIDLIST)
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
				if (!m_fluxIntreg && m_demuxFd >= 0)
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
				/* fara demuxul stickului se tine minte numai cererea: se pune la redeschidere */
				memcpy(m_pidList, message.pidlist, sizeof(m_pidList));
				aplicaFluxIntreg(hdsCeasMs());
			}
		}
		if (numar == 3 && m_demuxFd >= 0 && (pfd[2].revents & (POLLIN | POLLERR)))
		{
			ssize_t size = hdsCitesteO(m_demuxFd, m_buffer + rest, sizeof(m_buffer) - rest);
			if (size > 0)
			{
				long long t = hdsCeasMs();
				if (san.date(t, size))
					eDebug("[eDVBUsbAdapter] %s: primul TS de pe stick la %lld ms dupa pornirea fluxului", m_usbFrontendName.c_str(),
						t - san.pornit_ms);
				/* numai pachete intregi si bucati mici: vtunerc taie ce nu e multiplu de 188, da EINVAL sub 188 octeti si ia
				   un tampon kmalloc de marimea scrierii. O scriere cazuta nu opreste pompa: oprita, MSG_PIDLIST n-ar mai fi
				   citit, iar demuxul placii s-ar bloca. */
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
				rest = 0; /* tamponul stickului s-a golit: pachetul neterminat nu mai are continuare */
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
		/* sanatatea fluxului intreg: un 8VSB/QAM prins da mereu pachete (si cele nule); nimic = stickul nu trimite */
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
	/* demuxul stickului se inchide pe orice iesire: la scoaterea stickului nucleul (dvb_dmxdev_release) asteapta pana il
	   inchid toti, iar pana atunci deconectarea USB (si desprinderea facuta de librtlsdr pentru DAB+) ar ramane agatata.
	   vtuner ramane deschis, ca frontend-ul virtual si randul din nim_sockets sa nu dispara sub interfata. */
	if (m_demuxFd >= 0)
	{
		::close(m_demuxFd);
		m_demuxFd = -1;
	}
	m_running = false;
	return NULL;
}

/* ATS0612A: enigma2 a deschis sau a inchis frontend-ul USB (firul principal); pompa cu flux intreg citeste starea */
void eDVBUsbAdapter::tunerDeschis(const char *usb, bool deschis)
{
	if (!usb)
		return;
	for (size_t i = 0; i < s_adaptoare.size(); ++i)
		if (s_adaptoare[i]->m_usbFrontendName == usb)
			s_adaptoare[i]->m_tunerDeschis = deschis;
}

void eDVBUsbAdapter::scrieLista()
{
	if (hdsvtuner::scrieLista(hdsvtuner::LISTA, s_legaturi) < 0)
		eWarning("[eDVBUsbAdapter] lista %s nu se scrie (%m)", hdsvtuner::LISTA);
}
