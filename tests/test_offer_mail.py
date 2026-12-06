from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from email import policy
from email.parser import BytesParser
import re
import smtplib
from io import BytesIO

from pypdf import PdfReader

import pytest
from PIL import Image

import app as module
import offer_mail
import offer_smtp
from storage import OfferStore, RecordConflict
from test_baseline import raw
from test_persistence import isolated_storage, client


@pytest.fixture(autouse=True)
def no_real_sent_mailbox(monkeypatch):
    monkeypatch.setattr(offer_mail.offer_sent, 'copy_to_sent', lambda *a, **kw: 'saved')


def fields(client, url='/offer/42/email'):
    html = client.get(url).text
    csrf = re.search(r'name="csrf" value="([^"]+)"', html).group(1)
    return dict(csrf=csrf, account='test', recipient='kunde@example.org',
                subject='Leistungsvorschlag 42', text='Guten Tag,\n\nIhre Lösung <script>alert(1)</script>')


def prepared(client):
    result = client.post('/offer/42/email', data=fields(client))
    assert result.status_code == 303
    return result.headers['Location']


def test_detail_edits_reach_mail_review_and_frozen_message_without_sending(client, monkeypatch):
    from html import unescape
    monkeypatch.setattr(offer_smtp, 'deliver', lambda *a: pytest.fail('Review must not send'))
    page = client.get('/offer/42', headers={'X-Ingress-Path': '/api/hassio_ingress/test'}).text
    assert '<form method="post" action="/api/hassio_ingress/test/offer/42/email">' in page
    for field_id, name in [('delivery-email', 'recipient'), ('delivery-subject', 'subject'), ('delivery-email-text', 'text')]:
        assert f'id="{field_id}" name="{name}"' in page
    assert 'type="submit" name="action" value="edit"' in page
    data = dict(csrf=re.search(r'name="csrf" value="([^"]+)"', page)[1], account='test')
    data.update(action='edit', recipient='geaendert@example.org', subject='Geänderter Betreff', text='Grüße und neue Angaben.')
    review = client.post('/offer/42/email', data=data)
    assert review.status_code == 200
    for name in ('recipient', 'subject'):
        assert unescape(re.search(r'name="' + name + r'"[^>]*value="([^"]*)"', review.text)[1]) == data[name]
    assert data['text'] in review.text
    assert not module.offer_store().records('test', offer_mail.KIND)
    data.pop('action')
    prepared_response = client.post('/offer/42/email', data=data)
    assert prepared_response.status_code == 303
    msg = BytesParser(policy=policy.default).parsebytes(client.get(prepared_response.location + '/eml').data)
    assert str(msg['To']) == data['recipient']
    assert str(msg['Subject']) == data['subject']
    assert data['text'] in msg.get_body(preferencelist=('plain',)).get_content()


def test_edit_handoff_keeps_empty_address_and_checks_identity(client):
    data = fields(client)
    data.update(action='edit', recipient='')
    response = client.post('/offer/42/email', data=data)
    assert response.status_code == 200
    assert 'name="recipient" type="email" required maxlength="254" value=""' in response.text
    data['csrf'] = 'invalid'
    assert client.post('/offer/42/email', data=data).status_code == 400


def test_device_email_review_checks_latest_offer_without_creating_delivery(client, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from uuid import uuid4
    from offer_delivery import email_with_link

    url = 'https://portal.example/angebot/' + str(uuid4()) + '#' + 't' * 43
    end = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    portal = dict(customer_portal_url=url, customer_portal_expires_at=end)
    monkeypatch.setattr(module.website_portal, 'attach', lambda store, account, offer: dict(offer, **portal))
    monkeypatch.setattr(offer_smtp, 'deliver', lambda *a: pytest.fail('Device review must not send'))
    data = dict(fields(client), action='edit', text=email_with_link('Guten Tag', portal))
    def review():
        return client.post('/offer/42/email', data=data, headers={'Accept': 'application/json'})

    assert review().json == {'reviewed': True, 'expires_at': end}
    data['text'] = url
    assert review().status_code == 409
    data['text'] = email_with_link('Guten Tag', portal)
    portal.clear()
    assert review().status_code == 409
    data['csrf'] = 'invalid'
    assert review().status_code == 400
    assert not module.offer_store().records('test', offer_mail.KIND)


def test_preview_has_real_pdf_inline_logo_and_safe_html(client):
    url = prepared(client)
    eml = client.get(url + '/eml')
    assert eml.status_code == 200
    msg = BytesParser(policy=policy.default).parsebytes(eml.data)
    assert str(msg['To']) == 'kunde@example.org'
    assert 'info@ftst.eu' in str(msg['From'])
    assert msg['Message-ID'] and 'Bcc' not in msg
    attachment = list(msg.iter_attachments())[0]
    assert attachment.get_content_type() == 'application/pdf'
    assert attachment.get_payload(decode=True).startswith(b'%PDF-')
    assert client.get(url + '/pdf').data == attachment.get_payload(decode=True)
    html = msg.get_body(preferencelist=('html',)).get_content()
    assert '&lt;script&gt;' in html and '<script>' not in html
    assert 'cid:ftst-logo' in html and 'hassio_ingress' not in html
    assert any(x['Content-ID'] == '<ftst-logo>' for x in msg.walk())
    preview = client.get(url + '/preview')
    assert 'data:image/png;base64,' in preview.text
    assert 'no-store' in preview.headers['Cache-Control']
    assert "default-src 'none'" in preview.headers['Content-Security-Policy']
    assert 'Noch nicht eingerichtet' in client.get('/email-settings').text


def test_mobile_document_review_keeps_all_frozen_pages_and_return_path(client, monkeypatch):
    url = prepared(client)
    original = client.get(url + '/pdf').data
    count = len(PdfReader(BytesIO(original)).pages)
    assert count > 1
    monkeypatch.setattr(module, 'make_pdf', lambda *_: pytest.fail('Must use frozen attachment'))
    monkeypatch.setattr(offer_smtp, 'deliver', lambda *_: pytest.fail('Review must not send'))
    prefix = '/api/hassio_ingress/test'
    review = client.get(url + '/document', headers={'X-Ingress-Path': prefix})
    assert review.status_code == 200
    assert 'no-store' in review.headers['Cache-Control']
    assert '<iframe' not in review.text and '<embed' not in review.text
    assert 'href="' + prefix + url + '">← Zurück zur E-Mail' in review.text
    assert 'position:sticky' in review.text
    assert 'data-pdf="Leistungsvorschlag.pdf"' in review.text
    for number in range(1, count + 1):
        assert 'src="' + prefix + url + '/page-' + str(number) + '"' in review.text
        response = client.get(url + '/page-' + str(number))
        assert response.status_code == 200
        assert response.mimetype == 'image/png'
        assert response.headers['Cache-Control'] == 'no-store'
        with Image.open(BytesIO(response.data)) as image:
            assert max(image.size) == 1600
    assert client.get(url + '/page-' + str(count + 1)).status_code == 404
    assert client.get(url + '/pdf').data == original
    assert '/document"' in client.get(url).text


def test_document_review_failure_keeps_return_and_download(client, monkeypatch):
    url = prepared(client)
    monkeypatch.setattr(offer_mail.pdf_preview, 'page_count', lambda _: (_ for _ in ()).throw(ValueError()))
    response = client.get(url + '/document')
    assert response.status_code == 503
    assert 'Zurück zur E-Mail' in response.text and 'data-pdf=' in response.text


def test_page_renderer_failure_and_account_separation(client, monkeypatch):
    url = prepared(client)
    monkeypatch.setattr(offer_mail.pdf_preview, 'render_page', lambda *_: (_ for _ in ()).throw(OSError()))
    assert client.get(url + '/page-1').status_code == 503
    monkeypatch.setenv('BILLOMAT_ID', 'another-account')
    for part in ('document', 'page-1', 'pdf'):
        assert client.get(url + '/' + part).status_code == 404


@pytest.mark.parametrize('legacy', [False, True])
def test_umlauts_in_mime_and_preview_without_http_charset(client, monkeypatch, legacy):
    original = offer_mail.build_message
    if legacy:
        def old_message(*args, **kwargs):
            raw, message_id = original(*args, **kwargs)
            msg = BytesParser(policy=policy.SMTP).parsebytes(raw)
            part = msg.get_body(preferencelist=('html',))
            html = part.get_content().replace('<meta charset="utf-8">', '')
            part.set_content(html, subtype='html', charset='utf-8')
            return msg.as_bytes(), message_id
        monkeypatch.setattr(offer_mail, 'build_message', old_message)
    data = fields(client)
    data['text'] = 'Grüße für Hüseyin: Ä Ö Ü ä ö ü ß – persönlich.'
    url = client.post('/offer/42/email', data=data).headers['Location']
    frozen = client.get(url + '/eml').data
    msg = BytesParser(policy=policy.default).parsebytes(frozen)
    for subtype in ('plain', 'html'):
        part = msg.get_body(preferencelist=(subtype,))
        assert part.get_content_charset() == 'utf-8'
        assert data['text'] in part.get_content()
    preview = client.get(url + '/preview')
    # Ingress may omit the HTTP charset: browsers must discover UTF-8 in the HTML.
    assert b'<meta charset="utf-8">' in preview.data[:1024]
    assert data['text'] in preview.data.decode('utf-8')
    assert client.get(url + '/eml').data == frozen


@pytest.mark.parametrize('recipient', ['a@b.de\r\nBcc: bad@evil.org', 'a@b.de,b@c.de', 'a@b.de;b@c.de', '', 'invalid'])
def test_recipient_rejected_before_pdf_or_smtp(client, recipient, monkeypatch):
    data = fields(client)
    data['recipient'] = recipient
    monkeypatch.setattr(offer_smtp, 'deliver', lambda *a: pytest.fail('must not send'))
    assert client.post('/offer/42/email', data=data).status_code == 400
    assert not module.offer_store().records('test', offer_mail.KIND)


def test_csrf_and_account_binding(client, monkeypatch):
    data = fields(client)
    data['csrf'] = 'bad'
    assert client.post('/offer/42/email', data=data).status_code == 400
    data = fields(client)
    data['account'] = 'other'
    assert client.post('/offer/42/email', data=data).status_code == 400
    url = prepared(client)
    monkeypatch.setenv('BILLOMAT_ID', 'other')
    assert client.get(url).status_code == 404
    assert client.get(url + '/eml').status_code == 404


def test_draft_and_cross_offer_response_blocked(client, raw, monkeypatch):
    draft = deepcopy(raw)
    draft['status'] = 'DRAFT'
    monkeypatch.setattr(module.BillomatClient, 'get_full_offer', lambda *a: draft)
    assert client.get('/offer/42/email').status_code == 409
    draft['id'] = '43'
    assert client.get('/offer/42/email').status_code == 404


def test_send_uses_frozen_bytes_requires_confirmation_and_never_repeats(client, monkeypatch):
    monkeypatch.setenv('STRATO_SMTP_ENABLED', 'true')
    monkeypatch.setenv('STRATO_SMTP_PASSWORD', 'test-only')
    url = prepared(client)
    raw_eml = client.get(url + '/eml').data
    calls = []
    monkeypatch.setattr(offer_smtp, 'deliver', lambda *args: calls.append(args) or 'accepted')
    data = fields(client)
    assert client.post(url, data=data).status_code == 400
    data['confirm'] = 'yes'
    result = client.post(url, data=data)
    assert result.status_code == 200
    assert 'An Mailserver übergeben' in result.text
    assert 'Zustellung nicht bestätigt' in result.text
    assert 'Übergabe bestätigt:' in result.text and 'Bitte nicht erneut senden' in result.text
    assert 'Jetzt per E-Mail senden' not in result.text
    assert 'eine Stunde sendefähig' not in result.text
    assert calls == [('kunde@example.org', raw_eml)]
    assert client.post(url, data=data).status_code == 409
    assert len(calls) == 1


@pytest.mark.parametrize('status', ['prepared', 'sending', 'accepted', 'failed', 'uncertain'])
def test_delivery_status_time_and_recipient_are_persistent_and_read_only(client, monkeypatch, status):
    url = prepared(client)
    key = url.rsplit('/', 1)[-1]
    store = module.offer_store()
    record = store.record('test', offer_mail.KIND, key)
    record.update(status=status, finished_at='2026-10-06T14:30:00+00:00', attempted_at='2026-10-06T14:29:00+00:00')
    store.put_record('test', offer_mail.KIND, key, record)
    monkeypatch.setattr(offer_smtp, 'deliver', lambda *a: pytest.fail('Reading status must never send'))
    page = module.app.test_client().get(url).text
    assert offer_mail.STATUS[status] in page and 'kunde@example.org' in page
    assert store.record('test', offer_mail.KIND, key) == record
    if status == 'accepted':
        assert offer_mail.display_time(record['finished_at']) in page
        assert 'Übergabe bestätigt:' in page
        assert 'Jetzt per E-Mail senden' not in page
        assert offer_mail.display_time(record['finished_at']) in client.get('/offer/42/email').text
    else:
        assert 'Übergabe bestätigt:' not in page


def test_delivery_time_does_not_invent_missing_or_naive_timestamp():
    for value in (None, '', 'invalid', '2026-10-06T14:30:00'):
        assert offer_mail.display_time(value) == 'Zeitpunkt nicht gespeichert'


def test_delivery_time_uses_berlin_daylight_saving_time():
    assert offer_mail.display_time('2026-10-06T14:30:00+00:00') == '06.10.2026, 16:30:00 CEST'
    assert offer_mail.display_time('2026-12-06T14:30:00+00:00') == '06.12.2026, 15:30:00 CET'


def test_expired_preview_and_disabled_sender_cannot_send(client, monkeypatch):
    url = prepared(client)
    key = url.rsplit('/', 1)[-1]
    with pytest.raises(ValueError):
        offer_mail.submit(module.offer_store(), 'test', key)
    monkeypatch.setenv('STRATO_SMTP_ENABLED', 'true')
    monkeypatch.setenv('STRATO_SMTP_PASSWORD', 'test-only')
    monkeypatch.setattr(offer_mail.time, 'time', lambda: 99999999999)
    with pytest.raises(ValueError):
        offer_mail.submit(module.offer_store(), 'test', key)
    assert module.offer_store().record('test', offer_mail.KIND, key)['status'] == 'prepared'


def test_concurrent_submissions_claim_only_once(client, monkeypatch):
    key = prepared(client).rsplit('/', 1)[-1]
    monkeypatch.setenv('STRATO_SMTP_ENABLED', 'true')
    monkeypatch.setenv('STRATO_SMTP_PASSWORD', 'test-only')
    calls = []
    monkeypatch.setattr(offer_smtp, 'deliver', lambda *args: calls.append(args) or 'uncertain')
    directory = module.app.config['FTST_DATA_DIR']
    def send():
        try:
            return offer_mail.submit(OfferStore(directory), 'test', key)['status']
        except RecordConflict:
            return 'blocked'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: send(), range(2)))
    assert sorted(results) == ['blocked', 'uncertain']
    assert len(calls) == 1


def test_reference_settings_embed_uploaded_logo_and_label(client, tmp_path):
    store = module.offer_store()
    image_dir = store.directory / 'images'
    image_dir.mkdir(exist_ok=True)
    Image.new('RGB', (300, 100), 'green').save(image_dir / 'sample.png')
    store.put_record('test', 'image', 'sample', {'title': 'Testlogo', 'category': 'Logo'})
    data = fields(client, '/email-settings')
    data.update(action='references', image_0='sample', label_0='Beispielkunde · Mannheim')
    assert client.post('/email-settings', data=data).status_code == 200
    msg = BytesParser(policy=policy.default).parsebytes(client.get(prepared(client) + '/eml').data)
    assert 'Beispielkunde · Mannheim' in msg.get_body(preferencelist=('html',)).get_content()
    assert any(x['Content-ID'] == '<reference-0>' for x in msg.walk())


class FakeSMTP:
    def __init__(self, fail_at=None):
        self.fail_at = fail_at
        self.commands = []

    def login(self, *args):
        self.commands.append('login')
        if self.fail_at == 'login':
            raise smtplib.SMTPAuthenticationError(535, b'secret must not leak')

    def mail(self, *args):
        self.commands.append('mail')
        return 250, b'ok'

    def rcpt(self, *args):
        self.commands.append('rcpt')
        return (550, b'no') if self.fail_at == 'rcpt' else (250, b'ok')

    def data(self, *args):
        self.commands.append('data')
        if self.fail_at == 'disconnect':
            raise smtplib.SMTPServerDisconnected('unknown')
        if self.fail_at == 'reject':
            raise smtplib.SMTPDataError(552, b'rejected')
        return 250, b'accepted'

    def close(self):
        self.commands.append('close')


@pytest.mark.parametrize('failure,status', [(None, 'accepted'), ('login', 'failed'), ('rcpt', 'failed'), ('disconnect', 'uncertain'), ('reject', 'failed')])
def test_smtp_tls_and_outcome_classification(monkeypatch, failure, status):
    smtp = FakeSMTP(failure)
    monkeypatch.setenv('STRATO_SMTP_ENABLED', 'true')
    monkeypatch.setenv('STRATO_SMTP_PASSWORD', 'test-only')
    def connect(host, port, **kwargs):
        assert host == 'smtp.strato.de' and port == 465
        assert kwargs['context'].check_hostname and kwargs['timeout'] == 20
        return smtp
    monkeypatch.setattr(offer_smtp.smtplib, 'SMTP_SSL', connect)
    assert offer_smtp.deliver('kunde@example.org', b'fake MIME') == status
    assert smtp.commands.count('data') <= 1


def test_smtp_check_never_submits_message(monkeypatch):
    smtp = FakeSMTP()
    monkeypatch.setenv('STRATO_SMTP_ENABLED', 'true')
    monkeypatch.setenv('STRATO_SMTP_PASSWORD', 'test-only')
    monkeypatch.setattr(offer_smtp.smtplib, 'SMTP_SSL', lambda *a, **kw: smtp)
    assert offer_smtp.check()
    assert smtp.commands == ['login', 'close']


def test_original_reference_photos_fit_email_budget(client):
    from asset_library import ROOT
    with module.app.test_request_context():
        offer = module.get_offer('42')
    offer['reference_images'] = [{'path': str(ROOT / 'references' / 'Zerda_Gold_Rheinfelden_20260907_190456629.jpg'), 'title': 'Türstation'}] * 4
    pdf = module.make_pdf(offer).getvalue()
    assert pdf.startswith(b'%PDF-') and len(pdf) < 5 * 1024 * 1024

