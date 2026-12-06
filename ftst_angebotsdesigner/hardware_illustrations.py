"""Neutral artwork for further hardware whose primary function is unambiguous."""
import re

LABELS = {
    'alarmzentrale': 'Alarmzentrale', 'bedienteil-leser': 'Bedienteil mit Leser',
    'bedienteil-tastatur': 'Bedienteil mit Tastatur', 'bedienteil-display': 'Bedienteil mit Display',
    'kontakt-einbau': 'Einbaukontakt', 'rolltorkontakt': 'Rolltorkontakt',
    'kontakt-neutral': 'Magnetkontakt', 'sirene-steckdose': 'Steckdosensirene',
    'thermostat': 'Thermostat', 'paniktaster': 'Notruftaster', 'erschuetterungsmelder': 'Erschütterungsmelder',
    'kabelbinder': 'Kabelbinder', 'rufmodul': 'Ruftastenmodul', 'codetastatur-modul': 'Codetastaturmodul',
    'intercom-montagebox': 'Montagebox für Sprechstelle', 'management-2draht': '2-Draht-Managementeinheit',
    'led-strahler': 'LED-Strahler', 'zeit-terminal': 'Zeiterfassungsterminal',
    'zutrittsleser': 'Zutrittsleser', 'antenne': 'Antenne', 'hdmi-kabel': 'HDMI-Kabel',
    'patchkabel': 'Patchkabel', 'nym-leitung': 'Installationsleitung', 'hdmi-splitter': 'HDMI-Splitter',
    'gps-tracker': 'GPS-Tracker', 'usv': 'Unterbrechungsfreie Stromversorgung', 'tft-monitor': 'Monitor',
    'bnc-stecker': 'BNC-Stecker', 'dc-adapter': 'DC-Adapter', 'keystone-dose': 'Netzwerkdose',
    'kartenleser-gehaeuse': 'Kartenlesergehäuse', 'rack-fachboden': 'Rack-Fachboden',
    'klingeltrafo': 'Klingeltransformator', 'sd-karte': 'SD-Karte', 'rfid-karte': 'RFID-Karte',
    'sfp-modul': 'SFP-Modul', 'kamera-modul': 'Kameramodul für Sprechstelle',
    'blindmodul': 'Blindmodul', 'modulrahmen': 'Modulrahmen', 'teleskopmast': 'Teleskopmast',
    'verteilerschrank': 'Verteilerschrank', 'vorhang-nebelgenerator': 'Schutznebelgenerator',
}

TITLES = {
    'bedienteil-leser': r'bus-bedienteil mit leser ohne (?:tastatur|tastastur)',
    'bedienteil-tastatur': r'(?:bus-bedienteil mit codetastatur und leser ohne di|bus-bedienteil für aussen mit tastatur und leser|funk-bedienteil mit tastatur und leser ohne displ)',
    'bedienteil-display': r'(?:bus-bedienteil mit lcd-display, code-tastatur u\.|lcd-bedienteil funk, codetastatur m\. eingebautem)',
    'kontakt-einbau': r'magnetkontakt für einbau, [0-9]+m, schaltabstand [0-9]+mm',
    'rolltorkontakt': r'(?:rolltormagnetkontakt, [0-9]+cm anschlusskabel, vds|magnetdetektor für metall-rollläden und türen)',
    'kontakt-neutral': r'(?:bus|funk)-magnetkontakt (?:klein, braun|weiss, [0-9]+ eingänge|weiss m\. verdrahtetem eingang|kleine ausführung weiss)',
    'sirene-steckdose': r'funk-innensirene [0-9]+vac steckdose neu',
    'thermostat': r'funk-thermostat innen',
    'paniktaster': r'funk-taster panik/notruf od\. scharf/unscharf',
    'erschuetterungsmelder': r'erschütterungsmelder funk weiss, inkl\. [a-z0-9-]+ l',
    'kabelbinder': r'kabelbinder 10 stk\. für ir [a-z0-9-]+',
    'rufmodul': r'(?:erweiterung [0-9]+-fach ruftasten modul mit namensschi|dahua [0-9]+ fach klingeltaster erweiterung)',
    'codetastatur-modul': r'erweiterung codetastaturmodul für aussen',
    'intercom-montagebox': r'unterputzmontagebox für (?:monitore )?[a-z0-9/-]+',
    'led-strahler': r'(?:led (?:flutlicht|strahler) [0-9]+w(?:att)?|steinel led strahler xled pro one plus xl anthrazit, [0-9]+° bewegungsmelder)',
    'zeit-terminal': r'finger oder chip zeiterfassung',
    'zutrittsleser': r'(?:fingerabdruck rfid code zutrittskontrolle|zutrittskontrolle gesichtserkennung, em-karte und pin)',
    'antenne': r'(?:aussenantenne wetterfest|externe funkantenne [0-9]+mhz m\. [0-9]+ pin steckverbindu)',
    'hdmi-kabel': r'hdmi kabel [0-9,.]+m', 'patchkabel': r'patchkabel [0-9,.]+m ultraflach',
    'nym-leitung': r'nym-j[0-9]+g[0-9,.]+, grau', 'hdmi-splitter': r'hdmi splitter 1x2',
    'gps-tracker': r'gps tracker ft02', 'usv': r'usv notstrom für kamerasystem',
    'tft-monitor': r'bildschirm tft bis [0-9]+ zoll', 'keystone-dose': r'netzwerkdose keystone',
    'kartenleser-gehaeuse': r'gehäuse für kartenleser', 'rack-fachboden': r'serverschrank/netzwerkschrank fachboden',
    'klingeltrafo': r'klingeltrafo', 'sd-karte': r'sd karte [0-9]+gb',
    'rfid-karte': r'karte mifare [0-9.]+mhz für videosprechanlagen mit',
    'teleskopmast': r'teleskopmast', 'verteilerschrank': r'polyester-schrank/box',
    'vorhang-nebelgenerator': r'schutznebelsystem ur fog modular pump c2',
}

# For short codes and vague titles also require positive evidence in the
# description. No part or accessory is identified from a compatibility claim.
CONTEXT = (
    ('netzwerkkabel', r'cat[67](?: outdoor)?', r'^(?:duplex s/ftp cat7|netzwerkkabel cat\.?[67])\b'),
    ('netzteil', r'meanwell stromversorgung für dahua sprechanlage', r'^stromversorgung für sprechanlage\b'),
    ('alarmzentrale', r'hub', r'^ajax hub\s+ist die intelligente zentrale'),
    ('alarmzentrale', r'alarmzentrale(?:[, ]+bus/funk[, ]+(?:50|120) ?ml[, ]+(?:inkl\. ?)?(?:3g )?gsm-(?:wählgerä(?:t)?|wählg?\.\+ ?(?:fu?|funkmod\.\+lan)|wählg\. \+ ip(?: \+)?)| 8/128, 48/120 funk, 32 bereiche, gs)', r'^alarmzentrale\b'),
    ('rufmodul', r'd-vto4202f-mb[12]', r'^das [12]-tasten modul\b'),
    ('intercom-montagebox', r'dahua unterputzdose', r'^[0-9]+ fach unterputzdose\b'),
    ('intercom-montagebox', r'd-vtm128', r'^in die drei-modul montagebox\b'),
    ('management-2draht', r'dahua zentrale managementeinheit(?: 2)?', r'^zentrale managementeinheit für das 2- ?draht sprechstellensystem'),
    ('zeit-terminal', r'speedface-h5l', r'^zeit und anwesenheitskontrolle\b'),
    ('bnc-stecker', r'bnc ts', r'^professioneller kompressionsstecker für videokabel'),
    ('dc-adapter', r'dc stecker', r'\bdc [0-9,]+ x [0-9,]+mm buchse\s+anschluss: 2-polig'),
    ('sfp-modul', r'transreceiver', r'^sfp transceiver modul\b'),
    ('kamera-modul', r'd-vto4202f-p', r'^das kamera-modul der ip und 2-draht'),
    ('blindmodul', r'd-vto4202f-mn', r'^das blankomodul\b'),
    ('modulrahmen', r'd-vtm126', r'^das drei-modul panel ist ein aluminium-rahmen'),
)
RULES = [(key, re.compile(title)) for key, title in TITLES.items()]
CONTEXT_RULES = [(key, re.compile(title), re.compile(context)) for key, title, context in CONTEXT]


def classify(title, description):
    if re.match(r'\s*(?:ersatzsicherung|ersatzteil|halterung|leergehäuse|ersatzgehäuse) (?:für|ohne)\b', description):
        return None
    if title.startswith('kabelbinder ') and re.search(
            r'\b(?:1|ein) st(?:ück|k\.)|kein(?:e)? (?:zehnerpackung|10er[- ]?pack)|einzelstück', description):
        return None
    if title.startswith('sd karte ') and re.search(r'\b(?:ohne|keine) (?:speicherkarte|sd[- ]?karte)\b', description):
        return None
    for key, pattern in RULES:
        if pattern.fullmatch(title):
            return key
    for key, pattern, required in CONTEXT_RULES:
        if pattern.fullmatch(title) and required.search(description.strip()):
            return key
    return None
