/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsvtunerflux.h: hotararile pompei puntii vtuner (lib/dvb/hdsvtuner.cpp, eDVBUsbAdapter::vtunerPump), numai C++
 * standard, fara apeluri de sistem, ca sa se compileze si sa se probeze singur pe PC
 * (receptor/imagine-hdsatelit/teste/test_ats0612a_vtuner_flux_083.py).
 *
 * ATS0612A (06.12.2026; tester de0095, Octagon SF8008 cu stickul Hauppauge WinTV-HVR-950Q, ATSC, asistenta AS551):
 * cautarea ATSC gasea 76 de canale, dar la vizionare tunerul prindea (status 1f) si demuxul placii nu primea niciun
 * pachet (PAT „timeout 0000”, ecran negru). Ce face driverul vtunerc al placilor HiSilicon („vtuner driver, version
 * 1.4”, citit in modulul binar, nu copiat):
 *  - placa cere PID-urile printr-un tabel de 30 de locuri (mesajul MSG_PIDLIST). Un PID nou intra numai intr-un loc
 *    liber; cu tabelul plin mesajul pleaca fara el. La oprirea unui filtru PID-ul iese din tabel numai in unele cazuri,
 *    deci tabelul poate pastra PID-uri vechi. O pompa care pune pe stick numai PID-urile din tabel ramane fara PAT.
 *  - mesajul tine semaforul vtuner-ului pana il citeste pompa (VTUNER_GET_MESSAGE): o pompa care nu citeste blocheaza in
 *    nucleu urmatorul DMX_START/DMX_STOP de pe demuxul placii;
 *  - scrierea ia un tampon kmalloc de marimea ei (peste 16 KB poate cadea cu ENOMEM pe memoria faramitata), taie ce nu
 *    e multiplu de 188 si intoarce EINVAL sub 188 octeti;
 *  - fara demux al placii legat de vtuner („chan null” in dmesg) datele se arunca, dar scrierea spune ca a reusit;
 *  - /proc/vtuner<N> arata octetii primiti de demuxul legat („TS data”) si tabelul PID-urilor („PID tab”).
 * De aceea, pe acest driver pompa da placii tot fluxul stickului (PID 0x2000) cat timp placa cere ceva si enigma2 tine
 * tunerul USB deschis: demuxul placii isi alege singur PID-urile. Pe celelalte drivere (Vu+) ramane pompa pe PID-uri.
 */
#ifndef __lib_dvb_hdsvtunerflux_h
#define __lib_dvb_hdsvtunerflux_h

#include <cstddef>
#include <cstdio>
#include <cstring>
#include <string>

namespace hdsvtuner
{
	enum
	{
		PACHET = 188,                 /* un pachet TS */
		BUCATA_SCRIERE = 87 * 188,    /* 16356 octeti: tamponul kmalloc al vtunerc ramane sub 16 KB (ordinul 2) */
		TABEL_PIDURI = 30,            /* locurile din MSG_PIDLIST */
		FARA_DATE_MS = 3000,          /* fluxul intreg pornit si nimic de atata timp: stickul nu trimite */
		PRIMA_STATISTICA_MS = 5000,   /* primul rand de statistica (si „placa primeste?”) dupa pornirea fluxului */
		STATISTICA_MS = 60000         /* apoi un rand de jurnal cu cat a curs, cat timp curge */
	};
	static const unsigned short PID_TOT_FLUXUL = 0x2000;   /* dvb-core: filtrul pe 0x2000 primeste toate pachetele */

	/* placa cere ceva: un PID adevarat (0..0x1fff) sau tot fluxul in tabelul primit */
	inline bool areCereri(const unsigned short *lista, int n)
	{
		for (int i = 0; i < n; ++i)
			if (lista[i] <= PID_TOT_FLUXUL)
				return true;
		return false;
	}

	/* cate PID-uri adevarate sunt in tabel */
	inline int numarCereri(const unsigned short *lista, int n)
	{
		int c = 0;
		for (int i = 0; i < n; ++i)
			if (lista[i] <= PID_TOT_FLUXUL)
				++c;
		return c;
	}

	/* tabelul pentru jurnal: „3: 0000 0012 1ffb”, cel mult 12 PID-uri, apoi „...” */
	inline std::string textPiduri(const unsigned short *lista, int n)
	{
		char buf[16];
		std::string rez;
		int c = 0;
		for (int i = 0; i < n; ++i)
		{
			if (lista[i] > PID_TOT_FLUXUL)
				continue;
			if (c < 12)
			{
				snprintf(buf, sizeof(buf), " %04x", lista[i]);
				rez += buf;
			}
			else if (c == 12)
				rez += " ...";
			++c;
		}
		snprintf(buf, sizeof(buf), "%d:", c);
		return buf + rez;
	}

	/* cat se scrie acum in vtuner din n octeti: numai pachete intregi, cel mult BUCATA_SCRIERE; 0 = sub un pachet */
	inline size_t bucataScriere(size_t n)
	{
		size_t intregi = n - n % PACHET;
		return intregi > (size_t)BUCATA_SCRIERE ? (size_t)BUCATA_SCRIERE : intregi;
	}

	/* „  TS data : 1234” din textul /proc/vtuner<N>; -1 cand lipseste */
	inline long long tsDataDinProc(const std::string &text)
	{
		size_t p = text.find("TS data");
		if (p == std::string::npos)
			return -1;
		p = text.find(':', p);
		if (p == std::string::npos)
			return -1;
		++p;
		while (p < text.size() && (text[p] == ' ' || text[p] == '\t'))
			++p;
		if (p >= text.size() || text[p] < '0' || text[p] > '9')
			return -1;
		long long v = 0;
		while (p < text.size() && text[p] >= '0' && text[p] <= '9')
			v = v * 10 + (text[p++] - '0');
		return v;
	}

	/* ce face pompa cu fluxul intreg: porneste cand placa cere ceva si tunerul USB e deschis in enigma2, opreste cand
	   una din doua lipseste (PID-urile vechi ramase in tabelul driverului nu tin stickul pornit cu tunerul inchis) */
	enum Actiune { NIMIC = 0, PORNESTE = 1, OPRESTE = 2 };
	inline Actiune actiuneFluxIntreg(bool curge, bool cereri, bool tuner_deschis)
	{
		bool dorit = cereri && tuner_deschis;
		if (dorit && !curge)
			return PORNESTE;
		if (!dorit && curge)
			return OPRESTE;
		return NIMIC;
	}

	/* starea fluxului intreg, pentru jurnal si pentru „stickul nu trimite nimic” (ceasul in ms, dat din afara) */
	struct Sanatate
	{
		bool curge;
		long long pornit_ms;          /* cand a pornit fluxul */
		long long ultimele_date_ms;   /* ultima citire cu date de pe stick (sau pornirea, sau repornirea) */
		long long statistica_ms;      /* ultimul rand de statistica */
		bool primele;                 /* au venit date de la pornire */
		int reporniri;                /* reporniri facute de pompa de la pornirea fluxului */
		bool avertizat;               /* „stickul nu trimite” scris o data de la pornire */
		unsigned long long citit, scris, aruncat;
		unsigned long erori_scriere;
		unsigned long depasiri;       /* EOVERFLOW pe demuxul stickului: pompa n-a tinut pasul (placa primeste greu) */
		long long proc_ts_data;       /* „TS data” din /proc la ultima statistica, -1 necitit */
		unsigned long long scris_la_proc;

		Sanatate() { reset(); }
		void reset()
		{
			curge = false;
			pornit_ms = ultimele_date_ms = statistica_ms = 0;
			primele = false;
			reporniri = 0;
			avertizat = false;
			citit = scris = aruncat = 0;
			erori_scriere = 0;
			depasiri = 0;
			proc_ts_data = -1;
			scris_la_proc = 0;
		}
		void porneste(long long acum)
		{
			curge = true;
			pornit_ms = ultimele_date_ms = statistica_ms = acum;
			primele = false;
			reporniri = 0;
			avertizat = false;
		}
		void opreste() { curge = false; }
		/* date citite de pe stick; intoarce true la primele date de dupa pornire (de scris in jurnal) */
		bool date(long long acum, size_t n)
		{
			citit += n;
			if (n == 0)
				return false;
			ultimele_date_ms = acum;
			if (!primele)
			{
				primele = true;
				return curge;
			}
			return false;
		}
		/* fluxul curge si stickul n-a trimis nimic de FARA_DATE_MS (un 8VSB prins da mereu ~19 Mbit/s, si pachetele nule):
		   o singura repornire a fluxului de la pornire (au0828 isi reia transportul la DMX_STOP/DMX_START) */
		bool cereRepornire(long long acum) const
		{
			return curge && reporniri < 1 && acum - ultimele_date_ms >= FARA_DATE_MS;
		}
		void repornit(long long acum)
		{
			++reporniri;
			ultimele_date_ms = acum;
		}
		/* nici dupa repornire: un singur avertisment in jurnal (de obicei tunerul nu prinde: fara semnal nu vin date) */
		bool cereAvertisment(long long acum)
		{
			if (!curge || avertizat || reporniri < 1 || acum - ultimele_date_ms < FARA_DATE_MS)
				return false;
			avertizat = true;
			return true;
		}
		bool eTimpulStatisticii(long long acum) const
		{
			long long dupa = statistica_ms == pornit_ms ? PRIMA_STATISTICA_MS : STATISTICA_MS;
			return curge && acum - statistica_ms >= dupa;
		}
		/* placa a primit ce am scris de la statistica trecuta? 1 = da, 0 = nu (demux nelegat, „chan null”),
		   -1 = nu se stie (fara /proc sau nimic scris) */
		int placaPrimeste(long long ts_data_acum)
		{
			int rez = -1;
			unsigned long long scris_acum = scris - scris_la_proc;
			if (ts_data_acum >= 0 && proc_ts_data >= 0 && scris_acum > 0)
				rez = ts_data_acum > proc_ts_data ? 1 : 0;
			proc_ts_data = ts_data_acum;
			scris_la_proc = scris;
			return rez;
		}
	};
}

#endif
