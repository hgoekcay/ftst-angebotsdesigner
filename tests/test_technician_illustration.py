from portal_product_photos import illustration


def test_technician_examples_require_an_exact_service_title():
    for title in ('Dienstleistung Techniker', 'Dienstleistung System-Techniker', 'Montageleistung',
                  'IT Dienstleistung Stunde', 'Montage der Videoüberwachung'):
        assert illustration(title) == 'techniker'
    for title in ('Montagebox', 'Techniker-Werkzeug', 'Installation Kit', 'Anfahrt', 'Funk-Außensirene'):
        assert illustration(title) is None
