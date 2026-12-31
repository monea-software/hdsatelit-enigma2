# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
from Plugins.Plugin import PluginDescriptor
from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.ScrollLabel import ScrollLabel
from Components.Label import Label
from enigma import eTimer
from . import date as D


class Aircraft(Screen):
    skin = '''<screen position="center,center" size="1000,620" title="Nearby aircraft">
        <widget name="rows" position="20,20" size="960,470" font="Regular;26" />
        <widget name="source" position="20,495" size="960,70" font="Regular;20" />
        <widget name="refresh" position="20,575" size="960,35" font="Regular;24" foregroundColor="#40d080" />
    </screen>'''

    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle(_('Nearby aircraft'))
        self['rows'] = ScrollLabel('')
        self['source'] = Label('adsb.lol, ODbL 1.0 | ' + _('Web page: /avioane'))
        self['refresh'] = Label(_('Green: refresh (cached for five minutes)'))
        self['actions'] = ActionMap(['OkCancelActions', 'ColorActions', 'DirectionActions'],
                                   {'cancel': self.close, 'green': self.refresh,
                                    'up': self['rows'].pageUp, 'down': self['rows'].pageDown}, -1)
        self.closed = False
        self.timer = eTimer()
        self.timer.callback.append(self.show_state)
        self.onClose.append(self.cleanup)
        self.onLayoutFinish.append(self.show_state)

    def refresh(self):
        D.CLIENT.refresh(D.antenna())
        self.show_state()

    def show_state(self):
        if getattr(self, 'closed', True):
            return
        state = D.CLIENT.state()
        text = D.text(state)
        if state['age_s'] is not None:
            text = _('Data age: %s seconds') % state['age_s'] + '\n\n' + text
        self['rows'].setText(text or _('Press Green to load aircraft around the antenna location.'))
        if state['busy']:
            self.timer.start(1000, True)

    def cleanup(self):
        self.closed = True
        self.timer.stop()
        self.timer.callback.remove(self.show_state)


def main(session, **kwargs):
    session.open(Aircraft)


def Plugins(**kwargs):
    return [PluginDescriptor(name=_('Nearby aircraft'),
                             description=_('Public aircraft positions around the antenna location, from adsb.lol'),
                             where=PluginDescriptor.WHERE_PLUGINMENU, fnc=main)]
