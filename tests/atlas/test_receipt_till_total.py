"""Use synthetic OCR output to check conservative receipt total suggestions."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / 'ftst_atlas'))
from bookkeeping import _extract_image  # noqa: E402


@pytest.mark.parametrize(('lines', 'expected'), [
    ('SUMME EUR 52,80', '52.80'),
    ('SUMME: 1.052,80 €', '1052.80'),
    ('SUMME 52,80', None),
    ('ZWISCHENSUMME EUR 52,80', None),
    ('SUMME EUR 52,80\nBrutto: 53,80 EUR', None),
    ('SUMME 52,80 EUR\nSUMME 54,80 EUR', None),
    ('SUMME EUR 52,80\nCurrency: USD', None),
    ('SUMME EUR 52,80 bezahlt', None),
])
def test_till_total_requires_one_unambiguous_eur_line(tmp_path, monkeypatch, lines, expected):
    image = tmp_path / 'fixture.jpg'
    monkeypatch.setattr('bookkeeping.subprocess.run',
                        lambda *_, **__: (tmp_path / 'scan.txt').write_text(lines, encoding='utf-8'))
    fields, _ = _extract_image(image)
    assert fields.get('gross') == expected
    if expected:
        assert fields['currency'] == 'EUR'
