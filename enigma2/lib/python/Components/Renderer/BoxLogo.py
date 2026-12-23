# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Logo requested by theme, with own margin and native framing without distortion."""
import os
from Components.Renderer.Renderer import Renderer
from Tools.Directories import resolveFilename, SCOPE_CURRENT_SKIN, SCOPE_SKIN
from Tools.LoadPixmap import LoadPixmap
from enigma import ePixmap

_NAMES = {'model':'boxlogo','brand':'brandlogo','distro':'distrologo'}


def getLogoPath(logoType, logoVersion):
    name = _NAMES.get(logoType)
    if name is None:
        return ''
    suffix = '_' + logoVersion if logoVersion in ('medium','large') else ''
    for variant in (suffix, '') if suffix else ('',):
        for extension in ('.svg','.png'):
            path = resolveFilename(SCOPE_CURRENT_SKIN,'logos/' + name + variant + extension)
            if os.path.isfile(path):
                return path
    return ''


def _alignment(value):
    return value if value in ('left','right','center') else 'center'


def detectAndFitPix(path, width, height, align):
    if not path or not os.path.isfile(path):
        return None
    try:
        width,height=max(0,int(width)),max(0,int(height))
    except (TypeError,ValueError,OverflowError):
        return None
    if path.lower().endswith('.svg'):
        from Tools.HdsSvg import loadSVG
        return loadSVG(path,width,height,cached=True,halign=_alignment(align))
    return LoadPixmap(path,cached=True)


def getDefaultLogo(logoType, width, height, halign):
    paths = [resolveFilename(SCOPE_CURRENT_SKIN,'skinlogo.svg'),
        resolveFilename(SCOPE_CURRENT_SKIN,'skinlogo_small.svg'),
        resolveFilename(SCOPE_SKIN,'skin_default/skinlogo.svg'),
        resolveFilename(SCOPE_SKIN,'skin_default/skinlogo.png')]
    for path in paths:
        pixmap = detectAndFitPix(path,width,height,halign)
        if pixmap is not None:
            return pixmap
    return None


def setLogo(px, logoType, width, height, halign='center', logoVersion=''):
    pixmap = detectAndFitPix(getLogoPath(logoType,logoVersion),width,height,halign)
    if pixmap is None:
        pixmap = getDefaultLogo(logoType,width,height,halign)
    # ePixmap flags are those of the kernel itself, different from those for MultiContent.
    scale = 2 | 64 | (32 if halign=='right' else 0 if halign=='left' else 16)
    px.setAlphatest(2)
    px.setScale(scale)
    px.setPixmap(pixmap)
    return pixmap


class BoxLogo(Renderer):
    GUI_WIDGET = ePixmap

    def __init__(self):
        Renderer.__init__(self)
        self.logoType = 'model'
        self.logoVersion = ''
        self.halign = 'center'
        self._logoKey = None

    def applySkin(self, desktop, parent):
        remaining=[]
        for name,value in self.skinAttributes or []:
            if name in ('logoType','logoVersion'):
                setattr(self,name,value)
            elif name=='halign':
                self.halign=_alignment(value)
            else:
                remaining.append((name,value))
        self.skinAttributes=remaining
        result=Renderer.applySkin(self,desktop,parent)
        self._logoKey=None
        self.changed((self.CHANGED_ALL,))
        return result

    def postWidgetCreate(self, instance):
        self.changed((self.CHANGED_ALL,))

    def changed(self, what):
        if self.instance is None:
            return
        if what and what[0]==self.CHANGED_CLEAR:
            self._logoKey=None
            self.instance.setPixmap(None)
            return
        size=self.instance.size()
        key=(self.logoType,self.logoVersion,self.halign,size.width(),size.height())
        if key!=self._logoKey and size.width()>0 and size.height()>0:
            if setLogo(self.instance,self.logoType,size.width(),size.height(),self.halign,self.logoVersion) is not None:
                self._logoKey=key
