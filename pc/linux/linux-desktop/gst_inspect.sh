#!/bin/bash
# LNX1112A: ce plugin-uri gst vede pachetul (in container curat)
docker run --rm -v "$HOME/lnx1112a/out:/out:ro" hdsatelit/lnx1112a:1 bash -c '
A=/out/opt/hdsatelit; export LD_LIBRARY_PATH=$A/usr/lib/hds/lib GST_PLUGIN_SYSTEM_PATH_1_0=$A/usr/lib/hds/gst GST_PLUGIN_PATH_1_0=$A/usr/lib/hds/gst GST_PLUGIN_SCANNER=$A/usr/lib/hds/gst-plugin-scanner GST_REGISTRY_1_0=/tmp/reg.bin
$A/usr/bin/gst-inspect-1.0 2>&1 | tail -5
for e in souphttpsrc typefind tsdemux h264parse avdec_h264 mpegaudioparse avdec_mp2float autovideosink ximagesink; do $A/usr/bin/gst-inspect-1.0 $e >/dev/null 2>&1 && echo "ok $e" || echo "LIPSA $e"; done
GST_DEBUG=2 $A/usr/bin/gst-launch-1.0 -q souphttpsrc location=http://127.0.0.1:1/x ! fakesink 2>&1 | tail -3'
