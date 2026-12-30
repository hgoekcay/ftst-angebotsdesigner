"""Regression tests with synthetic names or identifiers only. No product images downloaded."""
import copy
import pytest
import app
import portal_product_photos as photos
import website_portal as portal


@pytest.mark.parametrize('title,description', [
    ('Ajax KeyPad TouchScreen weiß',''), ('Ajax KeyPad schwarz','TouchScreen'),
    ('Ajax KeyPad / MotionProtect weiß',''), ('Ajax DoorProtect G3 weiß',''),
    ('Ajax DoorProtect weiß','Ausführung Plus'), ('Ajax MotionProtect weiß','Outdoor'),
    ('Ajax TurretCam 8MP 4mm 128 GB weiß',''), ('Ajax TurretCam 8MP 128 GB weiß',''),
    ('Ajax TurretCam 8MP 4 / 2,8 mm weiß',''), ('Ajax TurretCam 8MP 2.8 mm weiß','4 mm'),
    ('Ajax TurretCam 5/8MP 2.8 mm weiß',''), ('Ajax MotionProtect Curtain weiß',''),
    ('Ajax DoorProtect weiß','Fibra'), ('Ajax KeyPad Folgemodell weiß',''),
    ('FB-8A Pro',''), ('FB-8A Max',''), ('FB-8B',''), ('FC-8D Pro',''),
    ('4K Bullet',''), ('FC-8D','FC-8D Zoom'), ('Halterung für FC-8D','')
])
def test_no_guessed_original(title, description):
    assert portal.product_visual(title, description) == {}


@pytest.mark.parametrize('title,key', [
    ('Ajax TurretCam 8 MP 2,8 mm weiß','ax-turretcam-8mp-2.8-w'),
    ('Ajax KeyPad Plus schwarz','ax-keypad-plus-b'),
    ('FC-8D Zoom','ftst-fc-8d-zoom'), ('FC-8D','ftst-fc-8d')])
def test_preserve_known_keys(title,key):
    assert portal.product_image(title)==key


def example(**extra):
    row=dict(title='Ajax KeyPad weiß',description='TEST',quantity=1,unit='Stück',
             article_id='95001',unit_price='100.00',total_net='100.00')
    row.update(extra)
    return app.normalize(dict(id=42,items=[row],total_net='100.00',total_gross='119.00',
                              date='2026-12-28',validity_date='2099-12-31',offer_number='TEST-42'))


@pytest.mark.parametrize('change',[dict(article_id='95002'),dict(variant='new'),dict(variant_id=8),
                                   dict(color='black'),dict(colour='black'),dict(article_type='SERVICE')])
def test_recheck_after_change_preserves_opt_out_and_frozen_record(monkeypatch,change):
    before,after=example(),example(**change)
    assert portal.fingerprint(before)==portal.fingerprint(after)
    saved=dict(source_digest=portal.fingerprint(before),snapshot={'revision':1})
    frozen=copy.deepcopy(saved)
    assert portal.same_photo_source(saved,after) and saved==frozen
    checked=dict(saved,photo_review_digest=portal.photo_review_digest(before))
    assert portal.same_photo_source(checked,before)
    assert not portal.same_photo_source(checked,after)
    entry=dict(product_identity=photos.product_identity(before['items'][0]),
               asset_id='photo',source_key=photos.line_source(before,1))
    class Store:
        def record(self,*args):return {'position-1':entry}
    monkeypatch.setattr(photos,'available',lambda *_:{'photo':{}})
    assert photos.remembered(Store(),'qa',before)=={'position-1':'photo'}
    assert not photos.remembered(Store(),'qa',after)
    entry.pop('source_key')
    assert not photos.remembered(Store(),'qa',after)
    entry['asset_id']=photos.NO_PHOTO
    assert photos.remembered(Store(),'qa',after)=={'position-1':photos.NO_PHOTO}


@pytest.mark.parametrize('editable',[[],['position-1']])
@pytest.mark.parametrize('change',[dict(variant='new'),dict(variant_id=7),dict(color='black'),dict(colour='black')])
def test_extra_variant_fields_prevent_automatic_original(editable,change):
    offer=example(**change)
    line=portal.snapshot(offer,1,editable)['lines'][0]
    assert 'product_image_id' not in (line['options'][0] if editable else line)


@pytest.mark.parametrize('extra', [dict(color='black'), dict(variant_id='new'), dict(description='Modell FC-8D')])
def test_additional_article_conflict_is_not_exported(extra):
    item=dict(id=111,title='Ajax TurretCam 8MP 2.8 mm weiß',unit_id=7,sales_price='12.00',**extra)
    catalog=portal.additional_catalog(dict(settings=dict(net_gross='NET',currency_code='EUR'),
                                            units=[dict(id=7,name='Stück')],articles=[item]))
    snapshot=portal.snapshot(example(),1,[],[catalog['111']])
    option=snapshot['lines'][-1]['options'][0]
    assert 'product_image_id' not in option and '_review_required' not in option
    assert snapshot['totals']['gross']=='119.00'


def test_no_new_match_for_loose_lens_description():
    assert portal.product_image('Ajax TurretCam weiß','8 MP 2.8 mm') is None
