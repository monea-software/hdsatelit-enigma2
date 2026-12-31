# LNX1112A (11.12.2026): imaginea de compilare si de impachetare a programului HD Satelit Linux de birou.
# Peste hdsatelit/e2emu:5 (Ubuntu 24.04, gcc-14, python3.13, SDL2, GStreamer baza/good/libav) adauga ce lipsea pentru
# fluxuri IPTV si MPEG-TS (plugins-bad: mpegtsdemux, h264parse, hlsdemux, dashdemux), ugly, sunet si instrumentele
# de pachet (dpkg-deb, patchelf, squashfs-tools).
FROM hdsatelit/e2emu:5
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-alsa gstreamer1.0-x gstreamer1.0-tools \
        libgstreamer-plugins-bad1.0-0 libxcb-xkb1 \
        patchelf squashfs-tools dpkg-dev fakeroot file desktop-file-utils zsync \
    && rm -rf /var/lib/apt/lists/*
