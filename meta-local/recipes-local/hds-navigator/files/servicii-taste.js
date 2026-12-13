/* Copyright (C) 2026 moneasoftware.com si hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * Comenzile media pe paginile serviciilor. Nu citeste conturi, cookie-uri sau campuri de text. */
(function () {
    "use strict";
    if (!/(^|\.)(netflix\.com|disneyplus\.com|bamgrid\.com|dssott\.com|hbomax\.com|max\.com|skyshowtime\.com|primevideo\.com|shahid\.mbc\.net)$/i.test(location.hostname || "")) return;
    var incompatibil = /vp0?9|av01|(^|[^a-z0-9])av1([^a-z0-9]|$)/i;
    ["MediaSource", "WebKitMediaSource", "ManagedMediaSource"].forEach(function (n) {
        var m = window[n];
        if (!m || typeof m.isTypeSupported !== "function") return;
        var original = m.isTypeSupported;
        m.isTypeSupported = function (tip) {
            return incompatibil.test(String(tip || "")) ? false : original.apply(this, arguments);
        };
    });
    if (window.HTMLMediaElement && typeof window.HTMLMediaElement.prototype.canPlayType === "function") {
        var canPlay = window.HTMLMediaElement.prototype.canPlayType;
        window.HTMLMediaElement.prototype.canPlayType = function (tip) {
            return incompatibil.test(String(tip || "")) ? "" : canPlay.apply(this, arguments);
        };
    }
    if (navigator.mediaCapabilities && typeof navigator.mediaCapabilities.decodingInfo === "function") {
        var decodingInfo = navigator.mediaCapabilities.decodingInfo;
        navigator.mediaCapabilities.decodingInfo = function (config) {
            if (config && config.video && incompatibil.test(String(config.video.contentType || ""))) {
                return Promise.resolve({ supported: false, smooth: false, powerEfficient: false });
            }
            return decodingInfo.apply(this, arguments);
        };
    }
    document.addEventListener("keydown", function (e) {
        if (!/^Media(PlayPause|Play|Pause|Stop|FastForward|Rewind)$/.test(e.key || "")) return;
        var v = Array.prototype.find.call(document.querySelectorAll("video"), function (v) {
            var r = v.getBoundingClientRect();
            return r.width > 0 && r.height > 0 && v.readyState > 0;
        });
        if (!v) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        if (e.repeat && /Play|Pause|Stop/.test(e.key)) return;
        try {
            if (e.key === "MediaPause" || e.key === "MediaStop" || (e.key === "MediaPlayPause" && !v.paused)) v.pause();
            else if (e.key === "MediaPlay" || e.key === "MediaPlayPause") {
                var p = v.play();
                if (p && p.catch) p.catch(function () {});
            } else if (Number.isFinite(v.duration)) {
                v.currentTime = Math.max(0, Math.min(v.duration, v.currentTime + (e.key === "MediaRewind" ? -10 : 10)));
            }
        } catch (_) {}
    }, true);
})();
