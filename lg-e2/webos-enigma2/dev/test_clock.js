/* SPDX-License-Identifier: GPL-2.0-only
 * node test_clock.js: the clock of a film in the page (web/app.js): the whole script runs here with stand-ins for the browser, a film plays with a clock that moves in steps of a fifth of
 * a second, 0.65 s ahead of the picture, and what Enigma2 is told must be the picture, within 0.05 s after the first step; also after a pause, and nothing may throw. */
'use strict';
var fs = require('fs'), vm = require('vm'), path = require('path'), now = 5000, sent = [], timers = [], bad = 0, socket;
var place = 0, running = false, ears = {};
function element() { return { style: {}, addEventListener: function (n, f) { (ears[n] = ears[n] || []).push(f); }, appendChild: function () {}, removeAttribute: function () {}, load: function () {}, getContext: function () { return null; } }; }
var video = element(); video.readyState = 4; video.paused = true; video.videoWidth = 1920; video.videoHeight = 1080;
Object.defineProperty(video, 'currentTime', { get: function () { return running || place ? Math.floor((place + .65) * 5) / 5 : 0; } });
video.play = function () { running = true; video.paused = false; return Promise.resolve(); };
video.pause = function () { running = false; video.paused = true; };
var all = { video: video };
function WS() { socket = this; this.readyState = 1; this.send = function (t) { if (t.slice(0, 3) === 'C 0') { var a = t.split(' '); sent.push([place, (+a[3] * 4294967296 + (+a[2] >>> 0)) / 90000, +a[4]]); } }; }
var box = { console: console, performance: { now: function () { return now; } }, WebSocket: WS, document: { getElementById: function (i) { return all[i] || (all[i] = element()); }, createElement: element, addEventListener: function () {} },
	addEventListener: function () {}, setInterval: function (f, t) { timers.push([f, t, now]); return timers.length; }, clearInterval: function () {}, setTimeout: function () { return 1; }, clearTimeout: function () {},
	requestAnimationFrame: function () {}, localStorage: { getItem: function () { return null; }, setItem: function () {} }, navigator: { userAgent: 'x', language: 'en' }, HDS_PROBE: 1, URL: URL, Promise: Promise };
box.window = box; vm.createContext(box); vm.runInContext(fs.readFileSync(path.join(__dirname, '../web/app.js'), 'utf8'), box);
box.WebOSServiceBridge = function () { this.call = function () {}; };
box.E2.start({ x: 1 }); box.E2.link.onservicecallback(JSON.stringify({ ws: 1234 }));
function told(t) { socket.onmessage({ data: t }); }
function pass(seconds) { for (var i = 0; i < seconds * 100; i++) { now += 10; if (running) { place += .01; } timers.forEach(function (x) { if (now - x[2] >= x[1]) { x[2] = now; x[0](); } }); } }
function check(what, from, first) {
	var off = sent.slice(from).map(function (x) { return Math.abs(x[1] - first - x[0]); }), worst = Math.max.apply(null, off), ok = off.length > 3 && worst < .21, last = off.slice(4), steady = !last.length || Math.max.apply(null, last) < .06;
	if (!ok || !steady) { bad++; } console.log(ok && steady ? 'ok    ' : 'NOT OK', what, off.length + ' times told, the worst ' + worst.toFixed(2) + ' s, once steady ' + (last.length ? Math.max.apply(null, last).toFixed(2) : '-') + ' s');
}
told('T 1 0 900000 24000 0'); ears.playing.forEach(function (f) { f(); }); pass(8); check('a film from second 10', 0, 10);
var n = sent.length; told('D 0 23 0'); pass(3); check('paused', n, 10);
n = sent.length; told('D 0 24 0'); pass(6); check('goes on', n, 10);
n = sent.length; place = 0; running = false; told('T 2 0 9000000 24000 0'); ears.playing.forEach(function (f) { f(); }); pass(6); check('a jump to second 100', n, 100);
var assert = require('assert');
told('P FRONT');
var deferred = [];
box.setTimeout = function (f, ms) { deferred.push([f, ms]); return deferred.length; };
told('P SEEK'); pass(.4);
assert(running, 'moving the marker did not stop the movie');
var prior = box.E2.job();
told('T -'); told('T -'); n = sent.length;
ears.playing.forEach(function (f) { f(); }); told('D 0 24 0'); pass(1);
assert.strictEqual(box.E2.job(), prior);
assert(!running && sent.length === n && all.art.style.display === 'none');
assert.strictEqual(deferred.length, 1);
told('T 3 0 10800000 24000 0'); ears.playing.forEach(function (f) { f(); });
deferred[0][0](); // a late callback may not stop the replacement
assert(running && box.E2.job().number === 3 && all.art.style.display === 'none');
told('P SEEK'); told('T -'); told('P STOP'); assert.strictEqual(box.E2.job(), null);
told('T 4 0 12100000 24000 0'); ears.playing.forEach(function (f) { f(); });
told('P SEEK'); told('T -'); deferred[deferred.length - 1][0](); assert.strictEqual(box.E2.job(), null);
told('T 5 1 0 25000 0'); ears.playing.forEach(function (f) { f(); });
told('P SEEK'); told('T -'); assert.strictEqual(box.E2.job(), null);
told('T 6 0 0 25000 0'); ears.playing.forEach(function (f) { f(); });
told('P SEEK'); pass(3); told('T -'); assert.strictEqual(box.E2.job(), null);
console.log('ok     decoder change, delayed callbacks, real stop, timeout, live and stale marker');
console.log('not ok: ' + bad); process.exit(bad ? 1 : 0);
