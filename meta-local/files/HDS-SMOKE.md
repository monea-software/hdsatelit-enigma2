# Proba de fum la fiecare imagine

hdsatelit-image mosteneste hds-smoke. Dupa do_image_complete, poarta ruleaza
enigma2 --hds-smoke pe PC nativ si prin qemu-native pe radacina exacta construita.
Acest mod intra inainte de GStreamer, eMain si dispozitivele receptorului.
Porneste Python si bindingurile reale, verifica exporturile, modulele proprii
si XML-ul meniurilor. Nu este un boot de kernel sau o proba DVB.

In configuratia constructiei, HDS_PC_SMOKE_ENIGMA este calea executabilului
Enigma2 al emulatorului PC construit din aceeasi comitere. Revizia scurta din
executabil este comparata cu revizia completa instalata in rootfs de reteta.
Un emulator vechi, lipsa sau cu alte bindinguri refuza constructia.
Nu exista trecere automata peste o proba lipsa.

Langa arhiva modelului apare <arhiva>.hds-smoke.json. El contine SHA256 al
arhivei, radacinii si celor doua executabile, modelul, revizia si rezultatele.
O eroare, timeout, iesire zero fara marcaj sau modificare a radacinii/arhivei
refuza do_image_complete. Un raport bun anterior este invalidat la inceput.

La publicare se verifica din nou, inaintea primei incarcari:

python3 hds-smoke-gate.py --verify --artifact IMAGINE.zip --report IMAGINE.zip.hds-smoke.json --revision SHA40 --model MODEL

Niciun raport rezultat dintr-un executabil simulat in probele unitare nu
este o dovada pentru o imagine publica. Prima constructie completa cu noua
poarta trebuie sa produca ambele executii reale. Nu se foloseste --version
ca inlocuitor al pornirii runtime-ului.
