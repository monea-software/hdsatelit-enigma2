#!/bin/bash
# LNX1112A: proba GStreamer pe un flux TS local, cu pluginurile pachetului
docker run --rm -v "$HOME/lnx1112a/out:/out:ro" hdsatelit/lnx1112a:1 bash -c '
A=/out/opt/hdsatelit; export LD_LIBRARY_PATH=$A/usr/lib/hds/lib GST_PLUGIN_SYSTEM_PATH_1_0=$A/usr/lib/hds/gst GST_PLUGIN_PATH_1_0=$A/usr/lib/hds/gst GST_PLUGIN_SCANNER=$A/usr/lib/hds/gst-plugin-scanner GST_REGISTRY_1_0=/tmp/reg.bin
mkdir -p /tmp/w; cd /tmp/w
ffmpeg -loglevel error -f lavfi -i testsrc=size=1280x720:rate=25 -f lavfi -i sine=frequency=440 -t 20 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a mp2 -f mpegts test.ts
python3.13 -m http.server 8000 --bind 127.0.0.1 >/dev/null 2>&1 & sleep 1
GST_DEBUG=2 timeout 15 $A/usr/bin/gst-launch-1.0 -m playbin uri=http://127.0.0.1:8000/test.ts video-sink=fakesink audio-sink=fakesink 2>&1 | grep -vi "^$" | tail -15
echo ---- file
GST_DEBUG=2 timeout 8 $A/usr/bin/gst-launch-1.0 -m playbin uri=file:///tmp/w/test.ts video-sink=fakesink audio-sink=fakesink 2>&1 | tail -6'
