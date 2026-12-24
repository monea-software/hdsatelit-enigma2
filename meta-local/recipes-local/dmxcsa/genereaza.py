"""Regenereaza tabela din raspunsul GitHub API releases/tags/2.0-preview4."""
import json
from pathlib import Path
import re
import sys


def tabel(release):
    if release["tag_name"] != "2.0-preview4":
        raise ValueError("Versiune neasteptata")
    modele = {}
    for asset in release["assets"]:
        nume = asset["name"]
        if not nume.endswith(".ko"):
            continue
        model, kv = re.fullmatch(r"dmxcsa-([a-z0-9_]+)-([0-9][0-9.-]*(?:-noneon)?)\.ko", nume).groups()
        sha = re.fullmatch("sha256:([a-f0-9]{64})", asset["digest"])[1]
        variante = modele.setdefault(model, {})
        if kv in variante:
            raise ValueError(nume)
        variante[kv] = sha
    randuri = ["# OE-Alliance, dmxcsa-modules 2.0-preview4. Generat cu genereaza.py."]
    for model, variante in sorted(modele.items()):
        sume = " ".join(k + ":" + v for k, v in sorted(variante.items()))
        randuri.append(f'DMXCSA_MODULE[{model}] = "{sume}"')
    return "\n".join(randuri) + "\n"


if __name__ == "__main__":
    release = json.loads(Path(sys.argv[1]).read_text("utf8"))
    Path(__file__).with_name("dmxcsa-module.inc").write_text(tabel(release), encoding="utf8", newline="\n")
