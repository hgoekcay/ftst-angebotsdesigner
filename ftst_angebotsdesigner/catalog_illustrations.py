"""Own schematic artwork for positively identified individual device classes."""
import re
import hardware_illustrations


ACCESSORY_LABELS = {
    **hardware_illustrations.LABELS,
    'netzwerkkabel': 'Netzwerkkabel', 'signalkabel': 'Signalleitung', 'kabelkanal': 'Kabelkanal',
    'kabelrohr-starr': 'Starres Kabelrohr', 'kabelrohr-flex': 'Flexibles Kabelrohr',
    'netzwerkstecker': 'Netzwerkstecker', 'serverschrank': 'Netzwerkschrank',
    'steckdosenleiste': 'Steckdosenleiste', 'sicherheitsbox': 'Sicherheitsgehäuse',
    'batterie': 'Batterie', 'akku-12v': '12-V-Akku', 'netzteil': 'Netzteil',
}


LABELS = {
    **ACCESSORY_LABELS,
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
    'netzwerkkabel': r'(?:cat ?[5-8] (?:duplex|dublex) netzwerkkabel|lan kabel für videoanlage)',
    'signalkabel': r'(?:alarmanlagenkabel|brandmeldekabel|telefonkabel|bus leitung|videoüberwachungskabel(?: \d+m rolle)?)',
    'kabelkanal': r'kabelkanal(?: standa(?:rd|rt)grösse)?',
    'kabelrohr-flex': r'kabelrohr en (?:20|25) flexibel',
    'netzwerkstecker': r'(?:(?:keystone )?netzwerk ?stecker werkzeuglos|rj45 modularstecker geschirmt, f\. cat6/cat7, m\.|cat7 falke connect netzwerkstecker für schwarz)',
    'serverschrank': r'(?:serverschrank wand- oder standmontage \d+ einheit\.?|serverschrank 19" \d+he|serverschrank/netzwerkschrank \d+u)',
    'steckdosenleiste': r'(?:mehrfachsteckdose (?:3|8) fach|serverschrank/netzwerkschrank steckdosenleiste)',
    'sicherheitsbox': r'grösse [lm] sicherheitsbox, montagebox(?: (?:waagerecht|senkrecht))?',
    'batterie': r'(?:alkaline batterie [0-9,]+v aa|"?lithiumbatterie (?:3v/[0-9.]+mah; [0-9,x]+ mm"?|3v [0-9,x]+ \(hxdm/mm\)|3,6v/[0-9.]+ ?mah|3v f\. funk-handsender rs, ja-151m|f\. die funksirene [a-z0-9-]+))',
    'akku-12v': r'"?akku 12v [0-9,]+ah; b[0-9]+xh[0-9,]+xt[0-9]+ mm vds"?',
    'netzteil': r'(?:impulsnetzteil \d+ ausgänge|trafo 12v dc 1- 20 watt rund netzteil|netzteil 12v?, [268]a|netzteil 24v/2\.5a|schaltnetzteil 13,8vdc/10a, summer|netzteil 24vdc/ 5a, summer|netzteil 13,8vdc/1a/7ah m\. 3 led-kontroll\., summe)',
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
    if re.fullmatch(r'kabelrohr en (?:20|25)', title) and 'stangenrohr' in description and 'flexrohr' not in description:
        return 'kabelrohr-starr'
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
    return hardware_illustrations.classify(title, description)
