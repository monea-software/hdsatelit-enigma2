# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
#
# HdsRezolutieTv: "Interface resolution" (Menu > Interface and appearance), Automatic, 1080p or 2K (2560x1440) for
# HD theme Satelit. Menu entry shown only when board supports 2K (SystemInfo HdsRezolutie2K, Components/HdsRezolutieTv.py).
# Three rows in a standard selection window (ChoiceBox, hence theme and its keys); OK selects, then the prompt
# "Restart interface now?": Yes restarts on the safe path (TryQuitMainloop 3), No keeps it for the next boot.
# Automatic (0.7.7, SK2) = 2K only on 4K TVs (output 2160p), otherwise 1080p; selected row shows what is currently
# in use. If 2K fails to start, interface reverts to 1080p and the user is notified why. In web: /theme-tv
# (tema_tv_web.py).

from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Components import HdsRezolutieTv as R


def _randuri():
	ales = R.aleasa()
	acum = R.peEcran()
	return [(R.eticheta(v, ales, acum, _), v) for v in R.valoriOferite()]


class HdsRezolutieTv(ChoiceBox):
	def __init__(self, session):
		ales = R.aleasa()
		# top row of the window has space for a single sentence (test on test receiver): what Automatic does, or the reason
		# for reverting to 1080p, when it is
		text = _("Dungi în 2K? Alege Automată sau interfața 1080p.") if R.notaScalare() else _(R.DESCRIERE[R.RAUTO])
		refuz = R.citesteRefuz()
		if refuz:
			text = R.textRefuz(refuz, _)
		ChoiceBox.__init__(self, session, title=text, list=_randuri(), selection=R.valoriOferite().index(ales) if ales in R.valoriOferite() else 0,
			windowTitle=_("Rezoluția interfeței"))

	def goEntry(self, entry):
		valoare = entry[1] if len(entry) > 1 else None
		schimbat, mesaj = R.alege(valoare)
		if not schimbat:
			self.close(None)
			return
		self.session.openWithCallback(self._reporneste, MessageBox,
			_(mesaj) + ("\n" + _(R.notaScalare()) if R.notaScalare() else "") + "\n" + _("Repornești interfața acum?"), MessageBox.TYPE_YESNO)

	def _reporneste(self, da):
		if da:
			from Screens.Standby import TryQuitMainloop
			self.session.open(TryQuitMainloop, 3)
		else:
			self.close(None)
