from copy import deepcopy
from pathlib import Path

import pytest
from PIL import Image

import catalog_illustrations as artwork
import portal_product_photos as photos
from test_portal_product_photos import library, source
from website_portal import snapshot


@pytest.mark.parametrize(('title', 'context', 'kind'), [
    ('PoE 4 Port Switch', '', 'poe-switch'),
    ('8-Port Gigabit Switch', '', 'netzwerkswitch'),
    ('2TB Festplatte', '', 'festplatte'),
    ('Außen IP-Video-Türsprechstelle', '', 'video-aussenstation'),
    ('Dahua 2-Draht basierte Türsprechstelle', 'Integrierte Kamera mit Klingeltaster.', 'video-aussenstation'),
    ('D-VTH1550CH-S2', 'Monitor für das Intercom System', 'innenmonitor'),
    ('Innen IP-Audio-Türsprechstelle', '', 'audio-innenstation'),
    ('SpaceControl Fernbedienung', '', 'funkfernbedienung'),
    ('Funk-Wassermelder weiss', '', 'wassermelder'),
    ('WaterStop Wasserstop Ventil 1" Schwarz', '', 'absperrventil'),
    ('Funk-Außensirene, rotes Blitzlicht, 112dB, 868MHz', '', 'aussensirene'),
    ('BUS-Innensirene', '', 'innensirene'),
    ('RFID-Schlüsselanhänger schwarz 125Khz', '', 'rfid-anhaenger'),
    ('Elektrischer Türöffner', '', 'tueroeffner'),
    ('Elektrisches Türschloss', '', 'elektroschloss'),
    ('FireProtect 2 SB Brandmelder mit Hitze- und CO-Sensoren', '', 'waerme-co-melder'),
    ('Funk-Rauch- und Hitzemelder', '', 'rauch-waerme-melder'),
    ('Dahua Fingerprint Modul', '', 'fingermodul'),
    ('Funk-Glasbruchmelder 9m/360°', '', 'glasbruchmelder'),
    ('Abzweigdose Ftronic', 'Abzweigdose 85x85 E1000', 'anschlussdose-eckig'),
    ('Halterung/Abzweigdose für Kamera rund', '', 'anschlussdose'),
    ('Funk-Bewegungsmelder PIR klein', '', 'bewegungsmelder'),
])
def test_example_classifies_primary_hardware_and_has_packaged_art(title, context, kind):
    item = dict(title=title, description=context)
    assert photos.suggested_example(item, 1, {}) == kind
    assert photos.suggested_example(item, 1, {'_non_device_photo_lines': [1]}) is None
    asset = Path(artwork.__file__).parent / 'assets' / 'illustrations' / (kind + '.png')
    with Image.open(asset) as image:
        image.verify()


@pytest.mark.parametrize(('title', 'context'), [
    ('Netzteil für PoE Switch', ''), ('PoE 4 Port Switch', 'Set mit Videoanlage'),
    ('Abzweigdose Ftronic', 'runde Dose'), ('Rolltormagnetkontakt', ''),
    ('Dahua 2-Draht basierte Türsprechstelle', 'Nur Audio'), ('D-VTH1550CH-S2', 'nur Halterung'),
    ('D-VTO4202F-MF', 'Abdeckung'), ('D-VTO4202F-MF', 'kein Fingerprint'),
    ('PoE 4 Port Switch', 'ausschließlich die Installation'), ('Innen IP-Audio-Türsprechstelle Set', ''),
    ('Funk-Handsender Ersatzbatterie', ''), ('RFID Chip', ''),
    ('Wartung Funk-Rauch- und Hitzemelder', ''), ('Funk-Rauch- und Hitzemelder', 'ohne Hitzesensor'),
    ('BUS-Dual-Bewegungsmelder PIR/MW', ''), ('Funk-Glasbruchmelder mit Bewegungsmelder', ''),
    ('Halterung für Funk-Innensirene 230VAC Steckdose Neu', ''),
])
def test_ambiguous_forms_have_no_suggestion(title, context):
    assert photos.suggested_example(dict(title=title, description=context), 1, {}) is None


def test_new_switch_snapshot_respects_explicit_photo_and_opt_out(tmp_path):
    store, asset = library(tmp_path)
    offer = source()
    for item in offer['items'][:2]:
        item.update(title='PoE 4 Port Switch', description='')
    old = snapshot(offer, 1)
    snap = deepcopy(old)
    data, _ = photos.apply(store, 'account-a', offer, snap, {'position-1': asset, 'position-2': '@none'}, lambda _: False)
    assert data[snap['lines'][0]['product_photo_id']]
    assert 'product_image_note' not in snap['lines'][0]
    assert 'product_photo_id' not in snap['lines'][1]
    assert old['totals'] == snap['totals']
    assert all('product_photo_id' not in item for item in old['lines'])
