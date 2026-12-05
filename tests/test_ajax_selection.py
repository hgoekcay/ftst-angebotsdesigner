import json
import re
import app as designer
import ajax_selection
from materials import account
from test_persistence import isolated_storage


def test_internal_ajax_selection_filters_without_mutating_or_crossing_variants(tmp_path, monkeypatch):
    data = tmp_path / 'manufacturer.json'
    data.write_text(json.dumps({'products': [
        dict(name='TestCam (8 Mp/4 mm)', category='Video', variants=['Weiß', 'Schwarz'], source='https://ajax.systems/de/'),
        dict(name='TestCam (5 Mp/4 mm)', category='Video', variants=['Weiß'], source='https://example.org'),
    ]}))
    monkeypatch.setattr(ajax_selection, 'MANUFACTURER_FILE', data)
    client = designer.app.test_client()
    project = client.post('/projects', data={'title': 'Test Ajax', 'notes': 'Kamera'}).headers['Location']
    key = project.rsplit('/', 1)[1]
    store = designer.offer_store()
    shared = {'data': {'articles': [
        dict(id='8', title='Ajax TestCam (8 Mp/4 mm) weiß', article_number='TEST-8', type='PRODUCT'),
        dict(id='5', title='Ajax TestCam (5 Mp/4 mm) weiß', article_number='TEST-S', type='SERVICE'),
    ]}, 'at': 'Test'}
    store.put_record(account(), 'catalog', 'shared', shared)
    assert project + '/quote/ajax' in client.get(project + '/quote').text
    page = client.get(project + '/quote/ajax', query_string={'q': 'TEST-8'}).text
    assert '1 Modell gefunden' in page and 'Weiß · TEST-8' in page and 'Schwarz · Auf Anfrage' in page
    page = client.get(project + '/quote/ajax', query_string={'q': '5 Mp'}).text
    assert 'Weiß · Auf Anfrage' in page and 'TEST-8' not in page and 'example.org' not in page
    assert client.post(project + '/quote/ajax').status_code == 403
    csrf = re.search(r'name="csrf" value="([^"]+)"', page)[1]
    url = project + '/quote/ajax'
    payload = dict(action='add', csrf=csrf, name='TestCam (5 Mp/4 mm)', variant='Weiß')
    assert client.post(url, data=dict(payload, variant='Blau')).status_code == 400
    for _ in range(2):
        assert client.post(url, data=payload).status_code == 303
    saved = store.record(account(), 'ajax_inquiry_shortlist', key)['entries']
    assert saved == [dict(name=payload['name'], variant='Weiß', model='')]
    assert client.post(url, data=dict(payload, action='remove')).status_code == 303
    assert store.record(account(), 'ajax_inquiry_shortlist', key) == {'entries': []}
    assert client.get('/projects/missing/quote/ajax').status_code == 404
    assert store.record(account(), 'quote', key) is None
    assert store.record(account(), 'catalog', 'shared') == shared
