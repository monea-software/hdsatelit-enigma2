// Copyright 2026 moneasoftware.com & hdsatelit.com
// SPDX-License-Identifier: GPL-2.0-or-later
// The two functions that RHVoice 1.19 takes from Boost (src/core/voice.cpp), so that Boost is not needed for the build.
#pragma once
#include <locale>
#include <string>
namespace boost {
inline std::string to_lower_copy(std::string s, const std::locale& l = std::locale()) {
    for (auto& c : s) c = std::tolower(c, l);
    return s;
}
inline std::string replace_all_copy(std::string s, const std::string& a, const std::string& b) {
    for (size_t p = 0; (p = s.find(a, p)) != std::string::npos; p += b.size()) s.replace(p, a.size(), b);
    return s;
}
}
