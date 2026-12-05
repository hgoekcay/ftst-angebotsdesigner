import io
import re

import pytest
from PIL import Image


@pytest.fixture
def upload(tmp_path, monkeypatch):
    import app as designer
    monkeypatch.setitem(designer.app.config, 'FTST_DATA_DIR', tmp_path)
    monkeypatch.setenv('FTST_REQUIRE_INGRESS', '1')
    client = designer.app.test_client()
    peer = {'REMOTE_ADDR': '172.30.32.2'}
    page = client.get('/materials', environ_overrides=peer)
    nonce = re.search(rb'name="csrf" value="([^"]+)"[^<]*><label>Freigegebenes', page.data)[1].decode()
    def post(data, origin='https://example.invalid', site='same-origin', csrf=nonce, remote=peer):
        headers = {'X-Forwarded-Host': 'example.invalid', 'Sec-Fetch-Site': site}
        if origin is not None:
            headers['Origin'] = origin
        return client.post('/materials/recorder-example', headers=headers, environ_overrides=remote,
                           data={'csrf': csrf, 'image': (io.BytesIO(data), '../fake.jpg')})
    return post, tmp_path / 'rekorder-beispiel.png'


def picture(fmt):
    out = io.BytesIO()
    Image.new('RGB', (31, 17), 'blue').save(out, fmt)
    return out.getvalue()


@pytest.mark.parametrize('fmt', ['PNG', 'JPEG', 'WEBP'])
def test_normalized_and_no_replace(upload, fmt):
    post, path = upload
    assert post(picture(fmt)).status_code == 302
    before = path.read_bytes()
    with Image.open(path) as image:
        assert image.format == 'PNG' and image.size == (31, 17)
    assert post(picture('PNG')).status_code == 409
    assert path.read_bytes() == before


@pytest.mark.parametrize('kwargs', [
    {'origin': None}, {'origin': 'null'}, {'origin': 'https://other.invalid'},
    {'site': 'cross-site'}, {'csrf': ''}, {'csrf': 'invalid'},
    {'remote': {'REMOTE_ADDR': '127.0.0.1'}},
])
def test_rejected_context(upload, kwargs):
    post, path = upload
    assert post(b'invalid', **kwargs).status_code == 403
    assert not path.exists()


@pytest.mark.parametrize('data,code', [(b'not an image', 400), (picture('GIF'), 400),
                                       (b'x' * (12 * 1024 * 1024 + 1), 413)])
def test_rejected_image(upload, data, code):
    post, path = upload
    assert post(data).status_code == code
    assert not path.exists()


def test_oversized_dimensions(upload):
    post, path = upload
    content = io.BytesIO()
    Image.new('1', (5001, 5000)).save(content, 'PNG')
    response = post(content.getvalue())
    assert response.status_code == 400
    assert not path.exists()
