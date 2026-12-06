from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree

import pytest
from PIL import Image

import catalog_illustrations as catalog
import portal_product_photos as photos
from test_portal_product_photos import library, source
from website_portal import category, snapshot


@pytest.mark.parametrize(('name', 'description', 'kind'), [
    ('HDMI Kabel 1,5m', '', 'hdmi-kabel'), ('SD Karte 64GB', '', 'sd-karte'),
    ('Serverschrank/Netzwerkschrank Fachboden', '', 'rack-fachboden'),
    ('LED Flutlicht 300W', '', 'led-strahler'),
    ('Kabelbinder 10 Stk. für IR AOP-TWserie', '', 'kabelbinder'),
    ('Netzteil 24V/2.5A', '', 'netzteil'),
    ('Lithiumbatterie 3,6V/2.250mAh', '', 'batterie'),
    ('Funk-Innensirene 230VAC Steckdose Neu', '', 'sirene-steckdose'),
    ('Cat7', 'Duplex S/FTP Cat7, halogenfrei', 'netzwerkkabel'),
    ('CAT 7 Dublex Netzwerkkabel', '', 'netzwerkkabel'),
    ('Patchkabel 0,5m Ultraflach', '', 'patchkabel'),
    ('D-VTO4202F-MB1', 'Das 1-Tasten Modul für die Türsprechstelle', 'rufmodul'),
    ('Netzwerkdose Keystone', '', 'keystone-dose'), ('Klingeltrafo', '', 'klingeltrafo'),
    ('HDMI Splitter 1x2', '', 'hdmi-splitter'), ('HDMI Splitter 1x8', '', None),
    ('GPS Tracker FT02', '', 'gps-tracker'), ('Größe M Sicherheitsbox, Montagebox', '', 'sicherheitsbox'),
    ('Frontplatte für D-VTO4202F-MB1', '', None),
    ('D-VTO4202F-MB1', 'Kompatibel mit einem Ruftastenmodul', None),
    ('SD Karte 64GB', 'Leergehäuse ohne Speicherkarte', None),
    ('Klingeltrafo', 'Ersatzsicherung für einen Klingeltrafo', None),
    ('Kabelbinder 10 Stk. für IR AOP-TWserie', '1 Stück, keine Zehnerpackung', None),
    ('Kabelbinder 1 Stk. für IR AOP-TWserie', '', None),
    ('HDMI Kabel 1,5m', 'Set mit Splitter', None), ('Kabelrohr EN 25', 'Flexrohr', None),
    ('D-VTM126', 'Rahmen nicht enthalten', None),
])
def test_primary_accessory_and_qualifying_context(name, description, kind):
    row = {'title': name, 'description': description}
    assert photos.suggested_example(row, 1, {}) == kind
    assert photos.suggested_example(row, 1, {'_non_device_photo_lines': [1]}) is None


@pytest.mark.parametrize('key', sorted(catalog.ACCESSORY_LABELS))
def test_every_selectable_accessory_packages_its_labelled_art(key):
    folder = Path(catalog.__file__).parent / 'assets' / 'illustrations'
    drawing = ElementTree.parse(folder / (key + '.svg'))
    assert 'Beispielabbildung' in ''.join(drawing.getroot().itertext())
    with Image.open(folder / (key + '.png')) as image:
        assert image.size == (640, 300)
        image.verify()


def test_security_enclosure_keeps_commercial_category_and_explicit_photo(tmp_path):
    store, asset = library(tmp_path)
    offer = source()
    offer['items'][0].update(title='Größe M Sicherheitsbox, Montagebox', description='')
    is_service = lambda title: category(title) == 'service'
    assert is_service(offer['items'][0]['title'])
    original = snapshot(offer, 1)
    for value in [asset, '@illustration', '@none']:
        new = deepcopy(original)
        payload, _ = photos.apply(store, 'account-a', offer, new, {'position-1': value}, is_service)
        line = new['lines'][0]
        assert bool(line.get('product_photo_id')) == (value != '@none')
        assert (line.get('product_image_note') == 'Beispielabbildung') == (value == '@illustration')
        assert line['editable'] == original['lines'][0]['editable']
        assert new['totals'] == original['totals']
    assert 'product_photo_id' not in original['lines'][0]
