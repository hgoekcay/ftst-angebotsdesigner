"""Own schematic artwork for positively identified individual device classes."""
import re


LABELS = {
    'poe-switch': 'PoE-Netzwerkswitch', 'netzwerkswitch': 'Netzwerkswitch',
    'festplatte': 'Festplatte', 'video-aussenstation': 'Video-Außenstation',
    'innenmonitor': 'Innenmonitor', 'audio-innenstation': 'Audio-Innenstation',
    'funkfernbedienung': 'Funkfernbedienung', 'wassermelder': 'Wassermelder',
    'absperrventil': 'Absperrventil', 'aussensirene': 'Außensirene',
    'innensirene': 'Innensirene', 'rfid-anhaenger': 'RFID-Schlüsselanhänger',
    'tueroeffner': 'Türöffner', 'elektroschloss': 'Elektrisches Türschloss',
    'waerme-co-melder': 'Wärme-/CO-Melder', 'rauch-waerme-melder': 'Rauch-/Wärmemelder',
    'fingermodul': 'Fingerprint-Modul', 'glasbruchmelder': 'Glasbruchmelder',
    'anschlussdose-eckig': 'Quadratische Abzweigdose',
}
# Match the whole primary product title. Never classify from a compatibility
# reference or a keyword in the description alone.
RULES = {
    'poe-switch': r'(?:poe \d+ port switch|\d+ poe \+ ports \d+ uplink rj45 switch|switch poe \d+ anschlüsse rj45 \+ \d+ rj45 uplink portgeschwindigkeit [\d/]+ mbps switch)',
    'netzwerkswitch': r'\d+-port gigabit switch',
    'festplatte': r'(?:wd )?\d+\s?tb festplatte',
    'video-aussenstation': r'aussen ip-video-türsprechstelle(?:, [\d,.]+mp, [\d.]+mm, (?:ede|ip\d+,?))?',
    'audio-innenstation': r'innen ip-audio-türsprechstelle',
    'funkfernbedienung': r'(?:ajax )?spacecontrol fernbedienung',
    'wassermelder': r'(?:funk-wassermelder weiss|(?:ajax )?leaks[- ]?protect[/ ]wassermelder)',
    'absperrventil': r'(?:ajax )?waterstop wasserstop ventil [\d/]+" (?:schwarz|weiss)',
    'aussensirene': r'(?:oasis funk-aussensirene ja-80a|aussensirene verkabelt selbstversorgt mit blitzlic(?:ht)?|aussensirene weiss mit roten? blitzlicht, \d+db, vds|funk-aussensirene, rotes blitzlicht, \d+db, \d+mhz|street-siren/aussensirene)',
    'innensirene': r'(?:bus-innensirene|innensirene m\. opt\. notstromversorgung, \d+db, 2|funk-innensirene bidirektional, \d+vac)',
    'rfid-anhaenger': r'rfid-schlüsselanhänger schwarz(?:/chrom)?(?: \d+khz|, eckig, für [a-z0-9-]+)',
    'tueroeffner': r'(?:elektrischer )?türöffner',
    'elektroschloss': r'elektrisches türschloss',
    'waerme-co-melder': r'fireprotect 2 sb brandmelder mit hitze- und co-sensoren',
    'rauch-waerme-melder': r'funk-rauch(?:- und hitzemelder|melder inkl\. thermoelement und sirene)',
    'fingermodul': r'(?:erweiterung fingerprint-modul für aussen|dahua fingerprint modul)',
    'glasbruchmelder': r'(?:akustischer glasbruchmelder [\d,]+m/360°|glasbruchmelder passiv ohne relais, weiss, \d+m kabe(?:l)?|funk-glasbruchmelder (?:\d+m/360°|weiss, \d+m reichweite))',
    'oeffnungsmelder': r'"?(?:ein-/)?aufbaumagnetkontakt (?:f\. metalltüren; [\d,]+m kabel v|weiss, \d+m anschlusskabel,(?: vsö/v)?)',
    'bewegungsmelder': r'(?:bus-bewegungsmelder (?:pir \d+m/\d+°|designline pir, (?:graue linse,|weiss, \d+m/\d+°))|funk-bewegungsmelder pir(?: klein)?|bewegungsmelder funk, \d+°c/\d+m, weiss vsö)',
}
PRIMARY_RULES = [(key, re.compile(pattern)) for key, pattern in RULES.items()]


def classify(title, description):
    if re.search(r'\b(?:nur|ausschliesslich|lediglich) (?:die |der |das )?(?:montage|installation|prüfung|lieferung der halterung|abdeckung|ersatzteil|zubehör)\b', description):
        return None
    if title == 'abzweigdose ftronic' and re.search(r'\b85\s*[x×]\s*85\b', description):
        return 'anschlussdose-eckig'
    if title == 'dahua 2-draht basierte türsprechstelle' and 'integrierte kamera' in description and 'klingeltaster' in description:
        return 'video-aussenstation'
    if title in ('dahua 2-draht basierte tft ip monitor', 'd-vth1550ch-s2') and 'monitor' in description:
        return 'innenmonitor'
    if re.fullmatch(r'(?:touch-screen-monitor \d+"+, wlan, für [a-z0-9-]+|tft-monitor \d+"+ schwarz)', title) and 'alarmeing' in description:
        return 'innenmonitor'
    if title == 'd-vto4202f-mf' and re.search(r'finger(?:print|abdruck)', description) and not re.search(r'(?:ohne|kein\w*) finger', description):
        return 'fingermodul'
    for kind, pattern in PRIMARY_RULES:
        if pattern.fullmatch(title):
            if kind in ('waerme-co-melder', 'rauch-waerme-melder') and re.search(
                    r'(?:ohne|kein(?:e[nr]?)?) (?:hitze|wärme|rauch|co|temperatur|thermo)', description):
                return None
            return kind
    return None
