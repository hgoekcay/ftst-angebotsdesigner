"""No data source other than a local synthetic plan, three dummy devices and a fourth control."""
import base64
import io
import json
import re
from pathlib import Path

import pytest
from PIL import Image, ImageDraw
from pypdf import PdfReader
import app as designer
import asset_library
import website_portal

ACCOUNT = 'test-119'
KEY = 'f'*32
PATH = '/materials/' + KEY + '/plan'
POINTS = [[1500,2500,11], [5000,2500,22], [8000,7500,33]]


def seed(directory):
    folder = directory/'images'
    folder.mkdir(exist_ok=True)
    image = Image.new('RGB', (1001,601), '#f7fafb')
    draw = ImageDraw.Draw(image)
    for rect in [(30,30,970,570),(30,30,310,290),(310,30,720,290),(30,290,530,570)]:
        draw.rectangle(rect, outline='#8098a3', width=5)
    for x,y in [(150,150),(500,150),(800,450),(580,390),(260,460)]:
        draw.ellipse((x-8,y-8,x+8,y+8),outline='#425361',width=2)
    draw.text((52,45),'TEST 119  /  A',fill='#1b2430')
    source=folder/(KEY+'.png')
    image.save(source)
    designer.offer_store().put_record(ACCOUNT,'image',KEY,dict(title='Testplan 119',category='Videoüberwachung'))
    return source


def dummy(self,oid):
    assert oid=='42'
    return dict(id=42,offer_number='TEST-42',status='OPEN',date='2026-12-28',validity_date='2099-12-31',
                total_net='300.00',total_gross='357.00',taxes=[dict(amount='57.00')],
                items=[dict(article_id=9100+i, title='TEST Kamera Nr. '+str(i),quantity=1,
                            unit='Stück',unit_price='100.00',total_net='100.00') for i in (11,22,33)])


@pytest.fixture
def lab(monkeypatch,tmp_path):
    import socket
    def offline(*unused):
        raise AssertionError('offline only')
    monkeypatch.setattr(socket.socket,'connect',offline)
    monkeypatch.setenv('BILLOMAT_ID',ACCOUNT)
    monkeypatch.setenv('BILLOMAT_API_KEY','dummy')
    monkeypatch.setenv('WEBSITE_PORTAL_ENABLED','false')
    monkeypatch.setattr(designer.BillomatClient,'get_full_offer',dummy)
    monkeypatch.setitem(designer.app.config,'FTST_DATA_DIR',tmp_path)
    monkeypatch.setattr(asset_library,'ASSETS',[r for r in asset_library.ASSETS if r[0]=='ftst-registered'])
    return designer.app.test_client(),seed(tmp_path)


def field(page,name):
    return re.search(r'name="'+name+r'" value="([^"]+)"',page.text)[1]


def post(client,page,points,action='save',url=PATH,**values):
    form=dict(csrf=field(page,'csrf'),points=json.dumps(points),action=action,selected=-1)
    return client.post(url,data={**form,**values})


def decoded(page):
    return json.loads(field(page,'points'))


def test_rotate_without_moving(lab):
    c,src=lab
    p=c.get(PATH)
    assert p.status_code==200
    r=post(c,p,POINTS,'adjust',selected=1,number=22,angle=90)
    assert r.status_code==200
    assert decoded(r)==[POINTS[0],[5000,2500,22,90],POINTS[2]]


def test_load_saved_variant(lab):
    c,src=lab
    assert post(c,c.get(PATH),POINTS).status_code==302
    key,=designer.offer_store().records(ACCOUNT,'plan_reference')
    target='/materials/'+key+'/plan'
    assert target in c.get('/materials').text
    fresh=designer.app.test_client().get(target)
    assert fresh.status_code==200 and decoded(fresh)==POINTS


def test_capture_does_not_silently_drop_angle(lab):
    c,src=lab
    p=c.get(PATH)
    r=post(c,p,[],'set',x=1500,y=2500,number=11,angle=90)
    assert r.status_code==200
    assert decoded(r)==[[1500,2500,11,90]]


def test_source_changed(lab):
    c,src=lab
    p=c.get(PATH)
    Image.new('RGB',(180,120),'blue').save(src)
    assert post(c,p,POINTS).status_code in (403,409)
    assert not designer.offer_store().records(ACCOUNT,'plan_reference')


def test_three_cameras_and_pdf(lab):
    c,src=lab
    before=src.read_bytes()
    store=designer.offer_store()
    assert PATH in c.get('/materials').text
    page=c.get(PATH)
    points=[]
    for x,y,n in POINTS:
        page=post(c,page,points,'set',x=x,y=y,number=n)
        points.append([x,y,n])
        assert decoded(page)==points
    # Changing direction ignores any supplied click coordinates.
    page=post(c,page,points,'adjust',selected=1,number=22,angle=90,x=9999,y=8000)
    points[1]=[5000,2500,22,90]
    assert decoded(page)==points
    page=post(c,page,points,'set',selected=1,number=22,angle=90,x=5800,y=6500)
    points[1]=[5800,6500,22,90]
    assert decoded(page)==points
    preview=base64.b64decode(re.search(r'data:image/png;base64,([^"]+)',page.text)[1])
    assert post(c,page,points).status_code==302
    plan,=store.records(ACCOUNT,'plan_reference')
    # A new client, session and SQLite connection, keyed to the saved variant.
    c=designer.app.test_client()
    url='/materials/'+plan+'/plan'
    reopened=c.get(url)
    assert decoded(reopened)==points
    assert c.get('/materials/'+plan).data==preview
    annotated=Image.open(io.BytesIO(preview))
    for x,y in [(150,150),(580,390),(800,450)]:
        assert annotated.getpixel((x,y))[:3]==(171,23,44)
    for box in ((410,80,650,220),(185,390,380,550)):
        assert annotated.crop(box).tobytes()==Image.open(src).crop(box).tobytes()
    assert c.post('/offer/42/references',data={'images':[plan]}).status_code==302
    with designer.app.test_request_context():
        offer=designer.get_offer('42')
    assert offer['reference_image_ids']==[plan]
    assert 'plan_editor' not in offer['reference_images'][0]
    ds,files=website_portal.approved_images(offer)
    assert files=={'reference-1':preview}
    assert 'plan_editor' not in json.dumps(ds)
    pdf=c.get('/offer/42/pdf')
    assert pdf.status_code==200 and pdf.mimetype=='application/pdf'
    pages=PdfReader(io.BytesIO(pdf.data)).pages
    text=' '.join(p.extract_text() for p in pages)
    assert '357,00' in text and all('TEST Kamera Nr. '+str(n) in text for n in (11,22,33))
    assert 'geplante Kamerapositionen' in text and KEY not in text
    assert 'Ohne rote Kante' in pages[3].extract_text()
    photo,=[im.image for p in pages for im in p.images if im.image.size==(1001,601)]
    for x,y in [(150,150),(580,390),(800,450)]:
        r,g,b=photo.getpixel((x,y))[:3]
        assert r>g+45 and r>b+45
    # Save an independent edited copy. The PDF selection must stay pinned to the first image.
    other=post(c,reopened,points,'remove',url=url,selected=1)
    assert decoded(other)==[points[0],points[2]]
    assert post(c,other,decoded(other),url=url).status_code==302
    assert len(store.records(ACCOUNT,'plan_reference'))==2
    assert c.get('/materials/'+plan).data==preview
    assert decoded(c.get(url))==points
    assert src.read_bytes()==before
    assert store.record(ACCOUNT,'offer_images','42')['ids']==[plan]
    assert not store.record(ACCOUNT,'offer_images','43')
    import os
    if os.getenv('CAMERA_TEST_OUTPUT'):
        folder=Path(os.environ['CAMERA_TEST_OUTPUT'])
        for file,blob in [('TEST-Plan.pdf',pdf.data),('Testplan.png',preview)]:
            (folder/file).write_bytes(blob)


@pytest.mark.parametrize('angle',range(0,360,45))
def test_badge_rotates_around_fixed_origin(lab,angle):
    c,src=lab
    result=post(c,c.get(PATH),[],'set',x=5000,y=5000,number=999,angle=angle)
    assert decoded(result)==[[5000,5000,999,angle]]
    preview=Image.open(io.BytesIO(base64.b64decode(re.search(r'data:image/png;base64,([^"]+)',result.text)[1])))
    assert preview.getpixel((500,300))[:3]==(171,23,44)
    import math
    a=math.radians(angle)
    x,y=round(525+16.38*math.cos(a)),round(300+16.38*math.sin(a))
    assert preview.getpixel((x,y))[:3]==(171,23,44)


@pytest.mark.parametrize('bad',[
    [[1,2,22],[3,4,22,90]], [[1,2,0]], [[1,2,1000]], [[1,2,True]],
    [[1,2,1,False]], [[1,2,1,-45]], [[1,2,2,360]], [[1,2,3,46]],
    [[-1,0,1]], [[2,10001,1]], [[3.4,1,2]], [[5,6,1],[5,6,2]],
    [[1,2,1,90,50]], [[i,0,i+1] for i in range(65)]])
def test_reject_invalid_data(lab,bad):
    c,src=lab
    assert post(c,c.get(PATH),bad).status_code==400
    assert not designer.offer_store().records(ACCOUNT,'plan_reference')


def test_guard_old_plans_and_missing_source(lab,monkeypatch):
    c,src=lab
    store=designer.offer_store()
    p=c.get(PATH)
    assert post(c,p,POINTS,csrf='invalid').status_code==403
    assert post(c,p,POINTS).status_code==302
    key,=store.records(ACCOUNT,'plan_reference')
    url='/materials/'+key+'/plan'
    assert post(c,p,POINTS,url=url).status_code==403
    old='e'*32
    (src.parent/(old+'.png')).write_bytes(src.read_bytes())
    store.put_record(ACCOUNT,'plan_reference',old,dict(title='TEST Bestand',category='Kombination'))
    assert c.get('/materials/'+old+'/plan').status_code==404
    assert c.get('/materials/'+old).status_code==200
    monkeypatch.setenv('BILLOMAT_ID','other-qa')
    assert c.get(url).status_code==404 and c.get(PATH).status_code==404
    monkeypatch.setenv('BILLOMAT_ID',ACCOUNT)
    Image.new('RGB',(1001,601),'blue').save(src)
    assert c.get(url).status_code==409
    assert c.get('/materials/'+key).status_code==200


def test_storage_error_keeps_original(lab,monkeypatch):
    c,src=lab
    store=designer.offer_store()
    before=src.read_bytes()
    def reject(*args):
        from storage import StorageError
        raise StorageError('TEST')
    monkeypatch.setattr(type(store),'put_record',reject)
    assert post(c,c.get(PATH),POINTS).status_code==503
    assert list(src.parent.iterdir())==[src] and src.read_bytes()==before


def test_ingress_restriction_is_unchanged(lab,monkeypatch):
    c,src=lab
    monkeypatch.setenv('FTST_REQUIRE_INGRESS','1')
    assert c.get(PATH).status_code==403


def test_edge_labels_and_near_duplicates(lab):
    c,src=lab
    page=c.get(PATH)
    overlap=[[3000,4000,11],[3001,4001,22]]
    assert post(c,page,overlap).status_code==400
    corners=[[0,0,11],[10000,0,22,0],[0,10000,33,180],[10000,10000,44,270]]
    assert post(c,page,corners).status_code==302
    key,=designer.offer_store().records(ACCOUNT,'plan_reference')
    img=Image.open(io.BytesIO(c.get('/materials/'+key).data))
    for x,y in [(0,0),(1000,0),(0,600),(1000,600)]:
        assert img.getpixel((x,y))==(171,23,44)


def test_reindex_and_renumber(lab):
    c,src=lab
    page=c.get(PATH)
    page=post(c,page,POINTS,'remove',selected=0)
    page=post(c,page,decoded(page),'adjust',selected=1,angle=0,number=101)
    assert decoded(page)==[POINTS[1],[8000,7500,101,0]]
    assert post(c,page,decoded(page),'adjust',selected=1,angle=0,number=22).status_code==400


def test_legacy_and_mixed_grid(lab):
    c,src=lab
    assert post(c,c.get(PATH),POINTS).status_code==302
    store=designer.offer_store()
    new,=store.records(ACCOUNT,'plan_reference')
    old='e'*32
    (src.parent/(old+'.png')).write_bytes(src.read_bytes())
    store.put_record(ACCOUNT,'plan_reference',old,dict(title='TEST Bestand',category='Kombination'))
    for selected in [[old],[old,new]]:
        assert c.post('/offer/42/references',data={'images':selected}).status_code==302
        pdf=c.get('/offer/42/pdf')
        assert pdf.status_code==200
        t=' '.join(page.extract_text() for page in PdfReader(io.BytesIO(pdf.data)).pages)
        assert 'Sicherheitstechnik in der Praxis.' in t and 'TEST Bestand' in t
        assert 'Ohne rote Kante' not in t
