# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-2.0-only
# HDS-MARCA: Asistent HD Satelit, 2026

from Screens.Screen import Screen
from Components.ActionMap import ActionMap
from Components.Label import Label
from Components.ScrollLabel import ScrollLabel
from Components.Pixmap import Pixmap
from Components.Sources.StaticText import StaticText
from Components.ConfigList import ConfigListScreen
from Components.config import config, ConfigSelection, ConfigNothing, configfile, getConfigListEntry
from Components.Language import language
from Components.About import about
import unicodedata

try:
    from Components import VideoOutput as VideoOutputModule
except Exception:
    VideoOutputModule = None

# seconds for resolution confirmation (like in Settings > Video): without response it reverts to the previous setting
VIDEO_CONFIRM_SECONDS = 20


def N_(text):
    return text


# Presentation is optional. Changed texts follow common catalogs.
TEXTE_PORNIRE_SIMPLA = {
    "page1_desc": N_("Cu SUS / JOS alegi rândul, cu STÂNGA / DREAPTA sau OK schimbi valoarea.\n"
        "VERDE salvează și deschide meniul principal. ALBASTRU arată funcțiile receptorului."),
    "page1_feature_desc": N_("VERDE termină configurarea. Prezentarea este opțională, pe ALBASTRU.\n\n"
        "Din meniul principal, Scanare caută canalele. Orientarea și setarea antenei te ajută cu antena.\n\n"
        "Funcțiile receptorului se pot citi oricând din Informații, Despre imagine."),
    "page2_help_desc": N_("VERDE sau OK salvează și deschide meniul principal.\n\n"
        "O rezoluție nouă cere întâi proba imaginii. EXIT revine la limbă și rezoluție.\n\n"
        "Prezentarea rămâne disponibilă în Informații, Despre imagine."),
}

# resolution list when video output is missing (tests on PC): same 8 as on a Full HD TV / 4K, in the order from
# Settings > Video, with labels from VideoOutput.modeLabel, and highlighted mode
REZOLUTII_REZERVA = (
    ("2160p50", "2160p 4K UHD 50 Hz"),
    ("2160p", "2160p 4K UHD 60 Hz"),
    ("1080p50", "1080p Full HD 50 Hz"),
    ("1080p", "1080p Full HD 60 Hz"),
    ("1080i50", "1080i Full HD 50 Hz"),
    ("1080i", "1080i Full HD 60 Hz"),
    ("720p50", "720p HD 50 Hz"),
    ("720p", "720p HD 60 Hz"),
)
REZOLUTIE_IMPLICITA = "1080p50"


def cheieSortare(nume):
    """language list key: without diacritics (NFKD, without Mn and Cf categories) and without uppercase, so
    "Čeština" stays next to "Català", not after "Türkçe"; non-Latin scripts remain at the end"""
    descompus = unicodedata.normalize("NFKD", nume)
    return "".join(c for c in descompus if unicodedata.category(c) not in ("Mn", "Cf")).casefold()


# Integrated multilingual dictionary for HD assistant Satelit
# Texts only say what the image is doing now, verified in code. Assistant has two pages, configuration and image
# presentation.
# From 0.2.8 the list on page 2 is no longer here. Main receiver
# functions are a single list, in Components/HdsFunctii.py, translated via po in 13 languages and used the same by
# "About image" and the web interface (see listaFunctii below).
WIZARD_TRANSLATIONS = {
    "ro_RO": {
        "title": "Asistent Configurare HD Satelit",
        "step_counter": "Pagina {0} din {1}",
        "btn_back": "Înapoi",
        "btn_next": "Continuă",
        "btn_finish": "Meniul principal",
        "box_info": "Receptor: {0}\nChipset: {1}\nSistem: HD Satelit\n{2}\nHD Satelit coordonează, Monea Software programează.",
        "page1_title": "Configurare: limba și rezoluția",
        "page1_desc": "Bun venit la noul sistem HD Satelit.\nCu SUS / JOS alegi rândul, cu STÂNGA / DREAPTA sau OK schimbi valoarea.\nApoi apasă butonul VERDE pentru a continua.",
        "entry_lang": "Limbă",
        "entry_video": "Rezoluție video HDMI",
        "page1_help_title": "Limbă și rezoluție",
        "page1_help_desc": "Meniurile și asistentul sunt traduse complet în toate limbile din listă.\n\nLista arată numai rezoluțiile acceptate de televizor. Recomandat: 1080p 50 Hz (Full HD) sau 2160p 50 Hz (4K UHD); canalele din Europa au 50 Hz.\n\nO rezoluție nouă rămâne numai după confirmare; fără răspuns, după 20 de secunde revine cea de dinainte.",
        "page1_feature_title": "DUPĂ CONFIGURARE",
        "page1_feature_desc": "Pagina următoare arată funcțiile principale ale receptorului.\n\nApoi asistentul se închide și se deschide meniul principal al receptorului. Primele în meniu sunt „Scanare” (tasta 1), pentru căutarea canalelor, și „Orientarea și setarea antenei” (tasta 2).\n\nLimba, rezoluția și celelalte setări se pot schimba oricând din meniu.",
        "page2_title": "Funcțiile receptorului HD Satelit",
        "page2_desc": "Funcțiile principale, pe grupe: derulează cu CH+ / CH- sau SUS / JOS.\nVERDE sau OK: asistentul se închide și se deschide meniul principal.\nEXIT: înapoi la limbă și rezoluție.",
        "page2_help_title": "Ce urmează",
        "page2_help_desc": "Setările alese sunt salvate pe receptor.\n\nVERDE sau OK deschide meniul principal. Primele în meniu:\n„Scanare” (tasta 1), pentru căutarea canalelor prin satelit, cablu sau terestru;\n„Orientarea și setarea antenei” (tasta 2).\n\nAsistentul nu mai pornește după aceea; limba și rezoluția se schimbă din meniu.",
    },
    "en_EN": {
        "title": "HD Satelit Setup Wizard",
        "step_counter": "Page {0} of {1}",
        "btn_back": "Back",
        "btn_next": "Continue",
        "btn_finish": "Main menu",
        "box_info": "Receiver: {0}\nChipset: {1}\nSystem: HD Satelit\n{2}\nCoordinated by HD Satelit, programmed by Monea Software.",
        "page1_title": "Setup: language and resolution",
        "page1_desc": "Welcome to the new HD Satelit system.\nUP / DOWN picks the row, LEFT / RIGHT or OK changes the value.\nThen press the GREEN button to continue.",
        "entry_lang": "Language",
        "entry_video": "HDMI video resolution",
        "page1_help_title": "Language and resolution",
        "page1_help_desc": "The menus and the wizard are fully translated into all the languages in the list.\n\nThe list shows only the resolutions your TV accepts. Recommended: 1080p 50 Hz (Full HD) or 2160p 50 Hz (4K UHD); channels in Europe use 50 Hz.\n\nA new resolution stays only after you confirm it; without an answer, the previous one comes back after 20 seconds.",
        "page1_feature_title": "AFTER SETUP",
        "page1_feature_desc": "The next page shows the main features of the receiver.\n\nThen the wizard closes and the main menu of the receiver opens. The first menu entries are “Channel scan” (key 1), to search for channels, and “Dish alignment and setup” (key 2).\n\nThe language, the resolution and the other settings can be changed at any time from the menu.",
        "page2_title": "HD Satelit receiver features",
        "page2_desc": "The main features, by group: scroll with CH+ / CH- or UP / DOWN.\nGREEN or OK: the wizard closes and the main menu opens.\nEXIT: back to language and resolution.",
        "page2_help_title": "What comes next",
        "page2_help_desc": "The chosen settings are saved on the receiver.\n\nGREEN or OK opens the main menu. The first entries:\n“Channel scan” (key 1), to search for satellite, cable or terrestrial channels;\n“Dish alignment and setup” (key 2).\n\nThe wizard does not start again; language and resolution are changed from the menu.",
    },
    "de_DE": {
        "title": "HD Satelit Einrichtungsassistent",
        "step_counter": "Seite {0} von {1}",
        "btn_back": "Zurück",
        "btn_next": "Weiter",
        "btn_finish": "Hauptmenü",
        "box_info": "Receiver: {0}\nChipsatz: {1}\nSystem: HD Satelit\n{2}\nKoordination: HD Satelit, Programmierung: Monea Software.",
        "page1_title": "Einrichtung: Sprache und Auflösung",
        "page1_desc": "Willkommen beim neuen HD Satelit System.\nAUF / AB wählt die Zeile, LINKS / RECHTS oder OK ändert den Wert.\nDann drück die GRÜNE Taste, um weiterzumachen.",
        "entry_lang": "Sprache",
        "entry_video": "HDMI Video-Auflösung",
        "page1_help_title": "Sprache und Auflösung",
        "page1_help_desc": "Die Menüs und der Assistent sind in alle Sprachen der Liste vollständig übersetzt.\n\nDie Liste zeigt nur die Auflösungen, die dein Fernseher annimmt. Empfohlen: 1080p 50 Hz (Full HD) oder 2160p 50 Hz (4K UHD); Sender in Europa senden mit 50 Hz.\n\nEine neue Auflösung bleibt nur nach deiner Bestätigung; ohne Antwort kehrt nach 20 Sekunden die vorherige zurück.",
        "page1_feature_title": "NACH DER EINRICHTUNG",
        "page1_feature_desc": "Die nächste Seite zeigt die wichtigsten Funktionen des Receivers.\n\nDann schließt sich der Assistent und das Hauptmenü des Receivers öffnet sich. Die ersten Einträge im Menü sind „Sendersuche“ (Taste 1), um Sender zu suchen, und „Antenne ausrichten und einstellen“ (Taste 2).\n\nSprache, Auflösung und die anderen Einstellungen lassen sich jederzeit im Menü ändern.",
        "page2_title": "Funktionen des HD Satelit Receivers",
        "page2_desc": "Die wichtigsten Funktionen, nach Gruppen: blättern mit CH+ / CH- oder AUF / AB.\nGRÜN oder OK: der Assistent schließt sich und das Hauptmenü öffnet sich.\nEXIT: zurück zu Sprache und Auflösung.",
        "page2_help_title": "Wie es weitergeht",
        "page2_help_desc": "Die gewählten Einstellungen sind auf dem Receiver gespeichert.\n\nGRÜN oder OK öffnet das Hauptmenü. Die ersten Einträge:\n„Sendersuche“ (Taste 1), um Satelliten-, Kabel- oder terrestrische Sender zu suchen;\n„Antenne ausrichten und einstellen“ (Taste 2).\n\nDer Assistent startet nicht wieder; Sprache und Auflösung änderst du im Menü.",
    },
    "hu_HU": {
        "title": "HD Satelit Beállítási Varázsló",
        "step_counter": "{0}. oldal, összesen {1}",
        "btn_back": "Vissza",
        "btn_next": "Tovább",
        "btn_finish": "Főmenü",
        "box_info": "Vevő: {0}\nLapkakészlet: {1}\nRendszer: HD Satelit\n{2}\nKoordinálás: HD Satelit, programozás: Monea Software.",
        "page1_title": "Beállítás: nyelv és felbontás",
        "page1_desc": "Üdv az új HD Satelit rendszerben.\nA FEL / LE gomb a sort választja, a BAL / JOBB vagy az OK az értéket módosítja.\nA folytatáshoz nyomd meg a ZÖLD gombot.",
        "entry_lang": "Nyelv",
        "entry_video": "HDMI videó felbontás",
        "page1_help_title": "Nyelv és felbontás",
        "page1_help_desc": "A menük és a varázsló a lista minden nyelvére teljesen le vannak fordítva.\n\nA lista csak a tévéd által elfogadott felbontásokat mutatja. Ajánlott: 1080p 50 Hz (Full HD) vagy 2160p 50 Hz (4K UHD); az európai csatornák 50 Hz-esek.\n\nAz új felbontás csak megerősítés után marad meg; válasz nélkül 20 másodperc múlva visszaáll az előző.",
        "page1_feature_title": "A BEÁLLÍTÁS UTÁN",
        "page1_feature_desc": "A következő oldal a vevőkészülék fő funkcióit mutatja.\n\nEzután a varázsló bezárul, és megnyílik a vevőkészülék főmenüje. A menü első pontjai a „Csatornakeresés” (1-es gomb) a csatornák kereséséhez és az „Antenna irányzása és beállítása” (2-es gomb).\n\nA nyelv, a felbontás és a többi beállítás a menüből bármikor módosítható.",
        "page2_title": "A HD Satelit vevőkészülék funkciói",
        "page2_desc": "A fő funkciók, csoportonként: görgetés a CH+ / CH- vagy a FEL / LE gombbal.\nZÖLD vagy OK: a varázsló bezárul, és megnyílik a főmenü.\nEXIT: vissza a nyelvhez és a felbontáshoz.",
        "page2_help_title": "A következő lépés",
        "page2_help_desc": "A választott beállítások el vannak mentve a vevőkészüléken.\n\nA ZÖLD vagy az OK gomb megnyitja a főmenüt. Az első pontok:\n„Csatornakeresés” (1-es gomb) műholdas, kábeles vagy földi csatornák kereséséhez;\n„Antenna irányzása és beállítása” (2-es gomb).\n\nA varázsló nem indul el újra; a nyelvet és a felbontást a menüben módosíthatod.",
    },
    "fr_FR": {
        "title": "Assistant de configuration HD Satelit",
        "step_counter": "Page {0} sur {1}",
        "btn_back": "Retour",
        "btn_next": "Continuer",
        "btn_finish": "Menu principal",
        "box_info": "Récepteur : {0}\nChipset : {1}\nSystème : HD Satelit\n{2}\nCoordination : HD Satelit, programmation : Monea Software.",
        "page1_title": "Configuration : langue et résolution",
        "page1_desc": "Bienvenue dans le nouveau système HD Satelit.\nHAUT / BAS choisit la ligne, GAUCHE / DROITE ou OK change la valeur.\nAppuie ensuite sur le bouton VERT pour continuer.",
        "entry_lang": "Langue",
        "entry_video": "Résolution vidéo HDMI",
        "page1_help_title": "Langue et résolution",
        "page1_help_desc": "Les menus et l'assistant sont entièrement traduits dans toutes les langues de la liste.\n\nLa liste ne montre que les résolutions acceptées par ton téléviseur. Conseillé : 1080p 50 Hz (Full HD) ou 2160p 50 Hz (4K UHD) ; les chaînes en Europe sont en 50 Hz.\n\nUne nouvelle résolution ne reste qu'après confirmation ; sans réponse, la précédente revient après 20 secondes.",
        "page1_feature_title": "APRÈS LA CONFIGURATION",
        "page1_feature_desc": "La page suivante montre les fonctions principales du récepteur.\n\nEnsuite l'assistant se ferme et le menu principal du récepteur s'ouvre. Les premières entrées du menu sont « Recherche de chaînes » (touche 1), pour chercher les chaînes, et « Orientation et réglage de l'antenne » (touche 2).\n\nLa langue, la résolution et les autres réglages se changent à tout moment depuis le menu.",
        "page2_title": "Fonctions du récepteur HD Satelit",
        "page2_desc": "Les fonctions principales, par groupe : fais défiler avec CH+ / CH- ou HAUT / BAS.\nVERT ou OK : l'assistant se ferme et le menu principal s'ouvre.\nEXIT : retour à la langue et à la résolution.",
        "page2_help_title": "La suite",
        "page2_help_desc": "Les réglages choisis sont enregistrés sur le récepteur.\n\nVERT ou OK ouvre le menu principal. Les premières entrées :\n« Recherche de chaînes » (touche 1), pour chercher les chaînes satellite, câble ou terrestres ;\n« Orientation et réglage de l'antenne » (touche 2).\n\nL'assistant ne se relance plus ; la langue et la résolution se changent dans le menu.",
    },
    "es_ES": {
        "title": "Asistente de configuración HD Satelit",
        "step_counter": "Página {0} de {1}",
        "btn_back": "Atrás",
        "btn_next": "Continuar",
        "btn_finish": "Menú principal",
        "box_info": "Receptor: {0}\nChipset: {1}\nSistema: HD Satelit\n{2}\nCoordinación: HD Satelit, programación: Monea Software.",
        "page1_title": "Configuración: idioma y resolución",
        "page1_desc": "Bienvenido al nuevo sistema HD Satelit.\nARRIBA / ABAJO elige la fila, IZQUIERDA / DERECHA u OK cambia el valor.\nLuego pulsa el botón VERDE para continuar.",
        "entry_lang": "Idioma",
        "entry_video": "Resolución de vídeo HDMI",
        "page1_help_title": "Idioma y resolución",
        "page1_help_desc": "Los menús y el asistente están traducidos por completo a todos los idiomas de la lista.\n\nLa lista muestra solo las resoluciones que acepta tu televisor. Recomendado: 1080p 50 Hz (Full HD) o 2160p 50 Hz (4K UHD); los canales en Europa usan 50 Hz.\n\nUna resolución nueva solo se queda tras confirmarla; sin respuesta, a los 20 segundos vuelve la anterior.",
        "page1_feature_title": "DESPUÉS DE LA CONFIGURACIÓN",
        "page1_feature_desc": "La página siguiente muestra las funciones principales del receptor.\n\nLuego el asistente se cierra y se abre el menú principal del receptor. Las primeras entradas del menú son “Búsqueda de canales” (tecla 1), para buscar canales, y “Orientación y ajuste de la antena” (tecla 2).\n\nEl idioma, la resolución y los demás ajustes se pueden cambiar en cualquier momento desde el menú.",
        "page2_title": "Funciones del receptor HD Satelit",
        "page2_desc": "Las funciones principales, por grupos: desplázate con CH+ / CH- o ARRIBA / ABAJO.\nVERDE u OK: el asistente se cierra y se abre el menú principal.\nEXIT: volver al idioma y la resolución.",
        "page2_help_title": "Lo que sigue",
        "page2_help_desc": "Los ajustes elegidos se guardan en el receptor.\n\nVERDE u OK abre el menú principal. Las primeras entradas:\n“Búsqueda de canales” (tecla 1), para buscar canales por satélite, cable o terrestres;\n“Orientación y ajuste de la antena” (tecla 2).\n\nEl asistente no vuelve a arrancar; el idioma y la resolución se cambian desde el menú.",
    },
    "it_IT": {
        "title": "Configurazione guidata HD Satelit",
        "step_counter": "Pagina {0} di {1}",
        "btn_back": "Indietro",
        "btn_next": "Continua",
        "btn_finish": "Menu principale",
        "box_info": "Ricevitore: {0}\nChipset: {1}\nSistema: HD Satelit\n{2}\nCoordinamento: HD Satelit, programmazione: Monea Software.",
        "page1_title": "Configurazione: lingua e risoluzione",
        "page1_desc": "Benvenuto nel nuovo sistema HD Satelit.\nSU / GIÙ sceglie la riga, SINISTRA / DESTRA oppure OK cambia il valore.\nPoi premi il tasto VERDE per continuare.",
        "entry_lang": "Lingua",
        "entry_video": "Risoluzione video HDMI",
        "page1_help_title": "Lingua e risoluzione",
        "page1_help_desc": "I menu e la configurazione guidata sono tradotti completamente in tutte le lingue dell'elenco.\n\nL'elenco mostra solo le risoluzioni accettate dal tuo televisore. Consigliato: 1080p 50 Hz (Full HD) o 2160p 50 Hz (4K UHD); i canali in Europa usano 50 Hz.\n\nUna nuova risoluzione resta solo dopo la conferma; senza risposta, dopo 20 secondi torna quella di prima.",
        "page1_feature_title": "DOPO LA CONFIGURAZIONE",
        "page1_feature_desc": "La pagina successiva mostra le funzioni principali del ricevitore.\n\nPoi la configurazione guidata si chiude e si apre il menu principale del ricevitore. Le prime voci del menu sono “Ricerca canali” (tasto 1), per cercare i canali, e “Puntamento e impostazione dell'antenna” (tasto 2).\n\nLa lingua, la risoluzione e le altre impostazioni si possono cambiare in qualsiasi momento dal menu.",
        "page2_title": "Funzioni del ricevitore HD Satelit",
        "page2_desc": "Le funzioni principali, per gruppi: scorri con CH+ / CH- o SU / GIÙ.\nVERDE oppure OK: la configurazione guidata si chiude e si apre il menu principale.\nEXIT: torna a lingua e risoluzione.",
        "page2_help_title": "Cosa succede dopo",
        "page2_help_desc": "Le impostazioni scelte sono salvate sul ricevitore.\n\nVERDE oppure OK apre il menu principale. Le prime voci:\n“Ricerca canali” (tasto 1), per cercare i canali via satellite, cavo o digitale terrestre;\n“Puntamento e impostazione dell'antenna” (tasto 2).\n\nLa configurazione guidata non riparte più; lingua e risoluzione si cambiano dal menu.",
    },
    "cs_CZ": {
        "title": "Průvodce nastavením HD Satelit",
        "step_counter": "Strana {0} z {1}",
        "btn_back": "Zpět",
        "btn_next": "Pokračovat",
        "btn_finish": "Hlavní nabídka",
        "box_info": "Přijímač: {0}\nČipová sada: {1}\nSystém: HD Satelit\n{2}\nKoordinace: HD Satelit, programování: Monea Software.",
        "page1_title": "Nastavení: jazyk a rozlišení",
        "page1_desc": "Vítej v novém systému HD Satelit.\nNAHORU / DOLŮ vybírá řádek, VLEVO / VPRAVO nebo OK mění hodnotu.\nPak stiskni ZELENÉ tlačítko a pokračuj.",
        "entry_lang": "Jazyk",
        "entry_video": "Rozlišení videa HDMI",
        "page1_help_title": "Jazyk a rozlišení",
        "page1_help_desc": "Nabídky i průvodce jsou úplně přeložené do všech jazyků v seznamu.\n\nSeznam ukazuje jen rozlišení, která tvůj televizor přijímá. Doporučeno: 1080p 50 Hz (Full HD) nebo 2160p 50 Hz (4K UHD); kanály v Evropě vysílají v 50 Hz.\n\nNové rozlišení zůstane jen po potvrzení; bez odpovědi se po 20 sekundách vrátí předchozí.",
        "page1_feature_title": "PO NASTAVENÍ",
        "page1_feature_desc": "Další strana ukazuje hlavní funkce přijímače.\n\nPak se průvodce zavře a otevře se hlavní nabídka přijímače. První položky nabídky jsou „Vyhledávání kanálů“ (tlačítko 1) pro hledání kanálů a „Nasměrování a nastavení antény“ (tlačítko 2).\n\nJazyk, rozlišení a ostatní nastavení můžeš kdykoli změnit v nabídce.",
        "page2_title": "Funkce přijímače HD Satelit",
        "page2_desc": "Hlavní funkce podle skupin: posouvej pomocí CH+ / CH- nebo NAHORU / DOLŮ.\nZELENÉ nebo OK: průvodce se zavře a otevře se hlavní nabídka.\nEXIT: zpět k jazyku a rozlišení.",
        "page2_help_title": "Co bude dál",
        "page2_help_desc": "Zvolená nastavení jsou uložená v přijímači.\n\nZELENÉ nebo OK otevře hlavní nabídku. První položky:\n„Vyhledávání kanálů“ (tlačítko 1) pro hledání satelitních, kabelových nebo pozemních kanálů;\n„Nasměrování a nastavení antény“ (tlačítko 2).\n\nPrůvodce se už znovu nespustí; jazyk a rozlišení změníš v nabídce.",
    },
    "pl_PL": {
        "title": "Kreator konfiguracji HD Satelit",
        "step_counter": "Strona {0} z {1}",
        "btn_back": "Wstecz",
        "btn_next": "Dalej",
        "btn_finish": "Menu główne",
        "box_info": "Odbiornik: {0}\nChipset: {1}\nSystem: HD Satelit\n{2}\nKoordynacja: HD Satelit, programowanie: Monea Software.",
        "page1_title": "Konfiguracja: język i rozdzielczość",
        "page1_desc": "Witaj w nowym systemie HD Satelit.\nGÓRA / DÓŁ wybiera wiersz, LEWO / PRAWO lub OK zmienia wartość.\nPotem naciśnij ZIELONY przycisk, aby kontynuować.",
        "entry_lang": "Język",
        "entry_video": "Rozdzielczość wideo HDMI",
        "page1_help_title": "Język i rozdzielczość",
        "page1_help_desc": "Menu i kreator są w pełni przetłumaczone na wszystkie języki z listy.\n\nLista pokazuje tylko rozdzielczości, które przyjmuje twój telewizor. Zalecane: 1080p 50 Hz (Full HD) lub 2160p 50 Hz (4K UHD); kanały w Europie nadają w 50 Hz.\n\nNowa rozdzielczość zostaje tylko po potwierdzeniu; bez odpowiedzi po 20 sekundach wraca poprzednia.",
        "page1_feature_title": "PO KONFIGURACJI",
        "page1_feature_desc": "Następna strona pokazuje główne funkcje odbiornika.\n\nPotem kreator się zamyka i otwiera się menu główne odbiornika. Pierwsze pozycje menu to „Wyszukiwanie kanałów” (przycisk 1), do szukania kanałów, i „Ustawianie i konfiguracja anteny” (przycisk 2).\n\nJęzyk, rozdzielczość i pozostałe ustawienia możesz zmienić w każdej chwili w menu.",
        "page2_title": "Funkcje odbiornika HD Satelit",
        "page2_desc": "Główne funkcje, według grup: przewijaj przyciskami CH+ / CH- lub GÓRA / DÓŁ.\nZIELONY lub OK: kreator się zamyka i otwiera się menu główne.\nEXIT: powrót do języka i rozdzielczości.",
        "page2_help_title": "Co dalej",
        "page2_help_desc": "Wybrane ustawienia są zapisane w odbiorniku.\n\nZIELONY lub OK otwiera menu główne. Pierwsze pozycje:\n„Wyszukiwanie kanałów” (przycisk 1), do szukania kanałów satelitarnych, kablowych lub naziemnych;\n„Ustawianie i konfiguracja anteny” (przycisk 2).\n\nKreator nie uruchomi się ponownie; język i rozdzielczość zmieniasz w menu.",
    },
    "pt_PT": {
        "title": "Assistente de configuração HD Satelit",
        "step_counter": "Página {0} de {1}",
        "btn_back": "Voltar",
        "btn_next": "Continuar",
        "btn_finish": "Menu principal",
        "box_info": "Recetor: {0}\nChipset: {1}\nSistema: HD Satelit\n{2}\nCoordenação: HD Satelit, programação: Monea Software.",
        "page1_title": "Configuração: idioma e resolução",
        "page1_desc": "Bem-vindo ao novo sistema HD Satelit.\nCIMA / BAIXO escolhe a linha, ESQUERDA / DIREITA ou OK muda o valor.\nDepois carrega no botão VERDE para continuar.",
        "entry_lang": "Idioma",
        "entry_video": "Resolução de vídeo HDMI",
        "page1_help_title": "Idioma e resolução",
        "page1_help_desc": "Os menus e o assistente estão totalmente traduzidos em todos os idiomas da lista.\n\nA lista mostra só as resoluções que o teu televisor aceita. Recomendado: 1080p 50 Hz (Full HD) ou 2160p 50 Hz (4K UHD); os canais na Europa usam 50 Hz.\n\nUma resolução nova só fica depois de a confirmares; sem resposta, ao fim de 20 segundos volta a anterior.",
        "page1_feature_title": "DEPOIS DA CONFIGURAÇÃO",
        "page1_feature_desc": "A página seguinte mostra as principais funções do recetor.\n\nDepois o assistente fecha-se e abre-se o menu principal do recetor. As primeiras entradas do menu são “Procura de canais” (tecla 1), para procurar canais, e “Orientação e configuração da antena” (tecla 2).\n\nO idioma, a resolução e as outras definições podem ser mudados a qualquer momento no menu.",
        "page2_title": "Funções do recetor HD Satelit",
        "page2_desc": "As funções principais, por grupos: percorre com CH+ / CH- ou CIMA / BAIXO.\nVERDE ou OK: o assistente fecha-se e abre-se o menu principal.\nEXIT: volta ao idioma e à resolução.",
        "page2_help_title": "O que vem a seguir",
        "page2_help_desc": "As definições escolhidas ficam guardadas no recetor.\n\nVERDE ou OK abre o menu principal. As primeiras entradas:\n“Procura de canais” (tecla 1), para procurar canais por satélite, cabo ou terrestres;\n“Orientação e configuração da antena” (tecla 2).\n\nO assistente não volta a arrancar; o idioma e a resolução mudam-se no menu.",
    },
    "nl_NL": {
        "title": "Installatiewizard HD Satelit",
        "step_counter": "Pagina {0} van {1}",
        "btn_back": "Terug",
        "btn_next": "Verder",
        "btn_finish": "Hoofdmenu",
        "box_info": "Ontvanger: {0}\nChipset: {1}\nSysteem: HD Satelit\n{2}\nCoördinatie: HD Satelit, programmering: Monea Software.",
        "page1_title": "Instellen: taal en resolutie",
        "page1_desc": "Welkom bij het nieuwe HD Satelit-systeem.\nOMHOOG / OMLAAG kiest de regel, LINKS / RECHTS of OK verandert de waarde.\nDruk daarna op de GROENE knop om verder te gaan.",
        "entry_lang": "Taal",
        "entry_video": "HDMI-videoresolutie",
        "page1_help_title": "Taal en resolutie",
        "page1_help_desc": "De menu's en de wizard zijn volledig vertaald in alle talen van de lijst.\n\nDe lijst toont alleen de resoluties die je tv aanvaardt. Aanbevolen: 1080p 50 Hz (Full HD) of 2160p 50 Hz (4K UHD); zenders in Europa gebruiken 50 Hz.\n\nEen nieuwe resolutie blijft alleen na bevestiging; zonder antwoord komt na 20 seconden de vorige terug.",
        "page1_feature_title": "NA HET INSTELLEN",
        "page1_feature_desc": "De volgende pagina toont de belangrijkste functies van de ontvanger.\n\nDaarna sluit de wizard en opent het hoofdmenu van de ontvanger. De eerste menu-items zijn “Kanalen zoeken” (toets 1), om zenders te zoeken, en “Schotel richten en instellen” (toets 2).\n\nTaal, resolutie en de andere instellingen kun je altijd in het menu wijzigen.",
        "page2_title": "Functies van de HD Satelit-ontvanger",
        "page2_desc": "De belangrijkste functies, per groep: scrol met CH+ / CH- of OMHOOG / OMLAAG.\nGROEN of OK: de wizard sluit en het hoofdmenu opent.\nEXIT: terug naar taal en resolutie.",
        "page2_help_title": "Wat er nu komt",
        "page2_help_desc": "De gekozen instellingen zijn op de ontvanger opgeslagen.\n\nGROEN of OK opent het hoofdmenu. De eerste items:\n“Kanalen zoeken” (toets 1), om satelliet-, kabel- of antennezenders te zoeken;\n“Schotel richten en instellen” (toets 2).\n\nDe wizard start niet opnieuw; taal en resolutie wijzig je in het menu.",
    },
    "ru_RU": {
        "title": "Мастер настройки HD Satelit",
        "step_counter": "Страница {0} из {1}",
        "btn_back": "Назад",
        "btn_next": "Далее",
        "btn_finish": "Главное меню",
        "box_info": "Ресивер: {0}\nЧипсет: {1}\nСистема: HD Satelit\n{2}\nКоординация: HD Satelit, программирование: Monea Software.",
        "page1_title": "Настройка: язык и разрешение",
        "page1_desc": "Добро пожаловать в новую систему HD Satelit.\nВВЕРХ / ВНИЗ выбирает строку, ВЛЕВО / ВПРАВО или OK меняет значение.\nПотом нажми ЗЕЛЁНУЮ кнопку, чтобы продолжить.",
        "entry_lang": "Язык",
        "entry_video": "Разрешение видео HDMI",
        "page1_help_title": "Язык и разрешение",
        "page1_help_desc": "Меню и мастер полностью переведены на все языки из списка.\n\nВ списке только разрешения, которые принимает твой телевизор. Рекомендуется: 1080p 50 Гц (Full HD) или 2160p 50 Гц (4K UHD); каналы в Европе вещают с частотой 50 Гц.\n\nНовое разрешение остаётся только после подтверждения; без ответа через 20 секунд вернётся прежнее.",
        "page1_feature_title": "ПОСЛЕ НАСТРОЙКИ",
        "page1_feature_desc": "На следующей странице показаны основные функции ресивера.\n\nПотом мастер закроется и откроется главное меню ресивера. Первые пункты меню: «Поиск каналов» (кнопка 1), для поиска каналов, и «Наведение и настройка антенны» (кнопка 2).\n\nЯзык, разрешение и другие настройки можно в любой момент изменить в меню.",
        "page2_title": "Функции ресивера HD Satelit",
        "page2_desc": "Основные функции по группам: листай кнопками CH+ / CH- или ВВЕРХ / ВНИЗ.\nЗЕЛЁНАЯ или OK: мастер закроется и откроется главное меню.\nEXIT: назад к языку и разрешению.",
        "page2_help_title": "Что дальше",
        "page2_help_desc": "Выбранные настройки сохранены на ресивере.\n\nЗЕЛЁНАЯ или OK открывает главное меню. Первые пункты:\n«Поиск каналов» (кнопка 1), для поиска спутниковых, кабельных или эфирных каналов;\n«Наведение и настройка антенны» (кнопка 2).\n\nМастер больше не запускается; язык и разрешение меняются в меню.",
    },
    "tr_TR": {
        "title": "HD Satelit Kurulum Sihirbazı",
        "step_counter": "Sayfa {0} / {1}",
        "btn_back": "Geri",
        "btn_next": "Devam",
        "btn_finish": "Ana menü",
        "box_info": "Alıcı: {0}\nYonga seti: {1}\nSistem: HD Satelit\n{2}\nKoordinasyon: HD Satelit, programlama: Monea Software.",
        "page1_title": "Kurulum: dil ve çözünürlük",
        "page1_desc": "Yeni HD Satelit sistemine hoş geldin.\nYUKARI / AŞAĞI satırı seçer, SOL / SAĞ veya OK değeri değiştirir.\nSonra devam etmek için YEŞİL tuşa bas.",
        "entry_lang": "Dil",
        "entry_video": "HDMI video çözünürlüğü",
        "page1_help_title": "Dil ve çözünürlük",
        "page1_help_desc": "Menüler ve sihirbaz listedeki tüm dillere tamamen çevrildi.\n\nListe yalnızca televizyonunun kabul ettiği çözünürlükleri gösterir. Önerilen: 1080p 50 Hz (Full HD) veya 2160p 50 Hz (4K UHD); Avrupa'daki kanallar 50 Hz kullanır.\n\nYeni çözünürlük yalnızca onayladıktan sonra kalır; yanıt yoksa 20 saniye sonra öncekine döner.",
        "page1_feature_title": "KURULUMDAN SONRA",
        "page1_feature_desc": "Sonraki sayfa alıcının ana işlevlerini gösterir.\n\nArdından sihirbaz kapanır ve alıcının ana menüsü açılır. Menünün ilk girişleri, kanal aramak için “Kanal Arama” (1 tuşu) ve “Anten yönlendirme ve ayarları” (2 tuşu).\n\nDil, çözünürlük ve diğer ayarlar menüden istediğin zaman değiştirilebilir.",
        "page2_title": "HD Satelit alıcısının işlevleri",
        "page2_desc": "Ana işlevler, gruplara göre: CH+ / CH- veya YUKARI / AŞAĞI ile kaydır.\nYEŞİL veya OK: sihirbaz kapanır ve ana menü açılır.\nEXIT: dil ve çözünürlüğe geri dön.",
        "page2_help_title": "Sırada ne var",
        "page2_help_desc": "Seçilen ayarlar alıcıya kaydedildi.\n\nYEŞİL veya OK ana menüyü açar. İlk girişler:\n“Kanal Arama” (1 tuşu), uydu, kablo veya karasal kanalları aramak için;\n“Anten yönlendirme ve ayarları” (2 tuşu).\n\nSihirbaz bir daha başlamaz; dili ve çözünürlüğü menüden değiştirirsin.",
    },
    "sk_SK": {
        "title": "Sprievodca nastavením HD Satelit",
        "step_counter": "Strana {0} z {1}",
        "btn_back": "Späť",
        "btn_next": "Pokračovať",
        "btn_finish": "Hlavné menu",
        "box_info": "Prijímač: {0}\nČipset: {1}\nSystém: HD Satelit\n{2}\nKoordinuje HD Satelit, programuje Monea Software.",
        "page1_title": "Nastavenie: jazyk a rozlíšenie",
        "page1_desc": "Vitaj v novom systéme HD Satelit.\nHORE / DOLE vyberáš riadok, VĽAVO / VPRAVO alebo OK meníš hodnotu.\nPotom stlač ZELENÉ tlačidlo a pokračuj.",
        "entry_lang": "Jazyk",
        "entry_video": "Rozlíšenie videa HDMI",
        "page1_help_title": "Jazyk a rozlíšenie",
        "page1_help_desc": "Ponuky aj sprievodca sú úplne preložené do všetkých jazykov v zozname.\n\nZoznam ukazuje iba rozlíšenia, ktoré tvoj televízor prijíma. Odporúčané: 1080p 50 Hz (Full HD) alebo 2160p 50 Hz (4K UHD); kanály v Európe vysielajú v 50 Hz.\n\nNové rozlíšenie zostane iba po potvrdení; bez odpovede sa po 20 sekundách vráti predchádzajúce.",
        "page1_feature_title": "PO NASTAVENÍ",
        "page1_feature_desc": "Ďalšia strana ukazuje hlavné funkcie prijímača.\n\nPotom sa sprievodca zatvorí a otvorí sa hlavné menu prijímača. Prvé v menu sú „Vyhľadávanie kanálov“ (tlačidlo 1) na hľadanie kanálov a „Nasmerovanie a nastavenie antény“ (tlačidlo 2).\n\nJazyk, rozlíšenie a ostatné nastavenia môžeš kedykoľvek zmeniť v menu.",
        "page2_title": "Funkcie prijímača HD Satelit",
        "page2_desc": "Hlavné funkcie podľa skupín: posúvaj pomocou CH+ / CH- alebo HORE / DOLE.\nZELENÉ alebo OK: sprievodca sa zatvorí a otvorí sa hlavné menu.\nEXIT: späť na jazyk a rozlíšenie.",
        "page2_help_title": "Čo nasleduje",
        "page2_help_desc": "Zvolené nastavenia sú uložené v prijímači.\n\nZELENÉ alebo OK otvorí hlavné menu. Prvé položky:\n„Vyhľadávanie kanálov“ (tlačidlo 1) na hľadanie satelitných, káblových alebo terestriálnych kanálov;\n„Nasmerovanie a nastavenie antény“ (tlačidlo 2).\n\nSprievodca sa už znova nespustí; jazyk a rozlíšenie sa menia v menu.",
    },
    "hr_HR": {
        "title": "Čarobnjak za postavljanje HD Satelit",
        "step_counter": "Stranica {0} od {1}",
        "btn_back": "Natrag",
        "btn_next": "Nastavi",
        "btn_finish": "Glavni izbornik",
        "box_info": "Prijamnik: {0}\nČipset: {1}\nSustav: HD Satelit\n{2}\nKoordinira HD Satelit, programira Monea Software.",
        "page1_title": "Postavljanje: jezik i rezolucija",
        "page1_desc": "Dobro došao u novi sustav HD Satelit.\nGORE / DOLJE biraš redak, LIJEVO / DESNO ili OK mijenjaš vrijednost.\nZatim pritisni ZELENU tipku za nastavak.",
        "entry_lang": "Jezik",
        "entry_video": "HDMI rezolucija videa",
        "page1_help_title": "Jezik i rezolucija",
        "page1_help_desc": "Izbornici i čarobnjak potpuno su prevedeni na sve jezike s popisa.\n\nPopis prikazuje samo rezolucije koje tvoj televizor prihvaća. Preporučeno: 1080p 50 Hz (Full HD) ili 2160p 50 Hz (4K UHD); kanali u Europi koriste 50 Hz.\n\nNova rezolucija ostaje samo nakon potvrde; bez odgovora, nakon 20 sekundi vraća se prethodna.",
        "page1_feature_title": "NAKON POSTAVLJANJA",
        "page1_feature_desc": "Sljedeća stranica prikazuje glavne funkcije prijamnika.\n\nZatim se čarobnjak zatvara i otvara se glavni izbornik prijamnika. Prve stavke izbornika su „Pretraživanje kanala” (tipka 1), za traženje kanala, i „Usmjeravanje i postavljanje antene” (tipka 2).\n\nJezik, rezoluciju i ostale postavke možeš promijeniti bilo kada iz izbornika.",
        "page2_title": "Funkcije prijamnika HD Satelit",
        "page2_desc": "Glavne funkcije, po skupinama: pomiči se s CH+ / CH- ili GORE / DOLJE.\nZELENA ili OK: čarobnjak se zatvara i otvara se glavni izbornik.\nEXIT: natrag na jezik i rezoluciju.",
        "page2_help_title": "Što slijedi",
        "page2_help_desc": "Odabrane postavke spremljene su na prijamniku.\n\nZELENA ili OK otvara glavni izbornik. Prve stavke:\n„Pretraživanje kanala” (tipka 1), za traženje satelitskih, kabelskih ili zemaljskih kanala;\n„Usmjeravanje i postavljanje antene” (tipka 2).\n\nČarobnjak se više ne pokreće; jezik i rezolucija mijenjaju se iz izbornika.",
    },
    "sr_YU": {
        "title": "Čarobnjak za podešavanje HD Satelit",
        "step_counter": "Strana {0} od {1}",
        "btn_back": "Nazad",
        "btn_next": "Nastavi",
        "btn_finish": "Glavni meni",
        "box_info": "Prijemnik: {0}\nČipset: {1}\nSistem: HD Satelit\n{2}\nKoordinira HD Satelit, programira Monea Software.",
        "page1_title": "Podešavanje: jezik i rezolucija",
        "page1_desc": "Dobro došao u novi sistem HD Satelit.\nGORE / DOLE biraš red, LEVO / DESNO ili OK menjaš vrednost.\nZatim pritisni ZELENO dugme da nastaviš.",
        "entry_lang": "Jezik",
        "entry_video": "HDMI rezolucija videa",
        "page1_help_title": "Jezik i rezolucija",
        "page1_help_desc": "Meniji i čarobnjak su potpuno prevedeni na sve jezike sa liste.\n\nLista prikazuje samo rezolucije koje tvoj televizor prihvata. Preporučeno: 1080p 50 Hz (Full HD) ili 2160p 50 Hz (4K UHD); kanali u Evropi koriste 50 Hz.\n\nNova rezolucija ostaje samo posle potvrde; bez odgovora, posle 20 sekundi vraća se prethodna.",
        "page1_feature_title": "POSLE PODEŠAVANJA",
        "page1_feature_desc": "Sledeća strana prikazuje glavne funkcije prijemnika.\n\nZatim se čarobnjak zatvara i otvara se glavni meni prijemnika. Prve stavke menija su „Pretraga kanala” (taster 1), za traženje kanala, i „Usmeravanje i podešavanje antene” (taster 2).\n\nJezik, rezoluciju i ostala podešavanja možeš da promeniš bilo kada iz menija.",
        "page2_title": "Funkcije prijemnika HD Satelit",
        "page2_desc": "Glavne funkcije, po grupama: pomeraj se sa CH+ / CH- ili GORE / DOLE.\nZELENO ili OK: čarobnjak se zatvara i otvara se glavni meni.\nEXIT: nazad na jezik i rezoluciju.",
        "page2_help_title": "Šta sledi",
        "page2_help_desc": "Izabrana podešavanja su sačuvana na prijemniku.\n\nZELENO ili OK otvara glavni meni. Prve stavke:\n„Pretraga kanala” (taster 1), za traženje satelitskih, kablovskih ili zemaljskih kanala;\n„Usmeravanje i podešavanje antene” (taster 2).\n\nČarobnjak se više ne pokreće; jezik i rezolucija se menjaju iz menija.",
    },
    "sl_SI": {
        "title": "Čarovnik za nastavitev HD Satelit",
        "step_counter": "Stran {0} od {1}",
        "btn_back": "Nazaj",
        "btn_next": "Nadaljuj",
        "btn_finish": "Glavni meni",
        "box_info": "Sprejemnik: {0}\nČipovje: {1}\nSistem: HD Satelit\n{2}\nKoordinira HD Satelit, programira Monea Software.",
        "page1_title": "Nastavitev: jezik in ločljivost",
        "page1_desc": "Dobrodošel v novem sistemu HD Satelit.\nGOR / DOL izbereš vrstico, LEVO / DESNO ali OK spremeniš vrednost.\nNato pritisni ZELENI gumb za nadaljevanje.",
        "entry_lang": "Jezik",
        "entry_video": "Ločljivost videa HDMI",
        "page1_help_title": "Jezik in ločljivost",
        "page1_help_desc": "Meniji in čarovnik so v celoti prevedeni v vse jezike s seznama.\n\nSeznam prikazuje samo ločljivosti, ki jih tvoj televizor sprejme. Priporočeno: 1080p 50 Hz (Full HD) ali 2160p 50 Hz (4K UHD); kanali v Evropi uporabljajo 50 Hz.\n\nNova ločljivost ostane samo po potrditvi; brez odgovora se po 20 sekundah vrne prejšnja.",
        "page1_feature_title": "PO NASTAVITVI",
        "page1_feature_desc": "Naslednja stran prikazuje glavne funkcije sprejemnika.\n\nNato se čarovnik zapre in odpre se glavni meni sprejemnika. Prvi v meniju sta „Iskanje kanalov” (tipka 1), za iskanje kanalov, in „Usmerjanje in nastavitev antene” (tipka 2).\n\nJezik, ločljivost in druge nastavitve lahko kadar koli spremeniš v meniju.",
        "page2_title": "Funkcije sprejemnika HD Satelit",
        "page2_desc": "Glavne funkcije po skupinah: premikaj se s CH+ / CH- ali GOR / DOL.\nZELENI ali OK: čarovnik se zapre in odpre se glavni meni.\nEXIT: nazaj na jezik in ločljivost.",
        "page2_help_title": "Kaj sledi",
        "page2_help_desc": "Izbrane nastavitve so shranjene na sprejemniku.\n\nZELENI ali OK odpre glavni meni. Prvi vnosi:\n„Iskanje kanalov” (tipka 1), za iskanje satelitskih, kabelskih ali prizemnih kanalov;\n„Usmerjanje in nastavitev antene” (tipka 2).\n\nČarovnik se ne zažene več; jezik in ločljivost spremeniš v meniju.",
    },
    "el_GR": {
        "title": "Οδηγός ρύθμισης HD Satelit",
        "step_counter": "Σελίδα {0} από {1}",
        "btn_back": "Πίσω",
        "btn_next": "Συνέχεια",
        "btn_finish": "Κύριο μενού",
        "box_info": "Δέκτης: {0}\nChipset: {1}\nΣύστημα: HD Satelit\n{2}\nΣυντονισμός HD Satelit, προγραμματισμός Monea Software.",
        "page1_title": "Ρύθμιση: γλώσσα και ανάλυση",
        "page1_desc": "Καλώς ήρθες στο νέο σύστημα HD Satelit.\nΜε ΠΑΝΩ / ΚΑΤΩ διαλέγεις τη γραμμή, με ΑΡΙΣΤΕΡΑ / ΔΕΞΙΑ ή OK αλλάζεις την τιμή.\nΜετά πάτησε το ΠΡΑΣΙΝΟ κουμπί για να συνεχίσεις.",
        "entry_lang": "Γλώσσα",
        "entry_video": "Ανάλυση βίντεο HDMI",
        "page1_help_title": "Γλώσσα και ανάλυση",
        "page1_help_desc": "Τα μενού και ο οδηγός είναι πλήρως μεταφρασμένα σε όλες τις γλώσσες της λίστας.\n\nΗ λίστα δείχνει μόνο τις αναλύσεις που δέχεται η τηλεόρασή σου. Προτείνεται: 1080p 50 Hz (Full HD) ή 2160p 50 Hz (4K UHD)· τα κανάλια στην Ευρώπη έχουν 50 Hz.\n\nΜια νέα ανάλυση μένει μόνο αφού την επιβεβαιώσεις· χωρίς απάντηση, μετά από 20 δευτερόλεπτα επιστρέφει η προηγούμενη.",
        "page1_feature_title": "ΜΕΤΑ ΤΗ ΡΥΘΜΙΣΗ",
        "page1_feature_desc": "Η επόμενη σελίδα δείχνει τις κύριες λειτουργίες του δέκτη.\n\nΜετά ο οδηγός κλείνει και ανοίγει το κύριο μενού του δέκτη. Πρώτα στο μενού είναι «Αναζήτηση καναλιών» (πλήκτρο 1), για να βρεις κανάλια, και «Στόχευση και ρύθμιση κεραίας» (πλήκτρο 2).\n\nΗ γλώσσα, η ανάλυση και οι άλλες ρυθμίσεις αλλάζουν οποτεδήποτε από το μενού.",
        "page2_title": "Λειτουργίες του δέκτη HD Satelit",
        "page2_desc": "Οι κύριες λειτουργίες, ανά ομάδα: κύλιση με CH+ / CH- ή ΠΑΝΩ / ΚΑΤΩ.\nΠΡΑΣΙΝΟ ή OK: ο οδηγός κλείνει και ανοίγει το κύριο μενού.\nEXIT: πίσω στη γλώσσα και την ανάλυση.",
        "page2_help_title": "Τι ακολουθεί",
        "page2_help_desc": "Οι ρυθμίσεις που διάλεξες αποθηκεύτηκαν στον δέκτη.\n\nΤο ΠΡΑΣΙΝΟ ή το OK ανοίγει το κύριο μενού. Τα πρώτα στοιχεία:\n«Αναζήτηση καναλιών» (πλήκτρο 1), για δορυφορικά, καλωδιακά ή επίγεια κανάλια·\n«Στόχευση και ρύθμιση κεραίας» (πλήκτρο 2).\n\nΟ οδηγός δεν ξεκινά ξανά· η γλώσσα και η ανάλυση αλλάζουν από το μενού.",
    },
    "sv_SE": {
        "title": "Installationsguide för HD Satelit",
        "step_counter": "Sida {0} av {1}",
        "btn_back": "Tillbaka",
        "btn_next": "Fortsätt",
        "btn_finish": "Huvudmeny",
        "box_info": "Mottagare: {0}\nKretsuppsättning: {1}\nSystem: HD Satelit\n{2}\nSamordnat av HD Satelit, programmerat av Monea Software.",
        "page1_title": "Inställning: språk och upplösning",
        "page1_desc": "Välkommen till det nya systemet HD Satelit.\nUPP / NER väljer rad, VÄNSTER / HÖGER eller OK ändrar värdet.\nTryck sedan på den GRÖNA knappen för att fortsätta.",
        "entry_lang": "Språk",
        "entry_video": "HDMI-videoupplösning",
        "page1_help_title": "Språk och upplösning",
        "page1_help_desc": "Menyerna och guiden är helt översatta till alla språk i listan.\n\nListan visar bara de upplösningar som din tv godtar. Rekommenderat: 1080p 50 Hz (Full HD) eller 2160p 50 Hz (4K UHD); kanaler i Europa använder 50 Hz.\n\nEn ny upplösning stannar bara när du har bekräftat den; utan svar kommer den förra tillbaka efter 20 sekunder.",
        "page1_feature_title": "EFTER INSTÄLLNINGEN",
        "page1_feature_desc": "Nästa sida visar mottagarens viktigaste funktioner.\n\nSedan stängs guiden och mottagarens huvudmeny öppnas. Först i menyn finns ”Kanalsökning” (knapp 1), för att söka kanaler, och ”Parabolens riktning och inställning” (knapp 2).\n\nSpråk, upplösning och övriga inställningar kan ändras när som helst i menyn.",
        "page2_title": "Funktioner i mottagaren HD Satelit",
        "page2_desc": "De viktigaste funktionerna, i grupper: bläddra med CH+ / CH- eller UPP / NER.\nGRÖN eller OK: guiden stängs och huvudmenyn öppnas.\nEXIT: tillbaka till språk och upplösning.",
        "page2_help_title": "Vad händer sedan",
        "page2_help_desc": "De valda inställningarna sparas i mottagaren.\n\nGRÖN eller OK öppnar huvudmenyn. De första raderna:\n”Kanalsökning” (knapp 1), för att söka satellit-, kabel- eller marksända kanaler;\n”Parabolens riktning och inställning” (knapp 2).\n\nGuiden startar inte igen; språk och upplösning ändras i menyn.",
    },
    "da_DK": {
        "title": "Opsætningsguide til HD Satelit",
        "step_counter": "Side {0} af {1}",
        "btn_back": "Tilbage",
        "btn_next": "Fortsæt",
        "btn_finish": "Hovedmenu",
        "box_info": "Modtager: {0}\nChipsæt: {1}\nSystem: HD Satelit\n{2}\nKoordineret af HD Satelit, programmeret af Monea Software.",
        "page1_title": "Opsætning: sprog og opløsning",
        "page1_desc": "Velkommen til det nye HD Satelit-system.\nOP / NED vælger rækken, VENSTRE / HØJRE eller OK ændrer værdien.\nTryk derefter på den GRØNNE knap for at fortsætte.",
        "entry_lang": "Sprog",
        "entry_video": "HDMI-videoopløsning",
        "page1_help_title": "Sprog og opløsning",
        "page1_help_desc": "Menuerne og guiden er helt oversat til alle sprogene på listen.\n\nListen viser kun de opløsninger, dit tv accepterer. Anbefalet: 1080p 50 Hz (Full HD) eller 2160p 50 Hz (4K UHD); kanaler i Europa bruger 50 Hz.\n\nEn ny opløsning bliver kun, når du har bekræftet den; uden svar kommer den forrige tilbage efter 20 sekunder.",
        "page1_feature_title": "EFTER OPSÆTNINGEN",
        "page1_feature_desc": "Næste side viser modtagerens vigtigste funktioner.\n\nDerefter lukker guiden, og modtagerens hovedmenu åbner. Først i menuen står »Kanalsøgning« (tast 1), til at søge efter kanaler, og »Parabolretning og opsætning« (tast 2).\n\nSprog, opløsning og de andre indstillinger kan ændres når som helst fra menuen.",
        "page2_title": "Funktioner i HD Satelit-modtageren",
        "page2_desc": "De vigtigste funktioner, i grupper: rul med CH+ / CH- eller OP / NED.\nGRØN eller OK: guiden lukker, og hovedmenuen åbner.\nEXIT: tilbage til sprog og opløsning.",
        "page2_help_title": "Hvad der sker nu",
        "page2_help_desc": "De valgte indstillinger er gemt på modtageren.\n\nGRØN eller OK åbner hovedmenuen. De første punkter:\n»Kanalsøgning« (tast 1), til at søge efter satellit-, kabel- eller jordbaserede kanaler;\n»Parabolretning og opsætning« (tast 2).\n\nGuiden starter ikke igen; sprog og opløsning ændres fra menuen.",
    },
    "no_NO": {
        "title": "Oppsettsveiviser for HD Satelit",
        "step_counter": "Side {0} av {1}",
        "btn_back": "Tilbake",
        "btn_next": "Fortsett",
        "btn_finish": "Hovedmeny",
        "box_info": "Mottaker: {0}\nBrikkesett: {1}\nSystem: HD Satelit\n{2}\nKoordinert av HD Satelit, programmert av Monea Software.",
        "page1_title": "Oppsett: språk og oppløsning",
        "page1_desc": "Velkommen til det nye HD Satelit-systemet.\nOPP / NED velger raden, VENSTRE / HØYRE eller OK endrer verdien.\nTrykk deretter på den GRØNNE knappen for å fortsette.",
        "entry_lang": "Språk",
        "entry_video": "HDMI-videooppløsning",
        "page1_help_title": "Språk og oppløsning",
        "page1_help_desc": "Menyene og veiviseren er fullt oversatt til alle språkene i listen.\n\nListen viser bare oppløsningene tv-en din godtar. Anbefalt: 1080p 50 Hz (Full HD) eller 2160p 50 Hz (4K UHD); kanaler i Europa bruker 50 Hz.\n\nEn ny oppløsning blir bare værende når du bekrefter den; uten svar kommer den forrige tilbake etter 20 sekunder.",
        "page1_feature_title": "ETTER OPPSETTET",
        "page1_feature_desc": "Neste side viser mottakerens viktigste funksjoner.\n\nDeretter lukkes veiviseren, og mottakerens hovedmeny åpnes. Først i menyen står «Kanalsøk» (tast 1), for å søke etter kanaler, og «Innretting og oppsett av parabol» (tast 2).\n\nSpråk, oppløsning og de andre innstillingene kan endres når som helst fra menyen.",
        "page2_title": "Funksjoner i HD Satelit-mottakeren",
        "page2_desc": "De viktigste funksjonene, i grupper: bla med CH+ / CH- eller OPP / NED.\nGRØNN eller OK: veiviseren lukkes og hovedmenyen åpnes.\nEXIT: tilbake til språk og oppløsning.",
        "page2_help_title": "Hva som skjer nå",
        "page2_help_desc": "De valgte innstillingene er lagret på mottakeren.\n\nGRØNN eller OK åpner hovedmenyen. De første punktene:\n«Kanalsøk» (tast 1), for å søke etter satellitt-, kabel- eller bakkekanaler;\n«Innretting og oppsett av parabol» (tast 2).\n\nVeiviseren starter ikke igjen; språk og oppløsning endres fra menyen.",
    },
    "fi_FI": {
        "title": "HD Satelit -asetusapuri",
        "step_counter": "Sivu {0}/{1}",
        "btn_back": "Takaisin",
        "btn_next": "Jatka",
        "btn_finish": "Päävalikko",
        "box_info": "Vastaanotin: {0}\nPiirisarja: {1}\nJärjestelmä: HD Satelit\n{2}\nKoordinointi HD Satelit, ohjelmointi Monea Software.",
        "page1_title": "Asetukset: kieli ja tarkkuus",
        "page1_desc": "Tervetuloa uuteen HD Satelit -järjestelmään.\nYLÖS / ALAS valitsee rivin, VASEN / OIKEA tai OK muuttaa arvoa.\nPaina sitten VIHREÄÄ painiketta jatkaaksesi.",
        "entry_lang": "Kieli",
        "entry_video": "HDMI-videon tarkkuus",
        "page1_help_title": "Kieli ja tarkkuus",
        "page1_help_desc": "Valikot ja apuri on käännetty kokonaan kaikille luettelon kielille.\n\nLuettelossa ovat vain tarkkuudet, jotka televisiosi hyväksyy. Suositus: 1080p 50 Hz (Full HD) tai 2160p 50 Hz (4K UHD); Euroopan kanavat käyttävät 50 Hz:ä.\n\nUusi tarkkuus jää voimaan vain, kun vahvistat sen; ilman vastausta edellinen palaa 20 sekunnin kuluttua.",
        "page1_feature_title": "ASETUSTEN JÄLKEEN",
        "page1_feature_desc": "Seuraava sivu näyttää vastaanottimen tärkeimmät toiminnot.\n\nSitten apuri sulkeutuu ja vastaanottimen päävalikko avautuu. Valikossa ensimmäisinä ovat ”Kanavahaku” (näppäin 1) kanavien etsimiseen ja ”Antennin suuntaus ja asetukset” (näppäin 2).\n\nKielen, tarkkuuden ja muut asetukset voit muuttaa milloin tahansa valikosta.",
        "page2_title": "HD Satelit -vastaanottimen toiminnot",
        "page2_desc": "Tärkeimmät toiminnot ryhmittäin: selaa CH+ / CH- tai YLÖS / ALAS.\nVIHREÄ tai OK: apuri sulkeutuu ja päävalikko avautuu.\nEXIT: takaisin kieleen ja tarkkuuteen.",
        "page2_help_title": "Mitä seuraavaksi",
        "page2_help_desc": "Valitut asetukset on tallennettu vastaanottimeen.\n\nVIHREÄ tai OK avaa päävalikon. Ensimmäiset kohdat:\n”Kanavahaku” (näppäin 1) satelliitti-, kaapeli- tai antennikanavien etsimiseen;\n”Antennin suuntaus ja asetukset” (näppäin 2).\n\nApuri ei käynnisty uudelleen; kieli ja tarkkuus vaihdetaan valikosta.",
    },
    "et_EE": {
        "title": "HD Satelit seadistusviisard",
        "step_counter": "Lehekülg {0}/{1}",
        "btn_back": "Tagasi",
        "btn_next": "Jätka",
        "btn_finish": "Peamenüü",
        "box_info": "Vastuvõtja: {0}\nKiibistik: {1}\nSüsteem: HD Satelit\n{2}\nKoordineerib HD Satelit, programmeerib Monea Software.",
        "page1_title": "Seadistus: keel ja eraldusvõime",
        "page1_desc": "Tere tulemast uude HD Satelit süsteemi.\nÜLES / ALLA valib rea, VASAKULE / PAREMALE või OK muudab väärtust.\nSeejärel vajuta jätkamiseks ROHELIST nuppu.",
        "entry_lang": "Keel",
        "entry_video": "HDMI video eraldusvõime",
        "page1_help_title": "Keel ja eraldusvõime",
        "page1_help_desc": "Menüüd ja viisard on täielikult tõlgitud kõigisse loendi keeltesse.\n\nLoend näitab ainult eraldusvõimeid, mida su teler vastu võtab. Soovitatav: 1080p 50 Hz (Full HD) või 2160p 50 Hz (4K UHD); Euroopa kanalid kasutavad 50 Hz.\n\nUus eraldusvõime jääb alles ainult pärast kinnitamist; vastuseta tuleb 20 sekundi pärast tagasi eelmine.",
        "page1_feature_title": "PÄRAST SEADISTAMIST",
        "page1_feature_desc": "Järgmine lehekülg näitab vastuvõtja peamisi funktsioone.\n\nSeejärel viisard sulgub ja avaneb vastuvõtja peamenüü. Menüüs on esimesed „Kanaliotsing“ (nupp 1) kanalite otsimiseks ja „Antenni suunamine ja seadistamine“ (nupp 2).\n\nKeelt, eraldusvõimet ja muid seadeid saad menüüst igal ajal muuta.",
        "page2_title": "HD Satelit vastuvõtja funktsioonid",
        "page2_desc": "Peamised funktsioonid rühmade kaupa: keri CH+ / CH- või ÜLES / ALLA.\nROHELINE või OK: viisard sulgub ja avaneb peamenüü.\nEXIT: tagasi keele ja eraldusvõime juurde.",
        "page2_help_title": "Mis edasi",
        "page2_help_desc": "Valitud seaded on vastuvõtjasse salvestatud.\n\nROHELINE või OK avab peamenüü. Esimesed read:\n„Kanaliotsing“ (nupp 1) satelliidi-, kaabli- või maapealsete kanalite otsimiseks;\n„Antenni suunamine ja seadistamine“ (nupp 2).\n\nViisard enam ei käivitu; keelt ja eraldusvõimet muudetakse menüüst.",
    },
    "lt_LT": {
        "title": "HD Satelit sąrankos vedlys",
        "step_counter": "{0} puslapis iš {1}",
        "btn_back": "Atgal",
        "btn_next": "Tęsti",
        "btn_finish": "Pagrindinis meniu",
        "box_info": "Imtuvas: {0}\nLustų rinkinys: {1}\nSistema: HD Satelit\n{2}\nKoordinuoja HD Satelit, programuoja Monea Software.",
        "page1_title": "Sąranka: kalba ir raiška",
        "page1_desc": "Sveikas atvykęs į naują HD Satelit sistemą.\nAUKŠTYN / ŽEMYN renkiesi eilutę, KAIRĖN / DEŠINĖN arba OK keiti reikšmę.\nTada paspausk ŽALIĄ mygtuką ir tęsk.",
        "entry_lang": "Kalba",
        "entry_video": "HDMI vaizdo raiška",
        "page1_help_title": "Kalba ir raiška",
        "page1_help_desc": "Meniu ir vedlys visiškai išversti į visas sąrašo kalbas.\n\nSąraše rodomos tik tos raiškos, kurias priima tavo televizorius. Rekomenduojama: 1080p 50 Hz (Full HD) arba 2160p 50 Hz (4K UHD); Europos kanalai naudoja 50 Hz.\n\nNauja raiška lieka tik ją patvirtinus; be atsakymo po 20 sekundžių grįžta ankstesnė.",
        "page1_feature_title": "PO SĄRANKOS",
        "page1_feature_desc": "Kitame puslapyje rodomos pagrindinės imtuvo funkcijos.\n\nTada vedlys užsidaro ir atsidaro pagrindinis imtuvo meniu. Pirmieji meniu punktai yra „Kanalų paieška“ (mygtukas 1), kanalams ieškoti, ir „Antenos nukreipimas ir nustatymas“ (mygtukas 2).\n\nKalbą, raišką ir kitus nustatymus gali bet kada pakeisti meniu.",
        "page2_title": "HD Satelit imtuvo funkcijos",
        "page2_desc": "Pagrindinės funkcijos pagal grupes: slink su CH+ / CH- arba AUKŠTYN / ŽEMYN.\nŽALIAS arba OK: vedlys užsidaro ir atsidaro pagrindinis meniu.\nEXIT: atgal į kalbą ir raišką.",
        "page2_help_title": "Kas toliau",
        "page2_help_desc": "Pasirinkti nustatymai išsaugoti imtuve.\n\nŽALIAS arba OK atidaro pagrindinį meniu. Pirmieji punktai:\n„Kanalų paieška“ (mygtukas 1), palydoviniams, kabeliniams ar antžeminiams kanalams ieškoti;\n„Antenos nukreipimas ir nustatymas“ (mygtukas 2).\n\nVedlys daugiau nebepasileidžia; kalba ir raiška keičiamos meniu.",
    },
    "lv_LV": {
        "title": "HD Satelit iestatīšanas vednis",
        "step_counter": "{0}. lapa no {1}",
        "btn_back": "Atpakaļ",
        "btn_next": "Turpināt",
        "btn_finish": "Galvenā izvēlne",
        "box_info": "Uztvērējs: {0}\nMikroshēmojums: {1}\nSistēma: HD Satelit\n{2}\nKoordinē HD Satelit, programmē Monea Software.",
        "page1_title": "Iestatīšana: valoda un izšķirtspēja",
        "page1_desc": "Laipni lūdzam jaunajā HD Satelit sistēmā.\nAUGŠUP / LEJUP izvēlies rindu, PA KREISI / PA LABI vai OK maini vērtību.\nPēc tam nospied ZAĻO pogu, lai turpinātu.",
        "entry_lang": "Valoda",
        "entry_video": "HDMI video izšķirtspēja",
        "page1_help_title": "Valoda un izšķirtspēja",
        "page1_help_desc": "Izvēlnes un vednis ir pilnībā tulkoti visās saraksta valodās.\n\nSarakstā ir tikai izšķirtspējas, ko pieņem tavs televizors. Ieteicams: 1080p 50 Hz (Full HD) vai 2160p 50 Hz (4K UHD); Eiropas kanāli izmanto 50 Hz.\n\nJauna izšķirtspēja paliek tikai pēc apstiprināšanas; bez atbildes pēc 20 sekundēm atgriežas iepriekšējā.",
        "page1_feature_title": "PĒC IESTATĪŠANAS",
        "page1_feature_desc": "Nākamajā lapā redzamas uztvērēja galvenās funkcijas.\n\nPēc tam vednis aizveras un atveras uztvērēja galvenā izvēlne. Pirmie izvēlnē ir „Kanālu meklēšana“ (taustiņš 1), kanālu meklēšanai, un „Antenas vēršana un iestatīšana“ (taustiņš 2).\n\nValodu, izšķirtspēju un citus iestatījumus vari jebkurā laikā mainīt izvēlnē.",
        "page2_title": "HD Satelit uztvērēja funkcijas",
        "page2_desc": "Galvenās funkcijas pa grupām: ritini ar CH+ / CH- vai AUGŠUP / LEJUP.\nZAĻĀ vai OK: vednis aizveras un atveras galvenā izvēlne.\nEXIT: atpakaļ pie valodas un izšķirtspējas.",
        "page2_help_title": "Kas notiks tālāk",
        "page2_help_desc": "Izvēlētie iestatījumi ir saglabāti uztvērējā.\n\nZAĻĀ vai OK atver galveno izvēlni. Pirmie punkti:\n„Kanālu meklēšana“ (taustiņš 1), satelīta, kabeļa vai virszemes kanālu meklēšanai;\n„Antenas vēršana un iestatīšana“ (taustiņš 2).\n\nVednis vairs nesāksies; valodu un izšķirtspēju maina izvēlnē.",
    },
    "ca_AD": {
        "title": "Assistent de configuració HD Satelit",
        "step_counter": "Pàgina {0} de {1}",
        "btn_back": "Enrere",
        "btn_next": "Continua",
        "btn_finish": "Menú principal",
        "box_info": "Receptor: {0}\nXipset: {1}\nSistema: HD Satelit\n{2}\nCoordinat per HD Satelit, programat per Monea Software.",
        "page1_title": "Configuració: idioma i resolució",
        "page1_desc": "Benvingut al nou sistema HD Satelit.\nAMUNT / AVALL tries la fila, ESQUERRA / DRETA o OK canvies el valor.\nDesprés prem el botó VERD per continuar.",
        "entry_lang": "Idioma",
        "entry_video": "Resolució de vídeo HDMI",
        "page1_help_title": "Idioma i resolució",
        "page1_help_desc": "Els menús i l'assistent estan traduïts del tot a tots els idiomes de la llista.\n\nLa llista mostra només les resolucions que accepta el teu televisor. Recomanat: 1080p 50 Hz (Full HD) o 2160p 50 Hz (4K UHD); els canals a Europa fan servir 50 Hz.\n\nUna resolució nova només es queda després de confirmar-la; sense resposta, als 20 segons torna l'anterior.",
        "page1_feature_title": "DESPRÉS DE LA CONFIGURACIÓ",
        "page1_feature_desc": "La pàgina següent mostra les funcions principals del receptor.\n\nDesprés l'assistent es tanca i s'obre el menú principal del receptor. Els primers del menú són «Cerca de canals» (tecla 1), per buscar canals, i «Orientació i configuració de l'antena» (tecla 2).\n\nL'idioma, la resolució i la resta d'ajustos es poden canviar en qualsevol moment des del menú.",
        "page2_title": "Funcions del receptor HD Satelit",
        "page2_desc": "Les funcions principals, per grups: desplaça't amb CH+ / CH- o AMUNT / AVALL.\nVERD o OK: l'assistent es tanca i s'obre el menú principal.\nEXIT: tornar a l'idioma i la resolució.",
        "page2_help_title": "Què ve ara",
        "page2_help_desc": "Els ajustos triats es desen al receptor.\n\nVERD o OK obre el menú principal. Les primeres entrades:\n«Cerca de canals» (tecla 1), per buscar canals de satèl·lit, cable o terrestres;\n«Orientació i configuració de l'antena» (tecla 2).\n\nL'assistent ja no torna a començar; l'idioma i la resolució es canvien des del menú.",
    },
    "is_IS": {
        "title": "Uppsetningarhjálp HD Satelit",
        "step_counter": "Síða {0} af {1}",
        "btn_back": "Til baka",
        "btn_next": "Halda áfram",
        "btn_finish": "Aðalvalmynd",
        "box_info": "Móttakari: {0}\nKubbasett: {1}\nKerfi: HD Satelit\n{2}\nHD Satelit samhæfir, Monea Software forritar.",
        "page1_title": "Uppsetning: tungumál og upplausn",
        "page1_desc": "Velkomin(n) í nýja HD Satelit kerfið.\nUPP / NIÐUR velur línu, VINSTRI / HÆGRI eða OK breytir gildinu.\nÝttu svo á GRÆNA hnappinn til að halda áfram.",
        "entry_lang": "Tungumál",
        "entry_video": "HDMI-myndupplausn",
        "page1_help_title": "Tungumál og upplausn",
        "page1_help_desc": "Valmyndirnar og uppsetningarhjálpin eru að fullu þýddar á öll tungumálin á listanum.\n\nListinn sýnir aðeins þær upplausnir sem sjónvarpið þitt tekur við. Mælt með: 1080p 50 Hz (Full HD) eða 2160p 50 Hz (4K UHD); rásir í Evrópu nota 50 Hz.\n\nNý upplausn helst aðeins eftir að þú staðfestir hana; án svars kemur sú fyrri aftur eftir 20 sekúndur.",
        "page1_feature_title": "EFTIR UPPSETNINGU",
        "page1_feature_desc": "Næsta síða sýnir helstu aðgerðir móttakarans.\n\nSíðan lokast uppsetningarhjálpin og aðalvalmynd móttakarans opnast. Fyrst í valmyndinni eru „Rásaleit“ (hnappur 1), til að leita að rásum, og „Stefna og stilling loftnets“ (hnappur 2).\n\nTungumáli, upplausn og öðrum stillingum má breyta hvenær sem er í valmyndinni.",
        "page2_title": "Aðgerðir HD Satelit móttakarans",
        "page2_desc": "Helstu aðgerðirnar, eftir flokkum: flettu með CH+ / CH- eða UPP / NIÐUR.\nGRÆNN eða OK: uppsetningarhjálpin lokast og aðalvalmyndin opnast.\nEXIT: aftur í tungumál og upplausn.",
        "page2_help_title": "Hvað gerist næst",
        "page2_help_desc": "Valdar stillingar eru vistaðar á móttakaranum.\n\nGRÆNN eða OK opnar aðalvalmyndina. Fyrstu línurnar:\n„Rásaleit“ (hnappur 1), til að leita að gervihnatta-, kapal- eða jarðstöðvarásum;\n„Stefna og stilling loftnets“ (hnappur 2).\n\nUppsetningarhjálpin byrjar ekki aftur; tungumáli og upplausn er breytt í valmyndinni.",
    },
    "fy_x-FY": {
        "title": "Ynstelassistint HD Satelit",
        "step_counter": "Side {0} fan {1}",
        "btn_back": "Werom",
        "btn_next": "Trochgean",
        "btn_finish": "Haadmenu",
        "box_info": "Untfanger: {0}\nChipset: {1}\nSysteem: HD Satelit\n{2}\nKoördinearre troch HD Satelit, programmearre troch Monea Software.",
        "page1_title": "Ynstellen: taal en resolúsje",
        "page1_desc": "Wolkom by it nije HD Satelit-systeem.\nOMHEECH / DEL kiest de rige, LOFTS / RJOCHTS of OK feroaret de wearde.\nDruk dan op de GRIENE knop om troch te gean.",
        "entry_lang": "Taal",
        "entry_video": "HDMI-fideoresolúsje",
        "page1_help_title": "Taal en resolúsje",
        "page1_help_desc": "De menu's en de assistint binne folslein oerset yn alle talen fan de list.\n\nDe list lit allinnich de resolúsjes sjen dy't dyn tv akseptearret. Oanrikkemandearre: 1080p 50 Hz (Full HD) of 2160p 50 Hz (4K UHD); kanalen yn Europa brûke 50 Hz.\n\nIn nije resolúsje bliuwt allinnich nei befêstiging; sûnder antwurd komt nei 20 sekonden de foarige werom.",
        "page1_feature_title": "NEI IT YNSTELLEN",
        "page1_feature_desc": "De folgjende side lit de wichtichste funksjes fan de untfanger sjen.\n\nDêrnei slút de assistint en iepenet it haadmenu fan de untfanger. Earst yn it menu steane „Kanaalsykjen” (toets 1), om kanalen te sykjen, en „Skûtel rjochtsje en ynstelle” (toets 2).\n\nDe taal, de resolúsje en de oare ynstellings kinne altyd feroare wurde fanút it menu.",
        "page2_title": "Funksjes fan de HD Satelit-untfanger",
        "page2_desc": "De wichtichste funksjes, per groep: blêdzje mei CH+ / CH- of OMHEECH / DEL.\nGRIEN of OK: de assistint slút en it haadmenu iepenet.\nEXIT: werom nei taal en resolúsje.",
        "page2_help_title": "Wat der no komt",
        "page2_help_desc": "De keazen ynstellings binne bewarre op de untfanger.\n\nGRIEN of OK iepenet it haadmenu. De earste yngongen:\n„Kanaalsykjen” (toets 1), om satellyt-, kabel- of ierdske kanalen te sykjen;\n„Skûtel rjochtsje en ynstelle” (toets 2).\n\nDe assistint begjint net wer; taal en resolúsje wurde feroare fanút it menu.",
    },
    "ar_AE": {
        "title": "مساعد إعداد HD Satelit",
        "step_counter": "الصفحة {0} من {1}",
        "btn_back": "رجوع",
        "btn_next": "متابعة",
        "btn_finish": "القائمة الرئيسية",
        "box_info": "جهاز الاستقبال: {0}\nمجموعة الشرائح: {1}\nالنظام: HD Satelit\n{2}\nالتنسيق: HD Satelit، البرمجة: Monea Software.",
        "page1_title": "الإعداد: اللغة والدقة",
        "page1_desc": "مرحبًا بك في نظام HD Satelit الجديد.\nأعلى / أسفل لاختيار السطر، يسار / يمين أو OK لتغيير القيمة.\nثم اضغط الزر الأخضر للمتابعة.",
        "entry_lang": "اللغة",
        "entry_video": "دقة فيديو HDMI",
        "page1_help_title": "اللغة والدقة",
        "page1_help_desc": "تمت ترجمة القوائم والمساعد بالكامل إلى جميع اللغات الموجودة في القائمة.\n\nتعرض القائمة فقط الدقات التي يقبلها تلفزيونك. الموصى به: 1080p 50 Hz (Full HD) أو 2160p 50 Hz (4K UHD)؛ القنوات في أوروبا تستخدم 50 Hz.\n\nلا تبقى الدقة الجديدة إلا بعد التأكيد؛ ومن دون رد، تعود الدقة السابقة بعد 20 ثانية.",
        "page1_feature_title": "بعد الإعداد",
        "page1_feature_desc": "تعرض الصفحة التالية الوظائف الرئيسية لجهاز الاستقبال.\n\nبعد ذلك يُغلق المساعد وتُفتح القائمة الرئيسية لجهاز الاستقبال. أول ما تجده في القائمة هو «البحث عن القنوات» (الزر 1) للعثور على القنوات، و«توجيه الهوائي وإعداده» (الزر 2).\n\nيمكنك تغيير اللغة والدقة وباقي الإعدادات في أي وقت من القائمة.",
        "page2_title": "وظائف جهاز الاستقبال HD Satelit",
        "page2_desc": "الوظائف الرئيسية حسب المجموعة: تنقّل باستخدام CH+ / CH- أو أعلى / أسفل.\nالأخضر أو OK: يُغلق المساعد وتُفتح القائمة الرئيسية.\nEXIT: رجوع إلى اللغة والدقة.",
        "page2_help_title": "الخطوة التالية",
        "page2_help_desc": "تم حفظ الإعدادات المختارة على جهاز الاستقبال.\n\nالأخضر أو OK يفتح القائمة الرئيسية. أول العناصر:\n«البحث عن القنوات» (الزر 1)، للقنوات الفضائية أو الكابلية أو الأرضية؛\n«توجيه الهوائي وإعداده» (الزر 2).\n\nلن يبدأ المساعد مرة أخرى؛ يمكن تغيير اللغة والدقة من القائمة.",
    },
    "bg_BG": {
        "title": "Съветник за настройка HD Satelit",
        "step_counter": "Страница {0} от {1}",
        "btn_back": "Назад",
        "btn_next": "Продължи",
        "btn_finish": "Главно меню",
        "box_info": "Приемник: {0}\nЧипсет: {1}\nСистема: HD Satelit\n{2}\nКоординация: HD Satelit, програмиране: Monea Software.",
        "page1_title": "Настройка: език и резолюция",
        "page1_desc": "Добре дошли в новата система HD Satelit.\nНАГОРЕ / НАДОЛУ избира реда, НАЛЯВО / НАДЯСНО или OK променя стойността.\nСлед това натиснете ЗЕЛЕНИЯ бутон, за да продължите.",
        "entry_lang": "Език",
        "entry_video": "Видео резолюция HDMI",
        "page1_help_title": "Език и резолюция",
        "page1_help_desc": "Менютата и съветникът са напълно преведени на всички езици от списъка.\n\nСписъкът показва само резолюциите, които телевизорът ви приема. Препоръчително: 1080p 50 Hz (Full HD) или 2160p 50 Hz (4K UHD); каналите в Европа са на 50 Hz.\n\nНовата резолюция остава само след потвърждение; без отговор предишната се връща след 20 секунди.",
        "page1_feature_title": "СЛЕД НАСТРОЙКАТА",
        "page1_feature_desc": "Следващата страница показва основните функции на приемника.\n\nСлед това съветникът се затваря и се отваря главното меню на приемника. Първи в менюто са „Търсене на канали“ (бутон 1), за да намерите каналите, и „Насочване и настройка на антената“ (бутон 2).\n\nЕзикът, резолюцията и другите настройки могат да се променят по всяко време от менюто.",
        "page2_title": "Функции на приемника HD Satelit",
        "page2_desc": "Основните функции по групи: превъртане с CH+ / CH- или НАГОРЕ / НАДОЛУ.\nЗЕЛЕН или OK: съветникът се затваря и се отваря главното меню.\nEXIT: назад към езика и резолюцията.",
        "page2_help_title": "Какво следва",
        "page2_help_desc": "Избраните настройки са запазени на приемника.\n\nЗЕЛЕН или OK отваря главното меню. Първи в менюто са:\n„Търсене на канали“ (бутон 1), за сателитни, кабелни или ефирни канали;\n„Насочване и настройка на антената“ (бутон 2).\n\nСъветникът не се стартира отново; езикът и резолюцията се променят от менюто.",
    },
    "ka_GE": {
        "title": "HD Satelit-ის დაყენების ასისტენტი",
        "step_counter": "გვერდი {0} ({1}-დან)",
        "btn_back": "უკან",
        "btn_next": "გაგრძელება",
        "btn_finish": "მთავარი მენიუ",
        "box_info": "მიმღები: {0}\nჩიპსეტი: {1}\nსისტემა: HD Satelit\n{2}\nკოორდინაცია: HD Satelit, პროგრამირება: Monea Software.",
        "page1_title": "დაყენება: ენა და გარჩევადობა",
        "page1_desc": "კეთილი იყოს თქვენი მობრძანება HD Satelit-ის ახალ სისტემაში.\nზემოთ / ქვემოთ ირჩევს სტრიქონს, მარცხნივ / მარჯვნივ ან OK ცვლის მნიშვნელობას.\nშემდეგ, გასაგრძელებლად, დააჭირეთ მწვანე ღილაკს.",
        "entry_lang": "ენა",
        "entry_video": "HDMI ვიდეოს გარჩევადობა",
        "page1_help_title": "ენა და გარჩევადობა",
        "page1_help_desc": "მენიუ და ასისტენტი სრულად არის თარგმნილი სიის ყველა ენაზე.\n\nსიაში ნაჩვენებია მხოლოდ ის გარჩევადობები, რომლებსაც თქვენი ტელევიზორი უჭერს მხარს. რეკომენდებული: 1080p 50 Hz (Full HD) ან 2160p 50 Hz (4K UHD); ევროპული არხები იყენებენ 50 Hz-ს.\n\nახალი გარჩევადობა რჩება მხოლოდ დადასტურების შემდეგ; პასუხის გარეშე, 20 წამის შემდეგ წინა ბრუნდება.",
        "page1_feature_title": "დაყენების შემდეგ",
        "page1_feature_desc": "მომდევნო გვერდზე ნაჩვენებია მიმღების ძირითადი ფუნქციები.\n\nამის შემდეგ ასისტენტი დაიხურება და გაიხსნება მიმღების მთავარი მენიუ. მენიუში პირველია „სკანირება“ (ღილაკი 1), არხების მოსაძებნად, და „ანტენის ორიენტაცია და დაყენება“ (ღილაკი 2).\n\nენის, გარჩევადობისა და სხვა პარამეტრების შეცვლა მენიუდან ნებისმიერ დროს შეგიძლიათ.",
        "page2_title": "HD Satelit მიმღების ფუნქციები",
        "page2_desc": "ძირითადი ფუნქციები ჯგუფების მიხედვით: გადაფურცლეთ CH+ / CH- ან ზემოთ / ქვემოთ ღილაკებით.\nმწვანე ან OK: ასისტენტი დაიხურება და გაიხსნება მთავარი მენიუ.\nEXIT: დაბრუნება ენასა და გარჩევადობაზე.",
        "page2_help_title": "რა იქნება შემდეგ",
        "page2_help_desc": "არჩეული პარამეტრები შენახულია მიმღებში.\n\nმწვანე ან OK ხსნის მთავარ მენიუს. პირველი პუნქტები:\n„სკანირება“ (ღილაკი 1), სატელიტური, საკაბელო ან მიწისზედა არხებისთვის;\n„ანტენის ორიენტაცია და დაყენება“ (ღილაკი 2).\n\nასისტენტი ხელახლა აღარ გაეშვება; ენა და გარჩევადობა მენიუდან იცვლება.",
    },
    "sq_AL": {
        "title": "Asistenti i konfigurimit HD Satelit",
        "step_counter": "Faqja {0} nga {1}",
        "btn_back": "Mbrapa",
        "btn_next": "Vazhdo",
        "btn_finish": "Menyja kryesore",
        "box_info": "Marrësi: {0}\nChipset: {1}\nSistemi: HD Satelit\n{2}\nKoordinuar nga HD Satelit, programuar nga Monea Software.",
        "page1_title": "Konfigurimi: gjuha dhe rezolucioni",
        "page1_desc": "Mirë se erdhe në sistemin e ri HD Satelit.\nLART / POSHTË zgjedh rreshtin, MAJTAS / DJATHTAS ose OK ndryshon vlerën.\nPastaj shtyp butonin E GJELBËR për të vazhduar.",
        "entry_lang": "Gjuha",
        "entry_video": "Rezolucioni i videos HDMI",
        "page1_help_title": "Gjuha dhe rezolucioni",
        "page1_help_desc": "Menytë dhe asistenti janë përkthyer plotësisht në të gjitha gjuhët e listës.\n\nLista tregon vetëm rezolucionet që pranon televizori yt. Rekomandohet: 1080p 50 Hz (Full HD) ose 2160p 50 Hz (4K UHD); kanalet në Evropë kanë 50 Hz.\n\nNjë rezolucion i ri mbetet vetëm pas konfirmimit; pa përgjigje, i mëparshmi kthehet pas 20 sekondash.",
        "page1_feature_title": "PAS KONFIGURIMIT",
        "page1_feature_desc": "Faqja tjetër tregon funksionet kryesore të marrësit.\n\nPastaj asistenti mbyllet dhe hapet menyja kryesore e marrësit. Të parat në meny janë „Kërkimi i kanaleve” (butoni 1), për të gjetur kanalet, dhe „Drejtimi dhe konfigurimi i antenës” (butoni 2).\n\nGjuha, rezolucioni dhe cilësimet e tjera mund të ndryshohen në çdo kohë nga menyja.",
        "page2_title": "Funksionet e marrësit HD Satelit",
        "page2_desc": "Funksionet kryesore, sipas grupeve: lëviz me CH+ / CH- ose LART / POSHTË.\nE GJELBËR ose OK: asistenti mbyllet dhe hapet menyja kryesore.\nEXIT: mbrapa te gjuha dhe rezolucioni.",
        "page2_help_title": "Çfarë vjen më pas",
        "page2_help_desc": "Cilësimet e zgjedhura janë ruajtur në marrës.\n\nE GJELBËR ose OK hap menynë kryesore. Të parat në meny janë:\n„Kërkimi i kanaleve” (butoni 1), për kanale satelitore, kabllore ose tokësore;\n„Drejtimi dhe konfigurimi i antenës” (butoni 2).\n\nAsistenti nuk niset më; gjuha dhe rezolucioni ndryshohen nga menyja.",
    },
    "uk_UA": {
        "title": "Майстер налаштування HD Satelit",
        "step_counter": "Сторінка {0} з {1}",
        "btn_back": "Назад",
        "btn_next": "Продовжити",
        "btn_finish": "Головне меню",
        "box_info": "Ресивер: {0}\nЧипсет: {1}\nСистема: HD Satelit\n{2}\nКоординація: HD Satelit, програмування: Monea Software.",
        "page1_title": "Налаштування: мова та роздільність",
        "page1_desc": "Ласкаво просимо до нової системи HD Satelit.\nУГОРУ / УНИЗ вибирає рядок, ЛІВОРУЧ / ПРАВОРУЧ або OK змінює значення.\nПотім натисни ЗЕЛЕНУ кнопку, щоб продовжити.",
        "entry_lang": "Мова",
        "entry_video": "Роздільність відео HDMI",
        "page1_help_title": "Мова та роздільність",
        "page1_help_desc": "Меню та майстер повністю перекладено всіма мовами зі списку.\n\nУ списку лише ті роздільності, які приймає твій телевізор. Рекомендовано: 1080p 50 Гц (Full HD) або 2160p 50 Гц (4K UHD); канали в Європі мають 50 Гц.\n\nНова роздільність залишається лише після підтвердження; без відповіді через 20 секунд повертається попередня.",
        "page1_feature_title": "ПІСЛЯ НАЛАШТУВАННЯ",
        "page1_feature_desc": "На наступній сторінці показано основні функції ресивера.\n\nПотім майстер закриється й відкриється головне меню ресивера. Перші пункти меню: «Пошук каналів» (кнопка 1), щоб знайти канали, і «Наведення та налаштування антени» (кнопка 2).\n\nМову, роздільність та інші параметри можна будь-коли змінити в меню.",
        "page2_title": "Функції ресивера HD Satelit",
        "page2_desc": "Основні функції за групами: гортай кнопками CH+ / CH- або УГОРУ / УНИЗ.\nЗЕЛЕНА або OK: майстер закриється й відкриється головне меню.\nEXIT: назад до мови та роздільності.",
        "page2_help_title": "Що далі",
        "page2_help_desc": "Вибрані параметри збережено на ресивері.\n\nЗЕЛЕНА або OK відкриває головне меню. Перші пункти:\n«Пошук каналів» (кнопка 1), щоб знайти супутникові, кабельні або ефірні канали;\n«Наведення та налаштування антени» (кнопка 2).\n\nМайстер більше не запускається; мову та роздільність можна змінити в меню.",
    },
    "uz_UZ": {
        "title": "HD Satelit sozlash ustasi",
        "step_counter": "{0}-sahifa, jami {1}",
        "btn_back": "Orqaga",
        "btn_next": "Davom etish",
        "btn_finish": "Bosh menyu",
        "box_info": "Resiver: {0}\nChipset: {1}\nTizim: HD Satelit\n{2}\nMuvofiqlashtirish: HD Satelit, dasturlash: Monea Software.",
        "page1_title": "Sozlash: til va ruxsat",
        "page1_desc": "Yangi HD Satelit tizimiga xush kelibsiz.\nTEPAGA / PASTGA qatorni tanlaydi, CHAPGA / O‘NGGA yoki OK qiymatni o‘zgartiradi.\nKeyin davom etish uchun YASHIL tugmani bosing.",
        "entry_lang": "Til",
        "entry_video": "HDMI video ruxsati",
        "page1_help_title": "Til va ruxsat",
        "page1_help_desc": "Menyular va sozlash ustasi ro‘yxatdagi barcha tillarga to‘liq tarjima qilingan.\n\nRo‘yxatda faqat televizoringiz qabul qiladigan ruxsatlar ko‘rsatiladi. Tavsiya etiladi: 1080p 50 Hz (Full HD) yoki 2160p 50 Hz (4K UHD); Yevropa kanallari 50 Hz chastotadan foydalanadi.\n\nYangi ruxsat faqat tasdiqlangandan keyin saqlanib qoladi; javob berilmasa, 20 soniyadan keyin avvalgisi qaytadi.",
        "page1_feature_title": "SOZLASHDAN KEYIN",
        "page1_feature_desc": "Keyingi sahifada resiverning asosiy imkoniyatlari ko‘rsatiladi.\n\nShundan so‘ng sozlash ustasi yopiladi va resiverning bosh menyusi ochiladi. Menyuning birinchi bandlari: «Kanallarni qidirish» (1 tugmasi), kanallarni topish uchun, va «Antennani yo‘naltirish va sozlash» (2 tugmasi).\n\nTil, ruxsat va boshqa sozlamalarni istalgan vaqtda menyudan o‘zgartirish mumkin.",
        "page2_title": "HD Satelit resiveri imkoniyatlari",
        "page2_desc": "Asosiy imkoniyatlar guruhlar bo‘yicha: CH+ / CH- yoki TEPAGA / PASTGA bilan varaqlang.\nYASHIL yoki OK: sozlash ustasi yopiladi va bosh menyu ochiladi.\nEXIT: til va ruxsatga qaytish.",
        "page2_help_title": "Keyin nima bo‘ladi",
        "page2_help_desc": "Tanlangan sozlamalar resiverda saqlandi.\n\nYASHIL yoki OK bosh menyuni ochadi. Birinchi bandlar:\n«Kanallarni qidirish» (1 tugmasi): sun’iy yo‘ldosh, kabel yoki efir kanallari uchun;\n«Antennani yo‘naltirish va sozlash» (2 tugmasi).\n\nSozlash ustasi qayta ishga tushmaydi; til va ruxsat menyudan o‘zgartiriladi.",
    },
    "zh_CN": {
        "title": "HD Satelit 设置向导",
        "step_counter": "第 {0} 页，共 {1} 页",
        "btn_back": "返回",
        "btn_next": "继续",
        "btn_finish": "主菜单",
        "box_info": "接收机：{0}\n芯片组：{1}\n系统：HD Satelit\n{2}\n由 HD Satelit 协调，Monea Software 编程。",
        "page1_title": "设置：语言和分辨率",
        "page1_desc": "欢迎使用全新的 HD Satelit 系统。\n上 / 下选择行，左 / 右或确定键更改数值。\n然后按绿色键继续。",
        "entry_lang": "语言",
        "entry_video": "HDMI 视频分辨率",
        "page1_help_title": "语言和分辨率",
        "page1_help_desc": "菜单和向导已全部译成列表中的语言。\n\n列表仅显示您的电视支持的分辨率。\n推荐：1080p 50 Hz（Full HD）\n或 2160p 50 Hz（4K UHD）；\n欧洲的频道使用 50 Hz。\n\n新分辨率仅在确认后才会保留；\n若无回应，20 秒后恢复原分辨率。",
        "page1_feature_title": "设置完成后",
        "page1_feature_desc": "下一页显示接收机的主要功能。\n\n随后向导关闭，并打开接收机的主菜单。菜单中的前两项是“搜台”（按 1 键），用于搜索频道，以及“天线对准与设置”（按 2 键）。\n\n语言、分辨率和其他设置可随时在菜单中更改。",
        "page2_title": "HD Satelit 接收机功能",
        "page2_desc": "按组列出主要功能：用 CH+ / CH- 或上 / 下键滚动。\n绿色键或确定键：向导关闭，主菜单打开。\n退出键：返回语言和分辨率。",
        "page2_help_title": "接下来",
        "page2_help_desc": "所选设置已保存到接收机。\n\n按绿色键或确定键打开主菜单。前两项是：\n“搜台”（按 1 键），用于搜索卫星、有线或地面频道；\n“天线对准与设置”（按 2 键）。\n\n向导不会再次启动；语言和分辨率可在菜单中更改。",
    },
}


# assistant has two pages, configuration (language and resolution) and image presentation;
# at GREEN on the second it closes and the interface opens the main menu. Notification ID with main menu:
ID_MENIU_PRINCIPAL = "HdsStartWizardMeniuPrincipal"


def radacinaMeniuluiPrincipal():
    """main menu node from menu.xml, found as in InfoBarMenu.mainMenu (Screens/InfoBarGenerics.py), so the
    same menu as the MENU button"""
    from Screens.Menu import mdom
    menu = mdom.getroot()
    if menu.tag == "menuxml":
        gasit = next((m for m in menu.iter("menu") if m.get("key") == "mainmenu"), None)
        if gasit is None:
            gasit = menu.find("menu")
        if gasit is None:
            gasit = menu[0]
        menu = gasit
    return menu


def deschideMeniulPrincipal():
    """Puts the main menu (same screen as MENU button) in the notification queue. Assistant runs before the interface
    (mytest.py, screensToRun), and the interface clears the queue when it starts (InfoBarNotifications), like for "What's
    new" (Screens/HdsJurnalVersiuni.py): menu appears over the TV image, and EXIT from it leads to TV. Returns
    True if the menu entered the queue; an error remains in the log and does not stop the assistant from closing."""
    try:
        from Screens.Menu import MainMenu
        from Tools.Notifications import AddNotificationWithID
        AddNotificationWithID(ID_MENIU_PRINCIPAL, MainMenu, radacinaMeniuluiPrincipal())
        print("[HdsStartWizard] meniul principal pus in coada interfetei")
        return True
    except Exception as e:
        print("[HdsStartWizard] meniul principal nu a putut fi pus in coada:", e)
        return False



RAND_NOU_RTL = "\u200f\x8a\u200f"


def randuriIntregi(eticheta, text):
    """`text` broken into rows that fit in the label, for Arabic. The drawing (lib/gdi/font.cpp, renderString) turns the whole text from
    right to left at once: after the first \\n FriBidi goes back to left to right, and Latin words (resolutions, the receiver's name)
    broken over two rows change places, so the rows came out mixed. Whole rows, ended by the other row sign of the drawing (U+008A,
    not a paragraph end) between two right-to-left marks, are drawn in their order."""
    from Components import HdsMarireText as M
    latime = eticheta.size().width()

    def incape(rand):
        eticheta.setText(rand)
        return M.latimeRand(eticheta) <= latime
    randuri = []
    for paragraf in text.split("\n"):
        if not paragraf or incape(paragraf):
            randuri.append(paragraf)
            continue
        rand = ""
        for cuvant in paragraf.split(" "):
            nou = rand + " " + cuvant if rand else cuvant
            if rand and not incape(nou):
                randuri.append(rand)
                nou = cuvant
            rand = nou
        randuri.append(rand)
    eticheta.setNoWrap(0)
    return RAND_NOU_RTL.join(randuri)


def areFontulLimbii(lang):
    """Chinese and Georgian letters come in the language package (po/<code>/HdsLimba.ttf, Components/HdsLimbaFont.py). With small
    memory it is downloaded only after GREEN: until the font is on the receiver, the texts are in English, which can be read."""
    try:
        from Components import HdsLimbaFont
        return HdsLimbaFont.cale(lang) is not None
    except Exception as e:
        print("[HdsStartWizard] fontul limbii: %r" % (e,))
        return False


def listaFunctii():
    """(title, text) of the list on page 2: main receiver functions from Components/HdsFunctii.py (same list
    as in "About image" and web), in active language, title in uppercase. Module loads only here, so tests that
    load the assistant without Components work; an error leaves the border empty and remains in the log."""
    try:
        from Components import HdsFunctii
        return HdsFunctii.majuscule(HdsFunctii.titlu()), HdsFunctii.text()
    except Exception as e:
        print("[HdsStartWizard] lista functiilor: %r" % (e,))
        return "", ""


def _listaAlegerilor():
    """ChoiceBox for assistant lists (language, video mode): all map actions treated (ChoiceBox links and
    DirectionActions, but treats only up / down, so each release of an arrow wrote "unknown action" in the
    log) and scroll bar shown from opening (eListbox fits it at the first move of the selection; a long
    list opened on the first row seemed to have nothing below)."""
    from Screens.ChoiceBox import ChoiceBox

    class ListaAlegerilor(ChoiceBox):
        def __init__(self, session, **k):
            ChoiceBox.__init__(self, session, **k)
            actiuni = self["actions"].actions
            for nume in ("left", "right", "upUp", "downUp", "leftUp", "rightUp", "upRepeated", "downRepeated",
                    "leftRepeated", "rightRepeated"):
                actiuni.setdefault(nume, self.nimic)
            self.onLayoutFinish.append(self.aratBara)

        def nimic(self):
            pass

        def aratBara(self):
            try:
                lista = self["list"]
                inst = lista.instance
                n = len(lista.list)
                if inst is None or n < 2:
                    return
                i = lista.getSelectionIndex()
                inst.moveSelection(inst.moveDown if i + 1 < n else inst.moveUp)
                inst.moveSelectionTo(i)
            except Exception as e:
                print("[HdsStartWizard] bara listei: %s" % e)
    return ListaAlegerilor

class HdsStartWizard(Screen, ConfigListScreen):
    """
    HD Assistant Satelit from first boot (Full HD 1080p native):
    1. Configuration: top language (from the beginning the language of the country at boot, English when country is unknown,
       Romanian only for Romania and Moldova: Components/HdsLimbaTara.py; assistant texts change on the spot), bottom resolution
       (only modes accepted by the TV, when it announces them; a new mode remains only after confirmation, otherwise it reverts
       after 20 s). GREEN finishes.
    2. Main receiver functions (Components/HdsFunctii.py, same list as in "About" and web), optional on BLUE,
       grouped, scrollable with CH+/CH-, up/down or left/right. GREEN or OK
       finishes: config.misc.firstrun=False to disk, wizard closes and interface opens main menu
       (deschideMeniulPrincipal). EXIT or RED: back to 1 page. On 1 page,
    EXIT does not close wizard: GREEN finishes with language saved. Wizard does not write to tuner
    settings; antenna, channels and network are configured from the main menu.
    """
    skinName = "HdsStartWizard"

    skin = """
    <screen name="HdsStartWizard" position="0,0" size="1920,1080" flags="wfNoBorder" backgroundColor="#0e1118">
        <eLabel position="0,0" size="1920,1080" backgroundColor="#0e1118" zPosition="0" />
        <eLabel position="72,50" size="1776,2" backgroundColor="#232936" zPosition="1" />
        <eLabel position="72,970" size="1776,2" backgroundColor="#232936" zPosition="1" />

        <widget source="Title" render="Label" position="72,60" size="1300,50" font="Bold;38" foregroundColor="#ffffff" backgroundColor="#0e1118" transparent="1" valign="center" zPosition="2" />
        <widget name="StepCounter" position="1400,60" size="448,50" font="Bold;30" foregroundColor="#2563eb" backgroundColor="#0e1118" transparent="1" halign="right" valign="center" zPosition="2" />
        <eLabel position="72,120" size="1776,1" backgroundColor="#1e2430" zPosition="1" />

        <widget name="StepTitle" position="72,145" size="1150,45" font="Bold;34" foregroundColor="#3b82f6" backgroundColor="#0e1118" transparent="1" valign="center" zPosition="2" />
        <widget name="StepDesc" position="72,195" size="1150,115" font="Regular;25" foregroundColor="#cbd5e1" backgroundColor="#0e1118" transparent="1" zPosition="2" />
        <eLabel position="72,318" size="1150,1" backgroundColor="#1e2430" zPosition="1" />

        <widget name="config" position="72,328" size="1150,135" itemHeight="45" font="Regular;30" foregroundColor="#ffffff" backgroundColor="#0e1118" backgroundColorSelected="#1e3a8a" foregroundColorSelected="#ffffff" scrollbarMode="showNever" enableWrapAround="1" transparent="1" zPosition="2" />

        <!-- Chenarul de jos: pe pagina 2, functiile principale ale receptorului -->
        <eLabel position="72,475" size="1150,475" backgroundColor="#101522" zPosition="1" />
        <eLabel position="72,475" size="6,475" backgroundColor="#3b82f6" zPosition="2" />
        <eLabel position="78,475" size="1144,2" backgroundColor="#1e293b" zPosition="2" />
        <eLabel position="78,948" size="1144,2" backgroundColor="#1e293b" zPosition="2" />
        <eLabel position="1220,475" size="2,475" backgroundColor="#1e293b" zPosition="2" />

        <widget name="FeatureTitle" position="96,488" size="1100,36" font="Bold;26" foregroundColor="#60a5fa" backgroundColor="#101522" transparent="1" valign="center" zPosition="2" />
        <eLabel position="96,528" size="1100,1" backgroundColor="#1e293b" zPosition="2" />
        <widget name="FeatureText" position="96,538" size="1100,396" font="Regular;22" foregroundColor="#f1f5f9" backgroundColor="#101522" transparent="1" zPosition="2" />

        <!-- Panou informativ de asistenta (dreapta) -->
        <eLabel position="1250,140" size="1,810" backgroundColor="#1e2430" zPosition="1" />
        <widget name="HelpTitle" position="1280,145" size="568,45" font="Bold;28" foregroundColor="#3b82f6" backgroundColor="#0e1118" transparent="1" zPosition="2" />
        <widget name="HelpDesc" position="1280,200" size="568,340" font="Regular;23" foregroundColor="#cbd5e1" backgroundColor="#0e1118" transparent="1" zPosition="2" />
        <eLabel position="1280,560" size="568,1" backgroundColor="#1e2430" zPosition="1" />
        <widget name="BoxInfo" position="1280,580" size="568,180" font="Regular;21" foregroundColor="#64748b" backgroundColor="#0e1118" transparent="1" zPosition="2" />
        <widget name="rc" position="1370,770" size="380,180" alphatest="blend" zPosition="2" />
        <widget name="rc_glow_dpad" position="1370,770" size="380,180" alphatest="blend" zPosition="3" />
        <widget name="rc_glow_ok" position="1370,770" size="380,180" alphatest="blend" zPosition="3" />
        <widget name="rc_glow_colors" position="1370,770" size="380,180" alphatest="blend" zPosition="3" />

        <!-- Butoane colorate inferioare -->
        <eLabel position="72,990" size="6,40" backgroundColor="#ef4444" zPosition="2" />
        <widget source="key_red" render="Label" position="88,985" size="360,50" font="Regular;28" foregroundColor="#ffffff" backgroundColor="#0e1118" transparent="1" valign="center" zPosition="2" />

        <eLabel position="516,990" size="6,40" backgroundColor="#22c55e" zPosition="2" />
        <widget source="key_green" render="Label" position="532,985" size="360,50" font="Regular;28" foregroundColor="#ffffff" backgroundColor="#0e1118" transparent="1" valign="center" zPosition="2" />

        <eLabel position="960,990" size="6,40" backgroundColor="#eab308" zPosition="2" />
        <widget source="key_yellow" render="Label" position="976,985" size="360,50" font="Regular;28" foregroundColor="#ffffff" backgroundColor="#0e1118" transparent="1" valign="center" zPosition="2" />

        <eLabel position="1404,990" size="6,40" backgroundColor="#3b82f6" zPosition="2" />
        <widget source="key_blue" render="Label" position="1420,985" size="428,50" font="Regular;28" foregroundColor="#ffffff" backgroundColor="#0e1118" transparent="1" valign="center" zPosition="2" />
    </screen>
    """

    STEP_CONFIG = 1
    STEP_PREZENTARE = 2
    TOTAL_STEPS = 2

    def __init__(self, session):
        Screen.__init__(self, session)

        # Graphic components required by the Full HD skin
        self["Title"] = StaticText(self.tr("title"))
        self["ScreenPath"] = StaticText("")
        self["StepCounter"] = Label("")
        self["StepTitle"] = Label("")
        self["StepDesc"] = Label("")

        # Help info panel (right)
        self["HelpTitle"] = Label("")
        self["HelpDesc"] = Label("")
        # HDSatelit: was FIXED text, "Amiko Viper 4K /
        # HiSilicon Hi3798MV200", regardless of actual hardware -- on a second model it would have shown
        # WRONG information, not just generic. `Components.About.about` already has real detection, tested
        # (`getReceiverName()`/`getChipset()`, with correct fallbacks for any other model/emulator) -- reused
        # here, not reinvented. HDSatelit
        # (continuation): "HDR10"
        # was ANOTHER fixed text, in the same label -- but `hdmi_hdrtype_choices` DOES NOT exist
        # on this SoC driver (confirmed directly on the receiver), so HDR is never available here -- the
        # statement was false, not just non-generic. Dynamically verified, with the same mechanism already used
        # by `VideoSetup.py`/`Components.VideoOutput` ("a button appears only if the driver actually offers it")
        # -- if the driver (this SoC or another, future one) actually exposes HDR, the text shows it again
        # automatically, without further manual intervention.
        try:
            from Components.VideoOutput import VideoOutput as _VideoOutputProba
            _are_hdr = _VideoOutputProba().available("hdrtype")
        except Exception:
            _are_hdr = False
        # Without "60 FPS": output remains at the frequency of the chosen mode (list offers 50 and 60 Hz, default 1080p
        # 50 Hz), and "Frequency by channel" is not offered here (VideoOutput.InitVideoOutput, default
        # No). "4K" only if the driver offers a 2160p mode (before:
        # on any receiver), text in the chosen language (before only Romanian) and credits according to house rules (HD Satelit
        # coordinates, Monea Software programs), not "Developed by hdsatelit.com". Rewritten upon language change.
        self._are_hdr = _are_hdr
        self["BoxInfo"] = Label(self.textBoxInfo())

        # Bottom border: on 1 page following configuration, on 2 page receiver functions (ScrollLabel scroll)
        self["FeatureTitle"] = Label("")
        self["FeatureText"] = ScrollLabel("")

        # HD Satelit remote control and active key indicators
        self["rc"] = Pixmap()
        self["rc_glow_dpad"] = Pixmap()
        self["rc_glow_ok"] = Pixmap()
        self["rc_glow_colors"] = Pixmap()

        # RED returns from presentation, GREEN finishes, BLUE opens optional presentation.
        self["key_red"] = StaticText("")
        self["key_green"] = StaticText("")
        self["key_yellow"] = StaticText("")
        self["key_blue"] = StaticText("")

        # ConfigListScreen: on 1 page language and resolution, on 2 page what was chosen (read-only)
        self.list = []
        ConfigListScreen.__init__(self, self.list, session=session)

        # current page (before initWizardConfigs: reads language notification)
        self.currentStep = self.STEP_CONFIG
        # country language arrived after boot (verificaLimbaTarii) is set only as long as the user has not touched the language row
        self._limbaAtinsa = False
        self._limbaAutomata = False
        self._ceasLimba = None
        self.initWizardConfigs()

        # Keys
        self["actions"] = ActionMap(
            ["SetupActions", "ColorActions", "DirectionActions", "OkCancelActions", "WizardActions", "ChannelSelectBaseActions"],
            {
                "ok": self.keyOK,
                "cancel": self.keyExit,
                "red": self.keyExit,
                "green": self.keyGreen,
                "save": self.keyGreen,          # VERDE in SetupActions
                "blue": self.keyPrezentare,
                "left": self.keyLeft,
                "right": self.keyRight,
                "up": self.keyUp,
                "down": self.keyDown,
                "upRepeated": self.keyUp,
                "downRepeated": self.keyDown,
                # key release: nothing to do, but linked, so the log does not write "unknown action"
                "upUp": self.keyNimic,
                "downUp": self.keyNimic,
                "leftUp": self.keyNimic,
                "rightUp": self.keyNimic,
                "pageUp": self.scrollFeatureUp,
                "pageDown": self.scrollFeatureDown,
                "nextBouquet": self.scrollFeatureDown,
                "prevBouquet": self.scrollFeatureUp,
            },
            -2
        )

        if self.wifiLaPornire():
            self["wifiActions"] = ActionMap(["ColorActions"], {"yellow": self.keyWifi}, -2)

        self.onLayoutFinish.append(self.startWizard)

    def are4K(self):
        """The driver offers a 2160p mode (videomode_choices, via Components/VideoOutput)."""
        try:
            vo = VideoOutputModule.videoOutput if VideoOutputModule is not None else None
            return bool(vo is not None and any(str(m).startswith("2160") for m in vo.choices.get("videomode", [])))
        except Exception:
            return False

    def textBoxInfo(self):
        """"Receiver / Chipset / System" panel, in the chosen language; video: HDR10 and 4K only where they exist."""
        # RBX2212A: a box with one fixed output (HK1 RBOX R1, VideoOutput.fixedScreenMode) decodes H.264 in its chip, not H.265
        fix = getattr(VideoOutputModule, "fixedScreenMode", None)
        video = " | ".join((["HDR10"] if getattr(self, "_are_hdr", False) else []) +
            ["H.264" if fix is not None and fix() else "H.265 4K" if self.are4K() else "H.265"])
        return self.tr("box_info", about.getReceiverName(), about.getChipset(), video)

    def tr(self, key, *args):
        if key == "page1_help_desc" and not self.are4K():
            return _("The list shows the resolutions supported by both the receiver and the TV. Choose a 50 Hz mode for European channels. A new resolution is kept only after confirmation; without an answer, the previous resolution returns after 20 seconds.")
        if key in TEXTE_PORNIRE_SIMPLA:
            return _(TEXTE_PORNIRE_SIMPLA[key])
        lang = getattr(self, "selected_lang", "ro_RO")
        if lang in ("ka_GE", "zh_CN") and not areFontulLimbii(lang):
            lang = "en_EN"
        texts = WIZARD_TRANSLATIONS.get(lang, WIZARD_TRANSLATIONS.get("en_EN", WIZARD_TRANSLATIONS["ro_RO"]))
        txt = texts.get(key, WIZARD_TRANSLATIONS["ro_RO"].get(key, key))
        if args:
            try:
                return txt.format(*args)
            except Exception:
                return txt
        return txt

    def updateBottomButtons(self):
        self["Title"].setText(self.tr("title"))
        if self.currentStep == self.STEP_PREZENTARE:
            self["key_red"].setText(self.tr("btn_back"))
            self["key_green"].setText(self.tr("btn_finish"))
        else:
            self["key_red"].setText("")
            self["key_green"].setText(self.tr("btn_finish"))
        self["key_yellow"].setText(_("Configurează Wi-Fi") if self.currentStep == self.STEP_CONFIG and self.wifiLaPornire() else "")
        self["key_blue"].setText(_("Funcțiile receptorului") if self.currentStep == self.STEP_CONFIG else "")

    def onLanguageChanged(self, configElement):
        """cfg_lang notification (on LEFT / RIGHT and on selection from the list): language is applied on the spot, and the page
        is rewritten in the chosen language"""
        self.selected_lang = configElement.value
        if not getattr(self, "_limbaAutomata", False):
            self._limbaAtinsa = True
        try:
            language.activateLanguage(self.selected_lang)
        except Exception as e:
            print("[HdsStartWizard] activateLanguage err:", e)
        if self.currentStep == self.STEP_CONFIG:
            self.setStep(self.STEP_CONFIG)
        else:
            self.updateBottomButtons()

    def initWizardConfigs(self):
        # 1. All Enigma2 languages available in the system, with Romanian in the first position
        current_lang = language.getActiveLanguage()
        native_map = {
            "ro_RO": "Română (România)",
            "en_EN": "English (UK / US)",
            "de_DE": "Deutsch (Deutschland)",
            "hu_HU": "Magyar (Magyarország)",
            "fr_FR": "Français (France)",
            "it_IT": "Italiano (Italia)",
            "es_ES": "Español (España)",
            "ru_RU": "Русский (Россия)",
            "tr_TR": "Türkçe (Türkiye)",
            "el_GR": "Ελληνικά (Ελλάδα)",
            "pl_PL": "Polski (Polska)",
            "nl_NL": "Nederlands (Nederland)",
            "cs_CZ": "Čeština (Česká republika)",
            "sk_SK": "Slovenčina (Slovensko)",
            "hr_HR": "Hrvatski (Hrvatska)",
            "sr_YU": "Srpski (Srbija)",
            "bg_BG": "Български (България)",
            "ka_GE": "ქართული (საქართველო)",
            "zh_CN": "Chinese (中文)",  # like Arabic: Latin part first, readable and without ideogram font
            "uk_UA": "Українська (Україна)",
            "uz_UZ": "O‘zbekcha (O‘zbekiston)",
            "sq_AL": "Shqip (Shqipëri)",
            "pt_PT": "Português (Portugal)",
            "da_DK": "Dansk (Danmark)",
            "sv_SE": "Svenska (Sverige)",
            "no_NO": "Norsk (Norge)",
            "fi_FI": "Suomi (Suomi)",
            # Latin name first: first strong letter is left-to-right, so the row aligns to the left like the others
            # (a paragraph starting with an Arabic letter is right-aligned by lib/gdi/font.cpp)
            "ar_AE": "Arabic (العربية)",
            "ca_AD": "Català (Andorra)",
            "et_EE": "Eesti (Eesti)",
            "fy_x-FY": "Frysk (Nederlân)",
            "is_IS": "Íslenska (Ísland)",
            "lv_LV": "Latviešu (Latvija)",
            "lt_LT": "Lietuvių (Lietuva)",
            "sl_SI": "Slovenščina (Slovenija)",
        }
        if current_lang != "zh_CN" or not areFontulLimbii("zh_CN"):
            native_map["zh_CN"] = "Chinese"  # its font is in use only while the menu is in Chinese; otherwise "Chinese ()"

        lang_choices = []
        try:
            # and languages from the feed (small image: 15 in image), with their label; choosing one downloads it alone
            # (salveazaLimba), including on receivers with small flash without a stick.
            try:
                from Components.Language import etichetaFaraCatalog, limbiPeStick
                raw_langs = language.getLanguageList(suplimentare=True)
                eticheta = etichetaFaraCatalog()
            except ImportError:
                raw_langs, eticheta = language.getLanguageList(), ""
            cu_catalog = getattr(language, "lang", None)
            for item in raw_langs:
                code = item[0]
                name = native_map.get(code, item[1][0] if len(item[1]) > 0 else code)
                if eticheta and cu_catalog is not None and code not in cu_catalog:
                    name += " " + eticheta
                if code != "ro_RO":
                    lang_choices.append((code, name))
        except Exception as e:
            print("[HdsStartWizard] Eroare getLanguageList:", e)

        if not lang_choices:
            for c, n in [("en_EN", "English"), ("de_DE", "Deutsch"), ("hu_HU", "Magyar")]:
                lang_choices.append((c, n))

        lang_choices.sort(key=lambda x: cheieSortare(x[1]))
        lang_choices.insert(0, ("ro_RO", native_map["ro_RO"]))

        # start language: the one already chosen by the user (settings), otherwise the country language at boot, otherwise
        # English (Components/HdsLimbaTara.py; Romanian only for Romania and Moldova); user changes it from its row
        self._coduriLimbi = [c for c, _n in lang_choices]
        chosen_default = self.limbaDeInceput(self._coduriLimbi)
        self.selected_lang = chosen_default
        try:
            language.activateLanguage(chosen_default)
        except Exception:
            pass
        self.cfg_lang = ConfigSelection(default=chosen_default, choices=lang_choices)
        self.cfg_lang.addNotifier(self.onLanguageChanged, initial_call=False)

        # 2. Video: 2160p, 1080p, 1080i and 720p at 50 and 60 Hz, only those offered by the driver and accepted by the
        # TV (screenModes, with videomode_preferred read again: TV can be turned on after the receiver), in the order
        # from Settings > Video, plus the mode already chosen there (config.av.hds_videomode), which is also highlighted;
        # selection is saved to config and remains after zap and reboot. Labels are the same in any language
        # (VideoOutput.modeLabel); "Recommended" is in help. Without video output (PC tests): fallback list.
        video_current = None
        video_choices = []
        vo = VideoOutputModule.videoOutput if VideoOutputModule is not None else None
        if vo is not None:
            el = VideoOutputModule.configElement("hds_videomode")
            video_current = el.value if el is not None else None
            keep = [video_current] if video_current else []
            vo.readPreferred()
            modes = VideoOutputModule.wizardModes(vo.screenModes(keep), keep)
            video_choices = [(m, VideoOutputModule.modeLabel(m)) for m in modes or vo.screenModes(keep)]
        if not video_choices:
            video_choices = list(REZOLUTII_REZERVA)
        coduri = [c[0] for c in video_choices]
        if video_current not in coduri:
            video_current = REZOLUTIE_IMPLICITA if REZOLUTIE_IMPLICITA in coduri else coduri[0]
        self.cfg_videomode = ConfigSelection(default=video_current, choices=video_choices)

    def startWizard(self):
        print("[HdsStartWizard] pagina 1: limba si rezolutia")
        self.setStep(self.STEP_CONFIG)
        self.pornesteCeasulLimbii()
        self.hdsDetectie = None
        try:
            from Components.HdsProbaPorturi import laPrimaPornire
            slots = self.tunereAntena()
            if slots:
                self.hdsDetectie = laPrimaPornire(self.session, slots[0])
                if self.hdsDetectie:
                    self.onClose.append(self.hdsDetectie.opreste)
        except Exception as e:
            print("[HdsStartWizard] antenna check unavailable: %s" % type(e).__name__)

    @staticmethod
    def modulLimbaTara():
        """Components/HdsLimbaTara.py, or None (PC tests without it)"""
        try:
            from Components import HdsLimbaTara
            return HdsLimbaTara
        except ImportError:
            return None

    def limbaDeInceput(self, coduri):
        """language with which 1 page opens, from `coduri` (Components/HdsLimbaTara.limbaDeInceput)"""
        M = self.modulLimbaTara()
        if M is None:
            return "en_EN" if "en_EN" in coduri else coduri[0]
        return M.limbaDeInceput(coduri)

    def pornesteCeasulLimbii(self):
        """while country is still being searched, a clock at INTERVAL_MS (verificaLimbaTarii); without eTimer (PC), nothing"""
        M = self.modulLimbaTara()
        if M is None or not M.inLucru() or self._ceasLimba is not None:
            return
        try:
            from enigma import eTimer
            self._ceasLimba = eTimer()
            self._ceasLimba.callback.append(self.verificaLimbaTarii)
            self._ceasLimba.start(M.INTERVAL_MS, False)
        except Exception as e:
            self._ceasLimba = None
            print("[HdsStartWizard] ceasul limbii: %r" % (e,))
            return
        if getattr(self, "onClose", None) is not None:
            self.onClose.append(self.opresteCeasulLimbii)

    def opresteCeasulLimbii(self):
        if self._ceasLimba is not None:
            self._ceasLimba.stop()
            self._ceasLimba = None

    def verificaLimbaTarii(self):
        """After country is found (Components/HdsLimbaTara.py), its language on the spot, with a log entry, only if the user has not touched
        the language row and is still on 1 page; otherwise their language remains."""
        M = self.modulLimbaTara()
        if M is not None and M.inLucru():
            return
        if not getattr(self, "execing", True):
            # another screen on top (list of languages or resolutions, resolution prompt): clock looks again
            return
        self.opresteCeasulLimbii()
        limba = M.limbaDupaTara(self._coduriLimbi) if M is not None else None
        if limba is None:
            return
        de_ce = M.deCe(self._coduriLimbi)
        if self._limbaAtinsa or self.currentStep != self.STEP_CONFIG:
            M.jurnal("%s; omul a ales sau a mers mai departe, ramane %s" % (de_ce, self.cfg_lang.value))
            return
        if limba == self.cfg_lang.value:
            M.jurnal("limba ramane %s: %s" % (limba, de_ce))
            return
        M.jurnal("limba schimbata pe loc in %s: %s" % (limba, de_ce))
        # cfg_lang notification (onLanguageChanged) applies language and rewrites page; user choice is not counted; row
        # where user is stays highlighted (setStep moves it to the first)
        try:
            rand = self["config"].getCurrentIndex()
        except Exception:
            rand = None
        self._limbaAutomata = True
        try:
            self.cfg_lang.value = limba
        finally:
            self._limbaAutomata = False
        if rand and self["config"].instance is not None:
            self["config"].instance.moveSelectionTo(rand)

    @staticmethod
    def valoareFixa(cfg):
        """read-only row for 2 page: a choice with a single value, the chosen one (LEFT / RIGHT changes nothing)"""
        return ConfigSelection(choices=[(cfg.value, cfg.getText())])

    @staticmethod
    def indiciuButoane():
        """TST2312A: a remote without coloured keys: how to reach GREEN with the arrows"""
        try:
            from Components.HdsSagetiButoane import indiciu
            rand = indiciu()
        except ImportError:
            rand = ""
        return "\n" + rand if rand else ""

    def setStep(self, step):
        """writes `step` page (STEP_CONFIG or STEP_PREZENTARE) in the chosen language"""
        self.currentStep = step
        self.updateBottomButtons()
        pagina = "page%d_" % step
        # not in Arabic: the title is drawn from the right, over it
        self["StepCounter"].setText(_("Prezentare opțională") if step == self.STEP_PREZENTARE and self.selected_lang != "ar_AE" else "")
        self["StepTitle"].setText(self.tr(pagina + "title"))
        self["StepDesc"].setText(self.tr(pagina + "desc") + self.indiciuButoane())
        self["HelpTitle"].setText(self.tr(pagina + "help_title"))
        self["HelpDesc"].setText(self.tr(pagina + "help_desc"))
        self["BoxInfo"].setText(self.textBoxInfo())
        self.setGlow(dpad=True, ok=True, colors=True)

        if step == self.STEP_CONFIG:
            from Components import HdsCititor
            self.cititor = HdsCititor.setare()
            self.list = [
                getConfigListEntry(self.tr("entry_lang"), self.cfg_lang),
                getConfigListEntry(self.tr("entry_video"), self.cfg_videomode),
                getConfigListEntry(_("Cititor de ecran"), self.cititor),
            ]
            self.hdsAntenaEntry = None
            self.hdsScanEntry = None
            if self.tunereAntena():
                self.hdsAntenaEntry = getConfigListEntry(_("Antena și porturile LNB (OK)"), ConfigNothing())
                self.list.append(self.hdsAntenaEntry)
                self.hdsScanEntry = getConfigListEntry(_("Caută canale pe sateliții țării (OK)"), ConfigNothing())
                self.list.append(self.hdsScanEntry)
            self["FeatureTitle"].setText(self.tr("page1_feature_title"))
            from Components.HdsSetariSunet import notaVolum
            nota = notaVolum()
            self["FeatureText"].setText(HdsCititor.indiciu() + "\n" + (nota + "\n\n" if nota else "") + self.tr("page1_feature_desc"))
        else:
            # what was chosen, without highlighted row, and main receiver functions, from the beginning of the list.
            # 0.2.8: unique list from Components/HdsFunctii.py (same in "About" and web), grouped, in the chosen language
            # (po); without status signs, "in progress" hidden after date/menu.xml; without braces (does not pass through
            # .format()).
            self.list = [
                getConfigListEntry(self.tr("entry_lang"), self.valoareFixa(self.cfg_lang)),
                getConfigListEntry(self.tr("entry_video"), self.valoareFixa(self.cfg_videomode)),
            ]
            titlu, functii = listaFunctii()
            self["FeatureTitle"].setText(titlu)
            self["FeatureText"].setText(functii)

        self["config"].list = self.list
        self["config"].l.setList(self.list)
        if hasattr(self["config"].l, "setSeperation"):
            self["config"].l.setSeperation(400)
        self.potrivesteTextulMarit()
        if self["config"].instance is not None:
            self["config"].instance.setSelectionEnable(1 if step == self.STEP_CONFIG else 0)
            self["config"].instance.moveSelectionTo(0)

    def potrivesteTextulMarit(self):
        """The rows keep the font of the theme and 45 px (at 1080p), as many as they are. Three fit above the bottom border; a receiver
        with a satellite tuner has five on 1 page, so the list grows and the border moves down and shrinks (its text scrolls). The
        step description grows the same way when its text needs it (three rows in Georgian, and in others from 110 %).
        On the right, with enlarged text (Text size over 100 %, Components/HdsMarireText) or a help one row too long (Greek): help
        grows as needed and receiver box moves down, but at least three rows remain; when help still doesn't fit, its font decreases
        (not below size at 100 %), and what no longer fits in the receiver box is cut after the last word, with "..."."""
        try:
            from Components import HdsMarireText as M
            if self.instance is None:
                return
            if getattr(self, "_asezare", None) is None:
                self._asezare = M.Asezare(self)
            a = self._asezare
            a.refa()
            if self.selected_lang == "ar_AE":
                for nume in ("StepDesc", "HelpDesc", "BoxInfo"):
                    e = self[nume].instance
                    M.puneMarime(e, a.marimeSkin(e))
                    self[nume].setText(randuriIntregi(e, self[nume].getText()))
                sl = self["FeatureText"]
                sl.setText(randuriIntregi(sl.long_text, sl.message))
            contor = self["StepCounter"].instance
            sk = a.dinSkin(contor)
            nevoie = M.latimeRand(contor) + 4 if self["StepCounter"].getText() else 0
            if sk and nevoie > sk[2]:
                # "Optional tour" longer than its box (Bulgarian, Georgian): the box grows to the left, up to the title before it
                stanga = max([0] + [e[1] + min(e[3], M.latimeText(e[0])) + 24 for e in a.elemente if e[0] is not contor and
                    e[1] < sk[0] and e[2] < sk[1] + sk[3] and e[2] + e[4] > sk[1] and hasattr(e[0], "calculateSize")])
                stanga = min(sk[0], max(stanga, sk[0] + sk[2] - nevoie))
                a.pune(contor, stanga, sk[1], sk[0] + sk[2] - stanga, sk[3])
            desc = self["StepDesc"].instance
            jos = a.cuprinde(self["FeatureText"].instance) or a.dinSkin(self["FeatureText"].instance)
            sk = a.dinSkin(desc)
            lista = self["config"].instance
            skL = a.dinSkin(lista)
            coborat = 0
            if jos and sk:
                nevoie = M.inaltimeText(desc)
                # at 100 % only for a whole row that does not fit: a pixel of the broad measure moves nothing
                if M.marit() or nevoie > sk[3] + M.marimeFont(desc) // 2:
                    coborat = a.creste(desc, nevoie, jos[1] + jos[3], maxim=jos[3] // 3)
            if jos and skL:
                # The place of the list, down to the border, holds three rows (45 px at 1080p, 30 at 720p). What the rows need beyond it
                # moves the border; 8 px stay free above it, so that with five rows 11 rows of its text remain (all of it in most languages).
                loc = jos[1] - skL[1]
                rand = M.inaltimeCod((loc - loc // 12) // 3)
                loc -= loc // 18
                nevoie = rand * len(self.list)
                lipsa = max(0, min(nevoie - loc, jos[3] * 2 // 3 - coborat))
                a.creste(lista, skL[3] + lipsa, jos[1] + jos[3], mutat=coborat)
                a.pune(lista, skL[0], skL[1] + coborat, skL[2], max(skL[3], min(nevoie, loc + lipsa)))
                self["config"].l.setItemHeight(rand)
            ajutor, info = self["HelpDesc"].instance, self["BoxInfo"].instance
            skA, skI, panou = a.dinSkin(ajutor), a.dinSkin(info), a.cuprinde(info)
            if skA and not M.marit() and M.inaltimeText(ajutor) <= skA[3] + M.marimeFont(ajutor) // 2:
                return
            if skA and skI:
                if panou is None or panou[3] > 2 * skI[3]:
                    panou = skI     # without own panel (the one found is the window background)
                margine = panou[1] + panou[3]
                rest = (skI[1] - panou[1]) + (margine - skI[1] - skI[3]) + (panou[1] - skA[1] - skA[3])
                textInfo = self["BoxInfo"].getText()
                minimInfo = min(M.inaltimeText(info), M.marimeFont(info) * 3 * 14 // 10 + 4)
                loc = margine - skA[1] - rest - minimInfo
                M.puneMarime(ajutor, a.marimeSkin(ajutor))      # the other page may have left it smaller
                d = a.creste(ajutor, min(M.inaltimeText(ajutor), loc), margine)
                # when it still doesn't fit (125-130 %), help font decreases, but not below size at 100 %
                M.potrivesteFont(ajutor, skA[3] + d, a.marimeSkin(ajutor))
                textAjutor = self["HelpDesc"].getText()
                self["HelpDesc"].setText(M.scurtatPeInaltime(ajutor, textAjutor, skA[3] + d))
                self["BoxInfo"].setText(M.scurtatPeInaltime(info, textInfo, skI[3] - d))
        except Exception as e:
            print("[HdsStartWizard] asezarea paginii: %s" % e)

    def setGlow(self, dpad=False, ok=False, colors=False):
        try:
            if "rc_glow_dpad" in self and self["rc_glow_dpad"].instance:
                if dpad:
                    self["rc_glow_dpad"].show()
                else:
                    self["rc_glow_dpad"].hide()

            if "rc_glow_ok" in self and self["rc_glow_ok"].instance:
                if ok:
                    self["rc_glow_ok"].show()
                else:
                    self["rc_glow_ok"].hide()

            if "rc_glow_colors" in self and self["rc_glow_colors"].instance:
                if colors:
                    self["rc_glow_colors"].show()
                else:
                    self["rc_glow_colors"].hide()
        except Exception as e:
            print("[HdsStartWizard] setGlow error:", e)

    def salveazaLimba(self):
        """language chosen on 1 page: activated and written to disk (config.osd.language)"""
        chosen = self.cfg_lang.value
        try:
            language.activateLanguage(chosen)
        except Exception as e:
            print("[HdsStartWizard] activateLanguage err:", e)
        config.osd.language.value = chosen
        config.osd.language.save()
        configfile.save()
        cu_catalog = getattr(language, "lang", None)
        if cu_catalog is not None and chosen not in cu_catalog:
            # language from feed: wizard remains in English, and receiver downloads and installs it itself, on the spot
            # (Components/HdsLimbaRestaurare.py); without internet, when network comes
            try:
                from Components import HdsLimbaRestaurare
                HdsLimbaRestaurare.cereAcum(self.session)
                from Components.HdsLimbiFeed import textAsteptare
                from Screens.MessageBox import MessageBox
                self.session.open(MessageBox, textAsteptare(chosen), type=MessageBox.TYPE_INFO, timeout=10)
            except Exception as e:
                print("[HdsStartWizard] descarcarea limbii:", e)
        else:
            try:
                from Components import HdsLimbaRestaurare
                HdsLimbaRestaurare.cereAcum(self.session, spus=True)
            except Exception as e:
                print("[HdsStartWizard] completarile limbii:", e)

    def salveazaVideo(self):
        """resolution chosen on 1 page (confirmed or unchanged): in config.av.hds_videomode and on disk"""
        # via config.av.hds_videomode: mode enters the three files videomode_50hz/60hz/24hz (videomode
        # only as fallback), is saved (configfile.save() below) and applied again at every
        # boot. "Frequency by channel" is not offered here: it remains as is (default No)
        mode = self.cfg_videomode.value
        vo = VideoOutputModule.videoOutput if VideoOutputModule is not None else None
        try:
            el = VideoOutputModule.configElement("hds_videomode") if vo is not None else None
            if el is None:
                print("[HdsStartWizard] fara iesire video, modul %s nu se aplica" % mode)
            elif el.value != mode:
                if not vo.setMode(mode):
                    print("[HdsStartWizard] modul %s nu a putut fi aplicat" % mode)
            else:
                el.save()
        except Exception as e:
            print("[HdsStartWizard] VideoOutput apply error:", e)
        configfile.save()

    def keyOK(self):
        if self.currentStep == self.STEP_PREZENTARE:
            self.keyGreen()
            return
        cur = self["config"].getCurrent()
        if cur and cur[1] is self.cititor:
            self.keyRight()
            return
        if cur and cur == getattr(self, "hdsAntenaEntry", None):
            self.keyAntena()
            return
        if cur and cur == getattr(self, "hdsScanEntry", None):
            from Screens.ScanerSatelit import ScanerSatelit
            self.session.open(ScanerSatelit, 'operator')
            return
        if cur and len(cur) > 1 and isinstance(cur[1], ConfigSelection):
            self.openSelectionDropdown(cur[1])
        else:
            self.keyGreen()

    def openSelectionDropdown(self, cfg):
        choices_list = []
        current_idx = 0
        idx = 0
        raw_choices = getattr(cfg.choices, "choices", cfg.choices)
        if isinstance(raw_choices, list) and raw_choices and isinstance(raw_choices[0], tuple) and len(raw_choices[0]) >= 2:
            for item in raw_choices:
                val, name = item[0], item[1]
                choices_list.append((str(name), val))
                if val == cfg.value:
                    current_idx = idx
                idx += 1
        elif isinstance(raw_choices, dict):
            for val, name in raw_choices.items():
                choices_list.append((str(name), val))
                if val == cfg.value:
                    current_idx = idx
                idx += 1
        else:
            for val in cfg.choices:
                name = str(cfg.description[val]) if hasattr(cfg, "description") else str(val)
                choices_list.append((name, val))
                if val == cfg.value:
                    current_idx = idx
                idx += 1

        def onSelected(choice):
            if choice:
                val = choice[1]
                # language: cfg_lang notification (onLanguageChanged) applies language and rewrites page
                cfg.setValue(val)
                self["config"].invalidateCurrent()

        self.session.openWithCallback(
            onSelected,
            _listaAlegerilor(),
            title=self.tr("entry_lang") if cfg == self.cfg_lang else self.tr("entry_video"),
            list=choices_list,
            selection=current_idx
        )

    def keyLeft(self):
        if self.currentStep == self.STEP_PREZENTARE:
            self.scrollFeatureUp()
        elif self.getCurrentItem() is self.cititor:
            self.session.hdsCititor.comuta()
        else:
            # language: cfg_lang notification (onLanguageChanged) applies language and rewrites page
            ConfigListScreen.keyLeft(self)

    def keyRight(self):
        if self.currentStep == self.STEP_PREZENTARE:
            self.scrollFeatureDown()
        elif self.getCurrentItem() is self.cititor:
            self.session.hdsCititor.comuta()
        else:
            ConfigListScreen.keyRight(self)

    def keyUp(self):
        if self.currentStep == self.STEP_PREZENTARE:
            self.scrollFeatureUp()
        elif self["config"].instance is not None:
            self["config"].instance.moveSelection(self["config"].instance.moveUp)

    def keyDown(self):
        if self.currentStep == self.STEP_PREZENTARE:
            self.scrollFeatureDown()
        elif self["config"].instance is not None:
            self["config"].instance.moveSelection(self["config"].instance.moveDown)

    def keyGreen(self):
        # 1 page: language is saved anyway; a new resolution only after confirmation (continues in videoConfirmed). With
        # GREEN user received screen language: country language arrived later does not change it (verificaLimbaTarii)
        self._limbaAtinsa = True
        self.salveazaLimba()
        if self.askVideoMode():
            return
        self.salveazaVideo()
        self.finishWizard()

    @staticmethod
    def tunereAntena():
        try:
            from Components.NimManager import nimmanager
        except ImportError:
            return []
        return [n.slot for n in getattr(nimmanager, "nim_slots", [])
            if not n.empty and n.isSupported() and n.isCompatible("DVB-S") and not n.isFBCLink()]

    def keyAntena(self):
        """Existing settings; EXIT returns here without finishing wizard."""
        if getattr(self, "hdsDetectie", None):
            self.hdsDetectie.opreste()
        from Screens.Satconfig import NimSetup, NimSelection
        tunere = self.tunereAntena()
        if len(tunere) == 1:
            self.session.open(NimSetup, tunere[0])
        elif tunere:
            self.session.open(NimSelection)

    def keyPrezentare(self):
        """Optional reading; does not save and does not bypass video test."""
        if self.currentStep == self.STEP_CONFIG:
            self.setStep(self.STEP_PREZENTARE)

    @staticmethod
    def wifiLaPornire():
        try:
            from Components.HdsZgemma import disponibil, modelAcum
            return disponibil(modelAcum())
        except ImportError:
            return False

    def keyWifi(self):
        # We do not finish wizard and do not save language, tuners or network here.
        if self.currentStep != self.STEP_CONFIG or not self.wifiLaPornire():
            return
        try:
            from Components.Network import iNetwork
            adaptoare = sorted(iface for iface in iNetwork.getAdapterList() if iNetwork.isWirelessInterface(iface))
            if len(adaptoare) == 1:
                from Screens.WlanSetup import WlanScanScreen
                self.session.open(WlanScanScreen, adaptoare[0])
            else:
                from Screens.NetworkSetup import NetworkAdapterSelection
                self.session.open(NetworkAdapterSelection)
        except Exception:
            from Screens.MessageBox import MessageBox
            self.session.open(MessageBox, _("Configurarea Wi-Fi nu s-a putut deschide. Încearcă din nou."), type=MessageBox.TYPE_ERROR)

    def keyNimic(self):
        pass

    def keyExit(self):
        """EXIT and RED: from presentation back to configuration; GREEN finishes wizard."""
        if self.currentStep == self.STEP_PREZENTARE:
            self.setStep(self.STEP_CONFIG)

    def askVideoMode(self):
        """a new mode is tried on the TV and kept only with Yes (as in Settings > Video): a TV that does
        not accept the mode remains black, and the saved mode would apply again at every boot. True
        if the prompt or message that the driver refused the mode opened (step remains on screen)."""
        vo = VideoOutputModule.videoOutput if VideoOutputModule is not None else None
        el = VideoOutputModule.configElement("hds_videomode") if vo is not None else None
        mode = self.cfg_videomode.value
        if el is None or el.value == mode or mode not in vo.choices.get("videomode", []):
            return False
        from Screens.MessageBox import MessageBox
        rate = VideoOutputModule.configElement(vo.RATE_ATTR)
        self.videoPrevious = vo.snapshot()
        vo.apply({"videomode": mode, "rate_by_channel": rate is not None and rate.value})
        if vo.lastModeReached is False:
            # driver refused files: image did not change, so no prompt (a Yes would save an unseen
            # mode); files revert, step remains on screen
            vo.restore(self.videoPrevious)
            if el.value in self.cfg_videomode.choices:
                self.cfg_videomode.value = el.value
            self["config"].invalidateCurrent()
            self.session.open(MessageBox, _("The receiver did not accept the new video mode. The previous setting is back."), MessageBox.TYPE_INFO, timeout=5)
            return True
        # driver uses new files only when starting a video: running channel starts again, so new mode
        # is visible during prompt; without channel, prompt says mode applies when starting a
        # channel (and still doesn't save without Yes)
        if VideoOutputModule.applyNow(self.session.nav, vo):
            text = _("Is the picture shown correctly?\nWithout an answer the previous setting comes back.")
        else:
            text = _("The new mode is used when a channel starts. Keep it?\nWithout an answer the previous setting comes back.")
        self.session.openWithCallback(self.videoConfirmed, MessageBox, text,
            MessageBox.TYPE_YESNO, timeout=VIDEO_CONFIRM_SECONDS, default=False)
        return True

    def videoConfirmed(self, answer):
        vo = VideoOutputModule.videoOutput
        el = VideoOutputModule.configElement("hds_videomode")
        if answer:
            # already applied: only in config and on disk (salveazaVideo), then finish
            mode = self.cfg_videomode.value
            if mode not in el.choices:
                # list in Settings > Video holds only what TV accepts; chosen mode enters it
                VideoOutputModule.updateModeChoices(False, (mode,), vo)
            el.value = mode
            self.salveazaVideo()
            self.finishWizard()
            return
        vo.restore(self.videoPrevious)
        # previous mode is seen immediately (channel starts again)
        VideoOutputModule.applyNow(self.session.nav, vo)
        if el.value in self.cfg_videomode.choices:
            self.cfg_videomode.value = el.value
        self["config"].invalidateCurrent()
        from Screens.MessageBox import MessageBox
        self.session.open(MessageBox, _("The new video setting was not confirmed. The previous setting is back."), MessageBox.TYPE_INFO, timeout=5)

    def scrollFeatureUp(self):
        if "FeatureText" in self and hasattr(self["FeatureText"], "pageUp"):
            self["FeatureText"].pageUp()

    def scrollFeatureDown(self):
        if "FeatureText" in self and hasattr(self["FeatureText"], "pageDown"):
            self["FeatureText"].pageDown()

    def finishWizard(self):
        """Finish: first boot signs on disk (wizard no longer starts: StartWizard.py
        registers it on config.misc.firstrun), then wizard closes and interface opens main menu"""
        print("[HdsStartWizard] asistent terminat: firstrun=False, se deschide meniul principal")
        self.opresteCeasulLimbii()
        # ConfigSubsection.__getattr__ throws KeyError for a missing key, so it searches in content.items
        for key in ("firstrun", "languageselected", "defaultchosen", "videowizardenabled"):
            item = config.misc.content.items.get(key)
            if item is not None:
                item.value = False
                item.save()
        configfile.save()
        deschideMeniulPrincipal()
        # CAN2112B: what this image keeps for the stick and there is no stick: told once, here, before the first channel
        from Components import HdsCompletariAutomate
        if HdsCompletariAutomate.deAratat():
            HdsCompletariAutomate.arata(self.session, inchis=self.close)
            return
        # without return value: runNextScreen from mytest.py would stop interface (quitMainloop) with it
        self.close()
