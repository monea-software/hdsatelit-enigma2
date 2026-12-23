# Copyright (C) 2026 moneasoftware.com and hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Access indicators requested by themes, on the image's validated PMT and ECM."""
import re
import weakref
from enigma import eTimer, iServiceInformation
from Components.Converter.Converter import Converter
from Components.Converter import HdsCommon as C
from Components.Element import cached, reportElementError

# Numeric groupings of the theme interface are public data. The displayed system
# name remains the one from the image registry, separate from these groupings for icons.
GRUPE = {
 'Beta':((5890,5890),(5922,5922),(5986,5986)), 'Ird':((1536,1791),),
 'Seca':((256,511),), 'Via':((1280,1535),), 'Nagra':((6144,6399),),
 'Crw':((3328,3583),), 'Nds':((2304,2559),), 'Conax':((2816,3071),),
 'Drc':((18944,19177),(20480,20735),(31712,31712),(1792,2047),(18176,18431)),
 'Biss':((9728,9983),), 'Bul':((19182,19182),(19192,19192),(21889,22015)),
 'Vmx':((22016,22020),(5888,5889),(5891,5921),(5923,5985),(5987,6143)),
 'Pwv':((3584,3839),), 'Tbg':((4096,4351),), 'Tgf':((19200,19209),(19190,19190)),
 'Pan':((19196,19196),), 'Exs':((9984,10239),), 'Rus':((41216,41471),),
 'Codi':((8704,8959),), 'Cgd':((19178,19178),(7872,7887)),
 'Vcr':((21576,21576),(31432,31432)), 'Agt':((18432,18687),), 'Sam':((19300,19300),)}


class _Batai:
	def __init__(self):
		self.clienti=weakref.WeakSet()
		self.timer=None
	def adauga(self,client):
		self.clienti.add(client)
		if self.timer is None:
			self.timer=eTimer();self.timer.callback.append(self.tic);self.timer.start(1000)
	def scoate(self,client):
		self.clienti.discard(client)
		if not self.clienti and self.timer is not None:
			self.timer.stop();self.timer.callback.remove(self.tic);self.timer=None
	def tic(self):
		for client in list(self.clienti):
			try:
				client.changed((client.CHANGED_POLL,))
			except Exception:
				reportElementError(client)
		if not self.clienti and self.timer is not None:
			self.timer.stop();self.timer.callback.remove(self.tic);self.timer=None
_BATAI=_Batai()


def _numere(values):
	if not isinstance(values,(list,tuple,set)):
		return []
	return sorted({n for n in (values or ()) if isinstance(n,int) and not isinstance(n,bool) and 0<n<=65535})


def _grupa(name,caid,activ=False):
	ranges=GRUPE.get(name,())
	if activ and name=='Crw':
		ranges=ranges+((18688,18943),)
	return any(low<=caid<=high for low,high in ranges)


class AccesTema(Converter):
	def __init__(self,token):
		Converter.__init__(self,token)
		self.fel=str(token or 'Default')
		self._gol=False;self._inchis=False;self._vizibil=False
		C.ecm_inregistreaza(self)

	def _date(self):
		if self._gol or self._inchis:
			return None,{},-1,[]
		reader=C.Reader(self.source,None)
		if reader.info() is None:
			return None,{},-1,[]
		caids=_numere(reader.caids())
		if not reader.crypted() or reader.kind() not in C.CAM_KINDS:
			return reader,{},-1,caids
		data=C.ecm_info()
		active=C._ecm_caid(reader,data)
		return reader,data if active>0 else {},active,caids

	@staticmethod
	def _mod(data):
		protocol=str(data.get('protocol','')).lower()
		if protocol in ('cache','cacheex'):
			return 'Cache'
		if protocol in ('emu','emulator','constcw','static'):
			return 'Emu'
		if data.get('local') is True:
			return 'Crd'
		if data.get('local') is False and protocol not in ('fta','unsupported'):
			return 'Net'
		return ''

	@cached
	def getBoolean(self):
		reader,data,active,caids=self._date()
		if reader is None:
			return False
		if self.fel=='Fta':
			return reader.info().getInfo(iServiceInformation.sIsCrypted)==0
		if self.fel=='IsCrypted':
			return reader.crypted()
		if not reader.crypted():
			return False
		if self.fel.endswith('CaS'):
			return any(_grupa(self.fel[:-3],caid) for caid in caids)
		if self.fel.endswith('Ecm'):
			return active>0 and _grupa(self.fel[:-3],active,True)
		if self.fel in ('Net','Crd','Cache','Emu'):
			return active>0 and self._mod(data)==self.fel
		return False
	boolean=property(getBoolean)

	def _campuri(self,reader,data,active):
		if active<=0:
			return {}
		fields={'C':'%04X'%active,'P':'%04X'%data.get('pid',0),'p':'%06X'%data.get('prov',0),
			'S':C.ecm_system_name(active,data),'O':data.get('protocol',''),'FR':self._mod(data),
			'T':('%d ms'%data['ms']) if data.get('ms',-1)>=0 else '',
			't':str(data['ms']) if data.get('ms',-1)>=0 else '','n':'\n'}
		extra=C.ecm_sursa();fields['R']=extra.get('cititor','');fields['H']=str(extra['hops']) if 'hops' in extra else ''
		return fields

	@cached
	def getText(self):
		reader,data,active,caids=self._date()
		if reader is None:
			return ''
		if self.fel=='CamName':
			return C.access_module_name()
		if self.fel=='CaidInfo':
			return ', '.join('%04X'%n for n in caids)
		if self.fel=='CasInfo':
			return ', '.join(dict.fromkeys(C.caid_name(n) or '%04X'%n for n in caids))
		fields=self._campuri(reader,data,active)
		if not fields:
			return C.access_head(reader) if self.fel in ('Default','EcmInfo','CryptInfo','ShortInfo') else ''
		keys={'CaID':'C','Pid':'P','ProvID':'p','EcmTime':'T','CrdTxt':'R'}
		if self.fel in keys:
			return fields.get(keys[self.fel],'')
		if self.fel=='Address':
			return ''
		if '%' in self.fel:
			return re.sub(r'%([A-Za-z]+|%)',lambda match:'%' if match[1]=='%' else str(fields.get(match[1],'')),self.fel)
		if self.fel in ('Default','EcmInfo','CryptInfo','ShortInfo'):
			provider='PROV '+fields['p'] if fields['p']!='000000' else ''
			return C.join([fields['S'],'CAID '+fields['C'],'PID '+fields['P'],provider,fields['T'],fields['O'],fields['R']])
		return ''
	text=property(getText)

	def Caids(self):
		return self._date()[3]
	def CaidList(self):
		return ', '.join('%04X'%n for n in self.Caids())
	def CaidNames(self):
		return ', '.join(dict.fromkeys(C.caid_name(n) or '%04X'%n for n in self.Caids()))
	def CaidName(self):
		_reader,data,active,_caids=self._date()
		return C.ecm_system_name(active,data) if active>0 else ''
	def CaidTxtList(self):
		return C.join(['%04X %s'%(n,C.caid_name(n) or '') for n in self.Caids()])
	def CaidInfo(self):
		return self.CaidTxtList()
	def CamName(self):
		return C.access_module_name() if not self._inchis else ''
	def int2hex(self,integer):
		return '%x'%int(integer)
	def ecmpath(self):
		from Components import HdsEcm
		return HdsEcm.FISIER
	def ecmfile(self):
		reader,data,active,_caids=self._date()
		if reader is None or active<=0:
			return {}
		result={'caid':'%04X'%active,'pid':'%04X'%data.get('pid',0),'prov':'%06X'%data.get('prov',0),
			'protocol':data.get('protocol',''),'source':{'Crd':'sci','Net':'net','Cache':'cache','Emu':'emu'}.get(self._mod(data),'')}
		if data.get('ms',-1)>=0:
			result['ecm time']=str(data['ms'])
		extra=C.ecm_sursa()
		if extra.get('cititor'):
			result['reader']=extra['cititor']
		if 'hops' in extra:
			result['hops']=str(extra['hops'])
		return result

	def changed(self,what):
		if self._inchis:
			return
		if what[0]!=self.CHANGED_POLL:
			self._gol=what[0]==self.CHANGED_CLEAR
		Converter.changed(self,what)
	def _ecm_reimprospateaza(self):
		self.changed((self.CHANGED_POLL,))
	def doSuspend(self,suspended):
		self._vizibil=not suspended and not self._inchis
		if self._vizibil:
			_BATAI.adauga(self)
			self.changed((self.CHANGED_POLL,))
		else:
			_BATAI.scoate(self)
	def destroy(self):
		self._inchis=True;self._vizibil=False
		_BATAI.scoate(self)
		Converter.destroy(self)
