# SPDX-License-Identifier: GPL-2.0-only
# What one start of Enigma2 used on the television, recorded on 28.12.2026: the modules in the order they were asked for, the patterns compiled (flags, text)
# and the files that the program has mapped before the first line of Python, without two of 19 MB of which it needs little. bundle.py makes start.bin from the first two, package.py start.lst from the last. A name too many or too few only costs time.
MODULES = """
re
enum
types
re._compiler
re._parser
re._constants
re._casefix
functools
collections
keyword
operator
reprlib
copyreg
Components
Components.HdsCuloriTema
importlib._abc
Components.HdsTransmissionCompat
Components.HdsPaznic
threading
_weakrefset
traceback
linecache
textwrap
warnings
_py_warnings
codeop
__future__
tokenize
token
_colorize
dataclasses
copy
weakref
inspect
annotationlib
ast
dis
opcode
_opcode_metadata
contextlib
Tools
Tools.RedirectOutput
enigma
typing
HdsEnigmaCompat
Tools.HdsFirRezerva
Tools.HdsImportPregatit
Tools.HdsCachePython
Tools.HdsImportDate
py_compile
Components.HdsProcPluginInterfata
Components.HdsCodPregatit
Tools.HdsFirFundal
subprocess
xml
locale
ctypes
xml.etree
sysconfig
xml.etree.ElementTree
signal
xml.etree.ElementPath
selectors
Tools.HdsPornirePython
Components.HdsJurnalSistem
Tools.HdsRaspunsTaste
struct
Components.HdsJurnal
Tools.HdsJurnalInterfata
Components.HdsResursePC
ctypes._endian
Components.HdsAsistentaControl
shutil
base64
fnmatch
bz2
urllib
compression
urllib.parse
compression._common
ipaddress
compression._common._streams
lzma
compression.zstd
compression.zstd._zstdfile
Components.HdsTransmisie
Plugins
Plugins.Extensions
Components.HdsHbbtvCompat
Plugins.Extensions.HdsWebControl
Plugins.Extensions.HdsWebControl.traducere_pagini
html
html.entities
gettext
Components.HdsBetaTester
gzip
hashlib
json
json.decoder
json.scanner
json.encoder
Components.HdsListeText
encodings.cp1252
Components.HdsEnigmaCompat
socket
Tools.HdsUrlOpener
urllib.request
bisect
email
http
http.client
email.parser
email.feedparser
email.errors
email._policybase
email.header
email.quoprimime
string
email.base64mime
email.charset
email.encoders
quopri
email.utils
datetime
email._parseaddr
email.message
email._encoded_words
email.iterators
ssl
tempfile
random
urllib.error
urllib.response
Tools.HdsLocaleCompat
Components.HdsRepornireCeruta
Components.Console
Tools.BoundFunction
Tools.Profile
Tools.Directories
glob
Components.HdsMasuraTema
Components.HdsBaraPornire
Components.HdsSemnaturaPornire
tools
Components.Language
Components.language_cache
Components.HdsLimbaEpg
Components.config
Tools.NumericalTextInput
Components.Harddisk
Tools.CList
Tools.BlockDevices
Components.SystemInfo
platform
Tools.HardwareInfo
Components.HdsQuadPip
Components.HdsFunctiiImagine
Components.HdsPluginuriImagine
Components.HdsPluginExtern
tarfile
Components.HdsModSigur
Components.About
Components.HdsPornireMultipla
Components.HdsPazaModel
Components.HdsPornireStick
Components.HdsBoxInfoModele
Components.HdsStocare
Components.HdsMontareDiscuri
uuid
Components.HdsLocInregistrari
Screens
Screens.InfoBar
Components.UsageConfig
Components.HdsMutareSetari
Screens.Screen
Components.GUISkin
Components.GUIComponent
skin
Components.Converter
Components.Converter.Converter
Components.Element
Components.Sources
Components.Sources.Source
Tools.Import
Tools.LoadPixmap
boxbranding
Components.HdsRezolutieTv
Components.HdsSkinuri
Tools.HdsCautareTema
contextvars
Components.MenuList
Components.HTMLComponent
Components.Sources.StaticText
Screens.ButtonSetup
Components.ActionMap
Components.ConfigList
Screens.MessageBox
Components.Label
Components.VariableText
Components.ConditionalWidget
Components.Pixmap
Components.HdsTasteRapide
Screens.InfoBarGenerics
Screens.ChannelSelection
Components.HdsListaCuVideo
Components.Button
Components.ServiceList
Components.HdsListaSetari
Components.ServiceEventTracker
Components.HdsMasuraZap
Screens.EpgSelection
Components.EpgList
ServiceReference
Components.HdsGhidStil
Components.HdsTraducereEpg
hmac
secrets
Components.HdsTraducereLocala
Components.HdsLimbiTraducere
Components.Sources.ServiceEvent
Components.Sources.Event
Screens.EventView
Components.ScrollLabel
Components.TimerList
Tools.FuzzyDate
Tools.HdsFormatOra
timer
NavigationInstance
Screens.TimerEntry
Components.HdsInregistrariProgramate
Components.HdsDecodare
Screens.ChoiceBox
Components.ChoiceList
Components.MultiContent
Components.SkinIcon
Screens.HelpMenu
Components.HelpMenuList
Tools.KeyBindings
keyids
Screens.Rc
RecordTimer
Components.TimerSanityCheck
Screens.Standby
Components.AVSwitch
GlobalActions
Components.Task
Components.HdsDreamboxRecuperare
Tools.Notifications
Tools.ASCIItranslit
Tools.XMLTools
xml.dom
xml.dom.domreg
xml.dom.minidom
xml.dom.minicompat
xml.dom.xmlbuilder
xml.dom.NodeFilter
Screens.TimeDateInput
Components.NimManager
Tools.Unicable
Components.HdsLocul
Components.HdsMotorPozitie
Components.HdsMotorTuner
Components.HdsMotorPlafon
Components.DishMath
Components.HdsMotorViteza
Components.HdsGrade
Components.HdsFbc
Components.HdsJurnalTuner
Components.Sources.RdsDecoder
Components.PerServiceDisplay
Components.VariableValue
Components.Input
Screens.InputBox
Screens.ServiceInfo
Tools.Transponder
Components.HdsInformatiiCanal
Components.HdsMarireText
Screens.PictureInPicture
Components.VideoWindow
Screens.RdsDisplay
Components.HdsRdsText
Components.HdsCapLista
Components.HdsFavorite
Components.HdsRetele
Components.PluginComponent
Plugins.Plugin
keymapparser
Components.HdsReteaInterfata
Components.HdsAltPython
Components.HdsPycCompat
queue
heapq
Components.HdsCodPlugin
Components.Sources.Boolean
Screens.HdsDishMotor
Components.Sources.CanvasSource
Components.HdsMotorStare
Tools.ScaledSkin
Screens.MinuteInput
Screens.TimerSelection
Screens.UnhandledKey
Screens.Menu
Components.Sources.List
Components.HdsDale
Components.HdsGrilaDerulare
Components.HdsMeniuColoane
Screens.Setup
Components.HdsStareMeniu
Screens.PVRState
Screens.PiPSetup
Tools.ISO639
Screens.ScreenSaver
Components.MovieList
Screens.SimpleSummary
Components.ParentalControl
fractions
numbers
Navigation
Tools.DreamboxHardware
SleepTimer
Components.HdsJurnalZapFlux
Components.HdsImagineDupaPlayer
Tools.StbHardware
Components.HdsEpgSalvare
Components.HdsDeschidereAmanata
twisted
twisted._version
incremental
incremental._version
twisted.python
twisted.python.deprecate
typing_extensions
twisted.python.versions
twisted.python.runtime
e2reactor
twisted.python.log
zope.interface
zope.interface.interface
zope.interface.ro
zope.interface._compat
zope.interface.exceptions
zope.interface.declarations
zope.interface.interfaces
twisted.logger
twisted.logger._levels
constantly
constantly._constants
constantly._version
twisted.logger._flatten
twisted.logger._interfaces
twisted.logger._format
twisted.python._tzhelper
twisted.python.failure
twisted.python.reflect
pickle
_compat_pickle
twisted.python.compat
http.cookiejar
calendar
twisted.logger._logger
twisted.logger._global
twisted.logger._buffer
twisted.logger._file
twisted.logger._filter
twisted.logger._observer
twisted.logger._io
twisted.logger._stdlib
logging
twisted.logger._legacy
twisted.logger._json
twisted.logger._capture
twisted.python.context
twisted.python.util
twisted.python.threadable
twisted.internet
twisted.internet.main
twisted.internet.error
twisted.internet.posixbase
twisted.internet.tcp
attr
attr.converters
attr._compat
attr._make
attr._config
attr.setters
attr.exceptions
attr.filters
attr.validators
attr._cmp
attr._funcs
attr._next_gen
attr._version_info
twisted.internet.interfaces
twisted.internet.protocol
twisted.internet.defer
asyncio
asyncio.base_events
concurrent
concurrent.futures
concurrent.futures._base
asyncio.constants
asyncio.coroutines
asyncio.events
asyncio.format_helpers
asyncio.base_futures
asyncio.exceptions
asyncio.base_tasks
asyncio.futures
asyncio.protocols
asyncio.sslproto
asyncio.transports
asyncio.log
asyncio.staggered
asyncio.locks
asyncio.mixins
asyncio.tasks
asyncio.queues
asyncio.timeouts
asyncio.trsock
asyncio.graph
asyncio.runners
asyncio.streams
asyncio.subprocess
asyncio.taskgroups
asyncio.threads
asyncio.unix_events
asyncio.base_subprocess
asyncio.selector_events
twisted.python.lockfile
twisted.python.components
zope.interface.adapter
twisted.internet._newtls
twisted.internet.abstract
twisted.protocols
twisted.protocols.tls
OpenSSL
OpenSSL.SSL
cryptography
cryptography.__about__
cryptography.x509
cryptography.x509.certificate_transparency
cryptography.utils
cryptography.hazmat
cryptography.hazmat.bindings
cryptography.x509.oid
cryptography.hazmat._oid
cryptography.hazmat.primitives
cryptography.hazmat.primitives.hashes
cryptography.x509.verification
cryptography.x509.general_name
cryptography.x509.name
cryptography.x509.base
cryptography.hazmat.primitives.asymmetric
cryptography.hazmat.primitives.asymmetric.dsa
cryptography.hazmat.primitives._serialization
cryptography.hazmat.primitives.asymmetric.utils
cryptography.hazmat.primitives.asymmetric.ec
cryptography.exceptions
cryptography.hazmat.primitives.asymmetric.ed448
cryptography.hazmat.primitives.asymmetric.ed25519
cryptography.hazmat.primitives.asymmetric.mldsa
cryptography.hazmat.primitives.asymmetric.mlkem
cryptography.hazmat.primitives.asymmetric.padding
cryptography.hazmat.primitives._asymmetric
cryptography.hazmat.primitives.asymmetric.rsa
cryptography.hazmat.primitives.asymmetric.x448
cryptography.hazmat.primitives.asymmetric.x25519
cryptography.hazmat.primitives.asymmetric.types
cryptography.x509.extensions
cryptography.hazmat.primitives.constant_time
OpenSSL._util
cryptography.hazmat.bindings.openssl
cryptography.hazmat.bindings.openssl.binding
cryptography.hazmat.bindings.openssl._conditional
OpenSSL.version
twisted.internet._producer_helpers
twisted.internet.task
twisted.internet.base
twisted.internet.fdesc
twisted.internet.threads
twisted.python.threadpool
twisted._threads
twisted._threads._ithreads
twisted._threads._memory
twisted._threads._convenience
twisted._threads._pool
twisted._threads._team
twisted._threads._threadworker
twisted.internet._resolver
twisted.internet._idna
twisted.internet.address
twisted.python.filepath
twisted.python.win32
twisted.internet._signals
attrs
attrs.converters
attrs.exceptions
attrs.filters
attrs.setters
attrs.validators
twisted.internet.process
twisted.internet._baseprocess
pty
tty
twisted.protocols.policies
twisted.protocols._tls_legacy
twisted.internet.udp
twisted.internet._multicast
twisted.internet.ssl
twisted.internet._sslverify
twisted.python.randbytes
twisted.internet._service_identity
service_identity
service_identity.cryptography
cryptography.hazmat.asn1
cryptography.hazmat.asn1.asn1
service_identity.exceptions
service_identity.hazmat
idna
idna.core
idna.idnadata
idna.intranges
idna.package_data
service_identity.pyopenssl
twisted.internet.unix
twisted.python.sendmsg
twisted.web
twisted.web.resource
twisted.web._responses
twisted.web.error
twisted.web.http
twisted.protocols.basic
twisted.web._abnf
twisted.web.http_headers
twisted.web.iweb
twisted.cred
twisted.cred.credentials
twisted.cred.error
twisted.cred._digest
Screens.Wizard
Components.Slider
xml.sax
xml.sax.xmlreader
xml.sax.handler
xml.sax._exceptions
Screens.DefaultWizard
Screens.WizardLanguage
Components.DreamInfoHandler
Components.Ipkg
Screens.StartWizard
Screens.HdsStartWizard
Components.VideoOutput
Components.HdsIesireMeson
Screens.Globals
Components.Sources.Clock
Components.Sources.OnlineUpdate
Screens.SessionGlobals
Components.Sources.CurrentService
Components.Sources.EventInfo
Components.Sources.FrontendStatus
Components.Sources.FrontendInfo
Components.Sources.TunerInfo
Components.Sources.RecordState
Components.Sources.HdsOAWeather
Components.HdsPartiTema
Components.Converter.Combine
Components.Renderer
Components.Renderer.FrontpanelLed
Components.Sources.MSNWeather
Components.Sources.HdsMSNWeather
Screens.Scart
Screens.Ci
Components.VolumeControl
Screens.Volume
Components.VolumeBar
Screens.Mute
Components.HdsFonturiGoogle
Components.HdsTemaTv
Components.HdsEcranePornire
Components.HdsGalerieSigle
Components.HdsBluetoothRestaurare
configparser
Components.InputDevice
Components.HdsTelecomandaIR
Components.HdsTelecomenziDate
Components.HdsSunet
Components.HdsSetariSunet
Components.HdsProcFundal
Components.HdsPlacaVuplus
Components.HdsGeometrieVideo
Components.HdsVideoContinut
Components.HdsModJoc
Components.HdsHdmiBanda
Components.HdsHdmi4kStabil
Components.HdsCalitateImagine
Components.HdsStandbyTv
Components.HdsDateFundal
Components.HdsLedSigla
Components.HdsVentilator
Components.RecordingConfig
Components.HdsCacheMemorie
Components.HdsAspectLista
Components.HdsPiconInstalare
zipfile
zipfile._path
pathlib
pathlib._os
zipfile._path.glob
Components.HdsSoftCsa
Components.HdsAccel2D
Components.HdsDreamboxIon
Components.HdsIpv6
Components.HdsSamba
Components.HdsPisteCanale
Components.HdsDvbIoctl
Components.HdsIndexCanale
Components.HdsFisierSigur
Components.HdsBazaPornire
Components.HdsBazaCanale
csv
Components.HdsStareRetea
Components.HdsComutareRetea
Components.HdsPazaWifi
Components.HdsSubtitrariFilm
Components.HdsEcranNegru
Components.HdsPasiDecriptare
Components.HdsRadioSetari
Components.HdsTunerRezerva
Components.HdsTunerCautaRetea
Components.HdsTunerAspect
Components.HdsMicrofon
Components.HdsAplicatii
Components.HdsAnimatiiFerestre
Components.Network
shlex
Components.Lcd
Components.SetupDevices
Components.Timezones
xml.sax.expatreader
xml.parsers
xml.parsers.expat
xml.sax.saxutils
Components.Keyboard
Components.HdsLimbiFeed
Components.HdsLimbaTara
Components.HdsPlural
Components.HdsFusTara
Components.HdsLoculInternet
Components.Converter.HdsLang
Components.HdsLocuriDate
Screens.FontSetup
Components.ProgressBar
Components.HdsMarimeText
Components.HdsFontInterfata
Components.HdsLimbaFont
Screens.OSDCalibration
Components.HdsMargini
Components.RFmod
Tools.CIHelper
encodings.idna
stringprep
Components.HdsPregatireExtensii
Components.HdsPazaBara
Components.HdsJurnalDosare
Components.HdsFirPluginuri
Components.HdsTermenPluginuri
Components.HdsPython2Traducere
Components.HdsNeoBoot
Components.HdsPluginuriExterne
Components.HdsPachete
Components.HdsNavigator
Components.HdsPython2
Components.HdsJurnalVersiuni
Components.HdsAplicatiiStick
Plugins.Extensions.MediaScanner
Plugins.Extensions.MediaScanner.plugin
Components.Scanner
mimetypes
Plugins.Extensions.HdsFisiere
Plugins.Extensions.HdsFisiere.plugin
Plugins.Extensions.HdsTunerRetea
Plugins.Extensions.HdsTunerRetea.plugin
Plugins.Extensions.HdsTunerRetea.texte
Plugins.Extensions.HdsTunerRetea.unelte
Plugins.Extensions.HdsLcdTv
Plugins.Extensions.HdsLcdTv.plugin
Plugins.Extensions.HdsSkinSetari
Plugins.Extensions.HdsSkinSetari.plugin
Plugins.Extensions.HdsSkinSetari.texte
Plugins.Extensions.HdsNavigator
Plugins.Extensions.HdsNavigator.plugin
Plugins.Extensions.HdsNavigator.setari
Plugins.Extensions.HdsWebControl.plugin
Plugins.Extensions.HdsWebControl.asociere
Plugins.Extensions.LegalOnlineTV
Plugins.Extensions.LegalOnlineTV.plugin
Plugins.Extensions.LegalOnlineTV.pagini
Plugins.Extensions.LegalOnlineTV.lista
Plugins.SystemPlugins
Components.HdsFluxProxyCompat
Plugins.SystemPlugins.HdsRuteVechi
Plugins.SystemPlugins.HdsRuteVechi.plugin
Plugins.SystemPlugins.Satfinder
Plugins.SystemPlugins.Satfinder.plugin
Screens.ScanSetup
Screens.ServiceScan
Components.ServiceScan
Components.FIFOList
Components.TuneTest
Plugins.SystemPlugins.SkinSelector
Plugins.SystemPlugins.SkinSelector.plugin
Plugins.SystemPlugins.HdsDvbI
Plugins.SystemPlugins.HdsDvbI.plugin
Plugins.SystemPlugins.Hotplug
Plugins.SystemPlugins.Hotplug.plugin
Plugins.SystemPlugins.DiseqcTester
Plugins.SystemPlugins.DiseqcTester.plugin
Screens.Satconfig
Components.HdsCursorLista
Screens.ServiceStopScreen
Screens.TextBox
Components.ResourceManager
Components.Sources.Progress
Components.HdsLimbaRestaurare
Components.HdsCompletariAutomate
Components.HdsCodecuriFeed
Components.HdsDriverLipsa
Components.HdsModuleLipsa
Components.HdsReinstalare
Components.HdsActualizari
Components.HdsTransportRezerva
Components.HdsImagineOnline
Components.HdsAnuntStocare
Screens.HdsIptvIncarcare
Components.HdsDvbIDate
Tools.HdsFlashRar
Components.HdsDvbISetari
Components.HdsSalvareLista
Components.HdsListeCabluTerestru
Components.HdsLatimeText
Components.HdsSubtitrariInternet
Components.HdsSubtitrariInternet.punte_subssupport
Components.HdsSubtitrariInternet.conturi
Components.HdsTemaRezerva
Components.HdsAspectFilm
Components.HdsTaste
Plugins.Extensions.HdsTunerRetea.clienti
Plugins.Extensions.HdsTunerRetea.protocol
Plugins.Extensions.HdsTunerRetea.dvb
Plugins.Extensions.HdsTunerRetea.legatura_e2
Plugins.Extensions.HdsTunerRetea.jurnal
Plugins.Extensions.HdsTunerRetea.server
Plugins.Extensions.HdsTunerRetea.contor8001
Plugins.Extensions.HdsTunerRetea.flux8001
Plugins.Extensions.HdsTunerRetea.tuner
Plugins.Extensions.HdsTunerRetea.diseqc
Plugins.Extensions.HdsSkinSetari.paleta
Plugins.Extensions.HdsSkinSetari.taste_afisaj
Plugins.Extensions.HdsWebControl.rute_amanate
twisted.web.server
twisted.copyright
twisted.spread
twisted.spread.pb
twisted.cred.portal
twisted.cred.checkers
twisted.persisted
twisted.persisted.styles
twisted.spread.banana
twisted.spread.flavors
twisted.spread.jelly
decimal
twisted.persisted.crefutil
twisted.spread.interfaces
twisted.web.util
twisted.web._template_util
twisted.python.urlpath
hyperlink
hyperlink._url
hyperlink._socket
encodings.charmap
twisted.web._element
twisted.web._flatten
twisted.web._stan
Plugins.Extensions.HdsWebControl.traducere_hbbtv_web
Plugins.Extensions.HdsWebControl.mouse_web
Plugins.Extensions.HdsWebControl.functii_imagine_web
Plugins.Extensions.HdsWebControl.tv_web
Plugins.Extensions.HdsWebControl.actualizare_web
Plugins.Extensions.HdsWebControl.calitate_imagine_web
Plugins.Extensions.HdsWebControl.reglaje_imagine_web
Plugins.Extensions.HdsWebControl.aspect_web
Plugins.Extensions.HdsWebControl.meniu_pagini_web
Plugins.Extensions.HdsWebControl.fisiere_web
Plugins.Extensions.HdsWebControl.fisiere_core
Plugins.Extensions.HdsWebControl.portal_web
Plugins.Extensions.HdsWebControl.descarcare_subtitrari_web
Plugins.Extensions.HdsWebControl.ghid_web
Plugins.Extensions.HdsWebControl.ecran_negru_web
Plugins.Extensions.HdsWebControl.acces_web
Plugins.Extensions.HdsWebControl.stare_retea_web
Plugins.Extensions.HdsWebControl.pasi_decriptare_web
Plugins.Extensions.HdsWebControl.standby_tv_web
Plugins.Extensions.HdsWebControl.porturi_web
Plugins.Extensions.HdsWebControl.aplicatii_web
Plugins.Extensions.HdsWebControl.cadru_web
Plugins.Extensions.HdsWebControl.rute_vechi
encodings.ascii
Components.HdsTemeSuprascrise
Components.HdsTemaStergere
Components.HdsSoftwareVideo
Components.HdsCodecBridge
Components.HdsDvbIRezerva
Components.HdsTrisRezerva
Components.HdsTimeshiftRamas
Components.HdsAparateRetea
Components.Converter.Poll
Components.HdsJurnalAfisaj
Components.HdsStareOsd
Components.HdsHdmiDate
Components.HdsRepornireModul
Components.HdsCititor
Components.HdsAjutor
Components.HdsCapturi
Screens.HdsCautareVocala
Components.HdsLamedbSalvare
Components.HdsMemorieDriver
Components.HdsAfisaj
Components.HdsAfisajLitere
Components.HdsAfisajPersonaj
Components.HdsPazaDriverPlaca
Tools.HdsFereastraZap
Plugins.Extensions.HdsWebControl.tema_export
Hds
Hds.DabT2
Hds.DabT2.imagine
Hds.DabT2.coordonator
Hds.DabT2.jurnal
Hds.DabT2.profil
Hds.DabT2.limba
Hds.DabT2.intrare
Hds.DabT2.radiouri30w
Hds.DabT2.captura
Hds.DabT2.buchete
Hds.DabT2.compat
Hds.DabT2.nume
Hds.DabT2.fundal
Hds.DabT2.tuner
Hds.DabT2.pornire
Hds.DabT2.fir
Hds.DabT2.marcaj
Hds.DabT2.proces
Hds.DabT2.receptie
Hds.DabT2.sesiuni8001
Hds.DabT2.liste
Hds.DabT2.server8001
Plugins.Extensions.HdsWebControl.https_web
Components.HdsStreamRelay
Components.HdsIptvLucru
Components.HdsIptvSurse
Components.HdsIptvClient
Components.HdsAdresa
Components.HdsPluginPolicy
Components.HdsIptvFisier
Components.HdsFcc
Components.HdsCeas
Components.HdsTunerB
Components.HdsFbcMutare
Components.HdsFbcFaraSincron
Components.HdsApelLent
Components.HdsStocareMontare
Components.HdsStocareDisc
Components.HdsPazaRetea
Components.WlanTools
Components.HdsRetea
Components.HdsParteaDoua
Components.HdsInventarDescriptorilor
Components.HdsSemnatura
Components.HdsHbbtvPornire
Components.HdsRepornireHotarata
Components.HdsCopieSetari
Components.HdsEtapaPornire
Components.HdsMouseEcran
Screens.HdsSemnTasta
Components.HdsReparaBuchete
Components.HdsBucheteOrfane
Components.Converter.StringList
Components.HdsDespreFilm
Components.HdsSubtitrariInternet.identificare
Components.HdsPostere
Screens.VirtualKeyBoard
Components.HdsTextUnicode
Components.HdsCampText
Components.HdsAccesCanale
Components.HdsCulegereProces
Tools.HdsRam
Components.Renderer.Renderer
Tools.HdsNumeData
Components.Sources.HdsComponentText
Components.Renderer.Pig
Components.HdsTimpFilm
encodings.utf_16_be
Components.HdsDublaj
Components.HdsDublajAudio
Components.HdsDublajPiper
Components.HdsImagineIntarziata
Components.HdsVorbire
Components.HdsVorbireLocala
Components.HdsPistePornire
Components.HdsIptvRedare
http.server
socketserver
Components.HdsFluxProxyAPI
Tools.HdsFluxProxy
Components.HdsIptvReconectare
Components.HdsAnalizaFlux
Components.HdsRadioMeniu
Components.HdsVpn
Components.HdsControlere
Components.HdsEcmTema
Components.HdsPisteLimbi
Components.HdsSunetServer
Components.HdsDvbIHbbtv
Components.HdsIptvClasic
Components.HdsRadioDate
Hds.DabT2.abertis
Components.HdsLocuriLista
Tools.HdsResurseTema
Components.Converter.StringListSelection
Components.HdsAfisajDetectie
Components.HdsAfisajPagini
Components.HdsAfisajStapan
Components.HdsReglajeImagine
Components.HdsImportAltaImagine
Screens.HdsJurnalVersiuni
Components.HdsCautaSetariAnunt
Components.HdsSwap
Components.HdsImportSurse
Components.HdsSurseOpkg
Components.HdsFeedMigratie
Components.HdsAfisajTableta
Components.HdsVpnProgram
Components.HdsEgalizator
Components.HdsBluetoothSunet
Components.HdsCautaSetari
Components.HdsUltimaImagine
Components.HdsPrimaImagine
Tools.HdsFirScurt
Components.HdsSatbaseContributii
Components.HdsOprireAutomata
Components.HdsCuratenieAutomata
Components.HdsSemnalDetalii
Components.HdsBaraFlux
Components.HdsJurnalZapAudio
concurrent.futures.thread
Components.HdsCautiCeva
Components.HdsExtensiiLucru
Components.HdsVersiunePlugin
Components.HdsIPAudio
Components.Converter.ConfigEntryTest
Components.HdsCanalBlocat
Screens.HdsParteaDoua
Components.HdsStandbyDupaCurent
Components.HdsIptv4K
Tools.HdsConfigProces
Components.HdsRadacinaUsb
""".split()
PATTERNS = [
    (0, '(?:^|[^\\w])(?:sleep|wait|wait_for|select|poll|accept|recv|recv_into|recvfrom|readline|acquire|communicate|waitpid)\\s*\\('),
    (0, '^(\\S+) \\[AVERT\\] \\[intarziere\\] cod=(\\d+) val=(\\d+) intarziere=(\\d+) ms'),
    (64, '\n        ( # any whitespace\n          [\\\t\\\n\\\x0b\\\x0c\\\r\\ ]+\n        | # em-dash between words\n          (?<=[\\w!"\\\'&.,?]) -{2,} (?=\\w)\n        | # word, possibly hyphenated\n          [^\\\t\\\n\\\x0b\\\x0c\\\r\\ ]+? (?:\n            # hyphenated word\n              -(?: (?<=[^\\d\\W]{2}-) | (?<=[^\\d\\W]-[^\\d\\W]-))\n              (?= [^\\d\\W] -? [^\\d\\W])\n            | # end of word\n              (?=[\\\t\\\n\\\x0b\\\x0c\\\r\\ ]|\\z)\n            | # em-dash\n              (?<=[\\w!"\\\'&.,?]) (?=-{2,}\\w)\n            )\n        )'),
    (0, '([\\\t\\\n\\\x0b\\\x0c\\\r\\ ]+)'),
    (0, '[a-z][\\.\\!\\?][\\"\\\']?\\z'),
    (256, b'^[ \\t\\f]*#.*?coding[:=][ \\t]*([-\\w.]+)'),
    (256, b'^[ \\t\\f]*(?:[#\\r\\n]|$)'),
    (0, '^(?:\\s*(\\w+)\\s*\\.)?\\s*(\\w+)'),
    (0, '(\'[^\']*\'|\\"[^\\"]*\\"|::|//?|\\.\\.|\\(\\)|!=|[/.*:\\[\\]\\(\\)@=])|((?:\\{[^}]+\\})?[^/\\[\\]\\(\\)@!=\\s]+)|\\s+'),
    (32, '^\\w+:\\w+$'),
    (0, '^[a-z0-9-]{1,32}$'),
    (0, '[\\x00-\\x1f\\x7f]'),
    (0, '\\x1b\\[[0-?]*[ -/]*[@-~]|[\\x00-\\x08\\x0b-\\x1f\\x7f]'),
    (0, '([&~|])'),
    (0, '([\x00-\x7f]+)'),
    (0, '(?i)(parol|password|passwd|passphrase|(?:^|[._\\s])(?:pass|pwd|psk)(?:\\b|[._])|token|(?<!the )secret|jeton|chei[ae]|api[ _.-]?key|(?<!mon)(?<!tur)(?<!hoc)(?<!don)(?<!joc)(?<!whis)(?<!lac)(?<!hic)(?<!mic)key(?:\\b(?!\\s+(?-i:[A-Z][a-z]))|[._0-9])|(?:^|[._\\s])pin(?:\\b|[._0-9])|servicepin|setuppin|auth(?!or(?:s|ed|ing|ess|ship|it(?:y|ies|ative))?\\b|entic(?:ity|ally)?\\b)|cookie|cod[ _.-]?(?:de[ _.-]?)?asociere|(?:^|[._\\s])(?:biss|cw)(?:\\b|[._0-9])|control[ _.-]?word|cuvant[ _.-](?:de[ _.-])?control)'),
    (0, '(?i)(?<![\\w.-])(?:hotkey|(?:[0-9]|red|green|yellow|blue|ok|exit|menu|info|epg|power|volume|channel|up|down|left|right|arrow|function|keyboard|hot|remote(?:[ -]control)?|button)\\s+key)\\b(?![._0-9])'),
    (0, '(?i)\\b(?:api|access|public|private|encryption|aes|rsa|ssh|wpa|wep|wi[ -]?fi|biss)\\b'),
    (0, '(?i)\\b(?:(?:mountain|boarding|season|hall|free|day|bus|ski|backstage|press|fast|bike|weekly|monthly|annual|world|gold|golden|silver|summer|winter)\\s+pass(?:es)?\\b|(?:fortune|chocolate(?:\\s+chip)?|chip|sugar|butter|oatmeal|ginger|christmas|cream|cracker)\\s+cookies?\\b|(?-i:Cookies?)(?=\\s+(?-i:[A-Z][a-z]))|chei(?:a|le)\\s+(?:succesului|fericirii|misterului|enigmei|vietii|victoriei|povestii|inimii|regatului|imparatiei|cerului|raiului|orasului|castelului|comorii|destinului|adevarului|iubirii|libertatii|timpului|lumii|visului|viselor)\\b|(?:lemn|ulei|padure|paduri|con|conuri|ace|sirop|miros|parfum|ramuri)\\s+de\\s+pin\\b|pin[ -]?up\\b|(?:bowling|safety|rolling)\\s+pins?\\b)'),
    (0, '(?i)([a-z][a-z0-9+.-]*://[^/\\s:@]+:)[^\\s/@]*(@)'),
    (0, '(?i)(://[^/\\s]+/(?:live|movie|series|timeshifts?)/)[^/\\s]+/[^/\\s]+/'),
    (0, '([?&;])([^=&#;\\s]+)=([^&#;\\s]*)'),
    (0, '^([^=:|\\n]+)(\\s*[=:|]\\s*)(.*)$'),
    (0, '(?i)(\\b(?:password|passwd|passphrase|parol[\u0103a]|psk|token|(?<!the )secret|pwd|pass|pin|key|api[ _.-]?key|chei[ae](?:[ _.-]?api)?|biss[0-9]*|cw|control[ _.-]?word|cuv[\xe2a]nt[ _.-](?:de[ _.-])?control)\\s*[=:]\\s*)(?:\\"[^\\"]*\\"|\'[^\']*\'|[^\\s,;&]+)'),
    (0, '(?i)(\\bbearer\\s+)[a-z0-9._~+/=-]+'),
    (0, '[^,;&]*'),
    (0, '(?i)(\\b(?:authorization|(?:set-)?cookie)\\s*[=:]\\s*).*$'),
    (0, '(?i)[=:|]|bearer'),
    (0, '(?i)hds_beta\\.(?:id|cod)\\b'),
    (0, '(?im)^([ \\t]*(?:[a-z0-9_.-]*(?:password|passwd|passphrase|pwd|wep_key[0-9]?|parol[a-z\\u0103\\u00e2\\u00ee\\u0219\\u021b]*)|(?:[a-z0-9_.-]*[._-])?(?:pass|psk|ptopass|wspass|krpass))[ \\t]*[=:][ \\t]*)\\S.*$'),
    (0, '^(hdd|usb\\d*|sd[a-z]\\d*|sdcard|mmc\\d*|mmcblk\\d+p\\d+|net|autofs|cf|hdd\\d*|usb_\\w{1,4})$'),
    (0, '(?i)(?<![\\w.-])((?:[a-z0-9_.-]*(?:password|passwd|passphrase|pwd|wep_key[0-9]?|parol[a-z\\u0103\\u00e2\\u00ee\\u0219\\u021b]*)|(?:[a-z0-9_.-]*[._-])?(?:pass|psk|ptopass|wspass|krpass))[\\"\']?[ \\t]*[=:][ \\t]*)(?:(\\")[^\\"]*\\"|(\')[^\']*\'|[^\\s,;&\\"\'<>]+)'),
    (2, '^[^/]*cam[^/]*\\.log$'),
    (0, '(?i)(?<![\\w-])(--?(?:password|passwd|pass|pwd|psk)[ \\t]+)\\S+'),
    (2, '^http%3a//127\\.0\\.0\\.1%3a(?:8898|8888)/dab/([A-Za-z0-9_.-]{1,64})/([0-9]{1,5})(?:\\.ts)?$'),
    (0, '\\(([0-9A-Fa-f]{4})[@&]([0-9A-Fa-f]{1,8})/(?:[0-9A-Fa-f]{4}/)?([0-9A-Fa-f]{4})/[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]+\\):\\s*([A-Za-z][A-Za-z0-9 ]*)'),
    (0, '(?i)([a-z][a-z0-9+.-]*://[^/\\s:?#]+:)(?:[^\\s/?#]*(?=@)|(?![0-9]{1,5}[?#])[^\\s/]*)(@)'),
    (0, '(?i)(%3a(?://|%2f%2f)(?:(?!%3a|:)(?:(?!%2f|%3f[\\w.-]+(?:%3d|=))[^\\s/?#]))+%3a)(?:(?!%2f|%3f[\\w.-]+(?:%3d|=))[^\\s/?#])*(%40|@)'),
    (0, '(?<![\\w.:/%+-])([\\w.+-]+:)(?![0-9]{1,5}[?#])[^\\s/@:]+(@(?:(?=[\\w-]*[A-Za-z])[\\w-]+(?:\\.[\\w-]+)*|\\d+(?:\\.\\d+)+))'),
    (0, '(?i)((?:://|%3a//)[^/\\s]+/(?:live|movie|series|timeshifts?)/[^/\\s]+/)[^/\\s]+/'),
    (0, '(?i)((?:://|%3a//)[^/\\s]+/(?:live|movie|series|timeshifts?)/[^/\\s?#&)\\]\'\\"<>,;:|]+/)[^/\\s?#&)\\]\'\\"<>,;:|]+'),
    (0, '(?im)((?:^|[\\s\\"\'(\\[=,;|])/(?:live|movie|series|timeshifts?)/[^/\\s?#&)\\]\'\\"<>,;:|]+/)[^/\\s?#&)\\]\'\\"<>,;:|]+(?=/[^/\\s]|/[ \\t]+HTTP/\\d+(?:\\.\\d+)?(?:\\s|$))'),
    (0, '&(#[0-9]+;?|#[xX][0-9a-fA-F]+;?|[^\\t\\n\\f <&#;]{1,32};?)'),
    (18, '(<script\\b[^>]*>)(.*?)(</script>)'),
    (18, '(<style\\b[^>]*>.*?</style>)'),
    (0, '(\\b(?:title|placeholder|aria-label|alt)=")([^"]*)(")'),
    (0, '[\\"\']'),
    (0, '(?i)(%3a%2f%2f(?:(?!%2f)[^\\s/:])+(?:%2f(?:(?!%2f)[^\\s/:])+)*?%2f(?:live|movie|series|timeshifts?)%2f(?:(?!%2f)[^\\s/:&|])+%2f)(?:(?!%2f)[^\\s/:&|?#])+'),
    (0, '(?i)([?&](?:password|passwd|pass|pwd|(?:[a-z0-9]+_)?token)=)[^&#;\\s\'\\"<>)}\\]|]*'),
    (0, '(?i)((?:%3f|%26)(?:password|passwd|pass|pwd|(?:[a-z0-9]+_)?token)%3d)(?:(?!%26|%23|%3b)[^&#;\\s\'\\"<>)}\\]:|])*'),
    (0, '(?i)((?:\\b|(?<=%0[ad]))[a-z][a-z0-9+.-]*%3a//(?!(?:127\\.0\\.0\\.1|localhost)(?:(?::|%3a)\\d{1,5})?(?:/|%2f))[^/\\s?#\'\\"<>]+/[^/\\s?#\'\\"<>]+/)[^/\\s?#\'\\"<>]+(/\\d+(?:\\.(?:ts|m3u8|mp4|mkv|avi|flv|m4v|mpd|ch|mp3|aac|m4a|ogg|oga|opus|flac|wav|ac3|webm|mov|mpe?g|m2ts|mts|wmv|3gp))?)(?=$|[\\s\\"\'<>)\\]|:,;&?#]|%0[ad]|https?(?::|%3a))'),
    (0, '(?i)((?:\\b|(?<=%0[ad]))[a-z][a-z0-9+.-]*%3a%2f%2f(?!(?:127\\.0\\.0\\.1|localhost)(?:(?::|%3a)\\d{1,5})?(?:/|%2f))(?:(?!%2f)[^\\s/:?#&|\\"\'<>])+%2f(?:(?!%2f)[^\\s/:?#&|\\"\'<>])+%2f)(?:(?!%2f)[^\\s/:?#&|\\"\'<>])+(%2f\\d+(?:\\.(?:ts|m3u8|mp4|mkv|avi|flv|m4v|mpd|ch|mp3|aac|m4a|ogg|oga|opus|flac|wav|ac3|webm|mov|mpe?g|m2ts|mts|wmv|3gp))?)(?=$|[\\s\\"\'<>)\\]|:,;&?#%]|%0[ad]|https?(?::|%3a))'),
    (0, '(?im)^[^\\r\\n]*\\bPlayerApp::processStart\\b[^\\r\\n]*'),
    (0, '(?i)((?:\\b|(?<=%0[ad]))https?(?::|%3a)//(?!(?:127\\.0\\.0\\.1|localhost)(?:(?::|%3a)\\d{1,5})?(?:/|%2f))[^/\\s?#"\'<>|)]+/(?:(?:live|movie|series|timeshifts?)/)?[^/\\s?#<>|]+/)[^/\\s?#<>|]+(/\\d+(?:\\.(?:ts|m3u8|mp4|mkv|avi|flv|m4v|mpd|ch|mp3|aac|m4a|ogg|oga|opus|flac|wav|ac3|webm|mov|mpe?g|m2ts|mts|wmv|3gp))?)(?=$|[\\s\\"\'<>)\\]|:,;&?#]|%0[ad]|https?(?::|%3a))'),
    (0, '(?i)((?:\\b|(?<=%0[ad]))https?%3a%2f%2f(?!(?:127\\.0\\.0\\.1|localhost)(?:(?::|%3a)\\d{1,5})?(?:/|%2f))(?:(?!%2f|%3f|%23)[^\\s"\'<>|)\\]])+%2f(?:(?:live|movie|series|timeshifts?)%2f)?(?:(?!%2f|%3f|%23)[^\\s"\'<>|)\\]])+%2f)(?:(?!%2f|%3f|%23)[^\\s"\'<>|)\\]])+(%2f\\d+(?:\\.(?:ts|m3u8|mp4|mkv|avi|flv|m4v|mpd|ch|mp3|aac|m4a|ogg|oga|opus|flac|wav|ac3|webm|mov|mpe?g|m2ts|mts|wmv|3gp))?)(?=$|[\\s\\"\'<>)\\]|:,;&?#]|%3f|%23|%26|%0[ad]|https?(?::|%3a))'),
    (0, '(?i)(/iptv/)[^/\\s?#&\\"\'<>|]+(?=/[^/\\s?#&\\"\'<>|]+/index\\.m3u8(?:$|[\\s?#&\\"\'<>|):,;\\]]))'),
    (0, '(?i)(%2fiptv%2f)(?:(?!%2f)[^/\\s?#&\\"\'<>|])+(?=%2f(?:(?!%2f)[^/\\s?#&\\"\'<>|])+%2findex\\.m3u8(?:$|[\\s?#&\\"\'<>|):,;\\]]|%3f|%23|%26))'),
    (0, '(?m)^[^\\n]*hds-navigator: pagina: [^\\n]*'),
    (0, '(?<![A-Za-z0-9_-])(?:AIza[0-9A-Za-z_-]{35}|ya29\\.[0-9A-Za-z_.-]{16,}|1//0[0-9A-Za-z_-]{16,})(?![A-Za-z0-9_-])'),
    (0, '(?<![A-Za-z0-9_+/=%-])[A-Za-z0-9_+/=%-]{32,}(?![A-Za-z0-9_+/=%-])'),
    (0, '\\.(?:[A-Za-z0-9_-]{1,20}\\.){0,3}(?:m?js|css|json|html?|wasm|map|png|jpe?g|svg|woff2?)\\b'),
    (0, '[0-9]'),
    (0, '[A-Za-z]'),
    (0, '(?m)^([ \\t]*(?:[CNL]:|CWS[ \\t]*=|[cn]:(?=[ \\t]*\\S+[ \\t]+[0-9]+[ \\t]))[ \\t]*\\S+[ \\t]+\\S+[ \\t]+\\S+[ \\t]+)\\S+'),
    (0, '(?im)^([ \\t]*N:[ \\t]*\\S+[ \\t]+\\S+[ \\t]+\\S+[ \\t]+\\*{3}[ \\t]+)(?:[a-f0-9]{28}|[a-f0-9]{2}(?:[ \\t]+[a-f0-9]{2}){13})(?=\\s|$)'),
    (0, '(?m)^([ \\t]*F:[ \\t]*\\S+[ \\t]+)\\S+'),
    (0, '(?im)(\\bauthorization[ \\t]*[=:][ \\t]*)\\S.*$'),
    (0, '(?im):\\d*:\\d*:\\d*:\\d*:\\d*:\\d*:|:[0-9A-FX]{32}:|pass|pwd|psk|parol|wep_key|@|%40|authoriz|/(?:live|movie|series|timeshifts?)/|^\\s*(?:[cnlf]:|cws)|%2f(?:live|movie|series|timeshifts?)%2f|[?&](?:user(?:name)?|usr|uname|login|(?:[a-z0-9]+_)?token)=|(?:%3f|%26)(?:user(?:name)?|usr|uname|login|(?:[a-z0-9]+_)?token)%3d|%3a//|%3a%2f%2f|kennwort|mot de passe|contrase|wachtw|has[l\u0142]o|heslo|jelsz|lozink|geslo|salasan|adgangskode|senord|parool|slapta|[\u015fs]ifre|senha|lykil|\u043f\u0430\u0440\u043e\u043b|\u03ba\u03c9\u03b4\u03b9\u03ba|\u0643\u0644\u0645\u0629'),
    (0, '(?i)kennwort|mot de passe|contrase|wachtw|has[l\u0142]o|heslo|jelsz|lozink|geslo|salasan|adgangskode|senord|passord|parool|slapta|[\u015fs]ifre|senha|lykil|\u043f\u0430\u0440\u043e\u043b|\u03ba\u03c9\u03b4\u03b9\u03ba|\u0643\u0644\u0645\u0629|passw'),
    (0, '(?<![a-zA-Z0-9_./%+~-])[a-zA-Z0-9_./%+~-]{20,}={0,2}(?![a-zA-Z0-9_./%+~=-])'),
    (0, '\\\\.|"(?:[^"\\\\]|\\\\.)*"'),
    (0, '[ \\t\\r\\n]*:'),
    (0, '[ \\t]*(?:=|["\'][ \\t\\r\\n]*:)'),
    (0, '(?im)^([ \\t]*(?:boxkey|rsakey|deskey|aeskeys?|[a-z0-9_.-]*(?:token|api[_-]?key|client[_-]?secret|access[_-]?key|private[_-]?key|secret[_-]?key|session[_-]?key|encryption[_-]?key)[a-z0-9_.-]*|(?:[a-z0-9_.-]*[._-])?(?:key|secret|pin[0-9]*|servicepin|setuppin|auth|authorization|cookie|jwt|cw[01]?|biss[0-9]*))[ \\t]*[=:][ \\t]*)\\S.*$'),
    (0, '(?i)(?<![\\w.-])((?:boxkey|rsakey|deskey|aeskeys?|[a-z0-9_.-]*(?:token|api[_-]?key|client[_-]?secret|access[_-]?key|private[_-]?key|secret[_-]?key|session[_-]?key|encryption[_-]?key)[a-z0-9_.-]*|(?:[a-z0-9_.-]*[._-])?(?:key|secret|pin[0-9]*|servicepin|setuppin|auth|authorization|cookie|jwt|cw[01]?|biss[0-9]*))[\\"\']?[ \\t]*[=:][ \\t]*)(?:(\\")[^\\"]*\\"|(\')[^\']*\'|[^\\s,;&#\\"\'<>)}\\]]+)'),
    (0, '(?is)(<(?P<cheie_xml>(?:[a-z0-9_.-]*(?:password|passwd|passphrase|pwd|wep_key[0-9]?|parol[a-z\\u0103\\u00e2\\u00ee\\u0219\\u021b]*)|(?:[a-z0-9_.-]*[._-])?(?:pass|psk|ptopass|wspass|krpass))|(?:boxkey|rsakey|deskey|aeskeys?|[a-z0-9_.-]*(?:token|api[_-]?key|client[_-]?secret|access[_-]?key|private[_-]?key|secret[_-]?key|session[_-]?key|encryption[_-]?key)[a-z0-9_.-]*|(?:[a-z0-9_.-]*[._-])?(?:key|secret|pin[0-9]*|servicepin|setuppin|auth|authorization|cookie|jwt|cw[01]?|biss[0-9]*)))(?=[ \\t\\r\\n>])(?:[^<>"\']|"[^"]*"|\'[^\']*\')*(?<!/)>)(.*?)(?=</(?P=cheie_xml)[ \\t\\r\\n]*>|\\Z)'),
    (0, '(?i)(\\bcw[01]?[ \\t]*[=:][ \\t]*)(?:[0-9a-f]{2}[ \\t]*){8,32}(?![0-9a-f])'),
    (2, '(?<![\\w.-])(config(?:\\.[\\w-]+)+)(["\'])?([ \\t]*[=:][ \\t]*)("(?:[^"\\\\]|\\\\.)*"|\'(?:[^\'\\\\]|\\\\.)*\'|\\[[^\\]\\r\\n]*\\]|(?(2)[^,}\\]\\r\\n]*|[^\\r\\n]*?(?=[,; \\t]+["\']?config\\.|[\\r\\n]|$)))'),
    (0, '(?i)token|secret|password|passwd|passphrase|pwd|parol|credential|(?:^|[_-])(?:pass|psk|pin[0-9]*|servicepin|setuppin|auth|cookie|jeton|pw)(?:$|[_-])|(?:api|access|private|public|session|des|wep|wpa|aes|ssh)[_-]?key|pin[0-9]*$|(?<!by)(?<!com)(?<!tres)(?<!sur)(?<!over)(?<!under)(?<!low)(?<!high)(?<!band)(?<!all)(?<!one)(?<!two)(?<!first)(?<!multi)(?<!single)pass$'),
    (2, '(?<!mon)(?<!tur)(?<!hoc)(?<!don)(?<!joc)(?<!whis)(?<!lac)(?<!hic)(?<!mic)key[0-9]*$'),
    (0, '(?i)(?:active|enabled|enable|disabled|disable|timeout|interval|length|tries|retries|visible|visibility|show|hide|save|remember|type|mode|url|port)$|^(?:store|use|has|is|ask|require|protect)(?:_|(?-i:[A-Z]))'),
    (0, '(?i)(?<![\\w.-])([\\w.-]+_api)(["\']?[ \\t]*[=:][ \\t]*)("(?:[^"\\\\]|\\\\.)*"|\'(?:[^\'\\\\]|\\\\.)*\'|[^\\s,;&#"\'<>)}\\]\\[{]+)'),
    (0, '(?<![\\w.-])([\\w.-]+)["\']?[ \\t]*[=:][ \\t]*(["\'])'),
    (0, '[^\\r\\n]+'),
    (0, '[^\\W\\d_]{1,12}\\Z'),
    (0, '[a-fA-F]+\\Z'),
    (0, '(?<![A-Za-z0-9_-])(?:eyJ[A-Za-z0-9_-]{4,}\\.[A-Za-z0-9_-]{4,}\\.[A-Za-z0-9_-]{4,}(?![A-Za-z0-9_=-])|(?:gsk_|xai-|sk-)[A-Za-z0-9_-]{8,})'),
    (2, '(?:username|user|usr|uname|login|account|cont|utilizator|httpuser|email|e-mail|mac)'),
    (0, '(?i)(?:(?<![\\w.-])|(?<=%26)|(?<=%3f)|(?<=%3b))(?:config(?:\\.[\\w-]+)*\\.)?(?:username|user|usr|uname|login|account|cont|utilizator|httpuser|email|e-mail|mac)["\']?[ \\t]*(?:[=:]|%3d)[ \\t]*("(?:[^"\\\\]|\\\\.)*"|\'(?:[^\'\\\\]|\\\\.)*\'|(?:(?!%26|%23|%3b|%3f)[^\\s,;&#"\'<>)}\\]|])+)'),
    (0, '(?i)(?:://|%3a//|%3a%2f%2f)((?:(?!%2f|%3a)[^/\\s:@])+)(?=:|%3a)'),
    (0, '(?i)(?:://|%3a//|%3a%2f%2f)(?:(?!%2f)[^/\\s])+(?:/|%2f)(?:(?:live|movie|series|timeshifts?|hls)(?:/|%2f))?((?:(?!%2f)[^/\\s?#\\"\'<>])+)(?=/(?:\\*\\*\\*)/|%2f(?:\\*\\*\\*)%2f)'),
    (0, '(?i)([?&;]|%3f|%26|%3b)((?:(?!%3d|%26|%3b|%23|%3f)[a-z0-9_.%+-])+)(=|%3d)((?:(?!%26|%23|%3b)[^&#;\\s\\"\'<>}|])*)'),
    (0, '(?m)^([A-Za-z_][\\w.-]*:)(?:\\$[^:\\s]+|[./0-9A-Za-z]{13})((?::\\d*){7}[ \\t]*\\r?$)'),
    (0, '(?m)^([A-Za-z_][\\w.-]*:\\d+:)[0-9A-Fa-fX]{32}:[0-9A-Fa-fX]{32}(:)'),
    (0, '\\{(?:[^{}"]|"(?:[^"\\\\]|\\\\.)*")*\\}'),
    (0, ':[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}:|-[0-9A-Fa-f]{2}-[0-9A-Fa-f]{2}-[0-9A-Fa-f]{2}-[0-9A-Fa-f]{2}-|%3[aA][0-9A-Fa-f]{2}%3[aA]'),
    (0, '(?=[0-9A-Fa-f]{2}(?:[:-]|%3[aA]))(?:(?<![0-9A-Fa-f])|(?<=%[0-9A-Fa-f]{2}))(?<![0-9A-Fa-f][:-])(?<![0-9A-Fa-f]%3[aA])([0-9A-Fa-f]{2}(:|-|%3[aA])[0-9A-Fa-f]{2}\\2[0-9A-Fa-f]{2})\\2([0-9A-Fa-f]{2})\\2([0-9A-Fa-f]{2})\\2([0-9A-Fa-f]{2})(?![0-9A-Fa-f])(?!(?::|-|%3[aA])[0-9A-Fa-f])'),
    (0, '(?:(?<![\\w.-])|(?<=%26)|(?<=%3[fF]))mac[ \\t]*(?:=|%3[dD])[ \\t]*["\']?\\Z'),
    (0, '(?m)((?:^|(?<=[^\\w-])|(?<=%26)|(?<=%3[fF]))((?:[\\w.-]*[._])?mac)["\']?[ \\t]*(?:=|:|%3[dD])[ \\t]*["\']?([0-9A-Fa-f]{6}))([0-9A-Fa-f]{6})(?![0-9A-Za-z])'),
    (0, 'mac["\']?[ \\t]*(?:=|:|%3[dD])[ \\t]*["\']?[0-9A-Fa-f]{12}(?![0-9A-Za-z])'),
    (0, '(?i)((?:(?<![\\w-])|(?<=%26)|(?<=%3f))chCode(?:["\']?[ \\t]*[=:][ \\t]*["\']?|%3d))((?:(?!%26|%23)[^&#\\s"\'<>,;)}\\]|])+)'),
    (0, '(?i)(?:(?<![\\w-])|(?<=%26)|(?<=%3f))chCm(?:["\']?[ \\t]*[=:][ \\t]*["\']?|%3d|%253d)'),
    (0, '(?i)&end=|%26end%3d|%2526end%253d|chcm|[\\s"\'<>|]'),
    (0, '(?:(?!%26|%23)[^&#\\s"\'<>,;)}\\]|])*'),
    (0, '(?:(?<==)|(?<=%3[dD])|(?<=%253[dD]))([A-Za-z0-9+/_-]+(?:(?:%2[BbFf]|%25(?!2[36])[0-9A-Fa-f]{2})+[A-Za-z0-9+/_-]+)*(?:%2[BbFf]|%25(?!2[36])[0-9A-Fa-f]{2})*(?:%3[dD]|=){0,2})'),
    (0, '(?:=|%3[dD]|%253[dD])[A-Za-z0-9+/_%-]{8}'),
    (0, '(?:^|(?<=[^A-Za-z0-9_.%-])|(?<=%[0-9A-Fa-f]{2}))([A-Za-z0-9_.-]{1,40})(?:=|%3[dD]|%253[dD])\\Z'),
    (0, '[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f\\x7f]'),
    (0, '[A-Za-z0-9+/_-]{8,}'),
    (0, '(?i)mac|[:@-]|%3a|pass|pwd|psk|parol|token|key|secret|auth|chcode'),
    (0, '(?:[\\w-]\\.[\\w-]|:\\d)[\\w.:-]*\\Z'),
    (0, '(?i)://|%3a//|%3a%2f%2f|\\bhttps?//'),
    (16, '(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[ \\t]*\\r?\\n)(.*?)(?=-----END [A-Z0-9 ]*PRIVATE KEY-----|\\Z)'),
    (16, '(-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----(?:\\\\r)?\\\\n)(.*?)(?=(?:\\\\r)?\\\\n-----END [A-Z0-9 ]*PRIVATE KEY-----|[\\"\'\\r\\n]|\\Z)'),
    (2, '<menu\\b(?:[^<>"\']|"[^"]*"|\'[^\']*\')*>'),
    (0, '(?<![\\w:.-])key\\s*=\\s*(?:"[A-Za-z0-9_.-]+"|\'[A-Za-z0-9_.-]+\')'),
    (0, '(?i)(\\b[0-9a-f]{10}:0:[0-9a-f]{128}:)[0-9a-f]{128}|("profile-[^"]*"\\s*:\\s*")[^"]{20,}'),
    (0, '[^/\\s]+/\\d+(?:\\.[A-Za-z0-9]+)?(?:[/?#]|\\Z)'),
    (0, '(?i)\\b([a-z][a-z0-9+.-]*)%3a(//|%2f%2f)([^\\s:]+)'),
    (0, '(?i)%3a'),
    (2, '\\d+(?:\\.(?:ts|m3u8|mp4|mkv|avi|flv|m4v|mpd|ch|mp3|aac|m4a|ogg|oga|opus|flac|wav|ac3|webm|mov|mpe?g|m2ts|mts|wmv|3gp))?\\Z'),
    (0, '%[0-9A-F]{2}'),
    (2, '/(?=([^/\\s]+)/([^/\\s]+)/\\d+(?:\\.(?:ts|m3u8|mp4|mkv|avi|flv|m4v|mpd|ch|mp3|aac|m4a|ogg|oga|opus|flac|wav|ac3|webm|mov|mpe?g|m2ts|mts|wmv|3gp))?(?=$|[\\s\\"\'<>)\\]|:,;&?#/]|%0[ad]|https?(?::|%3a)))'),
    (8, '/([^/\\s]+)/([^/\\s]+)(?=\\r?$)'),
    (0, '(?i)/hlsr/([^/\\s?#\'\\"<>]+)/\\Z'),
    (0, '\\"([A-Za-z][A-Za-z0-9+.-]{0,15}://[^\\"\\\\\\s]+)'),
    (0, '[0-9A-Za-z_-]{1,64}\\Z'),
    (0, '\\d'),
    (0, '(?i)(/hls/[^/\\s?#\'\\"<>]+/)[^/\\s?#\'\\"<>]+(/\\d+/)[0-9a-f]{32}(?=/)'),
    (0, '(?i)(/hlsr/)[^/\\s?#\'\\"<>]+(/[^/\\s?#\'\\"<>]+/)[^/\\s?#\'\\"<>]+(/\\d+/)'),
    (0, '(?i)(/hls/)[0-9a-f]{32}(/\\d+_\\d+\\.ts)'),
    (0, '[^\\s\\"\'<>]*'),
    (0, '^\\d+:\\d+:[0-9A-Fa-f]+:'),
    (0, '^[a-z0-9_.-]+$'),
    (0, '^\\d+(?:\\.\\d+)+(?:[a-z][a-z0-9.+~-]*|-r\\d+)?$'),
    (0, '(?i)(?:^|[._\\s-])(?:user(?:name)?|usr|uname|login|utilizator)(?:[0-9]*$|[._\\s-])|nume\\s+de\\s+utilizator'),
    (0, '(?i)passw|pwd(?:\\b|[._0-9])|kennwort|mot de passe|contrase|wachtw|has[l\u0142]o|heslo|jelszo|lozink|geslo|salasan|adgangskode|losenord|passord|parool|slaptazod|sifre|senha|lykilor|\u043f\u0430\u0440\u043e\u043b|\u03ba\u03c9\u03b4\u03b9\u03ba|\u0643\u0644\u0645\u0629 (?:\u0627\u0644\u0645\u0631\u0648\u0631|\u0627\u0644\u0633\u0631)'),
    (0, '(?i)user(?:name)?[0-9]*\\s*$|benutzer|utilisateur|usuari|utente|gebruiker|uzytkownik|uzivatel|felhasznalo|korisni[kc]|uporabni|kayttaja|bruger|anvandar|bruker|kasutaja|naudotoj|lietotaj|kullan[\u0131i]c[\u0131i]|notand|utilizador|\u043f\u043e\u043b\u044c\u0437\u043e\u0432\u0430\u0442\u0435\u043b|\u043a\u043e\u0440\u0438\u0441\u0442\u0443\u0432\u0430\u0447|\u043a\u043e\u0440\u0438\u0441\u043d\u0438|\u03c7\u03c1\u03b7\u03c3\u03c4\u03b7|\u0645\u0633\u062a\u062e\u062f\u0645'),
    (0, '(?i)parol|passw|passphrase|(?:^|[._\\s])(?:pass|pwd|psk)(?:\\b|[._])'),
    (0, '(?i)wlan|wi-?fi|wireless|wpa|hotspot|netzwerk.*funk'),
    (0, '[ \\t]*(?:[0-9A-Fa-f]{2}[ \\t]?){8,}'),
    (0, '[ \\t]*[0-9A-Fa-f]{4}(?:&[0-9A-Fa-f]{4})?(?::[0-9A-Fa-f]{1,6})?(?:[ \\t]*,[ \\t]*[0-9A-Fa-f]{4}(?:&[0-9A-Fa-f]{4})?(?::[0-9A-Fa-f]{1,6})?)*[ \\t]*'),
    (0, '\\x00HDSRAND\\d*\\x00?'),
    (0, '^config(\\.[^.\\x00-\\x20=]+)+\\Z'),
    (0, '^[^\\x00-\\x20\\x7f]+\\Z'),
    (0, '^\\s*src(?:/gz)?\\s+(\\S+)\\s+(\\S+)'),
    (0, '-+\\s*CHAN\\s*\\[(\\d{1,2})\\]\\s*INFO\\s*-+'),
    (88, '(-?(?:0|[1-9][0-9]*))(\\.[0-9]+)?([eE][-+]?[0-9]+)?'),
    (88, '[0-9A-Fa-f]{4}'),
    (88, '(.*?)(["\\\\\\x00-\\x1f])'),
    (88, '[ \\t\\n\\r]*'),
    (0, '[\\x00-\\x1f\\\\"\\b\\f\\n\\r\\t]'),
    (0, '([\\\\"]|[^\\ -~])'),
    (0, b'[\x80-\xff]'),
    (0, '[\\udc80-\\udcff]+'),
    (0, '[\\xc2-\\xdf][\\x80-\\xbf\u20ac\u201a\u0192\u201e\u2026\u2020\u2021\u02c6\u2030\u0160\u2039\u0152\u017d\u2018\u2019\u201c\u201d\u2022\u2013\u2014\u02dc\u2122\u0161\u203a\u0153\u017e\u0178]|[\\xe0-\\xef][\\x80-\\xbf\u20ac\u201a\u0192\u201e\u2026\u2020\u2021\u02c6\u2030\u0160\u2039\u0152\u017d\u2018\u2019\u201c\u201d\u2022\u2013\u2014\u02dc\u2122\u0161\u203a\u0153\u017e\u0178]{2}|[\\xf0-\\xf4][\\x80-\\xbf\u20ac\u201a\u0192\u201e\u2026\u2020\u2021\u02c6\u2030\u0160\u2039\u0152\u017d\u2018\u2019\u201c\u201d\u2022\u2013\u2014\u02dc\u2122\u0161\u203a\u0153\u017e\u0178]{3}'),
    (0, '\\A[0-9a-f]{32}\\Z'),
    (0, '\\A[0-9]{6}\\Z'),
    (32, '\\A[^\\W_][\\w .-]*\\Z'),
    (0, '\\A[^@\\s]{1,64}@[^@\\s]{1,120}\\.[^@\\s.]{2,24}\\Z'),
    (2, '[a-z0-9]*cams?d?[0-9]*(?!(?-i:[a-z]))|softcam|oscam|ncam|cccam|card|cartel|(?<![a-z])ecm|(?<![a-z])emm|caid|provid|(?<![a-z])ca[_ ]?(?:pmt|info|service|handler|descr)|(?<![a-z])ci[0-9+_ ]|ci\\+|ciplus|dvbapi|descifr|decript|decrypt|descramb|scrambl|criptat|biss|(?<![a-z])cw(?![a-z])|(?<![a-z])[a-z]box(?![a-z])|(?<![a-z])cs[0-9]{3}x|(?<![a-z])sc[0-9]|abonament|subscription|reader|keyserver'),
    (2, 'pass(?:word|wd)?|pwd|parol|(?<![a-z])psk|wpa|ssid|token|jeton|secret|(?<![a-z])key(?![a-z])|apikey|api_key|(?<![a-z])pin(?![a-z])|cookie|authoriz|bearer|credential|cheie|eyJ[\\w-]{8,}\\.[\\w-]{8,}'),
    (0, '(?<![\\d.])(?:\\d{1,3}\\.){3}\\d{1,3}(?![\\d.])'),
    (0, '(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{1,4}:){3,7}[0-9A-Fa-f]{1,4}(?![0-9A-Fa-f:])'),
    (0, '(?<![0-9A-Za-z:])(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6})?::(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6})?(?![0-9A-Za-z:])'),
    (0, '(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f])'),
    (0, '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}'),
    (2, '\\b(?:https?|rtsp|rtmp|rtp|udp|ftp|mms|smb|nfs)://[^\\s\\"\'<>]+'),
    (0, '/(?:media|run/media|mnt|hdd|autofs|home/root/movie|movie)/[^\\s\\"\'<>:]+'),
    (2, '(?:4097|5001|5002|8193|8739):0:[0-9A-Fa-f:]+%3a[^\\s\\"\']*'),
    (0, '^(.*\\[INFO\\] \\[zap\\] .*?) \\| canal: .*$'),
    (2, '(?<![a-z0-9_])[a-z0-9_.-]*(?:pass(?:word|wd)?|pwd|parol(?:a|e)?|token|jeton|secret|key|cheie|api[_-]?key|access[_-]?key|private|psk|pin|auth|authorization|authentication|bearer|user(?:name|s)?|login|utilizator|ssid|wpa|wifi|wlan[0-9]*|essid|serial|s/n|sn|cpuid|chip_?id|die.?id|uuid|cid|cw|control.?word|biss|ecm|emm|cookie|session)(?:[_-][a-z0-9_-]+)?[\\"\']?\\s*[=:]\\s*(?:\\"(?:\\\\.|[^\\"\\\\])*\\"|\'(?:\\\\.|[^\'\\\\])*\'|[^\\n]*)'),
    (2, '(?<![a-z0-9_])(?:pass(?:word|wd)?|pwd|parol(?:a|e)?|token|jeton|secret|key|cheie|api[_-]?key|access[_-]?key|private|psk|pin|auth|authorization|authentication|bearer|user(?:name|s)?|login|utilizator|ssid|wpa|wifi|wlan[0-9]*|essid|serial|s/n|sn|cpuid|chip_?id|die.?id|uuid|cid|cw|control.?word|biss|ecm|emm|cookie|session)\\s+[^\\n]*'),
    (16, '<enigma2crashlog>\\s*<!\\[CDATA\\[(.*?)\\]\\]>\\s*</enigma2crashlog>'),
    (16, '<version>(.*?)</version>'),
    (16, '<crashdate>(.*?)</crashdate>'),
    (16, '<enigma2stiva>\\s*<!\\[CDATA\\[(.*?)\\]\\]>\\s*</enigma2stiva>'),
    (0, 'prima pornire: niciun dosar hdsatelit/ssh pe stick'),
    (0, 'stare ok\\b'),
    (0, 'se cauta o copie a altei imagini|0 copii gasite|nicio copie|setarile puse'),
    (2, 'eroare|esec|e\u0219ec|error|fail|cazut|c\u0103zut|blocat|timeout|traceback|exception'),
    (0, '^(Current thread|Thread) 0x[0-9A-Fa-f]+( \\[(.*)\\])? \\(most recent call first\\):$'),
    (0, '^== stivele Python \\((citite din Python|din semnal, toate firele|din semnal, semnalul [0-9]+)\\)$'),
    (0, '^  File "([A-Za-z0-9_./-]+)", line ([0-9]+|\\?\\?\\?) in ([A-Za-z0-9_<>]+)$'),
    (0, 'python3(\\.[0-9]+)?/'),
    (0, '[^A-Za-z0-9 _.()-]'),
    (0, '[0-9]+\\.[0-9]+\\.[0-9]+\\.[0-9]+'),
    (0, '\\A[A-Za-z0-9][A-Za-z0-9._+-]{0,47}\\Z'),
    (0, '\\A[a-z0-9_]{1,40}\\Z'),
    (0, b'blocat|cazut|c\xc4\x83zut|eroare|error|esec|exception|e\xc8\x99ec|fail|most\\ recent\\ call|timeout|traceback'),
    (72, '\n  =\\?                   # literal =?\n  (?P<charset>[^?]*?)   # non-greedy up to the next ? is the charset\n  \\?                    # literal ?\n  (?P<encoding>[qQbB])  # either a "q" or a "b", case insensitive\n  \\?                    # literal ?\n  (?P<encoded>.*?)      # non-greedy up to the next ?= is the encoded string\n  \\?=                   # literal ?=\n  '),
    (0, '[\\041-\\176]+:$'),
    (0, '\\n[^ \\t]+:'),
    (0, '[][\\\\()<>@,:;".]'),
    (0, '[\\\\"]'),
    (256, '^(?P<name>\\w+)\\*((?P<num>[0-9]+)\\*?)?$'),
    (0, '[!-9;-~]+$'),
    (0, '\\r\\n|\\r|\\n'),
    (0, '(\\r\\n|\\r|\\n)'),
    (0, '(\\r\\n|\\r|\\n)\\z'),
    (0, '^(From |[\\041-\\071\\073-\\176]*:|[\\t ])'),
    (0, '(?P<end>--)?(?P<ws>[ \\t]*)(?P<linesep>\\r\\n|\\r|\\n)?$'),
    (0, b'=([a-fA-F0-9]{2})'),
    (0, '[ \\(\\)<>@,;:\\\\"/\\[\\]\\?=]'),
    (0, b'[^:\\s][^:\\r\\n]*'),
    (0, b'\\n(?![ \\t])|\\r(?![ \\t\\n])'),
    (0, '[\x00- \x7f]'),
    (0, '[\x00-\x1f]'),
    (256, ':\\d+$'),
    (2, '(?:^|,)[ \t]*([^ \t,]+)[ \t]+realm=(["\']?)([^"\']*)\\2'),
    (0, '\\b(?:killall|pkill)\\b[^;&|\\n]*?(?<![\\w./-])enigma2(?![\\w.-])|\\bkill\\b[^;&|\\n]*?(?:\\$\\(\\s*pidof\\s+enigma2\\s*\\)|`\\s*pidof\\s+enigma2\\s*`)'),
    (0, '(?:^|[;&|(`{\\n]|\\$\\(|(?<![\\w-])-c|\\b(?:then|do|else|exec|nohup|sudo|busybox|xargs|time|env))\\s*(?:(?:sudo|nohup|exec|busybox|env|setsid|nice(?:\\s+-n\\s*-?\\d+|\\s+-\\d+)?|ionice(?:\\s+-\\S+)*|timeout(?:\\s+-[sk]\\s*\\S+|\\s+-\\S+)*\\s+\\d+[smhd]?)\\s+)*(?:/[\\w.+-]+)*/?$'),
    (0, '[^A-Za-z0-9 ._+:/-]'),
    (0, '/Plugins/(?:Extensions|SystemPlugins)/([^/]+)/'),
    (0, '(?:(?:/usr)?/s?bin/)?sync|echo\\s+[123]\\s*>\\s*/proc/sys/vm/drop_caches'),
    (0, '(?:\\s+(?:[12]?>>?\\s*/dev/null|2>&1))*$'),
    (0, '([*?[])'),
    (0, b'([*?[])'),
    (16, '%(?:\\(([^)]*)\\))?[#0 +-]*(\\*|\\d+)?(?:\\.(\\*|\\d+))?[hlL]?(.)'),
    (0, '^(mmcblk[0-9]+|nvme[0-9]+n[0-9]+)p[0-9]+$'),
    (0, '^mmcblk[0-9]+(rpmb|boot[0-9]+)$'),
    (0, '2\\.|3\\.[01]\\D'),
    (0, '[A-Za-z0-9_.-]{1,40}'),
    (0, b'([0-9]{1,20}) '),
    (0, 'can\'t concat (?:str|bytes) to (?:bytes|str)|can only concatenate str \\(not \\"bytes\\"\\) to str|\'str\' object has no attribute \'decode\'|\'bytes\' object has no attribute \'encode\'|a bytes-like object is required|cannot use a (?:string|bytes) pattern on a (?:bytes|string)-like object'),
    (0, "name '(?:unicode|basestring|xrange|raw_input|long|unichr|execfile|reload|file|cmp|coerce|apply|buffer|intern|reduce)' is not defined"),
    (0, '/Plugins/(Extensions|SystemPlugins)/([^/]+)/'),
    (0, '(?i)(?:pass|passwd|password|pwd|token|secret|apikey|api_key)[\\"\']?\\s*[=:](.*)'),
    (0, '\\b[A-Za-z][A-Za-z0-9+.-]*://[^\\s\\"\'<>]+'),
    (0, '(?<![0-9A-Fa-f:])([0-9A-Fa-f]{2})[:-]([0-9A-Fa-f]{2})[:-]([0-9A-Fa-f]{2})(?:[:-][0-9A-Fa-f]{2}){3}(?![0-9A-Fa-f:])'),
    (0, '(?<![0-9.])([0-9]{1,3})\\.([0-9]{1,3})\\.[0-9]{1,3}\\.[0-9]{1,3}(?![0-9.])'),
    (0, '(?<![0-9A-Za-z:])(?:[0-9A-Fa-f]{1,4}:){5,7}[0-9A-Fa-f]{1,4}(?![0-9A-Za-z:])'),
    (0, '(://)[^/@\\s]*@'),
    (0, '/Components/(Converter|Renderer|Sources)/([^/]+?)\\.py[co]?$'),
    (0, '^([\\w.<>]+)\\(\\) (?:missing \\d+ required|takes \\d+|takes from|takes no |got an unexpected keyword|got multiple values)'),
    (0, '(?im)^[ \\t]*(?:__version__|version|plugin_version|VERSION)[ \\t]*=[ \\t]*[\\"\']([^\\"\'\\n]{1,40})[\\"\']'),
    (0, '(?im)^[ \\t#]*version[ \\t]*[:=][ \\t]*[\\"\']?([0-9][0-9A-Za-z._+-]{0,39})'),
    (0, '\\A(\\d{10,})-([0-9a-f]{32})-(\\d+)\\.txt\\.gz\\Z'),
    (0, '(?i)vpn|wireguard|openvpn|wg-quick'),
    (0, '(?i)kodi'),
    (0, '^[A-Za-z0-9][A-Za-z0-9+._-]{0,127}$'),
    (0, '^[A-Za-z0-9_][A-Za-z0-9_.+-]{0,127}$'),
    (0, '^enigma2_crash_(\\d+)\\.log$'),
    (0, '(?i)(token|password|passwd|passphrase|parola|psk|secret|pin(?:[.][0-9]+)*\\s*=|key(?:[.][0-9]+)*\\s*=|(?:api|access|private|auth)[ _.-]?key\\s*[=:]|\\bchei[ae](?:[ _.-]?api)?\\s*[=:]|(?<![a-z0-9])(?:pass|pwd)\\s*=|[?&;](?:pass|pwd|pw|auth|sid|sessionid|sig|signature)=|\\bauthorization\\s*[=:]|\\bbearer\\s+[a-z0-9._~+/=-]{6,}|\\b(?:set-)?cookie\\s*:|[a-z][a-z0-9+.-]*://[^/\\s:@]+:[^/\\s@]+@)'),
    (0, '^(\\d{4})-(\\d\\d)-(\\d\\d) (\\d\\d):(\\d\\d)(?::(\\d\\d))? (.*)$'),
    (0, 'enigma2 (?:s-a oprit neasteptat|oprita la cerere, nu e o cadere) \\(cod (\\d+)'),
    (0, 'File "([^"]+)", line (\\d+), in (.+?)\\s*$'),
    (0, '^\\s*(?:[<\\[][^>\\]]*[>\\]]\\s*)?([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception|Exit|Interrupt|Iteration|Warning|Fault))(?::\\s?(.*))?$'),
    (0, '^\\s*(?:<[^>]{0,40}>\\s*)?\\[([A-Za-z0-9_][A-Za-z0-9_.+-]{0,63})\\]'),
    (0, '; cauza: ([a-z+]+)(?:: (.*))?$'),
    (0, '\\bin ([A-Za-z0-9._+/-]+)'),
    (0, '^\\d+\\.\\d+\\.\\d+ \\d{4}-\\d{2}-\\d{2}$'),
    (2, '^(?:hi)?(3[0-9]{3}[a-z]{1,2}v[0-9]{3}[a-z]?)$'),
    (0, b'^boot to recovery menu\\r?\\n?$'),
    (0, b'bootcmd=(?:setenv vfd_msg rcvy; *)?(?:setenv notee y; *)?setenv bootargs \\$\\(bootargs_common\\); *mmc read 0 (0x[0-9a-fA-F]+) (0x[0-9a-fA-F]+) (0x[0-9a-fA-F]+); *bootm (0x[0-9a-fA-F]+)\\r?\\n?'),
    (0, '(?:setenv vfd_msg andr; *)?setenv bootargs \\$\\(bootargs\\) \\$\\(bootargs_common\\); *run bootcmd_android; *run bootcmd_fallback'),
    (0, '^boot emmcflash0\\.linuxkernel([1-9])$'),
    (0, 'emmcflash0\\.linuxkernel([1-9][0-9]?)?:?'),
    (2, '^STARTUP_([0-9]+)$'),
    (2, '^STARTUP_LINUX_([0-9]+)_BOXMODE_([0-9]+)$'),
    (2, '^STARTUP_LINUX_([0-9]+)$'),
    (0, 'bootcmd=([ -~]*)\\r?\\nbootargs=([ -~]*)\\r?\\n?'),
    (0, '\\bmmc read 0 0x([0-9a-fA-F]{1,8}) 0x([0-9a-fA-F]{1,8}) 0x([0-9a-fA-F]{1,8}) *;'),
    (0, '\\bboxmode=([0-9]{1,3})\\b'),
    (0, '^usb0\\.sda([1-9][0-9]*)$'),
    (0, '^/dev/sda[1-9][0-9]*$'),
    (0, '^/dev/((?:sd[a-z]+|mmcblk[0-9]+p)[1-9][0-9]*)$'),
    (0, '^UUID=([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})$'),
    (0, '^PARTUUID=([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}|[0-9a-fA-F]{8}-[0-9a-fA-F]{2})$'),
    (0, '^linuxrootfs[1-9][0-9]*$'),
    (0, '^(?:[A-Za-z0-9_-]+/)?linuxrootfs[1-9][0-9]*$'),
    (0, "^boot (\\S+) '([ -&(-~]*)'\\n?$"),
    (0, "(?<![^ '=])root=([^ '\\r\\n]+)"),
    (0, '^/dev/mmcblk0p[1-9][0-9]*$'),
    (0, '^linuxrootfs([1-9][0-9]?)$'),
    (2, 'loading STARTUP|not found|fallback|booting kernel|bootmenu exit code|is not present|STARTUP_RECOVERY found|copying STARTUP_RECOVERY'),
    (0, '((?:PART)?UUID=)[\\"\']?[0-9A-Za-z-]+'),
    (0, "[^A-Za-z0-9_.:/ ,()'=?+-]"),
    (0, '^[0-9a-f]{64}$'),
    (0, '(?m)^machinebuild=[\'\\"]?(?:hk1box|mecoolk5|starnet-twin4000|x96mini|hk1rboxr1)[\'\\"]?\\s*$'),
    (0, '(?m)^machinebuild=[\'\\"]?(?:gtcombo|gtxcombo|xcyber)[\'\\"]?\\s*$'),
    (0, 'linuxrootfs([1-9][0-9]*)\\Z'),
    (0, '^sd[a-d]$'),
    (0, '^[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$'),
    (0, '^https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?/\\S*$'),
    (0, '^(lamedb5?|bouquets\\.(tv|radio)|userbouquet\\..*|blacklist|whitelist|satellites\\.xml|cables\\.xml|terrestrial\\.xml|timers\\.xml|autotimer\\.xml)$'),
    (0, '^(kernel-image|kernel-[0-9]|kernel$)|-(bootargs|recovery|fastboot|bootlogo|param|partitions)-|^(bootargs|recovery|fastboot|bootlogo)-'),
    (0, '^config\\.(Nims\\.|av\\.|timezone\\.|osd\\.language=|misc\\.country=)'),
    (0, '^[a-z][a-z0-9]*$'),
    (0, '\\\\([0-7]{3})'),
    (0, '^[0-9A-Za-z-]{1,64}$'),
    (0, '/ata[0-9]+/'),
    (0, '(mmcblk[0-9]+)(?:p([0-9]+))?'),
    (0, '^sd[a-z]+$'),
    (0, '^mmcblk[0-9]+$'),
    (0, '(?:^|\\s)rootsubdir=((?:[A-Za-z0-9_-]{1,40}/)?[A-Za-z0-9_]+)(?:\\s|$)'),
    (0, '^(?:[A-Za-z0-9_-]{1,40}/)?linuxrootfs[0-9]{1,2}$'),
    (0, '^(linuxrootfs[0-9]+|userdata[0-9]*)$'),
    (0, '^(sd[a-z]+[0-9]*|mmcblk[0-9]+(p[0-9]+)?|nvme[0-9]+n[0-9]+(p[0-9]+)?)$'),
    (0, '^(sd[a-z]+|hd[a-z]+|vd[a-z]+|mmcblk[0-9]+|nvme[0-9]+n[0-9]+)'),
    (0, '^/media/(hdd|usb[0-9]*)/?$'),
    (0, '^([a-z]+)_streamrelay_(url|port|delay)$'),
    (0, '(?<![A-Za-z0-9_.-])(?:[A-Za-z_][A-Za-z0-9_.-]*Color|color)\\s*=\\s*(?P<q>["\'])\\#[0-9a-fA-F]{1,8}(?P=q)(?P<extra>(?P=q))(?=[\\s/>])'),
    (0, '/usr/share/enigma2/+([^/\\s\\"\'<>,;|]+)/'),
    (0, '[\\s,;|]+'),
    (0, '^[^\\\\/:*?\\"<>|\\s]+$'),
    (0, '\\b(pos|size)(\\s*=\\s*\\(\\s*)(-?\\d+)(\\s*,\\s*)(-?\\d+)(\\s*\\))'),
    (0, '\\bgFont(\\(\\s*)("[^"]*"|\\\'[^\\\']*\\\')(\\s*,\\s*)(\\d+)(\\s*\\))'),
    (0, '(["\\\']item(Height|Width)["\\\']\\s*:\\s*)(\\d+)'),
    (0, '(["\\\'][^"\\\']*["\\\']\\s*:\\s*\\(\\s*)(\\d+)(\\s*,\\s*\\[)'),
    (0, '\\b(border_width|borderWidth)(\\s*=\\s*)(\\d+)'),
    (0, '([+-])'),
    (0, '^(ChoiceList|FileList|MovieList|VirtualKeyboard)(Native\\w*|Icon_\\w+)$'),
    (0, '(?<![A-Za-z_])(\\d*)\\s*\\*?\\s*([wh])(?![A-Za-z_])'),
    (0, '^(gata|m|plugin|tasta|imagine):[A-Za-z0-9_.:-]{1,80}$'),
    (0, 'FROM BOUQUET "([^"/]+)"'),
    (0, '^[0-9a-f]{32}$'),
    (0, '^(0x[0-9a-f]*|[0-9]+)(\\.(0x[0-9a-f]*|[0-9]+)){0,3}$'),
    (0, '\\{(text|sursa|tinta)\\}'),
    (0, "^[A-Za-z0-9!#$%&'*+.^_`|~-]{1,64}$"),
    (2, 'retry in ([0-9]+(?:\\.[0-9]+)?)\\s*s'),
    (2, 'try again in (?:(\\d+)h)?(?:(\\d+)m(?!s))?(?:([0-9]+(?:\\.[0-9]+)?)s)?'),
    (0, '^\\s*([0-9]+(?:\\.[0-9]+)?)s\\s*$'),
    (0, 'per[ _-]?day|perday|daily|per[ _-]?month|monthly|free quota|billing period'),
    (0, 'model `([A-Za-z0-9._:/@+-]{1,80})`'),
    (18, '<think>.*?</think>'),
    (0, '<\\|constrain\\|>(?:\\.\\.\\.|\u2026)?|<\\|(?:start|channel|message|end|return|call|endoftext|eot_id|im_start|im_end)\\|>'),
    (0, '^\\s*(?:\\*\\*)?(\\d{1,2})(?:\\*\\*)?\\s*[:.)\\]\\-](?:\\*\\*)?\\s?(.*)$'),
    (2, '^\\s*(translation|traducere|traduction|\xfcbersetzung|ubersetzung)\\s*:\\s*'),
    (0, '(?<=[.!?\u2026])\\s+'),
    (32, '[^\\W\\d_]'),
    (32, '[^\\W\\d_]+'),
    (0, '[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})? (?:AM|PM)'),
    (0, '-?\\d+'),
    (0, '^\\s*(\\d{1,3})(?:[.,](\\d))?\\s*\xb0?\\s*([EeWw])(?:\\s*[-:]?\\s+|\\s*$)'),
    (0, '(?:^|[\\s(])\\d{1,3}[.,]\\d\\s*\xb0?\\s*[EeWw](?:$|[\\s)])'),
    (0, '\\bversion:\\s*(\\d{8,14}-[A-Za-z0-9_.+-]+)'),
    (0, 'DVB: registering new adapter \\(([^)]*)\\)'),
    (0, '[\\s\\[\\]]'),
    (0, 'FROM BOUQUET "([^"]{1,250})"'),
    (0, '^[^.\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff][^\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff]*\\Z'),
    (0, '[\x00-\x1f\x7f-\x9f]'),
    (0, '\\(name != (hdsretea[a-z0-9]+)\\)'),
    (0, '^libpython(\\d{1,2})\\.(\\d{1,3})[a-z]*\\.so(?:\\.[0-9.]+)?$'),
    (0, '^(?:libc|libm|libpthread|libdl|librt|libutil|libgcc_s|libstdc\\+\\+|libatomic|ld-linux[\\w.-]*)\\.so(?:\\.|$)'),
    (0, 'undefined symbol: ((?:_{1,2})?Py[A-Za-z0-9_]*)'),
    (0, '\\.cpython-3([0-9]{1,3})[a-z]*(?:-[^/]*)?\\.so$'),
    (2, "compile ?time (?:Python )?version (\\d+)\\.(\\d+) of module '([^']*)'"),
    (2, 'compile ?time (?:python )?version \\d+\\.\\d+ of module '),
    (0, "No module named '([^']+)'"),
    (0, 'built for Python (\\d+\\.\\d+), this image has Python (\\d+\\.\\d+)'),
    (0, 'built for Python (\\d+\\.\\d+) or older, this image has Python (\\d+\\.\\d+)'),
    (0, 'built for another Python, this image has Python (\\d+\\.\\d+)'),
    (0, '(?<![#\\w])\\d+'),
    (66, '\n    \\A\\s*                                  # optional whitespace at the start,\n    (?P<sign>[-+]?)                        # an optional sign, then\n    (?=\\d|\\.\\d)                            # lookahead for digit or .digit\n    (?P<num>\\d*|\\d+(_\\d+)*)                # numerator (possibly empty)\n    (?:                                    # followed by\n       (?:\\s*/\\s*(?P<denom>\\d+(_\\d+)*))?   # an optional denominator\n    |                                      # or\n       (?:\\.(?P<decimal>\\d*|\\d+(_\\d+)*))?  # an optional fractional part\n       (?:E(?P<exp>[-+]?\\d+(_\\d+)*))?      # and optional exponent\n    )\n    \\s*\\z                                  # and optional whitespace to finish\n'),
    (80, "\n    (?:\n        (?P<fill>.)?\n        (?P<align>[<>=^])\n    )?\n    (?P<sign>[-+ ]?)\n    # Alt flag forces a slash and denominator in the output, even for\n    # integer-valued Fraction objects.\n    (?P<alt>\\#)?\n    # We don't implement the zeropad flag since there's no single obvious way\n    # to interpret it.\n    (?P<minimumwidth>0|[1-9][0-9]*)?\n    (?P<thousands_sep>[,_])?\n"),
    (80, "\n    (?:\n        (?P<fill>.)?\n        (?P<align>[<>=^])\n    )?\n    (?P<sign>[-+ ]?)\n    (?P<no_neg_zero>z)?\n    (?P<alt>\\#)?\n    # A '0' that's *not* followed by another digit is parsed as a minimum width\n    # rather than a zeropad flag.\n    (?P<zeropad>0(?=[0-9]))?\n    (?P<minimumwidth>[0-9]+)?\n    (?P<thousands_sep>[,_])?\n    (?:\\.\n        (?=[,_0-9])  # lookahead for digit or separator\n        (?P<precision>[0-9]+)?\n        (?P<frac_separators>[,_])?\n    )?\n    (?P<presentation_type>[eEfFgG%])\n"),
    (258, '#( Netscape)? HTTP Cookie File'),
    (256, '^([-+])?(\\d\\d?):?(\\d\\d)?$'),
    (256, '^[SMTWF][a-z][a-z], (\\d\\d) ([JFMASOND][a-z][a-z]) (\\d\\d\\d\\d) (\\d\\d):(\\d\\d):(\\d\\d) GMT$'),
    (258, '^(?:Sun|Mon|Tue|Wed|Thu|Fri|Sat)[a-z]*,?\\s*'),
    (320, '^\n    (\\d\\d?)            # day\n       (?:\\s+|[-\\/])\n    (\\w+)              # month\n        (?:\\s+|[-\\/])\n    (\\d+)              # year\n    (?:\n          (?:\\s+|:)    # separator before clock\n       (\\d\\d?):(\\d\\d)  # hour:min\n       (?::(\\d\\d))?    # optional seconds\n    )?                 # optional clock\n       \\s*\n    (?:\n       ([-+]?\\d{2,4}|(?![APap][Mm]\\b)[A-Za-z]+) # timezone\n       \\s*\n    )?\n    (?:\n       \\(\\w+\\)         # ASCII representation of timezone in parens.\n       \\s*\n    )?$'),
    (320, '^\n    (\\d{4})              # year\n       [-\\/]?\n    (\\d\\d?)              # numerical month\n       [-\\/]?\n    (\\d\\d?)              # day\n   (?:\n         (?:\\s+|[-:Tt])  # separator before clock\n      (\\d\\d?):?(\\d\\d)    # hour:min\n      (?::?(\\d\\d(?:\\.\\d*)?))?  # optional seconds (and fractional)\n   )?                    # optional clock\n      \\s*\n   (?:\n      ([-+]?\\d\\d?:?(:?\\d\\d)?\n       |Z|z)             # timezone  (Z is "zero meridian", i.e. GMT)\n      \\s*\n   )?$'),
    (0, '^\\s*([^=\\s;,]+)'),
    (0, '^\\s*=\\s*\\"([^\\"\\\\]*(?:\\\\.[^\\"\\\\]*)*)\\"'),
    (0, '^\\s*=\\s*([^\\s;,]*)'),
    (0, '\\\\(.)'),
    (0, "[!#$%&'*+\\-.^_`|~0-9A-Za-z]+"),
    (0, '([\\"\\\\])'),
    (256, '\\.\\d+$'),
    (0, '%([0-9a-fA-F][0-9a-fA-F])'),
    (0, '\\W'),
    (0, '\\.?[^.]*'),
    (0, '[^.]*'),
    (0, '^\\.+'),
    (256, '^\\#LWP-Cookies-(\\d+\\.\\d+)'),
    (256, '([\\w.+]+)\\s*(?:free-threading build\\s+)?\\(#?([^,]+)(?:,\\s*([\\w ]*)(?:,\\s*([\\w :]*))?)?\\)\\s*\\[([^\\]]+)\\]?'),
    (0, ''),
    (2, '%\\(\\w+\\)[#0+ -]*(\\*|\\d+)?(\\.(\\*|\\d+))?[diouxefgcrsa%]'),
    (2, '^(.?[<>=^])?[+ -]?#?0?(\\d+|{\\w+})?[,_]?(\\.(\\d+|{\\w+}))?[bcdefgnosx%]?$'),
    (0, '^(\\d+|\\w+)(\\.\\w+|\\[[^]]+\\])*$'),
    (0, '(0|([1-9]\\d*))(\\.(0|([1-9]\\d*)))+'),
    (0, '[a-zA-Z][a-zA-Z\\d-]*'),
    (0, '(\\\\[\\\\ #=\\"\\+,;<>])|((\\\\[\\da-zA-Z]{2})+)'),
    (64, '\n        (\n            ([\\x01-\\x1f\\x21\\x24-\\x2A\\x2D-\\x3A\\x3D\\x3F-\\x5B\\x5D-\\x7F]|[\\x80-\U0010ffff]|\\\\([\\\\ #=\\"\\+,;<>]|[\\da-zA-Z]{2}))\n            (\n                ([\\x01-\\x21\\x23-\\x2A\\x2D-\\x3A\\x3D\\x3F-\\x5B\\x5D-\\x7F]|[\\x80-\U0010ffff]|\\\\([\\\\ #=\\"\\+,;<>]|[\\da-zA-Z]{2}))*\n                ([\\x01-\\x1F\\x21\\x23-\\x2A\\x2D-\\x3A\\x3D\\x3F-\\x5B\\x5D-\\x7F]|[\\x80-\U0010ffff]|\\\\([\\\\ #=\\"\\+,;<>]|[\\da-zA-Z]{2}))\n            )?\n        )?\n        '),
    (0, '#([\\da-zA-Z]{2})+'),
    (0, '(\\\\*)"'),
    (0, '(\\\\+)\\Z'),
    (0, '[.\u3002\uff0e\uff61]'),
    (0, '[\x00-,/:-@A-Z[-`{-\x7f]'),
    (0, b'^[a-z0-9\\-_.]+$'),
    (0, b'(0|[1-9]\\d*)(:)'),
    (0, b'(0|[1-9]\\d*)$'),
    (0, b'([^= ]+)=(?:"([^"]*)"|([^,]+)),?'),
    (0, b'^\\[?(?P<host>.*?)\\]?(:\\d+)?$'),
    (0, '^[a-z0-9][a-z0-9+.\\-]{0,120}\\Z'),
    (0, '^(\\d+)([ip])(\\d*)$'),
    (0, 'url\\((https://[^)]+?\\.ttf)\\)'),
    (16, '@font-face\\s*\\{(.*?)\\}'),
    (0, '(?s:.*)\\z'),
    (0, '(?:0|[1-9A-F][0-9A-F]*)(?:_(?:0|[1-9A-F][0-9A-F]*))+\\Z'),
    (80, '\n                (?P<WHITESPACES>[ \\t]+)                    | # spaces and horizontal tabs\n                (?P<NUMBER>[0-9]+\\b)                       | # decimal integer\n                (?P<NAME>n\\b)                              | # only n is allowed\n                (?P<PARENTHESIS>[()])                      |\n                (?P<OPERATOR>[-*/%+?:]|[><!]=?|==|&&|\\|\\|) | # !, *, /, %, +, -, <, >,\n                                                             # <=, >=, ==, !=, &&, ||,\n                                                             # ? :\n                                                             # unary and bitwise ops\n                                                             # not allowed\n                (?P<INVALID>\\w+|.)                           # invalid token\n            '),
    (0, '^[a-z0-9][a-z0-9-]{0,39}$'),
    (0, '^[a-z0-9][a-z0-9-]{0,63}$'),
    (0, '^[a-f0-9]{64}$'),
    (0, '%\\(([^)]+)\\)s'),
    (0, '\\$\\{([^}]+)\\}'),
    (64, '\n        \\[                                 # [\n        (?P<header>.+)                     # very permissive!\n        \\]                                 # ]\n        '),
    (64, '\n        (?P<option>                        # very permissive!\n            (?:(?!=|:)\\S)*             # non-delimiter non-whitespace\n            (?:(?:(?!=|:)\\s)+          # optionally more\n             (?:(?!=|:)\\S)+)*)         #   space-separated words\n        \\s*(?P<vi>=|:)\\s*              # any number of space/tab,\n                                           # followed by any of the\n                                           # allowed delimiters,\n                                           # followed by any space/tab\n        (?P<value>.*)$                     # everything up to eol\n        '),
    (64, '\n        (?P<option>                        # very permissive!\n            (?:(?!=|:)\\S)*             # non-delimiter non-whitespace\n            (?:(?:(?!=|:)\\s)+          # optionally more\n             (?:(?!=|:)\\S)+)*)         #   space-separated words\n        \\s*(?:                             # any number of space/tab,\n        (?P<vi>=|:)\\s*                 # optionally followed by\n                                           # any of the allowed\n                                           # delimiters, followed by any\n                                           # space/tab\n        (?P<value>.*))?$                   # everything up to eol\n        '),
    (0, '\\S'),
    (0, '^get(?P<name>.+)$'),
    (0, '(?:[0-9A-F]{2}:){5}[0-9A-F]{2}\\Z'),
    (0, '^\\s*([A-Z]+[0-9]+):\\s*Status\\(([^)]*)\\)(.*)$'),
    (0, '^(hi)?37[0-9]{2}'),
    (0, '(?:(?:bright|contrast|hue|satu) (?:\\d|[1-9]\\d|100)|(?:sharp|tnr|snr|db|dm|dci|acm) (?:\\d|[1-9]\\d|100|enable|disable)|(?:sharp|tnr|snr|db|dci|acm|all) (?:demoon|demooff)|demomode (?:fixr|fixl)|mode (?:debug|normal))'),
    (2, '(?<![0-9a-z])(4k|uhd)(?![0-9a-z])'),
    (32, '[\\W_]+'),
    (0, '^\\d+[HV]? SID 0x[0-9a-fA-F]+$'),
    (0, '^DVB-[SCT]2? '),
    (0, '^\\.[0-9.]*$'),
    (0, '\\.hds-index-(?:(?:cerere|date)-)?([a-z0-9_]{8})(?:\\.(?:rezultat|scriere))?\\Z'),
    (0, '^[0-9a-fA-F]{1,8}(:[0-9a-fA-F]{1,8}){3}$'),
    (0, '^[0-9a-fA-F]{1,8}(:[0-9a-fA-F]{1,8}){2}$'),
    (0, '^\\{"(k|tp)":"([^"\\\\]{1,400})"[,}]'),
    (0, '^[A-Za-z0-9/.+-]{1,12}$'),
    (0, '"vf":\\{([^{}]*)\\}'),
    (0, '(?:0|[1-9a-f][0-9a-f]{0,7})(?::(?:0|[1-9a-f][0-9a-f]{0,7})){3}\\Z'),
    (0, '(?:0|[1-9][0-9]{0,15}):(?:0|[1-9][0-9]{0,15})(?::(?:0|[1-9a-f][0-9a-f]{0,7})){8}:([^:]+)\\Z'),
    (0, '\\[(\\d{9,10}),"[lcvpjmo]"'),
    (0, '\\{\\\\[^{}]*\\}'),
    (0, '<(/?)([a-zA-Z][a-zA-Z0-9]*)(?:\\s[^<>]*)?>|<\\d{1,2}:\\d{2}(?::\\d{2})?\\.\\d{1,3}>'),
    (0, '(\\d{1,3}):(\\d{1,2}):(\\d{1,2})[,.:](\\d{1,3})\\s*-+>\\s*(\\d{1,3}):(\\d{1,2}):(\\d{1,2})[,.:](\\d{1,3})'),
    (0, '^(?:(\\d{1,3}):)?(\\d{1,2}):(\\d{1,2})\\.(\\d{1,3})\\s+-->\\s+(?:(\\d{1,3}):)?(\\d{1,2}):(\\d{1,2})\\.(\\d{1,3})(.*)$'),
    (0, '^\\{(\\d+)\\}\\{(\\d*)\\}(.*)$'),
    (0, '^\\[(\\d+)\\]\\[(\\d*)\\](.*)$'),
    (0, '^(\\d{1,2}):(\\d{1,2}):(\\d{1,2})(?:,\\d+)?[:=](.*)$'),
    (0, '^(\\d{1,2}):(\\d{2}):(\\d{2})\\.(\\d{1,3}),(\\d{1,2}):(\\d{2}):(\\d{2})\\.(\\d{1,3})\\s*$'),
    (0, '^\\[(\\d{1,2}):(\\d{2}):(\\d{2})\\]\\s*$'),
    (0, '^(.*\\S) \\(([^()/]{1,40})\\)$'),
    (0, '^[a-z0-9][a-z0-9-]{0,31}$'),
    (0, '^#[0-9a-fA-F]{6}$'),
    (0, '^Plugins(\\.[A-Za-z_][A-Za-z0-9_]*)+:[A-Za-z_][A-Za-z0-9_]*$'),
    (0, '^Screens\\.[A-Za-z_][A-Za-z0-9_]*:[A-Za-z_][A-Za-z0-9_]*$'),
    (0, '^(Extensions|SystemPlugins)/[A-Za-z0-9_]+$'),
    (0, '^enigma2-plugin-[a-z0-9][a-z0-9.+-]*$'),
    (0, '^[A-Za-z0-9_.-]+\\.(png|jpg)$'),
    (0, '[A-Za-z0-9][A-Za-z0-9_.-]{0,14}'),
    (0, '[A-Za-z0-9][A-Za-z0-9_.+-]*'),
    (0, '^\\s*(\\w+)\\s*=\\s*(.*)\\s*$'),
    (0, '[a-z]{2,3}'),
    (0, '\\d% [^\\W\\d_]{2}'),
    (0, '%(?:\\([^)]*\\))?[#0\\- +]*(?:\\*|\\d+)?(?:\\.(?:\\*|\\d+))?[hlL]?[diouxXeEfFgGcrsa%]'),
    (16, '([^/:]+):(.*)'),
    (16, '//([^/#?]*)(.*)'),
    (0, '1:0:(?:[0-9a-fA-F]{1,8}:){8}\\Z'),
    (0, '[\\x00-\\x1f\\x7f-\\x9f\\ud800-\\udfff]'),
    (0, "has no attribute '(has_key|iteritems|itervalues|iterkeys|letters|lowercase|uppercase|maxint|getcwdu|izip|imap|ifilter|izip_longest|im_func|im_self|func_name|func_code|next)'"),
    (0, b'^[ \\t\\f]*#.*?coding[:=][ \\t]*([-\\w.]+)'),
    (0, '^(\\S+?\\.(?:so(?:\\.[0-9.]+)?|pyd)): '),
    (8, b'(?<![\\w.\'\\"])(?:apply|basestring|buffer|cmp|coerce|execfile|file|intern|long|raw_input|reduce|reload|unichr|unicode|xrange)\\b(?=[ \\t]*(?:[(),:\\]}]|\\r?$))'),
    (0, b'(?:[\\"\'/\\\\]|\\bpython[\\d.]*(?:[ \\t]+-\\w+)*[ \\t]+)([A-Za-z_]\\w*)\\.py(?![\\w.])'),
    (2, b'(?<![a-z])python[\\d.]*(?![\\w./])|sys\\.executable|popen|subprocess|os\\.system|spawn|\\bexec[lv]|econsoleappcontainer|\\.execute\\('),
    (8, b'^[ \\t]*(?:from[ \\t]+\\.?([A-Za-z_]\\w*)(?:\\.\\w+)*[ \\t]+import\\b|from[ \\t]+\\.[ \\t]+import[ \\t]+(\\([^)]*\\)|[^\\n#;]+)|import[ \\t]+([^\\n#;]+))'),
    (0, b'[A-Za-z_]\\w*'),
    (8, b'^[^\\n]*import(?:[^\\n(]|\\([^)]*\\))*'),
    (8, b'^[ \\t]*from[ \\t]+\\.(?:[ \\t]|[A-Za-z_])'),
    (8, b'^([ \\t]*)from[ \\t]+\\.[ \\t]+import[ \\t]+'),
    (8, b'^([ \\t]*)from[ \\t]+\\.(?=[A-Za-z_])'),
    (8, '^(\\s*from\\s+)\\.__init__(\\s+import\\b)'),
    (0, '\\bcollections\\.(Mapping|MutableMapping|Sequence|MutableSequence|Set|MutableSet|Iterable|Iterator|Callable|Hashable|Sized|Container|KeysView|ItemsView|ValuesView|MappingView|Generator|Awaitable|Coroutine)\\b'),
    (8, '^([ \\t]*)from[ \\t]+collections[ \\t]+import[ \\t]+([\\w \\t,]+)$'),
    (0, '\\bbase64\\.(encodestring|decodestring)\\b'),
    (0, '\\.isAlive\\(\\)'),
    (0, '\\btime\\.clock\\(\\)'),
    (8, '^([ \\t]*from[ \\t]+base64[ \\t]+import[ \\t]+)([\\w \\t,]+)$'),
    (0, '\\bstring\\.maketrans\\('),
    (8, '^([ \\t]*)from[ \\t]+string[ \\t]+import[ \\t]+([\\w \\t,]+)$'),
    (8, b'^[ \\t]*print(?:[ \\t]+[^\\s(=.]|[ \\t]*$)|except[ \\t]+[^:\\n#]+,[ \\t]*\\w+[ \\t]*:|`|<>|(?<![\\w.:\\"\'%-])0[0-7]{2,}(?![\\w.:])|\\b[uU][rR][\'\\"]|^[ \\t]*exec[ \\t]+[^\\s(=]|^[ \\t]*raise[ \\t]+[\\w.]+[ \\t]*,|^(?: +\\t|\\t+ )'),
    (0, b'(?P<ur>\\b[uU][rR])?(?P<format>\\b(?:[fF][rR]?|[rR][fF]))?(?:\\"\\"\\"(?:\\\\[\\s\\S]|(?!\\"\\"\\")[^\\\\])*(?:\\"\\"\\"|\\Z)|\'\'\'(?:\\\\[\\s\\S]|(?!\'\'\')[^\\\\])*(?:\'\'\'|\\Z)|"(?:\\\\[\\s\\S]|[^"\\\\\\r\\n])*"|\\\'(?:\\\\[\\s\\S]|[^\\\'\\\\\\r\\n])*\\\')|\\#[^\\r\\n]*'),
    (0, '%(?:\\(([^)]*)\\))?[#0\\- +]*(?:\\*|\\d+)?(?:\\.(?:\\*|\\d+))?[hlL]?([diouxXeEfFgGcrsa%])'),
    (0, '^(.*?/Plugins/[^/]+/[^/]+)(?:/|$)'),
    (0, '^(.*?/Plugins/[^/]+/[^/]+)/plugin(?:\\.py|\\.pyc|\\.pyo|\\.so|\\.cpython-[^/]+\\.so|\\.abi3\\.so)$'),
    (0, '^(?:python(?:2(?:\\.[0-9]+)?)?(?:-[a-z0-9+.\\-]+)?|libpython2(?:\\.[0-9]+)?(?:-[0-9.]+)?)\\Z'),
    (0, '(?:^|/)usr/lib/python2(?:\\.[0-9]+)?/'),
    (0, b'libpython3\\.([0-9]{1,3})[a-z]*\\.so'),
    (0, '^[a-z]+cams$'),
    (0, '^[a-z0-9][a-z0-9_.\\-]{0,31}\\Z'),
    (0, '^https?://[A-Za-z0-9](?:[A-Za-z0-9.\\-]{0,252})(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~%/+\\-]*)?\\Z'),
    (0, '\\x1b\\[[0-9;?]*[ -/]*[@-~]|\\x1b[@-_]'),
    (0, '[\\x00-\\x09\\x0b-\\x1f\\x7f]'),
    (0, '(?:-po-|-locale-|-meta-(?:.*-)?languages?-)([a-z]{2,3})(?:[-_]([a-z0-9]{2,8}))?$'),
    (0, '(?:^|\\n)[ \\t]*Source archive:[ \\t]*([A-Za-z0-9][A-Za-z0-9._+~\\-]{0,200}?\\.(?:tar\\.gz|tar\\.xz|tar\\.bz2|tar\\.zst|tgz|zip))(?=[\\s,;]|\\Z)'),
    (2, '^auto-installed:\\s*yes\\s*$'),
    (10, '^auto-installed:\\s*yes\\s*$'),
    (0, '^Downloading (\\S+?)\\.?$'),
    (0, '^Installing (\\S+) \\(([^)]*)\\)'),
    (0, '^Upgrading (\\S+) (?:on \\S+ )?from (\\S+) to (\\S+?)\\.{0,3}$'),
    (0, '^Removing (?:package )?(\\S+)'),
    (0, '^Configuring (\\S+?)\\.?$'),
    (0, '^Package (\\S+) \\(([^)]*)\\) installed in \\S+ is up to date'),
    (0, '^\\*\\s*print_dependents_warning:\\s+(\\S+)$'),
    (0, "^(?:Updated source |Updated list of available packages in \\S+/)\\'?([A-Za-z0-9_.\\-]+?)\\'?\\.?$"),
    (0, 'failed to download (\\S+?),? wget returned 8\\b'),
    (0, 'wget returned [45]\\b|network is unreachable|bad address|could not resolve|timed out|connection refused'),
    (0, 'updated source |updated list of available packages in '),
    (0, '(?:package ["\\x27]([a-z0-9+.-]+)["\\x27] postinst script|opkg_configure: ([a-z0-9+.-]+)\\.postinst) returned(?: status)? [1-9][0-9]*\\b'),
    (0, '(?:^|\\s)configuring ([a-z0-9+.-]+?)\\.?\\s*$'),
    (2, "refusing to load file '[^']*' as it matches the installed version of (\\S+) \\(([^)]*)\\)"),
    (2, 'nothing provides (.+?) needed by \\S+'),
    (2, 'package (\\S+) does not have a compatible architecture'),
    (10, '\\b(no candidates to install|unknown package|cannot find package)[ \\t:]+(.+?)(?: \\(null\\))?[!.]?[ \\t\\r]*$'),
    (2, '\\bpkg_extract(?:_[a-z_]+)?:\\s*(.*)'),
    (0, '^[a-z0-9][a-z0-9_\\-]{0,63}\\Z'),
    (0, '^/feed/externe/feed\\-070(-proba)?/([a-z0-9][a-z0-9_\\-]{0,63})/?\\Z'),
    (0, '^/apps/hdsatelit\\-enigma2/feed\\-070(-proba)?/([a-z0-9][a-z0-9_\\-]{0,63})/?\\Z'),
    (0, 'https?://[^\\s,\\\'"]+'),
    (0, '^(?:/apps/hdsatelit\\-enigma2/feed|/apps/hdsatelit\\-enigma2/feed\\-proba)/[a-z0-9][a-z0-9_\\-]{0,63}/?\\Z'),
    (0, b'\\Ahdsatelit[ \\t]+([0-9]{1,3}(?:\\.[0-9]{1,3}){1,3})(?=[ \\t\\r\\n]|\\Z)'),
    (0, '^(?:/etc/hds-stick/radacina|/[^\\t]*?/hds\\-aplicatii)(?=/|$)'),
    (0, '^enigma2-hdsatelit-po-[a-z]{2,3}$'),
    (0, '^[A-Za-z0-9-]{8,64}$'),
    (0, 'https://app\\.dejacast\\.com/player/[A-Za-z0-9]+/live-[a-z0-9]+\\.js\\?playbackURL=[^\\s"\'<>]+'),
    (0, 'data-playurl["\']\\s*,\\s*["\'](https://[a-z0-9.-]+\\.dejacast\\.com/live/[^\\s"\'<>]+)["\']'),
    (0, 'https://ivm\\.antenaplay\\.ro/live/[a-z0-9]+/playlist\\.m3u8\\?[^\\s"\'<>\\\\]+'),
    (0, b'(?im)^#SERVICE:? \\d+:(?:[^:\\n]*:){9}https?%3a'),
    (0, b'(?m)^#SERVICE:? (\\S+)'),
    (0, '^(?:hds-traducator|hds-traducere-model-[a-z]{2}-[a-z]{2}|hds-vorbire|hds-paul)\\Z'),
    (0, '^[a-z]{2,3}(?:_[A-Za-z0-9-]{1,12})?\\Z'),
    (0, '^(?:enigma2-hdsatelit-po-|hdsatelit-ajutor-)[a-z]{2,3}(?:-[a-z0-9]{2,8})?\\Z'),
    (2, '^hdsatelit-.*completari.*\\.zip\\Z'),
    (2, '^hdsatelit-.*completari'),
    (0, '^[A-Za-z0-9+._~-]+\\Z'),
    (0, '^[a-z0-9][a-z0-9+.-]*$'),
    (0, '^usb:v[0-9A-F]{4}p[0-9A-F]{4}[0-9A-Za-z*]{0,80}\\Z'),
    (0, 'import of ([A-Za-z_][A-Za-z0-9_.]*) halted; None in sys\\.modules'),
    (0, '^[A-Za-z_][A-Za-z0-9_.]{0,200}\\Z'),
    (0, '^(?:lib|ld-)[A-Za-z0-9_+.\\-]{0,200}\\.so(?:\\.[0-9]{1,9}){0,6}\\Z'),
    (0, '((?:lib|ld-)[A-Za-z0-9_+.\\-]{0,200}\\.so(?:\\.[0-9]{1,9}){0,6}): cannot open shared object file'),
    (0, '^(etc|usr/keys|var/keys)/[A-Za-z0-9._+-][A-Za-z0-9._+/-]{0,200}$'),
    (0, 'cams?d?[0-9]*$'),
    (0, '^(?:enigma2-(?:plugin-)?)?[a-z]+cams?-'),
    (0, '^[a-z0-9][a-z0-9+.-]{1,120}$'),
    (0, '^etc/(init\\.d/[A-Za-z][A-Za-z0-9_-]{0,31}|rc[0-6S]\\.d/[SK][0-9]{2}[A-Za-z][A-Za-z0-9_-]{0,31})$'),
    (0, '^(\\.\\./init\\.d/|/etc/init\\.d/)?[A-Za-z][A-Za-z0-9._+-]{0,95}$'),
    (0, '^/?etc/init\\.d/([A-Za-z][A-Za-z0-9_-]{0,31})\\.([A-Za-z0-9][A-Za-z0-9._+-]{0,63})$'),
    (0, '^(?:kernel-image|kernel-vmlinux|kernel-devicetree|kernel-dtb|kernel-[0-9]|kernel$|u-?boot|kexec-|ofgwrite|uimage|linux-(?!firmware))|bootloader|bootlogo|bootargs|-loader|fastboot|initrd|initramfs|multiboot|startup|partition|recovery|flash|devicetree|-dtb$'),
    (0, '^(Upgrading|Downgrading|Removing|Installing)\\s+(\\S+)'),
    (0, '/feed/(?:public/[0-9]+\\.[0-9]+\\.[0-9]+|externe/feed-070)(?:/[a-zA-Z0-9][a-zA-Z0-9._+~-]*){1,2}/?'),
    (0, '^[0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}\\Z'),
    (0, '^[0-9]{1,3}(?:\\.[0-9]{1,3}){2,3}\\Z'),
    (0, '^https://stb\\.hdsatelit\\.com/feed/(proba|public)/([0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3})/([a-z0-9][a-z0-9_\\-]{0,63})/?\\Z'),
    (0, '^[0-9a-f]{64}\\Z'),
    (0, '^[A-Za-z0-9][A-Za-z0-9+._~\\-]{0,200}\\.ipk\\Z'),
    (0, '^(kernel-module-|dinobot-|.*-dvb-modules|firmware-|v4l-dvb-)'),
    (0, '^(kernel$|kernel-|linux-|uimage)'),
    (0, '^(libc6|libc-|glibc|ld-linux|libgcc|libstdc\\+\\+|busybox|opkg|update-alternatives|python3-core|python3$|libpython3|openssl|libssl|libcrypto|base-files|base-passwd|sysvinit|initscripts|eudev|udev|netbase|libz1|zlib)'),
    (0, '^/etc/rc[0-6S]\\.d/'),
    (0, '^(u-?boot|.*bootlogo|.*-bootargs|.*-loader|.*-fastboot|.*-partitions|.*-dtb|.*devicetree|.*-recovery|.*-initrd)'),
    (0, 'mmcblk|/dev/mtd|/dev/block/|by-partlabel|by-name|flash_erase|nandwrite|flashcp|ofgwrite|flash-kernel|/boot/'),
    (0, '/Plugins/[^/]+/([^/]+)/'),
    (0, 'allow downgrade of (\\S+) to (\\S+)'),
    (0, '^[a-z0-9][a-z0-9_-]{0,31}\\Z'),
    (0, '^[A-Za-z0-9][A-Za-z0-9._-]{0,120}\\.zip\\Z'),
    (0, '^/descarcari/[a-z0-9][a-z0-9._-]{0,63}/[A-Za-z0-9][A-Za-z0-9._-]{0,120}\\.zip\\Z'),
    (0, '^([0-9]{4})-([0-9]{2})-([0-9]{2})\\Z'),
    (0, '^([0-9]{2})\\.([0-9]{2})\\.([0-9]{4})\\Z'),
    (0, '^/dev/mmcblk0p([0-9]{1,3})\\Z'),
    (0, '^linuxrootfs([1-9])\\Z'),
    (0, '^[A-Za-z0-9_]{1,32}\\Z'),
    (0, '^https?://[A-Za-z0-9.-]+(?::[0-9]{1,5})?/[^\\s?#]*\\.zip(?:\\?[^\\s#]*)?\\Z'),
    (0, '^/linuxrootfs([1-9][0-9]?)\\Z'),
    (0, '^linuxrootfs([1-9][0-9]?)\\Z'),
    (0, b'\\[hds\\] programul s-a intors, cod: (-?[0-9]{1,3})(?![0-9])'),
    (0, b'"ora": [0-9.]+'),
    (0, '^#?([0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})$'),
    (0, b'<!-- hds-paleta: ([a-z0-9-]{1,40}) ([0-9a-f]{8}) -->'),
    (0, b'<screen name="(SecondInfoBar|HdsSecondInfoBarFereastra|HdsSecondInfoBarTotEcranul|SecondInfoBarECM|SecondInfoBarSimple)" position="72,40" size="1776,(624|1000)"'),
    (0, '^((?P<scheme>[^:/?#]+):)?((?P<_netloc_sep>//)(?P<authority>[^/?#]*))?(?P<path>[^?#]*)(\\?(?P<query>[^#]*))?(#(?P<fragment>.*))?$'),
    (0, '^[a-zA-Z0-9+-.]*$'),
    (0, '^(?:(?P<userinfo>[^@/?#]*)@)?(?P<host>(?:\\[(?P<ipv6_host>[^[\\]/?#]*)\\])|(?P<plain_host>[^:/?#[\\]]*)|(?P<bad_host>.*?))?(?::(?P<port>.*))?$'),
    (0, b'(:?^|[\\s,])gzip(:?$|[\\s,])'),
    (0, '^\\d{1,4}:\\d{1,5}(:[0-9A-Fa-f]{1,8}){8}:'),
    (0, '[\x00-\x1f\x7f-\x9f\ud800-\udfff]'),
    (0, '[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff]'),
    (0, '[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ufffe\uffff]'),
    (0, '[\ud800-\udfff]'),
    (0, '[\t\r\n ]+'),
    (0, '^[A-Za-z0-9_]{1,120}$'),
    (0, '^[A-Za-z0-9_.\\-]{1,40}$'),
    (0, '^([a-zA-Z][a-zA-Z0-9+.-]*)://'),
    (2, '^\\s*bytes\\s*=\\s*(\\d{0,18})\\s*-\\s*(\\d{0,18})\\s*$'),
    (0, '<color\\s+name="([A-Za-z0-9_]+)"\\s+value="#([0-9A-Fa-f]{6,8})"\\s*/>'),
    (18, '(<style[^>]*>)(.*?)(</style>)'),
    (0, '(--[A-Za-z0-9_-]+\\s*:\\s*)?(#[0-9a-fA-F]{6})\\b'),
    (0, '(^|[;{\\s])(color\\s*:\\s*)(#[0-9a-fA-F]{6})\\b'),
    (2, '<html\\b([^>]*)>'),
    (2, '<body\\b[^>]*>'),
    (18, '<title>(.*?)</title>'),
    (0, '(timeshift\\.[A-Za-z0-9]{6})((?:\\.(?:ap|sc|cuts|meta|eit|del))*)$'),
    (0, '(\\d+):(\\d+):([0-9A-Fa-f]+):([0-9A-Fa-f]+):([0-9A-Fa-f]+):([0-9A-Fa-f]+):([0-9A-Fa-f]+):'),
    (0, '^\\s*-{3,}'),
    (0, '\\s{2,}'),
    (0, '\\A/dev/(sd[a-z]+|mmcblk[0-9]+|nvme[0-9]+n[0-9]+|hd[a-z]+|vd[a-z]+)p?[0-9]*\\Z'),
    (0, '\\Acaptura-[0-9]{4}-[0-9]{2}-[0-9]{2}-[0-9]{6}(?:-[0-9]{1,3})?\\.(?:jpg|png)\\Z'),
    (0, b'\\x00\\x00\\x01[\\xbd\\xc0-\\xef\\xfd]'),
    (0, '^1:0:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,8}:[0-9A-Fa-f]{1,4}:[0-9A-Fa-f]{1,4}:0:?$'),
    (0, '^[0-9A-F]{1,8}:[0-9A-F]{1,8}:[0-9A-F]{1,8}:[0-9A-F]{1,8}$'),
    (0, '[\\s,;]+'),
    (0, '[0-9A-Fa-f]{12}\\Z'),
    (0, '^[A-Za-z0-9]([A-Za-z0-9\\-.]{0,251}[A-Za-z0-9])?$'),
    (0, '^[A-Za-z0-9_.\\-]{1,64}$'),
    (0, '^[0-9a-f]{8}$'),
    (0, '^[ve][0-9]{1,12}\\.[A-Za-z0-9]{1,5}$'),
    (0, '[\\x00-\\x1f\\x7f<>]'),
    (0, '127\\.0\\.0\\.1:8897/tv/([0-9a-f]{8})/([A-Za-z0-9_.\\-]{1,64})'),
    (0, '^[^0-9A-Za-z]*(?:([A-Za-z]{2,3})\\s*[|:\\-\\u2013\\u2014\\]\\)\\u258e\\u2503\\u2502#/]+|([A-Za-z]{4,6})\\s*[|\\u258e\\u2503\\u2502]+)\\s*\\S'),
    (0, '^\\s*[#=*~_\\-]{3,}'),
    (0, '(?i)(?:h{1,3}t{1,4}p{1,3}|t{2,4}p{1,3}|htpt|hptt)(?P<s>s{0,2})(?P<sep>[\\s:;,.\\uff1a/\\\\\\uff0f]*)'),
    (0, '[:;\\uff1a/\\\\\\uff0f]'),
    (0, '[/\\\\\\uff0f]'),
    (0, '(?i)^[a-z][a-z0-9+.-]{0,23}://'),
    (0, '(?:[0-9a-fA-F]{2}(?:[:.-][0-9a-fA-F]{2}){5}|[0-9a-fA-F]{4}(?:\\.[0-9a-fA-F]{4}){2}|[0-9a-fA-F]{12})'),
    (0, '(?u)^[^\\W_](?:[\\w-]{0,62}[^\\W_])?$'),
    (0, '^enigma2-plugin-(?:extensions|systemplugins|skins|picons|settings|drivers|display)-[a-z0-9][a-z0-9+.\\-]{0,100}\\Z'),
    (0, '^\\d{1,3}(?:\\.\\d{1,3}){3}$'),
    (0, '^\\[[0-9A-Fa-f:.]{2,45}\\]$'),
    (0, '(?iu)^(?:[^\\W\\d_]{2,63}|xn--[a-z0-9-]{1,59})$'),
    (0, '(?i)(?<![^\\s\\"\'<>(\\[{,;|=:])(?!(?-i:https?://)(?!(?:h{1,3}t{1,4}p{1,3}|t{2,4}p{1,3}|htpt|hptt)s{0,2}[:;\\uff1a/\\uff0f]))(?:h{1,3}t{1,4}p{1,3}|t{2,4}p{1,3}|htpt|hptt)s{0,2}[:;\\uff1a/\\uff0f][^\\s\\"\'<>]*'),
    (0, '^a(\\d{1,12})-(\\d{4})(\\d{2})(\\d{2})(\\d{2})(\\d{2})-(\\d{1,4})$'),
    (0, '^\\s*(\\d{4})-\\s?(\\d{1,2})-(\\d{1,2})[ T:\\-](\\d{1,2})[:\\-](\\d{1,2})'),
    (0, '^(4097|5001|5002)_0_1_[0-9A-F]+_[0-9A-F]+_[0-9A-F]+_FFFE[0-9A-F]{4}_0_0_0[.]png$'),
    (2, 'https?://\\S+'),
    (10, '^[ \\t]*(https?|rtsp|rtmp|mms|udp)://\\S'),
    (0, '^(/usr/lib/enigma2/python/Plugins/(?:Extensions|SystemPlugins)/Hds[^/]+)(?:/|$)'),
    (0, '^/usr/lib/enigma2/python/Plugins/(Extensions|SystemPlugins)/Hds[^/]+/plugin\\.py[co]?$'),
    (0, '\\[jurnal\\] pornit: .*\\bup=([0-9.]+)s'),
    (0, '\\[configurare\\] ([A-Z]) \\"([^\\"]*)\\"'),
    (0, '\\[acordare\\] ([A-Z]) \\S+ \\S+ ([0-9]+) ([HVLR]) '),
    (0, '\\bnivel ([0-9]+)%'),
    (0, 'scope global'),
    (0, 'inet [0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}/'),
    (0, '[0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}'),
    (0, '/[0-9]{1,2}'),
    (0, '[0-9]{1,2}'),
    (0, ' brd [0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}\\.[0-9]{1,3}'),
    (0, 'UP'),
    (0, '[0-9a-fA-F]{2}\\:[0-9a-fA-F]{2}\\:[0-9a-fA-F]{2}\\:[0-9a-fA-F]{2}\\:[0-9a-fA-F]{2}\\:[0-9a-fA-F]{2}'),
    (0, 'link/ether [0-9a-fA-F]{2}\\:[0-9a-fA-F]{2}\\:[0-9a-fA-F]{2}\\:[0-9a-fA-F]{2}\\:[0-9a-fA-F]{2}\\:[0-9a-fA-F]{2}'),
    (0, '\\[([^\\]]+)\\]'),
    (0, '^[0-9a-fA-F]{64}$'),
    (0, '^[A-Z]{2}$'),
    (0, '[a-z]{2}-[A-Z]{2}'),
    (0, '[A-Za-z_][A-Za-z0-9_.]{0,63}|0'),
    (0, '^[A-Za-z0-9][A-Za-z0-9.:\\-]{0,252}$'),
    (0, '^[a-z][a-z0-9-]{0,31}$'),
    (0, '^[a-z][a-z0-9_]{0,31}$'),
    (2, '\\bPlayerApp::processStart\\b'),
    (0, '\\x1b\\[[0-9;:]*[mK]'),
    (10, '(?:^|(?<=\\r))[^\\r\\n]*(?:\\bPlayerApp::processStart\\b|\\x1b\\[)[^\\r\\n]*'),
    (0, '"(?:[^"\\\\]|\\\\.)*"'),
    (2, '(\\bhttps?(?::|%3a)//(?!(?:127\\.0\\.0\\.1|localhost)(?::|%3a)8897/tv/)(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/(?:(?:live|movie|series|timeshifts?|catchup|hls)/)?(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)'),
    (2, '(\\bhttps?(?::|%3a)//(?!(?:127\\.0\\.0\\.1|localhost)(?::|%3a)8897/tv/)(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/hlsr/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)(/(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)'),
    (2, '(\\bhttps?%3a%2f%2f(?!(?:127\\.0\\.0\\.1|localhost)(?::|%3a)8897%2ftv%2f)(?:(?!%2f|[\\s\\"\'<>|\\\\]|%(?:3f|23|26)).)+%2f(?:(?:live|movie|series|timeshifts?|catchup|hls)%2f)?(?:(?!%2f|[\\s\\"\'<>|\\\\]|%(?:3f|23|26)).)+%2f)((?:(?!%2f|[\\s\\"\'<>|\\\\]|%(?:3f|23|26)).)+)'),
    (2, '(\\bhttps?%3a%2f%2f(?!(?:127\\.0\\.0\\.1|localhost)(?::|%3a)8897%2ftv%2f)(?:(?!%2f|[\\s\\"\'<>|\\\\]|%(?:3f|23|26)).)+%2fhlsr%2f)((?:(?!%2f|[\\s\\"\'<>|\\\\]|%(?:3f|23|26)).)+)(%2f(?:(?!%2f|[\\s\\"\'<>|\\\\]|%(?:3f|23|26)).)+%2f)((?:(?!%2f|[\\s\\"\'<>|\\\\]|%(?:3f|23|26)).)+)'),
    (2, '(\\bhttps?(?::|%253a)//(?!(?:127\\.0\\.0\\.1|localhost)(?::|%253a)8897/tv/)(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/(?:(?:live|movie|series|timeshifts?|catchup|hls)/)?(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)'),
    (2, '(\\bhttps?(?::|%253a)//(?!(?:127\\.0\\.0\\.1|localhost)(?::|%253a)8897/tv/)(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/hlsr/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)(/(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)'),
    (2, '(\\bhttps?%253a%252f%252f(?!(?:127\\.0\\.0\\.1|localhost)(?::|%253a)8897%252ftv%252f)(?:(?!%252f|[\\s\\"\'<>|\\\\]|%25(?:3f|23|26)).)+%252f(?:(?:live|movie|series|timeshifts?|catchup|hls)%252f)?(?:(?!%252f|[\\s\\"\'<>|\\\\]|%25(?:3f|23|26)).)+%252f)((?:(?!%252f|[\\s\\"\'<>|\\\\]|%25(?:3f|23|26)).)+)'),
    (2, '(\\bhttps?%253a%252f%252f(?!(?:127\\.0\\.0\\.1|localhost)(?::|%253a)8897%252ftv%252f)(?:(?!%252f|[\\s\\"\'<>|\\\\]|%25(?:3f|23|26)).)+%252fhlsr%252f)((?:(?!%252f|[\\s\\"\'<>|\\\\]|%25(?:3f|23|26)).)+)(%252f(?:(?!%252f|[\\s\\"\'<>|\\\\]|%25(?:3f|23|26)).)+%252f)((?:(?!%252f|[\\s\\"\'<>|\\\\]|%25(?:3f|23|26)).)+)'),
    (2, '(\\bhttps?(?::|%25253a)//(?!(?:127\\.0\\.0\\.1|localhost)(?::|%25253a)8897/tv/)(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/(?:(?:live|movie|series|timeshifts?|catchup|hls)/)?(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)'),
    (2, '(\\bhttps?(?::|%25253a)//(?!(?:127\\.0\\.0\\.1|localhost)(?::|%25253a)8897/tv/)(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/hlsr/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)(/(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)'),
    (2, '(\\bhttps?%25253a%25252f%25252f(?!(?:127\\.0\\.0\\.1|localhost)(?::|%25253a)8897%25252ftv%25252f)(?:(?!%25252f|[\\s\\"\'<>|\\\\]|%2525(?:3f|23|26)).)+%25252f(?:(?:live|movie|series|timeshifts?|catchup|hls)%25252f)?(?:(?!%25252f|[\\s\\"\'<>|\\\\]|%2525(?:3f|23|26)).)+%25252f)((?:(?!%25252f|[\\s\\"\'<>|\\\\]|%2525(?:3f|23|26)).)+)'),
    (2, '(\\bhttps?%25253a%25252f%25252f(?!(?:127\\.0\\.0\\.1|localhost)(?::|%25253a)8897%25252ftv%25252f)(?:(?!%25252f|[\\s\\"\'<>|\\\\]|%2525(?:3f|23|26)).)+%25252fhlsr%25252f)((?:(?!%25252f|[\\s\\"\'<>|\\\\]|%2525(?:3f|23|26)).)+)(%25252f(?:(?!%25252f|[\\s\\"\'<>|\\\\]|%2525(?:3f|23|26)).)+%25252f)((?:(?!%25252f|[\\s\\"\'<>|\\\\]|%2525(?:3f|23|26)).)+)'),
    (2, '(\\bhttps?(?::|%2525253a)//(?!(?:127\\.0\\.0\\.1|localhost)(?::|%2525253a)8897/tv/)(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/(?:(?:live|movie|series|timeshifts?|catchup|hls)/)?(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)'),
    (2, '(\\bhttps?(?::|%2525253a)//(?!(?:127\\.0\\.0\\.1|localhost)(?::|%2525253a)8897/tv/)(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/hlsr/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)(/(?:(?!/|[\\s?#\\"\'<>|\\\\]).)+/)((?:(?!/|[\\s?#\\"\'<>|\\\\]).)+)'),
    (2, '(\\bhttps?%2525253a%2525252f%2525252f(?!(?:127\\.0\\.0\\.1|localhost)(?::|%2525253a)8897%2525252ftv%2525252f)(?:(?!%2525252f|[\\s\\"\'<>|\\\\]|%252525(?:3f|23|26)).)+%2525252f(?:(?:live|movie|series|timeshifts?|catchup|hls)%2525252f)?(?:(?!%2525252f|[\\s\\"\'<>|\\\\]|%252525(?:3f|23|26)).)+%2525252f)((?:(?!%2525252f|[\\s\\"\'<>|\\\\]|%252525(?:3f|23|26)).)+)'),
    (2, '(\\bhttps?%2525253a%2525252f%2525252f(?!(?:127\\.0\\.0\\.1|localhost)(?::|%2525253a)8897%2525252ftv%2525252f)(?:(?!%2525252f|[\\s\\"\'<>|\\\\]|%252525(?:3f|23|26)).)+%2525252fhlsr%2525252f)((?:(?!%2525252f|[\\s\\"\'<>|\\\\]|%252525(?:3f|23|26)).)+)(%2525252f(?:(?!%2525252f|[\\s\\"\'<>|\\\\]|%252525(?:3f|23|26)).)+%2525252f)((?:(?!%2525252f|[\\s\\"\'<>|\\\\]|%252525(?:3f|23|26)).)+)'),
    (2, '([?&;])((?:(?!(?:=|%(?:25){0,3}3d)|[&#;])[^\\s\\"\'<>])+)((?:=|%(?:25){0,3}3d))((?:(?![&#;])[^\\s\\"\'<>])*)'),
    (2, '(%(?:3f|26|3b))((?:(?!(?:=|%(?:25){0,3}3d)|(?:[&#;]|%(?:26|23|3b)))[^\\s\\"\'<>])+)((?:=|%(?:25){0,3}3d))((?:(?!(?:[&#;]|%(?:26|23|3b)))[^\\s\\"\'<>])*)'),
    (2, '(%25(?:3f|26|3b))((?:(?!(?:=|%(?:25){0,3}3d)|(?:[&#;]|%25(?:26|23|3b)))[^\\s\\"\'<>])+)((?:=|%(?:25){0,3}3d))((?:(?!(?:[&#;]|%25(?:26|23|3b)))[^\\s\\"\'<>])*)'),
    (2, '(%2525(?:3f|26|3b))((?:(?!(?:=|%(?:25){0,3}3d)|(?:[&#;]|%2525(?:26|23|3b)))[^\\s\\"\'<>])+)((?:=|%(?:25){0,3}3d))((?:(?!(?:[&#;]|%2525(?:26|23|3b)))[^\\s\\"\'<>])*)'),
    (2, '(%252525(?:3f|26|3b))((?:(?!(?:=|%(?:25){0,3}3d)|(?:[&#;]|%252525(?:26|23|3b)))[^\\s\\"\'<>])+)((?:=|%(?:25){0,3}3d))((?:(?!(?:[&#;]|%252525(?:26|23|3b)))[^\\s\\"\'<>])*)'),
    (0, '(?i)^(?:password|passwd|passphrase|pass|pwd|pin[0-9]*|(?:[\\w.-]*[_.-])?(?:token|key|secret)|authorization|auth)$'),
    (0, "(?i)(?<![\\w.-])(username[ \\t]+')(?:[^'\\\\\\r\\n]|\\\\[^\\r\\n]?)*"),
    (0, '(?i)stalker|e-portals|portal\\.config|portals?\\.(?:txt|json)'),
    (0, b'(?i)\\*\\*(?::|-|%3a)\\*\\*(?::|-|%3a)\\*\\*'),
    (0, '(?i)hdsatelit-ssh/parola(?![\\w-])|\\.netrc\\b|(?:chap|pap)-secrets|(?:^|[/\\s\\"\'])(?:auth|userpass|credentials|login)(?:[._-][\\w.-]*)?\\.(?:txt|pass|conf|up)\\b|/auth-user-pass\\b'),
    (0, '^STARTUP(_[A-Z0-9_]{1,40})?$'),
    (0, 'kcore|kmsg|pagemap|trace_pipe|(?:^|/)mem$'),
    (0, '^(?:hds-[a-z0-9-]+\\.log|messages)(?:\\.[0-9]{1,2})?$'),
    (8, '^(?:Installing|Upgrading|Downgrading|Removing)\\s+([A-Za-z0-9][A-Za-z0-9+._-]*)'),
    (0, 'pkg_run_script: package "([^"]+)" (\\S+) script returned status (-?\\d+)'),
    (0, 'opkg_configure: (\\S+?)\\.postinst returned (-?\\d+)'),
    (8, '^\\s*(ERROR\\b.*)$'),
    (8, '^(?:Installing|Upgrading) (\\S+) '),
    (0, '(?i)(?<![\\w.-])(?:ofgwrite\\w*|nandwrite|flash_erase(?:all)?|flashcp|mtd_debug|flash_unlock|flash_lock|ubiformat|ubiupdatevol|ubirmvol|ubimkvol)(?![\\w.-])'),
    (0, '/dev/disk/by-[^\\s\'\\";&|]+'),
    (0, '(?i)(?:\\bof=\\s*[\'\\"]?|>\\s*[\'\\"]?)/dev/(?:mmcblk\\d+(?:p\\d+|boot\\d+|rpmb)?|mtd\\w*|ubi\\w*|root)(?![\\w.-])|(?<![\\w.-])(?:mkfs\\S*|mke2fs|mkswap|wipefs|blkdiscard|tune2fs|resize2fs|sgdisk|gdisk|cfdisk|fdisk|sfdisk|parted)(?![\\w.-])[^;&|\\n]*/dev/(?:mmcblk\\d+(?:p\\d+|boot\\d+|rpmb)?|mtd\\w*|ubi\\w*|root)(?![\\w.-])'),
    (0, '(?:^|(?<=[;&|\\n]))[ \\t]*(?:(?:do|then|else)[ \\t]+)?(?:[A-Za-z_]\\w*=[^\\s;&|<>]*[ \\t]+)*(?:(?:/usr)?/s?bin/)?tune2fs[ \\t]+-l[ \\t]+([\'\\"]?)/dev/(?:mmcblk\\d+(?:p\\d+|boot\\d+|rpmb)?|mtd\\w*|ubi\\w*|root)(?![\\w.-])\\1(?:[ \\t]*(?:2>(?:[ \\t]*/dev/null|&1)|[12]?>>?[ \\t]*(?:/dev/null(?![\\w./-])|(?![^\\s;&|<>\'\\"]*(?:\\.\\.|//|/\\./|dev/|boot(?![\\w.-])))[^\\s;&|<>\'\\"]+)))*[ \\t]*(?=$|[;&|\\n])'),
    (0, '(?i)(?<![\\w.-])(?:fdisk|sfdisk|parted|gdisk|sgdisk)(?![\\w.-])'),
    (0, '(?i)(?:^|\\s)(?:-l|--list|-d|--dump|-s|--show-size|-J|--json|-V|--verify|print)(?:\\s|$)'),
    (0, '(?:>\\s*[\'\\"]?/boot(?:/|\\s|$|[\'\\"]))|(?<![\\w.-])(?:cp|mv|rm|tee|install|ln|touch|truncate|rsync|tar|unzip|mkdir|rmdir|chmod|chown|sed\\s+-i\\S*)(?![\\w.-])[^;&|\\n]*\\s[\'\\"]?/boot(?:/|\\s|$|[\'\\"])'),
    (0, '(?i)(?:ofgwrite\\w*|nandwrite|flash_erase(?:all)?|flashcp|mtd_debug|flash_unlock|flash_lock|ubiformat|ubiupdatevol|ubirmvol|ubimkvol)\\Z'),
    (0, '[A-Za-z_][A-Za-z0-9_]*\\+?='),
    (0, 'system\\s*\\(|\\|'),
    (0, '^[0-9a-f]{16}\\Z'),
    (0, '^[A-Za-z0-9._\\-]{1,64}\\Z'),
    (0, '[\\x00-\\x1f\\x7f-\\x9f\\u00ad\\u200b-\\u200f\\u2028-\\u202e\\u2060-\\u206f\\ufeff\\ufff0-\\ufffb\\ud800-\\udfff]'),
    (2, 'temperature\\s*=\\s*(-?\\d+)'),
    (2, 'current\\s+volt\\s*=\\s*(\\d+)'),
    (2, 'freq\\s*=\\s*(\\d+)\\s*\\(khz\\)'),
    (0, 'Temp\\s+Control\\s+is\\s+([^\\r\\n]+)'),
    (2, 'down\\s+threshold:\\s*(\\d+)'),
    (2, 'up\\s+threshold:\\s*(\\d+)'),
    (2, 'reboot\\s+threshold:\\s*(\\d+)'),
    (2, 'control\\s+is\\s+(on|off)'),
    (0, '^\\s*echo\\s+(\\d+)\\s*>\\s*\\S*/scaling_max_freq\\s*$'),
    (2, '^https?://[^\\s/?#@]+(?:[/?#]\\S*)?$'),
    (2, 'audiodes|audio ?descr|deskription|\\bAD\\b|\\bqad\\b'),
    (0, '^[0-9a-z]{1,16}$'),
    (0, '^(\\d{8})-(\\d{6})-([A-Za-z0-9_.-]{0,32})(-\\d{1,3})?$'),
    (0, '^etc/epgimport/[^./][^/]{0,120}\\.(?:sources\\.xml|channels\\.xml(?:\\.gz|\\.xz)?)\\Z'),
    (0, '^(?:userbouquet|subbouquet)\\.[A-Za-z0-9_.+-]{1,200}\\.(?:tv|radio)$'),
    (0, '^\\$6\\$(?:rounds=[0-9]{1,9}\\$)?[A-Za-z0-9./]{1,16}\\$[A-Za-z0-9./]{86}$'),
    (0, '^[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}\\.conf\\Z'),
    (0, '^[A-Za-z0-9][A-Za-z0-9_.+-]{0,63}\\Z'),
    (0, '^https?://([A-Za-z0-9][A-Za-z0-9.-]{0,252})(?::[0-9]{1,5})?(?:/[A-Za-z0-9._~%/+-]*)?\\Z'),
    (0, '^[A-Za-z0-9._-]{1,15}\\n?\\Z'),
    (0, '^[A-Za-z][A-Za-z0-9_-]{0,31}$'),
    (2, 'cam$'),
    (0, '^etc/init\\.d/([A-Za-z][A-Za-z0-9_-]{0,31})\\.([A-Za-z0-9][A-Za-z0-9._+-]{0,63})$'),
    (0, '^etc/init\\.d/([A-Za-z][A-Za-z0-9_-]{0,31})$'),
    (0, '^etc/rc[0-6S]\\.d/[SK][0-9]{2}([A-Za-z][A-Za-z0-9_-]{0,31})$'),
    (0, '^[A-Za-z0-9][A-Za-z0-9.+_-]{0,99}$'),
    (0, 'usr/(?:bin|sbin|softcams|cams)/[A-Za-z0-9_.+-]{1,80}'),
    (2, 'cache'),
    (2, 'picon|logo'),
    (0, 'copia e de pe alta baza a imaginii \\((\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}),'),
    (0, 'FROM BOUQUET "([^"/]{1,250})"'),
    (0, '^userbouquet\\.[A-Za-z0-9_.\\-]{1,108}\\.(tv|radio)\\Z'),
    (0, '(\\d{19})-([0-9a-f]{64})\\.zip\\Z'),
    (0, 'hds-backup-setari-(\\d{8}_\\d{6})(?:-\\d+)?\\Z'),
    (0, '^userbouquet\\.[A-Za-z0-9_.@+-]{1,120}\\.(tv|radio)$'),
    (0, '^userbouquet\\.[^\\x00-\\x1f\\x7f-\\x9f/\\\\":%\\u2028\\u2029\\ud800-\\udfff]+\\.(tv|radio)\\Z'),
    (0, 'FROM BOUQUET "([^"]*)"'),
    (16, '^(?:bouquets\\.(?:tv|radio)|(?:userbouquet|subbouquet|alternatives)\\..+\\.(?:tv|radio)|lamedb5?|blacklist|whitelist)\\Z'),
    (0, b'FROM BOUQUET "([^"]*)"'),
    (0, '(?<![\\d.:/-])((?:19[2-9]\\d|20[0-4]\\d))(?![\\d:.]\\d|-\\d)'),
    (0, '\\b\\d{1,2}\\.\\d{1,2}\\.\\s?(?:19[2-9]\\d|20[0-4]\\d)\\b'),
    (0, '(?:^|[,(]\\s*|\\b(?:Spielfilm|Fernsehfilm|Film|Kinofilm|Kom\xf6die|Drama|Thriller)\\s+)([A-Z\xc4\xd6\xdc\xc2\xce\u0218\u021a\\u015e\\u0162][\\w./ \xc4\xd6\xdc\xe4\xf6\xfc\xe2\xee\u0103\u0219\u021b\\u015f\\u0163-]{1,40}?)[ ,]+((?:19[2-9]\\d|20[0-4]\\d))\\b'),
    (0, '\\(((?:19[2-9]\\d|20[0-4]\\d))\\)'),
    (0, '(?i)\\b(?:originaltitel|original\\s*title|titlu\\s*original|titre\\s*original|titolo\\s*originale|t\xedtulo\\s*original|eredeti\\s*c\xedm)\\s*[:=]\\s*([^\\n;|]{2,100})'),
    (0, '(?i)\\b(?:regie|regia|regizor|regizat\\s+de|directed\\s+by|director|r\xe9alisation|rendez\u0151|re\u017eie|re\u017cyseria)\\s*[:=]?\\s+([^\\n;|,(]{3,60})'),
    (0, '\\(([^()]{2,100})\\)'),
    (0, '(?i)^(?:film|spielfilm|kinofilm|cinema|premier[a\u0103]|premiere|filmul serii|filmul s[a\u0103]pt[a\u0103]m[a\xe2]nii)\\s*[:\\-]\\s*'),
    (0, '^[0-9a-fA-F]{32}$'),
    (0, '^eyJ[A-Za-z0-9_\\-]+\\.[A-Za-z0-9_\\-]+\\.[A-Za-z0-9_\\-]+$'),
    (0, '(?i)\\b(spielfilm|fernsehfilm|kinofilm|film|movie|filme|filmul|pel[i\xed]cula|tv-film)\\b'),
    (0, '[^\\W_]+'),
    (2, '^(https?):[/\\\\]*(?=[^/\\\\\\s])'),
    (0, '%[-_0^#]*[0-9]*[EO]?[SsTXcr+f]'),
    (0, '%([-_0^#]*)([0-9]*)([EO]?)(.)'),
    (0, '^[0-9A-Fa-f_]{1,100}$'),
    (0, '^http://127[.]0[.]0[.]1:8897/tv/([0-9a-f]{8})/([A-Za-z0-9_.-]{1,64})$'),
    (0, '\\[[^\\]\\n]{1,90}\\]'),
    (0, '^/(tv|proba)/([0-9a-f]{8})/([A-Za-z0-9_.\\-]{1,64})$'),
    (0, '^[ve]\\d{1,12}\\.[A-Za-z0-9]{1,5}$'),
    (0, '^/hls/([0-9a-f]{8})/([A-Za-z0-9_.\\-]{1,64})/([0-9a-f]{24})$'),
    (0, '^/media/([0-9a-f]{8})/([A-Za-z0-9_.\\-]{1,64})$'),
    (16, b'\\x47[\\x00-\\x7f].[\\x20-\\x3f][\\x07-\\xb7][\\x10-\\x1f\\x30-\\x3f\\x50-\\x5f\\x70-\\x7f\\x90-\\x9f\\xb0-\\xbf\\xd0-\\xdf\\xf0-\\xff].{4}[\\x7e\\x7f\\xfe\\xff].{177}\\x47'),
    (0, '[^\\x00-\\x20\\x7f]{1,256}\\Z'),
    (0, '[a-z][a-z0-9+.-]{0,31}\\Z'),
    (0, 'seg[0-9]{9}\\.ts\\Z'),
    (0, '^a\\d{1,12}-\\d{12}-\\d{1,4}$'),
    (2, '\\.(mkv|mp4|m4v|avi|mov|wmv|webm|mpg|mpeg|vob|iso|divx|xvid|3gp|ogv|flv|mp3|flac|ogg|m4a|wav|wma|aac)$'),
    (2, '/(movie|series)/'),
    (0, '^[a-z0-9][a-z0-9_\\-]{1,23}\\Z'),
    (16, '-----BEGIN [^-\\n]{1,60}-----.*?(?:-----END [^-\\n]{1,60}-----|\\Z)'),
    (18, '<(key|tls-auth|tls-crypt|tls-crypt-v2|secret|auth-user-pass|pkcs12)>.*?(?:</\\1>|\\Z)'),
    (0, '(?im)^([ \\t]*(?:PrivateKey|PresharedKey)[ \\t]*)=.*$'),
    (0, '(?i)(?<![A-Za-z0-9])ss://\\S+'),
    (0, '(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=(?![A-Za-z0-9+/=])'),
    (0, '^[A-Za-z0-9_.:+\\-=@,/ ]{1,200}\\Z'),
    (0, '^(?=.{1,253}\\Z)[A-Za-z0-9](?:[A-Za-z0-9\\-]{0,62}[A-Za-z0-9])?(?:\\.[A-Za-z0-9](?:[A-Za-z0-9\\-]{0,62}[A-Za-z0-9])?)*\\.?\\Z'),
    (0, '^[A-Za-z0-9_.\\- ]{1,120}\\Z'),
    (0, '^[\\x20-\\x7e]{0,256}\\Z'),
    (0, '^\\s*<([A-Za-z0-9\\-]{1,40})>\\s*\\Z'),
    (0, '^[A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]=\\Z'),
    (0, '(?ai)^(?:([a-z]{2}(?:-[a-z]{2})?\\d+)[-_.]nordvpn|nordvpn[-_.]([a-z]{2}(?:-[a-z]{2})?\\d+))(?![a-z0-9])'),
    (0, '(?i)^(tcp|udp)[0-9]*\\Z'),
    (0, '^([a-z]{2})\\d+\\Z'),
    (0, '^(?:[a-z]{3}|\\d+)\\Z'),
    (0, '^https://([A-Za-z0-9](?:[A-Za-z0-9.\\-]{0,251}[A-Za-z0-9])?)(?::(\\d{1,5}))?(/[A-Za-z0-9._~\\-/%=&+,;@!$]{0,200})?\\Z'),
    (0, '^[A-Za-z0-9][A-Za-z0-9._@+\\-=]{0,127}\\Z'),
    (0, '^[A-Za-z0-9][A-Za-z0-9._@\\-]{0,200}\\Z'),
    (0, '^pin-sha256:[A-Za-z0-9+/]{43}=\\Z'),
    (0, '^[a-z0-9]+(?:[-_][a-z0-9]+)*(?:,[a-z0-9]+(?:[-_][a-z0-9]+)*){0,15}\\Z'),
    (0, '-----BEGIN CERTIFICATE-----\\s+[A-Za-z0-9+/=\\s]{40,32768}?-----END CERTIFICATE-----'),
    (0, '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1\\.0//EN" "http://www\\.apple\\.com/DTDs/PropertyList-1\\.0\\.dtd">'),
    (0, '^(hdsvpn|ipsec|wg|tun|awg)\\d*\\Z'),
    (0, '(?i)https?%3a//([A-Za-z0-9.\\-]{1,253})'),
    (0, '--servercert[= ](pin-sha256:[A-Za-z0-9+/]{43}=)'),
    (0, '(?m)^\\s*local\\s+.*\\[(\\d{1,3}(?:\\.\\d{1,3}){3})\\]\\s*$'),
    (0, '(\\d{3}) (\\d+) ([\\d.]+) ([\\d.]+)'),
    (0, '^src(?:/gz)?\\s+(hdsatelit\\-extensii\\-[a-z0-9][a-z0-9_\\-]{0,63})\\s'),
    (0, '^(?:[a-z]*cam|emu|emulator)$'),
    (2, '^=+\\s*(.*?)\\s*ECM on CaID\\s*0x([0-9A-Fa-f]+),\\s*pid\\s*0x([0-9A-Fa-f]+)'),
    (10, '^\\s*reader\\s*:\\s*(.+?)\\s*$'),
    (0, '(\\d{1,3}\\.){3}\\d{1,3}|:\\d|/|@|\\w\\.[A-Za-z]{2,}'),
    (0, '^q[a-t][a-z]$'),
    (0, '\\b(?:ohne|without|sans|fara|no|non|senza|sin|bez)\\s+(?:audiodeskription|audio\\ description|audiodescription|audio\\-description|audiodescriere|descriere\\ audio|audiodescripcion|audiodescrizione|horfilm|hoerfilm|audio\\ desc)'),
    (32, '\\w+'),
    (0, '[/,;+&|]'),
    (2, '^http(?::|%3a)//(?:127\\.0\\.0\\.1|localhost|\\[::1\\])(?::|%3a)[0-9]+/t2/'),
    (0, '^[a-z]{2,3}$'),
    (0, '/media/([0-9a-f]{8})/([A-Za-z0-9_.\\-]{1,64})$'),
    (2, '(?:/abertis\\s+|abertis/pid|Abertis PID\\s+)(\\d{1,4})(?!\\d)'),
    (2, '^https?://(?:127\\.0\\.0\\.1|localhost|0\\.0\\.0\\.0)(?::(?:9999|8001))?/abertis/(?:aber(\\d{1,4})_)?pid(\\d{1,4})(?:plp\\d{1,3})?/?$'),
    (0, '[\\x00-\\x1f\\x7f-\\x85\\x88-\\x9f\\u2028\\u2029]'),
    (0, '^(|,.*|[^:,]*(,[A-Za-z]:[^,]*)+)$'),
    (0, '^[a-z0-9_]{1,32}\\Z'),
    (0, '^[A-Za-z0-9_.\\-]{1,100}\\Z'),
    (0, '^(?:Extensions|SystemPlugins)/[A-Za-z0-9_]{1,64}\\Z'),
    (0, '^127\\.0\\.0\\.1:[0-9]{1,5}/[A-Za-z0-9_\\-]{1,32}/\\Z'),
    (0, 'FROM BOUQUET "([^"/]{1,100})"'),
    (2, '^#SERVICE\\s+1:7:\\d+:.*FROM BOUQUET "'),
    (0, '<timer[\\s>/]'),
    (0, '^#SERVICE\\s+(?!1:64:)(?!1:7:)\\S'),
    (0, '/dev/sd[a-z]+[0-9]*\\Z'),
    (0, '\\b([A-Z0-9_]+)="([^"\\n]*)"'),
    (0, '/dev/(mmcblk[0-9]+)(?:p[0-9]+)?'),
    (0, '^(sd[a-z]+)[0-9]+$|^(mmcblk[0-9]+)p[0-9]+$'),
    (0, '^/dev/(sd[a-z]+|hd[a-z]+|mmcblk\\d+|nvme\\d+n\\d+)(?:p?\\d+)?$'),
    (2, '^rootfs[^/]*\\.(tar|tgz|tbz2|txz)'),
    (0, '^(?:/var/volatile)?/tmp/hds-[^/]+/?$'),
    (2, '^#SERVICE\\s+1:7:\\d+:.*FROM BOUQUET\\s+"([^"]+)"'),
    (0, '^subbouquet\\.hdsiptv_[A-Za-z0-9_.\\-]{1,200}\\.tv\\Z'),
    (0, '^(?:surse|(?:canale|filme|grupe-filme|grupe)-[0-9a-f]{8})\\.json\\Z'),
    (0, '^(?:canale|filme|grupe-filme|grupe)-([0-9a-f]{8})\\.json\\Z'),
    (2, '^#SERVICE '),
    (2, '^#SERVICE\\s+1:64:'),
    (2, '^#SERVICE\\s+1:7:'),
    (0, '^config\\.Nims\\.(\\d+)\\.(.+)$'),
    (0, 'https://stb\\.hdsatelit\\.com/feed/public/\\d+\\.\\d+\\.\\d+/[a-zA-Z0-9_.+-]+\\Z'),
    (0, '(https://stb\\.hdsatelit\\.com/feed/public/)(\\d+\\.\\d+\\.\\d+)(/[a-zA-Z0-9_.+-]+)\\Z'),
    (0, '\\d{1,3}\\.\\d{1,3}\\.\\d{1,3}\\Z'),
    (8, '^\\s*HTTP/[0-9.]+\\s+([0-9]{3})\\b'),
    (0, 'Band(\\d)\\((\\w+),(\\d+)Hz,(-?\\d+)\\.(-?\\d+)dB,(\\d+)\\.(\\d)Q\\)'),
    (8, '^Device ((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}) (.+)$'),
    (0, '\\x1b\\[[0-?]*[ -/]*[@-~]'),
    (0, '^[A-Za-z0-9_][A-Za-z0-9_.\\-]{0,59}$'),
    (0, '^[A-Za-z][A-Za-z0-9_]*(?:\\[(?:[0-9]{1,3}|\'[A-Za-z0-9_]{1,40}\'|\\"[A-Za-z0-9_]{1,40}\\")\\])*$'),
    (0, '^\\t(?:Lista de sateli\u021bi|Sursa): SatBase \\(satbase\\.hdsatelit\\.com\\).*?versiunea (\\d{4})\\.(\\d{2})\\.(\\d{2})\\.\\d{4}'),
    (0, '(AudLastPts|VidLastPts)\\s*:\\s*(-?\\d{1,12})\\b'),
    (2, '(?<![a-z0-9])py(?:thon)?-?3\\.([0-9]{1,2})(?![0-9])'),
    (0, 'enigma2-hdsatelit-po-[a-z]{2,3}'),
    (0, '[ \\t]+'),
    (0, '[0-9]+(?:\\.[0-9]+){1,4}(?:[-+~][a-zA-Z0-9._-]+)?\\Z'),
    (0, b'(?=[A-Za-z_])[^\\n]*?\\b(?:PLUGIN_VERSION|__version__)[ \\t]*='),
    (0, '-meta-.*languages?(?:-|$)'),
    (0, '[#|][A-Za-z-]+='),
    (0, ':(?!//|\\d+/)'),
    (2, 'pluto://([0-9a-f]{24})(?:[/?#]|$)'),
    (2, '(?:^|[/=?&._-])stvp-([a-z0-9]{1,64})(?:[./?&#_-]|$)'),
    (2, '4K|UHD|2160|3840|HDR|8K|DOLBY ?VISION|\\bDV\\b'),
    (0, 'width=\\(int\\)(\\d+)'),
    (0, 'height=\\(int\\)(\\d+)'),
    (0, 'framerate=\\(fraction\\)(\\d+)/(\\d+)'),
    (0, 'colorimetry=\\(string\\)([a-z0-9:-]+)'),
    (0, '(video/x-h265|video/x-h264|video/mpeg|video/x-av1|video/x-vp9)[^\\"\\n]*width=\\(int\\)\\d+[^\\"\\n]*'),
    (0, '[\x00-\x08\x0b\x0c\x0e-\x1f]'),
    (0, '#SERVICE 1:64:(?:[^:]*:){8}[^:]*:(.*)'),
    (0, '#SERVICE (\\d+:0:\\d+:(?:[0-9A-Fa-f]+:){7})([^:]+):(.*)'),
    (0, '[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\\Z'),
    (0, 'sd[a-z]+\\Z'),
    (0, '/usb[0-9]+/'),
]
AHEAD = """
lib/ld-linux-armhf.so.3
lib/libblkid.so.1.1.0
lib/libc.so.6
lib/libcap.so.2.78
lib/libgcc_s.so.1
lib/libm.so.6
lib/libmount.so.1.1.0
lib/libudev.so.1.6.4
usr/bin/enigma2
usr/lib/enigma2/gstreamer-1.0/libgsthdshevc.so
usr/lib/gstreamer-1.0/libgstadaptivedemux2.so
usr/lib/gstreamer-1.0/libgstadder.so
usr/lib/gstreamer-1.0/libgstalaw.so
usr/lib/gstreamer-1.0/libgstalpha.so
usr/lib/gstreamer-1.0/libgstalphacolor.so
usr/lib/gstreamer-1.0/libgstalsa.so
usr/lib/gstreamer-1.0/libgstamrnb.so
usr/lib/gstreamer-1.0/libgstamrwbdec.so
usr/lib/gstreamer-1.0/libgstapetag.so
usr/lib/gstreamer-1.0/libgstapp.so
usr/lib/gstreamer-1.0/libgstasf.so
usr/lib/gstreamer-1.0/libgstaudioconvert.so
usr/lib/gstreamer-1.0/libgstaudiofx.so
usr/lib/gstreamer-1.0/libgstaudiomixer.so
usr/lib/gstreamer-1.0/libgstaudioparsers.so
usr/lib/gstreamer-1.0/libgstaudiorate.so
usr/lib/gstreamer-1.0/libgstaudioresample.so
usr/lib/gstreamer-1.0/libgstaudiotestsrc.so
usr/lib/gstreamer-1.0/libgstauparse.so
usr/lib/gstreamer-1.0/libgstautodetect.so
usr/lib/gstreamer-1.0/libgstavi.so
usr/lib/gstreamer-1.0/libgstbasedebug.so
usr/lib/gstreamer-1.0/libgstcairo.so
usr/lib/gstreamer-1.0/libgstcdparanoia.so
usr/lib/gstreamer-1.0/libgstcompositor.so
usr/lib/gstreamer-1.0/libgstcoreelements.so
usr/lib/gstreamer-1.0/libgstcutter.so
usr/lib/gstreamer-1.0/libgstdash.so
usr/lib/gstreamer-1.0/libgstdebug.so
usr/lib/gstreamer-1.0/libgstdeinterlace.so
usr/lib/gstreamer-1.0/libgstdsd.so
usr/lib/gstreamer-1.0/libgstdtmf.so
usr/lib/gstreamer-1.0/libgstdvbaudiosink.so
usr/lib/gstreamer-1.0/libgstdvbvideosink.so
usr/lib/gstreamer-1.0/libgstdvdsub.so
usr/lib/gstreamer-1.0/libgsteffectv.so
usr/lib/gstreamer-1.0/libgstencoding.so
usr/lib/gstreamer-1.0/libgstequalizer.so
usr/lib/gstreamer-1.0/libgstflac.so
usr/lib/gstreamer-1.0/libgstflv.so
usr/lib/gstreamer-1.0/libgstflxdec.so
usr/lib/gstreamer-1.0/libgstgdkpixbuf.so
usr/lib/gstreamer-1.0/libgstgio.so
usr/lib/gstreamer-1.0/libgstgoom.so
usr/lib/gstreamer-1.0/libgstgoom2k1.so
usr/lib/gstreamer-1.0/libgsthdsdtsac3.so
usr/lib/gstreamer-1.0/libgsthdsmpegh.so
usr/lib/gstreamer-1.0/libgsthdswvdecrypt.so
usr/lib/gstreamer-1.0/libgsthls.so
usr/lib/gstreamer-1.0/libgsticydemux.so
usr/lib/gstreamer-1.0/libgstid3demux.so
usr/lib/gstreamer-1.0/libgstimagefreeze.so
usr/lib/gstreamer-1.0/libgstinterleave.so
usr/lib/gstreamer-1.0/libgstisomp4.so
usr/lib/gstreamer-1.0/libgstivorbisdec.so
usr/lib/gstreamer-1.0/libgstjpeg.so
usr/lib/gstreamer-1.0/libgstlame.so
usr/lib/gstreamer-1.0/libgstlevel.so
usr/lib/gstreamer-1.0/libgstlibav.so
usr/lib/gstreamer-1.0/libgstmatroska.so
usr/lib/gstreamer-1.0/libgstmonoscope.so
usr/lib/gstreamer-1.0/libgstmpeg4p2unpack.so
usr/lib/gstreamer-1.0/libgstmpegpsdemux.so
usr/lib/gstreamer-1.0/libgstmpegtsdemux.so
usr/lib/gstreamer-1.0/libgstmpg123.so
usr/lib/gstreamer-1.0/libgstmulaw.so
usr/lib/gstreamer-1.0/libgstmultifile.so
usr/lib/gstreamer-1.0/libgstmultipart.so
usr/lib/gstreamer-1.0/libgstnavigationtest.so
usr/lib/gstreamer-1.0/libgstogg.so
usr/lib/gstreamer-1.0/libgstopus.so
usr/lib/gstreamer-1.0/libgstopusparse.so
usr/lib/gstreamer-1.0/libgstossaudio.so
usr/lib/gstreamer-1.0/libgstoverlaycomposition.so
usr/lib/gstreamer-1.0/libgstpango.so
usr/lib/gstreamer-1.0/libgstpbtypes.so
usr/lib/gstreamer-1.0/libgstplayback.so
usr/lib/gstreamer-1.0/libgstpng.so
usr/lib/gstreamer-1.0/libgstpulseaudio.so
usr/lib/gstreamer-1.0/libgstrawparse.so
usr/lib/gstreamer-1.0/libgstreplaygain.so
usr/lib/gstreamer-1.0/libgstrtp.so
usr/lib/gstreamer-1.0/libgstrtpmanager.so
usr/lib/gstreamer-1.0/libgstrtsp.so
usr/lib/gstreamer-1.0/libgstshapewipe.so
usr/lib/gstreamer-1.0/libgstsmpte.so
usr/lib/gstreamer-1.0/libgstsoup.so
usr/lib/gstreamer-1.0/libgstspectrum.so
usr/lib/gstreamer-1.0/libgstspeex.so
usr/lib/gstreamer-1.0/libgstsubparse.so
usr/lib/gstreamer-1.0/libgsttaglib.so
usr/lib/gstreamer-1.0/libgsttcp.so
usr/lib/gstreamer-1.0/libgsttheora.so
usr/lib/gstreamer-1.0/libgsttypefindfunctions.so
usr/lib/gstreamer-1.0/libgstudp.so
usr/lib/gstreamer-1.0/libgstvideo4linux2.so
usr/lib/gstreamer-1.0/libgstvideobox.so
usr/lib/gstreamer-1.0/libgstvideoconvertscale.so
usr/lib/gstreamer-1.0/libgstvideocrop.so
usr/lib/gstreamer-1.0/libgstvideofilter.so
usr/lib/gstreamer-1.0/libgstvideomixer.so
usr/lib/gstreamer-1.0/libgstvideoparsersbad.so
usr/lib/gstreamer-1.0/libgstvideorate.so
usr/lib/gstreamer-1.0/libgstvideotestsrc.so
usr/lib/gstreamer-1.0/libgstvolume.so
usr/lib/gstreamer-1.0/libgstvorbis.so
usr/lib/gstreamer-1.0/libgstvpx.so
usr/lib/gstreamer-1.0/libgstwavenc.so
usr/lib/gstreamer-1.0/libgstwavpack.so
usr/lib/gstreamer-1.0/libgstwavparse.so
usr/lib/gstreamer-1.0/libgstxingmux.so
usr/lib/gstreamer-1.0/libgsty4m.so
usr/lib/hds/radacina.so
usr/lib/libFLAC.so.14.0.0
usr/lib/libNE10.so.10
usr/lib/libasound.so.2.0.0
usr/lib/libavformat.so.63.1.102
usr/lib/libavutil.so.61.1.102
usr/lib/libbluray.so.3.0.0
usr/lib/libbz2.so.1.0.8
usr/lib/libcairo-gobject.so.2.11704.0
usr/lib/libcairo.so.2.11704.0
usr/lib/libcdda_interface.so.0.10.2
usr/lib/libcdda_paranoia.so.0.10.2
usr/lib/libcrypto.so.4
usr/lib/libdav1d.so.7.0.0
usr/lib/libdbus-1.so.3.38.3
usr/lib/libdvbsi++.so.1.0.0
usr/lib/libexpat.so.1.13.0
usr/lib/libffi.so.8.5.0
usr/lib/libfontconfig.so.1.17.0
usr/lib/libfreetype.so.6.20.7
usr/lib/libfribidi.so.0.4.0
usr/lib/libgcrypt.so.20.8.9
usr/lib/libgdk_pixbuf-2.0.so.0.4400.8
usr/lib/libgif.so.7.2.0
usr/lib/libgio-2.0.so.0.9000.0
usr/lib/libglib-2.0.so.0.9000.0
usr/lib/libgmodule-2.0.so.0.9000.0
usr/lib/libgmp.so.10.5.0
usr/lib/libgnutls.so.30.42.0
usr/lib/libgobject-2.0.so.0.9000.0
usr/lib/libgpg-error.so.0.42.1
usr/lib/libgstadaptivedemux-1.0.so.0.2808.0
usr/lib/libgstallocators-1.0.so.0.2808.0
usr/lib/libgstapp-1.0.so.0.2808.0
usr/lib/libgstaudio-1.0.so.0.2808.0
usr/lib/libgstbase-1.0.so.0.2808.0
usr/lib/libgstcodecparsers-1.0.so.0.2808.0
usr/lib/libgstfft-1.0.so.0.2808.0
usr/lib/libgstisoff-1.0.so.0.2808.0
usr/lib/libgstmpegts-1.0.so.0.2808.0
usr/lib/libgstnet-1.0.so.0.2808.0
usr/lib/libgstpbutils-1.0.so.0.2808.0
usr/lib/libgstreamer-1.0.so.0.2808.0
usr/lib/libgstriff-1.0.so.0.2808.0
usr/lib/libgstrtp-1.0.so.0.2808.0
usr/lib/libgstrtsp-1.0.so.0.2808.0
usr/lib/libgstsdp-1.0.so.0.2808.0
usr/lib/libgsttag-1.0.so.0.2808.0
usr/lib/libgsturidownloader-1.0.so.0.2808.0
usr/lib/libgstvideo-1.0.so.0.2808.0
usr/lib/libgudev-1.0.so.0.3.0
usr/lib/libharfbuzz.so.0.61460.0
usr/lib/libhogweed.so.7.0
usr/lib/libidn2.so.0.4.0
usr/lib/libjpeg.so.62.3.0
usr/lib/liblzma.so.5.8.4
usr/lib/libmp3lame.so.0.0.0
usr/lib/libmpeghdec.so
usr/lib/libmpg123.so.0.49.4
usr/lib/libnettle.so.9.0
usr/lib/libnghttp2.so.14.29.5
usr/lib/libocdm.so.1
usr/lib/libogg.so.0.8.6
usr/lib/libopencore-amrnb.so.0.0.5
usr/lib/libopencore-amrwb.so.0.0.5
usr/lib/libopus.so.0.11.1
usr/lib/liborc-0.4.so.0.44.0
usr/lib/libpango-1.0.so.0.5800.2
usr/lib/libpangocairo-1.0.so.0.5800.2
usr/lib/libpangoft2-1.0.so.0.5800.2
usr/lib/libpcre2-8.so.0.16.1
usr/lib/libpixman-1.so.0.46.4
usr/lib/libpng16.so.16.59.0
usr/lib/libpsl.so.5.3.8
usr/lib/libpulse.so.0.24.3
usr/lib/libpython3.14.so.1.0
usr/lib/librtmp.so.1
usr/lib/libsharpyuv.so.0.1.2
usr/lib/libsigc-3.0.so.0.0.0
usr/lib/libsndfile.so.1.0.37
usr/lib/libsoup-3.0.so.0.8.0
usr/lib/libspeex.so.1.5.2
usr/lib/libsqlite3.so.3.54.1
usr/lib/libsrt.so.1.5.7
usr/lib/libssl.so.4
usr/lib/libstdc++.so.6.0.36
usr/lib/libswresample.so.7.1.102
usr/lib/libswscale.so.10.1.102
usr/lib/libtag.so.2.3.2
usr/lib/libtasn1.so.6.6.5
usr/lib/libtheoradec.so.2.1.1
usr/lib/libtheoraenc.so.2.2.1
usr/lib/libuavs3d.so
usr/lib/libunistring.so.5.2.2
usr/lib/libvorbis.so.0.4.9
usr/lib/libvorbisenc.so.2.0.12
usr/lib/libvorbisidec.so.1.0.3
usr/lib/libvpx.so.12.1.0
usr/lib/libwavpack.so.1.2.5
usr/lib/libwebp.so.7.2.0
usr/lib/libx264.so.165
usr/lib/libxml2.so.16.1.4
usr/lib/libz.so.1.3.2
usr/lib/libzstd.so.1.5.7
usr/lib/pulseaudio/libpulsecommon-17.0.so
usr/lib/python3.14/lib-dynload/_bz2.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/_ctypes.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/_elementtree.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/_lzma.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/_posixsubprocess.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/_struct.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/_zstd.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/binascii.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/fcntl.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/math.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/pyexpat.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/select.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/unicodedata.cpython-314-arm-linux-gnueabihf.so
usr/lib/python3.14/lib-dynload/zlib.cpython-314-arm-linux-gnueabihf.so
""".split()
