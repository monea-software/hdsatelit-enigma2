# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
# RBX2212A: SDL2 looks for ccache by itself (option SDL_CCACHE) and starts it without the settings of the build: when ccache is among the
# host tools (the faster WebKit builds), it stopped on /oe/build-enviroment-60/ccache.conf ("temporary_dir is considered unsafe").
EXTRA_OECMAKE:append:hk1rboxr1 = " -DSDL_CCACHE=OFF"
