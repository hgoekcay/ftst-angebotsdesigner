import base64
import io
import json
import re

from PIL import Image
from pypdf import PdfReader
import app as designer
import materials
from website_portal import approved_images
from reference_selection import suggest


def test_manual_plan_variant(tmp_path, monkeypatch):
    monkeypatch.setenv('BILLOMAT_ID', 'plan-qa')
    monkeypatch.setitem(designer.app.config, 'FTST_DATA_DIR', tmp_path)
    store = designer.offer_store()
    path = tmp_path / 'images'
    path.mkdir(exist_ok=True)
    source = path / ('a'*32 + '.png')
    image = Image.new('RGB', (800, 480), 'white')
    from PIL import ImageDraw
    draw = ImageDraw.Draw(image)
    for number, x in enumerate([100, 250, 400, 600], 1):
        draw.text((x, 240), str(number), fill='black')
    image.save(source)
    before = source.read_bytes()
    store.put_record('plan-qa', 'image', source.stem, {'title':'QA Raster', 'category':'Videoüberwachung'})
    client = designer.app.test_client()
    url = '/materials/' + source.stem + '/plan'
    assert url in client.get('/materials').text
    page = client.get(url)
    token = re.search('name="csrf" value="([^"]+)"',page.text)[1]
    points = []
    def post(action, selected=-1, x=0, label='', csrf=token):
        return client.post(url, data=dict(action=action, points=json.dumps(points), selected=selected, x=x, y=5000, number=label, csrf=csrf))
    assert post('save', csrf='invalid').status_code == 403
    for x, label in [(1250,1),(3125,2),(5000,3)]:
        response = post('set', x=x, label=label)
        assert response.status_code == 200
        points.append([x,5000,label])
    assert post('set', x=7000, label=2).status_code == 400
    assert post('set', 1, 3200, 2).status_code == 200
    points[1][0]=3200
    assert post('remove',1).status_code == 200
    points.pop(1)
    preview=post('set', x=3125,label=2)
    points.append([3125,5000,2])
    assert re.search('name="points" value="([^"]+)"',preview.text)
    expected=base64.b64decode(re.search('src="data:image/png;base64,([^"]+)"',preview.text)[1])
    assert post('save').status_code==302
    assert source.read_bytes()==before
    key,=store.records('plan-qa','plan_reference')
    assert key not in store.records('plan-qa','image')
    records=materials.catalog(store,'plan-qa')
    variant=path/(key+'.png')
    assert variant.read_bytes()==expected
    with Image.open(variant) as actual:
        assert actual.crop((550,150,750,350)).tobytes()==image.crop((550,150,750,350)).tobytes()
        for x in [100,250,400]:
            assert actual.crop((x-4,230,x+24,255)).tobytes()!=image.crop((x-4,230,x+24,255)).tobytes()
    assert key not in suggest(records,'Videoüberwachung')
    raw={'id':'42','offer_type':'Videoüberwachung','offer_number':'TEST-42','items':[]}
    assert key not in materials.enrich(raw.copy(),store)['reference_image_ids']
    store.put_record('plan-qa','offer_images','42',{'mode':'manual','ids':[key]})
    offer=materials.enrich(raw.copy(),store)
    assert list(approved_images(offer)[1].values())==[expected]
    monkeypatch.setattr(designer,'get_offer',lambda oid:offer)
    result=client.get('/offer/42/pdf')
    assert result.status_code==200
    pages=PdfReader(io.BytesIO(result.data)).pages
    assert any('geplante Kamerapositionen' in p.extract_text() for p in pages)
    assert any(pic.image.size==(800,480) for p in pages for pic in p.images)
