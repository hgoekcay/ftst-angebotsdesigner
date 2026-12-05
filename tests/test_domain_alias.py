from copy import deepcopy
from io import BytesIO
from uuid import uuid4
import html
import re
import pytest
from flask import Flask
from storage import OfferStore
import website_portal as wp
from test_website_portal import offer
OLD='https://backend.example'
NEW='https://offers.example'

def test_default_preserves_original_interface():
    assert wp.customer_link_origin('https://portal.example')==''
    pid=str(uuid4())
    result={'customer_url':OLD+'/angebot/'+pid+'#'+'X'*43}
    assert wp.customer_link_for_storage(result,pid,OLD) is result
    result['customer_url'] = OLD+'/angebot/'+pid+'?legacy=1#'+'X'*43
    assert wp.customer_link_for_storage(result,pid,OLD) is result

@pytest.mark.parametrize('backend,alias',[
    (OLD,'https://127.0.0.1'),(OLD,'http://offers.example'),
    (OLD,NEW+'/extra'),(OLD,NEW+'?added=1'),(OLD,NEW+'#x'),
    (OLD,'https://user@offers.example'),('https://backend.example/path',NEW)
])
def test_only_verified_pair_allowed(backend,alias):
    with pytest.raises(ValueError):
        wp.customer_link_origin(backend,alias)

@pytest.mark.parametrize('change',[
    lambda u:u.replace(OLD,'https://outside.example'),
    lambda u:u.replace('/angebot/','/unexpected/'),
    lambda u:u.replace('#','?other=1#'),
    lambda u:u+'X',
    lambda u:'\n'+u,
    lambda u:u.replace('https://','http://'),
])
def test_alias_never_rewrites_unvalidated_result(change):
    pid=str(uuid4()); original={'customer_url':change(OLD+'/angebot/'+pid+'#'+'X'*43)}
    with pytest.raises(ValueError,match='Unerwarteter Kundenlink'):
        wp.customer_link_for_storage(original,pid,OLD,NEW)

def test_flask_alias_only_on_new_links_and_backend_stays_same(tmp_path,monkeypatch):
    monkeypatch.setenv('WEBSITE_PORTAL_ENABLED','true')
    monkeypatch.setenv('WEBSITE_PORTAL_URL',OLD)
    monkeypatch.setenv('BILLOMAT_ID','test')
    calls=[]
    class Transport:
        def publish(self, *args, **kwargs):
            calls.append(('publish',)); return {'proposal_id':str(uuid4())}
        def create_link(self,pid):
            calls.append(('link',pid))
            return dict(customer_url=OLD+'/angebot/'+pid+'#'+'x'*43,
                        link_id='a'*64, expires_at='2099-01-01T00:00:00Z')
        def revoke(self, link_id):
            calls.append(('revoke',link_id))
        def responses(self, after):
            calls.append(('responses',after));return dict(responses=[],next_cursor=after)
    transport=Transport()
    def fake():
        assert wp.os.getenv('WEBSITE_PORTAL_URL')==OLD
        return transport
    monkeypatch.setattr(wp,'client',fake)
    monkeypatch.setattr(wp,'read_catalog',lambda:{})
    app=Flask(__name__);app.secret_key='dummy'
    store=OfferStore(tmp_path)
    def data(oid): return {**deepcopy(offer()),'id':int(oid)}
    wp.register(app,lambda title,body:body,lambda path:'/'+path,html.escape,lambda:store,data,
                lambda o:BytesIO(b'%PDF-1.7 synthetic'))
    c=app.test_client()
    def publish(oid):
        page=c.get('/offer/'+oid+'/portal').text
        token=re.search(r'name="csrf" value="([^"]+)"',page)[1]
        return c.post('/offer/'+oid+'/portal',data=dict(csrf=token,account='test',approved='yes',digest=wp.fingerprint(data(oid))))
    monkeypatch.delenv('WEBSITE_PORTAL_CUSTOMER_URL',raising=False)
    assert publish('42').status_code==302
    old=store.record('test',wp.KIND,'42')
    assert old['link']['customer_url'].startswith(OLD+'/angebot/')
    monkeypatch.setenv('WEBSITE_PORTAL_CUSTOMER_URL','https://invalid.example/query?x')
    before=len(calls)
    assert publish('43').status_code==422 and len(calls)==before
    monkeypatch.setenv('WEBSITE_PORTAL_CUSTOMER_URL',NEW+'/')
    assert publish('43').status_code==302
    new=store.record('test',wp.KIND,'43')
    assert new['link']['customer_url']==NEW+'/angebot/'+new['proposal_id']+'#'+'x'*43
    assert wp.attach(store,'test',data('42'))['customer_portal_url']==old['link']['customer_url']
    wp.synchronize(store,'test',lambda _:None)
    assert calls[-1]==('responses',0)

    monkeypatch.setenv('WEBSITE_PORTAL_CUSTOMER_URL', '')
    assert publish('44').status_code == 302
    assert store.record('test', wp.KIND, '44')['link']['customer_url'].startswith(OLD + '/angebot/')
    assert wp.attach(store, 'test', data('43'))['customer_portal_url'] == new['link']['customer_url']
