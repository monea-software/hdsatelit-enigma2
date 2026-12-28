/* The service of HD Satelit E2 on webOS: starts the bridge and Enigma2, tells the page where they are, stops them with it.
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only */
'use strict';
var fs = require('fs'), cp = require('child_process'), path = require('path');
var HOME = __dirname, ID = require(HOME + '/package.json').name, LOG = '/tmp/' + ID + '.log';
var Service = require('webos-service'), service = new Service(ID);
var loaded = process.uptime();
var run = null, pages = [], activity = null, bye = null;

function tellAll(o) { o.returnValue = true; pages.forEach(function (m) { try { m.respond(o); } catch (e) { /* that page is gone */ } }); }
var logged = 0;
function log(t) { try { if (logged++ % 2000 === 0 && fs.existsSync(LOG) && fs.statSync(LOG).size > 262144) { fs.truncateSync(LOG); } fs.appendFileSync(LOG, new Date().toISOString().slice(11, 23) + ' ' + t + '\n'); } catch (e) { /* nothing to write in */ } }
/* Packages made on Windows lose the right to execute, and an installer may too: the program is copied where it can have it. */
function program(name, dir) {
	var from = path.join(HOME, name), to = path.join(dir, name);
	try { fs.accessSync(from, fs.constants.X_OK); return from; } catch (e) { fs.copyFileSync(from, to); fs.chmodSync(to, 493); return to; }
}
function remove(dir) { try { fs.rmSync(dir, { recursive: true, force: true }); } catch (e) { log('remove ' + e.code); } }
/* Folders of sessions whose service was stopped by the television before it could remove them: they are in memory. */
var live = {};
function leftovers() {
	fs.readdirSync('/tmp').forEach(function (n) {
		var d = '/tmp/' + n;
		try { if (/^hds-e2-[A-Za-z0-9]{6}$/.test(n) && !live[d] && fs.lstatSync(d).uid === process.getuid()) { remove(d); log('removed ' + n); } } catch (e) { /* gone */ }
	});
}
/* What Enigma2 worked out at a start and may use at the next ones of the same installation (sitecustomize.py, GStreamer's list of plugins). */
function kept() {
	var state = HOME + '/state', name = 'start-' + Math.round(fs.statSync(HOME + '/start.sh').ctimeMs), d = state + '/' + name;
	try {
		fs.mkdirSync(d, { recursive: true, mode: 448 });
		fs.readdirSync(state).forEach(function (n) { if (/^start-\d+$/.test(n) && n !== name) { remove(state + '/' + n); } });
		return d;
	} catch (e) { log('kept ' + e.code); return ''; }
}
function group(p, signal) { try { process.kill(-p.pid, signal); } catch (e) { try { p.kill(signal); } catch (x) { /* already gone */ } } }

/* Whoever closes the application or opens another one often comes back soon, and a start takes 16 s: Enigma2 waits for REST in standby, without playing anything, and a new page finds
 * it as it was. If the television needs its memory and stops it, the next opening is an ordinary start. */
var REST = 5 * 60000;
function rest() {
	var r = run;
	if (!r || !r.up) { stop('the page was closed'); return; }		/* it had not finished to start */
	log('rest, Enigma2 has ' + memory(r.e2.pid) + ' MB');
	r.bridge.stdin.write('rest\n');
	r.rest = setTimeout(function () { stop('nobody came back'); }, REST);
}
function stop(why) {
	var r = run; run = null;
	if (!r) { return; }
	clearTimeout(r.rest);
	log('stop ' + why); clearInterval(r.watch); clearTimeout(r.guide);
	/* Enigma2 ends by itself when the bridge closes its socket; whatever of its group stays is stopped here. */
	r.bridge.stdin.end();
	setTimeout(function () { if (r.e2) { group(r.e2, 'SIGTERM'); } }, 6500);
	setTimeout(function () { if (r.e2) { group(r.e2, 'SIGKILL'); } r.bridge.kill('SIGKILL'); remove(r.dir); delete live[r.dir]; if (r.fd !== undefined) { fs.closeSync(r.fd); } if (!run && activity) { service.activityManager.complete(activity, function () {}); activity = null; } }, 8000);
}
function start(params) {
	var dir = fs.mkdtempSync('/tmp/hds-e2-'), name = 'hds.e2.' + process.pid + '.' + path.basename(dir).slice(7), r = run = { dir: dir, name: name, since: Date.now() }, text = '';
	log('start node ' + process.version + ' uid ' + process.getuid() + ', loaded in ' + loaded.toFixed(1) + ' s, asked at ' + process.uptime().toFixed(1));
	live[dir] = 1; setTimeout(leftovers, 45000);
	r.bridge = cp.spawn(program('bridge', dir), [name].concat(params.demo ? ['demo'] : [dir, HOME]), { stdio: ['pipe', 'pipe', 'pipe'] });
	r.bridge.on('error', function (e) { log('bridge ' + e.message); tellAll({ ended: e.message }); });
	r.bridge.on('exit', function (c, s) { log('bridge ended ' + c + ' ' + s); });
	r.bridge.stderr.on('data', function (b) { String(b).split('\n').forEach(function (l) { if (l) { log(l); } }); });
	r.bridge.stdout.on('data', function (b) {
		text += b; var m = /PORT (\d+)/.exec(text);
		if (!m || r.port) { return; }
		r.port = +m[1]; tellAll({ ws: r.port, http: r.http });
		if (!params.demo) { enigma(r, /^[a-z]{2,3}(-[A-Za-z]{2,4}){0,2}$/.test(params.language) ? params.language : ''); }
	});
}
function enigma(r, language) {		/* language: of the television, for the first question of Enigma2 */
	var out = 'ignore', last = '';
	if (fs.existsSync('/tmp/hds-e2-log')) { r.fd = fs.openSync('/tmp/hds-e2.log', 'w'); out = r.fd; }
	r.e2 = cp.spawn('/bin/sh', ['./start.sh', r.dir, r.name], { cwd: HOME, detached: true, stdio: ['ignore', out, out],
		env: Object.assign({}, process.env, { HDS_PLAYER: 'android', HDS_CACHE: kept(), HDS_LOG: out === 'ignore' ? '' : '1', HDS_TV_LANGUAGE: language }) });
	r.e2.on('error', function (e) { log('start.sh ' + e.message); tellAll({ ended: e.message }); });
	r.e2.on('exit', function (c, s) { log('Enigma2 ended ' + c + ' ' + s + ' after ' + (Date.now() - r.since) + ' ms'); if (run === r) { tellAll({ ended: c === null ? s : c }); stop('Enigma2 ended'); } });
	guide(r, 50000);
	r.watch = setInterval(function () {
		fs.readFile(r.dir + '/run/hds-bara-pornire/pasi', 'utf8', function (e, t) {
			var l = e ? '' : t.trim().split('\n').pop(), s = l.slice(l.indexOf(' ') + 1);
			if (s && s !== last) { last = s; tellAll({ step: s }); if (s === 'RunReactor') { r.up = true; clearInterval(r.watch); log('steps ' + t.trim().replace(/\n/g, ' | ')); } }
		});
	}, 150);
}
/* The guide that the television gathers from its own tuner is given to any application (com.webos.epgdb). Enigma2 finds it in its /tmp, in the form that lgtuner.py reads:
 * {"TSID_SID_ONID": [[start, seconds, title, description], ...]}. First what is on now and next, then the whole schedule; again later, because it grows. */
function moment(t) { var a = String(t).split(',').map(Number); return Date.UTC(a[0], a[1] - 1, a[2], a[3], a[4], a[5] || 0) / 1000; }
function guide(r, wait) {
	r.guide = setTimeout(function () {
		var all = {}, seen = {}, n = 0, kinds = ['programPF:4', 'programSCH:4'], old = Date.now() / 1000;
		(function next(kind, page) {
			var q = { from: 'com.webos.service.legacybroadcast.' + kind, limit: 500 };
			if (page) { q.page = page; }
			service.call('luna://com.webos.epgdb/find', { query: q }, function (m) {
				var p = m.payload || {};
				if (run !== r) { return; }
				if (!p.returnValue) { log('guide ' + kind + ' ' + p.errorCode + ' ' + p.errorText); }
				(p.results || []).forEach(function (e) {
					var a = moment(e.startTime), b = moment(e.endTime), c = e.signalChannelId, more = (e.extendedDescription || []).map(function (x) { return x.extendedText || ''; }).join('').trim();
					if (!c || !e.programName || !(b > a) || b < old || seen[c + a]) { return; }
					seen[c + a] = 1; n++; (all[c] = all[c] || []).push([a, b - a, e.programName, ((e.description || '') + (more.length > 3 ? '\n' + more : '')).trim()]);
				});
				if (p.next) { next(kind, p.next); return; }
				if (kind === kinds[0]) { next(kinds[1]); return; }
				if (n) {
					var f = r.dir + '/tmp/hds-lg-guide.json';
					try { fs.writeFileSync(f + '.new', JSON.stringify(all)); fs.renameSync(f + '.new', f); } catch (e) { log('guide ' + e.code); }
				}
				log('guide: ' + n + ' programmes for ' + Object.keys(all).length + ' channels');
				guide(r, 45 * 60000);
			});
		}(kinds[0]));
	}, wait);
}
service.register('start', function (m) {
	clearTimeout(bye);
	if (!activity) { service.activityManager.create('hds-e2', function (a) { activity = a; }); }
	pages.push(m);
	if (run && run.rest) { clearTimeout(run.rest); run.rest = null; log('back'); }
	if (!run) { try { start(m.payload.params || {}); } catch (e) { log('start ' + e.stack); m.respond({ returnValue: false, ended: e.message }); return; } }
	m.respond({ returnValue: true, subscribed: true, mute: fs.existsSync('/tmp/hds-e2-mute'), ws: run.port, http: run.http });		/* mute: our trials at night */
}, function (m) {
	pages = pages.filter(function (x) { return x !== m && x.uniqueToken !== m.uniqueToken; });
	log('page left, ' + pages.length + ' more');
	/* A page that is loaded again asks again at once; one that was closed does not. */
	if (!pages.length) { clearTimeout(bye); bye = setTimeout(rest, 1500); }
});
/* memory of a program, in MB: in use and put aside (swap) */
function memory(pid) {
	try { var t = fs.readFileSync('/proc/' + pid + '/status', 'utf8'); return ['VmRSS', 'VmSwap'].map(function (n) { return Math.round((new RegExp(n + ':\\s+(\\d+)').exec(t) || [0, 0])[1] / 1024); }); } catch (e) { return []; }
}
service.register('state', function (m) {
	m.respond({ returnValue: true, node: process.version, up: Math.round(process.uptime()), bridge: run ? run.bridge.pid : 0, e2: run && run.e2 ? run.e2.pid : 0, since: run ? Date.now() - run.since : 0,
		memory: { service: memory(process.pid), bridge: run ? memory(run.bridge.pid) : [], e2: run && run.e2 ? memory(run.e2.pid) : [] } });
});
process.on('exit', function () { if (run) { if (run.e2) { group(run.e2, 'SIGKILL'); } run.bridge.kill('SIGKILL'); } });
module.exports = { service: service, log: log, home: HOME };
