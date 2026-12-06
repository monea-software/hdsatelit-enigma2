/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 * Mutarea unei singure folosiri CA cand FCC primeste decodorul vizibil.
 */
#ifndef HDS_CA_DEMUX_H
#define HDS_CA_DEMUX_H
#include <cstddef>
#include <cstdint>
namespace hdscademux {
inline bool replace(uint8_t *slots, size_t count, int data, int before, int after) {
	if (data < 0 || data >= 0xff || before < 0 || before >= 0xff || after < 0 || after >= 0xff) return false;
	if (before == after) return true;
	/* With one ID the data and decoder are registered once, not twice. Other
	 * owners of the same service keep their own occurrences of those IDs. */
	int source = -1, empty = -1;
	bool haveData = false;
	for (size_t i = 0; i < count; ++i) {
		if (slots[i] == data) haveData = true;
		if (slots[i] == before && source < 0) source = i;
		if (slots[i] == 0xff && empty < 0) empty = i;
	}
	if (!haveData || source < 0) return false;
	if (before == data) {
		if (empty < 0) return false;
		slots[empty] = after;
	} else slots[source] = after == data ? 0xff : after;
	return true;
}
}
#endif
