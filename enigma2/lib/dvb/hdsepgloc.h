/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 */
#ifndef __lib_dvb_hdsepgloc_h
#define __lib_dvb_hdsepgloc_h

/*
 * HDSatelit 0.8.0 (EPG1): space for guide imported by guide plugins (EPGImport and others, eEPGCache::importExternEvents).
 *
 * Until 0.7.9 the location was fixed: 100000 shows and 64 MiB calculated (EXTERN_TOTAL, EXTERN_OCTETI). On 26.11.2026
 * two receivers in Italy (DM920, SF8008) filled it with 550-750 MB of available memory: "366267 over ceiling; in guide
 * 100000" (assistants AS226 and AS230), and Italian shows, coming after others, no longer entered.
 *
 * Now the space is calculated at the start of each import, per receiver:
 *   existing guide size plus half the available RAM above the current reserve, at
 *   most what's free on the guide file's disk (epg.dat reaches ~60% of calculated bytes), never below what it
 *   was until now (the floor) nor above the ceiling, and never below
 *   what the guide already holds (otherwise, with the disk fuller after writing epg.dat, the next import would refuse everything,
 *   and replacements). The
 * number of events increases by the same amount (same proportion as the floor). Without /proc/meminfo the floor remains.
 * The import guard checks the same adaptive reserve every 512 insertions.
 *
 * All calculations in long long: on ARM32 long is 32 bits, and KiB x 1024 exceeds 2 GiB.
 * Clean function (no files, no clock), tested on PC: tests/epg1_loc_proba.cpp.
 */

struct hdsEpgLoc
{
	long long octeti;
	long long evenimente;
};

/*
 * held / tinutiEvenimente: calculated bytes and events of the current imported guide (eventData::ExternBytes,
 *   eventData::ExternCount);
 * memorieKb: MemAvailable in KiB, < 0 when unreadable;
 * rezervaKb: RAM reserved for other tasks in KiB. Swap is never added to
 * memorieKb. discKb: KiB free on the guide filesystem, < 0 when unknown;
 * podeaOcteti / podeaEvenimente: space up to 0.7.9; tavanOcteti: the most.
 */
static inline hdsEpgLoc hdsEpgLocSocotit(long long tinuti, long long tinutiEvenimente, long long memorieKb, long long rezervaKb,
	long long discKb, long long podeaOcteti, long long podeaEvenimente, long long tavanOcteti)
{
	hdsEpgLoc loc;
	long long octeti = podeaOcteti;
	if (memorieKb >= 0)
	{
		long long peste = memorieKb - rezervaKb;
		if (peste < 0)
			peste = 0;
		octeti = (tinuti > 0 ? tinuti : 0) + peste * 1024LL / 2;
		if (discKb >= 0 && octeti > discKb * 1024LL / 2)  /* coordinator: epg.dat (~60%) takes at most ~30% of free disk */
			octeti = discKb * 1024LL / 2;
	}
	if (octeti > tavanOcteti)
		octeti = tavanOcteti;
	if (octeti < podeaOcteti)
		octeti = podeaOcteti;
	if (octeti < tinuti)
		octeti = tinuti;
	loc.octeti = octeti;
	loc.evenimente = podeaOcteti > 0 ? podeaEvenimente * octeti / podeaOcteti : podeaEvenimente;
	if (loc.evenimente < tinutiEvenimente)
		loc.evenimente = tinutiEvenimente;
	return loc;
}

#endif
