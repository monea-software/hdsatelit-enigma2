# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Aceeasi piesa pentru toate grilele de aplicatii si extensii din web."""

STIL = """<style>
.hds-grila-fereastra{position:relative;padding-right:24px;min-width:0;}
.hds-grila-fereastra>.grila,.hds-grila-fereastra>.grila-dale{max-height:65vh;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:none;}
.hds-grila-fereastra>div::-webkit-scrollbar{display:none;}
.hds-grila-semn{display:block;text-align:center;color:var(--text);height:24px;line-height:24px;}
.hds-grila-bara{position:absolute;right:5px;top:24px;bottom:24px;width:5px;background:var(--bordura);border-radius:3px;}
.hds-grila-deget{position:absolute;left:0;width:100%;background:var(--albastru);border-radius:3px;}
.hds-grila-fereastra [hidden]{display:none!important;}
</style>"""

SCRIPT = r"""<script>
(function(){
  var grile = [], cerut = false;
  function programeaza(){
    if(cerut){ return; } cerut = true;
    requestAnimationFrame(function(){ cerut = false; descopera(); grile.forEach(actualizeaza); });
  }
  function semn(text){
    var s = document.createElement('span'); s.className = 'hds-grila-semn';
    s.textContent = text; s.setAttribute('aria-hidden', 'true'); return s;
  }
  function descopera(){
    grile = grile.filter(function(a){
      if(a.g.isConnected){ return true; }
      if(a.observer){ a.observer.disconnect(); } return false;
    });
    document.querySelectorAll('.grila,.grila-dale').forEach(function(g){
      if(g.dataset.hdsDerulare){ return; } g.dataset.hdsDerulare = '1';
      var f = document.createElement('div'); f.className = 'hds-grila-fereastra';
      var sus = semn('\u25b2'), jos = semn('\u25bc');
      var bara = document.createElement('div'), deget = document.createElement('div');
      bara.className = 'hds-grila-bara'; deget.className = 'hds-grila-deget';
      bara.setAttribute('aria-hidden', 'true'); bara.appendChild(deget);
      g.parentNode.insertBefore(f, g); f.appendChild(sus); f.appendChild(g); f.appendChild(jos); f.appendChild(bara);
      g.tabIndex = 0; g.setAttribute('role', 'region'); g.setAttribute('aria-label', document.title);
      g.addEventListener('scroll', programeaza, {passive:true});
      g.addEventListener('focusin', function(e){
        if(e.target !== g){ e.target.scrollIntoView({block:'nearest',inline:'nearest'}); }
      });
      var a = {g:g,f:f,sus:sus,jos:jos,bara:bara,deget:deget};
      if(window.ResizeObserver){ a.observer = new ResizeObserver(programeaza); a.observer.observe(g); }
      grile.push(a);
    });
  }
  function actualizeaza(a){
    var g = a.g, total = g.scrollHeight, vazut = g.clientHeight, sus = g.scrollTop;
    var multe = vazut > 0 && total > vazut + 1;
    // Pastram locul semnelor pe durata derularii, fara salturi de continut.
    a.sus.hidden = a.jos.hidden = a.bara.hidden = !multe;
    a.sus.style.visibility = sus > 1 ? 'visible' : 'hidden';
    a.jos.style.visibility = sus + vazut < total - 1 ? 'visible' : 'hidden';
    a.deget.style.top = (100 * sus / Math.max(1,total)) + '%';
    a.deget.style.height = (100 * vazut / Math.max(1,total)) + '%';
  }
  new MutationObserver(programeaza).observe(document.body,{childList:true,subtree:true});
  window.addEventListener('resize',programeaza);
  document.addEventListener('load',programeaza,true);
  programeaza();
})();
</script>"""


def adauga(pagina):
	if 'grila-dale' not in pagina and 'id="grila"' not in pagina:
		return pagina
	return pagina.replace('</head>', STIL + '</head>', 1).replace('</body>', SCRIPT + '</body>', 1)
