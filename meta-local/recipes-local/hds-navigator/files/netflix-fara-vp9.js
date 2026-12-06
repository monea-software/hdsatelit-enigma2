/* Cardul Netflix pe motorul wpe (hds-navigator, Components/HdsAplicatii.py, SCURTATURI_DRM): numai pe netflix.com, VP9 si
 * AV1 sunt refuzate in MediaSource.isTypeSupported, canPlayType si mediaCapabilities.decodingInfo. Placile n-au VP9/AV1 in
 * caps-urile sink-urilor, deci pagina trebuie sa ceara H.264 (avc1), decodat de placa (acelasi lucru ca blocul fara VP9
 * de la YouTube). Pus cu --script (HdsAplicatii.argumenteAplicatie, DOSAR_SCRIPTURI = /usr/share/hds-navigator/aplicatii).
 * Probat pe receptoare cu 0.8.0 (Viper 4K V40 si Novaler 4K PRO, 05.12): film Widevine protejat redat in navigator. */
(function () {
    "use strict";
    if (!/(^|\.)netflix\.com$/i.test(location.hostname || "")) return;
    var refuzat = /vp0?9|av01|(^|[^a-z0-9])av1([^a-z0-9]|$)/i;
    function rau(tip) { return refuzat.test(String(tip || "")); }
    ["MediaSource", "WebKitMediaSource", "ManagedMediaSource"].forEach(function (nume) {
        var MS = window[nume];
        if (!MS || typeof MS.isTypeSupported !== "function") return;
        var orig = MS.isTypeSupported;
        try {
            Object.defineProperty(MS, "isTypeSupported", { configurable: true, writable: true, value: function (tip) {
                return rau(tip) ? false : orig.apply(this, arguments);
            } });
        } catch (e) { /* ramane cel original */ }
    });
    var Media = window.HTMLMediaElement;
    if (Media && Media.prototype && typeof Media.prototype.canPlayType === "function") {
        var poate = Media.prototype.canPlayType;
        Media.prototype.canPlayType = function (tip) {
            return rau(tip) ? "" : poate.apply(this, arguments);
        };
    }
    var mc = navigator.mediaCapabilities;
    if (mc && typeof mc.decodingInfo === "function") {
        var info = mc.decodingInfo;
        mc.decodingInfo = function (cfg) {
            var v = cfg && cfg.video && cfg.video.contentType;
            if (rau(v))
                return Promise.resolve({ supported: false, smooth: false, powerEfficient: false, configuration: cfg });
            return info.apply(this, arguments);
        };
    }
}());
