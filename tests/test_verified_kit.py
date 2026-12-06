from copy import deepcopy
from pathlib import Path

import pytest

import portal_product_photos as photos
import verified_kit as kit
from test_portal_product_photos import library, source
from website_portal import snapshot


TITLE = 'JK-110 Kit'
PARTS = [
    '1 × Funk-Bedienteil JA-150E',
    '1 × Funk-Magnetkontakt JA-151M',
    '2 × Codeträger JA-192 J',
    '1 × Kompaktalarmzentrale JA-100KR mit Funkmodul',
    '1 × Funk Innensirene JA-162A',
    '1 × Funk Bewegungsmelder JA-150P',
]


def text(parts=PARTS):
    return 'Inhalt:\n' + '\n'.join(parts)


def suggestion(description, title=TITLE):
    return photos.suggested_example(dict(title=title, description=description), 1, {})


def test_exact_multiset_independent_of_order_and_line_endings():
    for parts in (PARTS, PARTS[::-1]):
        desc = text(parts).replace('\n', '\r\n').replace('Codeträger', 'Codeträge')
        assert suggestion(desc) == kit.IMAGE
        assert suggestion(desc + '\r\nLeistungsmerkmale:\r\n- optionales Wählgerät JA-190Y nachrüstbar') == kit.IMAGE
    assert suggestion(text(), title='Batterieset für JK-110') is None
    assert photos.suggested_example(dict(title=TITLE, description=text()), 1, {'_non_device_photo_lines': [1]}) is None


@pytest.mark.parametrize('parts', [
    PARTS[:-1], PARTS + [PARTS[0]], PARTS + ['1 × Wählgerät JA-190Y'],
    PARTS + ['1 × Funkmodul JA-110R'],
    [p.replace('2 ×', '1 ×') for p in PARTS],
    [p.replace('JA-150P', 'JA-150E') for p in PARTS],
    [p.replace('mit Funkmodul', 'ohne Funkmodul') for p in PARTS],
    [p.replace('JA-192 J', 'JA-192 J oder Ersatz') for p in PARTS],
    [p.replace('2 × Codeträger', '1 × Codeträger') for p in PARTS] + ['1 × Codeträger JA-192 J'],
])
def test_incomplete_changed_or_ambiguous_bill_of_materials(parts):
    assert suggestion(text(parts)) is None


@pytest.mark.parametrize('amendment', [
    '\nLeistungsmerkmale:\nWählgerät wird mitgeliefert',
    '\nLeistungsmerkmale:\n- optionales Wählgerät JA-190Y nachrüstbar\nzusätzlich ein Sender',
    '\nInhalt:\n1 × Ersatzteil',
])
def test_unreviewed_ancillary_text_cannot_amend_shipment(amendment):
    assert suggestion(text() + amendment) is None
    assert suggestion('Zusätzliche Lieferung: ein Modul\n' + text()) is None


def test_only_selected_new_revision_uses_set_drawing(tmp_path):
    store, image = library(tmp_path)
    offer = source()
    offer['items'][0].update(title=TITLE, description=text())
    old = snapshot(offer, 1)
    for choice in (kit.IMAGE, '@none', image):
        snap = deepcopy(old)
        selected = '@illustration' if choice == kit.IMAGE else choice
        data, _ = photos.apply(store, 'account-a', offer, snap, {'position-1': selected}, lambda _: False)
        row = snap['lines'][0]
        if choice == kit.IMAGE:
            path = Path(photos.__file__).parent / 'assets' / 'illustrations' / (kit.IMAGE + '.png')
            assert data[row['product_photo_id']] == photos.normalized_png(path)
            assert row['product_image_note'] == 'Beispielabbildung'
        elif choice == '@none':
            assert 'product_photo_id' not in row
        else:
            assert row['product_photo_id'] in data and 'product_image_note' not in row
        assert old['totals'] == snap['totals']
    assert 'product_photo_id' not in old['lines'][0]
