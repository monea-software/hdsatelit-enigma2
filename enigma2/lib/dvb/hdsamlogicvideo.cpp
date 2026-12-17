/* Copyright (C) 2026 moneasoftware.com & hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only */
/* configure.ac: HAVE_HDS_AMLOGIC (enigma2_config.h vine prin -include din lib/dvb/Makefile.am) */
#ifdef HAVE_HDS_AMLOGIC

#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <linux/dvb/dmx.h>
#include <vector>

#include <lib/base/eerror.h>
#include <lib/dvb/hdsamlogicframe.h>
#include <lib/dvb/hdsamlogicvideo.h>
#include <lib/dvb/hdsjurnaldecodor.h>

/* cat se citeste o data din demux si cat tine demuxul in asteptare (cativa secunde la 20 Mbit/s) */
static const size_t CITIRE = 256 * 1024;
static const unsigned long TAMPON_DEMUX = 4 * 1024 * 1024;

static bool comanda(int fd, uint32_t cmd, uint32_t valoare)
{
	hdsamlogic::ParamAmstream p;
	memset(&p, 0, sizeof(p));
	p.comanda = cmd;
	p.u32 = valoare;
	return ::ioctl(fd, HDS_AMSTREAM_IOC_SET, &p) == 0;
}

eHdsAmlogicVideo::eHdsAmlogicVideo(int adaptor, int demux)
	: m_adaptor(adaptor), m_nr_demux(demux), m_fd_cadre(-1), m_fd_demux(-1), m_pid(-1), m_tip(-1), m_opreste(true), m_ultim_pts(-1),
	m_cadre(0), m_esecuri(0), m_pauza(false)
{
}

eHdsAmlogicVideo::~eHdsAmlogicVideo()
{
	stop();
}

/* decodorul de cadre: formatul, descrierea fluxului, calea tunel si pornirea portului, in ordinea ceruta de nucleu */
int eHdsAmlogicVideo::deschideDecodorul()
{
	hdsamlogic::Codec c;
	if (!hdsamlogic::codecPentru(m_tip, c))
		return -ENOTSUP;
	m_fd_cadre = ::open(c.dispozitiv, O_WRONLY | O_NONBLOCK | O_CLOEXEC);
	if (m_fd_cadre < 0)
	{
		int err = errno;
		hdsjdecodor::eroare("video", 0, c.dispozitiv, err);
		return -err;
	}
	hdsamlogic::InfoSistem info;
	memset(&info, 0, sizeof(info));
	info.format = c.formatSistem;
	const char *pas = 0;
	if (!comanda(m_fd_cadre, hdsamlogic::COMANDA_FORMAT_VIDEO, c.formatVideo))
		pas = "AMSTREAM_SET_VFORMAT";
	else if (::ioctl(m_fd_cadre, HDS_AMSTREAM_IOC_SYSINFO, &info) < 0)
		pas = "AMSTREAM_IOC_SYSINFO";
	else if (!comanda(m_fd_cadre, hdsamlogic::COMANDA_CALEA_CADRELOR, hdsamlogic::CALE_TUNEL))
		pas = "AMSTREAM_SET_FRAME_BASE_PATH";
	else if (!comanda(m_fd_cadre, hdsamlogic::COMANDA_PORNESTE_PORTUL, 0))
		pas = "AMSTREAM_PORT_INIT";
	if (pas)
	{
		int err = errno;
		hdsjdecodor::eroare("video", 0, pas, err);
		::close(m_fd_cadre);
		m_fd_cadre = -1;
		return -err;
	}
	return 0;
}

int eHdsAmlogicVideo::start(int pid, int tip)
{
	stop();
	if (m_adaptor < 0 || m_nr_demux < 0 || pid <= 0 || pid >= 0x1FFF)
		return -EINVAL;
	m_pid = pid;
	m_tip = tip;
	int r = deschideDecodorul();
	if (r < 0)
	{
		m_pid = -1;
		return r;
	}
	char cale[64];
	snprintf(cale, sizeof(cale), "/dev/dvb/adapter%d/demux%d", m_adaptor, m_nr_demux);
	m_fd_demux = ::open(cale, O_RDWR | O_NONBLOCK | O_CLOEXEC);
	if (m_fd_demux < 0)
	{
		int err = errno;
		hdsjdecodor::eroare("video", 0, "demux deschiderea", err);
		inchide();
		return -err;
	}
	if (::ioctl(m_fd_demux, DMX_SET_BUFFER_SIZE, TAMPON_DEMUX) < 0)
		eDebug("[eHdsAmlogicVideo] DMX_SET_BUFFER_SIZE: %m");
	dmx_pes_filter_params pes;
	memset(&pes, 0, sizeof(pes));
	pes.pid = pid;
	pes.input = DMX_IN_FRONTEND;
	pes.output = DMX_OUT_TAP;
	pes.pes_type = DMX_PES_OTHER;
	pes.flags = DMX_IMMEDIATE_START;
	if (::ioctl(m_fd_demux, DMX_SET_PES_FILTER, &pes) < 0)
	{
		int err = errno;
		hdsjdecodor::eroare("video", 0, "DMX_SET_PES_FILTER TAP", err);
		inchide();
		return -err;
	}
	m_ultim_pts = -1;
	m_cadre = 0;
	m_esecuri = 0;
	m_opreste = false;
	run();
	eDebug("[eHdsAmlogicVideo] imaginea pe PID %04x, tip %d", pid, tip);
	return 0;
}

void eHdsAmlogicVideo::inchide()
{
	if (m_fd_demux >= 0)
	{
		::ioctl(m_fd_demux, DMX_STOP);
		::close(m_fd_demux);
		m_fd_demux = -1;
	}
	if (m_fd_cadre >= 0)
	{
		::close(m_fd_cadre);
		m_fd_cadre = -1;
	}
}

void eHdsAmlogicVideo::stop()
{
	m_opreste = true;
	kill();
	if (m_pauza)
		pauza(false);
	inchide();
	if (m_pid >= 0)
		eDebug("[eHdsAmlogicVideo] oprit dupa %lu cadre (%lu refuzate)", m_cadre.load(), m_esecuri.load());
	m_pid = -1;
	m_ultim_pts = -1;
}

void eHdsAmlogicVideo::reporneste()
{
	if (m_pid < 0)
		return;
	int pid = m_pid, tip = m_tip;
	bool eraPauza = m_pauza;
	if (start(pid, tip) < 0)
		eWarning("[eHdsAmlogicVideo] decodorul nu s-a redeschis dupa golire");
	else if (eraPauza)
		pauza(true);
}

void eHdsAmlogicVideo::pauza(bool da)
{
	int fd = ::open(hdsamlogic::DISPOZITIV_AMVIDEO, O_RDWR | O_CLOEXEC);
	if (fd < 0)
	{
		hdsjdecodor::eroare("video", 0, "amvideo deschiderea", errno);
		return;
	}
	if (::ioctl(fd, HDS_AMSTREAM_IOC_VPAUSE, da ? 1UL : 0UL) == 0)
		m_pauza = da;
	else
		hdsjdecodor::eroare("video", 0, "AMSTREAM_IOC_VPAUSE", errno);
	::close(fd);
}

int eHdsAmlogicVideo::getPTS(int64_t &acum)
{
	int64_t ultim = m_ultim_pts.load();
	if (ultim < 0)
		return -1;
	char text[32];
	int fd = ::open(hdsamlogic::FISIER_PTS_VIDEO, O_RDONLY | O_CLOEXEC);
	if (fd < 0)
		return -1;
	ssize_t n = ::read(fd, text, sizeof(text) - 1);
	::close(fd);
	if (n <= 0)
		return -1;
	text[n] = 0;
	int64_t aratat = hdsamlogic::numarTsync(text);
	if (aratat <= 0)
		return -1;
	acum = hdsamlogic::ptsAratat(ultim, (uint32_t)aratat);
	return 0;
}

/* un cadru intreg: PTS-ul inainte (cand il are), apoi datele intr-o singura scriere; decodorul plin raspunde EAGAIN */
bool eHdsAmlogicVideo::trimiteCadru(const uint8_t *date, size_t n, int64_t pts)
{
	if (!n)
		return true;
	if (pts >= 0 && !comanda(m_fd_cadre, hdsamlogic::COMANDA_PTS, (uint32_t)pts))
	{
		m_esecuri++;
		return false;
	}
	while (!m_opreste)
	{
		ssize_t scris = ::write(m_fd_cadre, date, n);
		if (scris == (ssize_t)n)
		{
			if (pts >= 0)
				m_ultim_pts = pts;
			m_cadre++;
			return true;
		}
		if (scris >= 0 || (errno != EAGAIN && errno != EINTR))
		{
			if (m_esecuri++ == 0)
				hdsjdecodor::eroare("video", 0, "scrierea cadrului", scris >= 0 ? EIO : errno);
			return false;
		}
		usleep(5000);
	}
	return false;
}

void eHdsAmlogicVideo::thread()
{
	hasStarted();
	hdsamlogic::Desfacator desfacator;
	hdsamlogic::Cadre cadre;
	std::vector<uint8_t> citit(CITIRE), pes, cadru;
	while (!m_opreste)
	{
		struct pollfd pfd = { m_fd_demux, POLLIN, 0 };
		int r = ::poll(&pfd, 1, 100);
		if (r <= 0)
			continue;
		ssize_t n = ::read(m_fd_demux, citit.data(), citit.size());
		if (n < 0)
		{
			/* EOVERFLOW: demuxul a pierdut date (decodorul nu tine pasul); se reia de la urmatorul pachet */
			if (errno == EOVERFLOW)
			{
				desfacator.goleste();
				cadre.goleste();
			}
			else if (errno != EAGAIN && errno != EINTR)
				usleep(10000);
			continue;
		}
		if (!n)
			continue;
		desfacator.adauga(citit.data(), (size_t)n);
		while (!m_opreste && desfacator.urmatorul(pes))
		{
			int64_t pts = -1;
			if (cadre.adaugaPes(pes, cadru, pts))
				trimiteCadru(cadru.data(), cadru.size(), pts);
		}
	}
}

#endif
