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
