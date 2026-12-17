// Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
// SPDX-License-Identifier: GPL-2.0-only
// Trepte de salt 10/30/60 secunde prin tastele paginii; apoi confirmare si redare.
(function () {
    'use strict';
    if (window !== window.top || !/^(www\.)?youtube\.com$/.test(location.hostname) ||
            !/^\/tv\/?$/.test(location.pathname) || window.__hdsYouTubeDerulare) return;
    window.__hdsYouTubeDerulare = true;
    var ceas = null, verificare = null, alegere = null, ciclu = null, pas = null;
    var apasat = 0, blocat = 0, intern = false;

    function anuleaza() {
        clearTimeout(ceas);
        clearTimeout(verificare);
        ceas = verificare = null;
        alegere = null;
        ciclu = pas = null;
    }
    function bara() {
        var e = document.activeElement;
        while (e && e !== document.body) {
            if (e.getAttribute('role') === 'slider' ||
                    /^(YTLR-(PROGRESS-BAR|SEEK-BAR)(-RENDERER)?)$/.test(e.tagName)) return e;
            e = e.parentElement;
        }
        return null;
    }
    function film() {
        var v = document.querySelector('video');
        return v && v.paused && !v.ended && isFinite(v.duration) && v.duration > 0 ? v : null;
    }
    function aceeasi(a, b, v) {
        return a && a.bara === b && a.film === v && a.adresa === location.href &&
            a.timp === v.currentTime && b.isConnected && !document.hidden;
    }
    function trimite(b, key, cod) {
        intern = true;
        try {
            ['keydown', 'keyup'].forEach(function (tip) {
                var e = new KeyboardEvent(tip, {key: key, code: key, bubbles: true, cancelable: true});
                Object.defineProperty(e, 'keyCode', {value: cod});
                Object.defineProperty(e, 'which', {value: cod});
                b.dispatchEvent(e);
            });
        } finally { intern = false; }
    }
    function confirma() {
        var a = alegere;
        ceas = null;
        alegere = null;
        if (!a || document.hidden || location.href !== a.adresa || bara() !== a.bara ||
                film() !== a.film || !a.bara.isConnected || a.film.currentTime !== a.timp) return;
        ciclu = null;
        // OK confirma pozitia prin aplicatie; nu modificam currentTime si nu apelam play().
        a.film.playbackRate = 1;
        trimite(a.bara, 'Enter', 13);
    }
    function programeaza(nou) {
        if (nou) pas = nou;
        clearTimeout(ceas);
        clearTimeout(verificare);
        // Pagina proceseaza mai intai sageata si muta focalizarea pe bara.
        verificare = setTimeout(function () {
            verificare = null;
            var b = bara(), v = film(), p = pas;
            pas = null;
            if (document.hidden || !b || !v) { anuleaza(); return; }
            if (p) {
                for (var i = 0; i < p.plus; i++) trimite(b, p.sens > 0 ? 'ArrowRight' : 'ArrowLeft', p.sens > 0 ? 39 : 37);
                ciclu = {bara: b, film: v, timp: v.currentTime, adresa: location.href,
                    sens: p.sens, treapta: p.treapta};
            } else if (!aceeasi(ciclu, b, v)) ciclu = null;
            alegere = b && v ? {bara: b, film: v, timp: v.currentTime, adresa: location.href} : null;
            if (alegere && window.__hdsYouTubeAutoReluare !== false) ceas = setTimeout(confirma, 1500);
        }, 0);
    }
    function directie(e) {
        if (e.key === 'ArrowRight' || e.key === 'MediaFastForward' || e.keyCode === 39 || e.keyCode === 228) return 1;
        if (e.key === 'ArrowLeft' || e.key === 'MediaRewind' || e.keyCode === 37 || e.keyCode === 227) return -1;
        return 0;
    }
    function opreste(e) { e.preventDefault(); e.stopImmediatePropagation(); }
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
                    alegere = {bara: b, film: v, timp: v.currentTime, adresa: location.href};
                    confirma();
                    return;
                }
                treapta++;
            }
        }
        programeaza({sens: sens, treapta: treapta, plus: [0, 0, 2, 5][treapta]});
    }, true);
    window.addEventListener('keyup', function (e) {
        if (intern || !directie(e)) return;
        apasat = 0;
        if (blocat) { blocat = 0; opreste(e); return; }
        programeaza();
    }, true);
    function iesire() { apasat = blocat = 0; anuleaza(); }
    window.addEventListener('blur', iesire);
    window.addEventListener('hashchange', iesire);
    window.addEventListener('pagehide', iesire);
    document.addEventListener('visibilitychange', iesire);
}());
