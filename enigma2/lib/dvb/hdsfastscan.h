/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsfastscan.h: eFastScan, fast channel search using M7 operator FastScan tables (Skylink CZ/SK on 23.5E, Canal Digitaal,
 * TV Vlaanderen, TeleSAT, HD Austria, Diveo on 19.2E...). The interface is the one required by the OE-Alliance FastScan
 * plugin (SystemPlugins/FastScan): same constructor, start(tuner), startFile(fnt, fst), getVersion(), scanProgress
 * (0..100) and scanCompleted (number of channels found, -1 = failed) signals. The code is written here, from scratch.
 *
 * What it does: tunes the selected tuner to the operator transponder and reads from its PID first FST (0xBD, services), then
 * FNT (0xBC, transponders and channel numbers); with startFile it reads the same tables from two files (sections appended
 * one after another). Then, like in OE-Alliance:
 *   - transponders enter the channel list (lamedb); those on satellites not set on the tuner are skipped when dropUnconfigured;
 *   - new services enter with the name, provider, video PID and PCR from the table (audio PID does not: its type is unknown,
 *     the receiver finds it at the first channel boot) and with the dxNewFound flag; existing ones receive the name from
 *     the table only when fixedserviceinfo (then also dxHoldName|dxNoSDT: a regular scan no longer changes their name);
 *   - the userbouquet.<operator without spaces>.tv (and .radio, with createRadioBouquet) bouquet is cleared and filled in channel
 *     number order; with originalnumbering, gaps between numbers are filled with numbered "-" signs, so that the numbers
 *     in the receiver are those of the operator; without multiple bouquets (config.usage.multibouquet) it fills Favorites;
 *   - the list is written to disk (lamedb and bouquets).
 * Tables are read from the enigma2 section reader (CRC verified); their reading is lib/dvb/hdsfastscantabele.h.
 */

#ifndef __lib_dvb_hdsfastscan_h
#define __lib_dvb_hdsfastscan_h

#include <lib/base/object.h>
#include <lib/python/connections.h>
#include <lib/dvb/idvb.h>
#include <lib/dvb/frontendparms.h>

#ifndef SWIG
#include <lib/dvb/idemux.h>
#include <lib/dvb/esection.h>
#include <lib/base/ebase.h>
#include <lib/dvb/hdsfastscantabele.h>
#include <map>
#include <string>
#include <vector>

/* assembly of whole sections of a FastScan table (as they come from demux, with good CRC), with progress */
class eHdsSectiuniFastScan: public eGTable
{
	std::map<unsigned int, std::string> m_sectiuni;
	unsigned int m_cate;
protected:
	int createTable(unsigned int nr, const __u8 *data, unsigned int max);
public:
	eHdsSectiuniFastScan(): eGTable(false), m_cate(0) {}
	/* sections in their number order */
	std::vector<std::string> sectiuni() const;
	/* a section read from file (no demux); 1 = table is complete */
	int adaugaDinFisier(const std::string &sectiune);
	sigc::signal<void(int, int)> progres;
};
#endif

class eFastScan: public sigc::trackable, public iObject
{
	DECLARE_REF(eFastScan);
#ifndef SWIG
	int m_pid;
	std::string m_operator, m_numeFisier;
	eDVBFrontendParametersSatellite m_transponder;
	bool m_numerotareOriginala, m_numeFixe, m_buchetRadio, m_faraNesetati;
	int m_versiune;
	bool m_hdsGolire, m_hdsPastreazaSursele;

	eUsePtr<iDVBChannel> m_canal;
	ePtr<iDVBDemux> m_demux;
	ePtr<eConnection> m_stareConexiune;
	int m_stare;
	int m_rezultat;
	ePtr<eTimer> m_sfarsit, m_paza;
	ePtr<eHdsSectiuniFastScan> m_fst, m_fnt;

	void stareCanal(iDVBChannel *canal);
	void progresFst(int cate, int din);
	void progresFnt(int cate, int din);
	void gataFst(int eroare);
	void gataFnt(int eroare);
	void elibereaza();
	void termina(int rezultat);
	void laSfarsit();
	void faraSemnal();
	int aplica(const std::vector<std::string> &fnt, const std::vector<std::string> &fst);
#endif
public:
	eFastScan(int pid, const char *providername, eDVBFrontendParametersSatellite transponderparameters, bool originalnumbering = false, bool fixedserviceinfo = false, bool createRadioBouquet = false, bool dropunconfigured = true);
	~eFastScan();

	void start(int frontendid = 0);
	void startFile(const char *fnt, const char *fst);
	int getVersion();
	void hdsGolireInainte(bool golire, bool pastreazaSursele = false);

	PSignal1<void, int> scanProgress;
	PSignal1<void, int> scanCompleted;
};

#endif
