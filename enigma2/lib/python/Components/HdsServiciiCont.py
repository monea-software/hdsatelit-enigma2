# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Bounded private account storage and HTTP for native service clients."""
import json
import os
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, build_opener
from Components.HdsServiciiRedare import Error, NoRedirect, address


def N_(text):
    return text


def document(raw):
    try:
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError()
        return value
    except (ValueError, UnicodeError):
        raise Error(N_("Serviciul a trimis date într-un format neașteptat.")) from None


class Account:
    def __init__(self, path):
        self.path = path
        self.data = {}
        if os.path.islink(path):
            raise Error(N_("Fișierul contului nu este disponibil."))
        try:
            with open(path, "rb") as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                raise ValueError()
            self.data = document(raw)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, Error):
            raise Error(N_("Fișierul contului nu este disponibil.")) from None

    def save(self, data):
        raw = json.dumps(data).encode("utf-8")
        if len(raw) > 65536:
            raise Error(N_("Fișierul contului este prea mare."))
        folder = os.path.dirname(self.path)
        os.makedirs(folder, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".hds-native-", dir=folder)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.path)
            self.data = data
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def clear(self):
        self.data = {}
        try:
            self.save({})
        except OSError:
            try:
                os.unlink(self.path)
            except FileNotFoundError:
                pass
            except OSError:
                raise Error(N_("Contul este deconectat acum, dar conectarea salvată nu a putut fi ștearsă de pe receptor.")) from None


class Http:
    def request(self, method, url, headers, body=None, limit=4 * 1024 * 1024):
        address(url)
        try:
            response = build_opener(NoRedirect()).open(Request(url, data=body, headers=headers, method=method), timeout=15)
        except HTTPError as error:
            response = error
        except OSError:
            raise Error(N_("Serviciul nu răspunde acum. Încearcă din nou.")) from None
        with response:
            raw = response.read(limit + 1)
            if len(raw) > limit:
                raise Error(N_("Răspunsul serviciului este prea mare."))
            return response.code, raw, dict(response.headers)
