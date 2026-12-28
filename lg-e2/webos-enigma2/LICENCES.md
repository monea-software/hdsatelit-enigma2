# Licences of HD Satelit E2 for LG televisions

The complete texts are in the application: folder `usr/share/hdsatelit/licente` and the screen Information > Licences.

- **The application** (this folder, ../android-enigma2, ../tuner-retea/pc/dvbfals): GPL-2.0-only, Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit). `bridge` is linked with the static glibc of the openlgtv toolchain (LGPL-2.1-or-later).
- **Enigma2 of the image**: GPL-2.0-only. HD Satelit 0.8.2, commit `c90c7a7051ce4133e08cd047b4eca4aa386babc1`, build layer `b69c082661d7f674968ab1a6015cef473a4eb76a`, archive `hdsatelit-0.8.2-viper4kv20-20261222.zip` (sha256 `ce7014189d2b800fe864139e981b955cd6bc2c0e57fe1b53669710cdb3bdba16`).
- **glibc**: LGPL-2.1-or-later, changed by `../android-enigma2/sistem/repara_libc.py`.
- **enigma2-plugin-extensions-legalonlinetv** 2026.12.25: GPL-2.0-only & CC0-1.0 & Unlicense, from https://stb.hdsatelit.com/feed/externe/feed-070/cortexa15hf-neon-vfpv4/enigma2-plugin-extensions-legalonlinetv_2026.12.25_all.ipk
- No closed program of the maker of a receiver and no file of LG is in the package.

## Parts with their own licence

- BusyBox 1.36.1, glibc 2.40, rsync: GPL-2.0-only & GPL-3.0-or-later & LGPL-2.1-or-later & MIT
- mpegts.js 1.8.0: Apache-2.0
- FFmpeg 8.1.3 (libavcodec): LGPL-2.1-or-later
- emscripten 6.0.9: MIT | NCSA
- musl (emscripten 6.0.9): MIT
- compiler-rt (emscripten 6.0.9): Apache-2.0-with-LLVM-exception
- dlmalloc 2.8.6 (emscripten 6.0.9): CC0-1.0
- FFmpeg (libavcodec, libavutil, libswresample): GPL-3.0-or-later AND LicenseRef-Fraunhofer-FDK-MPEG-H
- gst-libav 1.28: LGPL-2.1-or-later
- GStreamer asfdemux: LGPL-2.0-or-later
- GStreamer mpegpsdemux: LGPL-2.0-or-later
- GStreamer dvdsubparse: LGPL-2.0-or-later
- libdvdread 6.1.3: GPL-2.0-or-later
- libdvdnav 6.1.1: GPL-2.0-or-later
- libdreamdvd: GPL-2.0-or-later & LGPL-2.1-or-later
- libdvbcsa 1.2.0: GPL-2.0-or-later
- fuse-exfat 1.4.0, exfatprogs 1.2.6: GPL-2.0-or-later & LGPL-2.0-only
- OpenVPN 2.6.15: GPL-2.0-only
- Material Symbols (pictogramele meniului): Apache-2.0
- Fraunhofer MPEG-H 4.0.0: Fraunhofer-FDK-MPEG-H
- Unicode CLDR: Unicode-3.0

## Fonts

- HDS Emoji (Noto Emoji): OFL-1.1
- HDS Emoji Color (Twemoji): CC-BY-4.0
- Open Sans (HdsRegular, HdsBold, HdsCond): OFL-1.1
- Atkinson Hyperlegible: OFL-1.1
- Barlow, Barlow Semi Condensed: OFL-1.1
- PT Sans, PT Sans Narrow: OFL-1.1
- Open Sans, Noto Sans (HDSatelit): OFL-1.1
- Bitstream Vera Sans Mono Bold: Bitstream-Vera
- DejaVu Sans Mono Bold: Bitstream-Vera
- ae_AlMateen: GPL
- Tiresias Infofont, Tiresias PCfont: GPL-3.0-or-later
- pdf.ttf (Tesseract): Apache-2.0

## Packages of the system
This is the list of the image; its drivers, firmware and web browser are not in this package.

| Component | Version | Licence |
|---|---|---|
| acl | 2.4.0 | LGPL-2.1-or-later |
| aio-grab | 2.0+git | GPL-2.0-only |
| alsa-lib | 1.2.16.1 | GPL-2.0-or-later AND LGPL-2.1-only |
| alsa-state | 0.2.0 | GPL-2.0-or-later AND MIT |
| alsa-ucm-conf | 1.2.16.1 | BSD-3-Clause |
| alsa-utils | 1.2.16 | GPL-2.0-only |
| avahi | 0.9~rc5 | LGPL-2.1-or-later |
| avahi-libnss-mdns | 0.15.1 | LGPL-2.1-or-later |
| base-files | 3.0.14 | GPL-2.0-only |
| base-passwd | 3.6.8 | GPL-2.0-only |
| bash | 5.3 | GPL-3.0-or-later |
| bluez5 | 5.87 | GPL-2.0-or-later AND LGPL-2.1-or-later |
| brotli | 1.2.1 | MIT |
| busybox | 1.38.0 | GPL-2.0-only AND bzip2-1.0.6 |
| bzip2 | 1.0.8 | bzip2-1.0.6 |
| ca-certificates | 20260816 | GPL-2.0-or-later AND MPL-2.0 |
| cairo | 1.17.4 | LGPL-2.1-only OR MPL-1.1 |
| cdparanoia | 10.2 | LGPL-2.1-only |
| coreutils | 9.12 | GPL-3.0-or-later |
| curl | 8.23.0 | curl |
| dav1d | 1.5.4 | BSD-2-Clause |
| dbus | 1.16.2 | AFL-2.1 OR GPL-2.0-or-later |
| dinobot-lib-helper | 1.0 | GPL-2.0-or-later |
| dinobot-pvr | 1.0 | GPL-2.0-or-later |
| dnsmasq | 2.93 | GPL-2.0-only OR GPL-3.0-only |
| dosfstools | 4.2 | GPL-3.0-only |
| dropbear | 2026.94 | BSD-2-Clause AND BSD-3-Clause AND MIT AND Unlicense AND WTFPL |
| e2fsprogs | 1.47.4 | GPL-2.0-only AND BSD-3-Clause AND GPL-2.0-only AND LGPL-2.0-only AND MIT |
| early-configure | 20101009 | GPL-2.0-or-later |
| elfutils | 0.197 | GPL-2.0-or-later OR LGPL-3.0-or-later |
| enigma2-hdsatelit | 0.8.2+git | GPL-2.0-only |
| enigma2-plugin-extensions-hdstunerretea | 0.1.5 | GPL-2.0-only |
| enigma2-plugin-systemplugins-hdsrutevechi | 0.1.0 | GPL-2.0-only |
| ethtool | 7.2 | GPL-2.0-or-later |
| eudev | 3.2.15 | GPL-2.0-or-later AND LGPL-2.1-or-later AND LGPL-2.1-or-later |
| exfatprogs | 1.4.3 | GPL-2.0-only |
| expat | 2.9.0 | MIT |
| fake-hwclock | 1.0 | GPL-2.0-or-later |
| ffmpeg | 9.0.2 | GPL-3.0-or-later |
| flac | 1.5.0 | GFDL-1.3-no-invariants-or-later AND GPL-2.0-or-later AND LGPL-2.1-or-later AND BSD-3-Clause |
| fontconfig | 2.18.3 | MIT AND LicenseRef-PD |
| freetype | 2.15.0 | MIT AND (FTL OR GPL-2.0-or-later) |
| fribidi | 1.0.17 | LGPL-2.1-or-later |
| fuse | 2.9.9 | GPL-2.0-only AND LGPL-2.0-only |
| fuse-exfat | 1.4.0 | GPL-2.0-or-later |
| gcc-runtime | 16.2.0 | GPL-3.0-or-later WITH GCC-exception-3.1 |
| gdk-pixbuf | 2.44.8 | LGPL-2.1-or-later |
| giflib | 6.1.3 | MIT |
| glib-2.0 | 2.90.0 | BSD-3-Clause AND GCR-docs AND LGPL-2.1-or-later |
| glib-networking | 2.90.0 | LGPL-2.1-or-later |
| glibc | 2.44+git | GPL-2.0-only AND LGPL-2.1-or-later |
| glibc-locale | 2.44+git | GPL-2.0-only AND LGPL-2.1-or-later |
| gmp | 6.3.0 | GPL-2.0-or-later OR LGPL-3.0-or-later |
| gnutls | 3.8.13 | LGPL-2.1-or-later |
| gobject-introspection | 1.86.0 | GPL-2.0-or-later AND LGPL-2.0-or-later AND MIT |
| gstreamer1.0 | 1.28.8 | LGPL-2.1-or-later |
| gstreamer1.0-libav | 1.28.8 | LGPL-2.1-or-later |
| gstreamer1.0-plugin-dvbmediasink | 1.0+git | GPL-2.0-only |
| gstreamer1.0-plugin-hds-dts-ac3 | 1.0 | GPL-3.0-or-later |
| gstreamer1.0-plugin-hds-mpegh | 1.0 | BSD-3-Clause |
| gstreamer1.0-plugins-bad | 1.28.8 | LGPL-2.1-or-later |
| gstreamer1.0-plugins-base | 1.28.8 | LGPL-2.1-or-later |
| gstreamer1.0-plugins-good | 1.28.8 | LGPL-2.1-or-later |
| gstreamer1.0-plugins-ugly | 1.28.8 | LGPL-2.1-or-later |
| harfbuzz | 14.6.0 | MIT |
| hdparm | 9.65 | BSD-2-Clause AND hdparm |
| hds-calibration-assets | 1.0 | GPL-2.0-only |
| hds-ceas-pornire | 1.0 | GPL-2.0-only |
| hds-edge-tts | 7.4.2 | LGPL-3.0-only AND MIT |
| hds-enigma2-compat | 2.7+hds1 | GPL-2.0-only |
| hds-ftp-web | 2.1.70 | BSD-3-Clause AND MIT |
| hds-navigator | 0.7.0 | GPL-2.0-only AND MIT |
| hds-ocdm | 0.1 | GPL-2.0-only |
| hds-ocr | 0.2.1 | MIT |
| hds-ocr-modele | 4.1.0+git87416418 | Apache-2.0 |
| hds-reparatie-restaurare | 0.1.0 | GPL-2.0-only |
| hds-software-video | 1.0 | GPL-2.0-only |
| hdsatelit-ajutor | 2026.11.29.2 | GPL-2.0-only |
| hdsatelit-base | 0.1.0 | MIT |
| hdsatelit-bluetooth-usb | 1.0 | MIT |
| hdsatelit-bootlogo | 0.5.0 | GPL-2.0-only (ours) |
| hdsatelit-cauta-dictionar | 2026.12.05.2 | GPL-2.0-only |
| hdsatelit-cron | 1.0 | GPL-2.0-only |
| hdsatelit-drivere-feed | 0.1.10 | MIT |
| hdsatelit-feed | 0.1.7 | GPL-2.0-only |
| hdsatelit-fonturi-emoji | 3.002 | OFL-1.1 AND CC-BY-4.0 |
| hdsatelit-fonturi-tiresias | 1.0 | GPL-3.0-or-later |
| hdsatelit-ipv6 | 0.1.0 | GPL-2.0-only |
| hdsatelit-jurnal | 0.1.0 | GPL-2.0-only |
| hdsatelit-limbi-mari | 1.0 | GPL-2.0-only |
| hdsatelit-netguard | 0.1.3 | GPL-2.0-only (ours) |
| hdsatelit-noduri | 0.1.1 | GPL-2.0-only (ours) |
| hdsatelit-nume-local | 0.2.4 | GPL-2.0-only |
| hdsatelit-opensubtitles | 1.0 | GPL-2.0-only (ours) |
| hdsatelit-retea-wifi-receptor | 0.1.0 | GPL-2.0-only |
| hdsatelit-skin | 0.8.2 | GPL-2.0-only (ours) |
| hdsatelit-ssh | 0.1.0 | GPL-2.0-only |
| hdsatelit-streaming-dovedit | 1.0 | GPL-2.0-only |
| hdsatelit-tailscale | 1.106.7 | BSD-3-Clause AND BSD-2-Clause AND MIT AND Apache-2.0 |
| hdsatelit-tunere-usb | 1.0 | MIT |
| hdsatelit-watchdog | 0.1.0 | GPL-2.0-only (ours) |
| hdsatelit-wifi-8821cu | 5.12.0.4+git | GPL-2.0-only |
| hdsatelit-wifi-usb | 1.0 | MIT |
| hdsatelit-zerotier | 1.16.2 | MPL-2.0 AND BSD-3-Clause AND MIT AND Apache-2.0 |
| hostapd | 2.12 | BSD-3-Clause |
| icu | 78.3 | ICU AND MIT |
| init-ifupdown | 1.0 | GPL-2.0-only |
| initscripts | 1.0 | GPL-2.0-only |
| iproute2 | 7.3.0 | GPL-2.0-or-later |
| iptables | 1.8.13 | GPL-2.0-or-later |
| iw | 6.17 | ISC |
| json-c | 0.19 | MIT |
| kmod | 34.2 | GPL-2.0-or-later AND LGPL-2.1-or-later AND LGPL-2.1-or-later |
| lame | 4.0 | LGPL-2.0-or-later |
| lcms | 2.19.1 | MIT |
| leptonica | 1.87.0 | BSD-2-Clause |
| libaacs | 0.11.1+git | LGPL-2.1-or-later |
| libarchive | 3.8.10 | BSD-2-Clause |
| libavif | 1.4.2 | BSD-2-Clause AND BSD-3-Clause AND IJG |
| libbluray | v1.4.0+git | GPL-2.0-only |
| libcap | 2.78 | (BSD-3-Clause OR GPL-2.0-only) AND (BSD-3-Clause OR LGPL-2.0-or-later) |
| libcap-ng | 0.9.6 | GPL-2.0-or-later AND LGPL-2.1-or-later |
| libdaemon | 0.14 | LGPL-2.1-or-later |
| libdca | 0.0.7+git | GPL-2.0-or-later |
| libdreamdvd | 1.1+git | GPL-2.0-or-later |
| libdvbcsa | 1.2.0+git | GPL-2.0-or-later |
| libdvbsi++ | 0.3.9+git | LGPL-2.1-only |
| libdvdcss | 1.6.0 | GPL-2.0-only |
| libdvdnav | 7.0.0 | GPL-2.0-or-later |
| libdvdread | 7.1.1 | GPL-2.0-or-later |
| libepoxy | 1.5.10 | MIT |
| libffi | 3.8.0 | MIT |
| libgcc | 16.2.0 | GPL-3.0-or-later WITH GCC-exception-3.1 |
| libgcrypt | 1.12.4 | BSD-3-Clause AND LGPL-2.1-or-later |
| libgpg-error | 1.61 | GPL-2.0-or-later AND LGPL-2.1-or-later |
| libgudev | 238 | LGPL-2.1-only |
| libidn2 | 2.3.8 | Unicode-DFS-2016 AND (GPL-2.0-or-later OR LGPL-3.0-only) |
| libjpeg-turbo | 2.1.5.1 | BSD-3-Clause |
| libmnl | 1.0.5 | LGPL-2.1-or-later |
| libnl | 3.12.0 | LGPL-2.1-only |
| libnss-llmnr | git | LGPL-2.1-or-later |
| libogg | 1.3.6 | BSD-3-Clause |
| libopus | 1.6.1 | BSD-3-Clause |
| libpam | 1.7.3 | BSD-3-Clause OR GPL-2.0-or-later |
| libpcre2 | 10.49 | BSD-2-Clause AND BSD-3-Clause AND MIT |
| libpng | 1.6.59 | Libpng |
| libpsl | 0.23.3 | MIT |
| libsigc++-3 | 3.6.0 | LGPL-3.0-only |
| libsndfile1 | 1.2.2 | LGPL-2.1-only |
| libsolv | 0.7.40 | BSD-3-Clause |
| libsoup | 3.8.0 | LGPL-2.0-only |
| libtasn1 | 4.21.0 | LGPL-2.1-or-later |
| libtheora | 1.2.0 | BSD-3-Clause |
| libubox | 1.0.1+git | GPL-2.0-only |
| libunistring | 1.5 | GPL-2.0-or-later OR LGPL-3.0-or-later |
| libusb1 | 1.0.30 | LGPL-2.1-or-later |
| libvorbis | 1.3.7 | BSD-3-Clause |
| libvpx | 1.17.0 | BSD-3-Clause |
| libwebp | 1.6.0 | BSD-3-Clause |
| libx11-compose-data | 1.8.12 | BSD-1-Clause AND HPND AND HPND-sell-variant AND ISC AND MIT |
| libxcrypt | 4.5.2 | 0BSD AND BSD-3-Clause AND LGPL-2.1-only |
| libxkbcommon | 1.13.2 | HPND AND HPND-sell-variant AND MIT AND MIT-open-group AND X11 |
| libxml2 | 2.15.4 | MIT |
| libxslt | 1.1.45 | MIT |
| linux-dinobot | 4.4.35 | GPL-2.0-only |
| linux-firmware | 20261019 | LicenseRef-Firmware-atheros-firmware AND GPL-2.0-or-later AND LicenseRef-Firmware-dib0700 AND LicenseRef-Firmware-ralink-firmware AND LicenseRef-Firmware-rtlwifi-firmware |
| lz4 | 1.10.0 | BSD-2-Clause OR GPL-2.0-or-later |
| lzo | 2.10 | GPL-2.0-or-later |
| modutils-initscripts | 1.0 | MIT |
| modutils-loadscript | 2 | GPL-2.0-only |
| mpeghdec | 4.0.0 | LicenseRef-Fraunhofer-FDK-MPEG-H |
| mpg123 | 1.33.7 | LGPL-2.1-only |
| mt7601u | 3.0.0.4+git | GPL-2.0-only |
| mt7610u | 3.0.0.2+git | GPL-2.0-only |
| mtools | 4.0.49 | GPL-3.0-only |
| ncurses | 6.6 | MIT |
| ne10 | 1.2.1+git | BSD-3-Clause |
| netbase | 6.6 | GPL-2.0-only |
| nettle | 4.0 | GPL-2.0-or-later OR LGPL-3.0-or-later |
| nghttp2 | 1.70.0 | MIT |
| nspr | 4.39 | GPL-2.0-only OR LGPL-2.1-only OR MPL-2.0 |
| ntfs-3g-ntfsprogs | 2026.9.28 | GPL-2.0-only AND LGPL-2.0-only |
| odhcp6c | git | GPL-2.0-or-later |
| ofgwrite | 5.x+git | GPL-2.0-or-later |
| opencore-amr | 0.1.6 | Apache-2.0 |
| openjpeg | 2.5.4 | BSD-2-Clause |
| openresolv | 3.17.4 | BSD-2-Clause |
| openssh | 10.6p1 | BSD-2-Clause AND BSD-3-Clause AND ISC AND MIT |
| openssl | 4.1.0 | Apache-2.0 |
| openssl3-compat | 3.5.9 | Apache-2.0 |
| openvpn | 2.7.8 | GPL-2.0-only |
| opkg | 0.10.0 | GPL-2.0-or-later |
| opkg-arch-config | 1.0 | MIT |
| opkg-utils | 0.7.0 | GPL-2.0-or-later |
| orc | 0.4.44 | BSD-2-Clause AND BSD-3-Clause |
| packagegroup-base | 1.0 | MIT |
| packagegroup-core-boot | 1.0 | MIT |
| pango | 1.58.2 | LGPL-2.0-or-later |
| parted | 3.8 | GPL-3.0-or-later |
| partitions-by-name | 1.8.2 | GPL-2.0-or-later |
| pcsc-lite | 2.5.1 | BSD-3-Clause |
| pixman | 0.46.4 | HPND-sell-variant AND MIT |
| procps | 4.0.7 | GPL-2.0-or-later AND LGPL-2.0-or-later |
| pulseaudio | 17.0 | BSD-3-Clause AND LGPL-2.1-or-later AND MIT |
| python3 | 3.14.9 | PSF-2.0 |
| python3-aiohappyeyeballs | 2.7.1 | PSF-2.0 |
| python3-aiohttp | 3.14.5 | Apache-2.0 |
| python3-aiosignal | 1.4.0 | Apache-2.0 |
| python3-appdirs | 1.4.4 | MIT |
| python3-async-timeout | 4.0.3 | Apache-2.0 |
| python3-attr | 0.3.2 | MIT |
| python3-attrs | 26.1.0 | MIT |
| python3-automat | 25.4.16 | MIT |
| python3-backports-lzma | 0.0.14 | BSD-3-Clause |
| python3-bcrypt | 5.0.0 | Apache-2.0 |
| python3-certifi | 2026.10.19 | ISC |
| python3-cffi | 2.1.1 | MIT-0 |
| python3-charset-normalizer | 3.5.2 | MIT |
| python3-compat2 | 1.0 | GPL-2.0-or-later |
| python3-constantly | 23.10.4 | MIT |
| python3-cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause |
| python3-frozenlist | 1.8.0 | Apache-2.0 |
| python3-future | 1.0.0 | MIT |
| python3-hyperlink | 21.0.0 | MIT |
| python3-idna | 3.20 | BSD-3-Clause AND Python-2.0 AND Unicode-TOU |
| python3-incremental | 24.11.0 | MIT |
| python3-multidict | 6.7.1 | Apache-2.0 |
| python3-multipart | 1.3.1 | MIT |
| python3-mutagen | 1.47.0 | GPL-2.0-only |
| python3-netifaces | 0.11.0 | MIT |
| python3-outcome | 1.3.0.post0 | Apache-2.0 AND MIT |
| python3-pexpect | 4.9.0 | ISC |
| python3-pillow | 12.3.0 | MIT-CMU |
| python3-process | 1.0 | GPL-2.0-or-later |
| python3-propcache | 0.4.1 | Apache-2.0 |
| python3-ptyprocess | 0.7.0 | ISC |
| python3-puremagic | 2.2.0 | LGPL-3.0-only |
| python3-pyasn1 | 0.6.4 | BSD-2-Clause |
| python3-pyasn1-modules | 0.4.2 | BSD-2-Clause |
| python3-pycairo | 1.29.1 | LGPL-2.1-only AND MPL-1.1 |
| python3-pycparser | 3.11 | BSD-3-Clause |
| python3-pygobject | 3.58.1 | LGPL-2.1-only |
| python3-pyopenssl | 26.4.0 | Apache-2.0 |
| python3-pyserial | 3.5 | BSD-3-Clause |
| python3-pysocks | 1.7.1 | BSD-3-Clause |
| python3-pyusb | 1.3.1 | BSD-3-Clause |
| python3-requests | 2.33.1 | Apache-2.0 |
| python3-service-identity | 26.1.0 | MIT |
| python3-six | 1.17.0 | MIT |
| python3-sniffio | 1.3.1 | Apache-2.0 OR MIT |
| python3-sortedcontainers | 2.4.0 | Apache-2.0 |
| python3-tmdbsimple | 2.9.1 | GPL-3.0-only |
| python3-treq | 25.5.0 | MIT |
| python3-trio | 0.34.0 | Apache-2.0 AND MIT |
| python3-twisted | 26.4.0 | MIT |
| python3-typing-extensions | 4.16.0 | PSF-2.0 |
| python3-urllib3 | 2.8.0 | MIT |
| python3-yarl | 1.25.1 | Apache-2.0 |
| python3-zopeinterface | 8.2 | ZPL-2.1 |
| rc-local | 1.0 | GPL-2.0-or-later |
| readline | 8.3 | GPL-3.0-or-later |
| resizerootfs | 1.0 | GPL-2.0-or-later |
| rt8188fu | git | GPL-2.0-only |
| rt8814au | 4.3.21+git | GPL-2.0-only |
| rt8821cu | 5.12.0.4+git | GPL-2.0-only |
| rt8822cu | 1.0+git | GPL-2.0-only |
| rtl8192eu | 5.11.2.3+git | LGPL-3.0-only |
| rtl8192fu | 1.0+git | GPL-2.0-only |
| rtl8821au | 1.0+git | GPL-2.0-only |
| rtl8852bu | 1.0+git | GPL-2.0-only |
| rtl8852cu | 1.0+git | GPL-2.0-only |
| rtl88x2bu | 5.8.7+git | GPL-2.0-only |
| rtl88xxau | 5.6.4.2+git | GPL-2.0-only |
| rtmpdump | 2.6+git | GPL-2.0-only |
| run-postinsts | 1.0 | MIT |
| sdparm | 1.12 | BSD-3-Clause |
| sg3-utils | 1.49 | BSD-2-Clause AND GPL-2.0-or-later |
| shadow | 4.20.3 | BSD-3-Clause |
| shadow-securetty | 4.6 | MIT |
| shared-mime-info | 2.5.1 | GPL-2.0-only |
| speex | 1.2.1 | BSD-3-Clause |
| sqlite3 | 3.54.1 | blessing |
| srt | 1.5.7 | MPL-2.0 |
| stb-hwclock | 1.2 | GPL-2.0-or-later |
| sysvinit | 3.14 | GPL-2.0-or-later |
| sysvinit-inittab | 2.88dsf | GPL-2.0-or-later |
| taglib | 2.3.2 | LGPL-2.1-only OR MPL-1.1 |
| tesseract | 5.5.3 | Apache-2.0 |
| tiff | 4.7.2 | BSD-4.3TAHOE AND libtiff |
| tremor | 20180319 | BSD-3-Clause |
| ttf-dejavu | 2.37 | Bitstream-Vera |
| ttyrun | 2.44.1 | MIT |
| tuxbox-common | 1.0+git | GPL-2.0-only |
| tzdata | 2026e | BSD-3-Clause AND LicenseRef-PD |
| uavs3d | 1.2.0+git | BSD-3-Clause |
| udev-extraconf | 1.1 | MIT |
| update-rc.d | 0.8+git | GPL-2.0-or-later |
| usb-modeswitch | 2.6.2 | GPL-2.0-only |
| usb-modeswitch-data | 20251207 | GPL-2.0-only |
| util-linux | 2.42.4 | GPL-2.0-or-later AND LGPL-2.1-or-later AND BSD-2-Clause AND BSD-3-Clause AND MIT AND LGPL-2.1-or-later AND BSD-2-Clause AND BSD-3-Clause AND MIT |
| util-linux-libuuid | 2.42.4 | BSD-3-Clause |
| volatile-media | 2.0 | GPL-2.0-or-later |
| vsftpd | 3.0.5 | GPL-2.0-only |
| wavpack | 5.6.0 | BSD-3-Clause |
| wget | 1.25.0 | GPL-3.0-only |
| wireguard-tools | 1.0.20260223 | GPL-2.0-only |
| wireless-regdb | 2026.09.03 | ISC |
| wireless-tools | 30.pre9 | GPL-2.0-only AND (BSD-3-Clause OR LGPL-2.1-only OR MPL-1.1) |
| woff2 | 1.0.2 | MIT |
| wpa-supplicant | 2.12 | BSD-3-Clause |
| wpewebkit | 2.54.0 | BSD-2-Clause AND LGPL-2.0-or-later |
| x264 | r3039+git | GPL-2.0-only |
| xz | 5.8.4 | 0BSD |
| zlib | 1.3.2 | Zlib |
| zstd | 1.5.7 | BSD-3-Clause OR GPL-2.0-only |
