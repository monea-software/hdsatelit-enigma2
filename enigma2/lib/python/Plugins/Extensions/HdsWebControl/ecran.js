/* Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * ecran.js: the page /ecran (ecran_web.py): the screen of the receiver, whole, on any television or computer of the house, with the
 * remote control of that television. Three things put together:
 * - THE PICTURE: the common player (player.js), following the channel of the receiver. Its bar, its texts and its own reading of the
 *   layer are switched off here, on the instance; nothing changes in player.js for the other pages;
 * - THE LAYER (menus, bars, subtitles): GET /api/ecran-strat (osd_flux.py), pushed by the receiver, only what changed. A change that
 *   follows a key is drawn at once; one that nobody asked for (a subtitle, a banner) waits as much as the picture is behind, so
 *   that they come together;
 * - THE KEYS: arrows, OK, digits, colours, P+ and P-, Back: to /api/remotecontrol. Browsers that move a pointer of their own with
 *   the arrows (TCL, probably Samsung) give only a click: it goes to the row under it (mouse-ecran.js, /api/mouse).
 *
 * WHAT A TELEVISION DOES NOT SEND (Menu, Guide, Info, often Back) is on a band of large buttons. It comes by itself when a click
 * finds nothing under it, when OK is held, or when a mouse goes to the lower edge, and leaves after BANDA_MS.
 * SOUND: where the browser refuses it before the first key (Chrome), the picture starts without it and the first key or click
 * brings it. FULL SCREEN: asked at the first OK only where the browser keeps a bar of its own on the screen; TCL fills the
 * screen already, and in full screen it takes P+ and P- for itself (measured, 24.12.2026).
 * NEVER A MUTE BLACK SCREEN: every text of the player is shown here in one line, under the layer, and what has a "try again" button
 * there is tried again by itself.
 *
 * Old televisions: written without arrow functions, let or const.
 */
(function(){
  "use strict";
  var TEXTE = {
    ok: "Apasă OK pe telecomandă",
    ok_pc: "Apasă o tastă sau dă clic",
    taste: "Săgeți, OK, cifre, P+ și P-. Ține OK apăsat pentru Meniu, Ghid și Înapoi.",
    taste_pc: "Săgeți, Enter, Esc = Înapoi, M = Meniu, E = Ghid, I = Info, PageUp și PageDown = canal, F1-F4 = culori; sau mouse-ul.",
    taste_app: "Săgeți, OK, Înapoi, Meniu, cifre, P+ și P-, ca pe telecomanda receptorului. Ține apăsat Înapoi ca să ieși din aplicație.",
    fara_imagine: "Ce arată acum receptorul nu se poate vedea aici; meniurile merg.",
    cursor: "Pune cursorul pe un rând și apasă OK. Pentru Meniu și Înapoi apasă OK pe un loc gol.",
    fara_sunet: "Fără sunet până la prima tastă",
    standby: "Receptorul e în standby. Apasă OK ca să-l pornești.",
    reincerc: "Receptorul nu răspunde, reîncerc...",
    fara_strat: "Meniul acestui receptor nu se poate arăta aici; tastele merg.",
    meniu: "Meniu", lista: "Listă", ghid: "Ghid", info: "Info", inapoi: "Înapoi", canal_sus: "P+", canal_jos: "P-",
    volum: "Volum %s"
  };
  var TRADUSE = /*__TEXTE__*/null;
  function tx(c){ return (TRADUSE && TRADUSE[c]) || TEXTE[c] || c; }

  var OK = 352, IESIRE = 174, MENIU = 139, INFO = 358, GHID = 365, LISTA = 364, SUS = 103, JOS = 108, STANGA = 105, DREAPTA = 106;
  // by name (what the browsers write in event.key), then by number (LG, Samsung, HbbTV)
  var NUME = {ArrowUp: SUS, ArrowDown: JOS, ArrowLeft: STANGA, ArrowRight: DREAPTA, Up: SUS, Down: JOS, Left: STANGA, Right: DREAPTA,
    Enter: OK, Select: OK, Accept: OK, Escape: IESIRE, Backspace: IESIRE, GoBack: IESIRE, BrowserBack: IESIRE, Back: IESIRE, XF86Back: IESIRE, Exit: IESIRE,
    ChannelUp: 402, ChannelDown: 403, XF86RaiseChannel: 402, XF86LowerChannel: 403,
    ColorF0Red: 398, ColorF1Green: 399, ColorF2Yellow: 400, ColorF3Blue: 401, F1: 398, F2: 399, F3: 400, F4: 401,
    ContextMenu: MENIU, Info: INFO, Guide: GHID, Teletext: 388, Subtitle: 370,
    MediaPlay: 207, MediaPause: 119, MediaPlayPause: 164, MediaStop: 128, MediaFastForward: 208, MediaRewind: 168, MediaRecord: 167,
    MediaTrackNext: 407, MediaTrackPrevious: 412};
  var NUMERE = {461: IESIRE, 10009: IESIRE, 10182: IESIRE, 27: IESIRE, 8: IESIRE, 13: OK, 37: STANGA, 38: SUS, 39: DREAPTA, 40: JOS, 33: 402, 34: 403, 427: 402, 428: 403,
    403: 398, 404: 399, 405: 400, 406: 401, 457: INFO, 458: GHID, 10133: MENIU, 18: MENIU, 93: MENIU, 459: 388, 10200: 388,
    415: 207, 19: 119, 10252: 164, 413: 128, 417: 208, 412: 168, 416: 167};
  var LITERE = {m: MENIU, i: INFO, e: GHID, t: 388, " ": 119, l: LISTA};
  var REPETA_MS = 120;          // a key held down: at most one request in so many ms, and one on the way
  var TINUT_MS = 450;           // OK held = the band
  var FORMA = 2;                // osd_flux.py: another one = the receiver was updated while this page was open
  var BANDA_MS = 6000;
  var DUPA_TASTA_S = 3;         // a change of the layer so soon after a key is its answer: shown at once
  var TACUT_MS = 14000;         // the receiver sends something at least every 5 s

  var ua = navigator.userAgent || "";
  var televizor = /Tizen|Web0S|webOS|SMART-TV|Smart ?TV|SmartTV|GoogleTV|Android ?TV|BRAVIA|AFT[A-Z]|HbbTV|NetCast|VIDAA|TitanOS|; wv\)/i.test(ua);
  if(!televizor && /Android/i.test(ua) && !(navigator.maxTouchPoints > 0)){ televizor = true; }     // a box with Chrome

  var aplicatie = /HDSatelitEcran/.test(ua);        // our own Android application: every key arrives (hdsTasta)

  var CFG = window.HDS_ECRAN || {};
  var gazda = document.getElementById("ecran"), nota = document.getElementById("nota"), sfat = document.getElementById("sfat"), banda = document.getElementById("banda");
  // for the tests: ms from a key to its pixels, and the last keys as the browser gave them
  var masuri = {taste: [], strat: 0, primite: [], desen: []};
  function noteaza(e){ masuri.primite.push([Math.round(performance.now()), e.type, e.key || "", e.keyCode || 0, e.repeat ? 1 : 0]); if(masuri.primite.length > 60){ masuri.primite.shift(); } }

  // THE JOURNAL OF THE START: what came and when, until the first picture and a little after; the last ones stay in this television, so
  // that a start without a picture can be read later (/ecran?proba=1, on the screen)
  var jurnal = [], jurnalInchis = false, CHEIE_J = "hdsEcranPorniri";
  function scrieJ(){
    try {
      var l = JSON.parse(localStorage.getItem(CHEIE_J) || "[]");
      if(l.length && l[0].la === jurnal.la){ l.shift(); }
      l.unshift({la: jurnal.la, ok: jurnalInchis, j: jurnal.slice(0, 60)});
      localStorage.setItem(CHEIE_J, JSON.stringify(l.slice(0, 4)));
    } catch(e) {}
  }
  function j(ce){
    if(jurnalInchis || jurnal.length >= 60){ return; }
    jurnal.push(Math.round(performance.now()) + " " + ce);
    clearTimeout(jurnal.ceas);
    jurnal.ceas = setTimeout(scrieJ, 700);
  }
  jurnal.la = Date.now();
  var fetchul = window.fetch;
  window.fetch = function(cale){
    var c = String(cale && cale.url || cale), scurt = c.replace(/^https?:\/\/[^\/]+/, "").split("?")[0];
    if(jurnalInchis || !/^\/api\/(tv-(start|stop|stream|check)|ecran-)/.test(scurt)){ return fetchul.apply(this, arguments); }
    j(scurt);
    return fetchul.apply(this, arguments).then(function(r){ j(scurt + " = " + r.status); return r; }, function(e){ j(scurt + " ! " + e); throw e; });
  };

  function antete(){
    var a = {};
    if(CFG.csrf){ a["X-HDS-CSRF"] = CFG.csrf; }
    return a;
  }
  // mouse-ecran.js asks through this name; a click that found nothing calls the band
  window.cerere = function(cale, metoda){
    return fetch(cale, {method: metoda || "GET", cache: "no-store", credentials: "same-origin", headers: antete()}).then(function(r){
      if(r.status === 401){ location.replace("/"); throw new Error("401"); }
      return r.json();
    }).then(function(d){
      if(/^\/api\/mouse\?fel=(clic|dublu)/.test(cale) && d){
        // nothing under it: what else can be pressed; otherwise the band leaves the lower part of the screen to the receiver
        if(!d.facut || d.facut === "nimic"){ arataBanda(); } else if(bandaVazuta++){ ascundeBanda(); }
      }
      return d;
    });
  };

  // ------------------------------------------------------------ the picture
  var p = HdsPlayer.creeaza(gazda, {csrf: CFG.csrf}), v = p.e.video;
  var fereastraImaginii = p._fereastra.bind(p);
  p._fereastra = p._strat = p._stratAcum = p._arataBara = function(){};
  p._stratPornit = function(){ return true; };
  p.e.radacina.classList.add("hp-plin-css", "ec-player");
  p._dinNou = function(){ p.porneste("", "", true); };
  // IN OUR ANDROID APPLICATION the picture is not played by the page: the application shows the receiver's own stream (port 8001) under it, with
  // the decoder of the television, any sound included; the page draws the menus over it and says which channel and where. AGREED WITH
  // THE APPLICATION, not to be changed: hdsVideo.play(reference), .stop(), .window(x, y, width, height in percentages), .behind() = how
  // much the picture is behind (ms), .names() = the application's own buttons, as JSON, put at the end of the band, .press(which) = one of
  // them was chosen (0 = the first); with them the application also says by itself how one gets out. And hdsVideoStare(0 = nothing yet,
  // 1 = plays, 2 = does not come, 3 = cannot be shown here). It also looks at canvas.ec-strat, to know whether a menu is open
  var nativ = window.hdsVideo || null, serviciu = "", ceasNativ = null;
  if(nativ){
    document.documentElement.classList.add("ec-nativ");
    fereastraImaginii = function(f){ var s = f || {x: 0, y: 0, l: 100, h: 100}; nativ.window(s.x, s.y, s.l, s.h); };
    p.porneste = function(){ if(serviciu){ nativ.play(serviciu); } };
    p.opreste = function(){ nativ.stop(); };
    p._intarziere = function(){ return nativ.behind(); };
    window.hdsVideoStare = function(ce){
      clearTimeout(ceasNativ);
      if(ce === 1){ scrieNota(""); }
      else { ceasNativ = setTimeout(function(){ scrieNota(ce === 0 ? HdsPlayer.tx("se_porneste") : ce === 2 ? HdsPlayer.tx("se_porneste") : tx("fara_imagine")); }, 1500); }
    };
  }
  // the receiver does not count this page among the transmissions: it shows what is already on
  var cererea = p._cerere;
  p._cerere = function(cale){
    if(cale.indexOf("/api/tv-start?") === 0){ arguments[0] = cale + "&ecran=1"; }
    return cererea.apply(p, arguments);
  };
  v.volume = 1;

  var ceasNota = null, incercari = 0, ceasReia = null, faraSunet = false;
  function scrieNota(text){
    clearTimeout(ceasNota);
    if(!text && faraSunet){ text = tx("fara_sunet"); }
    nota.textContent = text || "";
    nota.className = text ? "ec-arata" : "";
  }
  // a text of the player: shown a little later (a channel change must not blink), and its button pressed by itself
  p.mesaj = function(text, buton, apasa){
    clearTimeout(ceasReia); ceasReia = null; clearTimeout(ceasNota);
    if(!text){ scrieNota(""); return; }
    if(text === HdsPlayer.tx("apasa_reda") || text === HdsPlayer.tx("fara_sunet")){ pornesteMut(apasa); return; }
    if(!buton){ ceasNota = setTimeout(function(){ scrieNota(text); }, 1500); return; }
    scrieNota(text);
    if(apasa){
      var peste = [3000, 6000, 12000, 20000, 30000][Math.min(incercari++, 4)];
      ceasReia = setTimeout(function(){ ceasReia = null; apasa(); }, peste);
    }
  };
  p.mesajHevc = function(motiv){ scrieNota(motiv || HdsPlayer.tx("hevc")); };
  p._semn = function(titlu, sub){
    clearTimeout(ceasNota);
    p._semnul = !!titlu;
    if(!titlu){ if(!ceasReia){ scrieNota(""); } return; }
    ceasNota = setTimeout(function(){ scrieNota(titlu + (sub ? " " + sub : "")); }, 1500);
  };
  p._semnVizibil = function(){ return !!p._semnul; };
  v.addEventListener("playing", function(){ incercari = 0; });
  function pornesteMut(apasa){
    // no sound before a key: the picture without it, now
    faraSunet = true;
    if(p.felJucator === "wasm"){ if(apasa){ asteaptaTasta.push(apasa); } }
    else {
      v.muted = true;
      var r = v.play();
      if(r && r.catch){ r.catch(function(){ if(apasa){ asteaptaTasta.push(apasa); } }); }
    }
    scrieNota("");
  }
  var asteaptaTasta = [];
  function omulEAici(){
    var a = asteaptaTasta; asteaptaTasta = [];
    a.forEach(function(f){ try { f(); } catch(e) {} });
    if(faraSunet){
      faraSunet = false;
      v.muted = false; v.volume = Math.max(v.volume, 0.1);
      if(p.jucator && p.felJucator === "wasm"){ p.jucator.muted = false; }
      scrieNota("");
    }
  }

// Mirror: the current service comes with the OSD, including on 0.8.2.
  // Never send its private path to a web API, the console or the log.
    function fluxDirect(ref){
    var a = String(ref || "").split(":"), url, s;
    if(!/^(1|4097|5001|5002|8193)$/.test(a[0]) || a[1] !== "0" || a[2] === "2" || !a[10]){ return ""; }
    s = a[10].replace(/%3a/ig, ":");
    if(s.length > 4096 || !/^https?:\/\//i.test(s) || /[\\\s|\x00-\x1f\x7f#]|%0[ad]|%7c/i.test(s)){ return ""; }
    try { url = new URL(s); } catch(ignore){ return ""; }
    if(!url.hostname || url.username || url.password || !/^[a-z0-9.-]+\.[a-z]{2,}$/i.test(url.hostname) ||
      /(^|\.)(local|localdomain|localhost|home|invalid|lan|internal|onion|arpa)\.?$/i.test(url.hostname)){ return ""; }
    if(!/\.(m3u8|mp4)(?:$|\/)/i.test(url.pathname)){ return ""; }
    return url.href;
  }
  function videoDirect(player, video, getState, say, notice, muted, failed){
    var job = null, resumeReceiver = false;
    function stop(){
      var old = job; resumeReceiver = false;
      if(!old){ return; }
      job = null;
      clearTimeout(old.timeout);
      video.removeEventListener("playing", old.ready);
      video.removeEventListener("error", old.error);
      video.removeEventListener("ended", old.error);
      video.pause(); video.removeAttribute("src"); video.load();
      player.felJucator = "";
    }
    function start(ref){
      var src = fluxDirect(ref), old = job;
      if(old && old.ref === ref){ return true; }
      stop();
      if(!src){ return false; }
      player.opreste(true);
      var mine = job = {ref:ref};
      player.mesaj("");
      function valid(){ return job === mine; }
      function error(){
        if(!valid()){ return; }
        stop(); resumeReceiver = true; failed();
      }
      function ready(){
        if(valid()){ clearTimeout(mine.timeout); say(""); }
      }
      mine.ready = ready; mine.error = error;
      mine.timeout = setTimeout(error, 16000);
      notice();
      getState().then(function(s){
        if(!valid()){ return; }
        if(!s || !s.result || !s.permis || s.in_standby){ error(); return; }
        player.felJucator = "direct";
        video.addEventListener("playing", ready);
        video.addEventListener("error", error);
        video.addEventListener("ended", error);
        video.playbackRate = 1;
        video.src = src;
        var play = video.play();
        if(play && play.catch){ play.catch(function(e){
          if(!valid()){ return; }
          if(e && e.name === "NotAllowedError"){ muted(); }
          else { error(); }
        }); }
      }).catch(error);
      return true;
    }
    return {start:start, stop:stop, active:function(){return !!job || resumeReceiver;}};
  }
  var direct = null;
  if(!nativ && /Tizen|Web0S|webOS|SMART-TV/i.test(ua)){
    direct = videoDirect(p, v, function(){ return window.cerere("/api/tv-state"); },
      scrieNota, function(){ p.mesaj(HdsPlayer.tx("se_porneste")); },
      function(){ pornesteMut(function(){ v.play().catch(function(){}); }); },
      function(){ p.mesaj(tx("fara_imagine"), true, function(){ if(!doarme && direct){ direct.start(serviciu); } }); });
  }

  // THE RESERVE: the picture starts with about half a second in hand, so that a channel comes quickly, and any later piece of the
  // stream stops it for a moment (0.3 s once in 75 s on a TCL, 1.5 s another time). It is played 3% slower until REZERVA_S are in
  // hand, and 3% faster when the picture fell behind; nobody hears it, and nothing is jumped over
  var REZERVA_S = 1.3, oprit = 0, opriri = 0, opririMs = 0;
  setInterval(function(){
    if(p.felJucator !== "mse" || v.paused || v.seeking || v.readyState < 3 || !v.buffered.length){ return; }
    var d = v.buffered.end(v.buffered.length - 1) - v.currentTime, r = v.playbackRate;
    if(r < 1){ if(d >= REZERVA_S){ r = 1; } } else if(r > 1){ if(d <= REZERVA_S + 0.2){ r = 1; } }
    else if(d < REZERVA_S - 0.3){ r = 0.97; } else if(d > REZERVA_S + 0.9){ r = 1.03; }
    if(r !== v.playbackRate){ v.playbackRate = r; }
  }, 500);
  v.addEventListener("waiting", function(){ if(v.currentTime > 1 && !oprit){ oprit = performance.now(); opriri++; } });
  v.addEventListener("playing", function(){ if(oprit){ opririMs += performance.now() - oprit; oprit = 0; } });

  // Android puts a large grey "play" sign in the place of a picture that has not come yet: black until then
  function vazut(da){ v.style.visibility = da ? "visible" : "hidden"; }
  vazut(false);
  v.addEventListener("playing", function(){ vazut(true); });
  v.addEventListener("emptied", function(){ vazut(false); });
  // the receiver sends the picture, but nothing of it has reached the television's player (seen twice on a TCL, 24.12.2026, cause not
  // known): the player is made again, at once, not after the long guard of player.js
  var faraDate = 0, refaceri = 0;
  setInterval(function(){
    var a = p.ultimaStare && p.ultimaStare.a_mea;
    if(!p.pornit || p.felJucator !== "mse" || !p.jucator || v.readyState > 0 || !(a && a.video_pachete > 0 && a.pmt_citit) || p._seDecripteaza){ faraDate = 0; return; }
    if(++faraDate >= 5){ faraDate = 0; refaceri++; j("nothing in the player after 5 s, made again; ns" + v.networkState + (v.error ? " " + v.error.code : "")); p._jucator(); }
  }, 1000);

  ["loadstart", "loadedmetadata", "loadeddata", "canplay", "playing", "waiting", "stalled", "error", "emptied", "pause", "abort"].forEach(function(n){
    v.addEventListener(n, function(){ j("video " + n + " rs" + v.readyState + (n === "error" && v.error ? " " + v.error.code : "")); });
  });
  var jucatorul = p._jucator;
  p._jucator = function(){ j("player" + (document.hidden ? " (page hidden)" : "")); return jucatorul.apply(p, arguments); };
  // what the library that repacks the stream says, without the lines that come with every piece of it
  if(window.mpegts && mpegts.LoggingControl){
    mpegts.LoggingControl.addLogListener(function(tip, text){ j(String(text).slice(0, 110)); });
  }
  if(v.requestVideoFrameCallback){ v.requestVideoFrameCallback(function(){ j("first picture"); setTimeout(function(){ jurnalInchis = true; scrieJ(); }, 3000); }); }

  // ------------------------------------------------------------ the layer
  // drawn by the graphics chip where it can be (WebGL): it takes the pixels as the receiver has them, B, G, R, A; turned one by one in the
  // program, a whole menu took a television 85-120 ms (TCL, 24.12.2026). Without WebGL, that way
  function pictor(c){
    var gl = null;
    try { gl = c.getContext("webgl", {alpha: true, antialias: false, depth: false, stencil: false}); } catch(e) {}
    if(!gl){ return null; }
    function bucata(fel, text){ var x = gl.createShader(fel); gl.shaderSource(x, text); gl.compileShader(x); gl.attachShader(prog, x); }
    var prog = gl.createProgram();
    bucata(gl.VERTEX_SHADER, "attribute vec2 a;varying vec2 p;void main(){p=vec2(a.x,1.0-a.y);gl_Position=vec4(a*2.0-1.0,0.0,1.0);}");
    bucata(gl.FRAGMENT_SHADER, "precision mediump float;varying highp vec2 p;uniform sampler2D t;void main(){vec4 c=texture2D(t,p).bgra;gl_FragColor=vec4(c.rgb*c.a,c.a);}");
    gl.linkProgram(prog);
    if(!gl.getProgramParameter(prog, gl.LINK_STATUS)){ return null; }
    gl.useProgram(prog);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
    var a = gl.getAttribLocation(prog, "a");
    gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]].forEach(function(x){ gl.texParameteri(gl.TEXTURE_2D, x[0], x[1]); });
    // the chip was taken away (the television was asleep, another program needed it): from the beginning
    c.addEventListener("webglcontextlost", function(){ setTimeout(function(){ location.reload(); }, 1000); });
    return {
      gol: function(){ gl.viewport(0, 0, c.width, c.height); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, c.width, c.height, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); },
      pune: function(o){ gl.texSubImage2D(gl.TEXTURE_2D, 0, o.x, o.y, o.w, o.h, gl.RGBA, gl.UNSIGNED_BYTE, o.d); },
      arata: function(){ gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4); }
    };
  }
  var strat = document.createElement("canvas"), cu = pictor(strat), cx = cu ? null : strat.getContext("2d");
  if(!cx && !cu){ strat = document.createElement("canvas"); cx = strat.getContext("2d"); }
  strat.className = "ec-strat"; strat.width = 1920; strat.height = 1080;
  if(cu){ cu.gol(); }
  p.e.cadru.appendChild(strat);
  // A CHANGE IS SHOWN WHOLE: its pieces wait in `schimb` until the receiver says it is complete, then all of them, the size and the window of
  // the picture go on the screen in one step of the program, so in one frame. The old screen stays until then; nothing that has come is
  // ever dropped or put later over something newer: the receiver only sends what differs from what it has already sent.
  var coada = [], ceasCoada = null, deLaTasta = 99, tastaLa = 0, tastaAsteapta = 0, altaForma = false, schimb = null, ceasSchimb = null;
  function fa(o){
    var t0 = performance.now();
    if(o.marime){
      if(strat.width !== o.marime[0] || strat.height !== o.marime[1]){ strat.width = o.marime[0]; strat.height = o.marime[1]; } else if(cx){ cx.clearRect(0, 0, strat.width, strat.height); }
      if(cu){ cu.gol(); }
    }
    for(var i = 0; i < o.img.length; i++){ if(cu){ cu.pune(o.img[i]); } else { cx.putImageData(o.img[i].d, o.img[i].x, o.img[i].y); } }
    if(cu && (o.marime || o.img.length)){ cu.arata(); }
    if(o.fer !== undefined){ fereastraImaginii(o.fer ? {x: o.fer[0], y: o.fer[1], l: o.fer[2], h: o.fer[3]} : null); }
    // of the change: its first piece came, its end, how long it was unpacked and drawn (ms), the pieces, the last key
    masuri.desen.push([o.la, t0, o.dez, performance.now() - t0, o.img.length, tastaLa].map(Math.round));
    if(masuri.desen.length > 200){ masuri.desen.shift(); }
    if(o.img.length && tastaAsteapta && o.la >= tastaAsteapta){ masuri.taste.push(Math.round(performance.now() - tastaAsteapta)); tastaAsteapta = 0; if(masuri.taste.length > 500){ masuri.taste.shift(); } }
  }
  function strange(){
    if(!schimb){
      schimb = {img: [], la: performance.now(), dez: 0};
      // the end mark has not come (the connection is held up): better in pieces than nothing
      clearTimeout(ceasSchimb); ceasSchimb = setTimeout(gataSchimb, 1000);
    }
    return schimb;
  }
  function gataSchimb(){
    clearTimeout(ceasSchimb);
    var o = schimb; schimb = null;
    if(o){ pune(o); }
  }
  function goleste(){
    clearTimeout(ceasCoada); ceasCoada = null;
    var c = coada; coada = [];
    c.forEach(fa);
  }
  function pas(){
    ceasCoada = null;
    var acum = performance.now();
    while(coada.length && coada[0].cand <= acum){ fa(coada.shift()); }
    if(coada.length){ ceasCoada = setTimeout(pas, Math.max(1, coada[0].cand - acum)); }
  }
  function pune(o){
    var peste = deLaTasta < DUPA_TASTA_S || o.marime ? 0 : p._intarziere();
    if(peste < 60){ if(coada.length){ goleste(); } fa(o); return; }
    o.cand = Math.max(coada.length ? coada[coada.length - 1].cand : 0, performance.now() + peste);
    coada.push(o);
    if(coada.length > 40){ goleste(); return; }     // a screen that moves all the time: no use in holding it
    if(!ceasCoada){ ceasCoada = setTimeout(pas, peste); }
  }
  // the rows of a rectangle, with the repeated ones put back
  function randuri(b, loc, w, h, toate){
    if(toate){ return b.slice(loc, loc + w * h * 4); }
    var r = w * 4, d = new Uint8Array(r * h), k = loc + ((h + 3) & ~3), i = 0, y;
    for(y = 0; y < h; y++, i += r){
      if(b[loc + y]){ d.copyWithin(i, i - r, i); } else { d.set(b.subarray(k, k + r), i); k += r; }
    }
    return d;
  }
  // and without WebGL, B, G, R, A of the receiver -> R, G, B, A of the page
  function imagine(b, loc, w, h, lung, toate){
    var cap = toate ? 0 : (h + 3) & ~3, s = new Uint32Array(b.buffer, b.byteOffset + loc + cap, (lung - cap) >> 2), d = new Uint32Array(w * h), i = 0, k = 0, y, x, f;
    for(y = 0; y < h; y++){
      if(cap && b[loc + y]){ d.copyWithin(i, i - w, i); i += w; continue; }       // the same row as the one above
      for(f = i + w; i < f; i++, k++){ x = s[k]; d[i] = (x & 0xff00ff00) | ((x & 0xff) << 16) | ((x >>> 16) & 0xff); }
    }
    return new ImageData(new Uint8ClampedArray(d.buffer), w, h);
  }
  function json(d){
    if(d.t !== undefined){ deLaTasta = d.t; }
    if(d.l && d.f !== FORMA){ altaForma = true; setTimeout(function(){ location.reload(); }, 3000); return; }
    if(d.l){ schimb = null; strange().marime = [d.l, d.h]; legat = true; anulatNota(); }       // the whole layer follows
    if(d.r !== undefined && d.r !== serviciu){
      serviciu = d.r;
      if(nativ && doarme === false){ if(serviciu){ nativ.play(serviciu); } else { nativ.stop(); } }
      if(direct && doarme === false && !d.s){
        var eraDirect = direct.active();
        clearTimeout(ceasReia);
        if(!direct.start(serviciu) && eraDirect){ p.porneste("", "", true); }
      }
    }
    if(d.s !== undefined){ laStandby(!!d.s); }
    if(d.v !== undefined){ strange().fer = d.v; }
    if(d.gata){ gataSchimb(); }
    if(d.fara){ scrieNota(tx("fara_strat")); setTimeout(function(){ scrieNota(""); }, 8000); }
  }
  // the picture starts when the receiver is known to be awake: a page that opens wakes it, and the channel comes a moment later
  var doarme = null, ceasDoarme = null;
  function laStandby(da){
    if(da === doarme){ return; }
    doarme = da;
    clearTimeout(ceasDoarme);
    if(da){
      if(direct){ direct.stop(); }
      asteptate = [];
      p.opreste(true);
      ceasDoarme = setTimeout(function(){ scrieNota(tx("standby")); }, 4000);
    } else {
      scrieNota("");
      if(!direct || !direct.start(serviciu)){ p.porneste("", "", true); }
    }
  }
  setTimeout(function(){ if(doarme === null){ laStandby(false); } }, 4000);        // no word about it: start anyway
  var buf = new Uint8Array(2 * 1024 * 1024), inceput = 0, sfarsit = 0;
  function primeste(b){
    if(sfarsit + b.length > buf.length){
      buf.copyWithin(0, inceput, sfarsit); sfarsit -= inceput; inceput = 0;
      if(sfarsit + b.length > buf.length){
        var mare = new Uint8Array(Math.max(buf.length * 2, sfarsit + b.length)); mare.set(buf.subarray(0, sfarsit)); buf = mare;
      }
    }
    buf.set(b, sfarsit); sfarsit += b.length;
    while(sfarsit - inceput >= 16){
      var dv = new DataView(buf.buffer, inceput, 16), n = dv.getUint32(12, true);
      if(sfarsit - inceput < 16 + n){ break; }
      var tip = dv.getUint8(0);
      if(altaForma){
        // nothing of it can be read
      } else if(tip === 1){
        var s0 = strange(), d0 = performance.now();
        var w = dv.getUint16(8, true), h = dv.getUint16(10, true), toate = dv.getUint8(1) === 1;
        s0.img.push({d: cu ? randuri(buf, inceput + 16, w, h, toate) : imagine(buf, inceput + 16, w, h, n, toate), x: dv.getUint16(4, true), y: dv.getUint16(6, true), w: w, h: h});
        s0.dez += performance.now() - d0;
        masuri.strat++;
      } else if(tip === 2){
        try { json(JSON.parse(new TextDecoder().decode(buf.subarray(inceput + 16, inceput + 16 + n)))); } catch(e) {}
      }
      inceput += 16 + n;
    }
    if(inceput === sfarsit){ inceput = sfarsit = 0; }
  }
  var legat = false, reluari = 0, ceasLegatura = null, ceasRau = null;
  function anulatNota(){
    clearTimeout(ceasRau); ceasRau = null;
    if(nota.textContent === tx("reincerc")){ scrieNota(""); }
  }
  var noua = "?nou=1";
  function leaga(){
    var renunta = window.AbortController ? new AbortController() : null, paza = null, gata = false;
    inceput = sfarsit = 0; gataSchimb();
    function reia(){
      if(gata){ return; }
      gata = true; legat = false; clearTimeout(paza);
      if(renunta){ try { renunta.abort(); } catch(e) {} }
      if(!ceasRau){ ceasRau = setTimeout(function(){ if(!legat){ scrieNota(tx("reincerc")); } }, 3000); }
      ceasLegatura = setTimeout(leaga, Math.min(5000, 500 * Math.pow(2, reluari++)));
    }
    function viu(){ clearTimeout(paza); paza = setTimeout(reia, TACUT_MS); }
    viu();
    fetch("/api/ecran-strat" + noua, {cache: "no-store", credentials: "same-origin", headers: antete(), signal: renunta ? renunta.signal : undefined}).then(function(r){
      if(r.status === 401){ location.replace("/"); return; }
      if(!r.ok || !r.body){ throw new Error("/api/ecran-strat: " + r.status); }
      var cit = r.body.getReader();
      noua = "";              // tied again later: whoever put the receiver in standby meanwhile meant it
      function urm(){
        return cit.read().then(function(x){
          if(x.done){ reia(); return; }
          viu(); reluari = 0;
          primeste(x.value);
          return urm();
        });
      }
      return urm();
    }).catch(function(e){ if(!gata){ try { console.warn("[ecran] " + e); } catch(x) {} } reia(); });
  }

  // ------------------------------------------------------------ the keys
  // A second press in the same direction need not wait for an HTTP round trip.
  // Never let OK, Back or a reversed direction overtake a pending move.
  var inDrum = 0, directie = 0, asteptate = [], ultima = 0;
  function trimite(cod){
    if(doarme){
      if(cod === OK){ window.cerere("/api/ecran-trezeste", "POST").catch(function(){}); }
      return;
    }
    var sageata = cod === SUS || cod === JOS || cod === DREAPTA || cod === STANGA;
    if(asteptate.length || (inDrum && (!sageata || directie !== cod || inDrum >= 2))){
      if(asteptate.length < 8){ asteptate.push([cod,performance.now()]); }
      return;
    }
    directie = cod;
    inDrum++;
    masuri.primite.push([Math.round(performance.now()), "trimis", cod]);
    tastaAsteapta = tastaLa = performance.now(); deLaTasta = 0;
    var trimisa = tastaLa;
    window.cerere("/api/remotecontrol?command=" + cod, "POST").catch(function(){ asteptate = []; }).then(function(){
      inDrum--;
      if(!inDrum && asteptate.length){
        var a = asteptate.shift(), rest = asteptate; asteptate = [];
        if(!doarme && !document.hidden && performance.now() - a[1] < 330 && performance.now() - trimisa < 600){
          trimite(a[0]); asteptate = rest;
        }
      }
    });
  }

  function codul(e){
    var k = e.key || "";
    if(NUME[k]){ return NUME[k]; }
    if(/^[0-9]$/.test(k)){ return k === "0" ? 11 : +k + 1; }
    if(e.keyCode >= 48 && e.keyCode <= 57 && !k){ return e.keyCode === 48 ? 11 : e.keyCode - 47; }
    if(k.length === 1 && LITERE[k.toLowerCase()]){ return LITERE[k.toLowerCase()]; }
    return NUMERE[e.keyCode] || 0;
  }
  var mod = "", okLa = null, okTinut = false;
  function alegeModul(m){
    if(mod === m){ return; }
    mod = m;
    document.documentElement.setAttribute("data-mod", m);
    if(!aplicatie){ arataSfat(tx(m === "cursor" ? "cursor" : (televizor ? "taste" : "taste_pc")), 7000); }
  }
  function plin(){
    // only where the browser keeps something of its own on the screen
    var d = document.documentElement, cere = d.requestFullscreen || d.webkitRequestFullscreen;
    if(!televizor || !cere || document.fullscreenElement || document.webkitFullscreenElement){ return; }
    if(Math.abs(screen.height - window.innerHeight) < 4 && Math.abs(screen.width - window.innerWidth) < 4){ return; }
    try { var r = cere.call(d); if(r && r.catch){ r.catch(function(){}); } } catch(e) {}
  }
  function volumul(d){
    var m = p.felJucator === "wasm" && p.jucator ? p.jucator : v;
    m.volume = Math.max(0, Math.min(1, Math.round((m.volume + d) * 10) / 10)); v.volume = m.volume; m.muted = false;
    scrieNota(tx("volum").replace("%s", Math.round(m.volume * 100) + "%"));
    ceasNota = setTimeout(function(){ scrieNota(""); }, 1500);
  }
  // a key of the remote control, from the browser (below) or from our Android application, which receives all of them (hdsTasta)
  function apasat(cod, repetat){
    omulEAici();
    // digits, colours and P+/P- come as keys on every television; only the arrows and OK tell that it gives them to the page
    if(cod === OK || (cod >= SUS && cod <= JOS)){ alegeModul("taste"); }
    if(bandaVizibila() && tastaInBanda(cod, repetat)){ return; }
    if(cod === OK && televizor){
      // pressed = nothing yet; let go = OK; held = the band
      if(okLa === null){
        okTinut = false;
        okLa = setTimeout(function(){ okTinut = true; arataBanda(true); }, TINUT_MS);
      }
      plin();
      return;
    }
    if(repetat && (performance.now() - ultima < REPETA_MS || inDrum || (tastaAsteapta && performance.now() - tastaAsteapta < 360))){ return; }
    ultima = performance.now();
    trimite(cod);
  }
  function lasat(cod){
    if(cod !== OK || okLa === null){ return false; }
    clearTimeout(okLa); okLa = null;
    var tinut = okTinut;
    okTinut = false;                               // the next OK is a new press: it chooses in the band
    if(!tinut){ trimite(OK); }
    return true;
  }
  window.addEventListener("keydown", function(e){
    noteaza(e);
    if((e.ctrlKey || e.altKey || e.metaKey) && !(e.getModifierState && e.getModifierState("AltGraph"))){ return; }
    var cod = codul(e);
    if(e.key === "+" || e.key === "-"){ volumul(e.key === "+" ? 0.1 : -0.1); e.preventDefault(); e.stopImmediatePropagation(); return; }
    if(!cod){ return; }
    e.preventDefault(); e.stopImmediatePropagation();
    apasat(cod, e.repeat);
  }, true);
  window.addEventListener("keyup", function(e){
    noteaza(e);
    if(lasat(codul(e))){ e.preventDefault(); e.stopImmediatePropagation(); }
  }, true);
  // cod: of the receiver (Linux); faza: 1 pressed, 2 held, 0 let go
  window.hdsTasta = function(cod, faza){
    masuri.primite.push([Math.round(performance.now()), "aplicatia", cod, faza]);
    if(faza){ apasat(cod, faza === 2); } else { lasat(cod); }
  };
  // Back of Android browsers and of LG comes as a step back in the history
  function intrare(){ try { history.pushState({hdsEcran: 1}, ""); } catch(e) {} }
  intrare();
  window.addEventListener("popstate", function(){
    intrare();
    omulEAici();
    if(bandaVizibila()){ ascundeBanda(); return; }
    trimite(IESIRE);
  });

  // ------------------------------------------------------------ the band
  var BUTOANE = [["meniu", MENIU], ["lista", LISTA], ["ghid", GHID], ["info", INFO], ["", STANGA, "◀"], ["", SUS, "▲"], ["", JOS, "▼"], ["", DREAPTA, "▶"],
    ["", OK, "OK"], ["inapoi", IESIRE], ["canal_jos", 403], ["canal_sus", 402]];
  // those of the application are under zero: -1 the first, -2 the second
  var alei = nativ && nativ.names ? JSON.parse(nativ.names()) : [];
  alei.forEach(function(nume, i){ BUTOANE.push(["", -1 - i, nume]); });
  function face(cod){ if(cod < 0){ ascundeBanda(); nativ.press(-1 - cod); } else { trimite(cod); } }
  var ceasBanda = null, ales = 0, bandaVazuta = 0;
  BUTOANE.forEach(function(b){
    var x = document.createElement("button");
    x.type = "button"; x.textContent = b[0] ? tx(b[0]) : b[2]; x.tabIndex = -1;
    x.addEventListener("click", function(e){ e.stopPropagation(); omulEAici(); tineBanda(); face(b[1]); });
    banda.appendChild(x);
  });
  function bandaVizibila(){ return banda.className !== ""; }
  function tineBanda(){ clearTimeout(ceasBanda); ceasBanda = setTimeout(ascundeBanda, BANDA_MS); }
  function ascundeBanda(){ clearTimeout(ceasBanda); banda.className = ""; }
  function marcheaza(){
    for(var i = 0; i < banda.children.length; i++){ banda.children[i].className = mod === "taste" && i === ales ? "ales" : ""; }
  }
  function arataBanda(cuTaste){
    if(cuTaste && !bandaVizibila()){ ales = 0; }
    banda.className = "ec-arata";
    marcheaza(); tineBanda();
  }
  function tastaInBanda(cod, repetat){
    if(cod === IESIRE){ ascundeBanda(); return true; }
    if(cod === STANGA || cod === DREAPTA){
      ales = (ales + (cod === DREAPTA ? 1 : BUTOANE.length - 1)) % BUTOANE.length;
      marcheaza(); tineBanda(); return true;
    }
    if(cod === OK){
      if(okTinut){ return true; }                 // still the press that opened it
      var b = BUTOANE[ales][1];
      if(repetat && b !== SUS && b !== JOS && b !== STANGA && b !== DREAPTA){ return true; }        // held: only an arrow goes on
      if(repetat && inDrum){ return true; }
      face(b);
      // what these open is moved with the arrows: they go to it, not to the band any more
      if(b < 0 || b === MENIU || b === LISTA || b === GHID || b === INFO){ ascundeBanda(); } else { tineBanda(); }
      return true;
    }
    ascundeBanda();
    return false;
  }
  document.addEventListener("click", function(e){
    omulEAici();
    if(doarme){ trimite(OK); return; }
    if(!mod || (mod === "taste" && !e.detail)){ if(televizor){ alegeModul("cursor"); arataBanda(); } else { alegeModul("taste"); } }
  }, true);
  document.addEventListener("mousemove", function(e){
    if(!televizor && e.clientY > window.innerHeight * 0.97){ arataBanda(); }
  }, {passive: true});

  var ceasSfat = null;
  function arataSfat(text, cat){
    clearTimeout(ceasSfat);
    sfat.textContent = text; sfat.className = text ? "ec-arata" : "";
    if(cat){ ceasSfat = setTimeout(function(){ sfat.className = ""; }, cat); }
  }

  // /ecran?proba=1: what this television manages, written on the screen (for the tests and for the assistance)
  if(/[?&]proba=1/.test(location.search)){
    var proba = document.createElement("div");
    proba.style.cssText = "position:fixed;left:1vw;top:1vh;z-index:2147483300;background:rgba(0,0,0,.75);color:#ff0;font:2vh monospace;padding:.5vh 1vw;white-space:pre-wrap;pointer-events:none";
    document.body.appendChild(proba);
    var dinainte = "";
    try {
      // the starts that went wrong, whole; the good ones, only when their picture came
      JSON.parse(localStorage.getItem(CHEIE_J) || "[]").forEach(function(x){
        var prima = x.j.filter(function(z){ return / first picture$/.test(z); })[0];
        dinainte += "\n" + new Date(x.la).toTimeString().slice(0, 8) + (prima && x.j.join().indexOf("made again") < 0 ? " picture at " + parseInt(prima, 10) + " ms" : " NO PICTURE:\n   " + x.j.join("\n   "));
      });
    } catch(e) {}
    setInterval(function(){
      var q = v.getVideoPlaybackQuality ? v.getVideoPlaybackQuality() : {}, t = masuri.taste.slice().sort(function(a, b){ return a - b; });
      var b = v.buffered, d = b.length ? b.end(b.length - 1) - v.currentTime : 0;
      proba.textContent = p.felJucator + " " + v.videoWidth + "x" + v.videoHeight + " cadre " + (q.totalVideoFrames || 0) + " pierdute " + (q.droppedVideoFrames || 0) +
        (p.felJucator === "wasm" && p.jucator && p.jucator.rezumat ? (function(z){ return " s " + z.timp_s + " decodate " + z.cadre_decodate + " aruncate " + z.aruncate + "+" + z.aruncate_coada + " ms/cadru " + z.video_ms_pe_cadru + " sunet lipsa " + z.audio_goluri; })(p.jucator.rezumat()) : "") +
        "\nopriri " + opriri + " (" + Math.round(opririMs) + " ms) rezerva " + d.toFixed(2) + " s viteza " + v.playbackRate + " timp " + Math.round(v.currentTime) +
        " | " + (document.hidden ? "ascuns " : "") + "rs" + v.readyState + " ns" + v.networkState + (refaceri ? " refacut de " + refaceri : "") + (v.paused ? " pauza" : "") + (v.muted ? " mut" : "") + (v.error ? " " + v.error.code : "") +
        "\ntasta-meniu ms: mijloc " + (t.length ? t[t.length >> 1] : "-") + " max " + (t.length ? t[t.length - 1] : "-") + " din " + t.length + " " + masuri.taste.slice(-8).join(" ") +
        "\n" + masuri.primite.slice(-6).map(function(x){ return x.slice(1).join(":"); }).join(" ") +
        "\n" + mod + " " + innerWidth + "x" + innerHeight + "@" + devicePixelRatio + " " + ua.slice(0, 110) + dinainte;
    }, 1000);
  }

  // ------------------------------------------------------------ start
  window.live = {pornit: true, player: p};
  if(window.HDS_MOUSE_PLAYER){ window.HDS_MOUSE_PLAYER(p); }
  window.HDS_ECRAN_STARE = {player: p, masuri: masuri, trimite: trimite, coada: function(){ return coada.length; }};
  // until the first key, but not over a whole film
  if(alei.length){ /* the application says it */ } else if(aplicatie){ arataSfat(tx("taste_app"), 9000); } else { arataSfat(tx(televizor ? "ok" : "ok_pc"), 25000); }
  window.addEventListener("pagehide", function(){ asteptate = []; if(direct){ direct.stop(); } });
  leaga();
})();
