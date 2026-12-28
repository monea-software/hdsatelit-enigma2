# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Four short films that show a person which formats the television plays from a file, with nothing from other people: the start pictures of the image in slow movement, the
name of the format written over them, chords made here and a Windows voice that says the name.
  py -3.12 filme-proba.py WORK          -> WORK/filme/*.mkv (once; the application for people does not get them)
All of them are MKV: a .ts file is a recording for Enigma2 and goes through the demultiplexer of a receiver, which a television does not have."""
import os
import subprocess
import sys

W = os.path.abspath(sys.argv[1]).replace("\\", "/")
O, T, E = W + "/filme", W + "/filme/lucru", W + "/e2r/usr/share/"
S = 20
# name of the file, picture, what is written, what is said, the video, the sound
FILME = (
	("Film 1 - Full HD intretesut, sunet Dolby 5.1", "lac", "1080i, H.264, Dolby Digital 5.1", "Acesta este un film Full HD întrețesut, cu sunet Dolby Digital cinci punct unu.", "1080i", "ac3"),
	("Film 2 - MPEG-2, sunet Dolby", "munti", "576i, MPEG-2, Dolby Digital", "Acesta este un film MPEG doi, ca pe canalele mai vechi, cu sunet Dolby Digital.", "576i", "ac3"),
	("Film 3 - HEVC, sunet Dolby Plus", "toamna", "1080p 50, HEVC, Dolby Digital Plus", "Acesta este un film HEVC, cu sunet Dolby Digital Plus.", "hevc", "eac3"),
	("Film 4 - doua sunete si subtitrare", "plaja", "1080p 25, H.264, AAC", "This film has two sound tracks and a Romanian subtitle.", "h264", "aac"),
)


def f(*a):
	subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)


def voce(text, cale, engleza=False):
	"""the voices of Windows (OneCore) are reached only from PowerShell 5"""
	ps = """[void][Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$s=New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$s.Voice=[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | ? { $_.Language -like '%s*' } | Select-Object -First 1
$t=[IO.File]::ReadAllText('%s',[Text.Encoding]::UTF8)
$m=[WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
$k=$m.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null,@($s.SynthesizeTextToStreamAsync($t))); $k.Wait()
$i=[IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($k.Result); $o=[IO.File]::Create('%s'); $i.CopyTo($o); $o.Close()""" % ("en" if engleza else "ro", cale + ".txt", cale)
	with open(cale + ".txt", "w", encoding="utf-8") as g:
		g.write(text)
	with open(cale + ".ps1", "w", encoding="utf-8-sig") as g:
		g.write(ps)
	subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", cale + ".ps1"], check=True)
	if os.path.getsize(cale) < 20000:
		sys.exit("no voice in " + cale)


def sunet(nr, text, engleza=False):
	"""the voice at 1 s and again at 11 s, over quiet chords that change every five seconds"""
	v, r = "%s/voce%s.wav" % (T, nr), "%s/sunet%s.wav" % (T, nr)
	voce(text, v, engleza)
	note = ((220, 277.2, 329.6), (196, 246.9, 293.7), (174.6, 220, 261.6), (196, 246.9, 329.6))
	a = "+".join("0.035*sin(2*PI*%s*t)*between(t,%d,%d)*min(1,min((t-%d)*4,(%d-t)*4))" % (n, k * 5, k * 5 + 5, k * 5, k * 5 + 5) for k, ac in enumerate(note) for n in ac)
	f("-f", "lavfi", "-i", "aevalsrc='%s|%s':s=48000:d=%d" % (a, a, S), "-i", v, "-filter_complex",
		"[1]aresample=48000,aformat=channel_layouts=stereo,asplit[x][y];[x]adelay=1000|1000[p];[y]adelay=11000|11000[q];[0][p][q]amix=inputs=3:normalize=0:duration=first,alimiter=limit=0.7", "-ac", "2", r)
	return r


def main():
	os.makedirs(T, exist_ok=True)
	font = (W + "/pornire/assets/HdsRegular.ttf").replace(":", "\\:")
	for nr, (nume, poza, scris, spus, fel, codec) in enumerate(FILME, 1):
		if os.path.exists("%s/%s.mkv" % (O, nume)):
			continue
		p = "%s/%s.png" % (T, poza)
		f("-f", "mpegvideo", "-i", E + "hdsatelit/ecrane-pornire/%s.mvi" % poza, "-frames:v", "1", p)
		misca = "scale=2880:1620,crop=1920:1080:x='(iw-ow)*t/%d':y='(ih-oh)*(0.5+0.5*sin(t/4))'" % S		# slow, one to two points at each picture
		titlu = "drawtext=fontfile='%s':text='%s':fontsize=64:fontcolor=white:box=1:boxcolor=black@0.5:boxborderw=24:x=(w-tw)/2:y=h-190" % (font, scris.replace(",", "\\,"))
		vid = {
			"1080i": ([misca, titlu, "tinterlace=mode=interleave_top", "fieldorder=tff", "format=yuv420p"], ["-c:v", "libx264", "-preset", "fast", "-crf", "23", "-flags", "+ilme+ildct", "-x264opts", "tff=1:keyint=50"]),
			"576i": ([misca, titlu, "scale=720:576", "tinterlace=mode=interleave_top", "fieldorder=tff", "format=yuv420p"], ["-c:v", "mpeg2video", "-b:v", "4M", "-maxrate", "6M", "-bufsize", "1835k", "-g", "12", "-flags", "+ilme+ildct", "-aspect", "16:9"]),
			"hevc": ([misca, titlu, "format=yuv420p"], ["-c:v", "libx265", "-preset", "fast", "-crf", "27", "-x265-params", "log-level=error:pools=4:frame-threads=1:keyint=100"]),
			"h264": ([misca, titlu, "fps=25", "format=yuv420p"], ["-c:v", "libx264", "-preset", "fast", "-crf", "23", "-g", "50"]),
		}[fel]
		aud = {"ac3": ["-c:a", "ac3", "-b:a", "448k" if nr == 1 else "192k"], "eac3": ["-c:a", "eac3", "-b:a", "192k"], "aac": ["-c:a", "aac", "-b:a", "128k"]}[codec]
		if nr == 1:
			aud = ["-af:a:0", "pan=5.1|FL=c0|FR=c1|FC=0.7*c0+0.7*c1|LFE=0.1*c0|BL=0.4*c0|BR=0.4*c1"] + aud
		intrari, harti = ["-i", sunet(nr, spus, nr == 4)], ["-map", "0:v", "-map", "1:a"]
		meta = ["-metadata:s:a:0", "language=" + ("eng" if nr == 4 else "rum")]
		if nr == 4:
			srt = T + "/4.srt"
			with open(srt, "w", encoding="utf-8") as g:
				for k, t in enumerate(("Subtitrarea a pornit singură,", "pentru că sunetul e în engleză.", "Sunetul în română se alege", "din tasta galbenă.")):
					g.write("%d\n00:00:%02d,000 --> 00:00:%02d,800\n%s\n\n" % (k + 1, 1 + k * 4, 4 + k * 4, t))
			intrari += ["-i", sunet("4ro", "Acum auzi sunetul în limba română."), "-i", srt]
			harti += ["-map", "2:a", "-map", "3:s"]
			meta += ["-metadata:s:a:1", "language=rum", "-metadata:s:s:0", "language=rum", "-c:s", "srt"]
		f("-loop", "1", "-framerate", "50", "-t", str(S), "-i", p, *intrari, *harti, "-vf", ",".join(vid[0]), *vid[1], *aud, *meta, "-metadata", "title=" + nume, "-t", str(S), "-threads", "4", "%s/%s.mkv" % (O, nume))
		print("%s.mkv %.1f MB" % (nume, os.path.getsize("%s/%s.mkv" % (O, nume)) / 1e6), flush=True)


if __name__ == "__main__":
	main()
