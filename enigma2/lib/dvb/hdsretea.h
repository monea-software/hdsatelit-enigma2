/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsretea.h: what the network table (current NIT, table_id 0x40, ETSI EN 300 468 ch. 5.2.1) read during a service
 * scan says: network ID (network_id), its name (network_name_descriptor 0x40), announced multiplexes (TSID, ONID and
 * delivery descriptor: cable 0x44, satellite 0x43, terrestrial 0x5A), logical channel numbers (LCN), and private descriptors
 * the image does not know, under the private_data_specifier (0x5F) they reside under.
 *
 * Read-only and only for /api/scanare-ultima (lib/dvb/scan.cpp fills it from the NITs that the scan reads: during
 * network search and, for information only, on cable on a frequency; see asteaptaNit below): nothing from here
 * reaches the channel list. Without enigma2, only libdvbsi++ and std, so that PC tests can compile it alone.
 *
 * Logical numbers (operator descriptors, not from EN 300 468):
 *  - 0x83 logical_channel_descriptor (IEC 62216-1, E-book EACEM): service_id 16, visible_service_flag 1, reserved 5,
 *    number 10 bits. With PDS 0x00000029 (NorDig, version 1): reserved 1, number 14 bits;
 *  - 0x88 HD simulcast logical channel (same form as 0x83, 10 bits): HD channel number on HD receivers;
 *  - 0x87 NorDig version 2 (PDS 0x29 or no PDS): channel lists (channel_list_id, name, country), each with
 *    service_id 16, visible 1, reserved 5, number 10 bits;
 *  - 0x86 only under PDS 0x000001A0 (Digi cable network in Romania, read from the receiver): pairs of 4 bytes,
 *    service_id 16 and 16-bit number, of which only the bottom 10 are used (the top 6 are 0 in the read table:
 *    television 1..252, radio from 1001). It has no visibility sign (visible = -1). A descriptor with any of the top 6
 *    bits set cannot be guessed: it remains a raw integer. Under another PDS, 0x86 means something else: raw. Any other
 * private descriptor (tag 0x80-0xFE) from the two loops is kept raw (its bytes), up to a limit, so that the first
 * scan in a new network shows what the operator sends. PDS: the one
 * from the multiplex loop, valid for the descriptors after it; without it, the one from the network loop.
 *
 * Guard: limits on networks, multiplexes, numbers, and raw bytes, so that a corrupted or huge table (a network
 * search on an entire satellite reads many NITs) does not fill the memory. An LCN descriptor with the wrong length
 * is kept raw, not read halfway.
 */

#ifndef __lib_dvb_hdsretea_h
#define __lib_dvb_hdsretea_h

#include <stdint.h>
#include <stddef.h>
#include <set>
#include <string>
#include <vector>

#ifndef SWIG
class NetworkInformationSection;

namespace hdsretea
{
	enum
	{
		/* delivery type, same values as iDVBFrontend::feSatellite / feCable / feTerrestrial */
		SISTEM_SATELIT = 0,
		SISTEM_CABLU = 1,
		SISTEM_TERESTRU = 2,
		/* descriptors */
		TAG_NUME_RETEA = 0x40,
		TAG_LIVRARE_SATELIT = 0x43,
		TAG_LIVRARE_CABLU = 0x44,
		TAG_LIVRARE_TERESTRU = 0x5A,
		TAG_PDS = 0x5F,
		TAG_LCN = 0x83,
		TAG_LCN_NORDIG_V2 = 0x87,
		TAG_LCN_HD = 0x88,
		TAG_LCN_1A0 = 0x86,            /* only under PDS_1A0. */
		PDS_NORDIG = 0x00000029,
		PDS_1A0 = 0x000001A0,
		/* plafoane */
		MAX_RETELE = 64,
		MAX_MUXURI = 1024,
		MAX_LCN = 4096,
		MAX_OCTETI_BRUTI = 16384,      /* throughout the scan, only the bytes of private descriptors. */
		MAX_NUME = 255,
		/* scan flags concerning the NIT, same values as eDVBScan::scanNetworkSearch and
		   eDVBScan::hdsNitInformativ (lib/dvb/scan.cpp checks at compile time). */
		STEAG_CAUTARE_IN_RETEA = 1,
		STEAG_NIT_INFORMATIV = 128,
	};

	/* The NIT is expected on every transponder tuned during network search and for the information-only NIT (cable
	   on a frequency). Waiting has the table limit (NetworkInformationSection::TIMEOUT, 12 s): without NIT, the
	   transponder ends after the limit with its services, like any tuned transponder. */
	inline bool asteaptaNit(int steaguri)
	{
		return (steaguri & (STEAG_CAUTARE_IN_RETEA | STEAG_NIT_INFORMATIV)) != 0;
	}

	/* Frequencies announced in the NIT enter the scan only during network search; for the information-only NIT,
	   the network goes only into the Collector and only the chosen frequency is scanned. With both flags: search. */
	inline bool adaugaFrecventeleDinNit(int steaguri)
	{
		return (steaguri & STEAG_CAUTARE_IN_RETEA) != 0;
	}

	struct Mux
	{
		unsigned tsid, onid;
		int sistem;                  /* SISTEM_* */
		unsigned f_khz;
		int sr;                      /* thousands of symbols per second; -1 for terrestrial. */
		int mod;                     /* cable: code from descriptor (1 = QAM16 ... 5 = QAM256, 0 undefined);
		                                satellite: 0 auto, 1 QPSK, 2 8PSK, 3 16QAM; -1 for terrestrial. */
		int fec;                     /* FEC_inner from descriptor (cable and satellite), -1 for terrestrial. */
		int poz;                     /* satellite: orbital position as in enigma2 (192 = 19.2 E, 3550 = 5 W); -1 otherwise. */
		int pol;                     /* satellite: 0 H, 1 V, 2 L, 3 R; -1 otherwise. */
		int s2;                      /* satellite: 1 DVB-S2, 0 DVB-S; -1 otherwise. */
	};

	struct Lcn
	{
		unsigned tsid, onid, sid;
		unsigned numar;
		int vizibil;                 /* 1 visible, 0 hidden, -1 descriptor has no sign (0x86). */
		unsigned tag;                /* TAG_LCN, TAG_LCN_HD, TAG_LCN_NORDIG_V2, TAG_LCN_1A0 */
		uint32_t pds;                /* PDS under which the descriptor resides, 0 = none. */
		int lista;                   /* 0x87: channel_list_id; -1 for the others */
	};

	struct Brut
	{
		int tsid, onid;              /* -1, -1 = network loop */
		unsigned tag;
		uint32_t pds;
		std::vector<uint8_t> octeti; /* descriptor body, without tag and length. */
	};

	struct Retea
	{
		unsigned nid;
		std::string nume;            /* bytes from network_name_descriptor, unconverted (first non-empty value). */
		std::set<uint32_t> pds;      /* all PDSs seen in the table. */
		std::vector<Mux> muxuri;
		std::vector<Lcn> lcn;
		std::vector<Brut> privati;
		bool trunchiat;              /* raw descriptors or numbers over the limit were left. */
	};

	/* Numbers from an LCN descriptor (0x83, 0x88, 0x87, 0x86 under PDS_1A0), body without tag and length. Returns false
	   when the format does not match (wrong length, different tag, different PDS at 0x87 and 0x86, high bits set at
	   0x86): in this case, the descriptor is kept raw and no number is extracted from it. */
	bool citesteLcn(unsigned tag, uint32_t pds, const uint8_t *corp, size_t lungime, unsigned tsid, unsigned onid,
		std::vector<Lcn> &iesire);

	class Colector
	{
	public:
		Colector();
		void goleste();
		/* a current NIT section; returns its network_id */
		unsigned adaugaSectiune(const NetworkInformationSection &nit);
		const std::vector<Retea> &retele() const { return m_retele; }
	private:
		Retea *retea(unsigned nid);
		void pastreazaBrut(Retea &r, int tsid, int onid, unsigned tag, uint32_t pds, const uint8_t *corp, size_t lungime);
		std::vector<Retea> m_retele;
		std::set<uint64_t> m_sectiuni;  /* sections already retrieved (nid, number, version, CRC) */
		size_t m_octeti_bruti;
	};
}
#endif

#endif
