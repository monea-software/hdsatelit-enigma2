#!/usr/bin/env python3
"""Cache factory HDS: numai date statice din rootfs, fara importarea temelor.

Necesita host Linux openat/O_NOFOLLOW/O_NOATIME (OE), nu executa binare tinta. Parserul si
validarea sunt chiar cele din modulul HDS instalat, identificat prin SHA256.
"""
import argparse
import builtins
import copy
import hashlib
import json
import os
import secrets
import stat
import sys


class PrecalculRefuzat(Exception):
    pass


def epoch_validat(value):
    text = str(value) if type(value) is int else value
    if (type(text) is not str or not text.isascii() or not text.isdecimal() or
            len(text) > 10 or int(text) > 9223372036):
        raise PrecalculRefuzat('SOURCE_DATE_EPOCH trebuie sa fie intreg nenegativ in domeniul nanosecundelor POSIX')
    return int(text)


class Radacina:
    """Rezolvare componenta cu componenta; niciun link nu este urmat de kernel.

    Descriptorii openat ancoreaza si citirile/scrierile dupa verificare, daca o
    cale este inlocuita intre timp. Linkurile absolute apartin namespace-ului
    target, nu sunt reinterpretate ca fisiere absolute ale hostului.
    """
    def __init__(self, cale):
        if (os.open not in os.supports_dir_fd or os.mkdir not in os.supports_dir_fd or
                not hasattr(os, 'O_NOFOLLOW') or not hasattr(os, 'O_DIRECTORY') or
                not hasattr(os, 'O_NOATIME') or os.utime not in os.supports_fd):
            raise PrecalculRefuzat('Hostul nu ofera openat/O_NOFOLLOW/O_NOATIME; precomputarea necesita Linux/OE')
        self.cale = os.path.realpath(os.path.abspath(os.fspath(cale)))
        if self.cale == os.path.abspath(os.sep):
            raise PrecalculRefuzat('Radacina hostului nu este un rootfs de constructie')
        self.fd = os.open(self.cale, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NOATIME)

    def close(self):
        os.close(self.fd)

    def _parti(self, cale):
        p = os.fspath(cale)
        if not os.path.isabs(p) or (p != self.cale and not p.startswith(self.cale + os.sep)):
            raise PrecalculRefuzat('Cale in afara rootfs: ' + p)
        if os.path.commonpath((self.cale, os.path.normpath(p))) != self.cale:
            raise PrecalculRefuzat('Cale cu parinte in afara rootfs: ' + p)
        return [n for n in p[len(self.cale):].split(os.sep) if n and n != '.']

    def rezolva(self, cale):
        coada, parti, legaturi = self._parti(cale), [], 0
        fd = os.dup(self.fd)
        try:
            if not coada:
                return [], os.fstat(fd)
            while coada:
                n = coada.pop(0)
                if n == '..':
                    if not parti:
                        raise PrecalculRefuzat('Cale in afara rootfs')
                    parti.pop()
                    nou = self.director(parti)
                    os.close(fd)
                    fd = nou
                    if not coada:
                        return parti, os.fstat(fd)
                    continue
                try:
                    s = os.stat(n, dir_fd=fd, follow_symlinks=False)
                except FileNotFoundError:
                    return parti + [n] + coada, None
                if stat.S_ISLNK(s.st_mode):
                    legaturi += 1
                    if legaturi > 40:
                        raise PrecalculRefuzat('Ciclu de legaturi in rootfs')
                    tinta = os.readlink(n, dir_fd=fd)
                    # O tinta absoluta apartine namespace-ului receptorului,
                    # NICIODATA caii absolute a hostului pe care construim.
                    baza = self.cale if os.path.isabs(tinta) else os.path.join(self.cale, *parti)
                    nou = os.path.join(baza, tinta.lstrip('/') if os.path.isabs(tinta) else tinta, *coada)
                    coada = self._parti(nou)
                    parti = []
                    os.close(fd)
                    fd = os.dup(self.fd)
                    if not coada:
                        return [], os.fstat(fd)
                    continue
                parti.append(n)
                if coada:
                    if not stat.S_ISDIR(s.st_mode):
                        raise PrecalculRefuzat('Componenta de cale nu este director')
                    urmator = os.open(n, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NOATIME, dir_fd=fd)
                    if (s.st_dev, s.st_ino) != (os.fstat(urmator).st_dev, os.fstat(urmator).st_ino):
                        os.close(urmator)
                        raise PrecalculRefuzat('Director schimbat in timpul verificarii')
                    os.close(fd)
                    fd = urmator
            return parti, s
        finally:
            os.close(fd)

    def director(self, parti, creeaza=False):
        fd = os.dup(self.fd)
        try:
            for n in parti:
                if creeaza:
                    try:
                        os.mkdir(n, 0o700, dir_fd=fd)
                    except FileExistsError:
                        pass
                nou = os.open(n, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NOATIME, dir_fd=fd)
                os.close(fd)
                fd = nou
            return fd
        except BaseException:
            os.close(fd)
            raise

    def open(self, cale, mode='rb'):
        if mode != 'rb':
            raise PrecalculRefuzat('Mod de acces nepermis pentru analiza: ' + mode)
        parti, s = self.rezolva(cale)
        if s is None:
            raise FileNotFoundError(os.fspath(cale))
        if not parti or not stat.S_ISREG(s.st_mode):
            raise PrecalculRefuzat('Analiza cere numai fisiere obisnuite')
        parent = self.director(parti[:-1])
        try:
            fd = os.open(parti[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_NOATIME, dir_fd=parent)
        finally:
            os.close(parent)
        actual = os.fstat(fd)
        if (s.st_dev, s.st_ino) != (actual.st_dev, actual.st_ino) or not stat.S_ISREG(actual.st_mode):
            os.close(fd)
            raise PrecalculRefuzat('Fisier schimbat in timpul verificarii')
        return os.fdopen(fd, 'rb')

    def walk(self, loc, followlinks=False, onerror=None):
        # Generatorul respecta si modificarea listei sub de catre referinte().
        vazute = set()
        def parcurge(cale):
            parti, s = self.rezolva(cale)
            if s is None:
                return
            if not stat.S_ISDIR(s.st_mode):
                raise PrecalculRefuzat('Inventarul cere un director')
            ident = (s.st_dev, s.st_ino)
            if ident in vazute:
                return
            vazute.add(ident)
            fd = self.director(parti)
            try:
                directoare, fisiere = [], []
                for n in sorted(os.listdir(fd)):
                    raw = os.stat(n, dir_fd=fd, follow_symlinks=False)
                    _, real = self.rezolva(os.path.join(cale, n))
                    if real is not None and stat.S_ISDIR(real.st_mode):
                        if followlinks or not stat.S_ISLNK(raw.st_mode):
                            directoare.append(n)
                    else:
                        fisiere.append(n)
            finally:
                os.close(fd)
            yield cale, directoare, fisiere
            for n in list(directoare):
                yield from parcurge(os.path.join(cale, n))
        yield from parcurge(os.fspath(loc))

    def scrie(self, cale, date, epoch, root_owner=False):
        parent_path, leaf = os.path.dirname(cale), os.path.basename(cale)
        if leaf != 'referinte.json' or os.path.basename(parent_path) != 'hds-componente-tema':
            raise PrecalculRefuzat('Destinatie cache invalida')
        parti, _ = self.rezolva(os.path.dirname(parent_path))
        parti += ['hds-componente-tema']
        # /var/lib apartine imaginii; cream numai propriul director de cache.
        fd = self.director(parti[:-1])
        parinte = os.fstat(fd)
        creat_director = False
        child = None
        try:
            try:
                try:
                    os.mkdir(parti[-1], 0o700, dir_fd=fd)
                    creat_director = True
                except FileExistsError: pass
                child = os.open(parti[-1], os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NOATIME, dir_fd=fd)
            finally:
                if creat_director:
                    os.utime(fd, ns=(parinte.st_atime_ns, parinte.st_mtime_ns))
                    os.fsync(fd)
        except BaseException:
            if child is not None:
                os.close(child)
            raise
        finally:
            os.close(fd)
        fd = child
        nume = '.referinte-factory-' + secrets.token_hex(12)
        creat = False
        try:
            parent_stat = os.fstat(fd)
            if (stat.S_IMODE(parent_stat.st_mode) != 0o700 or
                    (root_owner and (parent_stat.st_uid, parent_stat.st_gid) != (0, 0))):
                raise PrecalculRefuzat('Directorul cache nu are permisiunea0700')
            try:
                old = os.stat(leaf, dir_fd=fd, follow_symlinks=False)
                if not stat.S_ISREG(old.st_mode):
                    raise PrecalculRefuzat('Destinatia cache nu este fisier obisnuit')
            except FileNotFoundError:
                pass
            tmp = os.open(nume, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            creat = True
            with os.fdopen(tmp, 'wb') as f:
                os.fchmod(f.fileno(), 0o600)
                f.write(date)
                f.flush()
                os.utime(f.fileno(), ns=(epoch * 1000000000, epoch * 1000000000))
                os.fsync(f.fileno())
                s = os.fstat(f.fileno())
                if stat.S_IMODE(s.st_mode) != 0o600 or (root_owner and (s.st_uid, s.st_gid) != (0, 0)):
                    raise PrecalculRefuzat('Permisiuni/proprietar cache necorespunzatoare')
            os.replace(nume, leaf, src_dir_fd=fd, dst_dir_fd=fd)
            creat = False
            os.utime(fd, ns=(epoch * 1000000000, epoch * 1000000000))
            os.fsync(fd)
        finally:
            if creat:
                os.unlink(nume, dir_fd=fd)
            os.close(fd)


class Cai:
    def __init__(self, root): self.root = root
    def __getattr__(self, n): return getattr(os.path, n)
    def rezolva(self, cale):
        try:
            return self.root.rezolva(cale)
        except OSError as e:
            raise PrecalculRefuzat('Metadate rootfs necitibile: %s' % e) from e
    def realpath(self, cale): return os.path.join(self.root.cale, *self.rezolva(cale)[0])
    def exists(self, cale): return self.rezolva(cale)[1] is not None
    def isdir(self, cale):
        s = self.rezolva(cale)[1]
        return s is not None and stat.S_ISDIR(s.st_mode)
    def isfile(self, cale):
        s = self.rezolva(cale)[1]
        return s is not None and stat.S_ISREG(s.st_mode)


class Sistem:
    def __init__(self, root): self.root, self.path = root, Cai(root)
    def __getattr__(self, n): return getattr(os, n)
    def walk(self, *a, **kw):
        try:
            yield from self.root.walk(*a, **kw)
        except OSError as e:
            raise PrecalculRefuzat('Inventar rootfs necitibil: %s' % e) from e


class MultimeOrdonata(set):
    def __iter__(self): return iter(sorted(builtins.set.__iter__(self)))


def precalculeaza(rootfs, source_sha256, root_owner=False, source_date_epoch=None):
    epoch = epoch_validat(source_date_epoch)
    root = Radacina(rootfs)
    try:
        cale = os.path.join(root.cale, 'usr/lib/enigma2/python/Components/HdsComponenteTema.py')
        with root.open(cale) as f:
            sursa = f.read()
        if hashlib.sha256(sursa).hexdigest() != source_sha256:
            raise PrecalculRefuzat('HdsComponenteTema nu coincide cu revizia de imagine pereche')
        # Sursa proprie verificata, numai stdlib; nu o incarcam ca pachet Enigma2.
        from types import ModuleType
        m = ModuleType('_hds_referinte_factory')
        m.__file__ = cale
        exec(compile(sursa, cale, 'exec'), m.__dict__)
        if m._SCHEMA_REFERINTE != 1:
            raise PrecalculRefuzat('Schema cache necunoscuta')
        class Cititor:
            def __init__(self, fisier): self.fisier = fisier
            def __enter__(self): return self
            def __exit__(self, *a):
                try: return self.fisier.__exit__(*a)
                except OSError as e: raise PrecalculRefuzat('Inchidere rootfs esuata: %s' % e) from e
            def read(self, *a):
                try: return self.fisier.read(*a)
                except OSError as e: raise PrecalculRefuzat('Citire rootfs esuata: %s' % e) from e
        def citeste_strict(*a, **kw):
            try:
                return Cititor(root.open(*a, **kw))
            except OSError as e:
                raise PrecalculRefuzat('Fisier rootfs necitibil: %s' % e) from e
        m.os, m.open, m.set = Sistem(root), citeste_strict, MultimeOrdonata
        original_cache = m._CacheReferinte
        intrari, fragmente = {}, {}
        class Colectare(original_cache):
            def __init__(self, radacina):
                self.cale = os.path.join(root.cale, m.COPII.lstrip('/'), 'referinte.json')
                self.intrari, self.schimbat = {}, False
            def citeste(self, fel, continut, parseaza):
                value = super().citeste(fel, continut, parseaza)
                if not m._rezultat_cache(fel, value):
                    raise PrecalculRefuzat('Rezumatul parserului depaseste schema cache')
                key = fel + ':' + hashlib.sha256(continut).hexdigest()
                fragment = (json.dumps(key) + ':' + json.dumps(value, ensure_ascii=True,
                    separators=(',', ':'))).encode('utf-8')
                if key in fragmente and fragmente[key] != fragment:
                    raise PrecalculRefuzat('Rezumat nedeterminist pentru aceiasi octeti')
                fragmente[key] = fragment
                antet = len('{"schema":1,"sha256":"' + '0' * 64 + '","intrari":{') + 2
                if antet + sum(map(len, fragmente.values())) + max(0, len(fragmente) - 1) > m._MAXIM_CACHE:
                    raise PrecalculRefuzat('Cache factory depaseste plafonul de octeti runtime')
                intrari[key] = copy.deepcopy(value)
                if len(intrari) > m._MAXIM_INTRARI or sum(k.startswith('xml:') for k in intrari) > m._MAXIM_XML:
                    raise PrecalculRefuzat('Inventarul factory depaseste plafoanele cache runtime')
                return value
            def scrie(self): pass  # Scrierea factory verificata este mai jos, nu cea best-effort runtime.
        m._CacheReferinte = Colectare
        refs = m.referinte(root.cale)
        ordonate = {k:intrari[k] for k in sorted(intrari)}
        corp = json.dumps(ordonate, ensure_ascii=True, separators=(',', ':')).encode('utf-8')
        date = ('{"schema":1,"sha256":"' + hashlib.sha256(corp).hexdigest() + '","intrari":').encode('ascii') + corp + b'}'
        if len(date) > m._MAXIM_CACHE:
            raise PrecalculRefuzat('Cache factory depaseste plafonul de octeti runtime')
        cache = os.path.join(root.cale, m.COPII.lstrip('/'), 'referinte.json')
        root.scrie(cache, date, epoch, root_owner)
        m._CacheReferinte = original_cache
        # Consumatorul runtime verifica forma/checksumul si trebuie sa reutilizeze
        # TOATE intrarile fara parser nou; o scriere ignorata nu poate trece aici.
        def parser_interzis(_):
            raise PrecalculRefuzat('Cache-ul factory nu acopera citirea runtime')
        m._xml_referinte = m._python_importuri = parser_interzis
        valid = original_cache(root.cale)
        if valid.intrari != ordonate:
            raise PrecalculRefuzat('Cache factory respins de cititorul runtime')
        if m.referinte(root.cale) != refs:
            raise PrecalculRefuzat('Referintele runtime difera dupa precomputare')
        with root.open(cache) as f:
            if f.read() != date:
                raise PrecalculRefuzat('Cache factory modificat la verificarea runtime')
            os.utime(f.fileno(), ns=(epoch * 1000000000, epoch * 1000000000))
            os.fsync(f.fileno())
            s = os.fstat(f.fileno())
            if (s.st_atime_ns, s.st_mtime_ns) != (epoch * 1000000000, epoch * 1000000000):
                raise PrecalculRefuzat('Timestamp cache nereproductibil')
        cache_dir = root.director(root.rezolva(os.path.dirname(cache))[0])
        try:
            os.utime(cache_dir, ns=(epoch * 1000000000, epoch * 1000000000))
            os.fsync(cache_dir)
            s = os.fstat(cache_dir)
            if (s.st_atime_ns, s.st_mtime_ns) != (epoch * 1000000000, epoch * 1000000000):
                raise PrecalculRefuzat('Timestamp director cache nereproductibil')
        finally:
            os.close(cache_dir)
        return {'schema':1, 'intrari':len(intrari), 'octeti':len(date),
            'referinte':None if refs is None else len(refs), 'pastreaza_tot':refs is None,
            'sha256':hashlib.sha256(date).hexdigest(), 'source_date_epoch':epoch}
    finally:
        root.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rootfs')
    parser.add_argument('--source-sha256', required=True)
    parser.add_argument('--source-date-epoch', required=True)
    parser.add_argument('--root-owner', action='store_true')
    args = parser.parse_args()
    try:
        print(json.dumps(precalculeaza(args.rootfs, args.source_sha256, args.root_owner,
            args.source_date_epoch), sort_keys=True))
    except (PrecalculRefuzat, OSError, ValueError, AttributeError) as e:
        print('Precomputare referinte refuzata: %s' % e, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
