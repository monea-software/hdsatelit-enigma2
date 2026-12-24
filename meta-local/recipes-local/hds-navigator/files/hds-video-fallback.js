/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 */
(function () {
    "use strict";
    var requested = new WeakMap(), protectedMedia = new WeakSet(), manifests = new Set();
    var Media = window.HTMLMediaElement;
    if (Media && Media.prototype && typeof Media.prototype.canPlayType === "function") {
        var canPlay = Media.prototype.canPlayType;
        Media.prototype.canPlayType = function (type) {
            var native = canPlay.apply(this, arguments);
            return native || (/^(?:video\/|audio\/|application\/(?:dash\+xml|vnd\.apple\.mpegurl|x-mpegurl))/i.test(String(type || "")) ? "maybe" : "");
        };
    }
    function address(value) {
        if (!value || !String(value).trim()) return "";
        try {
            var u = new URL(String(value || ""), document.baseURI);
            return /^https?:$/.test(u.protocol) && u.href.length <= 16384 ? u.href : "";
        } catch (error) { return ""; }
    }
    function remember(value, type) {
        var u = address(value);
        if (u && (/(?:\.mpd|\.m3u8)(?:[?#]|$)/i.test(u) ||
                /application\/(?:dash\+xml|vnd\.apple\.mpegurl|x-mpegurl)/i.test(type || ""))) {
            if (manifests.size < 4) manifests.add(u);
        }
    }
    if (typeof window.fetch === "function") {
        var fetch = window.fetch;
        window.fetch = function (input) {
            var u = input && input.url || input;
            remember(u);
            return fetch.apply(this, arguments).then(function (response) {
                remember(response.url || u, response.headers && response.headers.get("content-type"));
                return response;
            });
        };
    }
    var X = window.XMLHttpRequest;
    if (X && X.prototype && X.prototype.open) {
        var open = X.prototype.open;
        X.prototype.open = function (method, value) {
            var u = value, request = this;
            remember(u);
            request.addEventListener("loadend", function () {
                try { remember(request.responseURL || u, request.getResponseHeader("content-type")); }
                catch (error) { /* A cancelled request has no response headers. */ }
            }, { once: true });
            return open.apply(this, arguments);
        };
    }
    document.addEventListener("encrypted", function (event) {
        if (event.target) protectedMedia.add(event.target);
    }, true);
    var relayed = new WeakMap();
    function notice(video, text) {
        if (!text || !video.parentNode) return;
        video.title = text;
        var node = document.createElement("p");
        node.textContent = text;
        video.parentNode.insertBefore(node, video.nextSibling);
    }
    function status(video, state) {
        if (!video.isConnected || (video.currentSrc || video.src) !== state.url) {
            if (state.timer) clearInterval(state.timer);
            return Promise.resolve({});
        }
        return window.webkit.messageHandlers.hdsnavrelay.postMessage(JSON.stringify({ action: "status" })).then(function (reply) {
            var result = JSON.parse(reply || "{}");
            if (result.message && !state.failed) {
                state.failed = true;
                if (state.timer) clearInterval(state.timer);
                notice(video, result.message);
            }
            return result;
        });
    }
    function recover(event) {
        var video = event.target;
        if (!video || !/^(VIDEO|AUDIO)$/.test(video.tagName || "") ||
                requested.get(video) === (video.currentSrc || video.src) ||
                protectedMedia.has(video) || video.mediaKeys) return;
        var active = relayed.get(video);
        if (active && (video.currentSrc || video.src) === active.url) return;
        if (active) {
            if (active.timer) clearInterval(active.timer);
            relayed.delete(video);
        }
        // playbin can keep just the audio when the fixed board sink refuses the software video decoder.
        // That is loadedmetadata with no video dimensions, not a MEDIA_ERR_DECODE.
        if (event.type === "loadedmetadata") {
            if (video.tagName !== "VIDEO" || video.videoWidth) return;
        } else if (!video.error || (video.error.code !== 3 && video.error.code !== 4)) return;
        var original = video.currentSrc || video.src, u = address(original);
        if (!u && /^blob:/i.test(original || "") && manifests.size === 1) u = manifests.values().next().value;
        var handlers = window.webkit && window.webkit.messageHandlers;
        var pageRelay = video.tagName === "VIDEO" && handlers && handlers.hdsnavrelay;
        var bridge = pageRelay || handlers && handlers.hdsnavvideo;
        if (!u || !bridge || typeof bridge.postMessage !== "function") return;
        if (!pageRelay && event.type === "loadedmetadata") return;
        requested.set(video, original);
        if (pageRelay) {
            var loop = video.loop, wasPaused = video.paused;
            // Stop the rejected audio-only pipeline and its download before the probe and software frame pool start.
            video.pause();
            video.removeAttribute("src");
            Array.prototype.forEach.call(video.querySelectorAll("source"), function (source) { source.removeAttribute("src"); });
            video.load();
            var restoreNative = function () {
                var current = video.currentSrc || video.src;
                if (!video.isConnected || (current && current !== original)) return;
                video.src = original;
                if (!wasPaused) {
                    var restored = video.play();
                    if (restored) restored.catch(function () {});
                }
            };
            bridge.postMessage(JSON.stringify({ action: "prepare", url: u })).then(function (reply) {
                var result = JSON.parse(reply || "{}");
                var current = video.currentSrc || video.src;
                if (protectedMedia.has(video) || video.mediaKeys || !video.isConnected || (current && current !== original)) return;
                if (!result.url) {
                    restoreNative();
                    return;
                }
                // Segment looping in playbin sends non-flushing seeks even to a non-seekable HTTP relay.
                // Keep looping at the media-element boundary, with a fresh pipeline for each iteration.
                video.loop = false;
                var state = { url: result.url, loop: loop };
                relayed.set(video, state);
                video.src = result.url;
                notice(video, result.message);
                var playing = video.play();
                if (playing) playing.catch(function () {});
                state.timer = setInterval(function () { status(video, state).catch(function () {}); }, 5000);
            }).catch(restoreNative);
            return;
        }
        // Give back the failed browser pipeline before the receiver opens its player.
        video.pause();
        video.removeAttribute("src");
        Array.prototype.forEach.call(video.querySelectorAll("source"), function (source) { source.removeAttribute("src"); });
        video.load();
        bridge.postMessage(u);
    }
    document.addEventListener("error", recover, true);
    document.addEventListener("loadedmetadata", recover, true);
    document.addEventListener("ended", function (event) {
        var video = event.target, state = relayed.get(video);
        if (!state) return;
        status(video, state).then(function (result) {
            if (!result.message && state.loop && (video.currentSrc || video.src) === state.url) {
                video.load();
                var playing = video.play();
                if (playing) playing.catch(function () {});
            }
        }).catch(function () {});
    }, true);
}());
/* YTV0412A (AS435, Vu+ Solo4K 0.8.0, YouTube pentru televizor): pagina alegea VP9 (vp09.02 HDR 1080p60, apoi vp09.00),
 * fiindca WebKit il stie prin decodorul din procesor; placa nu are VP9, decodarea in procesor dadea "unsupported
 * bitstream" si filmul ramanea la "Chargement". Lansatorul (enigma2, HdsNavigator/lansator.py) pune inaintea acestui
 * fisier window.hdsCodecuriFaraPlaca = codecurile pe care decodorul placii nu le ia, dupa sablonul dvbvideosink
 * (["vp9", "av1"] pe Vu+ Solo4K, ["av1"] pe placile cu VP9). Numai pe paginile YouTube ele sunt refuzate in
 * MediaSource.isTypeSupported, canPlayType si mediaCapabilities.decodingInfo, deci pagina cere un codec decodat de placa
 * (H.264, sau VP9 unde exista). Fara lista (enigma2 de dinainte, placa ia tot): nimic schimbat. Blocul sta la coada
 * fisierului, ca sa fie invelisul exterior peste canPlayType-ul de mai sus (care raspunde "maybe" la orice video). */
(function () {
    "use strict";
    var fara = window.hdsCodecuriFaraPlaca, loc = window.location;
    if (!fara || typeof fara.length !== "number" || !loc ||
            !/(^|\.)youtube(-nocookie)?\.com$/i.test(loc.hostname || "")) return;
    var tipare = { vp9: /vp0?9/i, av1: /av01|(^|[^a-z0-9])av1([^a-z0-9]|$)/i }, refuzate = [];
    for (var i = 0; i < fara.length; i++)
        if (Object.prototype.hasOwnProperty.call(tipare, fara[i])) refuzate.push(tipare[fara[i]]);
    if (!refuzate.length) return;
    function rau(tip) {
        var text = String(tip || "");
        for (var k = 0; k < refuzate.length; k++)
            if (refuzate[k].test(text)) return true;
        return false;
    }
    ["MediaSource", "WebKitMediaSource", "ManagedMediaSource"].forEach(function (nume) {
        var MS = window[nume];
        if (!MS || typeof MS.isTypeSupported !== "function") return;
        var original = MS.isTypeSupported;
        try {
            Object.defineProperty(MS, "isTypeSupported", { configurable: true, writable: true, value: function (tip) {
                return rau(tip) ? false : original.apply(this, arguments);
            } });
        } catch (error) { /* ramane cel original */ }
    });
    var Media = window.HTMLMediaElement;
    if (Media && Media.prototype && typeof Media.prototype.canPlayType === "function") {
        var poate = Media.prototype.canPlayType;
        Media.prototype.canPlayType = function (tip) {
            return rau(tip) ? "" : poate.apply(this, arguments);
        };
    }
    var capabilitati = window.navigator && window.navigator.mediaCapabilities;
    if (capabilitati && typeof capabilitati.decodingInfo === "function") {
        var info = capabilitati.decodingInfo;
        capabilitati.decodingInfo = function (cfg) {
            if (rau(cfg && cfg.video && cfg.video.contentType))
                return Promise.resolve({ supported: false, smooth: false, powerEfficient: false, configuration: cfg });
            return info.apply(this, arguments);
        };
    }
}());
/* YSN0812A (AS735, Novaler 4K PRO 0.8.0; AS521, Novaler 4K): YouTube pentru televizor din meniul Aplicatii avea imagine
 * fara sunet. Pagina cere sunetul opus; opus se decodeaza in procesor si pleaca placii ca PCM (AUDIOTYPE_RAW), iar
 * serverul media al placilor Novaler (/dev/exe, ca pe ZGEMMA H8, unde PCM-ul la placa e masurat mut) n-are drum pentru PCM.
 * Numai pe paginile YouTube sunetul opus si vorbis (si audio/webm, care le poarta numai pe ele) si AAC HE (mp4a.40.5,
 * mp4a.40.29: sink-ul placii ia numai AAC LC, altfel tot PCM ar iesi) e refuzat in MediaSource.isTypeSupported,
 * canPlayType si mediaCapabilities.decodingInfo, deci pagina cere AAC LC (mp4a.40.2), pe care il decodeaza placa, ca la
 * YouTube-ul nativ. Nu depinde de lista lansatorului (window.hdsCodecuriFaraPlaca): enigma2 de pe Novaler si de pe alfe
 * nu o pune. Blocul sta la coada fisierului, deci e invelisul exterior peste cele de mai sus. */
(function () {
    "use strict";
    var loc = window.location;
    if (!loc || !/(^|\.)youtube(-nocookie)?\.com$/i.test(loc.hostname || "")) return;
    function rau(tip) {
        var text = String(tip || "");
        return /opus|vorbis|mp4a\.40\.(5|29)(?![0-9])/i.test(text) || /^\s*audio\/webm\s*(;|$)/i.test(text);
    }
    ["MediaSource", "WebKitMediaSource", "ManagedMediaSource"].forEach(function (nume) {
        var MS = window[nume];
        if (!MS || typeof MS.isTypeSupported !== "function") return;
        var original = MS.isTypeSupported;
        try {
            Object.defineProperty(MS, "isTypeSupported", { configurable: true, writable: true, value: function (tip) {
                return rau(tip) ? false : original.apply(this, arguments);
            } });
        } catch (error) { /* ramane cel original */ }
    });
    var Media = window.HTMLMediaElement;
    if (Media && Media.prototype && typeof Media.prototype.canPlayType === "function") {
        var poate = Media.prototype.canPlayType;
        Media.prototype.canPlayType = function (tip) {
            return rau(tip) ? "" : poate.apply(this, arguments);
        };
    }
    var capabilitati = window.navigator && window.navigator.mediaCapabilities;
    if (capabilitati && typeof capabilitati.decodingInfo === "function") {
        var info = capabilitati.decodingInfo;
        capabilitati.decodingInfo = function (cfg) {
            if (rau(cfg && cfg.audio && cfg.audio.contentType) || rau(cfg && cfg.video && cfg.video.contentType))
                return Promise.resolve({ supported: false, smooth: false, powerEfficient: false, configuration: cfg });
            return info.apply(this, arguments);
        };
    }
}());
