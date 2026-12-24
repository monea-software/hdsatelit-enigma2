#!/bin/bash
# WIN1112B: proba codecurilor in GStreamer-ul din HD Satelit Windows: cate un fisier mic (2 s) pe codec, generat cu ffmpeg, redat cu playbin
# pana la EOS, o data cu decodare pe placa (D3D11VA, daca exista) si o data numai software. Rezultat: tabel OK/ESUAT. Rulat prin msys.sh.
# Folosire: msys.sh "bash proba_codecuri.sh DOSAR_LUCRU"
D=${1:-/d/Programare/tools/win-build/R/codecuri}; mkdir -p $D; cd $D
V="-f lavfi -i testsrc2=size=640x360:rate=25 -t 2"
A="-f lavfi -i sine=frequency=440:sample_rate=48000 -t 2"
gen() { n=$1; shift; [ -s $n ] || ffmpeg -nostdin -loglevel error -y "$@" $n 2>/dev/null || echo "  (ffmpeg nu poate genera $n)"; }
# video (fara sunet)
gen v-mpeg2.ts $V -c:v mpeg2video -f mpegts
gen v-h264.mkv $V -c:v libx264 -preset ultrafast
gen v-hevc10.mkv $V -c:v libx265 -pix_fmt yuv420p10le -preset ultrafast
gen v-av1.mkv $V -c:v libaom-av1 -cpu-used 8
gen v-vp9.mkv $V -c:v libvpx-vp9 -deadline realtime
gen v-vp8.mkv $V -c:v libvpx
gen v-vc1.wmv $V -c:v wmv2
gen v-mpeg4.mkv $V -c:v mpeg4
gen v-vvc.mkv $V -c:v libvvenc
# audio
gen a-aac.mkv $A -c:a aac
gen a-ac3.mkv $A -c:a ac3
gen a-eac3.mkv $A -c:a eac3
gen a-truehd.mkv $A -strict -2 -c:a truehd
gen a-dts.mkv $A -strict -2 -c:a dca
gen a-mp3.mkv $A -c:a libmp3lame
gen a-opus.mkv $A -c:a libopus
gen a-flac.mkv $A -c:a flac
gen a-vorbis.mkv $A -c:a libvorbis
# subtitrari
printf '1\n00:00:00,100 --> 00:00:01,500\nsalut\n\n' > s.srt
gen s-srt.mkv -f lavfi -i testsrc2=size=640x360:rate=25 -i s.srt -t 2 -c:v mpeg4 -c:s srt
printf '[Script Info]\nScriptType: v4.00+\n[V4+ Styles]\nFormat: Name,Fontname,Fontsize\nStyle: Default,Arial,20\n[Events]\nFormat: Layer,Start,End,Style,Text\nDialogue: 0,0:00:00.10,0:00:01.50,Default,salut\n' > s.ass
gen s-ass.mkv -f lavfi -i testsrc2=size=640x360:rate=25 -i s.ass -t 2 -c:v mpeg4 -c:s ass
for f in v-*.* a-*.* s-*.*; do
  [ -s $f ] || { echo "$f: FARA FISIER (encoder lipsa in ffmpeg)"; continue; }
  for mod in hw sw; do
    if [ $mod = sw ]; then export GST_PLUGIN_FEATURE_RANK=d3d11av1dec:NONE,d3d11h264dec:NONE,d3d11h265dec:NONE,d3d11mpeg2dec:NONE,d3d11vp9dec:NONE,d3d12h264dec:NONE,d3d12h265dec:NONE,nvh264dec:NONE,nvh265dec:NONE
    else export GST_PLUGIN_FEATURE_RANK=d3d12h264dec:NONE,d3d12h265dec:NONE,d3d12mpeg2dec:NONE,d3d12vp9dec:NONE,d3d12av1dec:NONE,nvav1dec:NONE,nvh264dec:NONE,nvh265dec:NONE,nvmpeg2videodec:NONE,nvvp9dec:NONE,vulkanh264dec:NONE,vulkanh265dec:NONE,vulkanav1dec:NONE,vulkanvp9dec:NONE; fi
    out=$(timeout 20 gst-launch-1.0 playbin uri=file:///$(cygpath -m $(pwd))/$f video-sink="d3d11download ! videoconvert ! fakesink" audio-sink=fakesink text-sink=fakesink 2>&1)
    if echo "$out" | grep -q "Got EOS" && ! echo "$out" | grep -q -i -E "ERROR|Missing"; then r=OK; else r="ESUAT: $(echo "$out" | grep -i -E 'ERROR|Missing' | head -1 | cut -c1-110)"; fi
    echo "$f $mod: $r"
  done
done
