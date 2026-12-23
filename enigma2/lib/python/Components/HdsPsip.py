# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""ATSC A/65 guide of the tuned channel, through existing section filters."""
import threading
import time

GPS_EPOCH = 315964800


def crc(d):
    n = 0xffffffff
    for b in d:
        n ^= b << 24
        for _ in range(8):
            n = ((n << 1) ^ (0x04c11db7 if n & 0x80000000 else 0)) & 0xffffffff
    return n


def sectiune(d):
    if len(d) < 12 or not d[1] & 0x80:
        return None
    n = 3 + ((d[1] & 15) << 8 | d[2])
    if n > 4096 or n > len(d) or n < 12:
        return None
    d = d[:n]
    return d if d[5] & 1 and d[6] <= d[7] and crc(d) == 0 else None


def text_multiplu(d):
    """Uncompressed A/65 strings. Unsupported compression does not become an invented title."""
    if not d:
        return ''
    poz, texte = 1, []
    for _ in range(d[0]):
        if poz + 4 > len(d):
            raise ValueError('PSIP text trunchiat')
        limba, segmente = bytes(d[poz:poz+3]).decode('ascii', 'replace'), d[poz+3]
        poz += 4
        parti = []
        for _ in range(segmente):
            if poz + 3 > len(d):
                raise ValueError('PSIP segment trunchiat')
            compresie, mod, n = d[poz:poz+3]
            poz += 3
            if poz + n > len(d):
                raise ValueError('PSIP segment trunchiat')
            b = bytes(d[poz:poz+n]); poz += n
            if n and compresie:
                raise ValueError('PSIP text comprimat nesuportat')
            if mod == 0x3f:
                parti.append(b.decode('utf-16-be'))
            elif mod <= 0x06 or 0x09 <= mod <= 0x0e or mod == 0x10 or 0x20 <= mod <= 0x27 or 0x30 <= mod <= 0x33:
                parti.append(''.join(chr((mod << 8) | x) for x in b))
            elif n:
                raise ValueError('PSIP mod text nesuportat')
        texte.append((limba, ''.join(parti).strip()))
    return next((t for l,t in texte if t), '')


def u16(d, p):
    return int.from_bytes(d[p:p+2], 'big')


class Ghid:
    def __init__(self, sid, tsid):
        self.sid, self.tsid = sid, tsid
        self.surse = set()
        self.offset = None
        self.piduri = []
        self.tabele = {}
        self.evenimente = {}
        self.descrieri = {}

    def primeste(self, d, pid=0x1ffb):
        d = sectiune(d)
        if d is None or d[8] != 0:
            return []
        tid = d[0]
        if tid == 0xcd:
            if len(d) >= 20:
                self.offset = d[13]
        elif tid in (0xc8, 0xc9):
            p, surse = 10, set()
            for _ in range(d[9]):
                if p + 32 > len(d)-4:
                    return []
                n = u16(d,p+30) & 0x3ff
                if p + 32 + n > len(d)-4:
                    return []
                if u16(d,p+24) == self.sid and u16(d,p+22) == self.tsid:
                    surse.add(u16(d,p+28))
                p += 32 + n
            key=(tid,u16(d,3),d[5]>>1,d[7])
            self.tabele.setdefault(key,{})[d[6]]=surse
            if all(i in self.tabele[key] for i in range(d[7]+1)):
                self.surse=set().union(*self.tabele[key].values())
                self.tabele={key:self.tabele[key]}
                self.evenimente={k:v for k,v in self.evenimente.items() if k[0] in self.surse}
                self.descrieri={k:v for k,v in self.descrieri.items() if k[0] in self.surse}
        elif tid == 0xc7:
            p, pids = 11, []
            for _ in range(u16(d,9)):
                if p + 11 > len(d)-4:
                    return []
                tip, canal = u16(d,p), u16(d,p+2)&0x1fff
                n=u16(d,p+9)&0xfff
                if p+11+n>len(d)-4:
                    return []
                if 0x100 <= tip <= 0x107 or 0x200 <= tip <= 0x207:
                    pids.append(canal)
                p+=11+n
            self.piduri=sorted(set(pids))
        elif tid == 0xcb and u16(d,3) in self.surse:
            p = 10
            citite=[]
            for _ in range(d[9]):
                if p+10>len(d)-4:
                    return []
                id_=u16(d,p)&0x3fff
                gps=int.from_bytes(d[p+2:p+6],'big')
                durata=int.from_bytes(d[p+6:p+9],'big')&0xfffff
                n=d[p+9];p+=10
                if p+n+2>len(d)-4:
                    return []
                titlu=text_multiplu(d[p:p+n]);p+=n
                n=u16(d,p)&0xfff;p+=2
                if p+n>len(d)-4:
                    return []
                p+=n
                citite.append((id_,gps,durata,titlu))
            for id_,gps,durata,titlu in citite:
                if durata and titlu:
                    self.evenimente[(u16(d,3),id_)]=(gps,durata,titlu)
        elif tid == 0xcc and len(d)>=17:
            etm=int.from_bytes(d[9:13],'big')
            sursa,id_=etm>>16,(etm>>2)&0x3fff
            if sursa in self.surse and etm&3==2:
                self.descrieri[(sursa,id_)]=text_multiplu(d[13:-4])
        if self.offset is None:
            return []
        return [(gps+GPS_EPOCH-self.offset,durata,titlu,'',self.descrieri.get(k,''),k[1])
                for k,(gps,durata,titlu) in sorted(self.evenimente.items())]


class Cititor:
    def __init__(self, ghid, sursa, trimite, oprit=None, ceas=time.monotonic):
        self.ghid,self.sursa,self.trimite=ghid,sursa,trimite
        self.oprit=oprit or threading.Event()
        self.ceas=ceas

    def ruleaza(self):
        from Components import HdsAnalizaFlux as A
        fds,rest,ultime={}, {}, None
        erori=set()
        t0=self.ceas()
        try:
            while not self.oprit.is_set():
                # Eight EIT and eight ETT, read one by one with at most four filters.
                supl=self.ghid.piduri
                grupa=int((self.ceas()-t0)//10)
                bloc=supl[(grupa*3)%len(supl):][:3] if supl else []
                dorite=set([0x1ffb]+bloc)
                for fd,pid in list(fds.items()):
                    if pid not in dorite:
                        self.sursa.inchide(fd);del fds[fd];rest.pop(fd,None)
                for pid in sorted(dorite-set(fds.values())):
                    fd=self.sursa.sectiuni(pid,crc=True)
                    fds[fd]=pid;rest[fd]=b''
                for fd in self.sursa.asteapta(list(fds),100):
                    if self.oprit.is_set():
                        break
                    b=self.sursa.citeste(fd)
                    if not b:
                        continue
                    sect,rest[fd]=A.imparte(b,rest[fd])
                    for d in sect:
                        try:
                            evenimente=self.ghid.primeste(d,fds[fd])
                        except ValueError as e:
                            mesaj=str(e)
                            if mesaj not in erori:
                                print('[HdsPsip] %s' % e);erori.add(mesaj)
                            continue
                        cheie=tuple(evenimente)
                        if evenimente and cheie!=ultime and not self.oprit.is_set():
                            self.trimite(evenimente);ultime=cheie
        finally:
            for fd in fds:
                self.sursa.inchide(fd)


class Manager:
    def __init__(self, session):
        self.session=session
        self.generatie=0
        self.cheie=None
        self.cititor=None
        self.timer=None

    def pas(self):
        nav=self.session.nav
        ref=nav.getCurrentlyPlayingServiceReference()
        service=nav.getCurrentService()
        if service is None or ref is None:
            cle=None
        else:
            try:
                fe=service.frontendInfo()
                date=fe.getAll(True) if fe else {}
                st=service.stream().getStreamingData() or {}
                cle=(ref.toString(),st.get('adapter',0),st.get('demux')) if date.get('tuner_type')=='ATSC' else None
                if cle and cle[2] is None:cle=None
            except Exception:
                cle=None
        if cle==self.cheie:
            return
        self.generatie+=1
        if self.cititor is not None:
            self.cititor.oprit.set()
            self.cititor=None
        self.cheie=cle
        if cle is None:
            return
        from Components import HdsAnalizaFlux as A
        from twisted.internet import reactor
        from enigma import eEPGCache
        generation=self.generatie
        referinta=cle[0]
        ghid=Ghid(ref.getUnsignedData(1),ref.getUnsignedData(2))
        def aplica(date):
            if self.generatie==generation and self.cheie==cle:
                eEPGCache.getInstance().importEvent(referinta,date)
        def trimite(date):
            reactor.callFromThread(aplica,date)
        self.cititor=Cititor(ghid,A.SursaDemux(cle[2],adaptor=cle[1]),trimite)
        cititor=self.cititor
        def citeste():
            try:cititor.ruleaza()
            except Exception as e:
                print('[HdsPsip] citirea: %s' % type(e).__name__)
                def reia():
                    if self.generatie==generation:
                        self.cheie=None
                        self.cititor=None
                reactor.callFromThread(reia)
        threading.Thread(target=citeste,name='hds-psip',daemon=True).start()


_manager=None


def porneste(session):
    global _manager
    if _manager is not None:
        return
    from enigma import eTimer
    _manager=Manager(session)
    _manager.timer=eTimer()
    def pas():
        try:_manager.pas()
        except Exception as e:print('[HdsPsip] serviciul: %s' % type(e).__name__)
    _manager.timer.callback.append(pas)
    _manager.timer.start(2000,False)
