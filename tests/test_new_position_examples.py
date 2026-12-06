from copy import deepcopy

import pytest

import portal_product_photos as photos
from app import normalize
from test_portal_product_photos import library, source
from website_portal import snapshot


@pytest.mark.parametrize(('title', 'description', 'kind'), [
    ('Ajax Superior DoorProtect Plus Jeweller weiß', '', 'oeffnungsmelder'),
    ('Ajax MotionProtect Curtain weiß', '', 'vorhangmelder'),
    ('Ajax MotionCam Outdoor Jeweller weiß', '', 'aussenmelder-foto'),
    ('Ajax KeyPad Outdoor Jeweller weiß', '', 'aussenbedienteil'),
    ('Ajax Superior MotionProtect Jeweller weiß', '', 'bewegungsmelder'),
    ('8MP Domekamera mit Fixobjektiv 3,6mm', '', 'einzelkamera'),
    ('Dienstleistung Techniker', 'Montage von Sicherheitstechnik', 'techniker'),
    ('Montageleistung', 'Fachmonteur', 'techniker'),
    ('IP-Kamera', 'Nur Halterung, ohne Kamera', None),
    ('IP-Kamera', 'inklusive 4 Kameras und einem Rekorder', None),
    ('IP-Kamera', 'Montagemaße: 5 cm', 'einzelkamera'),
    ('Ajax KeyPad Outdoor Jeweller weiß', 'geliefert wird schwarz', None),
    ('Montageleistung', 'reine Demontage und Entsorgung', None),
    ('Montageleistung', 'nur Anfahrt', None),
    ('Montageleistung', 'ausschließlich Fahrtkosten', None),
    ('Montageleistung', 'Wartungspauschale', None),
    ('8MP Bulletkamera mit Fixobjektiv 3,6mm', '', None),
])
def test_new_position_suggestion(title, description, kind):
    assert photos.suggested_example(dict(title=title, description=description), 1, {}) == kind


def test_old_items_and_explicit_choices_take_precedence():
    row = {'title': 'Dome-Kamera', 'description': '', 'unit': 'Stück'}
    old = {'original_offer': {'items': [row]}}
    assert photos.suggested_selection(row, None, '')
    assert not photos.suggested_selection(row, old, '')
    assert not photos.suggested_selection(row, {'proposal_id': 'legacy'}, '')
    assert not photos.suggested_selection(row, None, '@none')
    assert photos.suggested_selection(row, old, '@illustration')
    assert photos.suggested_selection(dict(row, title='PTZ-Kamera'), old, '')


@pytest.mark.parametrize(('title', 'description'), [
    ('Ajax HomeSiren Jeweller weiß', 'Set mit Hub und Bedienteil'),
    ('Halterung für Ajax HomeSiren Jeweller weiß', ''), ('NVR', 'Set aus NVR und zwei Kameras'),
])
def test_set_and_accessory_have_no_implicit_product_image(tmp_path, title, description):
    store, _ = library(tmp_path)
    offer = source()
    offer['items'][0].update(title=title, description=description)
    snap = snapshot(offer, 1)
    photos.apply(store, 'account-a', offer, snap, {}, lambda _: False)
    assert not {'product_image_id', 'product_photo_id'}.intersection(snap['lines'][0])


def test_private_mount_approval_is_scoped_and_labelled(tmp_path):
    store, asset = library(tmp_path)
    raw = source()
    row = raw['items'][0]
    row.update(title='Montageleistung', type='SERVICE', article_id='1002', description='Fachmonteur', unit='Stunde')
    offer = normalize(raw)
    assert offer['_photo_article_ids'][0] == '1002'
    image = store.record('account-a', 'image', asset)
    image['article_approval'] = dict(article_id='1002', title=row['title'], description=row['description'])
    store.put_record('account-a', 'image', asset, image)
    previous = snapshot(offer, 1)
    snap = deepcopy(previous)
    choices = {'position-1': '@article:' + asset}
    payload, binding = photos.apply(store, 'account-a', offer, snap, choices, lambda _: True)
    target = snap['lines'][0]
    assert payload[target['product_photo_id']]
    assert target['product_image_note'] == snap['product_images'][0]['caption'] == 'Beispielabbildung'
    assert binding['position-1']['asset_id'] == '@illustration'
    assert previous['lines'][0].get('product_photo_id') is None
    with pytest.raises(ValueError):
        photos.apply(store, 'account-b', offer, deepcopy(previous), choices, lambda _: True)
    assert not photos.apply(store, 'account-a', offer, deepcopy(previous), {'position-1': '@none'}, lambda _: True)[0]

@pytest.mark.parametrize('title', ['Montageleistung', 'Dienstleistung Techniker'])
def test_montage_form_newlines_preserve_exact_approval(title):
    description = 'Montage von Sicherheitstechnik  \nFachmonteur\n'
    item = dict(title=title, description=description)
    approval = dict(article_id='42', title=title, description=description.replace('\n', '\r\n'))
    catalog = {'photo': {'article_approval': approval}}
    assert photos.approved_article_photo(catalog, '42', item) == 'photo'
    assert photos.approved_article_photo(catalog, '42', dict(item, description=description.rstrip())) is None
    assert photos.approved_article_photo(catalog, '43', item) is None

@pytest.mark.parametrize(('title', 'description', 'expected'), [
    ('Ajax HomeSiren Jeweller weiß', '', 'ax-home-siren-w'),
    ('Ajax HomeSiren Jeweller', '', None),
    ('Halterung für Ajax HomeSiren Jeweller weiß', '', None),
    ('Ajax HomeSiren Jeweller weiß', 'Set mit Hub und Bedienteil', None),
])
def test_extra_article_snapshot_checks_the_complete_primary_product(title, description, expected):
    extra = dict(id='42', title=title, description=description, sales_price='10.00', unit='Stück')
    result = snapshot(source(), 1, extra_articles=[extra])['lines'][-1]['options'][0]
    assert result.get('product_image_id') == expected
