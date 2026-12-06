import pytest
from portal_product_photos import recorder_title, add_recorder_example


@pytest.mark.parametrize("title", [
    "8 Kanal 5MP Rekorder", "Aufzeichnungsgerät 8  NVR POE", "Netzwerk Rekorder 64 Kanäle",
    "8 Rekorder XVI bis 8MP", "Aufzeichnungsgerät 16 Kanal mit KI", "FN-64 Pro", "FR-8X",
    "NVR", "DVR", "XVR", "8-Kanal-NVR", "Ajax NVR (8-ch)", "NVR HDC (16-ch)",
    "Ajax NVR DC (16-ch)", "Ajax NVR H2D16PAC (16-ch)", "NVR H2DAC (8-ch)",
    "NVR H2D8PAC (16-ch)", "NVR HAC (8-ch)", "NVR H2D8PAC (8-ch)",
])
def test_recorder(title):
    assert recorder_title(title)


@pytest.mark.parametrize("title", [
    "NVR HDD", "NVR-Netzteil", "DVR Halterung", "DVR-Kamera", "Einrichtung NVR",
    "NVR (8-ch) Zubehör", "FN-16 Festplatte", "Ajax MotionCam", "Kamera für Rekorder",
    "Wartung NVR", "NVR (8-ch) Netzteil",
])
def test_non_recorder(title):
    assert not recorder_title(title)


@pytest.fixture
def local_picture(tmp_path):
    from PIL import Image
    path = tmp_path / 'rekorder-beispiel.png'
    Image.new('RGB', (640, 323), 'gray').save(path)
    return path


def test_shared_frozen_picture_for_recorder_options_only(local_picture):
    variants = [dict(title="Ajax NVR (8-ch)"), dict(title="NVR DC (16-ch)"),
                dict(title="HDD"), dict(title="XVR", product_photo_id="product-1")]
    fixed = dict(title="FN-16", editable=False, product_image_id="ftst-fn-16")
    lines = [fixed, dict(editable=True, options=variants)]
    photos = [dict(id="product-1", caption="Geprüftes Foto")]
    payload = {"product-1": b"test"}
    add_recorder_example(dict(lines=lines), photos, payload, local_picture)
    assert list(payload) == ["product-1", "product-2"]
    assert "product_image_id" not in fixed
    for target in [fixed, *variants[:2]]:
        assert target["product_photo_id"] == "product-2"
        assert target["product_image_note"] == "Beispielabbildung"
    assert variants[2:] == [dict(title="HDD"), dict(title="XVR", product_photo_id="product-1")]


def test_example_budget_fails_before_worker_or_snapshot_change(local_picture):
    photos = [dict(id=f"product-{n}", caption="Produktfoto") for n in range(1, 31)]
    target = dict(title="NVR", editable=False)
    with pytest.raises(ValueError, match="höchstens 29"):
        add_recorder_example(dict(lines=[target]), photos, {}, local_picture)
    assert len(photos) == 30 and "product_photo_id" not in target
    photos.pop()
    add_recorder_example(dict(lines=[target]), photos, {}, local_picture)
    assert len(photos) == 30 and target["product_photo_id"] == "product-30"


@pytest.mark.parametrize("kind", ["SERVICE", "LOCATION", "STANDORT"])
def test_non_product_type_ignores_recorder_title(kind, tmp_path):
    from portal_product_photos import apply
    from storage import OfferStore
    offer = dict(items=[dict(title="Rekorder", type=kind)])
    snap = dict(lines=[dict(id="position-1", title="Rekorder", editable=False)])
    store = OfferStore(str(tmp_path))
    assert apply(store, "qa", offer, snap, {}, lambda title: False) == ({}, {})
    assert "product_images" not in snap
    with pytest.raises(ValueError, match="Gerätepositionen"):
        apply(store, "qa", offer, snap, {"position-1": "photo"}, lambda title: False)

def test_missing_private_photo_removes_catalog_image(tmp_path):
    entries = [dict(title='FN-16', editable=False, product_image_id='ftst-fn-16')]
    payload = {}
    add_recorder_example(dict(lines=entries), [], payload, tmp_path/'missing.png')
    assert entries == [dict(title='FN-16', editable=False)]
    assert payload == {}


def test_packaged_example_respects_opt_out_and_private_image(tmp_path):
    from portal_product_photos import apply, recorder_display_file, recorder_file
    from storage import OfferStore
    store = OfferStore(str(tmp_path))
    offer = dict(items=[dict(title='NVR'), dict(title='Rekorder'), dict(title='NVR-Netzteil')])
    snap = dict(lines=[dict(id='position-'+str(n), editable=False, title=item['title'])
                       for n, item in enumerate(offer['items'], 1)])
    payload, _ = apply(store, 'qa', offer, snap, {'position-2': '@none'}, lambda title: False)
    assert snap['lines'][0]['product_image_note'] == 'Beispielabbildung'
    assert payload and all('product_photo_id' not in line for line in snap['lines'][1:])
    assert recorder_display_file(store).name == 'rekorder.png'
    recorder_file(store).touch()
    assert recorder_display_file(store) == recorder_file(store)
