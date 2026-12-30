from copy import deepcopy
from datetime import date, timedelta
import html
import re
import subprocess
from uuid import uuid4

from PIL import Image
from flask import Flask
import pytest

import app as designer
import portal_product_photos as photos
import website_portal as portal
from storage import OfferStore


def test_three_approved_articles_in_two_new_offers(tmp_path, monkeypatch):
    monkeypatch.setenv('BILLOMAT_ID', 'qa')
    monkeypatch.setenv('FTST_REQUIRE_INGRESS', '1')
    monkeypatch.setenv('WEBSITE_PORTAL_URL', 'https://portal.example')
    monkeypatch.setenv('WEBSITE_PORTAL_ENABLED', 'true')
    monkeypatch.setitem(designer.app.config, 'FTST_DATA_DIR', tmp_path)
    monkeypatch.setattr(portal, 'read_catalog', lambda: {})
    store = OfferStore(tmp_path)
    folder = tmp_path / 'images'
    folder.mkdir()
    items = []
    admin = designer.app.test_client()
    peer = {'REMOTE_ADDR':'172.30.32.2'}
    for n, name in enumerate(['DoorProtect Plus', 'MotionProtect', 'KeyPad Outdoor'], 1):
        key = f'{n:032x}'
        title = 'TEST '+name+' weiß'
        item = dict(article_id=str(900+n), title=title, description='QA', unit='Stück',
                    quantity=1, unit_price='10.00', total_net='10.00')
        items.append(item)
        Image.new('RGB', (70+n,90+n), ['red','green','blue'][n-1]).save(folder/(key+'.png'))
        store.put_record('qa','image',key,dict(title=key, category='Rauchmeldeanlage', description=''))
        path = '/materials/'+key+'/edit'
        headers = {'X-Remote-User-Groups':'system-admin'}
        page = admin.get(path, headers=headers, environ_overrides=peer)
        assert b'Artikelfreigabe' in page.data or b'Artikelbild' in page.data
        data = dict(csrf=re.search(r'name="csrf" value="([^"]+)"',page.text)[1],account='qa',
                    article_action='approve',article_id=item['article_id'], article_title=title,
                    article_description='QA',title=key,category='Rauchmeldeanlage',description='')
        assert 'Artikelbild für neue Angebotsrevisionen' not in admin.get(path, environ_overrides=peer).text
        for invalid in [dict(csrf=''), dict(csrf='invalid'), dict(account='other')]:
            assert admin.post(path, data=dict(data, **invalid), headers=headers, environ_overrides=peer).status_code == 400
        assert 'article_approval' not in store.record('qa', 'image', key)
        assert admin.post(path, data=data, environ_overrides=peer).status_code==403
        assert admin.post(path,data=data,headers=headers,environ_overrides=peer).status_code==302
    def offer(oid):
        return designer.normalize(dict(id=oid,offer_number='TEST-'+oid,
                date=str(date.today()),validity_date=str(date.today()+timedelta(days=7)),
                status='OPEN',total_net='30.00',total_gross='35.70',client={'name':'QA'},items=items))
    captured=[]
    class Transport:
        def publish(self,s,pdf,images,product_images):
            captured.append((s,pdf,product_images))
            return {'proposal_id':str(uuid4())}
        def create_link(self,pid):
            return dict(customer_url='https://portal.example/angebot/'+pid+'#'+'x'*43)
    monkeypatch.setattr(portal,'client',Transport)
    server=Flask('fixture')
    server.secret_key='local-qa'
    portal.register(server,lambda title,body:body,lambda p:'/'+p,html.escape,lambda:store,offer,designer.make_pdf)
    browser=server.test_client()
    for oid in ['41','42']:
        path='/offer/'+oid+'/portal'
        page=browser.get(path)
        defaults=re.findall(r'<option value="(@article:[^"]+)" selected>',page.text)
        assert defaults==[f'@article:{1:032x}',f'@article:{2:032x}',f'@article:{3:032x}']
        form={f'product_photo:position-{n}':v for n,v in enumerate(defaults,1)}
        if oid=='42':
            form.update({'product_photo:position-1':'@none','product_photo:position-2':f'{1:032x}'})
        form.update(csrf=re.search(r'name="csrf" value="([^"]+)"',page.text)[1],
                    account='qa',approved='yes',digest=re.search(r'name="digest" value="([^"]+)"',page.text)[1],editable='position-1')
        assert browser.post(path,data=form).status_code==302
        s,pdf,parts=captured[-1]
        assert s['totals']['gross']=='35.70'
        sizes=[(71,91),(72,92),(73,93)]
        report=subprocess.run(['pdfimages','-list','-'],input=pdf,capture_output=True,check=True).stdout.splitlines()
        embedded={(int(w[3]),int(w[4])) for row in report if (w:=row.split()) and w[0].isdigit()}
        assert set(sizes)&embedded==(set(sizes) if oid=='41' else {sizes[0],sizes[2]})
        assert len(parts)==(3 if oid=='41' else 2)
        first=s['lines'][0]['options'][0]
        assert ('product_photo_id' in first)==(oid=='41')
        if oid=='42':assert photos.remembered(store,'qa',offer(oid))['position-1']=='@none'
    images=photos.available(store,'qa')
    original=offer('43')
    for field,value in [('article_id','999'),('title','TEST DoorProtect Plus schwarz'),('variant','black')]:
        other=deepcopy(items)
        other[0][field]=value
        assert 'position-1' not in photos.article_defaults(images,designer.normalize({'items':other}))
    assert not photos.article_defaults(photos.available(store,'other'),original)
    test_snapshot = portal.snapshot(original, 1, ['position-1'])
    line = test_snapshot['lines'][0]
    line['options'].append(dict(id='synthetic-alternative', title='Andere Variante'))
    photos.apply(store, 'qa', original, test_snapshot, {'position-1': f'@article:{1:032x}'}, lambda _: False)
    assert 'product_photo_id' in line['options'][0]
    assert 'product_photo_id' not in line['options'][-1]
    archived_id = store.record('qa', portal.KIND, '41')['proposal_id']
    old = store.record('qa', 'website_portal_revision', archived_id)
    assert len(old['pdf_photo_data']) == 3
    edit_path = '/materials/' + f'{1:032x}' + '/edit'
    approved_page = admin.get(edit_path, headers=headers, environ_overrides=peer)
    assert 'Artikelfreigabe entfernen' in approved_page.text
    assert 'TEST DoorProtect Plus weiß' in approved_page.text
    remove = dict(data, article_action='remove', title='QA',
                  csrf=re.search(r'name="csrf" value="([^"]+)"', approved_page.text)[1])
    assert admin.post(edit_path, data=remove, headers=headers, environ_overrides=peer).status_code == 302
    assert 'Artikelfreigabe entfernen' not in admin.get(edit_path, headers=headers, environ_overrides=peer).text
    assert 'position-1' not in photos.article_defaults(photos.available(store,'qa'),original)
    with pytest.raises(ValueError,match='Artikelfreigabe'):
        photos.apply(store,'qa',original,portal.snapshot(original,1,[]),{'position-1':f'@article:{1:032x}'},lambda _:False)
    assert store.record('qa', 'website_portal_revision', archived_id) == old
