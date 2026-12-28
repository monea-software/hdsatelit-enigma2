/* The page of HD Satelit E2 on webOS: the picture of the television below, the screen of Enigma2 above it, the keys back to Enigma2.
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 * The messages are described in bridge.c. The page decides nothing about channels: the plugin says PLAY and STOP, the television plays with its own decoder. */
(function () {
'use strict';
var $ = function (i) { return document.getElementById(i); };
var video = $('video'), canvas = $('osd'), art = $('art');
var SERVICE = 'luna://' + (window.HDS_SERVICE || 'com.hdsatelit.e2.service') + '/';
var ws = null, ports = {}, shown = false, measure = [], keyAt = 0, keyCode = 0;
var E2 = window.E2 = { video: video, note: note, stats: { frames: 0, bytes: 0, decode: 0 } };

function call(uri, params, answer) {
	var b = new (window.PalmServiceBridge || window.WebOSServiceBridge)();
	b.onservicecallback = function (r) { var o; try { o = JSON.parse(r); } catch (e) { o = { returnValue: false, errorText: String(r) }; } if (answer) { answer(o); } };
	b.call(uri, JSON.stringify(params || {}));
	return b;
}
E2.call = call;
function send(t) { if (ws && ws.readyState === 1) { ws.send(t); } }
function note(t) { send('L ' + Math.round(performance.now()) + ' ' + String(t).slice(0, 900)); }

/* ---- the screen of Enigma2 ---- */
var gl = null, two = null, tmp = new ArrayBuffer(1920 * 1080 * 4), t32 = new Uint32Array(tmp);
function prepare() {
	gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, stencil: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
	if (!gl) { two = canvas.getContext('2d'); return; }
	var p = gl.createProgram();
	[[gl.VERTEX_SHADER, 'attribute vec2 a;varying vec2 t;void main(){t=vec2(a.x*.5+.5,.5-a.y*.5);gl_Position=vec4(a,0.,1.);}'],
		[gl.FRAGMENT_SHADER, 'precision mediump float;varying highp vec2 t;uniform sampler2D s;void main(){gl_FragColor=texture2D(s,t);}']].forEach(function (x) {
		var s = gl.createShader(x[0]); gl.shaderSource(s, x[1]); gl.compileShader(s); gl.attachShader(p, s);
	});
	gl.linkProgram(p); gl.useProgram(p);
	gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
	gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
	var a = gl.getAttribLocation(p, 'a'); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
	gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
	[[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]].forEach(function (x) { gl.texParameteri(gl.TEXTURE_2D, x[0], x[1]); });
	gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1920, 1080, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
	gl.viewport(0, 0, 1920, 1080);
}
function unpack(src, i, end) {
	var o = 0, c, k, e;
	while (i < end) {
		c = src[i++];
		if (c & 0x80000000) {
			k = c & 0x7fffffff; c = src[i++]; e = o + k;
			if (k < 48) { while (o < e) { t32[o++] = c; } } else { t32.fill(c, o, e); o = e; }
		} else {
			e = o + c;
			if (c < 48) { while (o < e) { t32[o++] = src[i++]; } } else { t32.set(src.subarray(i, i + c), o); i += c; o = e; }
		}
	}
	return o;
}
function picture(buf) {
	var t0 = performance.now(), u = new Uint32Array(buf), n = u[2], p = 4, r, x, y, w, h, k;
	for (r = 0; r < n; r++) {
		x = u[p] & 65535; y = u[p] >>> 16; w = u[p + 1] & 65535; h = u[p + 1] >>> 16; k = u[p + 2]; p += 3;
		unpack(u, p, p + k); p += k;
		if (gl) { gl.texSubImage2D(gl.TEXTURE_2D, 0, x, y, w, h, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(tmp, 0, w * h * 4)); }
		else { two.putImageData(new ImageData(new Uint8ClampedArray(tmp, 0, w * h * 4), w, h), x, y); }
	}
	if (gl) { gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); }
	send('A ' + u[1]);
	var t1 = performance.now(), s = E2.stats;
	s.frames++; s.bytes += buf.byteLength; s.decode += t1 - t0; s.last = [buf.byteLength, Math.round(t1 - t0), u[3], n];
	if (keyAt) {
		var from = keyAt, code = keyCode; keyAt = 0;
		requestAnimationFrame(function () { measure.push(performance.now() - from); if (measure.length > 200) { measure.shift(); }
			note('KEY ' + code + ' drawn after ' + Math.round(performance.now() - from) + ' ms, update ' + buf.byteLength + ' B, encoded ' + u[3] + ' ms, decoded ' + Math.round(t1 - t0) + ' ms'); });
	}
}
E2.measure = measure;

/* ---- the start, as on a receiver: the step that is done, the one that goes on, and a bar that moves by the clock and never passes a step that has not come ---- */
var S = window.HDS_STEPS || [], place = 0, since = performance.now(), seen = {}, moving = null;
try { var own = JSON.parse(localStorage.getItem('hds-start') || 'null'); if (own && own.length === S.length) { S.forEach(function (x, i) { x.at = own[i]; }); } } catch (e) { /* the times of a receiver are used */ }
function step(id) {
	for (var i = S.length - 1; i > place; i--) {
		if (S[i].id === id) {
			if (S[i].key !== S[place].key) { $('done').src = HDS_PICTURES[S[place].key + '/gata']; $('step').src = HDS_PICTURES[S[i].key + '/acum']; }
			place = i; since = performance.now(); seen[i] = since / 1000;
			return;
		}
	}
}
function move() {
	var end = S[S.length - 1].at, next = S[place + 1] ? S[place + 1].at : end, part = Math.min(next, S[place].at + (performance.now() - since) / 1000) / end;
	$('bar').style.width = (part * 100).toFixed(1) + '%'; $('percent').textContent = Math.floor(part * 100) + '%';
}
if (S.length) {
	$('sign').textContent = 'HD Satelit ' + window.HDS_VERSION + ' \u00b7 moneasoftware.com & hdsatelit.com';
	$('step').src = HDS_PICTURES[S[0].key + '/acum']; moving = setInterval(move, 100);
} else { $('start').style.display = 'none'; }
function show() {
	if (shown) { return; }
	shown = true; canvas.hidden = false; $('start').style.display = 'none'; clearInterval(moving);
	note('INTERFACE visible');
	/* the next start of this television is measured with this one */
	var last = 0, times = S.map(function (x, i) { last = Math.max(last, seen[i] || 0); return +last.toFixed(2); });
	if (S.length > 4 && Object.keys(seen).length > S.length / 2) { times[S.length - 1] = +(performance.now() / 1000).toFixed(2); try { localStorage.setItem('hds-start', JSON.stringify(times)); } catch (e) { /* not kept */ } }
}
E2.step = step; E2.show = show;

/* ---- the voice of Enigma2, over the channel: samples that come a fifth of a second ahead (voice.c) ---- */
var said = { rate: 48000, channels: 1, next: 0, late: 0, got: 0 }, base = 0;
E2.said = said;
function voice(rate, channels) {
	if (!rate) { return; }
	said.rate = rate; said.channels = channels; said.next = 0;
	if (!said.on) { said.on = new (window.AudioContext || window.webkitAudioContext)(); said.gain = said.on.createGain(); said.gain.gain.value = E2.mute ? 0 : 1; said.gain.connect(said.on.destination); }
	if (said.on.state !== 'running') { said.on.resume(); }
}
function saying(buf) {
	var u = new Int16Array(buf, 8), n = u.length / said.channels, c = said.on, b, s, k, i, d;
	if (!c || !n) { return; }
	/* the clock of the sound stands still for about a second when it is opened: what gathered meanwhile is made up in the pauses of the voice */
	if (said.next - c.currentTime > .32 && u.every(function (x) { return x > -60 && x < 60; })) { return; }
	b = c.createBuffer(said.channels, n, said.rate);
	for (k = 0; k < said.channels; k++) { d = b.getChannelData(k); for (i = 0; i < n; i++) { d[i] = u[i * said.channels + k] / 32768; } }
	if (said.next < c.currentTime + .01) { if (said.next) { said.late++; } said.next = c.currentTime + .06; }
	s = c.createBufferSource(); s.buffer = b; s.connect(said.gain); s.start(said.next); said.next += n / said.rate; said.got += n;
	if (E2.onvoice) { E2.onvoice(u, said.next - n / said.rate); }
}
/* the loudness that Enigma2 asks for, 0 (all) to 63 (silence), against the highest one it asked for: the television has its own volume, here only the voice lowers the channel */
function loud(v) { var a = 1 - Math.max(0, Math.min(63, v)) / 63; base = Math.max(base, a); video.volume = base ? a / base : 1; }

/* ---- the picture of the television ---- */
var job = null;
function clear() {
	video.pause(); video.innerHTML = ''; video.removeAttribute('src'); video.load();
}
function stop() {
	var old = job; job = null;
	if (old) { clearTimeout(old.timer); clear(); }
	art.style.display = shown ? 'block' : '';
}
/* A confirmed jump can briefly close both decoder inputs. Keep the last picture
 * in the video plane until the next stream replaces it. Never show the startup
 * artwork between the two streams. A real stop, channel switch or timeout wins. */
function decoderClosed() {
	var mine = job;
	if (!mine || !mine.es) { return; }
	if (mine.holding) { return; }
	if (!mine.live && mine.playing && performance.now() < mine.jumpUntil) {
		mine.holding = true;
		video.pause();
		clearTimeout(mine.timer);
		mine.timer = setTimeout(function () { if (job === mine) { stop(); } }, 4000);
	} else { stop(); }
}
function play(url) {
	var mine;
	stop();
	mine = job = { url: url, tries: 0 };
	art.style.display = 'none';
	begin(mine);
}
/* The packets that Enigma2 gives to the decoder (tuners of the house, films) come from the bridge as one transport stream. LIVE: the player does not gather four
 * seconds before it starts, because they would not come faster than they are seen. */
var LIVE = 'video/mp2t;mediaOption=' + encodeURIComponent(JSON.stringify({ option: { transmission: { contentsType: 'LIVE' } } }));
/* MPEG-4 of the old films (Xvid, DivX 4 and 5): as a stream from the bridge the television often plays it without a picture, from its own file always with one (28.12.2026). So the
 * film is opened here by its address, and Enigma2 stays its master: it reads the same film for its subtitles and position and hears the clock of this player (tick). A jump made by
 * Enigma2 comes as a new stream number with the time where it begins. What the television refuses goes on as a stream. */
var film = { address: '', track: 0 }, refused = {};
E2.film = film;
function choose() {
	var t = video.audioTracks, i;
	if (!job || !job.direct || !t || film.track >= t.length || t[film.track].enabled) { return; }
	t[film.track].enabled = true;
	for (i = 0; i < t.length; i++) { if (i !== film.track && t[i].enabled) { t[i].enabled = false; } }
	note('SOUND ' + film.track + ' of ' + t.length);
}
function land() {		/* at the place where Enigma2 is */
	if (!job || !job.direct || job.landed || video.readyState < 1) { return; }
	job.landed = true;
	if (Math.abs(video.currentTime - job.at) > .3) { video.currentTime = job.at; }
	choose();
}
video.addEventListener('loadedmetadata', land);
function byAddress(n, at, fps) {
	var again = job && job.direct && job.address === film.address && !video.error, paused = again && job.paused;
	if (!again) { stop(); } else { clearTimeout(job.timer); }
	job = { es: true, direct: true, address: film.address, number: n, live: 0, first: 0, at: at, fps: fps || 25000, tries: 0, paused: paused, started: performance.now() };
	note('FILM ' + n + ' by its address from ' + at.toFixed(2) + ' s' + (again ? ', a jump' : ''));
	send('Y ' + n); art.style.display = 'none';
	if (!again) { begin(job); return; }
	(function (mine) { mine.timer = setTimeout(function () { failed(mine, 'timeout'); }, 16000); }(job));
	land();
	if (!paused) { video.play().catch(function () {}); }
}
function stream(n, live, first, fps, mpeg4) {
	var old = job && job.es && !job.direct;
	if (mpeg4 && film.address && !refused[film.address]) { byAddress(n, first / 90000, fps); return; }
	if (!old) { stop(); } else { clearTimeout(job.timer); }
	job = { es: true, number: n, live: live, first: first, fps: fps || 25000, film: mpeg4, tries: 0 };
	note('STREAM ' + n + ' live ' + live + ' first ' + (first / 90000).toFixed(2) + ' s, ' + (fps / 1000) + ' pictures a second');
	art.style.display = 'none';
	begin(job);
}
function from(url, type) {
	var s = document.createElement('source'), mine = job;
	video.removeAttribute('src'); video.innerHTML = '';
	s.type = type; s.src = url;
	s.addEventListener('error', function () { failed(mine, 'source'); });
	video.appendChild(s); video.load();
}
function begin(mine) {
	var url = mine.url;
	mine.started = performance.now(); mine.playing = false;
	clearTimeout(mine.timer);
	mine.timer = setTimeout(function () { failed(mine, 'timeout'); }, 16000);
	if (mine.es) {
		mine.paused = false;
		if (mine.direct) { video.innerHTML = ''; video.src = mine.address; }
		else if (mine.film) { video.innerHTML = ''; video.src = 'http://127.0.0.1:' + ports.ws + '/es/' + mine.number + '.mkv'; }
		else { from('http://127.0.0.1:' + ports.ws + '/es/' + mine.number + '.ts', mine.live ? LIVE : 'video/mp2t'); }
	} else if (/^tv:\/\//.test(url)) {
		from(url, 'service/webos-broadcast');
	} else if (/^https?:[^?]*(\.ts|:8001\/[^?]*)(\?|$)/i.test(url)) {		/* a channel without an end, as a receiver or an IPTV server sends it */
		from(url, LIVE);
	} else {
		video.innerHTML = '';
		video.src = url;
	}
	var p = video.play();
	if (p && p.catch) { p.catch(function (e) { if (job === mine && e.name !== 'AbortError') { note('play ' + e.name); } }); }
}
function failed(mine, why) {
	if (job !== mine || mine.holding) { return; }
	note('PLAY failed ' + why + ' try ' + mine.tries);
	if (mine.direct) {		/* the television does not know this file, or lost it: the bridge makes the stream, from the beginning if nothing was played */
		refused[mine.address] = true; clearTimeout(mine.timer); stop(); send(mine.playing ? 'R' : 'N ' + mine.number);
		return;
	}
	if (mine.es) {		/* the bridge begins another stream with the next whole picture */
		clearTimeout(mine.timer);
		if (mine.tries++ < 3) { mine.timer = setTimeout(function () { if (job === mine) { send('R'); } }, 300); } else { stop(); send('S TVERROR ' + why); }
		return;
	}
	if (why !== 'timeout' && mine.tries++ < 2) {		/* a server that says nothing for 16 s is not asked again: Enigma2 tries it itself */ clearTimeout(mine.timer); mine.timer = setTimeout(function () { if (job === mine) { begin(mine); } }, 600); return; }
	stop(); send('S TVERROR ' + why);
}
function started() {
	if (!job || job.holding) { return; }
	clearTimeout(job.timer);
	if (!job.playing) { job.playing = true; job.tries = 0; note('PLAYING after ' + Math.round(performance.now() - job.started) + ' ms ' + video.videoWidth + 'x' + video.videoHeight); }
	if (video.videoWidth) {
		if (job.es) { send('Z ' + video.videoWidth + ' ' + video.videoHeight + ' ' + (video.videoWidth / video.videoHeight > 1.5 ? 1 : 0) + ' ' + job.fps + ' 1'); tick(); }
		else { send('S SIZE ' + video.videoWidth + ' ' + video.videoHeight); }
	}
}
video.addEventListener('playing', started);
video.addEventListener('seeked', function () { if (job && job.direct && !job.playing) { started(); } });		/* a jump inside what is already loaded, or in a pause */
/* Enigma2 asks its decoder what is shown now: subtitles, teletext, the position in a film. The clock of the player is not that: it moves in steps of a fifth of a second, and right after
 * a step it is about 0.65 s ahead of the picture (twelve stops of a film, 28.12.2026: the picture that stayed was 0.41-0.71 s behind). So the steps are made even and the rest is taken off. */
var AHEAD = 0.65, lead = 0;
function onScreen(run) {
	var c = video.currentTime, n = performance.now() / 1000, d = c - n;
	lead = !run || d > lead || lead - d > .4 ? d : lead - .001;
	return Math.max(0, n + lead - AHEAD);
}
E2.onScreen = onScreen;
function moves() { return video.paused || video.readyState < 3 ? 0 : 1; }
function tick() {
	if (!job || !job.es || !job.playing || job.holding || (job.direct && video.seeking)) { return; }
	var run = moves(), t = job.first + Math.round(onScreen(run) * 90000), hi = Math.floor(t / 4294967296), lo = (t % 4294967296) | 0;
	send('C 0 ' + lo + ' ' + hi + ' ' + run); send('C 1 ' + lo + ' ' + hi + ' ' + run);
}
var turn = 0;
setInterval(function () { if (turn++ % 4 === 0) { tick(); } else if (job && job.es && job.playing) { onScreen(moves()); } }, 75);
/* what Enigma2 asks from the driver of its decoder (linux/dvb/video.h): 23 freeze, 24 continue */
function driver(k, request) {
	if (!job || !job.es || job.holding || k) { return; }
	if (request === 23) { job.paused = true; video.pause(); tick(); }
	else if ((request === 24 || request === 22) && job.paused) { job.paused = false; video.play().catch(function () {}); tick(); }
}
video.addEventListener('error', function () { if (job && video.error) { failed(job, String(video.error.code)); } });
video.addEventListener('ended', function () { if (job && job.holding) { return; } if (job && job.es && !job.live) { note('END of the film'); send('Q'); } else if (job) { failed(job, 'ended'); } });
var told = 0;
['waiting', 'stalled'].forEach(function (e) { video.addEventListener(e, function () { if (job && job.playing && performance.now() - told > 2000) { told = performance.now(); note('VIDEO ' + e + ' at ' + video.currentTime.toFixed(1)); } }); });
function area(x, y, w, h) {
	var s = video.style;
	if (!w || !h) { x = y = 0; w = 1920; h = 1080; }
	s.left = x + 'px'; s.top = y + 'px'; s.width = w + 'px'; s.height = h + 'px';
}
E2.play = play; E2.stop = stop; E2.area = area; E2.job = function () { return job; };

function fromPlugin(l) {
	var a = l.split(' ');
	if (a[0] === 'PLAY') { play(l.slice(5)); }
	else if (a[0] === 'SEEK') { if (job && job.es && !job.live) { job.jumpUntil = performance.now() + 2500; } }
	else if (a[0] === 'STOP') { stop(); }
	else if (a[0] === 'KIND') { film.address = a[1] === 'film' ? l.slice(10) : ''; film.track = 0; }
	else if (a[0] === 'TRACK') { film.track = +a[1]; choose(); }
	else if (a[0] === 'AREA') { area(+a[1], +a[2], +a[3], +a[4]); }
	else if (a[0] === 'FRONT') { show(); }
	else if (a[0] === 'SESSION') { setTimeout(show, 20000); }		/* whatever window came first, the person never stays with keys that act on something unseen */
	else if (a[0] === 'INTERFACE') { show(); }
	else if (a[0] === 'LEAVE') { window.close(); }
	if (E2.onplugin) { E2.onplugin(a); }
}

/* ---- the keys: codes of Linux, as the remote control of a receiver ---- */
var KEYS = { 461: 174, 27: 174, 8: 174, 13: 352, 37: 105, 38: 103, 39: 106, 40: 108, 33: 402, 34: 403, 427: 402, 428: 403, 403: 398, 404: 399, 405: 400, 406: 401,
	457: 358, 458: 365, 18: 139, 93: 139, 415: 207, 19: 119, 413: 128, 412: 168, 417: 208, 10252: 164 };
var down = {};
function code(e) { return e.keyCode >= 48 && e.keyCode <= 57 ? (e.keyCode === 48 ? 11 : e.keyCode - 47) : e.keyCode >= 96 && e.keyCode <= 105 ? (e.keyCode === 96 ? 11 : e.keyCode - 95) : KEYS[e.keyCode] || 0; }
addEventListener('keydown', function (e) {
	var k = code(e);
	if (!k) { note('unknown key ' + e.keyCode + ' ' + e.key); return; }
	e.preventDefault();
	if (!keyAt || performance.now() - keyAt > 1500) { keyAt = performance.now(); keyCode = k; }
	send('K ' + k + (down[k] ? ' 2' : ' 1')); down[k] = 1;
}, true);
addEventListener('keyup', function (e) {
	var k = code(e);
	if (k) { e.preventDefault(); delete down[k]; send('K ' + k + ' 0'); }
}, true);
addEventListener('mousedown', function () { send('K 352 1'); });
addEventListener('mouseup', function () { send('K 352 0'); });
addEventListener('wheel', function (e) { var k = e.deltaY < 0 ? 103 : 108; send('K ' + k + ' 1'); send('K ' + k + ' 0'); });

document.addEventListener('visibilitychange', function () {
	send('S BACKGROUND ' + (document.hidden ? 1 : 0));
	if (!document.hidden) { send('F'); }
});

/* ---- the protection of the screen stays off only while something plays ---- */
function awake() {
	var name = window.HDS_APP || 'com.hdsatelit.e2', power = 'luna://com.webos.service.tvpower/power/';
	E2.saver = call(power + 'registerScreenSaverRequest', { clientName: name, subscribe: true }, function (r) {
		if (r.timestamp) { E2.saverAnswer = call(power + 'responseScreenSaverRequest', { clientName: name, ack: !(job && job.playing && !video.paused), timestamp: r.timestamp }); }
	});
}

function connect(port) {
	ports.ws = port;
	ws = new WebSocket('ws://127.0.0.1:' + port + '/');
	ws.binaryType = 'arraybuffer';
	ws.onopen = function () { note('page ready ' + E2.times + ' ' + (gl ? 'webgl ' : '2d ') + navigator.userAgent); if (E2.onopen) { E2.onopen(); } };
	ws.onmessage = function (m) {
		if (typeof m.data !== 'string') { if (new Uint32Array(m.data, 0, 1)[0] === 0x56534448) { saying(m.data); } else { picture(m.data); } return; }
		var a = m.data.split(' ');
		if (a[0] === 'P') { fromPlugin(m.data.slice(2)); }
		else if (a[0] === 'T') { if (a[1] === '-') { decoderClosed(); } else { stream(+a[1], +a[2], +a[3], +a[4], +a[5]); } }
		else if (a[0] === 'D') { if (a[1] === '1' && a[2] === '14') { loud(+a[3]); } else { driver(+a[1], +a[2]); } }
		else if (a[0] === 'V') { voice(+a[1], +a[2]); }
		if (E2.onmessage) { E2.onmessage(m.data); }
	};
	ws.onclose = function () { ws = null; if (!E2.over) { setTimeout(function () { if (!ws) { connect(port); } }, 500); } };
}
E2.start = function (params) {
	function answer(r) {
		if (r.mute !== undefined) { E2.mute = video.muted = r.mute; }
		if (r.ws && r.ws !== ports.ws) { connect(r.ws); }
		if (r.step !== undefined) { step(r.step); }
		if (r.ended !== undefined) { E2.over = true; if (E2.onended) { E2.onended(r); } else { window.close(); } }
		if (E2.onservice) { E2.onservice(r); }
	}
	var first = window.HDS_FIRST;
	if (first && first.bridge && !params) {
		E2.link = first.bridge;
		first.answer = function (t) { var o; try { o = JSON.parse(t); } catch (e) { o = { returnValue: false, errorText: String(t) }; } answer(o); };
		first.got.splice(0).forEach(first.answer);
	} else { E2.link = call(SERVICE + 'start', { subscribe: true, params: params || { language: navigator.language } }, answer); }
	awake();
};
var made = performance.now();
prepare();
E2.times = [window.HDS_FIRST ? HDS_FIRST.at : 0, made, performance.now()].map(Math.round);
if (!window.HDS_PROBE) { E2.start(); }
}());
