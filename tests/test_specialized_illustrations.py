from copy import deepcopy
from pathlib import Path

import pytest

import portal_product_photos as images
import specialized_illustrations as artwork
from test_portal_product_photos import library, source
from website_portal import snapshot


@pytest.mark.parametrize(('title', 'text', 'key'), [
    ('Dienstleistung Helfer', 'Hilfe für die Montage von Sicherheitstechnik', 'montagehilfe'),
    ('Wartung M', 'Wartung M-Paket (8–16 Kameras)', 'wartung-kameras'),
    ('NanoStation M5 Antennen 16dBi outdoor', 'NanoStation M5 Antennen 16dBi outdoor client MIMO 5GHz AirMax', 'richtfunkstation'),
    ('OASIS LAN/PSTN-Modul JA-80V', 'LAN/PSTN-Modul Kommunikation zwischen Zentrale und LAN-Netzwerke oder über eine PSTN-Telefonlinie', 'lan-pstn-modul'),
    ('Bewegungsmelder Außen', 'Ausführung - Aufputz 180° Bewegungsmelder IP65 mit Dämmerungssensor - LED geeignet', 'lichtbewegungsmelder'),
    ('Zentrale für 4 Türen', 'Fingerabdruck und RFID-Zugang Zentrale/Verwaltung für 4 Türen', 'zugangszentrale'),
    ('Funkmodul für BUS-System AJA-JA100', 'Funkmodul für BUS-System AJA-JA100', 'bus-funkmodul'),
    ('BUS-Modul f. 8 verkabelte Magnetkontaktlinien', 'BUS-Modul f. 8 verkabelte Magnetkontaktlinien', 'kontaktlinienmodul'),
    ('BUS-Dual-Bewegungsmelder PIR/MW', 'BUS-Dual-Bewegungsmelder PIR/MW', 'dual-pir-mw'),
    ('Funk-Außen-Bewegungsmelder Dual PIR/PIR, Abdecküb', 'Funk-Außen-Bewegungsmelder Dual PIR/PIR, Abdecküberwachung', 'dual-aussen-pir'),
    ('Bewegungs- und Glasbruchmelder Funk, 120°/12m, we', 'Bewegungs- und Glasbruchmelder Funk, 120°/12m, weiß', 'bewegung-glasbruch'),
])
def test_only_matching_primary_device_or_work_gets_its_own_art(title, text, key):
    row = dict(title=title, description=text)
    assert images.suggested_example(row, 1, {}) == key
    assert images.suggested_example(dict(row, description='Anfahrt oder Zubehör'), 1, {}) is None
    if key not in artwork.SERVICE_LABELS:
        assert images.suggested_example(row, 1, {'_non_device_photo_lines': [1]}) is None
    assert (Path(images.__file__).parent / 'assets' / 'illustrations' / (key + '.png')).is_file()


@pytest.mark.parametrize(('title', 'description'), [
    ('Wartung M', 'Lieferung von 8–16 Kameras'), ('Wartung M', 'Wartung M-Paket (8-16 Kameras) und Neulieferung'),
    ('Dienstleistung Helfer', 'Hilfskraft nach Bedarf'), ('Dienstleistung Helfer', 'Keine Hilfe für die Montage von Sicherheitstechnik'),
    ('Dienstleistung Helfer', 'Hilfe für die Montage von Sicherheitstechnik\nNur Anfahrt'),
    ('BUS-Modul f. 8 verkabelte Magnetkontaktlinien', '8 Kontakte im Set'), ('Zentrale für 4 Türen', '4 Leser im Set'),
    ('Funk-Außen-Bewegungsmelder Dual PIR/PIR, Abdecküb', 'PIR/MW'), ('Bewegungsmelder Außen', 'Alarm-PIR für Einbruchschutz'),
])
def test_unproven_work_and_conflicting_device_details_stay_empty(title, description):
    assert images.suggested_example(dict(title=title, description=description), 1, {}) is None


def test_activity_art_and_optout_preserve_revision_and_never_use_technician_art(tmp_path):
    store, _ = library(tmp_path)
    offer = source()
    first, second = offer['items'][:2]
    first.update(title='Dienstleistung Helfer', description='Hilfe für die Montage von Sicherheitstechnik', type='SERVICE')
    second.update(title='Wartung M', description='Wartung M-Paket (8-16 Kameras)')
    old = snapshot(offer, 1)
    snap = deepcopy(old)
    payload, binding = images.apply(store, 'a', offer, snap, {'position-1': '@illustration', 'position-2': '@none'}, lambda _: True)
    assert binding['position-2']['asset_id'] == '@none'
    target = snap['lines'][0]
    assert target['product_image_note'] == 'Beispielabbildung'
    folder = Path(images.__file__).parent / 'assets' / 'illustrations'
    assert payload[target['product_photo_id']] == images.normalized_png(folder / 'montagehilfe.png')
    assert payload[target['product_photo_id']] != images.normalized_png(folder / 'techniker.png')
    assert snap['totals'] == old['totals'] and 'product_photo_id' not in old['lines'][0]
