from copy import deepcopy

import pytest

from app import normalize
import portal_product_photos as photos
from test_portal_product_photos import library, source
from website_portal import fingerprint, snapshot


@pytest.mark.parametrize(('title', 'kind'), [
    ('Rauchmelder', 'rauchmelder'), ('Optischer Rauchwarnmelder', 'rauchmelder'),
    ('Rauchmelder Funk, inkl. 85dB Sirene, opt. 3x1,5V', 'rauchmelder'),
    ('Rauchmelder foto-optisch, Standalone, 10-Jahres-B', 'rauchmelder'),
    ('Elektronischer Schließzylinder', 'schliesszylinder'),
    ('Digitaler Doppelknaufzylinder', 'schliesszylinder'),
])
def test_explicit_device_examples(title, kind):
    assert photos.device_example({'title': title}, 1, {}) == kind


@pytest.mark.parametrize(('title', 'description'), [
    ('Funk-Rauch- und Hitzemelder', ''), ('Rauchmelder', 'Thermoelement und Sirene'),
    ('Rauchmelder', 'Wärme- und CO-Melder'), ('FireProtect 2 SB (Heat/CO)', ''),
    ('FIRE-PROTECT/Rauchmelder', 'CO'), ('Wartung/Instandhaltung Rauchmelder', ''),
    ('Rauchwarnmelder', 'Batteriewechsel'), ('Funk-Rauchmelder-Montagesockel', ''),
    ('Schließzylinder', ''), ('Mechanischer Schließzylinder', ''),
    ('Elektrisches Türschloss', ''), ('Türöffner', 'für elektronischen Schließzylinder'),
    ('Elektronischer Schließzylinder', 'Zubehör'), ('Leser für digitalen Profilzylinder', ''),
])
def test_ambiguous_accessory_combined_or_work_excluded(title, description):
    assert photos.device_example(dict(title=title, description=description), 1, {}) is None


def test_nonproduct_type_survives_normalization_without_changing_historical_digest():
    raw = source()
    raw['items'][0].update(type='SERVICE', title='Rauchmelder', description='')
    offer = normalize(raw)
    assert photos.device_example(offer['items'][0], 1, offer) is None
    previous = dict(offer)
    previous.pop('_non_device_photo_lines')
    assert fingerprint(previous) == fingerprint(offer)


def test_illustrations_do_not_appear_without_explicit_choice(tmp_path):
    store, key = library(tmp_path)
    o = source()
    o['items'][0].update(title='Rauchmelder', description='')
    o['items'][1].update(title='Elektronischer Schließzylinder', description='')
    base = snapshot(o, 1, ['position-2'])
    old = deepcopy(base)
    assert photos.apply(store, 'account-a', o, base, {}, lambda _: False) == ({}, {})
    assert base == old
    payload, _ = photos.apply(store, 'account-a', o, base, {'position-1': '@illustration', 'position-2': '@illustration'}, lambda _: False)
    first = base['lines'][0]
    second = base['lines'][1]['options'][0]
    assert first['product_image_note'] == second['product_image_note'] == 'Beispielabbildung'
    assert first['product_photo_id'] != second['product_photo_id']
    assert len(payload) == 2 and base['totals'] == old['totals']
    _, binding = photos.apply(store, 'account-a', o, deepcopy(old), {'position-1': key, 'position-2': '@none'}, lambda _: False)
    store.put_record('account-a', photos.KIND, o['id'], binding)
    for n in (1, 2):
        with pytest.raises(ValueError, match='Vorrang'):
            photos.apply(store, 'account-a', o, deepcopy(old), {f'position-{n}': '@illustration'}, lambda _: False)


def test_default_article_approval_precedes_new_example(tmp_path):
    store, key = library(tmp_path)
    o = source()
    item = o['items'][0]
    item.update(title='Rauchmelder', description='')
    o['_photo_article_ids'] = ['99', '', '']
    image = store.record('account-a', 'image', key)
    image['article_approval'] = dict(article_id='99', title=item['title'], description='')
    store.put_record('account-a', 'image', key, image)
    with pytest.raises(ValueError):
        photos.apply(store, 'account-a', o, snapshot(o, 1, []), {'position-1': '@illustration'}, lambda _: False)
