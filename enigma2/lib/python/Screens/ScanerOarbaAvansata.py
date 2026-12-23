# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Common editor for ranges and filters for blind search."""
from Screens.Screen import Screen
from Components.ConfigList import ConfigListScreen
from Components.config import ConfigSelection, ConfigInteger, ConfigYesNo, getConfigListEntry
from Components.ActionMap import ActionMap
from Components.Sources.StaticText import StaticText
from Components.Label import Label
from Components import HdsOarbaAvansata as A

class ScanerOarbaAvansata(Screen, ConfigListScreen):
    skin = '''<screen name="ScanerOarbaAvansata" position="center,center" size="1500,900" title="">
    <widget name="config" position="30,30" size="1440,720" scrollbarMode="showOnDemand" />
    <widget name="description" position="30,760" size="1440,50" font="Regular;28" />
    <widget source="key_red" render="Label" position="30,840" size="330,40" font="Regular;28" />
    <widget source="key_green" render="Label" position="390,840" size="330,40" font="Regular;28" />
    <widget source="key_yellow" render="Label" position="750,840" size="330,40" font="Regular;28" />
    <widget source="key_blue" render="Label" position="1110,840" size="360,40" font="Regular;28" />
    </screen>'''

    def __init__(self, session):
        Screen.__init__(self, session)
        self.setTitle(_('Căutare oarbă avansată'))
        self['description'] = Label('')
        for key,text in (('red',_('Anulează')),('green',_('Salvează')),('yellow',_('Adaugă plajă')),('blue',_('Configurații'))):
            self['key_'+key] = StaticText(text)
        self.tab = ConfigSelection([('plaje',_('Plaje')),('filtre',_('Filtre'))], default='plaje')
        self.preset = ConfigSelection([('c',_('Banda C 3400–4200')),('ku_jos',_('Ku jos 10700–11700')),
                                      ('ku_sus',_('Ku sus 11700–12750')),('personal',_('Personalizat'))], default='c')
        ConfigListScreen.__init__(self, [], session=session)
        self._incarca(A.citeste())
        self.tab.addNotifier(lambda _v:self._lista(), initial_call=False)
        self['actions'] = ActionMap(['SetupActions','ColorActions'], {'cancel':self.close,'red':self.close,
            'green':self.salveaza,'yellow':self.adauga,'blue':self.configuratii}, -2)

    def _incarca(self,d):
        self.activ=ConfigYesNo(default=d['activ'])
        self.plaje=[(ConfigInteger(default=p['de_la'],limits=(1000,30000)),
                     ConfigInteger(default=p['pana_la'],limits=(1000,30000)), ConfigYesNo(default=p['activ'])) for p in d['plaje']]
        self.min=ConfigInteger(default=d['rata_min'],limits=(100,45000))
        self.max=ConfigInteger(default=d['rata_max'],limits=(100,70000))
        self.pas=ConfigInteger(default=d['pas'],limits=(1,100))
        self.mod=ConfigSelection([('rapid',_('Rapid')),('precizie',_('Precizie mare')),('inteligent',_('Inteligent'))],default=d['mod'])
        self.pol={p:ConfigYesNo(default=p in d['polarizari']) for p in 'HVLR'}
        self.sist={s:ConfigYesNo(default=s in d['sisteme']) for s in (0,1,2)}
        self.dubluri=ConfigYesNo(default=d['fara_dubluri'])
        self._lista()

    def _date(self):
        return A.valideaza({'activ':self.activ.value,'plaje':[{'de_la':a.value,'pana_la':b.value,'activ':c.value} for a,b,c in self.plaje],
            'rata_min':self.min.value,'rata_max':self.max.value,'pas':self.pas.value,'mod':self.mod.value,
            'polarizari':[p for p in 'HVLR' if self.pol[p].value], 'sisteme':[s for s in (0,1,2) if self.sist[s].value],
            'fara_dubluri':self.dubluri.value})

    def _lista(self):
        rows=[getConfigListEntry(_('Fila'),self.tab),getConfigListEntry(_('Folosește plajele și filtrele'),self.activ)]
        if self.tab.value=='plaje':
            rows.append(getConfigListEntry(_('Profil pentru plaja nouă'),self.preset))
            for i,(a,b,c) in enumerate(self.plaje,1):
                for label,item in ((_('De la (MHz)'),a),(_('Până la (MHz)'),b),(_('Plajă activă'),c)):
                    rows.append(getConfigListEntry('%d. %s'%(i,label),item))
        else:
            rows += [getConfigListEntry(_('Rata minimă (kS/s)'),self.min),getConfigListEntry(_('Rata maximă (kS/s)'),self.max),
                     getConfigListEntry(_('Pas (MHz): 1, 2, 4, 5, 8, 10 sau propriu'),self.pas),getConfigListEntry(_('Modul căutării'),self.mod)]
            rows += [getConfigListEntry(_('Polarizarea %s')%p,self.pol[p]) for p in 'HVLR']
            rows += [getConfigListEntry(name,self.sist[s]) for s,name in ((0,'DVB-S'),(1,'DVB-S2'),(2,'DVB-S2X'))]
            rows.append(getConfigListEntry(_('Fără dubluri'),self.dubluri))
        self['config'].setList(rows)

    def adauga(self):
        if len(self.plaje)>=32:return
        a,b=A.PROFILURI.get(self.preset.value,(3400,4200))
        self.plaje.append((ConfigInteger(default=a,limits=(1000,30000)),ConfigInteger(default=b,limits=(1000,30000)),ConfigYesNo(default=True)))
        self.tab.value='plaje'
        self._lista()

    def salveaza(self):
        try:A.salveaza(self._date())
        except (ValueError,TypeError,KeyError,OSError):
            self['description'].setText(_('Verifică plajele și filtrele căutării.'));return
        self.close()

    def configuratii(self):
        from Screens.ChoiceBox import ChoiceBox
        rows=[(_('Salvează configurația cu nume'),'save')]
        if self._plaja_curenta() is not None and len(self.plaje)>1:
            rows.append(( _('Șterge plaja selectată'),'delete'))
        rows += [(name,('load',name)) for name in sorted(A.profiluri())]
        self.session.openWithCallback(self._configuratie,ChoiceBox,title=_('Configurații'),list=rows)

    def _plaja_curenta(self):
        if self.tab.value != 'plaje':
            return None
        cur=self['config'].getCurrent(); item=cur[1] if cur else None
        return next((i for i,p in enumerate(self.plaje) if any(item is field for field in p)),None)

    def _configuratie(self,answer):
        if not answer:return
        op=answer[1]
        if isinstance(op,tuple):self._incarca(A.profiluri()[op[1]])
        elif op=='delete' and len(self.plaje)>1:
            index=self._plaja_curenta()
            if index is not None:
                del self.plaje[index];self._lista()
        elif op=='save':
            from Screens.VirtualKeyBoard import VirtualKeyBoard
            self.session.openWithCallback(self._nume,VirtualKeyBoard,title=_('Numele configurației'),text='')

    def _nume(self,name):
        if name:
            try:A.salveaza(self._date(),name)
            except (ValueError,TypeError,KeyError,OSError):self['description'].setText(_('Verifică plajele și filtrele căutării.'))
