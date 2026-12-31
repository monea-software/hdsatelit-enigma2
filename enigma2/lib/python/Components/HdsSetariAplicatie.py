# -*- coding: utf-8 -*-
# Copyright (C) 2026 moneasoftware.com & hdsatelit.com
# SPDX-License-Identifier: GPL-2.0-only
"""Setarile programelor PC, folosite de ecran si de interfata web."""
import configparser
import os
import tempfile

SETARI = "/etc/enigma2/hds-aplicatie.ini"
STARE = "/etc/enigma2/hds-fereastra.ini"
COMANDA = "/tmp/hds-aplicatie-comanda"
DESCHIDE = "/tmp/hds-aplicatie-deschide"
BARA = "/tmp/hds-aplicatie-bara.txt"
SCARI = (50, 67, 75, 100, 125, 150)
_CEAS = None

RO_EN = {
    "Setările aplicației": "Application settings",
    "Setări": "Settings",
    "Ecran întreg": "Full screen",
    "Pornește pe ecran întreg": "Start in full screen",
    "Pornire odată cu Windows": "Start with Windows",
    "Scara ferestrei": "Window scale",
    "Limba aplicației": "Application language",
    "Tunere PC și din rețea": "PC and network tuners",
    "Dosarul de date": "Data folder",
    "Versiunea": "Version",
    "Caută actualizări": "Check for updates",
    "M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg": "M menu · I info · E guide · Backspace back · F11 full screen",
    "Da": "Yes", "Nu": "No", "Închide": "Close",
    "Setările au fost aplicate.": "Settings applied.",
    "Setările aplicației sunt disponibile pe calculator.": "Application settings are available on a computer.",
    "Nu am putut salva setările: %s": "Could not save settings: %s",
}


# Traduceri locale ale setarilor PC, folosite si de bara proprie.
TRADUCERI = {'ro': {'Setările aplicației': 'Setările aplicației',
        'Ecran întreg': 'Ecran întreg',
        'Pornește pe ecran întreg': 'Pornește pe ecran întreg',
        'Pornire odată cu Windows': 'Pornire odată cu Windows',
        'Scara ferestrei': 'Scara ferestrei',
        'Limba aplicației': 'Limba aplicației',
        'Tunere PC și din rețea': 'Tunere PC și din rețea',
        'Dosarul de date': 'Dosarul de date',
        'Versiunea': 'Versiunea',
        'Caută actualizări': 'Caută actualizări',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M meniu · I info · E ghid · Backspace înapoi · F11 '
                                                                           'ecran întreg',
        'Da': 'Da',
        'Nu': 'Nu',
        'Închide': 'Închide',
        'Setările au fost aplicate.': 'Setările au fost aplicate.',
        'Setările aplicației sunt disponibile pe calculator.': 'Setările aplicației sunt disponibile pe calculator.',
        'Nu am putut salva setările: %s': 'Nu am putut salva setările: %s',
        'Setări': 'Setări'},
 'de': {'Setările aplicației': 'Anwendungseinstellungen',
        'Ecran întreg': 'Vollbild',
        'Pornește pe ecran întreg': 'Im Vollbild starten',
        'Pornire odată cu Windows': 'Mit Windows starten',
        'Scara ferestrei': 'Fensterskalierung',
        'Limba aplicației': 'Anwendungssprache',
        'Tunere PC și din rețea': 'PC- und Netzwerk-Tuner',
        'Dosarul de date': 'Datenordner',
        'Versiunea': 'Version',
        'Caută actualizări': 'Nach Updates suchen',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M Menü · I Info · E Programmführer · Backspace '
                                                                           'Zurück · F11 Vollbild',
        'Da': 'Ja',
        'Nu': 'Nein',
        'Închide': 'Schließen',
        'Setările au fost aplicate.': 'Einstellungen wurden übernommen.',
        'Setările aplicației sunt disponibile pe calculator.': 'Anwendungseinstellungen sind auf einem Computer verfügbar.',
        'Nu am putut salva setările: %s': 'Einstellungen konnten nicht gespeichert werden: %s',
        'Setări': 'Einstellungen'},
 'fr': {'Setările aplicației': "Paramètres de l'application",
        'Ecran întreg': 'Plein écran',
        'Pornește pe ecran întreg': 'Démarrer en plein écran',
        'Pornire odată cu Windows': 'Démarrer avec Windows',
        'Scara ferestrei': 'Échelle de la fenêtre',
        'Limba aplicației': "Langue de l'application",
        'Tunere PC și din rețea': 'Tuners PC et réseau',
        'Dosarul de date': 'Dossier de données',
        'Versiunea': 'Version',
        'Caută actualizări': 'Rechercher des mises à jour',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menu · I infos · E guide · Backspace retour · F11 '
                                                                           'plein écran',
        'Da': 'Oui',
        'Nu': 'Non',
        'Închide': 'Fermer',
        'Setările au fost aplicate.': 'Les paramètres ont été appliqués.',
        'Setările aplicației sunt disponibile pe calculator.': "Les paramètres de l'application sont disponibles sur ordinateur.",
        'Nu am putut salva setările: %s': "Impossible d'enregistrer les paramètres : %s",
        'Setări': 'Paramètres'},
 'it': {'Setările aplicației': "Impostazioni dell'applicazione",
        'Ecran întreg': 'Schermo intero',
        'Pornește pe ecran întreg': 'Avvia a schermo intero',
        'Pornire odată cu Windows': 'Avvia con Windows',
        'Scara ferestrei': 'Scala finestra',
        'Limba aplicației': "Lingua dell'applicazione",
        'Tunere PC și din rețea': 'Sintonizzatori PC e di rete',
        'Dosarul de date': 'Cartella dati',
        'Versiunea': 'Versione',
        'Caută actualizări': 'Verifica aggiornamenti',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menu · I info · E guida · Backspace indietro · F11 '
                                                                           'schermo intero',
        'Da': 'Sì',
        'Nu': 'No',
        'Închide': 'Chiudi',
        'Setările au fost aplicate.': 'Impostazioni applicate.',
        'Setările aplicației sunt disponibile pe calculator.': "Le impostazioni dell'applicazione sono disponibili su computer.",
        'Nu am putut salva setările: %s': 'Impossibile salvare le impostazioni: %s',
        'Setări': 'Impostazioni'},
 'es': {'Setările aplicației': 'Configuración de la aplicación',
        'Ecran întreg': 'Pantalla completa',
        'Pornește pe ecran întreg': 'Iniciar en pantalla completa',
        'Pornire odată cu Windows': 'Iniciar con Windows',
        'Scara ferestrei': 'Escala de ventana',
        'Limba aplicației': 'Idioma de la aplicación',
        'Tunere PC și din rețea': 'Sintonizadores de PC y de red',
        'Dosarul de date': 'Carpeta de datos',
        'Versiunea': 'Versión',
        'Caută actualizări': 'Buscar actualizaciones',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menú · I info · E guía · Backspace atrás · F11 '
                                                                           'pantalla completa',
        'Da': 'Sí',
        'Nu': 'No',
        'Închide': 'Cerrar',
        'Setările au fost aplicate.': 'Configuración aplicada.',
        'Setările aplicației sunt disponibile pe calculator.': 'La configuración de la aplicación está disponible en un '
                                                               'ordenador.',
        'Nu am putut salva setările: %s': 'No se pudo guardar la configuración: %s',
        'Setări': 'Configuración'},
 'pt': {'Setările aplicației': 'Configurações do aplicativo',
        'Ecran întreg': 'Tela cheia',
        'Pornește pe ecran întreg': 'Iniciar em tela cheia',
        'Pornire odată cu Windows': 'Iniciar com o Windows',
        'Scara ferestrei': 'Escala da janela',
        'Limba aplicației': 'Idioma do aplicativo',
        'Tunere PC și din rețea': 'Sintonizadores de PC e de rede',
        'Dosarul de date': 'Pasta de dados',
        'Versiunea': 'Versão',
        'Caută actualizări': 'Verificar atualizações',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menu · I info · E guia · Backspace voltar · F11 '
                                                                           'tela cheia',
        'Da': 'Sim',
        'Nu': 'Não',
        'Închide': 'Fechar',
        'Setările au fost aplicate.': 'Configurações aplicadas.',
        'Setările aplicației sunt disponibile pe calculator.': 'As configurações do aplicativo estão disponíveis em um '
                                                               'computador.',
        'Nu am putut salva setările: %s': 'Não foi possível salvar as configurações: %s',
        'Setări': 'Configurações'},
 'nl': {'Setările aplicației': 'App-instellingen',
        'Ecran întreg': 'Volledig scherm',
        'Pornește pe ecran întreg': 'Starten in volledig scherm',
        'Pornire odată cu Windows': 'Starten met Windows',
        'Scara ferestrei': 'Vensterschaal',
        'Limba aplicației': 'App-taal',
        'Tunere PC și din rețea': 'Pc- en netwerktuners',
        'Dosarul de date': 'Gegevensmap',
        'Versiunea': 'Versie',
        'Caută actualizări': 'Controleren op updates',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menu · I info · E gids · Backspace terug · F11 '
                                                                           'volledig scherm',
        'Da': 'Ja',
        'Nu': 'Nee',
        'Închide': 'Sluiten',
        'Setările au fost aplicate.': 'Instellingen toegepast.',
        'Setările aplicației sunt disponibile pe calculator.': 'App-instellingen zijn beschikbaar op een computer.',
        'Nu am putut salva setările: %s': 'Kan instellingen niet opslaan: %s',
        'Setări': 'Instellingen'},
 'pl': {'Setările aplicației': 'Ustawienia aplikacji',
        'Ecran întreg': 'Pełny ekran',
        'Pornește pe ecran întreg': 'Uruchamiaj na pełnym ekranie',
        'Pornire odată cu Windows': 'Uruchamiaj z systemem Windows',
        'Scara ferestrei': 'Skala okna',
        'Limba aplicației': 'Język aplikacji',
        'Tunere PC și din rețea': 'Tunery PC i sieciowe',
        'Dosarul de date': 'Folder danych',
        'Versiunea': 'Wersja',
        'Caută actualizări': 'Sprawdź aktualizacje',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menu · I info · E przewodnik · Backspace wstecz · '
                                                                           'F11 pełny ekran',
        'Da': 'Tak',
        'Nu': 'Nie',
        'Închide': 'Zamknij',
        'Setările au fost aplicate.': 'Zastosowano ustawienia.',
        'Setările aplicației sunt disponibile pe calculator.': 'Ustawienia aplikacji są dostępne na komputerze.',
        'Nu am putut salva setările: %s': 'Nie udało się zapisać ustawień: %s',
        'Setări': 'Ustawienia'},
 'cs': {'Setările aplicației': 'Nastavení aplikace',
        'Ecran întreg': 'Celá obrazovka',
        'Pornește pe ecran întreg': 'Spustit na celou obrazovku',
        'Pornire odată cu Windows': 'Spustit se systémem Windows',
        'Scara ferestrei': 'Měřítko okna',
        'Limba aplicației': 'Jazyk aplikace',
        'Tunere PC și din rețea': 'PC a síťové tunery',
        'Dosarul de date': 'Složka dat',
        'Versiunea': 'Verze',
        'Caută actualizări': 'Zkontrolovat aktualizace',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menu · I info · E průvodce · Backspace zpět · F11 '
                                                                           'celá obrazovka',
        'Da': 'Ano',
        'Nu': 'Ne',
        'Închide': 'Zavřít',
        'Setările au fost aplicate.': 'Nastavení použito.',
        'Setările aplicației sunt disponibile pe calculator.': 'Nastavení aplikace je dostupné na počítači.',
        'Nu am putut salva setările: %s': 'Nepodařilo se uložit nastavení: %s',
        'Setări': 'Nastavení'},
 'sk': {'Setările aplicației': 'Nastavenia aplikácie',
        'Ecran întreg': 'Celá obrazovka',
        'Pornește pe ecran întreg': 'Spustiť na celú obrazovku',
        'Pornire odată cu Windows': 'Spustiť so systémom Windows',
        'Scara ferestrei': 'Mierka okna',
        'Limba aplicației': 'Jazyk aplikácie',
        'Tunere PC și din rețea': 'PC a sieťové tunery',
        'Dosarul de date': 'Priečinok údajov',
        'Versiunea': 'Verzia',
        'Caută actualizări': 'Skontrolovať aktualizácie',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menu · I info · E sprievodca · Backspace späť · '
                                                                           'F11 celá obrazovka',
        'Da': 'Áno',
        'Nu': 'Nie',
        'Închide': 'Zavrieť',
        'Setările au fost aplicate.': 'Nastavenia boli použité.',
        'Setările aplicației sunt disponibile pe calculator.': 'Nastavenia aplikácie sú dostupné na počítači.',
        'Nu am putut salva setările: %s': 'Nastavenia sa nepodarilo uložiť: %s',
        'Setări': 'Nastavenia'},
 'hu': {'Setările aplicației': 'Alkalmazásbeállítások',
        'Ecran întreg': 'Teljes képernyő',
        'Pornește pe ecran întreg': 'Indítás teljes képernyőn',
        'Pornire odată cu Windows': 'Indítás a Windows rendszerrel',
        'Scara ferestrei': 'Ablakméretarány',
        'Limba aplicației': 'Alkalmazás nyelve',
        'Tunere PC și din rețea': 'PC-s és hálózati tunerek',
        'Dosarul de date': 'Adatmappa',
        'Versiunea': 'Verzió',
        'Caută actualizări': 'Frissítések keresése',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menü · I infó · E műsorújság · Backspace vissza · '
                                                                           'F11 teljes képernyő',
        'Da': 'Igen',
        'Nu': 'Nem',
        'Închide': 'Bezárás',
        'Setările au fost aplicate.': 'Beállítások alkalmazva.',
        'Setările aplicației sunt disponibile pe calculator.': 'Az alkalmazásbeállítások számítógépen érhetők el.',
        'Nu am putut salva setările: %s': 'Nem sikerült menteni a beállításokat: %s',
        'Setări': 'Beállítások'},
 'ru': {'Setările aplicației': 'Настройки приложения',
        'Ecran întreg': 'Полный экран',
        'Pornește pe ecran întreg': 'Запускать в полноэкранном режиме',
        'Pornire odată cu Windows': 'Запускать с Windows',
        'Scara ferestrei': 'Масштаб окна',
        'Limba aplicației': 'Язык приложения',
        'Tunere PC și din rețea': 'ТВ-тюнеры ПК и сети',
        'Dosarul de date': 'Папка данных',
        'Versiunea': 'Версия',
        'Caută actualizări': 'Проверить обновления',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M меню · I инфо · E телегид · Backspace назад · F11 '
                                                                           'полный экран',
        'Da': 'Да',
        'Nu': 'Нет',
        'Închide': 'Закрыть',
        'Setările au fost aplicate.': 'Настройки применены.',
        'Setările aplicației sunt disponibile pe calculator.': 'Настройки приложения доступны на компьютере.',
        'Nu am putut salva setările: %s': 'Не удалось сохранить настройки: %s',
        'Setări': 'Настройки'},
 'uk': {'Setările aplicației': 'Налаштування програми',
        'Ecran întreg': 'Повний екран',
        'Pornește pe ecran întreg': 'Запускати на весь екран',
        'Pornire odată cu Windows': 'Запускати разом із Windows',
        'Scara ferestrei': 'Масштаб вікна',
        'Limba aplicației': 'Мова програми',
        'Tunere PC și din rețea': 'Тюнери ПК та мережі',
        'Dosarul de date': 'Папка даних',
        'Versiunea': 'Версія',
        'Caută actualizări': 'Перевірити оновлення',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M меню · I інфо · E гід · Backspace назад · F11 '
                                                                           'повний екран',
        'Da': 'Так',
        'Nu': 'Ні',
        'Închide': 'Закрити',
        'Setările au fost aplicate.': 'Налаштування застосовано.',
        'Setările aplicației sunt disponibile pe calculator.': "Налаштування програми доступні на комп'ютері.",
        'Nu am putut salva setările: %s': 'Не вдалося зберегти налаштування: %s',
        'Setări': 'Налаштування'},
 'tr': {'Setările aplicației': 'Uygulama ayarları',
        'Ecran întreg': 'Tam ekran',
        'Pornește pe ecran întreg': 'Tam ekranda başlat',
        'Pornire odată cu Windows': 'Windows ile başlat',
        'Scara ferestrei': 'Pencere ölçeği',
        'Limba aplicației': 'Uygulama dili',
        'Tunere PC și din rețea': 'PC ve ağ alıcıları',
        'Dosarul de date': 'Veri klasörü',
        'Versiunea': 'Sürüm',
        'Caută actualizări': 'Güncellemeleri denetle',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menü · I bilgi · E rehber · Backspace geri · F11 '
                                                                           'tam ekran',
        'Da': 'Evet',
        'Nu': 'Hayır',
        'Închide': 'Kapat',
        'Setările au fost aplicate.': 'Ayarlar uygulandı.',
        'Setările aplicației sunt disponibile pe calculator.': 'Uygulama ayarları bilgisayarda kullanılabilir.',
        'Nu am putut salva setările: %s': 'Ayarlar kaydedilemedi: %s',
        'Setări': 'Ayarlar'},
 'bg': {'Setările aplicației': 'Настройки на приложението',
        'Ecran întreg': 'Цял екран',
        'Pornește pe ecran întreg': 'Стартиране на цял екран',
        'Pornire odată cu Windows': 'Стартиране с Windows',
        'Scara ferestrei': 'Мащаб на прозореца',
        'Limba aplicației': 'Език на приложението',
        'Tunere PC și din rețea': 'Тунери за компютър и мрежа',
        'Dosarul de date': 'Папка с данни',
        'Versiunea': 'Версия',
        'Caută actualizări': 'Проверка за актуализации',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M меню · I инфо · E справочник · Backspace назад · '
                                                                           'F11 цял екран',
        'Da': 'Да',
        'Nu': 'Не',
        'Închide': 'Затвори',
        'Setările au fost aplicate.': 'Настройките са приложени.',
        'Setările aplicației sunt disponibile pe calculator.': 'Настройките на приложението са налични на компютър.',
        'Nu am putut salva setările: %s': 'Неуспешно запазване на настройките: %s',
        'Setări': 'Настройки'},
 'el': {'Setările aplicației': 'Ρυθμίσεις εφαρμογής',
        'Ecran întreg': 'Πλήρης οθόνη',
        'Pornește pe ecran întreg': 'Εκκίνηση σε πλήρη οθόνη',
        'Pornire odată cu Windows': 'Εκκίνηση με τα Windows',
        'Scara ferestrei': 'Κλίμακα παραθύρου',
        'Limba aplicației': 'Γλώσσα εφαρμογής',
        'Tunere PC și din rețea': 'Δέκτες PC και δικτύου',
        'Dosarul de date': 'Φάκελος δεδομένων',
        'Versiunea': 'Έκδοση',
        'Caută actualizări': 'Έλεγχος για ενημερώσεις',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M μενού · I πληροφορίες · E οδηγός · Backspace πίσω '
                                                                           '· F11 πλήρης οθόνη',
        'Da': 'Ναι',
        'Nu': 'Όχι',
        'Închide': 'Κλείσιμο',
        'Setările au fost aplicate.': 'Οι ρυθμίσεις εφαρμόστηκαν.',
        'Setările aplicației sunt disponibile pe calculator.': 'Οι ρυθμίσεις εφαρμογής είναι διαθέσιμες σε υπολογιστή.',
        'Nu am putut salva setările: %s': 'Αδυναμία αποθήκευσης ρυθμίσεων: %s',
        'Setări': 'Ρυθμίσεις'},
 'hr': {'Setările aplicației': 'Postavke aplikacije',
        'Ecran întreg': 'Puni zaslon',
        'Pornește pe ecran întreg': 'Pokreni na punom zaslonu',
        'Pornire odată cu Windows': 'Pokreni sa sustavom Windows',
        'Scara ferestrei': 'Skaliranje prozora',
        'Limba aplicației': 'Jezik aplikacije',
        'Tunere PC și din rețea': 'PC i mrežni tuneri',
        'Dosarul de date': 'Mapa podataka',
        'Versiunea': 'Verzija',
        'Caută actualizări': 'Provjeri ažuriranja',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M izbornik · I informacije · E vodič · Backspace '
                                                                           'natrag · F11 puni zaslon',
        'Da': 'Da',
        'Nu': 'Ne',
        'Închide': 'Zatvori',
        'Setările au fost aplicate.': 'Postavke su primijenjene.',
        'Setările aplicației sunt disponibile pe calculator.': 'Postavke aplikacije dostupne su na računalu.',
        'Nu am putut salva setările: %s': 'Nije moguće spremiti postavke: %s',
        'Setări': 'Postavke'},
 'sr': {'Setările aplicației': 'Подешавања апликације',
        'Ecran întreg': 'Цео екран',
        'Pornește pe ecran întreg': 'Покрени на целом екрану',
        'Pornire odată cu Windows': 'Покрени са системом Windows',
        'Scara ferestrei': 'Размера прозора',
        'Limba aplicației': 'Језик апликације',
        'Tunere PC și din rețea': 'PC и мрежни тјунери',
        'Dosarul de date': 'Фасцикла података',
        'Versiunea': 'Верзија',
        'Caută actualizări': 'Провери ажурирања',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M мени · I инфо · E водич · Backspace назад · F11 '
                                                                           'цео екран',
        'Da': 'Да',
        'Nu': 'Не',
        'Închide': 'Затвори',
        'Setările au fost aplicate.': 'Подешавања су примењена.',
        'Setările aplicației sunt disponibile pe calculator.': 'Подешавања апликације су доступна на рачунару.',
        'Nu am putut salva setările: %s': 'Није могуће сачувати подешавања: %s',
        'Setări': 'Подешавања'},
 'ar': {'Setările aplicației': 'إعدادات التطبيق',
        'Ecran întreg': 'ملء الشاشة',
        'Pornește pe ecran întreg': 'البدء بملء الشاشة',
        'Pornire odată cu Windows': 'التشغيل مع Windows',
        'Scara ferestrei': 'مقياس النافذة',
        'Limba aplicației': 'لغة التطبيق',
        'Tunere PC și din rețea': 'موالفات الكمبيوتر والشبكة',
        'Dosarul de date': 'مجلد البيانات',
        'Versiunea': 'الإصدار',
        'Caută actualizări': 'التحقق من التحديثات',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M القائمة · I معلومات · E الدليل · Backspace رجوع · '
                                                                           'F11 ملء الشاشة',
        'Da': 'نعم',
        'Nu': 'لا',
        'Închide': 'إغلاق',
        'Setările au fost aplicate.': 'تم تطبيق الإعدادات.',
        'Setările aplicației sunt disponibile pe calculator.': 'تتوفر إعدادات التطبيق على الكمبيوتر.',
        'Nu am putut salva setările: %s': 'تعذر حفظ الإعدادات: %s',
        'Setări': 'الإعدادات'},
 'ka': {'Setările aplicației': 'აპლიკაციის პარამეტრები',
        'Ecran întreg': 'მთლიანი ეკრანი',
        'Pornește pe ecran întreg': 'მთლიან ეკრანზე გაშვება',
        'Pornire odată cu Windows': 'Windows-თან ერთად გაშვება',
        'Scara ferestrei': 'ფანჯრის მასშტაბი',
        'Limba aplicației': 'აპლიკაციის ენა',
        'Tunere PC și din rețea': 'PC და ქსელის ტიუნერები',
        'Dosarul de date': 'მონაცემთა საქაღალდე',
        'Versiunea': 'ვერსია',
        'Caută actualizări': 'განახლებების შემოწმება',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M მენიუ · I ინფორმაცია · E გიდი · Backspace უკან · F11 მთლიანი ეკრანი',
        'Da': 'დიახ',
        'Nu': 'არა',
        'Închide': 'დახურვა',
        'Setările au fost aplicate.': 'პარამეტრები გამოყენებულია.',
        'Setările aplicației sunt disponibile pe calculator.': 'აპლიკაციის პარამეტრები ხელმისაწვდომია კომპიუტერზე.',
        'Nu am putut salva setările: %s': 'პარამეტრების შენახვა ვერ მოხერხდა: %s',
        'Setări': 'პარამეტრები'},
 'zh': {'Setările aplicației': '应用程序设置',
        'Ecran întreg': '全屏',
        'Pornește pe ecran întreg': '以全屏启动',
        'Pornire odată cu Windows': '随 Windows 启动',
        'Scara ferestrei': '窗口缩放',
        'Limba aplicației': '应用程序语言',
        'Tunere PC și din rețea': 'PC 和网络调谐器',
        'Dosarul de date': '数据文件夹',
        'Versiunea': '版本',
        'Caută actualizări': '检查更新',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M 菜单 · I 信息 · E 指南 · Backspace 返回 · F11 全屏',
        'Da': '是',
        'Nu': '否',
        'Închide': '关闭',
        'Setările au fost aplicate.': '设置已应用。',
        'Setările aplicației sunt disponibile pe calculator.': '应用程序设置可在计算机上使用。',
        'Nu am putut salva setările: %s': '无法保存设置：%s',
        'Setări': '设置'},
 'en': {'Setările aplicației': 'Application settings',
        'Ecran întreg': 'Full screen',
        'Pornește pe ecran întreg': 'Start in full screen',
        'Pornire odată cu Windows': 'Start with Windows',
        'Scara ferestrei': 'Window scale',
        'Limba aplicației': 'Application language',
        'Tunere PC și din rețea': 'PC and network tuners',
        'Dosarul de date': 'Data folder',
        'Versiunea': 'Version',
        'Caută actualizări': 'Check for updates',
        'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menu · I info · E guide · Backspace back · F11 '
                                                                           'full screen',
        'Da': 'Yes',
        'Nu': 'No',
        'Închide': 'Close',
        'Setările au fost aplicate.': 'Settings applied.',
        'Setările aplicației sunt disponibile pe calculator.': 'Application settings are available on a computer.',
        'Nu am putut salva setările: %s': 'Could not save settings: %s',
        'Setări': 'Settings'},
 'ptbr': {'Setările aplicației': 'Configurações do aplicativo',
          'Ecran întreg': 'Tela cheia',
          'Pornește pe ecran întreg': 'Iniciar em tela cheia',
          'Pornire odată cu Windows': 'Iniciar com o Windows',
          'Scara ferestrei': 'Escala da janela',
          'Limba aplicației': 'Idioma do aplicativo',
          'Tunere PC și din rețea': 'Sintonizadores de PC e de rede',
          'Dosarul de date': 'Pasta de dados',
          'Versiunea': 'Versão',
          'Caută actualizări': 'Verificar atualizações',
          'M meniu · I info · E ghid · Backspace înapoi · F11 ecran întreg': 'M menu · I info · E guia · Backspace voltar · F11 '
                                                                             'tela cheia',
          'Da': 'Sim',
          'Nu': 'Não',
          'Închide': 'Fechar',
          'Setările au fost aplicate.': 'Configurações aplicadas.',
          'Setările aplicației sunt disponibile pe calculator.': 'As configurações do aplicativo estão disponíveis em um '
                                                                 'computador.',
          'Nu am putut salva setările: %s': 'Não foi possível salvar as configurações: %s',
          'Setări': 'Configurações'}}

def pe_pc():
    return bool(os.environ.get("HDS_PROGRAM")) or os.path.exists("/etc/hdsatelit-os")


def text(s):
    try:
        import builtins
        translated = getattr(builtins, "_", lambda v: v)(s)
        if translated != s:
            return translated
    except Exception:
        pass
    cod = limba().lower().replace("-", "_")
    tinta = "ptbr" if cod in ("pt_br", "ptbr") else cod.split("_", 1)[0]
    return TRADUCERI.get(tinta, TRADUCERI["en"]).get(s, RO_EN.get(s, s))


def actualizeaza_limba():
    # Intrarea din meniul comun foloseste gettext, acelasi catalog ca restul meniului.
    import builtins
    catalog = getattr(getattr(builtins, "_", None), "__self__", None)
    intrari = getattr(catalog, "_catalog", None)
    if intrari is not None:
        cod = limba().lower().replace("-", "_")
        tinta = "ptbr" if cod in ("pt_br", "ptbr") else cod.split("_", 1)[0]
        intrari["Setările aplicației"] = TRADUCERI.get(tinta, TRADUCERI["en"])["Setările aplicației"]
    exporta_bara()


def exporta_bara():
    _atomic(BARA, text("Setări") + "\n" + text("Ecran întreg") + "\n")


def limba():
    try:
        # the active language first: the callbacks of a change run before the setting is written
        from Components.Language import language
        if language.getActiveLanguage():
            return language.getActiveLanguage()
    except (ImportError, AttributeError):
        pass
    try:
        from Components.config import config
        return config.osd.language.value or "en_EN"
    except (ImportError, AttributeError):
        return os.environ.get("HDS_LIMBA", "ro_RO")


def _atomic(cale, continut):
    folder = os.path.dirname(cale)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".hds-aplicatie-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(continut)
        os.replace(tmp, cale)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _citeste():
    cfg = configparser.ConfigParser()
    try:
        cfg.read(SETARI, encoding="utf-8")
    except (OSError, configparser.Error):
        pass
    return dict(cfg.items("aplicatie")) if cfg.has_section("aplicatie") else {}


FISIERE_LINUX = "https://stb.hdsatelit.com/descarcari/hd-satelit-linux/SHA256SUMS"
PAGINA_PC = "https://stb.hdsatelit.com/pc/"


def _cheieVersiune(text):
    return tuple(int(p) for p in text.split(" ")[0].split(".") if p.isdigit())


def versiune_noua_linux(curenta, deschide=None):
    """The newest published version of HD Satelit Linux when it is newer than this one, "" when it is not. Asks the server: only on a thread."""
    import re
    from urllib.request import Request, urlopen
    adresa = os.environ.get("HDS_VERSIUNI_LINUX") or FISIERE_LINUX
    with (deschide or urlopen)(Request(adresa, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) HD-Satelit-Linux"}), timeout=10) as r:
        gasite = re.findall(r"HDSatelit-([0-9][0-9.]*[0-9])-x86_64[.]AppImage", r.read(65536).decode("utf-8", "replace"))
    noua = max(gasite, key=_cheieVersiune)
    return noua if _cheieVersiune(noua) > _cheieVersiune(curenta) else ""


def _salveaza(valori):
    cfg = configparser.ConfigParser()
    cfg["aplicatie"] = dict(_citeste(), **{k: str(v) for k, v in valori.items()})
    from io import StringIO
    out = StringIO()
    cfg.write(out, space_around_delimiters=False)
    _atomic(SETARI, out.getvalue())


def _fullscreen(valori):
    try:
        with open(STARE, encoding="utf-8") as f:
            for row in f:
                if row.startswith("fullscreen="):
                    return row.strip().split("=", 1)[1] == "1"
    except OSError:
        pass
    return valori.get("fullscreen", "0") == "1"


def _lansator():
    return os.path.join(os.environ.get("HDS_PROGRAM", ""), "HDSatelit.exe")


def pornire_windows(valoare=None):
    if os.name != "nt":
        return False
    import winreg
    cheie = r"Software\Microsoft\Windows\CurrentVersion\Run"
    try:
        key = (winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, cheie, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE)
            if valoare is not None else winreg.OpenKey(winreg.HKEY_CURRENT_USER, cheie, 0, winreg.KEY_QUERY_VALUE))
    except FileNotFoundError:
        return False
    with key:
        if valoare is not None:
            if valoare:
                winreg.SetValueEx(key, "HDSatelit", 0, winreg.REG_SZ, '"%s"' % _lansator())
            else:
                try:
                    winreg.DeleteValue(key, "HDSatelit")
                except FileNotFoundError:
                    pass
        try:
            value, _kind = winreg.QueryValueEx(key, "HDSatelit")
            return value == '"%s"' % _lansator()
        except FileNotFoundError:
            return False


def stare():
    valori = _citeste()
    try:
        scara = int(valori.get("scara", "75"))
    except ValueError:
        scara = 75
    versiune = os.environ.get("HDS_VERSIUNE", "")
    try:
        import HdsActualizareWindows as A
        versiune = A.versiune_curenta() or versiune
    except ImportError:
        pass
    if not versiune:
        try:
            from Components.About import about
            versiune = about.getImageVersionString()
        except Exception:
            versiune = "0.8.1"
    try:
        autostart = pornire_windows()
    except OSError:
        autostart = False
    return {"result": pe_pc(), "fullscreen": _fullscreen(valori),
        "porneste_fullscreen": valori.get("porneste_fullscreen", "0") == "1",
        "autostart": autostart, "windows": os.name == "nt",
        "scara": scara if scara in SCARI else 75, "scari": list(SCARI),
        "limba": limba(), "date": (os.environ.get("HDS_RADACINA") or os.environ.get("HDS_DATA") or os.path.dirname(os.path.dirname(SETARI))).replace(chr(92), "/"),
        "versiune": versiune}


def limbi():
    try:
        from Components.Language import language
        return [(cod, date[0]) for cod, date in language.getLanguageList()]
    except ImportError:
        return [("ro_RO", "Română"), ("en_EN", "English")]


def seteaza(valori):
    if not pe_pc():
        return {"result": False, "message": text("Setările aplicației sunt disponibile pe calculator.")}
    schimbari = {}
    comenzi = []
    for key in ("fullscreen", "porneste_fullscreen", "autostart"):
        if key in valori:
            if str(valori[key]) not in ("0", "1"):
                raise ValueError(key)
            if key == "fullscreen":
                comenzi.append("fullscreen=" + str(valori[key]))
            elif key != "autostart":
                schimbari[key] = valori[key]
    if "scara" in valori:
        scara = int(valori["scara"])
        if scara not in SCARI:
            raise ValueError("scara")
        schimbari["scara"] = scara
        comenzi.append("scara=" + str(scara))
    if "limba" in valori:
        cod = valori["limba"]
        if cod not in dict(limbi()):
            raise ValueError("limba")
        from Components.config import config, configfile
        from Components.Language import language
        config.osd.language.value = cod
        config.osd.language.save()
        language.activateLanguage(cod)
        config.misc.languageselected.value = 0
        config.misc.languageselected.save()
        configfile.save()
        schimbari["limba"] = cod
        comenzi.append("limba=" + cod)
        exporta_bara()
    if "autostart" in valori:
        pornire_windows(str(valori["autostart"]) == "1")
    if schimbari:
        _salveaza(schimbari)
    if comenzi:
        # Pastreaza cheile inca necitite daca utilizatorul schimba doua optiuni rapid.
        pending = {}
        try:
            with open(COMANDA, encoding="utf-8") as f:
                for row in f:
                    k, sep, v = row.strip().partition("=")
                    if sep:
                        pending[k] = v
        except OSError:
            pass
        for row in comenzi:
            k, _, v = row.partition("=")
            pending[k] = v
        _atomic(COMANDA, "".join("%s=%s\n" % item for item in pending.items()))
    rez = stare()
    rez["message"] = text("Setările au fost aplicate.")
    return rez


def redeseneaza():
    """The window draws only when something in it changes (a still menu: once a minute, at the clock). Any command makes it draw once more
    (gSDLDC::comenziFereastra, every 250 ms). A command that waits already is left as it is: it draws too."""
    try:
        fd = os.open(COMANDA, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except OSError:
        return
    with os.fdopen(fd, "w") as f:
        f.write("redesenare=1\n")


def porneste(session):
    """Bara proprie cere deschiderea ecranului, pe firul principal al sesiunii."""
    global _CEAS
    if not pe_pc() or _CEAS is not None:
        return
    from enigma import eTimer
    _salveaza({"limba": limba()})
    actualizeaza_limba()
    from Components.Language import language
    language.addCallback(actualizeaza_limba)
    def verifica():
        if not os.path.exists(DESCHIDE):
            return
        # Incarcarea initiala si ferestrele modale isi termina intai deschiderea.
        if not getattr(session, "in_exec", True):
            return
        try:
            os.unlink(DESCHIDE)
            from Screens.HdsSetariAplicatie import HdsSetariAplicatie
            if not isinstance(getattr(session, "current_dialog", None), HdsSetariAplicatie):
                session.open(HdsSetariAplicatie)
        except Exception as e:
            print("[HdsSetariAplicatie] %s" % e)
    _CEAS = eTimer()
    _CEAS.callback.append(verifica)
    _CEAS.start(250, False)
