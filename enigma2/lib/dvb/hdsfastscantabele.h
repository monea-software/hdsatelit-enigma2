/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsfastscantabele.h: reading the two FastScan tables of M7 operators (Skylink, Canal Digitaal, TV Vlaanderen,
 * TeleSAT, HD Austria, Diveo, AustriaSat...), those required by fast channel search (eFastScan, lib/dvb/hdsfastscan.h):
 *   - FNT (table_id 0xBC): network, with its transponders: satellite delivery descriptor (0x43), service list (0x41:
 *     id and type) and channel numbers (0x83, FastScan form: 14-bit number and a "hidden" flag, not the
 *     10-bit DVB form);
 *   - FST (table_id 0xBD): services, each with onid/tsid/sid, default PIDs (video, audio, ECM, PCR) and
 *     service descriptor (0x48: type, provider, name). Sections
 * have the DVB long form (EN 300 468 ch. 5.1.1), with CRC32 at the end; satellite numbers are BCD.
 *
 * Written from scratch, without libdvbsi++ classes, so that all reading is guarded: each length is checked against the
 * end of its loop; a loop that goes past the end only breaks its element and what follows in the same loop, it never
 * reads outside the section. Pure functions only, without enigma2: lib/dvb/hdsfastscan.cpp uses them, and PC tests
 * (teste/fastscan/) compile them on their own.
 */

#ifndef __lib_dvb_hdsfastscantabele_h
#define __lib_dvb_hdsfastscantabele_h

#include <stdint.h>
#include <stddef.h>
#include <string>
#include <vector>

#ifndef SWIG
namespace hdsfastscan
{

enum
{
	TID_FNT = 0xBC,
	TID_FST = 0xBD
};

/* a channel number from the FNT 0x83 descriptor */
struct Canal
{
	uint16_t sid;
	uint16_t numar;   /* 14 bits */
	bool ascuns;
};

/* a service from the FNT 0x41 descriptor (service list) */
struct ServiciuTp
{
	uint16_t sid;
	uint8_t tip;
};

/* a transponder from the FNT loop; delivery values are already translated into enigma2 units */
struct Transponder
{
	uint16_t tsid, onid;
	bool areLivrare;          /* descriptor 0x43 was found and read */
	unsigned int frecventa;   /* kHz */
	unsigned int simboluri;   /* symbols per second */
	int pozitie;              /* tenths of a degree, 0..3599 (west as 3600 - x), as orbital_position */
	int polarizare;           /* 0 H, 1 V, 2 L, 3 R (as eDVBFrontendParametersSatellite) */
	int fec;                  /* as eDVBFrontendParametersSatellite::FEC_* (unknown -> FEC_Auto) */
	int sistem;               /* 0 DVB-S, 1 DVB-S2 */
	int modulatie;            /* 0 auto, 1 QPSK, 2 8PSK, 3 16QAM (8PSK on DVB-S -> QPSK) */
	int rolloff;              /* 0 = 0,35; 1 = 0,25; 2 = 0,20 */
	std::vector<ServiciuTp> servicii;
	std::vector<Canal> canale;
};

/* a service from FST */
struct Serviciu
{
	uint16_t onid, tsid, sid;
	uint16_t pidVideo, pidSunet, pidEcmVideo, pidEcmSunet, pidPcr;
	bool areDescriptor;       /* descriptor 0x48 was found */
	uint8_t tip;
	std::string furnizor;     /* bytes from the table (passed through convertDVBUTF8 in enigma2) */
	std::string nume;
};

struct Fnt
{
	int versiune;
	int numarSectiune, ultimaSectiune;
	std::string numeRetea;    /* bytes of descriptor 0x40 */
	std::vector<Transponder> transpondere;
};

struct Fst
{
	int versiune;
	int numarSectiune, ultimaSectiune;
	std::vector<Serviciu> servicii;
};

/* MPEG-2 CRC32 (polynomial 0x04C11DB7) over the whole section, with the CRC at the end included: 0 = good section */
uint32_t crc32(const uint8_t *date, size_t lungime);

/* entire section length (3 + section_length), or 0 if the header does not fit in the length */
size_t lungimeSectiune(const uint8_t *s, size_t lungime);

/* reads a whole FNT / FST section (header, loop, without verifying CRC: the receiver verifies it); false =
   not the requested table or header is corrupted (nothing read); corrupted elements in loops are skipped */
bool citesteFnt(const uint8_t *s, size_t lungime, Fnt &fnt);
bool citesteFst(const uint8_t *s, size_t lungime, Fst &fst);

/* satellite delivery descriptor (0x43): d indicates the tag, length = how many bytes are from d to the end of
   the loop; false if too short */
bool citesteLivrareSatelit(const uint8_t *d, size_t lungime, Transponder &tp);

/* orbital position from BCD (e.g., 0x0235 + east = 235; 0x0010 + west = 3500) */
int pozitieOrbitala(uint16_t bcd, bool est);

/* splits a file with sections appended one after another (form of *_FST*.bin / *_FNT*.bin files that the plugin reads
   from /tmp): each element is a whole section; a section cut at the end of the file is left aside */
std::vector<std::string> imparteSectiuni(const std::string &continut);

}
#endif

#endif
