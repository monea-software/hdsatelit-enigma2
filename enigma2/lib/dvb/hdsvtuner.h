/*
 * hdsvtuner.h: parts without enigma2 of the vtuner bridge (DVB-USB tuners, lib/dvb/hdsvtuner.cpp).
 *
 * The bridge: a DVB-USB tuner (Vu+ Turbo, DVB-T2/C sticks) creates /dev/dvb/adapterN (N >= 1), but the receiver
 * decoder only reads the tuner's demuxes (adapter0). The tuner's vtuner driver (Vu+: dvb-proxy, /dev/misc/vtunerN; HiSilicon:
 * vtunerc) creates a virtual frontend on adapter0; enigma2 tunes the real USB tuner and moves the TS stream from the
 * stick's demux into the vtuner, and the tuner sees it as its own.
 *
 * Dupa enigma2 OE-Alliance, lib/dvb/dvb.cpp (eDVBUsbAdapter, GPL-2.0, autorii enigma2).
 * Modificat de moneasoftware.com si hdsatelit.com, 2026.
 *
 * Everything here uses only the standard library and system calls, with the file root given as a parameter:
 * it compiles and tests itself on PC (receiver/image-hdsatelit/tests/proba_vtuner_punte.py).
 */
#ifndef __lib_dvb_hdsvtuner_h
#define __lib_dvb_hdsvtuner_h

#include <string>
#include <vector>
#include <utility>
#include <cstdio>
#include <cstring>
#include <cerrno>
#include <unistd.h>
#include <limits.h>
#include <sys/stat.h>

namespace hdsvtuner
{
	/* list of linked USB frontends, read by Components/NimManager.py (name in Tuner settings) and by tools that
	   open the frontend directly: one row per tuner, "<virtual frontend on adapter0>\t<USB frontend>\t<name>\t<systems>" */
	static const char *const LISTA = "/tmp/hds_tunere_usb";

	enum { PIDURI = 30 };      /* how many PIDs the vtuner driver sends in a MSG_PIDLIST message */
	static const unsigned short FARA_PID = 0xffff;

	struct Legatura
	{
		int virtual_fe;        /* virtual frontend on adapter0 (tuner slot) */
		std::string usb;       /* /dev/dvb/adapterN/frontend0 */
		std::string satellite; /* Optional second input sharing demux0 and the same virtual slot. */
		std::string nume;      /* stick name */
		std::string sisteme;   /* "DVB-C,DVB-T,DVB-T2" */
	};

	inline bool existaCale(const std::string &cale)
	{
		struct stat s;
		return ::stat(cale.c_str(), &s) == 0;
	}

	inline std::string citesteLegatura(const std::string &cale)
	{
		char tinta[PATH_MAX];
		ssize_t n = ::readlink(cale.c_str(), tinta, sizeof(tinta) - 1);
		if (n < 0)
			return "";
		tinta[n] = 0;
		return tinta;
	}

	/* adapter N is on USB: its frontend device has the ep_00 end (dvb-usb) or its subsystem is usb. root
	   = "" on receiver, a test folder on PC */
	inline bool esteUsb(const std::string &rad, int adaptor)
	{
		char cale[160];
		snprintf(cale, sizeof(cale), "/sys/class/dvb/dvb%d.frontend0/device/ep_00", adaptor);
		if (existaCale(rad + cale))
			return true;
		snprintf(cale, sizeof(cale), "/sys/class/dvb/dvb%d.frontend0/device/subsystem", adaptor);
		if (citesteLegatura(rad + cale).find("/usb") != std::string::npos)
			return true;
		/* kernel's virtual vidtv adaptor (platform device "vidtv", loaded manually only, with modprobe dvb-vidtv-bridge):
		   attaches to vtuner like a stick, so the external tuner chain can be probed without tuner
		   (Amlogic TV boxes, AML1312A 13.12.2026) */
		/* dvb_register_adapter receives i2c bridge adaptor: connection is .../platform/vidtv/i2c-N */
		snprintf(cale, sizeof(cale), "/sys/class/dvb/dvb%d.frontend0/device", adaptor);
		std::string dispozitiv = citesteLegatura(rad + cale) + "/";
		return dispozitiv.find("/platform/vidtv/") != std::string::npos;
	}

	/* gtx_vtuner (GT Media and Amlogic TV boxes, linux-gtx kernel): each USB or SAT>IP tuner has its software demux on
	   0 adaptor, and /sys/class/misc/vtunerN/route says "<demux> <frontend>" (-1 as not published). Returns
	   published (frontend, demux) pairs; on other boards files are missing and list is empty. */
	inline std::vector<std::pair<int, int> > ruteVtuner(const std::string &rad)
	{
		std::vector<std::pair<int, int> > rute;
		for (int k = 0; k < 8; ++k)
		{
			char cale[96];
			snprintf(cale, sizeof(cale), "/sys/class/misc/vtuner%d/route", k);
			FILE *f = fopen((rad + cale).c_str(), "r");
			if (!f)
				continue;
			int dmx = -1, fe = -1;
			if (fscanf(f, "%d %d", &dmx, &fe) == 2 && dmx >= 0 && fe >= 0)
				rute.push_back(std::make_pair(fe, dmx));
			fclose(f);
		}
		return rute;
	}

	/* demux to use for frontend fe, per gtx_vtuner routes: its own, if fe is a vtuner tuner (>= 0); -2 if demux dmx belongs
	   to another vtuner tuner (not given to another frontend: wouldn't receive data); -1 otherwise (usual choice) */
	inline int demuxPentruFrontend(const std::vector<std::pair<int, int> > &rute, int fe, int dmx)
	{
		for (size_t k = 0; k < rute.size(); ++k)
			if (rute[k].first == fe)
				return rute[k].second;
		for (size_t k = 0; k < rute.size(); ++k)
			if (rute[k].second == dmx)
				return -2;
		return -1;
	}

	/* frontend exists: node in /dev or entry in /sys (a virtual frontend just created by vtuner might not have the
	   /dev node yet; the virtual receiver on PC only has the nodes, without /sys) */
	inline bool frontendExista(const std::string &rad, int adaptor, int fe)
	{
		char cale[128];
		snprintf(cale, sizeof(cale), "/dev/dvb/adapter%d/frontend%d", adaptor, fe);
		if (existaCale(rad + cale))
			return true;
		snprintf(cale, sizeof(cale), "/sys/class/dvb/dvb%d.frontend%d", adaptor, fe);
		return existaCale(rad + cale);
	}

	/* how many frontends the adapter has (first missing index) */
	inline int numaraFrontenduri(const std::string &rad, int adaptor)
	{
		int n = 0;
		while (n < 64 && frontendExista(rad, adaptor, n))
			++n;
		return n;
	}

	/* name given by the stick: no spaces or newlines at the end; empty if it has nothing */
	inline std::string curataNume(const char *text)
	{
		std::string s = text ? text : "";
		while (!s.empty() && strchr(" \n\r\t", s[s.size() - 1]))
			s.erase(s.size() - 1);
		size_t i = 0;
		while (i < s.size() && strchr(" \n\r\t", s[i]))
			++i;
		return s.substr(i);
	}

	/* type told to the vtuner driver (VTUNER_SET_TYPE), after fe_type from FE_GET_INFO (0 QPSK, 1 QAM, 2 OFDM, 3 ATSC); NULL
	   = type that the bridge does not support */
	inline const char *tipVtuner(int fe_type, bool poate2g)
	{
		switch (fe_type)
		{
		case 0: return "DVB-S2";
		case 1: return "DVB-C";
		case 2: return poate2g ? "DVB-T2" : "DVB-T";
		case 3: return "ATSC";
		default: return 0;
		}
	}

	/* FE_GET_INFO describes the current system, e.g., DVB-C for cable. Systems
	   listed by the frontend have priority for announcing a combined T2 tuner. */
	inline const char *tipVtuner(int fe_type, bool poate2g, const unsigned char *delsys, unsigned int n)
	{
		for (unsigned int i = 0; i < n; ++i)
			if (delsys[i] == 16) /* SYS_DVBT2 */
				return "DVB-T2";
		return tipVtuner(fe_type, poate2g);
	}

	/* delivery systems (DTV_ENUM_DELSYS, numbers from linux/dvb/frontend.h) as text for the list; no duplicates */
	inline std::string textSisteme(const unsigned char *delsys, int n, const char *tip)
	{
		std::vector<std::string> nume;
		for (int i = 0; i < n; ++i)
		{
			const char *t = 0;
			switch (delsys[i])
			{
			case 1: case 2: t = "DVB-C"; break;            /* SYS_DVBC_ANNEX_A, SYS_DVBC_ANNEX_B */
			case 18: t = "DVB-C"; break;                   /* SYS_DVBC_ANNEX_C */
			case 3: t = "DVB-T"; break;                    /* SYS_DVBT */
			case 16: t = "DVB-T2"; break;                  /* SYS_DVBT2 */
			case 5: t = "DVB-S"; break;                    /* SYS_DVBS */
			case 6: t = "DVB-S2"; break;                   /* SYS_DVBS2 */
			case 11: t = "ATSC"; break;                    /* SYS_ATSC */
			default: break;
			}
			if (!t)
				continue;
			bool are = false;
			for (size_t k = 0; k < nume.size(); ++k)
				are = are || nume[k] == t;
			if (!are)
				nume.push_back(t);
		}
		if (nume.empty() && tip)
			nume.push_back(tip);
		std::string rez;
		for (size_t k = 0; k < nume.size(); ++k)
			rez += (k ? "," : "") + nume[k];
		return rez;
	}

	inline bool inLista(const unsigned short *lista, unsigned short pid)
	{
		for (int i = 0; i < PIDURI; ++i)
			if (lista[i] == pid)
				return true;
		return false;
	}

	/* what is removed and what is put on the stick's demux when vtuner sends the new PID list */
	inline void schimbariPid(const unsigned short *vechi, const unsigned short *noi,
		std::vector<unsigned short> &scoase, std::vector<unsigned short> &puse)
	{
		scoase.clear();
		puse.clear();
		for (int i = 0; i < PIDURI; ++i)
			if (vechi[i] != FARA_PID && !inLista(noi, vechi[i]))
			{
				bool dublu = false;
				for (size_t k = 0; k < scoase.size(); ++k)
					dublu = dublu || scoase[k] == vechi[i];
				if (!dublu)
					scoase.push_back(vechi[i]);
			}
		for (int i = 0; i < PIDURI; ++i)
			if (noi[i] != FARA_PID && !inLista(vechi, noi[i]))
			{
				bool dublu = false;
				for (size_t k = 0; k < puse.size(); ++k)
					dublu = dublu || puse[k] == noi[i];
				if (!dublu)
					puse.push_back(noi[i]);
			}
	}

	/* no tabs and newlines in fields (list is row-based, tab-separated) */
	inline std::string campCurat(const std::string &s)
	{
		std::string r = s;
		for (size_t i = 0; i < r.size(); ++i)
			if (r[i] == '\t' || r[i] == '\n' || r[i] == '\r')
				r[i] = ' ';
		return r;
	}

	/* writes the list (via new file + rename, so the reader never sees a half-written list); without links it
	   deletes the list remaining from the previous boot. 0 = OK */
	inline int scrieLista(const std::string &cale, const std::vector<Legatura> &legaturi)
	{
		if (legaturi.empty())
		{
			if (::unlink(cale.c_str()) < 0 && errno != ENOENT)
				return -1;
			return 0;
		}
		std::string nou = cale + ".nou";
		FILE *f = fopen(nou.c_str(), "w");
		if (!f)
			return -1;
		for (size_t i = 0; i < legaturi.size(); ++i)
			fprintf(f, "%d\t%s\t%s\t%s%s%s\n", legaturi[i].virtual_fe, campCurat(legaturi[i].usb).c_str(),
				campCurat(legaturi[i].nume).c_str(), campCurat(legaturi[i].sisteme).c_str(),
				legaturi[i].satellite.empty() ? "" : "\t", campCurat(legaturi[i].satellite).c_str());
		bool bine = !ferror(f);
		bine = fclose(f) == 0 && bine;
		if (!bine || ::rename(nou.c_str(), cale.c_str()) < 0)
		{
			::unlink(nou.c_str());
			return -1;
		}
		return 0;
	}
	/* RTL2012A (20.12.2026): the ioctl commands of the vtuner driver. OE-Alliance vtunerc / Vu+ dvb-proxy: ARM 11..18 plus
	   DELSYS 32 and ADAPTER 33, MIPS 1..8 (_IOC_NONE = 1). The Dreambox One/Two vtuner (aml_vtuner in meson64.ko of
	   dreambox-dvb-modules-meson64, read from the binary of 4.9-20230404r0-r2) takes plain commands 0..9 and refuses
	   everything above 9 with EINVAL, so the ARM numbers did nothing there: nim_sockets kept Type and Name empty and no
	   MSG_PIDLIST was ever read (AS1287, 18.12.2026). Its table: 1 GET_MESSAGE, 2 SET_RESPONSE (80 bytes), 3 SET_NAME,
	   4 SET_TYPE, 5 SET_HAS_OUTPUTS (31-byte strings), 6 SET_FE_INFO, 7 SET_NUM_MODES, 8 SET_MODES; no DELSYS, no ADAPTER.
	   GET_MESSAGE gives a pending frontend message (80 bytes, it waits up to 2.5 s for SET_RESPONSE) before MSG_PIDLIST,
	   which has 36 slots (free ones 0xffff, in any order); without either it returns 0 and writes nothing. */
	enum { PIDURI_DREAM = 36, TEXT_VTUNER = 32, MESAJ_DREAM = 80 };

	struct Comenzi
	{
		int get_message, set_response, set_name, set_type, set_has_outputs, set_fe_info;
		int set_delsys, set_adapter;   /* -1 = the driver has no such command, it is not sent */
		int piduri;                    /* slots in MSG_PIDLIST */
		bool dream;                    /* Dreambox format: pending frontend messages are answered, PIDs folded */
	};

	inline Comenzi comenziVtuner(bool dream, bool mips)
	{
		Comenzi c;
		if (dream)
		{
			c.get_message = 1; c.set_response = 2; c.set_name = 3; c.set_type = 4; c.set_has_outputs = 5; c.set_fe_info = 6;
			c.set_delsys = -1; c.set_adapter = -1; c.piduri = PIDURI_DREAM; c.dream = true;
			return c;
		}
		int b = mips ? 0 : 10;
		c.get_message = b + 1; c.set_response = b + 2; c.set_name = b + 3; c.set_type = b + 4; c.set_has_outputs = b + 5;
		c.set_fe_info = b + 6; c.set_delsys = 32; c.set_adapter = 33; c.piduri = PIDURI; c.dream = false;
		return c;
	}

	/* folds a PID list of n slots (free = FARA_PID, any order) into the PIDURI slots the pump keeps, in order, free ones
	   FARA_PID; returns how many PIDs were asked (more than PIDURI = the extra ones are left out) */
	inline int compacteazaPiduri(const unsigned short *in, int n, unsigned short *out)
	{
		int total = 0;
		for (int i = 0; i < PIDURI; ++i)
			out[i] = FARA_PID;
		for (int i = 0; i < n; ++i)
		{
			if (in[i] == FARA_PID)
				continue;
			bool dublu = false;
			for (int k = 0; k < total && k < PIDURI; ++k)
				dublu = dublu || out[k] == in[i];
			if (dublu)
				continue;
			if (total < PIDURI)
				out[total] = in[i];
			++total;
		}
		return total;
	}

	/* what the pump does with one GET_MESSAGE answer: the type field was preset to -1, so -1 means "nothing given" */
	enum FelMesaj { MESAJ_NIMIC, MESAJ_PIDURI, MESAJ_RASPUNDE, MESAJ_ALTUL };
	inline FelMesaj felMesaj(int rez_ioctl, int tip, bool dream, int msg_pidlist)
	{
		if (rez_ioctl < 0 || tip == -1)
			return MESAJ_NIMIC;
		if (tip == msg_pidlist)
			return MESAJ_PIDURI;
		return dream ? MESAJ_RASPUNDE : MESAJ_ALTUL;
	}
}

#endif
