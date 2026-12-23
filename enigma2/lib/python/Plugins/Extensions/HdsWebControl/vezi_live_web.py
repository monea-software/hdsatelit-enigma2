# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# vezi_live_web.py: "Watch live" and M3U playlists in the channel list pages of the web interface (HdsWebControl):
# /channels (canale_web.py) and /search (cautare_web.py). Same code in both, injected into the page at serving
#   (inPagina): __LIVE_STIL__ window (dialog) and "Watch live" / "Guide" buttons of the
#   rows __LIVE_DIALOG__ "Watch live" window, direct child of the page (after </main>), over the header and frame
#   bars __LIVE_JS__ liveDeschide (common player /tv/player.js, HdsPlayer), liveInchide, liveButon, liveDescarca
#   __LIVE_TEXTE__ script texts (TL), translated into the interface language; __L_<key>__ HTML texts
#
# The player is the one from the panel and /tv: it first checks the channel (/api/tv-check) and, if it cannot be
# played in the browser now, shows the reason without starting anything; "Download playlist (M3U)" (of the channel) remains
# under the image. A channel that the transmission cannot take without a TV (receiver with motor or single
# satellite tuner, different frequency) switches the TV to it via the page function (mutaTv: /api/channels-start in
# /channels, /api/zap in /search), then the image follows the TV; the channel on the TV also follows the TV. Messages
# for encrypted channels and decoding errors are from the player. Playlist
# of a list (liveDescarca): references gathered by the page, POST /api/tv-m3u (tv_web.py, acces_extern.py), at most
# MAX_EXPORT channels; addresses have the playlist key, not the API token.
#
# The page provides: CFG (csrf, token), $(id), message(text, error) and the /tv page content policy (tv_web.CSP_TV) with
# <script src="/tv/player.js">. The file imports nothing from enigma2: on PC, texts remain in Romanian.

import html
import json

# at most how many channels receiver receives in a playlist (acces_extern.MAX_CANALE)
MAX_EXPORT = 2000


def N_(text):
	"""marks text for xgettext (po/Makefile.am --keyword=N_); translation is done at use, with _t"""
	return text


def _t(text):
	try:
		import builtins
		return builtins._(text)
	except (AttributeError, ImportError, NameError):
		return text


TEXTE = {
	"vezi_live": N_("Vezi live"),
	"asculta_live": N_("Ascultă live"),
	"asculta_live_canal": N_("Ascultă live postul %s"),
	"titlu_radio": N_("Ascultă live: %s"),
	"vezi_live_canal": N_("Vezi live canalul %s"),
	"titlu": N_("Vezi live: %s"),
	"inchide": N_("Închide"),
	"fara_player": N_("Playerul nu s-a încărcat de pe receptor. Reîncarcă pagina."),
	"exporta": N_("Exportă playlist (M3U)"),
	"se_strange": N_("Se strânge lista..."),
	"descarcat": N_("Playlistul s-a descărcat (%s). Deschide-l într-un player din casă."),
	"nu_s_a_facut": N_("Playlistul nu s-a putut face."),
	"fara_canale": N_("Lista nu are niciun canal."),
}


def texte():
	"""{key: text translated in interface language}"""
	return dict((k, _t(v)) for k, v in TEXTE.items())


def texteJs():
	"""Script texts, as safe JSON in <script>."""
	text = json.dumps(texte(), ensure_ascii=False)
	return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def inPagina(pagina):
	"""Common pieces and __L_<key>__ texts, translated in interface language. Called before human data
	(page configuration), so a browser name cannot be taken as text location."""
	pagina = (pagina.replace("__LIVE_STIL__", STIL).replace("__LIVE_DIALOG__", DIALOG).replace("__LIVE_JS__", JS)
		.replace("__LIVE_TEXTE__", texteJs()).replace("__LIVE_MAX__", str(int(MAX_EXPORT))))
	for k, v in texte().items():
		pagina = pagina.replace("__L_%s__" % k, html.escape(v, quote=True))
	return pagina


# over frame header (50), list bar (40), menu (55, 60) and bottom bar on phone (52): otherwise title and X stay
# under header and X cannot be pressed on phone
STIL = """
.dialog-live{position:fixed;inset:0;z-index:1000;background:rgba(5,8,16,.78);display:flex;align-items:flex-start;justify-content:center;overflow:auto;padding:24px 12px;}
.dialog-live.ascuns{display:none !important;}
.dialog-cutie{width:100%;max-width:980px;box-sizing:border-box;background:#10162a;border:1px solid rgba(55,78,161,.5);border-radius:12px;box-shadow:0 16px 40px -8px rgba(0,0,0,.75);padding:12px 14px 14px;}
.dialog-antet{display:flex;align-items:center;gap:12px;margin:0 0 10px;}
.dialog-antet h2{flex:1;font-size:1.05rem;margin:0;min-width:0;overflow-wrap:anywhere;}
.dialog-antet button{min-width:44px;min-height:44px;border-radius:8px;border:1px solid var(--bordura);background:#161f3b;color:var(--text);font:inherit;font-size:1.2rem;cursor:pointer;}
.ghid{display:flex;align-items:center;justify-content:center;min-width:64px;min-height:44px;padding:0 12px;border:1px solid var(--bordura);border-radius:10px;background:#242a33;color:var(--text);text-decoration:none;}
.ghid:focus-visible{outline:2px solid #7fb8ff;outline-offset:2px;}
button.ghid{font:inherit;cursor:pointer;white-space:nowrap;}
button.ghid.nu-merge{color:var(--text-slab);}
"""

DIALOG = """<div id="dialogLive" class="dialog-live ascuns" role="dialog" aria-modal="true" aria-labelledby="dialogTitlu">
  <div class="dialog-cutie">
    <div class="dialog-antet"><h2 id="dialogTitlu">__L_vezi_live__</h2><button type="button" id="dialogInchide" aria-label="__L_inchide__">&#10005;</button></div>
    <div id="dialogPlayer"></div>
  </div>
</div>"""

JS = """
var TL = __LIVE_TEXTE__, MAX_EXPORT = __LIVE_MAX__;
var LIVE = {player: null, buton: null, o: {}};
// fereastra "Vezi live" a canalului r ({ref, nume}); o.mutaTv(ref) -> Promise({result, message}): televizorul trece pe
// canal (pagina il porneste cum porneste orice canal din lista ei)
function liveDeschide(r, buton, o){
  LIVE.o = o || {};
  if(!window.HdsPlayer){ mesaj(TL.fara_player, true); return; }
  LIVE.buton = buton;
  $("dialogTitlu").textContent = (LIVE.o.radio ? TL.titlu_radio : TL.titlu).replace("%s", r.nume || "");
  $("dialogLive").classList.remove("ascuns");
  if(!LIVE.player){
    LIVE.player = HdsPlayer.creeaza($("dialogPlayer"), {csrf: CFG.csrf, jeton: CFG.jeton, m3u: true, textOprire: TL.inchide,
      // canalul de pe televizor (sau cel pe care a trecut televizorul) urmeaza televizorul; titlul spune canalul de acum
      urmeazaPeTv: true, mutaTv: function(ref){ return LIVE.o.mutaTv ? LIVE.o.mutaTv(ref) : Promise.resolve(null); },
      laCanal: function(nume){ $("dialogTitlu").textContent = (LIVE.o.radio ? TL.titlu_radio : TL.titlu).replace("%s", nume || ""); },
      laOprire: function(){ liveInchide(false); },
      laMotiv: function(motiv){
        // canalul nu se poate reda acum: butonul randului arata motivul, fara alta pornire
        if(LIVE.buton){ LIVE.buton.classList.add("nu-merge"); LIVE.buton.title = motiv || ""; }
      }});
  }
  LIVE.player.porneste(r.ref, r.nume || "");
  $("dialogInchide").focus();
}
function liveInchide(opreste){
  if(LIVE.player && opreste !== false){ LIVE.player.opreste(true); }
  $("dialogLive").classList.add("ascuns");
  if(LIVE.buton){ try { LIVE.buton.focus(); } catch(e) {} }
}
// butonul "Vezi live" al unui rand
function liveButon(r, o){
  var v = document.createElement("button");
  v.type = "button"; v.className = "ghid"; v.textContent = o && o.radio ? TL.asculta_live : TL.vezi_live;
  v.setAttribute("aria-label", (o && o.radio ? TL.asculta_live_canal : TL.vezi_live_canal).replace("%s", r.nume || ""));
  v.addEventListener("click", function(){ liveDeschide(r, v, o); });
  return v;
}
// playlistul unei liste: refs (referintele, cel mult MAX_EXPORT), grupul si numele fisierului; numar = cate canale, ca
// text al receptorului; nota = ce se spune in plus (lista taiata)
function liveDescarca(refs, grup, nume, numar, nota){
  if(!window.HdsPlayer){ return Promise.reject(new Error(TL.fara_player)); }
  if(!refs.length){ return Promise.reject(new Error(TL.fara_canale)); }
  var corp = new URLSearchParams();
  corp.set("canale", refs.slice(0, MAX_EXPORT).join(","));
  corp.set("grup", grup || "HD Satelit");
  corp.set("nume", nume || "canale");
  return HdsPlayer.descarcaPlaylist(corp, CFG.csrf).then(function(fisier){
    mesaj(TL.descarcat.replace("%s", [fisier, numar].filter(Boolean).join(", ")) + (nota ? " " + nota : ""));
    return fisier;
  });
}
$("dialogInchide").addEventListener("click", function(){ liveInchide(true); });
$("dialogLive").addEventListener("click", function(e){ if(e.target === $("dialogLive")){ liveInchide(true); } });
document.addEventListener("keydown", function(e){
  if(e.key === "Escape" && !$("dialogLive").classList.contains("ascuns") && !document.fullscreenElement){ liveInchide(true); }
});
"""
