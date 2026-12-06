from datetime import datetime, timezone
from uuid import uuid4
import pytest

import offer_delivery as delivery
import website_portal as portal
from storage import OfferStore
from test_website_portal import offer


def link():
    return 'https://portal.example/angebot/' + str(uuid4()) + '#' + 't' * 43


@pytest.fixture
def fixed_clock(monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 10, 20, 10, tzinfo=timezone.utc).astimezone(tz)
    monkeypatch.setattr(delivery, 'datetime', Clock)
    monkeypatch.setattr(portal, 'datetime', Clock)
    monkeypatch.setenv('WEBSITE_PORTAL_ENABLED', 'true')


def saved_offer(tmp_path, expires, *, revoked=False, bounds=True):
    o = offer()
    url = link()
    saved = dict(source_digest=portal.fingerprint(o), revoked=revoked,
                 link=dict(customer_url=url, expires_at=expires))
    if bounds:
        saved.update(link_request_started_at='2026-10-19T10:00:00Z',
                     link_request_finished_at='2026-10-19T10:00:01Z')
    store = OfferStore(tmp_path)
    store.put_record('qa', portal.KIND, '42', saved)
    return portal.attach(store, 'qa', o), url


@pytest.mark.parametrize(('end', 'bounds', 'stamp', 'limited'), [
    ('2026-10-26T10:00:00Z', True, '26.10.2026 um 11:00:00 Uhr (MEZ)', True),
    ('2026-10-21T10:15:03Z', True, '21.10.2026 um 12:15:03 Uhr (MESZ)', True),
    ('2026-12-01T10:00:00Z', False, '01.12.2026 um 11:00:00 Uhr (MEZ)', False),
    ('2026-12-02T10:00:00Z', True, '02.12.2026 um 11:00:00 Uhr (MEZ)', False),
])
def test_saved_deadline_is_adjacent_and_never_restarted(tmp_path, fixed_clock, end, bounds, stamp, limited):
    o, url = saved_offer(tmp_path, end, bounds=bounds)
    _, body, _ = delivery.messages(o)
    assert url + '\n' + delivery.DEADLINE_PREFIX + stamp + '.' in body
    assert (delivery.LIMIT_NOTE in body) == limited
    assert (delivery.GENERAL_LIMIT_NOTE in body) != limited
    edited = body.replace('\n', '\r\n') + ' Zusatz der Absenderin.'
    result = delivery.email_with_link(edited, o)
    assert result.count(url) == result.count(stamp) == 1
    delivery.check_frozen_link(result, o)
    assert result.endswith('Zusatz der Absenderin.')
    assert delivery.email_with_link(result, o) == result


@pytest.mark.parametrize(('end','revoked'), [
    (None, False), ('kein Zeitpunkt', False), ('2026-10-26T10:00:00', False),
    ('2026-10-20T10:00:00Z', False), ('2026-10-20T09:59:59Z', False), ('2026-10-26T10:00:00Z', True),
])
def test_unusable_link_is_omitted_and_stale_text_cannot_be_frozen(tmp_path, fixed_clock, end, revoked):
    o, url = saved_offer(tmp_path, end, revoked=revoked)
    _, body, _ = delivery.messages(o)
    assert url not in body and delivery.DEADLINE_PREFIX not in body and delivery.LIMIT_NOTE not in body
    with pytest.raises(delivery.StaleOfferLink):
        delivery.email_with_link('Eine frühere Vorlage\n' + url, o)


def test_outdated_customer_revision_cannot_supply_dates(tmp_path, fixed_clock):
    o, url = saved_offer(tmp_path, '2026-10-26T10:00:00Z')
    stale = portal.attach(OfferStore(tmp_path), 'qa', dict(o, total_net='1.00'))
    assert 'customer_portal_url' not in stale and 'customer_portal_expires_at' not in stale


def test_legacy_frozen_message_requires_new_preview_without_altering_it(tmp_path, fixed_clock):
    o, url = saved_offer(tmp_path, '2026-10-21T10:00:00Z', bounds=False)
    frozen = 'Bitte öffnen Sie den Link:\r\n' + url
    with pytest.raises(delivery.StaleOfferLink, match='neue Vorschau'):
        delivery.check_frozen_link(frozen, o)
    assert frozen.endswith(url)
    delivery.check_frozen_link('Die PDF ist beigefügt.', o)
    delivery.check_frozen_link(delivery.email_with_link(frozen, o), o)
