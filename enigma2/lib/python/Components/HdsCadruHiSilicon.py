# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Cadru reconstruit in RAM din fluxul TV local, fara SDK/dispozitive video.

Demultiplexor TS propriu si API public libavcodec/libswscale. Nu captureaza VO,
nu incarca biblioteci de platforma, nu deschide /dev si nu face ioctl.
"""
import ctypes as C
import json
import os
import struct
import time

LATIME, INALTIME = 480, 270
MAX_PIXELS = 1920 * 1088  # bugetul auxiliarului H8; nu modifica decodorul TV
CODECS = {2: (b'mpeg2video', 2), 0x1b: (b'h264', 27), 0x24: (b'hevc', 173)}


def bmp(data, w=LATIME, h=INALTIME):
    stride = w * 3
    if len(data) != stride * h or stride % 4:
        raise ValueError('cadru BGR invalid')
    return (struct.pack('<2sIHHI', b'BM', 54 + len(data), 0, 0, 54)
        + struct.pack('<IiiHHIIiiII', 40, w, h, 1, 24, 0, len(data), 0, 0, 0, 0)
        + b''.join(data[y*stride:(y+1)*stride] for y in range(h-1,-1,-1)))


def decodificaComanda(data):
    import re
    if not data or len(data)>2048:return None
    try:
        d=json.loads(data.decode('ascii'))
        if not isinstance(d,list) or len(d)!=4:return None
        gen,phase,start,ref=d
        if not isinstance(gen,int) or gen<0 or phase not in (0,1,2,3):return None
        if not isinstance(start,(int,float)) or start<0:return None
        if ref is not None and (not isinstance(ref,str) or not re.fullmatch(r'(?:[0-9a-fA-F]+:){10}',ref)):
            return None
        return d
    except (ValueError,TypeError,UnicodeError):return None


def citesteComanda(canal,veche=None):
    while True:
        try:data=canal.recv(4096)
        except BlockingIOError:return veche
        d=decodificaComanda(data)
        if d is not None:veche=d


class Transport:
    """PAT/PMT si PES video; limite fixe, fara tunere sau resurse ale playerului."""
    def __init__(self, sid):
        self.sid = sid
        self.pmt = self.video = self.codec = None
        self.buf = bytearray()
        self.psi = {}
        self.pes = bytearray()
        self.cc = {}
        self.in_pes = False

    def tabela(self,pid,d):
        if len(d)<8 or not d[5]&1:return
        if pid==0 and d[0]==0 and len(d)>=12:
            for i in range(8,len(d)-4,4):
                if i+4<=len(d)-4 and int.from_bytes(d[i:i+2],'big')==self.sid:
                    self.pmt=((d[i+2]&31)<<8)|d[i+3]
        elif pid==self.pmt and d[0]==2 and len(d)>=16 and int.from_bytes(d[3:5],'big')==self.sid:
            i=12+((d[10]&15)<<8)+d[11]
            while i+5<=len(d)-4:
                kind=d[i]
                if kind in CODECS:
                    video=((d[i+1]&31)<<8)|d[i+2]
                    codec=CODECS[kind]
                    if (video,codec)!=(self.video,self.codec):
                        self.pes.clear();self.in_pes=False
                    self.video,self.codec=video,codec
                    return
                i+=5+((d[i+3]&15)<<8)+d[i+4]

    def sectiuni(self,pid):
        b=self.psi[pid]
        while len(b)>=3:
            if b[0]==255:b.clear();return
            size=3+((b[1]&15)<<8)+b[2]
            if not 7<=size<=4096:b.clear();return
            if len(b)<size:return
            d=bytes(b[:size]);del b[:size]
            self.tabela(pid,d)

    def sectiune(self,pid,payload,start):
        b=self.psi.setdefault(pid,bytearray())
        if start:
            if not payload:return
            pointer=payload[0]
            if pointer+1>len(payload):b.clear();return
            if b and pointer:
                b.extend(payload[1:1+pointer]);self.sectiuni(pid)
            b.clear()
            payload=payload[1+pointer:]
        elif not b:return
        b.extend(payload);self.sectiuni(pid)

    def feed(self,chunk):
        self.buf.extend(chunk);result=[]
        while len(self.buf)>=188:
            if self.buf[0]!=0x47 or (len(self.buf)>=376 and self.buf[188]!=0x47):
                at=self.buf.find(b'\x47',1)
                if at<0:self.buf.clear();break
                del self.buf[:at];continue
            p=bytes(self.buf[:188]);del self.buf[:188]
            pid=((p[1]&31)<<8)|p[2]
            if p[1]&128 or p[3]&192:continue
            af=(p[3]>>4)&3
            if af not in (1,3):continue
            off=4 if af==1 else 5+p[4]
            if off>=188:continue
            if pid not in (0,self.pmt,self.video):continue
            cc=p[3]&15;last=self.cc.get(pid)
            discontinuity=af==3 and p[4]>0 and bool(p[5]&128)
            if not discontinuity and last==cc:continue
            if discontinuity or (last is not None and cc!=(last+1)%16):
                self.psi.pop(pid,None)
                if pid==self.video:self.pes.clear();self.in_pes=False
            self.cc[pid]=cc
            start=bool(p[1]&64);payload=p[off:]
            if pid==0 or pid==self.pmt:
                self.sectiune(pid,payload,start)
            elif pid==self.video:
                if start:
                    if self.in_pes and self.pes:result.append((self.codec,bytes(self.pes)))
                    self.pes.clear();self.in_pes=False
                    if len(payload)<9 or payload[:3]!=b'\x00\x00\x01':continue
                    header=9+payload[8]
                    if header>len(payload):continue
                    payload=payload[header:];self.in_pes=True
                if not self.in_pes:continue
                self.pes.extend(payload)
                if len(self.pes)>4*1024*1024:self.pes.clear();self.in_pes=False
        return result


class Cadru(C.Structure):
    # Prefixul public AVFrame, ABI libavutil60/61. Restul nu este accesat.
    _fields_ = [('data', C.c_void_p*8), ('stride', C.c_int*8), ('extended', C.c_void_p),
                ('width', C.c_int), ('height', C.c_int), ('samples', C.c_int), ('format', C.c_int)]


class CadruCulori(C.Structure):
    # Continuarea publica AVFrame din libavutil60/61, pana la colorimetrie.
    _fields_=Cadru._fields_+[
        ('pict_type',C.c_int),('sar',C.c_int*2),('pts',C.c_int64),('dts',C.c_int64),
        ('time_base',C.c_int*2),('quality',C.c_int),('opaque',C.c_void_p),
        ('repeat',C.c_int),('sample_rate',C.c_int),('buf',C.c_void_p*8),
        ('extended_buf',C.c_void_p),('nb_extended',C.c_int),('side_data',C.c_void_p),
        ('nb_side_data',C.c_int),('flags',C.c_int),('range',C.c_int),
        ('primaries',C.c_int),('trc',C.c_int),('space',C.c_int),('chroma',C.c_int)]


class Pachet(C.Structure):
    _fields_=[('buf',C.c_void_p),('pts',C.c_int64),('dts',C.c_int64),('data',C.c_void_p),
              ('size',C.c_int),('index',C.c_int),('flags',C.c_int)]


class Flux(C.Structure):
    _fields_=[('clasa',C.c_void_p),('index',C.c_int),('id',C.c_int),('parametri',C.c_void_p)]


class Format(C.Structure):
    _fields_=[('clasa',C.c_void_p),('intrare',C.c_void_p),('iesire',C.c_void_p),
              ('privat',C.c_void_p),('io',C.c_void_p),('flags',C.c_int),('n',C.c_uint),
              ('fluxuri',C.POINTER(C.POINTER(Flux)))]


class TamponIO(C.Structure):
    _fields_=[('clasa',C.c_void_p),('buffer',C.c_void_p)]


class Biblioteci:
    def __init__(self, cai=None):
        if cai is None:
            variante = [('/usr/lib/hds-cadru/libavutil.so.60','/usr/lib/hds-cadru/libavcodec.so.62','/usr/lib/hds-cadru/libswscale.so.9'),
                ('/usr/lib/libavutil.so.61','/usr/lib/libavcodec.so.63','/usr/lib/libswscale.so.10'),
                ('/usr/lib/hds-ffmpeg8/libavutil.so.60','/usr/lib/hds-ffmpeg8/libavcodec.so.62','/usr/lib/hds-ffmpeg8/libswscale.so.9')]
        else: variante = [cai]
        erori = []
        for paths in variante:
            try:
                self.u, self.c, self.s = [C.CDLL(p) for p in paths]
                self.bind()
                if self.u.avutil_version() >> 16 not in (60,61): raise RuntimeError('ABI avutil diferit')
                if self.c.avcodec_version() >> 16 not in (62,63): raise RuntimeError('ABI avcodec diferit')
                if not self.c.avcodec_find_decoder_by_name(b'h264'): raise RuntimeError('fara decodor H264 software')
                self.format(paths)
                if self.f is None:raise RuntimeError('fara libavformat/MPEGTS complet')
                return
            except (OSError, RuntimeError, AttributeError) as e: erori.append(str(e))
        raise RuntimeError('Biblioteci video software indisponibile: '+'; '.join(erori))

    def format(self,paths):
        import glob
        folder=os.path.dirname(paths[1]);major=self.c.avcodec_version()>>16
        candidates=glob.glob(os.path.join(folder,'avformat-%d-*.dll'%major)) if os.name=='nt' else [os.path.join(folder,'libavformat.so.%d'%major)]
        self.f=None
        for path in candidates:
            try:
                lib=C.CDLL(path)
                def f(name,ret,*args):
                    fn=getattr(lib,name);fn.restype=ret;fn.argtypes=list(args)
                v,i=C.c_void_p,C.c_int
                f('avformat_version',C.c_uint)
                if lib.avformat_version()>>16!=major:continue
                f('av_find_input_format',v,C.c_char_p)
                if not lib.av_find_input_format(b'mpegts'):continue
                f('avformat_alloc_context',v)
                f('avio_alloc_context',v,v,i,i,v,v,v,v)
                f('avio_context_free',None,C.POINTER(v))
                f('avformat_open_input',i,C.POINTER(v),C.c_char_p,v,v)
                f('avformat_close_input',None,C.POINTER(v))
                f('av_read_frame',i,v,v)
                self.f=lib;return
            except (OSError,AttributeError):pass

    def bind(self):
        v, i, q, z = C.c_void_p, C.c_int, C.c_int64, C.c_size_t
        def f(lib, name, ret, *args):
            fn = getattr(lib,name); fn.restype=ret; fn.argtypes=list(args)
        f(self.u,'avutil_version',C.c_uint)
        f(self.c,'avcodec_version',C.c_uint)
        f(self.u,'av_mallocz',v,z); f(self.u,'av_free',None,v)
        f(self.u,'av_max_alloc',None,z);self.u.av_max_alloc(32*1024*1024)
        f(self.u,'av_opt_set_int',i,v,C.c_char_p,q,i)
        f(self.u,'av_frame_alloc',v); f(self.u,'av_frame_free',None,C.POINTER(v)); f(self.u,'av_frame_unref',None,v)
        f(self.u,'av_frame_copy_props',i,v,v)
        f(self.u,'av_log_set_level',None,i); self.u.av_log_set_level(-8)
        f(self.c,'avcodec_find_decoder_by_name',v,C.c_char_p)
        f(self.c,'avcodec_alloc_context3',v,v); f(self.c,'avcodec_open2',i,v,v,v)
        f(self.c,'avcodec_parameters_to_context',i,v,v)
        f(self.c,'avcodec_free_context',None,C.POINTER(v))
        f(self.c,'av_parser_init',v,i); f(self.c,'av_parser_close',None,v)
        f(self.c,'av_parser_parse2',i,v,v,C.POINTER(v),C.POINTER(i),v,i,q,q,q)
        f(self.c,'av_packet_alloc',v); f(self.c,'av_packet_free',None,C.POINTER(v)); f(self.c,'av_packet_unref',None,v)
        f(self.c,'av_packet_from_data',i,v,v,i)
        f(self.c,'avcodec_send_packet',i,v,v); f(self.c,'avcodec_receive_frame',i,v,v)
        f(self.s,'sws_alloc_context',v)
        f(self.s,'sws_freeContext',None,v)
        f(self.s,'sws_scale_frame',i,v,v,v)


class Decodor:
    def __init__(self, libs, codec, parametri=None):
        self.l = libs
        self.ctx = self.parser = self.packet = self.frame = self.convertit = self.scale = None
        try:
            dec = libs.c.avcodec_find_decoder_by_name(codec[0])
            if not dec: raise RuntimeError('decodor software lipsa')
            self.ctx = libs.c.avcodec_alloc_context3(dec)
            if not self.ctx: raise MemoryError()
            if parametri and libs.c.avcodec_parameters_to_context(self.ctx,parametri)<0:
                raise RuntimeError('parametri decodor')
            if libs.u.av_opt_set_int(self.ctx,b'max_pixels',MAX_PIXELS,0)<0:raise RuntimeError('max_pixels')
            if libs.u.av_opt_set_int(self.ctx,b'threads',1,0) < 0: raise RuntimeError('threads')
            if libs.u.av_opt_set_int(self.ctx,b'skip_frame',32,0) < 0: raise RuntimeError('skip_frame')
            if libs.c.avcodec_open2(self.ctx,dec,None) < 0: raise RuntimeError('avcodec_open2')
            self.parser=libs.c.av_parser_init(codec[1])
            self.packet=libs.c.av_packet_alloc(); self.frame=libs.u.av_frame_alloc()
            self.convertit=libs.u.av_frame_alloc();self.scale=libs.s.sws_alloc_context()
            if not all((self.parser,self.packet,self.frame,self.convertit,self.scale)): raise MemoryError()
        except Exception:
            self.close(); raise

    def frames(self):
        result=[]
        while self.l.c.avcodec_receive_frame(self.ctx,self.frame) == 0:
            try:
                f=C.cast(self.frame,C.POINTER(Cadru)).contents
                dim=(f.width,f.height,f.format)
                if not (0<f.width<=3840 and 0<f.height<=2160 and 0<=f.format<256 and f.data[0]):
                    raise RuntimeError('AVFrame/ABI invalid')
                dst=C.cast(self.convertit,C.POINTER(Cadru)).contents
                dst.width,dst.height,dst.format=LATIME,INALTIME,3
                if self.l.u.av_frame_copy_props(self.convertit,self.frame)<0:raise RuntimeError('copiere colorimetrie')
                colors=C.cast(self.convertit,C.POINTER(CadruCulori)).contents
                colors.range,colors.space=2,0  # RGB complet pentru OSD; primare/TRC din sursa
                # API-ul pe cadre pastreaza matricea/range-ul sursei SD/HD;
                # contextul legacy ar presupune BT.601 inclusiv pentru HD.
                r=self.l.s.sws_scale_frame(self.scale,self.convertit,self.frame)
                if r<0:raise RuntimeError('sws_scale_frame %d'%r)
                raw=b''.join(C.string_at(dst.data[0]+y*dst.stride[0],LATIME*3) for y in range(INALTIME))
                result.append((raw,dim))
            finally:
                self.l.u.av_frame_unref(self.frame)
                self.l.u.av_frame_unref(self.convertit)
        return result

    def feed(self, data):
        result=[]
        inp=C.create_string_buffer(data, len(data)+64)
        pos=0
        while pos<len(data):
            out=C.c_void_p(); size=C.c_int()
            n=self.l.c.av_parser_parse2(self.parser,self.ctx,C.byref(out),C.byref(size),
                C.addressof(inp)+pos,len(data)-pos,-(1<<63),-(1<<63),-1)
            if n<0:break
            pos+=n
            if size.value:
                mem=self.l.u.av_mallocz(size.value+64)
                if not mem:raise MemoryError()
                C.memmove(mem,out,size.value)
                if self.l.c.av_packet_from_data(self.packet,mem,size.value)<0:
                    self.l.u.av_free(mem);raise RuntimeError('av_packet_from_data')
                try:
                    r=self.l.c.avcodec_send_packet(self.ctx,self.packet)
                    if r == -11:
                        result.extend(self.frames());r=self.l.c.avcodec_send_packet(self.ctx,self.packet)
                    if r>=0:result.extend(self.frames())
                finally:self.l.c.av_packet_unref(self.packet)
            if n==0 and not size.value:break
        return result

    def pachet(self,packet):
        result=[]
        r=self.l.c.avcodec_send_packet(self.ctx,packet)
        if r==-11:
            result.extend(self.frames());r=self.l.c.avcodec_send_packet(self.ctx,packet)
        if r>=0:result.extend(self.frames())
        return result

    def close(self):
        if self.scale:self.l.s.sws_freeContext(self.scale);self.scale=None
        if self.parser:self.l.c.av_parser_close(self.parser);self.parser=None
        for attr,fn in [('packet',self.l.c.av_packet_free),('frame',self.l.u.av_frame_free),
                        ('convertit',self.l.u.av_frame_free),('ctx',self.l.c.avcodec_free_context)]:
            ptr=getattr(self,attr)
            if ptr:
                value=C.c_void_p(ptr);fn(C.byref(value));setattr(self,attr,None)


class DemuxC:
    """Demuxare in libavformat, I/O furnizat de noi si anulabil; fara I/O video."""
    def __init__(self,libs,read,sid):
        if libs.f is None:raise RuntimeError('demultiplexor MPEGTS software lipsa')
        self.l=libs;self.ctx=self.io=self.buffer=self.packet=None
        self.decoder=None;self.codec=None;self.error=None;self.meta=Transport(sid)
        self.info={'bytes':0,'packets':0,'keys':0,'matched':0,'decoded':0}
        self.scanned=0
        callback=C.CFUNCTYPE(C.c_int,C.c_void_p,C.c_void_p,C.c_int)
        def primeste(_opaque,dest,n):
            try:
                data=read(min(n,32768))
                if not data:return -541478725
                self.info['bytes']+=len(data)
                if self.meta.video is None:
                    self.scanned+=len(data)
                    if self.scanned>1024*1024:raise RuntimeError('PMT video lipsa')
                    self.meta.feed(data)
                    self.info['video_pid']=self.meta.video
                C.memmove(dest,data,len(data));return len(data)
            except Exception as e:
                self.error=str(e);return -541478725
        self.callback=callback(primeste)
        try:
            self.buffer=libs.u.av_mallocz(32768)
            if not self.buffer:raise MemoryError()
            self.io=libs.f.avio_alloc_context(self.buffer,32768,0,None,C.cast(self.callback,C.c_void_p),None,None)
            if not self.io:raise MemoryError()
            self.buffer=None  # tamponul actual se citeste din AVIOContext la inchidere
            self.ctx=libs.f.avformat_alloc_context()
            if not self.ctx:raise MemoryError()
            C.cast(self.ctx,C.POINTER(Format)).contents.io=self.io
            if libs.u.av_opt_set_int(self.ctx,b'fflags',128,0)<0:raise RuntimeError('custom AVIO')
            p=C.c_void_p(self.ctx)
            r=libs.f.avformat_open_input(C.byref(p),None,libs.f.av_find_input_format(b'mpegts'),None)
            self.ctx=p.value
            if r<0:raise RuntimeError('avformat_open_input')
            self.packet=libs.c.av_packet_alloc()
            if not self.packet:raise MemoryError()
        except Exception:
            self.close();raise

    def frames(self):
        codecs={v[1]:v for v in CODECS.values()}
        while self.l.f.av_read_frame(self.ctx,self.packet)>=0:
            try:
                packet=C.cast(self.packet,C.POINTER(Pachet)).contents
                self.info['packets']+=1
                if packet.flags&1:self.info['keys']+=1
                fmt=C.cast(self.ctx,C.POINTER(Format)).contents
                if not 0<=packet.index<fmt.n<=64 or not packet.flags&1:continue
                st=fmt.fluxuri[packet.index].contents
                if st.id!=self.meta.video or not st.parametri:continue
                self.info['matched']+=1
                par=C.cast(st.parametri,C.POINTER(C.c_int*2)).contents
                if par[0]!=0 or par[1] not in codecs:continue
                codec=codecs[par[1]]
                if codec!=self.codec:
                    if self.decoder:self.decoder.close()
                    self.decoder=Decodor(self.l,codec,st.parametri);self.codec=codec
                for data in self.decoder.pachet(self.packet):
                    self.info['decoded']+=1
                    yield data
            finally:self.l.c.av_packet_unref(self.packet)
        if self.error:raise RuntimeError(self.error)

    def close(self):
        if self.decoder:self.decoder.close();self.decoder=None
        if self.packet:
            p=C.c_void_p(self.packet);self.l.c.av_packet_free(C.byref(p));self.packet=None
        if self.ctx:
            p=C.c_void_p(self.ctx);self.l.f.avformat_close_input(C.byref(p));self.ctx=None
        if self.io:
            buffer=C.cast(self.io,C.POINTER(TamponIO)).contents.buffer
            if buffer:self.l.u.av_free(buffer)
            p=C.c_void_p(self.io);self.l.f.avio_context_free(C.byref(p));self.io=None
        if self.buffer:self.l.u.av_free(self.buffer);self.buffer=None


def limite():
    import sys
    if sys.platform.startswith('linux'):
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(256*1024*1024,256*1024*1024))
    if hasattr(os,'nice'):os.nice(10)  # cedeaza procesorul comenzilor GUI


def conexiune(port):
    import socket
    s=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        # Inchiderea auxiliarului nu lasa portul rezervat in TIME_WAIT.
        s.setsockopt(socket.SOL_SOCKET,socket.SO_LINGER,struct.pack('ii',1,0))
        s.bind(('127.0.0.1',port));s.settimeout(2)
        s.connect(('127.0.0.1',8001))
        return s
    except Exception:
        s.close();raise


def ruleaza(dosar, canal=None, port=0):
    import signal,sys,threading,socket
    stop=threading.Event()
    limite()
    debug=bool(os.environ.get('HDS_CADRU_DIAG'))
    if debug:
        import faulthandler
        faulthandler.register(signal.SIGUSR1,all_threads=True)
    signal.signal(signal.SIGTERM,lambda *_:stop.set())
    parent=os.getppid()
    C.CDLL(None).prctl(1,signal.SIGTERM,0,0,0)
    if os.getppid()!=parent:return
    def eof():
        for _ in sys.stdin:pass
        stop.set()
    threading.Thread(target=eof,daemon=True).start()
    if canal is None:canal=socket.socket(fileno=int(sys.argv[2]))
    canal.setblocking(False)
    libs=None;worker=None;cancel=None;token=None;latest=[None]
    holder={'socket':None}; retry=0.0
    progress={}

    def stream(ref,gen,done):
        demux=None;sock=None
        try:
            progress.clear();progress['etapa']='conectare'
            sock=conexiune(port)
            holder['socket']=sock
            if done.is_set() or stop.is_set():return
            sock.settimeout(.2)
            request=('GET /'+ref+' HTTP/1.0\r\nHost: localhost\r\nConnection: close\r\n\r\n').encode('ascii')
            sock.sendall(request)
            progress['etapa']='antet'
            headers=bytearray()
            while not done.is_set() and not stop.is_set():
                try:chunk=sock.recv(16384)
                except socket.timeout:continue
                if not chunk:break
                headers.extend(chunk)
                at=headers.find(b'\r\n\r\n')
                if at<0:
                    if len(headers)>8192:raise RuntimeError('antet HTTP prea mare')
                    continue
                head=bytes(headers[:at]).lower()
                status=head.split(b'\r\n',1)[0].split()
                if len(status)<2 or status[1]!=b'200':raise RuntimeError('flux TV refuzat')
                if b'transfer-encoding: chunked' in head:raise RuntimeError('flux HTTP chunked neasteptat')
                prefix=[bytes(headers[at+4:])];headers.clear()
                def read(n):
                    if prefix[0]:
                        data,prefix[0]=prefix[0][:n],prefix[0][n:]
                        return data
                    while not done.is_set() and not stop.is_set():
                        try:return sock.recv(n)
                        except socket.timeout:continue
                    return b''
                progress['etapa']='format'
                demux=DemuxC(libs,read,int(ref.split(':')[3],16))
                progress['etapa']='decodare';progress['demux']=demux.info
                for data,dim in demux.frames():
                    if not done.is_set() and not stop.is_set():latest[0]=(gen,time.monotonic(),data,dim)
                break
        except Exception as e:
            if not done.is_set() and not stop.is_set():latest[0]=(gen,time.monotonic(),None,str(e))
        finally:
            if sock:
                sock.close()
                if holder['socket'] is sock:holder['socket']=None
            if demux:demux.close()

    def anuleaza():
        if cancel:cancel.set()
        sock=holder['socket']
        if sock:
            try:sock.shutdown(socket.SHUT_RDWR)
            except OSError:pass
        if worker:worker.join(timeout=.5)
        return worker is None or not worker.is_alive()

    d=None
    try:
        while not stop.is_set():
            d=citesteComanda(canal,d)
            if d is None:
                # GUI poate fi ocupat cu pornirea inaintea primului eTimer.
                # Paznicul trebuie sa vada ca auxiliarul asteapta sanatos,
                # fara biblioteci incarcate sau sesiune TV deschisa.
                print(json.dumps({'generatie':-1,'t':time.monotonic(),'software':True}),flush=True)
                stop.wait(.1);continue
            gen,phase,start,ref=d
            wanted=(gen,ref) if phase in (1,3) and ref else None
            rez={'generatie':gen,'t':time.monotonic(),'software':True}
            if debug:rez['diag']=progress
            if wanted==token and worker is not None and not worker.is_alive() and time.monotonic()>=retry:
                token=None
            if wanted!=token:
                if not anuleaza():
                    # Nu deschidem o a doua sesiune cat cititorul vechi traieste.
                    print(json.dumps(rez),flush=True);stop.wait(.025);continue
                token=wanted;latest[0]=None;worker=None
                if wanted:
                    if libs is None:
                        print(json.dumps(dict(rez,initializare=True)),flush=True)
                        libs=Biblioteci()
                    cancel=threading.Event()
                    worker=threading.Thread(target=stream,args=(ref,gen,cancel),daemon=True);worker.start()
                    retry=time.monotonic()+2
            r=latest[0];latest[0]=None
            if r is not None and r[0]==gen:
                if r[2] is not None:
                    path=os.path.join(dosar,'cadru.bmp')
                    with open(path+'.nou','wb') as f:f.write(bmp(r[2]))
                    os.replace(path+'.nou',path)
                    rez.update(cale=path,t=r[1],viu=phase==3,dim=r[3])
                else:rez['eroare']=r[3]
            print(json.dumps(rez),flush=True)
            stop.wait(.1)
    finally:
        stop.set();anuleaza();canal.close()
        for name in ('cadru.bmp','cadru.bmp.nou'):
            try:os.unlink(os.path.join(dosar,name))
            except OSError:pass
        try:os.rmdir(dosar)
        except OSError:pass


if __name__=='__main__':
    import sys
    try:
        ruleaza(sys.argv[1],port=int(sys.argv[3]) if len(sys.argv)>3 else 0)
    except Exception as e:
        # Eroarea de initializare trebuie sa ajunga la GUI, nu sa dispara
        # pe stderr-ul auxiliarului. Nu schimbam niciodata serviciul TV.
        print(json.dumps({'fatal':str(e)}),flush=True)
        sys.exit(1)
