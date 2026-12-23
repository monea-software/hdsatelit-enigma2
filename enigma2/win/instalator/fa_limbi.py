# Genereaza limbi.iss (sectiunile [Languages] si [CustomMessages]) din texte.json (engleza + 19 limbi) si dosarul Languages al Inno Setup.
# Folosire: py -3.12 fa_limbi.py <dosarul Languages al Inno Setup> <limbi.iss de scris>
import json, os, sys
inno, out = sys.argv[1], sys.argv[2]
aici = os.path.dirname(os.path.abspath(__file__))
t = json.load(open(aici + "/texte.json", encoding="utf8"))
# (nume Inno, fisier .isl, cheia din texte.json, cod limba HD Satelit)
L = [("en", "Default.isl", "en", "en_EN"), ("ro", "Romanian.isl", "ro", "ro_RO"), ("de", "German.isl", "de", "de_DE"),
     ("fr", "French.isl", "fr", "fr_FR"), ("it", "Italian.isl", "it", "it_IT"), ("es", "Spanish.isl", "es", "es_ES"),
     ("pt", "Portuguese.isl", "pt", "pt_PT"), ("ptbr", "BrazilianPortuguese.isl", "pt", "pt_PT"), ("nl", "Dutch.isl", "nl", "nl_NL"),
     ("pl", "Polish.isl", "pl", "pl_PL"), ("cs", "Czech.isl", "cs", "cs_CZ"), ("sk", "Slovak.isl", "sk", "sk_SK"),
     ("hu", "Hungarian.isl", "hu", "hu_HU"), ("ru", "Russian.isl", "ru", "ru_RU"), ("uk", "Ukrainian.isl", "uk", "uk_UA"),
     ("tr", "Turkish.isl", "tr", "tr_TR"), ("bg", "Bulgarian.isl", "bg", "bg_BG"), ("el", "Greek.isl", "el", "el_GR"),
     ("hr", "Croatian.isl", "hr", "hr_HR"), ("sr", "SerbianLatin.isl", "sr", "sr_YU"), ("ar", "Arabic.isl", "ar", "ar_AE")]
L = [x for x in L if os.path.exists(os.path.join(inno, "Languages", x[1]) if x[1] != "Default.isl" else os.path.join(inno, x[1]))]
# WIN1112H: in romana „dă clic”, nu „clichează”: copie corectata (cp1250) a Romanian.isl langa script
def corecteaza_ro():
    src = os.path.join(inno, "Languages", "Romanian.isl")
    txt = open(src, encoding="cp1250").read()
    for a, b in [("clicheaz\u0103 pe ", "d\u0103 clic pe "), ("Clicheaz\u0103 pe ", "D\u0103 clic pe "), ("clicheaz\u0103 ", "d\u0103 clic pe "), ("Clicheaz\u0103 ", "D\u0103 clic pe "), ("clic\u0103rii pe", "clic pe"), ("clicarea pe", "clic pe")]:
        txt = txt.replace(a, b)
    open(os.path.join(aici, "Romanian-hds.isl"), "w", encoding="cp1250", newline="").write(txt)
corecteaza_ro()
s = ["; generat de fa_limbi.py din texte.json (nu se editeaza de mana)", "[Languages]"]
for n, f, _, _ in L:
    if n == "ro":
        s.append('Name: "ro"; MessagesFile: "Romanian-hds.isl"')
    else:
        s.append('Name: "%s"; MessagesFile: "compiler:%s"' % (n, f if f == "Default.isl" else "Languages\\" + f))
s += ["", "[CustomMessages]"]
for n, f, k, _ in L:
    for key, val in t[k].items():
        s.append("%s.%s=%s" % (n, key, val.replace("%", "%%") if False else val))
s += ["", "[Code]", "function CodLimbaProgram(Nume: String): String;", "begin", "  Result := 'en_EN';"]
for n, f, _, cod in L:
    s.append("  if Nume = '%s' then Result := '%s';" % (n, cod))
s += ["end;", ""]
# WIN1112H: lista limbilor programului pentru pagina unica (nume in limba lor)
NUME = {"en":"English","ro":"Rom\u00e2n\u0103","de":"Deutsch","fr":"Fran\u00e7ais","it":"Italiano","es":"Espa\u00f1ol","pt":"Portugu\u00eas","ptbr":"Portugu\u00eas (Brasil)","nl":"Nederlands","pl":"Polski","cs":"\u010ce\u0161tina","sk":"Sloven\u010dina","hu":"Magyar","ru":"\u0420\u0443\u0441\u0441\u043a\u0438\u0439","uk":"\u0423\u043a\u0440\u0430\u0457\u043d\u0441\u044c\u043a\u0430","tr":"T\u00fcrk\u00e7e","bg":"\u0411\u044a\u043b\u0433\u0430\u0440\u0441\u043a\u0438","el":"\u0395\u03bb\u03bb\u03b7\u03bd\u03b9\u03ba\u03ac","hr":"Hrvatski","sr":"Srpski","ar":"\u0627\u0644\u0639\u0631\u0628\u064a\u0629"}
s += ["procedure UmpleLimbi(C: TNewComboBox);", "begin"]
for n, f, _, _ in L:
    s.append("  C.Items.Add('%s');" % NUME[n])
s += ["end;", "", "function CodLimbaIdx(I: Integer): String;", "begin", "  Result := 'en_EN';"]
for i, (n, f, _, cod) in enumerate(L):
    s.append("  if I = %d then Result := '%s';" % (i, cod))
s += ["end;", "", "function IdxLimbaActiva(Nume: String): Integer;", "begin", "  Result := 0;"]
for i, (n, f, _, cod) in enumerate(L):
    s.append("  if Nume = '%s' then Result := %d;" % (n, i))
s += ["end;", ""]
open(out, "w", encoding="utf-8-sig").write("\n".join(s))
print(len(L), "limbi")
