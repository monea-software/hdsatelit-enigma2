/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsreleut2.h: recognizes the path of a channel placed through the local image T2-MI relay (Hds/DabT2,
 * port 8889, "http://127.0.0.1:8889/t2/<stream>/<plp>", see buchete.py). Channel change log (hdsjurnalzap) is
 * started only for tuner channels; internet streams remain out (they would fill hds-zap.log), but switches on
 * the T2 relay must be visible, with times and failures (test on Octagon SF8008 Supreme, 06.11.2026: no row).
 * Only <string>, so it can test itself on PC (tests/test_supreme_defecte_071.py).
 */
#ifndef __lib_service_hdsreleut2_h
#define __lib_service_hdsreleut2_h

#include <string>

static inline bool hdsEsteReleuT2(const std::string &cale)
{
	/* path comes decoded ("http://127.0.0.1:8889/t2/..."); the form with "%3a" is also received, as it stands in bouquets */
	static const char *const forme[] = {
		"http://127.0.0.1:8889/t2/", "http://localhost:8889/t2/",
		"http%3a//127.0.0.1%3a8889/t2/", "http%3a//localhost%3a8889/t2/",
	};
	std::string mic(cale.substr(0, 40));
	for (std::string::size_type i = 0; i < mic.size(); ++i)
		if (mic[i] >= 'A' && mic[i] <= 'Z')
			mic[i] = mic[i] - 'A' + 'a';
	for (unsigned i = 0; i < sizeof(forme) / sizeof(forme[0]); ++i)
	{
		std::string f(forme[i]);
		if (mic.compare(0, f.size(), f) == 0)
			return true;
	}
	return false;
}

/*
 * MI7 (15.11.2026): tp= field from the zap log failure row (hdsjurnalzap.cpp, textCanal) for the channel placed through relay.
 * Channel list does not know the transponder of a stream, so the row wrote "tp=?"; now it writes the feed and PLP from the
 * path: "http://127.0.0.1:8889/t2/<feed>/<plp>" -> "t2/<feed>/<plp>". Without spaces (tp= remains a single word): it stops
 * at space, quotes, ':', '?', '#' and after the second '/'. Empty when path is not relay's; "t2/?" when feed is missing.
 */
static inline std::string hdsReleuT2Tp(const std::string &cale)
{
	if (!hdsEsteReleuT2(cale))
		return std::string();
	std::string mic(cale);
	for (std::string::size_type i = 0; i < mic.size(); ++i)
		if (mic[i] >= 'A' && mic[i] <= 'Z')
			mic[i] = mic[i] - 'A' + 'a';
	static const char marcaj[] = "8889/t2/";
	std::string::size_type p = mic.find(marcaj);
	if (p == std::string::npos)
		return std::string();
	std::string rest(cale.substr(p + sizeof(marcaj) - 1));
	std::string tp("t2/");
	int bare = 0;
	for (std::string::size_type i = 0; i < rest.size(); ++i)
	{
		char c = rest[i];
		if (c == ' ' || c == '\t' || c == '"' || c == ':' || c == '?' || c == '#' || c == '\r' || c == '\n')
			break;
		if (c == '/' && ++bare == 2)
			break;
		tp += c;
	}
	if (tp.size() == 3 || tp[3] == '/')
		return "t2/?";
	if (tp[tp.size() - 1] == '/')
		tp.erase(tp.size() - 1);
	return tp;
}

/* Recording also accepts an installed local decapsulator. Keep the zap
   identifier above specific to our relay, which has a known feed layout. */
static inline bool hdsT2Recordable(const std::string &path)
{
	if (hdsEsteReleuT2(path))
		return true;
	std::string prefix(path.substr(0, 24));
	for (char &c : prefix)
		if (c >= 'A' && c <= 'Z')
			c += 'a' - 'A';
	return prefix.find("http://localhost:9999/") == 0 ||
		prefix.find("http://127.0.0.1:9999/") == 0 ||
		prefix.find("http://127.0.0.2:9999/") == 0 ||
		prefix.find("http://0.0.0.0:9999/") == 0;
}

#endif
