/* Only in our small trial application (probatuner), never in HD Satelit E2: samples sent to its own page at their own speed, as a receiver sends a channel.
 * Only on the television itself. GET /ts/NAME.ts?burst=SECONDS&pad=PACKETS. SPDX-License-Identifier: GPL-2.0-only */
'use strict';
var o = require('./main.js'), fs = require('fs'), http = require('http'), path = require('path');
/* burst: seconds sent at once at the beginning; pad: empty packets after each packet of the first seconds (is it bytes or time that the player waits for?) */
function sample(name, res, opt) {
	var burst = +(/burst=([\d.]+)/.exec(opt) || [])[1] || 0, pad = +(/pad=(\d+)/.exec(opt) || [])[1] || 0, empty = Buffer.alloc(188 * pad, 255);
	for (var z = 0; z < pad; z++) { empty.set([71, 31, 255, 16], z * 188); }
	var b, pos = 0, t0 = Date.now(), first = null, last = 0, rate, timer;
	try { b = fs.readFileSync(path.join(o.home, path.basename(name))); } catch (e) { res.writeHead(404); res.end(); return; }
	for (var i = 0; i + 188 <= b.length; i += 188) { if (b[i + 3] & 32 && b[i + 4] > 6 && b[i + 5] & 16) { var p = b.readUInt32BE(i + 6) / 45000; if (first === null) { first = p; } last = p; } }
	rate = b.length / Math.max(1, last - first);
	res.writeHead(200, { 'Content-Type': 'video/mp2t', 'Access-Control-Allow-Origin': '*' });
	timer = setInterval(function () {
		var to = Math.min(b.length, Math.floor(((Date.now() - t0) / 1000 + burst) * rate / 188) * 188);
		if (to > pos) {
			if (pad && Date.now() - t0 < 6000) { for (var i = pos; i < to; i += 188) { res.write(b.slice(i, i + 188)); res.write(empty); } } else { res.write(b.slice(pos, to)); }
			pos = to;
		}
		if (pos >= b.length) { clearInterval(timer); res.end(); }
	}, 40);
	res.on('close', function () { clearInterval(timer); o.log('ts closed at ' + pos + ' of ' + b.length); });
}
http.createServer(function (q, res) { if (/^\/ts\//.test(q.url)) { sample(q.url.split('?')[0].slice(4), res, q.url); } else { res.writeHead(404); res.end(); } }).listen(8899, '127.0.0.1').on('error', function (e) { o.log('samples ' + e.message); });
