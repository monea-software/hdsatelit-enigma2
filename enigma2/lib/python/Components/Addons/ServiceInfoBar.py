# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Bara de capabilitati ale serviciului, alimentata de datele native si cititorul propriu."""
import re
from types import SimpleNamespace
from urllib.parse import unquote
from Components.Addons.GUIAddon import GUIAddon, OR_HORIZONTAL, OR_VERTICAL, OR_GRID
from Components.Addons.ColorButtonsSequence import ColorButtonsSequence
from Components.GUIComponent import GUIComponent
from Components.Converter import HdsCommon as C
from Components.Converter.HdsAccesTema import _BATAI
from Components.MultiContent import MultiContentEntryText, MultiContentEntryPixmapAlphaBlend
from enigma import eListbox, eSize, gFont, iServiceInformation, iPlayableService, BT_SCALE, RT_BLEND, RT_HALIGN_CENTER, RT_VALIGN_CENTER


def StdAudioDesc(desc):
    return C.audio_codec(desc)






def _streamRelay(ref):
    value = ref.toString() if callable(getattr(ref, 'toString', None)) else str(ref or '')
    return bool(C.ref_releu_dvb(value))


def getVideoHeight(info):
    if info is None:
        return 0
    try:
        value = info.getInfo(iServiceInformation.sVideoHeight)
        return max(0, int(value))
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return 0


class ServiceInfoBar(GUIAddon):
    CHANGED_POLL = 4

    def __init__(self):
        GUIAddon.__init__(self)
        self.elements = []
        self.permanentIcons = []
        self.pixmaps = {}
        self.pixmapsDisabled = {}
        self.spacing = 10
        self.alignment = 'left'
        self.orientation = OR_HORIZONTAL
        self.font = gFont('Regular', 20)
        self.foreColor = 0xffffff
        self.textBackColor = None
        self.separatorLineColor = 0xc0c0c0
        self.separatorLineThickness = 0
        self.autoresizeMode = 'auto'
        self.currentCrypto = self.tuner_string = ''
        self.records_running = 0
        self.nav = self.streamServer = None
        self.currentServiceSource = self.frontendInfoSource = None
        self.instanceInfoBarSubserviceSelection = None
        self.isCryptedDetected = False
        self._facts = {}
        self._maximumSize = None
        self._ended = False
        self.sequence = []

    def connectRelatedElement(self, relatedElementName, container):
        GUIAddon.connectRelatedElement(self, relatedElementName, container)
        session = self.source if hasattr(self.source, 'nav') else getattr(container, 'session', None)
        self.nav = getattr(session, 'nav', None) or getattr(self.source, 'navcore', None)
        self._bind(getattr(self.nav, 'event', None), self._navEvent)
        self._bind(getattr(self.nav, 'record_event', None), self.gotRecordEvent)
        try:
            from enigma import eStreamServer
            self.streamServer = eStreamServer.getInstance()
        except (ImportError, AttributeError, RuntimeError):
            self.streamServer = None
        C.ecm_inregistreaza(self)

    def _navEvent(self, event):
        if event == iPlayableService.evEnd:
            self._ended = True
        elif event in (iPlayableService.evStart, iPlayableService.evUpdatedInfo, iPlayableService.evTunedIn):
            self._ended = False
        self.scheduleAddonUpdate()






    def onContainerShown(self):
        if not self._dead and self._active and self.visible:
            _BATAI.adauga(self)
            self.updateAddon()

    def _hidden(self):
        GUIAddon._hidden(self)
        _BATAI.scoate(self)

    def hide(self):
        try:
            GUIComponent.hide(self)
        finally:
            _BATAI.scoate(self)

    def show(self):
        GUIComponent.show(self)
        if not getattr(self, '_dead', True) and self._active and self.instance is not None:
            self.onContainerShown()

    def preWidgetRemove(self, instance):
        _BATAI.scoate(self)
        GUIAddon.preWidgetRemove(self, instance)

    def onHide(self):
        self._hidden()

    def onShow(self):
        self._shown()

    def changed(self, what):
        self.scheduleAddonUpdate()

    def scheduleAddonUpdate(self):
        if not getattr(self, '_dead', True) and self._active and self.visible and self.instance is not None:
            self.updateAddon()

    def checkCrypto_update(self):
        self.scheduleAddonUpdate()

    def _ecm_reimprospateaza(self):
        self.currentCrypto = ''
        self.scheduleAddonUpdate()

    def gotRecordEvent(self, service=None, event=None):
        self.scheduleAddonUpdate()

    def remove_doubles(self, values):
        unique = []
        for value in values:
            if value not in unique:
                unique.append(value)
        return unique

    def _call(self, owner, name, default=None):
        method = getattr(owner, name, None)
        if not callable(method):
            return default
        try:
            return method()
        except (AttributeError, RuntimeError, TypeError):
            return default

    def _readFacts(self):
        service = self._call(self.nav, 'getCurrentService', getattr(self.source, 'service', None))
        ref = self._call(self.nav, 'getCurrentServiceReferenceOriginal') or self._call(self.nav, 'getCurrentlyPlayingServiceReference')
        if self._ended:
            service = None
        self.currentServiceSource = SimpleNamespace(service=service, serviceref=ref)
        reader = C.Reader(self.currentServiceSource, (1,))
        self.records_running = len(self._call(self.nav, 'getRecordings', []) or [])
        self._facts = {'record': 'record' if self.records_running else None}
        self.currentCrypto = self.tuner_string = ''
        self.isCryptedDetected = False
        self.frontendInfoSource = SimpleNamespace(slot_number=None, frontend_type=None)
        if service is None or reader.info() is None:
            return
        info = reader.info()
        height = getVideoHeight(info)
        if height > 0:
            self._facts['videoRes'] = 'IS_4K' if height >= 2160 else 'IS_HD' if height > 576 else 'IS_SD'
        self._facts['txt'] = 'txt' if 0 < reader.geti('sTXTPID') < 0x1fff else None
        audio_count, codec, _ = reader.audio()
        self._facts['audiotrack'] = 'audiotrack' if audio_count > 1 else None
        self._facts['dolby'] = 'dolby' if codec.upper() in ('AC3','AC3+','AC-3','E-AC3','E-AC-3','AC4','AC-4','AAC+','HE-AAC','DTS','DTS-HD','IPCM','LPCM','PCM','WMA PRO') else None
        self._facts['subtitletrack'] = 'subtitletrack' if reader.subtitles() > 0 else None
        self._facts['hbbtv'] = 'hbbtv' if C.hbbtv_semnalat(reader) else None
        subservices = self._call(service, 'subServices')
        active_subservices = self._call(self.instanceInfoBarSubserviceSelection, 'hasActiveSubservicesForCurrentService', False)
        self._facts['subservices'] = 'subservices' if active_subservices or self._call(subservices, 'getNumberOfSubservices', 0) else None
        self._facts['stream'] = 'stream' if self._call(self.streamServer, 'getConnectedClients', []) else None
        known_access = reader.acces_acum()
        self.isCryptedDetected = known_access == 'criptat'
        if known_access is not None:
            suffix = '' if self.isCryptedDetected else '_off'
            self._facts['crypt'] = 'crypt' + suffix
            self._facts['currentCrypto'] = 'currentCrypto' + suffix
            if self.isCryptedDetected:
                caids = reader.caids()
                active = C._ecm_caid(reader, C.ecm_info()) if reader.kind() in C.CAM_KINDS else -1
                selected = [active] if active in caids else caids
                self.currentCrypto = ' / '.join(self.remove_doubles([C.caid_name(caid) or '%04X' % caid for caid in selected]))
            else:
                self.currentCrypto = 'FTA'
        self._facts['gamma'] = {1:'IS_HDR', 2:'IS_HDR10', 3:'IS_HLG'}.get(reader.geti('sGamma'))
        frontend = self._call(service, 'frontendInfo')
        data = self._call(frontend, 'getFrontendData', {}) or {}
        slot = data.get('tuner_number')
        mask = data.get('tuner_mask', 0)
        if isinstance(mask, int) and mask > 0:
            self.tuner_string = ' '.join(chr(65 + index) for index in range(26) if mask & (1 << index))
        elif isinstance(slot, int) and 0 <= slot < 26:
            self.tuner_string = chr(65 + slot)
        self.frontendInfoSource = SimpleNamespace(slot_number=slot, frontend_type=data.get('tuner_type'))
        self._facts['tuners'] = 'tuners' if self.tuner_string else None
        match = re.search(r'(?:[?&;|# ])catchupdays=(\d+)(?:$|[&;|# ])', unquote(reader.sref()), re.I)
        self._facts['catchup'] = 'catchup' if match and int(match.group(1)) > 0 else None
        self._facts['servicetype'] = {'s':'sat','c':'cable','t':'terestrial','ip':'iptv'}.get(reader.kind())






    def detectVisible(self, key):
        if not self._facts:
            self._readFacts()
        return self._facts.get(key)

    def updateAddon(self):
        self._readFacts()
        self.sequence = []
        for key in self.elements:
            token = self.detectVisible(key)
            if token:
                self.sequence.append(token)
            elif key in self.permanentIcons:
                self.sequence.append(key + '!')
        self._setContent(self.buildEntry(self.sequence))

    def getDesktopWith(self):
        return ColorButtonsSequence.getDesktopWith(self)

    def _calcTextWidth(self, text, font=None, size=None):
        return ColorButtonsSequence._calcTextWidth(self, text, font, size)

    def buildEntry(self, sequence):
        self.l.setFont(0, self.font)
        width, height = self._maximumSize or self._dimensions()
        vertical = self.orientation == OR_VERTICAL
        models = []
        labels = {'IS_SD':'SD','IS_HD':'HD','IS_4K':'4K','IS_HDR':'HDR','IS_HDR10':'HDR10','IS_HLG':'HLG'}
        for token in sequence:
            disabled = token.endswith('!') or token.endswith('_off')
            key = token.rstrip('!')
            if key.endswith('_off'):
                key = key[:-4]
            pixmap = self.pixmapsDisabled.get(key) or self.pixmaps.get(key + '_off') if disabled else self.pixmaps.get(key)
            text = self.currentCrypto if key == 'currentCrypto' else self.tuner_string if key == 'tuners' else str(self.records_running) if key == 'record' and self.records_running else labels.get(key, key)
            if pixmap is not None:
                size = pixmap.size()
                factor = min(1.0, width / max(1,size.width()), height / max(1,size.height()))
                w,h = max(1,int(size.width()*factor)),max(1,int(size.height()*factor))
            else:
                w,h = min(width,self._calcTextWidth(text)+4),min(height,int(self.font.pointSize)+4)
            if w > 0 and h > 0:
                models.append((pixmap,text,w,h,disabled))
        gap = max(self.spacing,self.separatorLineThickness)
        extent = height if vertical else width
        available = max(0,extent-gap*max(0,len(models)-1))
        natural = sum(h if vertical else w for _,_,w,h,_ in models)
        factor = min(1.0,available/max(1,natural))
        models = [(pixmap,text,w if vertical else int(w*factor),int(h*factor) if vertical else h,disabled) for pixmap,text,w,h,disabled in models]
        total = sum(h if vertical else w for _,_,w,h,_ in models)+gap*max(0,len(models)-1)
        used = min(extent,total)
        if self.instance is not None and self.autoresizeMode == 'auto':
            self.instance.resize(eSize(width if vertical else max(1,used),max(1,used) if vertical else height))
            width,height = self._dimensions()
            extent = height if vertical else width
        offset = max(0,(extent-total)//2 if self.alignment=='center' else extent-total if self.alignment=='right' else 0)
        entries=[]
        for index,(pixmap,text,w,h,disabled) in enumerate(models):
            if w<=0 or h<=0:
                continue
            x,y = ((width-w)//2,offset) if vertical else (offset,(height-h)//2)
            if pixmap is not None:
                entries.append(MultiContentEntryPixmapAlphaBlend(pos=(x,y),size=(w,h),png=pixmap,flags=BT_SCALE))
            elif text:
                entries.append(MultiContentEntryText(pos=(x,y),size=(w,h),font=0,
                    flags=RT_BLEND|RT_HALIGN_CENTER|RT_VALIGN_CENTER,text=text,
                    color=0x808080 if disabled else self.foreColor,backcolor=self.textBackColor))
            offset += (h if vertical else w)
            if index+1<len(models):
                if self.separatorLineThickness:
                    pos,size = ((0,offset),(width,self.separatorLineThickness)) if vertical else ((offset,0),(self.separatorLineThickness,height))
                    entries.append(MultiContentEntryText(pos=pos,size=size,text='',backcolor=self.separatorLineColor))
                offset += gap
        return entries

    def applySkin(self, desktop, parent):
        from skin import parseFont,parseColor
        from Tools.Directories import resolveFilename,SCOPE_CURRENT_SKIN
        from Tools.LoadPixmap import LoadPixmap
        remaining=[]
        for name,value in self.skinAttributes or []:
            if name in ('elements','permanent'):
                setattr(self,'elements' if name=='elements' else 'permanentIcons',[part.strip() for part in value.split(',') if part.strip()])
            elif name in ('pixmaps','pixmapsDisabled'):
                pixmaps={}
                for part in value.split(','):
                    key,separator,path=part.partition(':')
                    if separator:pixmaps[key.strip()]=LoadPixmap(resolveFilename(SCOPE_CURRENT_SKIN,path.strip()),cached=True)
                setattr(self,name,pixmaps)
            elif name in ('spacing','separatorLineThickness'):
                setattr(self,name,max(0,self.parseScale(value)))
            elif name in ('alignment','autoresizeMode'):
                setattr(self,name,value)
            elif name=='orientation':
                self.orientation=OR_VERTICAL if value=='orVertical' else OR_HORIZONTAL
            elif name=='font':
                self.font=parseFont(value,parent.scale)
            elif name in ('foregroundColor','textBackColor','separatorLineColor'):
                setattr(self,'foreColor' if name=='foregroundColor' else name,parseColor(value).argb())
            else:remaining.append((name,value))
        self.skinAttributes=remaining
        result=GUIComponent.applySkin(self,desktop,parent)
        self._maximumSize=self._dimensions()
        self.updateAddon()
        return result

    def destroy(self):
        _BATAI.scoate(self)
        GUIAddon.destroy(self)
