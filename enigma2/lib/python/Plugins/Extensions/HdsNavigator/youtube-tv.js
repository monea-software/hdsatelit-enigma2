// Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
// SPDX-License-Identifier: GPL-2.0-only
// Seek in 10/30/60 second steps through the page, then confirm and resume.
(function () {
    'use strict';
    if (window !== window.top || !/^(www\.)?youtube\.com$/.test(location.hostname) ||
            !/^\/tv\/?$/.test(location.pathname) || window.__hdsYouTubeDerulare) return;
    window.__hdsYouTubeDerulare = true;
    // The WPE surface describes the UI. The hardware video plane uses the HDMI output.
    if (window.__hdsYouTubeUHD && window.screen && screen.width < 3840 && screen.height < 2160) {
        try {
            Object.defineProperties(screen, {
                width: {value: 3840, configurable: true},
                height: {value: 2160, configurable: true}
            });
        } catch (e) { /* Some engines expose a read-only screen. */ }
    }

    // The application uses the video bridge. The error bridge is exclusive to HbbTV.
    function observeVideo(bridge) {
        var count = 0, last = '', probed = false;
        function send(data) {
            if (count >= 24) return;
            count++;
            try {
                bridge.postMessage(JSON.stringify({action: 'youtube-stats', data: data})).catch(function () {});
            } catch (e) { /* Older launchers may lack replies. */ }
        }
        function bit(x) { return x === true ? '1' : x === false ? '0' : '?'; }
        function probe(height, level) {
            var mime = 'video/mp4; codecs="vp09.00.' + level + '.08"', mse;
            function report(info) {
                info = info || {};
                send('vp9 ' + height + ' mse=' + bit(mse) + ' supported=' + bit(info.supported) +
                    ' smooth=' + bit(info.smooth) + ' power=' + bit(info.powerEfficient));
            }
            try { mse = MediaSource.isTypeSupported(mime); } catch (e) {}
            try {
                navigator.mediaCapabilities.decodingInfo({type: 'media-source', video: {
                    contentType: mime, width: height * 16 / 9, height: height, bitrate: 15000000, framerate: 60
                }}).then(report, function () { report(); });
            } catch (e) { report(); }
        }
        function known(q) {
            return typeof q === 'string' && /^(hd(720|1080|1440|2160|2880|4320)|highres|large|medium|small|tiny|auto|unknown)$/.test(q);
        }
        function changed(e) {
            var v = e.target;
            if (count >= 24 || !v || v.tagName !== 'VIDEO') return;
            // Probe after document-start codec filters have been installed.
            if (!probed) {
                probed = true;
                probe(1080, '41');
                probe(2160, '51');
            }
            if (v.paused || !v.videoWidth) return;
            var player = document.getElementById('movie_player'), levels = [], quality;
            try { levels = player.getAvailableQualityLevels().filter(known).slice(0, 12); } catch (x) {}
            try { quality = player.getPlaybackQuality(); } catch (x) {}
            var size = v.videoWidth + 'x' + v.videoHeight;
            var info = ' quality=' + (known(quality) ? quality : '-') + ' levels=' + (levels.join(',') || '-');
            if (last === size + info) return;
            last = size + info;
            send('video=' + size + ' ui=' + window.innerWidth + 'x' + window.innerHeight +
                ' screen=' + screen.width + 'x' + screen.height + ' t=' + Math.round(v.currentTime || 0) + info);
        }
        document.addEventListener('loadedmetadata', changed, true);
        document.addEventListener('playing', changed, true);
        document.addEventListener('resize', changed, true);
    }
    var handlers = window.webkit && window.webkit.messageHandlers;
    if (handlers && handlers.hdsnavrelay) observeVideo(handlers.hdsnavrelay);

    var ceas = null, verificare = null, alegere = null, ciclu = null, pas = null;
    var apasat = 0, blocat = 0, intern = false;

    function anuleaza() {
        clearTimeout(ceas);
        clearTimeout(verificare);
        ceas = verificare = null;
        alegere = null;
        ciclu = pas = null;
    }
    // Sample the playing element, never the viewport, a poster or the native player preference.
    // Use media events so an idle page needs no timer. Only scalar measurements cross the bridge.
    var relay = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.hdsnavrelay;
    if (relay && location.protocol === 'https:') {
        var current = null, last = -Infinity, width, height;
        function report(data) {
            data.action = 'youtube-frame';
            try {
                var result = relay.postMessage(JSON.stringify(data));
                if (result && result.catch) result.catch(function () {});
            } catch (_) {}
        }
        function reset() {
            if (current) report({});
            current = null;
            last = -Infinity;
        }
        function sample(e) {
            var v = e.target;
            if (!v || v.tagName !== 'VIDEO') return;
            if (document.hidden || v.ended || v.error || v.readyState < 2 ||
                    !v.videoWidth || !v.videoHeight || v.isConnected === false ||
                    /^(ended|emptied|abort|error|loadstart)$/.test(e.type)) {
                if (v === current) reset();
                return;
            }
            if (v.paused && current && current !== v) return;
            var now = performance.now();
            if (v === current && width === v.videoWidth && height === v.videoHeight && now - last < 4000) return;
            var player = document.getElementById('movie_player');
            if (player && player.contains && !player.contains(v)) return;
            if (v !== current) reset();
            current = v;
            width = v.videoWidth;
            height = v.videoHeight;
            last = now;
            var quality;
            try {
                var q = player && player.getPlaybackQuality && player.getPlaybackQuality();
                if (typeof q === 'string' && /^(auto|tiny|small|medium|large|hd720|hd1080|hd1440|hd2160|hd2880|highres)$/.test(q))
                    quality = q;
            } catch (_) {}
            report({w:width, h:height, q:quality});
        }
        ['timeupdate','loadeddata','ended','emptied','abort','error','loadstart'].forEach(function (name) {
            window.addEventListener(name, sample, true);
        });
        window.addEventListener('pagehide', reset);
        window.addEventListener('hashchange', reset);
    }
    function baraFilm(e) {
        return e && /^YTLR-(PROGRESS-BAR|SEEK-BAR)(-RENDERER)?$/.test(e.tagName);
    }
    function bara() {
        var e = document.activeElement;
        // The player can retain DOM focus while the preview owns TV navigation.
        if (e && e.tagName === 'YTLR-WATCH-DEFAULT') {
            var b = e.querySelector('ytlr-progress-bar.zylon-focus');
            return b && b.querySelector('ytlr-storyboard') ? b : null;
        }
        while (e && e !== document.body) {
            if (e.getAttribute('role') === 'slider' || baraFilm(e)) return e;
            e = e.parentElement;
        }
        return null;
    }
    function film(acceptaRedare) {
        var v = document.querySelector('video');
        return v && (v.paused || acceptaRedare) && !v.ended && isFinite(v.duration) && v.duration > 0 ? v : null;
    }
    function selectie(b, v, player) {
        return {bara: b, film: v, player: player, adresa: location.href,
            sursa: v.currentSrc, timp: v.paused ? v.currentTime : null};
    }
    function aceeasi(a, b, v) {
        return a && a.bara === b && a.film === v && a.sursa === v.currentSrc && a.adresa === location.href &&
            a.timp === v.currentTime && b.isConnected && !document.hidden;
    }
    function eveniment(tip, key, cod, repetat) {
        var e = new KeyboardEvent(tip, {key: key, code: key, bubbles: true,
            cancelable: true, view: window, repeat: !!repetat});
        Object.defineProperty(e, 'keyCode', {value: cod});
        Object.defineProperty(e, 'which', {value: cod});
        return e;
    }
    function trimite(b, key, cod) {
        intern = true;
        try {
            ['keydown', 'keyup'].forEach(function (tip) {
                b.dispatchEvent(eveniment(tip, key, cod));
            });
        } finally { intern = false; }
    }
    function confirma() {
        var a = alegere;
        ceas = null;
        alegere = null;
        if (!a || document.hidden || location.href !== a.adresa || film() !== a.film || a.film.currentSrc !== a.sursa ||
                (a.timp !== null && a.film.currentTime !== a.timp)) return;
        var b = bara();
        if (!b || !b.isConnected || (a.bara && b !== a.bara)) return;
        if (a.player && (b.tagName !== 'YTLR-PROGRESS-BAR' || !a.player.contains(b))) return;
        ciclu = null;
        // Let the page commit its preview without setting currentTime or calling play().
        a.film.playbackRate = 1;
        trimite(b, 'Enter', 13);
    }
    function programeaza(nou) {
        if (nou) pas = nou;
        clearTimeout(ceas);
        clearTimeout(verificare);
        // Give the page the first chance to process the key.
        verificare = setTimeout(function () {
            verificare = null;
            var b = bara(), v = film(true), p = pas, player = null;
            pas = null;
            if (document.hidden || !v) { anuleaza(); return; }
            if (!b || !v.paused) {
                // Pause and focus may arrive in a later frame. Recheck once at
                // the normal deadline, only for this player and its seek bar.
                player = document.activeElement;
                if (b && b.tagName === 'YTLR-PROGRESS-BAR') player = b.closest('ytlr-watch-default');
                if (!player || player.tagName !== 'YTLR-WATCH-DEFAULT') { anuleaza(); return; }
                ciclu = null;
            } else if (p) {
                for (var i = 0; i < p.plus; i++) trimite(b, p.sens > 0 ? 'ArrowRight' : 'ArrowLeft', p.sens > 0 ? 39 : 37);
                ciclu = selectie(b, v);
                ciclu.sens = p.sens;
                ciclu.treapta = p.treapta;
            } else if (!aceeasi(ciclu, b, v)) ciclu = null;
            alegere = selectie(b, v, player);
            if (window.__hdsYouTubeAutoReluare !== false) ceas = setTimeout(confirma, 1500);
        }, 0);
    }
    function directie(e) {
        if (e.key === 'ArrowRight' || e.key === 'MediaFastForward' || e.keyCode === 39 || e.keyCode === 228) return 1;
        if (e.key === 'ArrowLeft' || e.key === 'MediaRewind' || e.keyCode === 37 || e.keyCode === 227) return -1;
        return 0;
    }
    function opreste(e) { e.preventDefault(); e.stopImmediatePropagation(); }
    // Some TV players ignore WPE media keys. Route them through the same
    // arrow handlers as the remote, including the first step and key release.
    var media = 0;
    function tastaMedia(e) {
        var sens = e.keyCode === 228 || e.key === 'MediaFastForward' ? 1 :
            e.keyCode === 227 || e.key === 'MediaRewind' ? -1 : 0;
        if (!sens) return;
        var tinta = document.activeElement, sus = e.type === 'keyup';
        if (sus && media !== sens) return;
        var repetat = media === sens;
        if (sus) media = 0;
        var v = document.querySelector('video');
        var inPlayer = tinta && (tinta === v || tinta.tagName === 'YTLR-WATCH-DEFAULT' || baraFilm(bara()));
        if (document.hidden || !v || v.ended || !isFinite(v.duration) || v.duration <= 0 ||
                !inPlayer) {
            if (repetat) {
                opreste(e);
                iesire();
            }
            return;
        }
        if (!sus) media = sens;
        opreste(e);
        tinta.dispatchEvent(eveniment(e.type, sens > 0 ? 'ArrowRight' : 'ArrowLeft',
            sens > 0 ? 39 : 37, !sus && (repetat || e.repeat)));
    }
    window.addEventListener('keydown', tastaMedia, true);
    window.addEventListener('keyup', tastaMedia, true);
    window.addEventListener('keydown', function (e) {
        if (intern) return;
        var sens = directie(e), repetat = apasat === sens || e.repeat;
        if (!sens) { apasat = blocat = 0; anuleaza(); return; }
        apasat = sens;
        if (blocat) { opreste(e); return; }
        var b = bara(), v = film(), treapta = 1;
        if (v && b && aceeasi(ciclu, b, v) && ciclu.sens === sens) {
            treapta = ciclu.treapta;
            if (!repetat) {
                if (treapta === 3) {
                    opreste(e);
                    anuleaza();
                    blocat = sens;
                    alegere = selectie(b, v);
                    confirma();
                    return;
                }
                treapta++;
            }
        }
        programeaza({sens: sens, treapta: treapta, plus: [0, 0, 2, 5][treapta]});
    }, true);
    window.addEventListener('keyup', function (e) {
        if (intern || !apasat || directie(e) !== apasat) return;
        apasat = 0;
        if (blocat) { blocat = 0; opreste(e); return; }
        programeaza();
    }, true);
    function iesire() { media = apasat = blocat = 0; anuleaza(); }
    window.addEventListener('blur', iesire);
    window.addEventListener('hashchange', iesire);
    function leavePage() {
        iesire();
        cancelCheck();
    }
    window.addEventListener('pagehide', leavePage);
    document.addEventListener('visibilitychange', leavePage);

    // A play request can leave the board pipeline paused. Re-preroll once
    // per MSE source only if the clock is stuck despite usable media ahead.
    var retried = new WeakMap(), pending = null;
    function covers(ranges, time, ahead) {
        for (var i = 0; i < ranges.length; ++i)
            if (ranges.start(i) <= time && ranges.end(i) >= time + ahead) return true;
        return false;
    }
    function playable(v) {
        return !document.hidden && v.isConnected && !v.paused && !v.ended && !v.seeking &&
            !v.error && v.playbackRate === 1 && v.readyState >= 3 && isFinite(v.duration) &&
            v.duration > v.currentTime + 2 && v.currentSrc.indexOf('blob:') === 0 &&
            v.getClientRects().length && covers(v.buffered, v.currentTime, 2) &&
            covers(v.seekable, v.currentTime, 0.05);
    }
    function cancelCheck(e) {
        if (pending && (!e || pending.video === e.target)) {
            clearTimeout(pending.timer);
            pending = null;
        }
    }
    function checkPlayback(e) {
        var v = e.target;
        if (v.tagName !== 'VIDEO') return;
        if (!playable(v) || retried.get(v) === v.currentSrc) {
            cancelCheck(e);
            return;
        }
        var src = v.currentSrc, url = location.href, time = v.currentTime;
        if (pending && pending.video === v && pending.src === src && pending.time === time && pending.url === url) return;
        cancelCheck();
        pending = {video: v, src: src, time: time, url: url, timer: setTimeout(function () {
            pending = null;
            if (location.href !== url || v.currentSrc !== src || v.currentTime !== time || !playable(v)) return;
            retried.set(v, src);
            // Seeking to the exact same timestamp can be a no-op in WebKit.
            try { v.currentTime = time + 0.05; } catch (_) { /* Source detached during seek. */ }
        }, 4000)};
    }
    ['play', 'playing', 'waiting', 'canplay'].forEach(function (name) {
        document.addEventListener(name, checkPlayback, true);
    });
    ['pause', 'seeking', 'emptied', 'ended', 'error'].forEach(function (name) {
        document.addEventListener(name, cancelCheck, true);
    });
}());
