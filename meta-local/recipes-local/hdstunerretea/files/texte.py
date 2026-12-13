# -*- coding: utf-8 -*-
"""Textele pluginului HdsTunerRetea in 13 limbi. Facut de Monea Software pentru HD Satelit.

Limba vine din setarea enigma2 (Components.Language). O limba care nu e aici foloseste engleza.
Textele stau in cod, nu in .mo: pachetul nu cere unelte gettext la construire.
"""
from __future__ import unicode_literals

LIMBI = ('ro', 'en', 'de', 'fr', 'es', 'it', 'pt', 'pl', 'nl', 'tr', 'cs', 'hu', 'ru')
IMPLICIT = 'en'

TEXTE = {
    'nume_plugin': {
        'ro': 'Tuner prin rețea', 'en': 'Network tuner', 'de': 'Netzwerk-Tuner', 'fr': 'Tuner réseau',
        'es': 'Sintonizador en red', 'it': 'Tuner di rete', 'pt': 'Sintonizador em rede', 'pl': 'Tuner sieciowy',
        'nl': 'Netwerktuner', 'tr': 'Ağ tuner', 'cs': 'Síťový tuner', 'hu': 'Hálózati tuner',
        'ru': 'Сетевой тюнер'},
    'descriere': {
        'ro': 'Tunerele receptorului folosite de pe PC (HD Satelit)',
        'en': 'Use this receiver\'s tuners from a PC (HD Satelit)',
        'de': 'Tuner dieses Receivers am PC nutzen (HD Satelit)',
        'fr': 'Utiliser les tuners de ce récepteur depuis un PC (HD Satelit)',
        'es': 'Usar los sintonizadores de este receptor desde un PC (HD Satelit)',
        'it': 'Usa i tuner di questo ricevitore da un PC (HD Satelit)',
        'pt': 'Usar os sintonizadores deste recetor a partir de um PC (HD Satelit)',
        'pl': 'Tunery tego odbiornika używane z komputera (HD Satelit)',
        'nl': 'De tuners van deze ontvanger vanaf een pc gebruiken (HD Satelit)',
        'tr': 'Bu alıcının tunerlerini bilgisayardan kullanın (HD Satelit)',
        'cs': 'Tunery tohoto přijímače používané z PC (HD Satelit)',
        'hu': 'A vevő tunereinek használata PC-ről (HD Satelit)',
        'ru': 'Тюнеры этого ресивера с компьютера (HD Satelit)'},
    'server_pornit': {
        'ro': 'Serverul pornit', 'en': 'Server enabled', 'de': 'Server aktiv', 'fr': 'Serveur activé',
        'es': 'Servidor activado', 'it': 'Server attivo', 'pt': 'Servidor ativo', 'pl': 'Serwer włączony',
        'nl': 'Server aan', 'tr': 'Sunucu açık', 'cs': 'Server zapnutý', 'hu': 'Szerver bekapcsolva',
        'ru': 'Сервер включён'},
    'motor_din_retea': {
        'ro': 'Permite reglajul motorului din rețea', 'en': 'Allow motor setup from the network',
        'de': 'Motor-Einstellung über das Netzwerk erlauben', 'fr': 'Autoriser le réglage du moteur par le réseau',
        'es': 'Permitir el ajuste del motor desde la red', 'it': 'Consenti la regolazione del motore dalla rete',
        'pt': 'Permitir o ajuste do motor pela rede', 'pl': 'Zezwalaj na ustawianie silnika przez sieć',
        'nl': 'Motor instellen via het netwerk toestaan', 'tr': 'Motor ayarına ağdan izin ver',
        'cs': 'Povolit nastavení motoru ze sítě', 'hu': 'A motor beállítása a hálózatról engedélyezett',
        'ru': 'Разрешить настройку мотора по сети'},
    'ajutor_motor': {
        'ro': 'Mersul la o poziție și oprirea merg mereu. Fără bifă, PC-ul nu mișcă antena pas cu pas, nu schimbă '
              'limitele și nu memorează poziții.',
        'en': 'Go to position and stop always work. Without this, the PC cannot step the dish, change the limits '
              'or store positions.',
        'de': 'Position anfahren und Stopp gehen immer. Ohne diese Option kann der PC die Antenne nicht schrittweise '
              'bewegen, keine Grenzen ändern und keine Positionen speichern.',
        'fr': 'Aller à une position et arrêter fonctionnent toujours. Sans cette option, le PC ne peut pas déplacer '
              'la parabole pas à pas, changer les limites ni mémoriser des positions.',
        'es': 'Ir a una posición y parar funcionan siempre. Sin esta opción, el PC no puede mover la antena paso a '
              'paso, cambiar los límites ni memorizar posiciones.',
        'it': 'Vai alla posizione e stop funzionano sempre. Senza questa opzione il PC non può muovere la parabola '
              'a passi, cambiare i limiti o memorizzare posizioni.',
        'pt': 'Ir para uma posição e parar funcionam sempre. Sem esta opção, o PC não move a antena passo a passo, '
              'não altera os limites nem memoriza posições.',
        'pl': 'Przejście do pozycji i stop działają zawsze. Bez tej opcji komputer nie przesuwa anteny krokowo, '
              'nie zmienia limitów i nie zapisuje pozycji.',
        'nl': 'Naar positie gaan en stoppen werken altijd. Zonder deze optie kan de pc de schotel niet stapsgewijs '
              'bewegen, geen limieten wijzigen en geen posities opslaan.',
        'tr': 'Konuma gitme ve durdurma her zaman çalışır. Bu seçenek kapalıyken bilgisayar çanağı adım adım '
              'oynatamaz, limitleri değiştiremez ve konum kaydedemez.',
        'cs': 'Přejezd na pozici a zastavení fungují vždy. Bez této volby PC nemůže posouvat anténu po krocích, '
              'měnit limity ani ukládat pozice.',
        'hu': 'A pozícióra állás és a leállítás mindig működik. Enélkül a PC nem léptetheti az antennát, nem '
              'módosíthatja a határokat és nem menthet pozíciót.',
        'ru': 'Переход на позицию и стоп работают всегда. Без этой опции компьютер не может двигать антенну '
              'шагами, менять пределы и запоминать позиции.'},
    'permite_intreruperea': {
        'ro': 'Permite întreruperea vizionării curente', 'en': 'Allow interrupting current viewing',
        'de': 'Unterbrechung der aktuellen Wiedergabe erlauben', 'fr': 'Autoriser l\'interruption du visionnage en cours',
        'es': 'Permitir interrumpir la visualización actual', 'it': 'Consenti di interrompere la visione in corso',
        'pt': 'Permitir interromper a visualização atual', 'pl': 'Zezwalaj na przerwanie bieżącego oglądania',
        'nl': 'Onderbreken van huidige weergave toestaan', 'tr': 'Geçerli izlemeyi kesmeye izin ver',
        'cs': 'Povolit přerušení aktuálního sledování', 'hu': 'A jelenlegi nézés megszakításának engedélyezése',
        'ru': 'Разрешить прерывание текущего просмотра'},
    'ajutor_intreruperea': {
        'ro': 'Implicit oprită: protejează vizionarea, ca până acum -- un tuner ocupat cu televizor live rămâne '
              'refuzat. Dacă se activează, PC-ul poate opri vizionarea curentă (nu și o înregistrare) ca să '
              'împrumute tunerul, exact ca o schimbare de canal de la telecomandă. De folosit doar pe receptoare '
              'de probă, niciodată pe un receptor folosit real.',
        'en': 'Off by default: protects viewing, as before -- a tuner busy with live TV stays refused. If enabled, '
              'the PC can stop the current viewing (never a recording) to borrow the tuner, exactly like changing '
              'the channel from the remote. Use only on test receivers, never on one actually in use.',
        'de': 'Standardmäßig deaktiviert: schützt die Wiedergabe wie bisher -- ein mit Live-TV belegter Tuner bleibt '
              'verweigert. Bei Aktivierung kann der PC die aktuelle Wiedergabe (nie eine Aufnahme) beenden, um den '
              'Tuner zu übernehmen, genau wie ein Kanalwechsel per Fernbedienung. Nur auf Testgeräten verwenden, nie '
              'auf einem wirklich genutzten Receiver.',
        'fr': 'Désactivé par défaut : protège le visionnage, comme avant -- un tuner occupé par la télévision en '
              'direct reste refusé. Si activé, le PC peut arrêter le visionnage en cours (jamais un enregistrement) '
              'pour emprunter le tuner, exactement comme un changement de chaîne depuis la télécommande. À utiliser '
              'uniquement sur des récepteurs de test, jamais sur un récepteur réellement utilisé.',
        'es': 'Desactivado por defecto: protege la visualización, como antes -- un sintonizador ocupado con TV en '
              'directo permanece rechazado. Si se activa, el PC puede detener la visualización actual (nunca una '
              'grabación) para tomar prestado el sintonizador, igual que cambiar de canal con el mando. Úsese solo '
              'en receptores de prueba, nunca en uno realmente en uso.',
        'it': 'Disattivata di default: protegge la visione, come prima -- un tuner occupato dalla TV in diretta '
              'resta rifiutato. Se attivata, il PC può interrompere la visione corrente (mai una registrazione) per '
              'prendere in prestito il tuner, esattamente come cambiare canale dal telecomando. Da usare solo su '
              'ricevitori di prova, mai su un ricevitore realmente in uso.',
        'pt': 'Desativada por predefinição: protege a visualização, como antes -- um sintonizador ocupado com TV em '
              'direto permanece recusado. Se ativada, o PC pode parar a visualização atual (nunca uma gravação) para '
              'pedir emprestado o sintonizador, tal como mudar de canal pelo telecomando. Usar apenas em recetores '
              'de teste, nunca num recetor realmente em uso.',
        'pl': 'Domyślnie wyłączone: chroni oglądanie, jak dotychczas -- tuner zajęty na żywo pozostaje odrzucany. Po '
              'włączeniu komputer może zatrzymać bieżące oglądanie (nigdy nagrywanie), aby pożyczyć tuner, dokładnie '
              'jak zmiana kanału pilotem. Używać tylko na odbiornikach testowych, nigdy na faktycznie używanym.',
        'nl': 'Standaard uit: beschermt het kijken, zoals voorheen -- een tuner die bezet is met live tv blijft '
              'geweigerd. Indien ingeschakeld kan de pc de huidige weergave stoppen (nooit een opname) om de tuner '
              'te lenen, precies als een zenderwissel met de afstandsbediening. Alleen gebruiken op testontvangers, '
              'nooit op een echt gebruikte ontvanger.',
        'tr': 'Varsayılan olarak kapalı: izlemeyi korur, önceki gibi -- canlı yayınla meşgul bir tuner reddedilmeye '
              'devam eder. Etkinleştirilirse, PC tuneri ödünç almak için geçerli izlemeyi durdurabilir (asla '
              'kaydı), tam olarak kumandadan kanal değiştirmek gibi. Yalnızca test alıcılarında kullanın, gerçekten '
              'kullanılan bir alıcıda asla.',
        'cs': 'Ve výchozím nastavení vypnuto: chrání sledování jako dosud -- tuner obsazený živým vysíláním zůstává '
              'odmítnut. Po zapnutí může PC zastavit aktuální sledování (nikdy nahrávání), aby si vypůjčil tuner, '
              'přesně jako přepnutí kanálu dálkovým ovladačem. Používejte jen na testovacích přijímačích, nikdy na '
              'skutečně používaném.',
        'hu': 'Alapértelmezésben kikapcsolva: védi a nézést, mint eddig -- az élő adással foglalt tuner elutasítva '
              'marad. Ha be van kapcsolva, a PC leállíthatja az aktuális nézést (soha a felvételt) a tuner '
              'kölcsönvételéhez, pontosan úgy, mint egy csatornaváltás a távirányítóval. Csak teszt vevőkészüléken '
              'használja, sosem ténylegesen használt vevőn.',
        'ru': 'По умолчанию выключено: защищает просмотр, как и раньше -- тюнер, занятый прямым эфиром, остаётся '
              'отклонённым. При включении ПК может остановить текущий просмотр (никогда запись), чтобы одолжить '
              'тюнер, точно как переключение канала с пульта. Использовать только на тестовых ресиверах, никогда на '
              'реально используемом.'},
    'salveaza': {
        'ro': 'Salvează', 'en': 'Save', 'de': 'Speichern', 'fr': 'Enregistrer', 'es': 'Guardar', 'it': 'Salva',
        'pt': 'Guardar', 'pl': 'Zapisz', 'nl': 'Opslaan', 'tr': 'Kaydet', 'cs': 'Uložit', 'hu': 'Mentés',
        'ru': 'Сохранить'},
    'inchide': {
        'ro': 'Închide', 'en': 'Close', 'de': 'Schließen', 'fr': 'Fermer', 'es': 'Cerrar', 'it': 'Chiudi',
        'pt': 'Fechar', 'pl': 'Zamknij', 'nl': 'Sluiten', 'tr': 'Kapat', 'cs': 'Zavřít', 'hu': 'Bezárás',
        'ru': 'Закрыть'},
    'opreste_legatura': {
        'ro': 'Oprește legătura', 'en': 'Stop the link', 'de': 'Verbindung trennen', 'fr': 'Couper la liaison',
        'es': 'Cortar la conexión', 'it': 'Interrompi il collegamento', 'pt': 'Cortar a ligação',
        'pl': 'Przerwij połączenie', 'nl': 'Verbinding stoppen', 'tr': 'Bağlantıyı kes', 'cs': 'Přerušit spojení',
        'hu': 'Kapcsolat bontása', 'ru': 'Разорвать связь'},
    'sterge_pc': {
        'ro': 'Șterge un PC', 'en': 'Remove a PC', 'de': 'PC entfernen', 'fr': 'Retirer un PC',
        'es': 'Quitar un PC', 'it': 'Rimuovi un PC', 'pt': 'Remover um PC', 'pl': 'Usuń komputer',
        'nl': 'Pc verwijderen', 'tr': 'Bilgisayarı kaldır', 'cs': 'Odebrat PC', 'hu': 'PC törlése',
        'ru': 'Удалить компьютер'},
    'toate_pc': {
        'ro': 'Toate PC-urile', 'en': 'All PCs', 'de': 'Alle PCs', 'fr': 'Tous les PC', 'es': 'Todos los PC',
        'it': 'Tutti i PC', 'pt': 'Todos os PC', 'pl': 'Wszystkie komputery', 'nl': 'Alle pc\'s',
        'tr': 'Tüm bilgisayarlar', 'cs': 'Všechna PC', 'hu': 'Minden PC', 'ru': 'Все компьютеры'},
    'confirma_sterge': {
        'ro': 'Ștergi %(nume)s? Va trebui împerecheat din nou.',
        'en': 'Remove %(nume)s? It will have to be paired again.',
        'de': '%(nume)s entfernen? Er muss danach neu gekoppelt werden.',
        'fr': 'Retirer %(nume)s ? Il faudra de nouveau l\'associer.',
        'es': '¿Quitar %(nume)s? Habrá que emparejarlo de nuevo.',
        'it': 'Rimuovere %(nume)s? Andrà associato di nuovo.',
        'pt': 'Remover %(nume)s? Terá de ser emparelhado de novo.',
        'pl': 'Usunąć %(nume)s? Trzeba go będzie sparować ponownie.',
        'nl': '%(nume)s verwijderen? Hij moet daarna opnieuw gekoppeld worden.',
        'tr': '%(nume)s kaldırılsın mı? Yeniden eşleştirilmesi gerekecek.',
        'cs': 'Odebrat %(nume)s? Bude nutné jej znovu spárovat.',
        'hu': 'Törlöd: %(nume)s? Újra párosítani kell majd.',
        'ru': 'Удалить %(nume)s? Его придётся связать заново.'},
    'stare_oprit': {
        'ro': 'Serverul e oprit.', 'en': 'The server is stopped.', 'de': 'Der Server ist aus.',
        'fr': 'Le serveur est arrêté.', 'es': 'El servidor está parado.', 'it': 'Il server è fermo.',
        'pt': 'O servidor está parado.', 'pl': 'Serwer jest wyłączony.', 'nl': 'De server staat uit.',
        'tr': 'Sunucu kapalı.', 'cs': 'Server je vypnutý.', 'hu': 'A szerver le van állítva.',
        'ru': 'Сервер остановлен.'},
    'stare_pornit': {
        'ro': 'Serverul ascultă pe portul %(port)d.', 'en': 'The server listens on port %(port)d.',
        'de': 'Der Server wartet auf Port %(port)d.', 'fr': 'Le serveur écoute sur le port %(port)d.',
        'es': 'El servidor escucha en el puerto %(port)d.', 'it': 'Il server ascolta sulla porta %(port)d.',
        'pt': 'O servidor escuta na porta %(port)d.', 'pl': 'Serwer nasłuchuje na porcie %(port)d.',
        'nl': 'De server luistert op poort %(port)d.', 'tr': 'Sunucu %(port)d numaralı portu dinliyor.',
        'cs': 'Server naslouchá na portu %(port)d.', 'hu': 'A szerver a(z) %(port)d porton figyel.',
        'ru': 'Сервер слушает порт %(port)d.'},
    'niciun_pc': {
        'ro': 'Niciun PC împerecheat.', 'en': 'No paired PC.', 'de': 'Kein gekoppelter PC.',
        'fr': 'Aucun PC associé.', 'es': 'Ningún PC emparejado.', 'it': 'Nessun PC associato.',
        'pt': 'Nenhum PC emparelhado.', 'pl': 'Brak sparowanych komputerów.', 'nl': 'Geen gekoppelde pc.',
        'tr': 'Eşleştirilmiş bilgisayar yok.', 'cs': 'Žádné spárované PC.', 'hu': 'Nincs párosított PC.',
        'ru': 'Нет связанных компьютеров.'},
    'pc_imperecheate': {
        'ro': 'PC-uri împerecheate:', 'en': 'Paired PCs:', 'de': 'Gekoppelte PCs:', 'fr': 'PC associés :',
        'es': 'PC emparejados:', 'it': 'PC associati:', 'pt': 'PC emparelhados:', 'pl': 'Sparowane komputery:',
        'nl': 'Gekoppelde pc\'s:', 'tr': 'Eşleştirilmiş bilgisayarlar:', 'cs': 'Spárovaná PC:',
        'hu': 'Párosított PC-k:', 'ru': 'Связанные компьютеры:'},
    'tuner_in_retea': {
        'ro': 'Tunerul %(litera)s: folosit de %(nume)s (%(ip)s)', 'en': 'Tuner %(litera)s: used by %(nume)s (%(ip)s)',
        'de': 'Tuner %(litera)s: genutzt von %(nume)s (%(ip)s)',
        'fr': 'Tuner %(litera)s : utilisé par %(nume)s (%(ip)s)',
        'es': 'Sintonizador %(litera)s: en uso por %(nume)s (%(ip)s)',
        'it': 'Tuner %(litera)s: usato da %(nume)s (%(ip)s)',
        'pt': 'Sintonizador %(litera)s: usado por %(nume)s (%(ip)s)',
        'pl': 'Tuner %(litera)s: używany przez %(nume)s (%(ip)s)',
        'nl': 'Tuner %(litera)s: in gebruik door %(nume)s (%(ip)s)',
        'tr': 'Tuner %(litera)s: %(nume)s (%(ip)s) kullanıyor',
        'cs': 'Tuner %(litera)s: používá %(nume)s (%(ip)s)',
        'hu': '%(litera)s tuner: %(nume)s (%(ip)s) használja',
        'ru': 'Тюнер %(litera)s: использует %(nume)s (%(ip)s)'},
    'cod_pin': {
        'ro': 'Cod pentru %(nume)s: %(pin)s', 'en': 'Code for %(nume)s: %(pin)s', 'de': 'Code für %(nume)s: %(pin)s',
        'fr': 'Code pour %(nume)s : %(pin)s', 'es': 'Código para %(nume)s: %(pin)s',
        'it': 'Codice per %(nume)s: %(pin)s', 'pt': 'Código para %(nume)s: %(pin)s',
        'pl': 'Kod dla %(nume)s: %(pin)s', 'nl': 'Code voor %(nume)s: %(pin)s', 'tr': '%(nume)s için kod: %(pin)s',
        'cs': 'Kód pro %(nume)s: %(pin)s', 'hu': 'Kód ehhez: %(nume)s: %(pin)s', 'ru': 'Код для %(nume)s: %(pin)s'},
    'tuner_folosit': {
        'ro': 'Tunerul %(litera)s e folosit de %(nume)s (%(ip)s)',
        'en': 'Tuner %(litera)s is used by %(nume)s (%(ip)s)',
        'de': 'Tuner %(litera)s wird von %(nume)s (%(ip)s) genutzt',
        'fr': 'Le tuner %(litera)s est utilisé par %(nume)s (%(ip)s)',
        'es': 'El sintonizador %(litera)s lo usa %(nume)s (%(ip)s)',
        'it': 'Il tuner %(litera)s è usato da %(nume)s (%(ip)s)',
        'pt': 'O sintonizador %(litera)s está a ser usado por %(nume)s (%(ip)s)',
        'pl': 'Tuner %(litera)s jest używany przez %(nume)s (%(ip)s)',
        'nl': 'Tuner %(litera)s wordt gebruikt door %(nume)s (%(ip)s)',
        'tr': 'Tuner %(litera)s, %(nume)s (%(ip)s) tarafından kullanılıyor',
        'cs': 'Tuner %(litera)s používá %(nume)s (%(ip)s)',
        'hu': 'A(z) %(litera)s tunert %(nume)s (%(ip)s) használja',
        'ru': 'Тюнер %(litera)s использует %(nume)s (%(ip)s)'},
    'tuner_eliberat': {
        'ro': 'Tunerul %(litera)s nu mai e folosit de PC', 'en': 'Tuner %(litera)s is no longer used by the PC',
        'de': 'Tuner %(litera)s wird nicht mehr vom PC genutzt',
        'fr': 'Le tuner %(litera)s n\'est plus utilisé par le PC',
        'es': 'El sintonizador %(litera)s ya no lo usa el PC',
        'it': 'Il tuner %(litera)s non è più usato dal PC',
        'pt': 'O sintonizador %(litera)s já não é usado pelo PC',
        'pl': 'Tuner %(litera)s nie jest już używany przez komputer',
        'nl': 'Tuner %(litera)s wordt niet meer door de pc gebruikt',
        'tr': 'Tuner %(litera)s artık bilgisayar tarafından kullanılmıyor',
        'cs': 'Tuner %(litera)s už PC nepoužívá', 'hu': 'A(z) %(litera)s tunert már nem használja a PC',
        'ru': 'Тюнер %(litera)s больше не используется компьютером'},
    'imperecheat': {
        'ro': '%(nume)s a fost împerecheat', 'en': '%(nume)s has been paired', 'de': '%(nume)s wurde gekoppelt',
        'fr': '%(nume)s a été associé', 'es': '%(nume)s se ha emparejado', 'it': '%(nume)s è stato associato',
        'pt': '%(nume)s foi emparelhado', 'pl': '%(nume)s został sparowany', 'nl': '%(nume)s is gekoppeld',
        'tr': '%(nume)s eşleştirildi', 'cs': '%(nume)s byl spárován', 'hu': '%(nume)s párosítva',
        'ru': '%(nume)s связан'},
    'legatura_oprita': {
        'ro': 'Legătura s-a oprit: tunerele s-au întors la receptor.',
        'en': 'The link is stopped: the tuners are back on the receiver.',
        'de': 'Verbindung getrennt: Die Tuner gehören wieder dem Receiver.',
        'fr': 'Liaison coupée : les tuners sont revenus au récepteur.',
        'es': 'Conexión cortada: los sintonizadores vuelven al receptor.',
        'it': 'Collegamento interrotto: i tuner tornano al ricevitore.',
        'pt': 'Ligação cortada: os sintonizadores voltaram ao recetor.',
        'pl': 'Połączenie przerwane: tunery wróciły do odbiornika.',
        'nl': 'Verbinding gestopt: de tuners zijn terug bij de ontvanger.',
        'tr': 'Bağlantı kesildi: tunerler alıcıya geri döndü.',
        'cs': 'Spojení přerušeno: tunery se vrátily přijímači.',
        'hu': 'Kapcsolat bontva: a tunerek visszakerültek a vevőhöz.',
        'ru': 'Связь разорвана: тюнеры вернулись ресиверу.'},
    'dezactivat': {
        'ro': 'Pluginul s-a oprit singur după o eroare. Detalii în /tmp/hdstunerretea.log.',
        'en': 'The plugin switched itself off after an error. Details in /tmp/hdstunerretea.log.',
        'de': 'Das Plugin hat sich nach einem Fehler abgeschaltet. Details in /tmp/hdstunerretea.log.',
        'fr': 'Le plugin s\'est désactivé après une erreur. Détails dans /tmp/hdstunerretea.log.',
        'es': 'El plugin se desactivó tras un error. Detalles en /tmp/hdstunerretea.log.',
        'it': 'Il plugin si è disattivato dopo un errore. Dettagli in /tmp/hdstunerretea.log.',
        'pt': 'O plugin desligou-se após um erro. Detalhes em /tmp/hdstunerretea.log.',
        'pl': 'Wtyczka wyłączyła się po błędzie. Szczegóły w /tmp/hdstunerretea.log.',
        'nl': 'De plugin heeft zichzelf uitgeschakeld na een fout. Details in /tmp/hdstunerretea.log.',
        'tr': 'Eklenti bir hatadan sonra kendini kapattı. Ayrıntılar /tmp/hdstunerretea.log dosyasında.',
        'cs': 'Plugin se po chybě sám vypnul. Podrobnosti v /tmp/hdstunerretea.log.',
        'hu': 'A bővítmény hiba után kikapcsolt. Részletek: /tmp/hdstunerretea.log.',
        'ru': 'Плагин отключился после ошибки. Подробности в /tmp/hdstunerretea.log.'},
    'sesiuni_8001_rand': {
        'ro': 'Fluxuri pe portul 8001 de la pornirea receptorului: %(sesiuni)d (avertisment la %(avertisment)d, '
              'oprire la %(refuz)d)',
        'en': 'Port 8001 streams since the receiver started: %(sesiuni)d (warning at %(avertisment)d, '
              'stop at %(refuz)d)',
        'de': 'Streams über Port 8001 seit dem Start des Receivers: %(sesiuni)d (Warnung bei %(avertisment)d, '
              'Stopp bei %(refuz)d)',
        'fr': 'Flux sur le port 8001 depuis le démarrage du récepteur : %(sesiuni)d (alerte à %(avertisment)d, '
              'arrêt à %(refuz)d)',
        'es': 'Flujos por el puerto 8001 desde el arranque del receptor: %(sesiuni)d (aviso a %(avertisment)d, '
              'parada a %(refuz)d)',
        'it': 'Flussi sulla porta 8001 dall\'avvio del ricevitore: %(sesiuni)d (avviso a %(avertisment)d, '
              'stop a %(refuz)d)',
        'pt': 'Fluxos pela porta 8001 desde o arranque do recetor: %(sesiuni)d (aviso aos %(avertisment)d, '
              'paragem aos %(refuz)d)',
        'pl': 'Strumienie przez port 8001 od uruchomienia odbiornika: %(sesiuni)d (ostrzeżenie przy '
              '%(avertisment)d, stop przy %(refuz)d)',
        'nl': 'Streams via poort 8001 sinds de ontvanger is gestart: %(sesiuni)d (waarschuwing bij '
              '%(avertisment)d, stop bij %(refuz)d)',
        'tr': 'Alıcı açıldığından beri 8001 portu yayınları: %(sesiuni)d (uyarı %(avertisment)d, '
              'durdurma %(refuz)d)',
        'cs': 'Streamy přes port 8001 od spuštění přijímače: %(sesiuni)d (varování při %(avertisment)d, '
              'zastavení při %(refuz)d)',
        'hu': 'Adatfolyamok a 8001-es porton a vevő indítása óta: %(sesiuni)d (figyelmeztetés: %(avertisment)d, '
              'leállítás: %(refuz)d)',
        'ru': 'Потоков через порт 8001 с запуска ресивера: %(sesiuni)d (предупреждение при %(avertisment)d, '
              'остановка при %(refuz)d)'},
    'sesiuni_8001_multe': {
        'ro': 'Receptorul a dat deja %(sesiuni)d fluxuri pe portul 8001. Pe acest receptor fiecare flux ține ocupată '
              'memorie până la repornirea completă. La %(refuz)d nu mai pornesc fluxuri noi.',
        'en': 'The receiver has already served %(sesiuni)d streams on port 8001. On this receiver each stream keeps '
              'memory busy until a full restart. At %(refuz)d no new streams will start.',
        'de': 'Der Receiver hat schon %(sesiuni)d Streams über Port 8001 geliefert. Auf diesem Receiver bleibt bei '
              'jedem Stream Speicher belegt, bis er komplett neu startet. Ab %(refuz)d starten keine neuen Streams.',
        'fr': 'Le récepteur a déjà fourni %(sesiuni)d flux sur le port 8001. Sur ce récepteur, chaque flux garde de '
              'la mémoire occupée jusqu\'à un redémarrage complet. À %(refuz)d, aucun nouveau flux ne démarre.',
        'es': 'El receptor ya ha dado %(sesiuni)d flujos por el puerto 8001. En este receptor cada flujo deja '
              'memoria ocupada hasta un reinicio completo. A los %(refuz)d no se inician flujos nuevos.',
        'it': 'Il ricevitore ha già fornito %(sesiuni)d flussi sulla porta 8001. Su questo ricevitore ogni flusso '
              'tiene occupata memoria fino a un riavvio completo. A %(refuz)d non partono nuovi flussi.',
        'pt': 'O recetor já forneceu %(sesiuni)d fluxos pela porta 8001. Neste recetor cada fluxo deixa memória '
              'ocupada até um reinício completo. Aos %(refuz)d não começam fluxos novos.',
        'pl': 'Odbiornik dał już %(sesiuni)d strumieni przez port 8001. W tym odbiorniku każdy strumień zajmuje '
              'pamięć aż do pełnego ponownego uruchomienia. Przy %(refuz)d nowe strumienie nie ruszą.',
        'nl': 'De ontvanger heeft al %(sesiuni)d streams via poort 8001 gegeven. Op deze ontvanger houdt elke stream '
              'geheugen bezet tot een volledige herstart. Bij %(refuz)d starten geen nieuwe streams.',
        'tr': 'Alıcı 8001 portundan şimdiden %(sesiuni)d yayın verdi. Bu alıcıda her yayın, tam yeniden başlatmaya '
              'kadar bellek tutar. %(refuz)d sayısında yeni yayın başlamaz.',
        'cs': 'Přijímač už dal %(sesiuni)d streamů přes port 8001. U tohoto přijímače každý stream drží obsazenou '
              'paměť až do úplného restartu. Při %(refuz)d se nové streamy nespustí.',
        'hu': 'A vevő már %(sesiuni)d adatfolyamot adott a 8001-es porton. Ezen a vevőn minden adatfolyam lefoglalt '
              'memóriát hagy a teljes újraindításig. %(refuz)d után nem indul új adatfolyam.',
        'ru': 'Ресивер уже выдал %(sesiuni)d потоков через порт 8001. На этом ресивере каждый поток занимает память '
              'до полной перезагрузки. После %(refuz)d новые потоки не запускаются.'},
    'repornire_completa_necesara': {
        'ro': 'Receptorul trebuie repornit complet (din meniu sau din buton, nu doar interfața). Dacă aveți motor, '
              'așteptați întâi să se oprească antena.',
        'en': 'The receiver needs a full restart (from the menu or the power button, not just the user interface). '
              'If you have a motor, wait until the dish has stopped first.',
        'de': 'Der Receiver muss komplett neu gestartet werden (über das Menü oder die Taste, nicht nur die '
              'Oberfläche). Mit Motor zuerst warten, bis die Antenne steht.',
        'fr': 'Le récepteur doit être redémarré complètement (par le menu ou le bouton, pas seulement l\'interface). '
              'Avec un moteur, attendez d\'abord que la parabole soit arrêtée.',
        'es': 'Hay que reiniciar el receptor por completo (desde el menú o el botón, no solo la interfaz). Si tiene '
              'motor, espere antes a que la antena se pare.',
        'it': 'Il ricevitore va riavviato completamente (dal menu o dal tasto, non solo l\'interfaccia). Con un '
              'motore, aspettate prima che la parabola sia ferma.',
        'pt': 'O recetor tem de ser reiniciado por completo (pelo menu ou pelo botão, não só a interface). Se tiver '
              'motor, espere primeiro que a antena pare.',
        'pl': 'Odbiornik trzeba uruchomić ponownie w całości (z menu lub przyciskiem, nie tylko interfejs). Jeśli '
              'jest silnik, najpierw poczekaj, aż antena się zatrzyma.',
        'nl': 'De ontvanger moet volledig opnieuw starten (via het menu of de knop, niet alleen de interface). Met '
              'een motor eerst wachten tot de schotel stilstaat.',
        'tr': 'Alıcının tamamen yeniden başlatılması gerekiyor (menüden veya düğmeden, yalnızca arayüz değil). '
              'Motor varsa önce çanağın durmasını bekleyin.',
        'cs': 'Přijímač je nutné úplně restartovat (z menu nebo tlačítkem, nejen rozhraní). S motorem nejdřív '
              'počkejte, až se anténa zastaví.',
        'hu': 'A vevőt teljesen újra kell indítani (a menüből vagy a gombbal, nem csak a felületet). Motor esetén '
              'előbb várja meg, hogy az antenna megálljon.',
        'ru': 'Ресивер нужно полностью перезагрузить (из меню или кнопкой, а не только интерфейс). Если есть мотор, '
              'сначала дождитесь остановки антенны.'},
    'autor': {
        'ro': 'Monea Software pentru HD Satelit', 'en': 'Monea Software for HD Satelit',
        'de': 'Monea Software für HD Satelit', 'fr': 'Monea Software pour HD Satelit',
        'es': 'Monea Software para HD Satelit', 'it': 'Monea Software per HD Satelit',
        'pt': 'Monea Software para HD Satelit', 'pl': 'Monea Software dla HD Satelit',
        'nl': 'Monea Software voor HD Satelit', 'tr': 'HD Satelit için Monea Software',
        'cs': 'Monea Software pro HD Satelit', 'hu': 'Monea Software a HD Satelit számára',
        'ru': 'Monea Software для HD Satelit'},
}

_stare = {'fortat': None}


def forteaza_limba(cod):
    _stare['fortat'] = cod


def cod_limba():
    text = _stare['fortat']
    if not text:
        try:
            from Components.Language import language
            text = language.getLanguage() or ''
        except Exception:
            text = ''
    cod = (text or '').replace('-', '_').split('_')[0].lower()
    return cod if cod in LIMBI else IMPLICIT


def text(cheie, argumente=None):
    """Textul in limba enigma2, cu argumentele puse. Nu arunca: la o greseala da cheia."""
    variante = TEXTE.get(cheie)
    if not variante:
        return cheie
    t = variante.get(cod_limba()) or variante.get(IMPLICIT) or cheie
    if argumente:
        try:
            t = t % argumente
        except Exception:
            pass
    return t
