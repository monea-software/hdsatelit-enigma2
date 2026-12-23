# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
"""Optional common account on the forum. Password is not saved; token is linked to the receiver profile."""
import base64
import hashlib
import json
import os
import re
import secrets
import stat
import tempfile
import threading
import time

CALE = '/etc/enigma2/hds-forum-cont.json'
WWW = 'https://www.hdsatelit.com/forum-intrare/receptor/'
_LACAT = threading.RLock()


def posteazaWww(url,corp):
    from urllib.request import Request, build_opener, HTTPRedirectHandler
    from urllib.error import HTTPError
    class FaraRedirect(HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs): return None
    if url!=WWW: raise ValueError('cont')
    request=Request(WWW,data=json.dumps(corp).encode('utf-8'),method='POST',
                    headers={'Content-Type':'application/json','Accept':'application/json'})
    try:
        response=build_opener(FaraRedirect()).open(request,timeout=15)
    except HTTPError as error:
        with error: return error.code,{}
    except OSError: raise ValueError('fara_internet') from None
    with response:
        raw=response.read(8193)
        if len(raw)>8192: raise ValueError('server')
        try: value=json.loads(raw)
        except ValueError: raise ValueError('server') from None
        return response.getcode(),value if isinstance(value,dict) else {}


def citeste(identitate, cale=None):
    cale = cale or CALE
    gol = {'activ':False, 'nume':'', 'jeton':'', 'expira':0}
    try:
        fd=os.open(cale,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0))
        with os.fdopen(fd,'rb') as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode): return gol
            raw=source.read(4097)
        if len(raw)>4096: return gol
        row=json.loads(raw)
        if (not isinstance(row,dict) or row.get('id') != hashlib.sha256(identitate.encode()).hexdigest()
                or not isinstance(row.get('expira'),int)
                or not isinstance(row.get('jeton'),str) or not re.fullmatch('[0-9a-f]{64}',row['jeton'])): return gol
        return {'activ':row.get('activ') is True,'nume':str(row.get('nume',''))[:100],
                'jeton':row['jeton'],'expira':row['expira']}
    except (OSError,ValueError,TypeError): return gol


def scrie(identitate, row, cale=None):
    cale=cale or CALE
    if not identitate or os.path.islink(cale): raise ValueError('disc')
    data=dict(row,id=hashlib.sha256(identitate.encode()).hexdigest())
    directory=os.path.dirname(cale)
    fd,name=tempfile.mkstemp(prefix='.hds-forum-cont-',dir=directory)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as out:
            json.dump(data,out,ensure_ascii=False); out.flush(); os.fsync(out.fileno())
        os.replace(name,cale)
        if hasattr(os,'O_DIRECTORY'):
            d=os.open(directory,os.O_RDONLY|os.O_DIRECTORY)
            try: os.fsync(d)
            finally: os.close(d)
    finally:
        if os.path.exists(name): os.unlink(name)


def campuri(ctx, cale=None):
    with _LACAT:
        row=citeste(ctx['id'],cale)
        if row['activ'] and row['jeton'] and row['expira']<=time.time(): raise ValueError('cont_expirat')
        return {'cont_jeton':row['jeton']} if row['activ'] and row['jeton'] else {}


def semnDinJeton(token):
    try:
        parts=token.split('.')
        if len(parts)!=3 or parts[0]!='v1': raise ValueError
        text=base64.urlsafe_b64decode(parts[1]+'='*(-len(parts[1])%4))
        value=json.loads(text)['h']
        if not isinstance(value,str) or not re.fullmatch('[0-9a-f]{32}',value): raise ValueError
        return value
    except (ValueError,KeyError,TypeError): raise ValueError('jeton') from None


def conecteaza(ctx,nume,parola,posteaza,cere,jeton,actual,cale=None):
    """HTTPS transport is the common one. The www origin remains fixed."""
    if not isinstance(nume,str) or not 1<=len(nume)<=320 or not isinstance(parola,str) or not 1<=len(parola)<=1024:
        raise ValueError('cont')
    with _LACAT:
        actual(ctx)
        receiver=jeton(ctx)
        state=secrets.token_urlsafe(24)
        code,proof=posteaza(WWW,{'v':1,'nume':nume,'parola':parola,'stare':state,'semn':semnDinJeton(receiver)})
        parola=None
        if code!=200 or proof.get('ok') is not True or not isinstance(proof.get('dovada'),str):
            raise ValueError('prea_multe' if code==429 else 'cont')
        result=cere('cont-intrare',{'v':1,'jeton':receiver,'stare':state,'dovada':proof['dovada']})
        token=result.get('cont_jeton')
        if (not isinstance(token,str) or not re.fullmatch('[0-9a-f]{64}',token)
                or not isinstance(result.get('expira'),int) or result['expira']<=time.time()
                or not isinstance(result.get('nume'),str)):
            raise ValueError('server')
        actual(ctx)
        scrie(ctx['id'],dict(activ=True,nume=result['nume'][:100],jeton=token,expira=result['expira']),cale)
        return {'nume':result['nume'][:100],'activ':True}


def activeaza(ctx,activ,actual,cale=None):
    if type(activ) is not bool: raise ValueError('cont')
    with _LACAT:
        actual(ctx)
        row=citeste(ctx['id'],cale)
        if activ and not row['jeton']: raise ValueError('cont')
        if row['jeton']:
            row['activ']=activ
            scrie(ctx['id'],row,cale)
        return {'nume':row['nume'],'activ':activ}


def deconecteaza(ctx,cere,jeton,actual,cale=None):
    # If the network is missing, we do not display a revocation that did not happen.
    with _LACAT:
        actual(ctx)
        row=citeste(ctx['id'],cale)
        if row['jeton']:
            cere('cont-iesire',{'v':1,'jeton':jeton(ctx),'cont_jeton':row['jeton']})
            actual(ctx)
        try: os.unlink(cale or CALE)
        except FileNotFoundError: pass
        return {'nume':'','activ':False}
