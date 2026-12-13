# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# Numai profilul validat al acestui model poate trage automat filmul.
HDS_SIGLA_ANIMATA_MODELE ?= "{}"
PR:append = ".bla1"
RRECOMMENDS:${PN}:append = " ${HDS_SIGLA_ANIMATA_PACHET}"
RRECOMMENDS:${PN}:hdsflashmic = ""

python __anonymous() {
    import json
    modele = json.loads(d.getVar('HDS_SIGLA_ANIMATA_MODELE'))
    eligibil = any(isinstance(p, dict) and p.get('machine', model) == d.getVar('MACHINE')
                   and p.get('validat') is True for model, p in modele.items())
    eligibil = eligibil and 'hdsflashmic' not in (d.getVar('OVERRIDES') or '').split(':')
    d.setVar('HDS_SIGLA_ANIMATA_PACHET', 'hdsatelit-sigla-animata' if eligibil else '')
}
