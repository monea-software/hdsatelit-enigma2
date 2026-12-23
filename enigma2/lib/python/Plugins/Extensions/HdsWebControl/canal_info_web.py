# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# canal_info_web.py: Channel information in the web interface (HdsWebControl). Every screen on the receiver has a pair on
# the web.
#
# On TV: Menu > System Information > Channel Information (Screens/ServiceInfo.py), with four pages on the
# colored buttons: Red Service (name, provider, format, resolution, HDR, namespace, reference), Green PIDs (video,
# audio, PCR, PMT, teletext, TSID, ONID, SID, in hex and decimal), Yellow Multiplex (tuner, transmission type,
# satellite, frequency, symbol rate, polarization, modulation, FEC, and remaining parameters), Blue Tuner status
# (receiver tuners, sync, signal quality and level, error rate). Here: the same four pages, all at once, read-only,
# re-read every few seconds, from the same rows (Components/HdsInformatiiCanal.py, also used by the screen).
# Without a channel (or in standby, when the receiver plays nothing) the rows look like on the TV (N/A and
# empty rows); the page additionally says the receiver is in standby.
#
# Routes (common gateway of HdsJsonResource):
#   GET /api/channel-information the four pages: {"pages": [{"id", "rows": [[label, value]]}], ...}
#   GET /channel-information page
#
# THREAD: on thread enigma2, short (current service info and tuner status, like the screen). The file
# imports nothing from enigma2 on load: PC probes provide their navigation, service, and tuners.

PAGINI = ("serviciu", "pid", "multiplex", "tuner")


def _t(text):
	from .meniu_comun_web import _t as t
	return t(text)


def _M():
	from . import meniu_comun_web
	return meniu_comun_web


def _jurnal(text):
	print("[HdsWebControl] informatii canal: %s" % text)


def _h(H=None):
	if H is not None:
		return H
	from Components import HdsInformatiiCanal
	return HdsInformatiiCanal


class Mediu(object):
	"""What the page needs from enigma2, taken on request; PC probes provide their objects."""

	def __init__(self, nav=None, I=None, centru=None, convertor=None, nimmanager=None, ServiceReference=None,
			rec_info=None, nume_receptor=None, in_standby=None):
		self.nav, self.I, self.centru, self.convertor = nav, I, centru, convertor
		self.nimmanager, self.ServiceReference, self.rec_info = nimmanager, ServiceReference, rec_info
		self.nume_receptor, self.in_standby = nume_receptor, in_standby

	def completeaza(self):
		if self.nav is None:
			import NavigationInstance
			self.nav = NavigationInstance.instance
		if self.I is None:
			from enigma import iServiceInformation
			self.I = iServiceInformation
		if self.centru is None:
			from enigma import eServiceCenter
			self.centru = eServiceCenter.getInstance()
		if self.convertor is None:
			from Tools.Transponder import ConvertToHumanReadable
			self.convertor = ConvertToHumanReadable
		if self.nimmanager is None:
			from Components.NimManager import nimmanager
			self.nimmanager = nimmanager
		if self.ServiceReference is None:
			from ServiceReference import ServiceReference
			self.ServiceReference = ServiceReference
		return self

	def recInfo(self):
		if self.rec_info is not None:
			return self.rec_info
		# emulator link with the receiver (on receiver: is_pc_emu false), from the screen, where probes guard it
		from Screens.ServiceInfo import getReceiverConnectionInfo
		return getReceiverConnectionInfo()

	def numeReceptor(self):
		if self.nume_receptor is not None:
			return self.nume_receptor
		from Components.About import about
		return about.getReceiverName()

	def standby(self):
		if self.in_standby is not None:
			return bool(self.in_standby)
		try:
			from Screens.Standby import inStandby
			return inStandby is not None
		except Exception:
			return False


def casete_semnal(feinfo, C=None, diagnostic=None, H=None):
	"""DSG2 (14.11.2026): signal boxes above the pages, same as on TV (Channel info: quality, level, SNR, BER, tuner
	status), from the current channel's tuner status. Labels are the TV's (HdsCommon.tr, already translated
	into the receiver's language), so the page has no new texts. [] without tuner (played file, IPTV, standby,
	nothing playing): then the page shows no boxes."""
	H = _h(H)
	if diagnostic is None:
		diagnostic = H.diagnosticTuner(feinfo)
	st = diagnostic["status"]
	if not st:
		return []
	if C is None:
		from Components.Converter import HdsCommon as C

	def procent(cheie):
		brut = st.get(cheie)
		return max(0, min(100, brut * 100 // 65536)) if isinstance(brut, int) and brut >= 0 else None

	rez = []
	calitate, nivel = procent("tuner_signal_quality"), procent("tuner_signal_power")
	if calitate is not None:
		rez.append({"id": "calitate", "eticheta": C.tr("quality"), "valoare": "%d%%" % calitate, "procent": calitate})
	if nivel is not None:
		rez.append({"id": "nivel", "eticheta": C.tr("signal"), "valoare": "%d%%" % nivel, "procent": nivel})
	db = st.get("tuner_signal_quality_db")
	if isinstance(db, int) and db != 0x12345678:
		rez.append({"id": "snr", "eticheta": C.tr("snr"), "valoare": ("%.1f dB" % (db / 100.0)).replace(".", ",")})
	ber = st.get("tuner_bit_error_rate")
	if isinstance(ber, int) and ber >= 0:
		rez.append({"id": "ber", "eticheta": C.tr("ber"), "valoare": "%d" % ber})
	for caseta in rez:
		caseta["valoare"] = H.masuratoareTuner(diagnostic, caseta["valoare"])
		caseta["confirmat"] = diagnostic["confirmat"]
	rez.append({"id": "stare", "eticheta": C.tr("state"), "valoare": diagnostic["stare"],
		"confirmat": diagnostic["confirmat"]})
	return rez


# MI9 (0.7.6, NEW TODO BRT 15.11 11:41): bitrate measured by enigma2 on DVB channels (iServiceInformation sVideoBitrate
# / sAudioBitrate, kbit/s), theme pair (HdsInfo Bitrate). Only on the web page: it re-reads every 4 s, under the 5
# s after which the demux counter stops itself; the screen on the TV reads only once, and the first prompt
# only starts the counter (-1). Rows appear only when enigma2 has the keys and has measured something (> 0).
def randuriDebit(info, I, tip_text):
	cv, ca = getattr(I, "sVideoBitrate", None), getattr(I, "sAudioBitrate", None)
	if info is None or cv is None or ca is None:
		return []
	rez = []
	for eticheta, cheie in ((_t("Debit video"), cv), (_t("Debit sunet"), ca)):
		try:
			v = info.getInfo(cheie)
		except Exception:
			v = -1
		if isinstance(v, int) and v > 0:
			rez.append((eticheta, _t("%d kbit/s") % v, tip_text))
	return rez


# DCD6: who decodes the channel now (CI module in slot N or software module) and the coding system, the same public
# data as the optional ECM row of the TV bar. Memory only: the converter module must already be loaded (no import),
# and HdsCommon.decodor_memorie reads no file, no /proc and no route. Missing memory = no rows, as before.
def randuriDecodor(service, ref, tip_text, C=None):
	try:
		if C is None:
			import sys
			C = sys.modules.get("Components.Converter.HdsCommon")
		if C is None or service is None or not hasattr(C, "decodor_memorie"):
			return []

		class Sursa(object):
			pass
		sursa = Sursa()
		sursa.service, sursa.serviceref = service, ref
		d = C.decodor_memorie(C.Reader(sursa, None))
		nume, sistem = C.decodor_nume(d), d.get("system", "")
		caids = d.get("caids") or []
		return ([(_t("Decodează acum"), nume, tip_text)] if nume else []) + \
			([(_t("Sistem de codare"), sistem, tip_text)] if nume and sistem else []) + \
			([("CAID" if len(caids) == 1 else _t("CAID-uri posibile"),
				", ".join("%04X" % c for c in caids), tip_text)] if nume and caids else [])
	except Exception as eroare:
		_jurnal("decodorul: %r" % eroare)
		return []


def stare(mediu=None, H=None):
	"""GET /api/channel-information: the four pages of the screen, for the current channel."""
	H = _h(H)
	m = (mediu or Mediu()).completeaza()
	nav = m.nav
	service = nav.getCurrentService() if nav is not None else None
	info = service.info() if service is not None else None
	feinfo = service.frontendInfo() if service is not None else None
	ref = nav.getCurrentlyPlayingServiceReference() if nav is not None else None
	nume, refstr = H.numeSiReferinta(ref, m.ServiceReference)
	ref_text = ref.toString() if ref else ""
	rec_info = m.recInfo()
	diagnostic = H.diagnosticTuner(feinfo, ref, nav)
	flux = H.randuriFlux(service, ref)

	def serviciu():
		return (list(H.randuriServiciu(info, m.I, nume, refstr)) + flux + randuriDebit(info, m.I, H.TYPE_TEXT) +
			([] if m.standby() else randuriDecodor(service, ref, H.TYPE_TEXT)))

	def pid():
		return H.randuriPid(info, m.I)

	def multiplex():
		return H.randuriTransponder({} if flux else H.dateFrontend(feinfo, ref, info, m.centru, m.I), ref_text, rec_info, m.convertor)

	def tuner():
		if flux:
			return flux
		mod = "" if rec_info["is_pc_emu"] else _t("Direct pe receptorul %s") % m.numeReceptor()
		return H.randuriTuner(rec_info, feinfo, ref, m.centru, m.I, m.nimmanager, mod, diagnostic)

	pagini = []
	for id_pagina, functie in zip(PAGINI, (serviciu, pid, multiplex, tuner)):
		try:
			pagini.append({"id": id_pagina, "randuri": [list(r) for r in H.randuriText(functie())]})
		except Exception as eroare:
			# a page that cannot be read (on TV the screen would crash) does not hide the others
			_jurnal("%s: %r" % (id_pagina, eroare))
			pagini.append({"id": id_pagina, "randuri": [], "eroare": _t("Pagina aceasta nu s-a putut citi acum.")})
	in_standby = m.standby()
	try:
		semnal = [] if in_standby or flux else casete_semnal(feinfo, diagnostic=diagnostic, H=H)
	except Exception as eroare:
		_jurnal("casetele semnalului: %r" % eroare)
		semnal = []
	return {"result": True, "are_canal": bool(ref), "standby": in_standby, "pagini": pagini, "semnal": semnal}


def rute(baza, resource, mediu=None, H=None):
	"""({name: resource under /api}, {name: page resource}); `medium` and `H` are for PC probes."""

	class StareResource(baza):
		def render_GET(self, request):
			try:
				return self._raspunde(request, stare(mediu, H))
			except Exception as eroare:
				_jurnal(repr(eroare))
				return self._eroare(request, _t("Eroare pe receptor."), 500)

	class PaginaResource(resource.Resource):
		isLeaf = True

		def render_GET(self, request):
			return _M().pagina(request, pagina_text, False)

	return {b"channel-information": StareResource()}, {b"channel-information": PaginaResource()}


def pagina_text(stil, config_pagina):
	M = _M()
	return M.sablon(_traducePagina(PAGINA), stil, config_pagina, {"__DRUM_MENIU__": M.drumHtml("service_info_screen")})


PAGINA = """<!DOCTYPE html>
<html lang="ro">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Informații despre canal</title>
<style>__STIL_COMUN__
__STIL_PAGINI__
  .pagini{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr));gap:12px;}
  .pagini .card{margin:0;}
  .status-linie>span:first-child{flex:0 0 auto;max-width:55%;}
  .rand-plin{padding:8px 0;border-bottom:1px solid var(--bordura);font-size:.9rem;overflow-wrap:anywhere;}
  .rand-plin:last-child{border-bottom:0;}
  /* DSG2: casetele semnalului, ca pe televizor; titlurile paginilor cu patratelul casetelor */
  .casete{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,170px),1fr));gap:12px;margin:0 0 12px;}
  .caseta{background:var(--panou);border:1px solid var(--bordura);border-radius:10px;padding:10px 14px;}
  .caseta .e{color:var(--text-slab);font-size:.78rem;text-transform:uppercase;letter-spacing:.04em;}
  .caseta .v{font-size:1.6rem;font-weight:700;margin:2px 0 4px;overflow-wrap:anywhere;}
  .caseta#c_stare .v{font-size:1.05rem;}
  .caseta .bara{height:8px;border-radius:4px;background:#2a3350;overflow:hidden;}
  .caseta .bara i{display:block;height:100%;background:#5dde96;}
  .caseta#c_nivel .bara i{background:#9fb4ff;}
  .caseta.neconfirmat .bara i,.caseta.neconfirmat#c_nivel .bara i{background:#e2af55;}
  .caseta.neconfirmat .v{font-size:1.15rem;}
  .pagini h2{display:flex;align-items:center;gap:8px;}
  .pagini h2::before{content:"";flex:none;width:10px;height:10px;background:#9fb4ff;}
</style>
</head>
<body>
<main>
<h1>Informații despre canal</h1>
<p class="mesaj" id="incarcare">Se citesc informațiile...</p>
<div id="continut" class="ascuns">
  <p class="nota ascuns" id="standby">Receptorul e în standby: nu redă niciun canal, deci rândurile arată ca pe televizor fără canal.</p>
  <div class="casete ascuns" id="semnal"></div>
  <div class="pagini">
    <section class="card"><h2>Serviciu</h2><div id="p_serviciu"></div></section>
    <section class="card"><h2>PID-uri</h2><div id="p_pid"></div></section>
    <section class="card"><h2>Multiplex</h2><div id="p_multiplex"></div></section>
    <section class="card"><h2>Stare tuner</h2><div id="p_tuner"></div></section>
  </div>
  <p class="nota">Numai citire. Pagina se citește din nou la câteva secunde. Pe televizor, aceleași rânduri sunt pe tastele colorate (Roșu, Verde, Galben, Albastru), în __DRUM_MENIU__.</p>
</div>
<p class="mesaj" id="mesaj"></p>
<div id="confirmare" class="card ascuns"></div>
</main>
<script>
__SCRIPT_COMUN__
function arataSemnal(lista){
  var c = $("semnal"); c.textContent = "";
  (lista || []).forEach(function(s){
    var d = document.createElement("div"); d.className = "caseta"; d.id = "c_" + s.id;
    d.classList.toggle("neconfirmat", s.confirmat === false);
    var e = document.createElement("div"); e.className = "e"; e.textContent = s.eticheta; d.appendChild(e);
    var v = document.createElement("div"); v.className = "v"; v.textContent = s.valoare; d.appendChild(v);
    if(typeof s.procent === "number"){ var b = document.createElement("div"); b.className = "bara"; var i = document.createElement("i"); i.style.width = Math.max(0, Math.min(100, s.procent)) + "%"; b.appendChild(i); d.appendChild(b); }
    c.appendChild(d);
  });
  c.classList.toggle("ascuns", !(lista || []).length);
}
function arataPagina(p){
  var c = $("p_" + p.id); if(!c){ return; }
  c.textContent = "";
  if(p.eroare){ var e = document.createElement("p"); e.className = "nota eroare"; e.textContent = p.eroare; c.appendChild(e); return; }
  (p.randuri || []).forEach(function(r){
    if(!r[0] && !r[1]){ return; }
    if(!r[0]){ var d = document.createElement("div"); d.className = "rand-plin"; d.textContent = r[1]; c.appendChild(d); return; }
    var l = document.createElement("div"); l.className = "status-linie";
    var a = document.createElement("span"); a.textContent = r[0].replace(/:$/, "");
    var b = document.createElement("span"); b.textContent = r[1];
    l.appendChild(a); l.appendChild(b); c.appendChild(l);
  });
}
function citeste(){
  if(document.hidden){ return; }
  cerere("/api/channel-information").then(function(d){
    if(!d.result){ $("incarcare").textContent = d.message || "Receptorul nu a putut citi informațiile."; return; }
    $("incarcare").classList.add("ascuns"); $("continut").classList.remove("ascuns");
    $("standby").classList.toggle("ascuns", !d.standby);
    arataSemnal(d.semnal);
    (d.pagini || []).forEach(arataPagina);
    mesaj("");
  }).catch(function(){
    if(!$("continut").classList.contains("ascuns")){ nimicNuRaspunde(); return; }
    $("incarcare").textContent = "Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea.";
  });
}
citeste();
setInterval(citeste, 4000);
document.addEventListener("visibilitychange", citeste);
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- page translation
# Template texts above, translated on request into the receiver's language (traducere_pagini.py). A new or
# changed text in the template is written here too (web page text test requests it).
def N_(text):
	"""Marker for xgettext (po/Makefile.am, --keyword=N_), no effect: texts are translated upon use."""
	return text


TEXTE_PAGINA = {
	"html": (
		N_("Informații despre canal"),
		N_("Se citesc informațiile..."),
		N_("Receptorul e în standby: nu redă niciun canal, deci rândurile arată ca pe televizor fără canal."),
		N_("Serviciu"),
		N_("PID-uri"),
		N_("Multiplex"),
		N_("Stare tuner"),
		N_("Numai citire. Pagina se citește din nou la câteva secunde. Pe televizor, aceleași rânduri sunt "
			"pe tastele colorate (Roșu, Verde, Galben, Albastru), în __DRUM_MENIU__."),
	),
	"js": (
		N_("Receptorul nu a putut citi informațiile."),
		N_("Receptorul nu răspunde. Verifică dacă e pornit și în aceeași rețea."),
	),
}


def _traducePagina(sablon, fel="pagina"):
	"""Template in the receiver's language; without HdsWebControl package (PC tests), the template as is."""
	try:
		from .traducere_pagini import traduce
	except ImportError:
		return sablon
	return traduce(sablon, TEXTE_PAGINA, fel)
# ---------------------------------------------------------------- end of page translation
