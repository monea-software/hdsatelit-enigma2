# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: MIT
# OE 6.0: retain deferred compiler flags and the MIPS cross-build workaround.
# The distro masks only the external append that expanded these flags with :=.
BUILD_CFLAGS:remove = "-march=native"
BUILD_CXXFLAGS:remove = "-march=native"
BUILD_CPPFLAGS:remove = "-march=native"
