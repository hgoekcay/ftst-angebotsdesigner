"""Positive evidence for narrowly defined hardware and two distinct work activities."""
import re

SERVICE_LABELS = {'montagehilfe': 'Montagehilfe', 'wartung-kameras': 'Kamerawartung'}
LABELS = {
    **SERVICE_LABELS, 'richtfunkstation': 'Outdoor-Richtfunkstation',
    'lan-pstn-modul': 'LAN-/PSTN-Kommunikationsmodul', 'lichtbewegungsmelder': 'Bewegungsmelder für Licht',
    'zugangszentrale': 'Vier-Tür-Zutrittszentrale', 'bus-funkmodul': 'BUS-Funkmodul',
    'kontaktlinienmodul': 'Kontaktlinienmodul', 'dual-pir-mw': 'PIR-/Mikrowellenmelder',
    'dual-aussen-pir': 'Außenmelder mit zwei PIR-Sensoren', 'bewegung-glasbruch': 'Bewegungs- und Glasbruchmelder',
}


def service(title, description):
    # A maintenance package refers to the maintained equipment, never to a delivery.
    if title == 'wartung m' and re.fullmatch(r'wartung m-paket \(8[-–]16 kameras\)\.?', description.strip()):
        return 'wartung-kameras'
    if title != 'dienstleistung helfer':
        return None
    if re.search(r'\b(?:ohne|keine?|ausschliesslich|nur) (?:hilfe|montage|anfahrt|fahrt|wartung|entsorgung)\b|demontage|pauschale', description):
        return None
    if any(line.strip().lstrip('-• ').rstrip('.') == 'hilfe für die montage von sicherheitstechnik'
           for line in description.splitlines()):
        return 'montagehilfe'
    return None


def hardware(title, description):
    desc = ' '.join(description.split())
    if title == 'nanostation m5 antennen 16dbi outdoor' and desc.startswith(title + ' client mimo 5ghz airmax'):
        return 'richtfunkstation'
    if title == 'oasis lan/pstn-modul ja-80v' and desc.startswith('lan/pstn-modul kommunikation zwischen zentrale und lan-netzwerke') and 'pstn-telefonlinie' in desc:
        return 'lan-pstn-modul'
    if title == 'bewegungsmelder aussen' and desc.startswith('ausführung - aufputz 180° bewegungsmelder ip65 mit dämmerungssensor - led geeignet'):
        return 'lichtbewegungsmelder'
    if title == 'zentrale für 4 türen' and desc == 'fingerabdruck und rfid-zugang zentrale/verwaltung für 4 türen':
        return 'zugangszentrale'
    if title == desc:
        if title == 'funkmodul für bus-system aja-ja100':
            return 'bus-funkmodul'
        if title == 'bus-modul f. 8 verkabelte magnetkontaktlinien':
            return 'kontaktlinienmodul'
        if title == 'bus-dual-bewegungsmelder pir/mw':
            return 'dual-pir-mw'
    if title in ('funk-aussen-bewegungsmelder dual pir/pir, abdecküb', 'funk-aussen-bewegungsmelder dual pir/pir, abdecküberwachung') and desc == 'funk-aussen-bewegungsmelder dual pir/pir, abdecküberwachung':
        return 'dual-aussen-pir'
    if title in ('bewegungs- und glasbruchmelder funk, 120°/12m, we', 'bewegungs- und glasbruchmelder funk, 120°/12m, weiss') and desc == 'bewegungs- und glasbruchmelder funk, 120°/12m, weiss':
        return 'bewegung-glasbruch'
    return None
