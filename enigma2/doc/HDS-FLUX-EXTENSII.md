# Fluxuri T2-MI si Abertis adaugate de extensii

Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
SPDX-License-Identifier: GPL-2.0-only

Contract local verificat pe 0.8.1. O extensie poate adauga fluxuri proprii fara sa
modifice catalogul imaginii sau fisierele unei alte extensii. Releul citeste deja
`/etc/enigma2/hdst2mi/manual.json`; nu importa automat `astra.conf`.

Lista JSON are `versiune: 1` si `transpondere`, fiecare cu frecventa in kHz si SR
in simboluri/secunda. Exemplul este sintetic, nu o frecventa activa garantata:

```json
{"versiune":1,"transpondere":[{"pozitie":192,"frecventa":12000000,"pol":"H","sr":27500000,"sistem":"DVB-S2","feeduri":[{"id":"ext_demo_mux1","nume":"Multiplexul extensiei","tip":"t2","fel":"t2mi","pid":4096,"plp":0}]}]}
```

`pozitie` este in zecimi de grad est; vestul se exprima ca 3600 minus valoarea
vestica. Pentru Abertis, `fel` este `abertis`, iar `pid` este PID-ul care poarta
TS-ul interior. Pentru T2-MI in acel TS se adauga `t2mi_pid` si `plp`.
`sid_parinte`, `tsid` si `onid` se completeaza cand purtatorul le cere.

Extensia citeste lista existenta cu `Hds.DabT2.liste.citeste_json(cale, 't2')`,
adauga sau modifica numai intrarile proprii, valideaza rezultatul cu
`verifica_lista(date, 't2')`, apoi il salveaza atomic prin
`salveaza_lista(cale, date_validate)`. Un rezultat de validare gol sau cu erori
nu se salveaza. Nu se suprascrie lista completa cu exemplul de mai sus. La
dezinstalare se scot numai intrarile extensiei. Un prefix propriu in `id` evita
coliziunile; se folosesc numai litere ASCII, cifre, `_`, `-`, maximum 64 caractere.

Din firul principal Enigma2, dupa salvare se cheama
`Hds.DabT2.imagine.controlor_t2().lista(forteaza=True)` pentru a invalida imediat
lista tinuta in memorie, inclusiv la doua scrieri in aceeasi secunda. La urmatoarea
pornire lista este recitita de pe disc. Salvarea nu opreste un flux deja redat.

Fluxul este apoi disponibil prin `http://127.0.0.1:8889/t2/ext_demo_mux1/0` pe
receptor. Pentru utilizarea din browser se pastreaza traseul obisnuit al interfetei
web `http://hdsatelit.local/dabt2`; nu se schimba politica de acces a releului.
Ruta cere tuner compatibil si parametri corecti, apoi foloseste acelasi coordonator
si acelasi releu ca fluxurile din catalog. Inregistrarea locala a datelor nu
confirma receptia RF, descifrarea sau prezenta serviciilor.
