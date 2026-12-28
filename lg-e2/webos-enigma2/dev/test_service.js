/* SPDX-License-Identifier: GPL-2.0-only
 * test_service.js: the service without a television (node, any system): who starts, rests, comes back and ends Enigma2. Time runs 50 times faster. */
'use strict';
var fs = require('fs'), os = require('os'), path = require('path'), Module = require('module'), EventEmitter = require('events');
var home = fs.mkdtempSync(path.join(os.tmpdir(), 'svc-')), here = path.join(__dirname, '..', 'service'), later = global.setTimeout, each = global.setInterval;
['index.js', 'package.json'].forEach(function (f) { fs.copyFileSync(path.join(here, f), path.join(home, f)); });
fs.writeFileSync(path.join(home, 'start.sh'), ''); fs.writeFileSync(path.join(home, 'bridge'), '');
global.setTimeout = function (f, t) { return later(f, (t || 0) / 50); }; global.setInterval = function (f, t) { return each(f, Math.max(2, t / 50)); };
process.getuid = process.getuid || function () { return 0; };
var done = [], calls = {}, programs = [], sessions = [];
fs.mkdtempSync = (function (real) { return function () { var d = real(path.join(os.tmpdir(), 'hds-e2-')); fs.mkdirSync(d + '/run/hds-bara-pornire', { recursive: true }); sessions.push(d); return d; }; }(fs.mkdtempSync));
fs.appendFileSync = function (f, t) { done.push(t.trim().replace(/^\S+ /, '')); };
var load = Module._load;
Module._load = function (n, p, m) {
	if (n === 'webos-service') { return function () { this.activityManager = { create: function (a, f) { done.push('kept alive'); f({}); }, complete: function () { done.push('may sleep'); } }; this.call = function (u, q, f) { f({ payload: {} }); };
		this.register = function (k, a, b) { calls[k] = [a, b]; }; }; }
	if (n === 'child_process') { return { spawn: function (c) {
		var x = new EventEmitter(), name = /bridge/.test(c) ? 'bridge' : 'enigma2'; x.pid = 1e9 + programs.length; x.stdout = new EventEmitter(); x.stderr = new EventEmitter(); x.name = name; programs.push(x);
		x.stdin = { write: function (t) { done.push('to the bridge: ' + t.trim()); }, end: function () { done.push('bridge closes'); later(function () { programs.forEach(function (y) { if (!y.over) { y.over = 1; y.emit('exit', 0, null); } }); }, 20); } };
		x.kill = function () {}; if (name === 'bridge') { later(function () { x.stdout.emit('data', 'PORT 4000\n'); }, 2); } return x; } }; }
	return load(n, p, m);
};
require(path.join(home, 'index.js'));
var n = 0;
function open_() { var m = { uniqueToken: ++n, payload: { params: {} }, answers: [], respond: function (o) { m.answers.push(o); } }; calls.start[0](m); return m; }
function close_(m) { calls.start[1](m); }
function wait(t) { return new Promise(function (r) { later(r, t); }); }
function check(what, ok) { console.log((ok ? 'ok      ' : 'NOT OK  ') + what); if (!ok) { console.log(done.slice(-14)); process.exitCode = 1; } }
(async function () {
	var a = open_(); await wait(20); fs.writeFileSync(sessions[0] + '/run/hds-bara-pornire/pasi', '1.0 LANGUAGE\n2.0 RunReactor\n'); await wait(40);
	check('Enigma2 starts once', programs.length === 2);
	close_(a); await wait(60); check('a closed page: rest, nothing ends', done.indexOf('to the bridge: rest') > 0 && done.indexOf('bridge closes') < 0);
	var b = open_(); await wait(20); check('back at once, the same Enigma2', programs.length === 2 && b.answers[0].ws === 4000 && done.indexOf('back') > 0);
	await wait(6500); check('five minutes later it still runs, a page is there', done.indexOf('bridge closes') < 0);
	close_(b); await wait(3000); check('half of the time: still there', done.indexOf('bridge closes') < 0);
	await wait(3600); check('nobody came back: it ends', done.indexOf('stop nobody came back') > 0 && done.indexOf('may sleep') > 0);
	var c = open_(); await wait(20); check('the next opening is an ordinary start', programs.length === 4);
	close_(c); await wait(60); check('closed before it was up: it ends at once', done.filter(function (x) { return x === 'stop the page was closed'; }).length === 1);
	await wait(200);
	var d = open_(); await wait(20); fs.writeFileSync(sessions[2] + '/run/hds-bara-pornire/pasi', '2.0 RunReactor\n'); await wait(40); close_(d); await wait(60);
	programs[5].over = programs[4].over = 1; programs[5].emit('exit', null, 'SIGKILL'); await wait(250);
	check('stopped by the television while it rests: no complaint', done.indexOf('stop Enigma2 ended') > 0);
	open_(); await wait(20); check('and the next opening starts again', programs.length === 8);
	sessions.concat(home).forEach(function (x) { fs.rmSync(x, { recursive: true, force: true }); });
	process.exit(process.exitCode || 0);
}());
