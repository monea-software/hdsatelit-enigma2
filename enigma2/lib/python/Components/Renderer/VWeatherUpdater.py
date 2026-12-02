# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Controllerul meteo al temelor, activ numai cat ecranul lui se vede."""
from Components.Renderer.Renderer import Renderer
from Components.GUIComponent import GUIComponent
from Components.Converter.VWeather import weather_data
from enigma import eLabel


class VWeatherUpdater(Renderer):
    GUI_WIDGET=eLabel

    def __init__(self):
        Renderer.__init__(self)
        self._closed=False

    def onShow(self):
        if self._closed:return
        Renderer.onShow(self)
        weather_data.acquire(self)

    def onHide(self):
        weather_data.release(self)
        Renderer.onHide(self)

    def hide(self):
        try:GUIComponent.hide(self)
        finally:weather_data.release(self)

    def show(self):
        GUIComponent.show(self)
        if not getattr(self,'_closed',True) and not self.suspended:weather_data.acquire(self)

    def changed(self,what):
        if self.instance is not None:self.instance.setText('')

    def preWidgetRemove(self,instance):
        weather_data.release(self)

    def destroy(self):
        weather_data.release(self);self._closed=True
