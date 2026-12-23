# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Choosing the reserve on the TRIS channel, same option as in the Channels page."""
from Components import HdsTrisRezerva as R
from Screens.ChoiceBox import ChoiceBox


def deschide(session):
    def ales(row):
        if not row:
            return
        if row[1] == 'dvb':
            R.inapoi()
        elif row[1] == 'guide':
            from Screens.EpgSelection import EPGSelection
            from enigma import eServiceReference
            session.open(EPGSelection, eServiceReference(R.DVB))
        else:
            R.seteaza(row[1] == 'da')
    session.openWithCallback(ales, ChoiceBox,
        title=_("TRIS: rezervă de internet"),
        list=[(_("Rezervă de internet: Da"), 'da'), (_("Rezervă de internet: Nu"), 'nu'),
              (_("Înapoi la DVB"), 'dvb'), (_("Ghidul canalului"), 'guide')],
        selection=0 if R.optiune().value else 1)
