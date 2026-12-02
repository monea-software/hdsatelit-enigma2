# Copyright (C) 2026 moneasoftware.com si hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Meteo pentru contractele vechi ale temelor, pe furnizorul propriu asincron."""
from datetime import date
import math
from html import escape
import threading
import time
import weakref
import xml.etree.ElementTree as ET
from enigma import eTimer
from Components.Converter.Converter import Converter
from Components.Element import cached, reportElementError
from Components.config import config, ConfigSubsection, ConfigText, ConfigNumber, ConfigSelection
from Tools import WeatherID


class _PlaceId(ConfigNumber):
    def __init__(self, default='640161'):
        ConfigText.__init__(self,str(default),fixed_size=False)

    def getValue(self):
        value=ConfigText.getValue(self)
        return int(value) if str(value).isdigit() else value

    def setValue(self,value):
        ConfigText.setValue(self,str(value))

    value=property(getValue,setValue)
    _value=property(getValue,setValue)

    def handleKey(self,key):
        if self.text.isdecimal() or not self.text:ConfigNumber.handleKey(self,key)
        else:ConfigText.handleKey(self,key)

    def onSelect(self,session):
        if self.text.isdecimal() or not self.text:ConfigNumber.onSelect(self,session)
        else:ConfigText.onSelect(self,session)

    def onDeselect(self,session):
        if self.help_window:ConfigText.onDeselect(self,session)
        else:ConfigNumber.onDeselect(self,session)

    def getHTML(self,identifier):
        return '<input type="text" name="%s" value="%s" /><br>\n'%(escape(str(identifier),quote=True),escape(self.text,quote=True))


if not hasattr(config.plugins,'VWeather'):
    config.plugins.VWeather=ConfigSubsection()
_settings=config.plugins.VWeather
if not hasattr(_settings,'refreshInterval'):
    _settings.refreshInterval=ConfigNumber(default=10)
if not isinstance(getattr(_settings,'woeid',None),_PlaceId):
    old=getattr(_settings,'woeid',None)
    field=_PlaceId()
    if old is not None:
        field.value=getattr(old,'text','640161')
        field.saved_value=getattr(old,'saved_value',None)
    _settings.woeid=field
if not hasattr(_settings,'tempUnit'):
    _settings.tempUnit=ConfigSelection(choices=[('Celsius','Celsius'),('Fahrenheit','Fahrenheit')],default='Celsius')


def _unit():
    return 'F' if str(config.plugins.VWeather.tempUnit.value).lower() in ('f','fahrenheit') else 'C'


def _identity():
    return str(config.plugins.VWeather.woeid.value).strip()


def _text(value):
    return value.decode('utf-8','replace') if isinstance(value,bytes) else str(value or '')


def _temperature(value,source='C'):
    if isinstance(value,bool) or value in (None,''):
        return ''
    try:
        number=float(str(value).replace('°C','').replace('°F','').strip())
        if not math.isfinite(number):return ''
        if source!=_unit():number=number*9/5+32 if _unit()=='F' else (number-32)*5/9
        return str(int(round(number)))
    except (TypeError,ValueError,OverflowError):return ''


_GLYPHS = {'0':(37,38,39,45,47),'B':(32,34,36),'C':(31,33),'F':(19,),'G':(8,10,25),'H':(28,30),
    'I':(27,29),'L':(20,21,22),'N':(26,44),'Q':(9,),'R':(11,12,40),'S':(0,1,2,23,24),
    'U':(5,6,7,18),'W':(13,14,15,16,41,42,43,46),'X':(17,35),'Z':(3,4)}
_PREFIXES=('forecastToday','forecastTomorrow','forecastTomorrow1','forecastTomorrow2','forecastTomorrow3')
_FIELDS=('Code','Text','Day','Date','TempMin','TempMax')


def _empty():
    values={key:'' for key in ('title','currentLocation','currentWeatherCode','currentWeatherText','currentWeatherTemp')}
    values.update((prefix+key,'') for prefix in _PREFIXES for key in _FIELDS)
    return values


def _date_text(value):
    value=_text(value)
    try:
        day=date.fromisoformat(value[:10])
        return '%d. %s'%(day.day,WeatherID._tr(day.strftime('%b')))
    except ValueError:
        parts=value.split()
        return '%s. %s'%(parts[0],WeatherID._tr(parts[1])) if len(parts)>=2 else value


class WeatherData:
    def __init__(self):
        self.WeatherInfo=_empty()
        self.timer=eTimer();self.timer.callback.append(self._tick)
        self._clients=weakref.WeakSet()
        self._lock=threading.Lock()
        self._lookup=None;self._mailbox=None
        self._client=None;self._pending=None
        self._raw=None;self._data_id=None;self._received=0
        self._public_unit=_unit();self._closed=False;self._manual=False
        self.error=None
        self._unit_setting=config.plugins.VWeather.tempUnit
        self._location_setting=config.plugins.VWeather.woeid
        if callable(getattr(self._location_setting,'addNotifier',None)):
            self._location_setting.addNotifier(self._on_location,initial_call=False)
        if callable(getattr(self._unit_setting,'addNotifier',None)):
            self._unit_setting.addNotifier(self._on_unit,initial_call=False)

    def _on_location(self,*args):
        if self._closed or self._data_id==_identity():return
        self._raw=None;self._data_id=None;self._received=0
        self.WeatherInfo.clear();self.WeatherInfo.update(_empty());self._notify()
        self._begin()

    def _on_unit(self,*args):
        if self._closed:return
        if self._raw is not None:self._fill(self._raw)
        else:self._notify()

    def ensure_units(self):
        if self._raw is not None and self._public_unit!=_unit():self._fill(self._raw)

    def ConvertCondition(self,code):
        if isinstance(code,bool):return '('
        try:number=int(code)
        except (TypeError,ValueError,OverflowError):return '('
        return next((glyph for glyph,codes in _GLYPHS.items() if number in codes),'(')

    def getTemp(self,temp):
        return _temperature(temp,'F')

    def getText(self,nodelist):
        if isinstance(nodelist,(str,bytes)):return _text(nodelist)
        return ''.join(_text(getattr(node,'nodeValue','')) for node in nodelist if getattr(node,'nodeType',None) in (3,4))

    def getWeatherDate(self,weather):
        if callable(getattr(weather,'getAttribute',None)):value=weather.getAttribute('date')
        elif callable(getattr(weather,'get',None)):value=weather.get('date','')
        else:value=weather
        return _date_text(value)

    def acquire(self,client):
        if self._closed:return
        self._clients.add(client)
        self._begin()

    def release(self,client):
        self._clients.discard(client)
        if not self._clients:
            self._manual=False;self.timer.stop()
            if self._client is not None and self._pending is None:self._client.stop()

    def _interested(self):
        return not self._closed and bool(self._clients or self._manual)

    def _schedule(self):
        if not self._interested():
            self.timer.stop()
            if self._client is not None:self._client.stop()
            return
        try:minutes=max(1,min(1440,int(config.plugins.VWeather.refreshInterval.value)))
        except (TypeError,ValueError,OverflowError):minutes=10
        self.timer.start(minutes*60000,True)

    def GetWeather(self):
        if not self._clients:self._manual=True
        self._begin()

    def _begin(self):
        if not self._interested():return
        key=_identity()
        if self._raw is not None and self._data_id==key and time.monotonic()-self._received<60:
            if self._public_unit!=_unit():self._fill(self._raw)
            self._schedule();return
        if self._pending is not None:return
        if self._lookup is None:
            def work():
                try:answer,error=WeatherID.resolve_location(key),None
                except Exception as error_value:answer,error=None,error_value
                with self._lock:
                    if not self._closed:self._mailbox=(key,answer,error)
            self._lookup=threading.Thread(target=work,name='hds-vremea-loc',daemon=True)
            self._lookup.start()
        self.timer.start(200)

    def _tick(self):
        if not self._interested():self.timer.stop();return
        with self._lock:
            result,self._mailbox=self._mailbox,None
        if result is None:
            if self._lookup is None and self._pending is None:self._begin()
            return
        self._lookup=None
        key,location,error=result
        if key!=_identity():self._begin();return
        if error is not None:self.downloadError(error);return
        from Tools.Weatherinfo import Weatherinfo
        if self._client is None:self._client=Weatherinfo()
        self._pending=key;self.timer.stop()
        try:
            self._client.start(location,units='metric',callback=lambda data,error:self._done(key,data,error))
        except Exception as failure:
            self._pending=None;self.downloadError(failure)

    def _done(self,key,data,error):
        self._pending=None
        if self._closed:return
        if key!=_identity():
            self._begin();return
        if error or not isinstance(data,dict):self.downloadError(error);return
        self.GotWeatherData(data)

    def _notify(self):
        for client in tuple(self._clients):
            if getattr(client,'_closed',False):continue
            try:client.changed((client.CHANGED_ALL,))
            except Exception:reportElementError(client)

    def _fill(self,data):
        values=_empty()
        current=data.get('current') or {}
        location=_text(data.get('name'))
        source='F' if 'F' in _text(data.get('tempunit')) else 'C'
        values.update(title=location,currentLocation=location,currentWeatherCode=self.ConvertCondition(current.get('yahooCode')) if current else '',
            currentWeatherText=_text(current.get('text')),currentWeatherTemp=_temperature(current.get('temp'),source))
        forecast=data.get('forecast') or {}
        for day,prefix in enumerate(_PREFIXES):
            row=forecast.get(day,forecast.get(str(day),{}))
            if not isinstance(row,dict) or not row:continue
            values[prefix+'Code']=self.ConvertCondition(row.get('yahooCode'))
            values[prefix+'Text']=_text(row.get('text'))
            values[prefix+'Day']=WeatherID._tr(_text(row.get('shortDay') or row.get('day')))
            values[prefix+'Date']=_date_text(row.get('date'))
            values[prefix+'TempMin']=_temperature(row.get('minTemp'),source)
            values[prefix+'TempMax']=_temperature(row.get('maxTemp'),source)
        changed=values!=self.WeatherInfo or self._public_unit!=_unit()
        self.WeatherInfo.clear();self.WeatherInfo.update(values);self._public_unit=_unit()
        if changed:self._notify()

    def GotWeatherData(self,data=None):
        if self._closed:return
        try:
            if not isinstance(data,dict):
                raw=data.encode('utf-8') if isinstance(data,str) else bytes(data or b'')
                if len(raw)>512*1024:raise ValueError('raspuns meteo prea mare')
                root=ET.fromstring(raw)
                nodes=list(root.iter())
                local=lambda node:node.tag.rsplit('}',1)[-1].split(':')[-1]
                title=next((node.text or '' for node in nodes if local(node)=='title'),'').removeprefix('Conditions for ')
                current=next((dict(node.attrib) for node in nodes if local(node)=='condition'),{})
                units=next((node.get('temperature','F') for node in nodes if local(node)=='units'),'F')
                forecast={}
                for day,node in enumerate(node for node in nodes if local(node)=='forecast'):
                    if day>=5:break
                    forecast[day]=dict(yahooCode=node.get('code'),text=WeatherID._tr(node.get('text','')),shortDay=node.get('day',''),date=node.get('date',''),minTemp=node.get('low'),maxTemp=node.get('high'))
                data=dict(name=title,tempunit=units,current=dict(temp=current.get('temp'),text=WeatherID._tr(current.get('text','')),yahooCode=current.get('code')),forecast=forecast)
            current=data.get('current')
            if not isinstance(current,dict) or not isinstance(data.get('forecast',{}),dict):raise ValueError('date meteo lipsa')
            if not any(value not in (None,'') for value in current.values()) and not data.get('forecast'):raise ValueError('date meteo goale')
            self._raw=data;self._data_id=_identity();self._received=time.monotonic();self.error=None
            self._fill(data)
        except (ET.ParseError,TypeError,ValueError,AttributeError) as failure:
            self.downloadError(failure);return
        self._manual=False;self._schedule()

    def downloadError(self,error=None):
        if self._closed:return
        self._pending=None;self.error=type(error).__name__ if error is not None else 'Date meteo indisponibile'
        if self._raw is None or self._data_id!=_identity() or time.monotonic()-self._received>21600:
            self._raw=None;self.WeatherInfo.clear();self.WeatherInfo.update(_empty());self._notify()
        self._manual=False;self._schedule()

    def destroy(self):
        if self._closed:return
        self._closed=True;self.timer.stop();self.timer.callback.remove(self._tick);self._clients.clear()
        if callable(getattr(self._location_setting,'removeNotifier',None)):
            self._location_setting.removeNotifier(self._on_location)
        if callable(getattr(self._unit_setting,'removeNotifier',None)):
            self._unit_setting.removeNotifier(self._on_unit)
        if self._client is not None:self._client.stop()
        with self._lock:self._mailbox=None


weather_data=WeatherData()


class VWeather(Converter):
    def __init__(self,token):
        Converter.__init__(self,token);self.type=str(token);self._closed=False

    def getCF(self):
        return '°'+_unit()

    @cached
    def getText(self):
        if self._closed:return ''
        weather_data.ensure_units()
        info=weather_data.WeatherInfo
        value=info.get(self.type,'')
        if self.type=='CF':return self.getCF()
        if self.type=='title':return self.getCF()+' | '+value if value else ''
        if self.type.endswith(('TempMax','TempMin')):return value+' '+self.getCF() if value!='' else ''
        return value
    text=property(getText)

    def doSuspend(self,suspended):
        if not self._closed:
            weather_data.release(self) if suspended else weather_data.acquire(self)

    def destroy(self):
        weather_data.release(self);self._closed=True
