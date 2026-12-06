"""Recipient review and links to explicit server or device delivery."""
from html import escape
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
import re


LINK_HEADING = 'Ihr persönliches Angebot ansehen, anpassen und bestätigen:'
LIMIT_NOTE = 'Der persönliche Angebotslink ist ab seiner Erstellung höchstens sieben Tage erreichbar.'
GENERAL_LIMIT_NOTE = 'Für neu erstellte Kundenlinks gelten höchstens sieben Tage ab Erstellung.'
DEADLINE_PREFIX = 'Der Link ist erreichbar bis '
PERSONAL_URL = re.compile(r'https://[^\s/<>]+/angebot/[0-9a-fA-F-]{36}#[a-zA-Z0-9_-]{43}(?![a-zA-Z0-9_-])')


class StaleOfferLink(ValueError):
    """The reviewed text contains an offer link that is no longer current."""


def instant(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return parsed if parsed.tzinfo is not None else None
    except ValueError:
        return None


def current_link(offer):
    link = offer.get('customer_portal_url')
    end = instant(offer.get('customer_portal_expires_at'))
    if not link or end is None or end <= datetime.now(timezone.utc):
        return '', ''
    parsed = urlsplit(link)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or any(c in link for c in '\r\n'):
        raise ValueError('Ungültiger persönlicher Kundenlink.')
    local = end.astimezone(ZoneInfo('Europe/Berlin'))
    zone = 'MESZ' if local.dst() else 'MEZ'
    deadline = DEADLINE_PREFIX + local.strftime('%d.%m.%Y um %H:%M:%S') + ' Uhr (' + zone + ').'
    start = instant(offer.get('customer_portal_request_started_at'))
    finish = instant(offer.get('customer_portal_request_finished_at'))
    # The portal supplies the deadline. Older links can predate the seven-day cap.
    if start and finish and start <= finish < end <= finish + timedelta(days=7):
        deadline += ' ' + LIMIT_NOTE
    else:
        deadline += ' ' + GENERAL_LIMIT_NOTE
    return link, deadline


def check_reviewed_links(text, current):
    if any(match.group() != current for match in PERSONAL_URL.finditer(text)):
        raise StaleOfferLink('Der persönliche Link in diesem Text ist nicht mehr aktuell. Bitte die E-Mail aus dem Angebot neu vorbereiten.')


def check_frozen_link(text, offer):
    current, notice = current_link(offer)
    check_reviewed_links(text, current)
    if current and current in text and current + '\n' + notice not in text.replace('\r\n', '\n'):
        raise StaleOfferLink('Die gespeicherte E-Mail enthält den Kundenlink ohne seinen aktuellen Fristtext. Bitte eine neue Vorschau erstellen.')


def email_with_link(text, offer):
    link, notice = current_link(offer)
    check_reviewed_links(text, link)
    if not link:
        return text
    if link not in text:
        return text + '\n\n' + LINK_HEADING + '\n' + link + '\n' + notice
    # Form submissions use CRLF. Replace only the generated notice adjacent to
    # the recognized URL; preserve the rest of the sender's reviewed text.
    generated_notice = (re.escape(DEADLINE_PREFIX) + r'\d{2}\.\d{2}\.\d{4} um \d{2}:\d{2}:\d{2} Uhr \(ME(?:S)?Z\)\.'
                        + '(?: (?:' + re.escape(LIMIT_NOTE) + '|' + re.escape(GENERAL_LIMIT_NOTE) + '))?')
    pattern = re.escape(link) + r'(?:\r?\n' + generated_notice + ')?'
    return re.sub(pattern, lambda _: link + '\n' + notice, text)



def messages(offer):
    number = str(offer.get('offer_number') or offer.get('number') or offer['id'])
    subject = 'Ihr Leistungsvorschlag ' + number + ' – FT Sicherheitstechnik'
    email = (
        'Sehr geehrte Damen und Herren,\n\n'
        'vielen Dank für Ihr Interesse an unseren Sicherheitslösungen. '
        'Im Anhang erhalten Sie Ihren persönlichen Leistungsvorschlag ' + number + '.\n\n'
        'Darin haben wir die vorgesehenen Geräte, Leistungen und Konditionen übersichtlich '
        'für Sie zusammengestellt. So können Sie in Ruhe prüfen, wie die vorgeschlagene '
        'Lösung zu Ihrem Objekt und Ihren Anforderungen passt.\n\n'
        'Gerne besprechen wir den Leistungsvorschlag mit Ihnen und klären offene Fragen '
        'zur Ausstattung, Bedienung oder Umsetzung. Falls Sie Änderungen wünschen, '
        'passen wir die Planung gemeinsam an.\n\n'
        'Antworten Sie uns einfach auf diese E-Mail oder rufen Sie uns an. '
        'Einen Termin für ein kurzes Beratungsgespräch können Sie auch hier wählen:\n'
        'https://tidycal.com/ftsicherheit/erstberatung\n\n'
        'Wir freuen uns auf Ihre Rückmeldung.\n\n'
        'Mit freundlichen Grüßen\nFT Sicherheitstechnik\n\n'
        'Hafenbahnstraße 15\n68305 Mannheim\n'
        'USt-ID: DE301351179\nTelefon: +49 621 159 647 34\n'
        'Mobil: +49 176 329 563 00\nE-Mail: info@ftst.eu')
    whatsapp = ('Guten Tag, hier ist Ihr Leistungsvorschlag ' + number + ' als PDF. '
                'Bei Fragen melden Sie sich gerne. Viele Grüße, FT Sicherheitstechnik')
    link, _ = current_link(offer)
    if link:
        email = email_with_link(email, offer)
        whatsapp += '\nIhr Angebot ansehen, anpassen und bestätigen: ' + link
    return subject, email, whatsapp


def panel(offer, ingress, form_identity='', portal_enabled=False):
    if offer.get('is_draft'):
        return ''
    client = offer.get('client') or {}
    def value(*keys):
        return next((str(client[k]).strip() for k in keys
                     if isinstance(client.get(k), (str, int)) and str(client[k]).strip()), '')
    oid = str(offer['id'])
    subject, email_text, whatsapp_text = messages(offer)
    e = lambda v: escape(str(v), quote=True)
    portal_actions = ('<p><a class="btn" style="background:#16803c" href="' + e(ingress('offer/' + oid + '/portal')) + '">Persönlichen Kundenlink vorbereiten</a></p><p><a href="' + e(ingress('portal/responses')) + '">Kundenantworten</a></p>') if portal_enabled else ''
    mail_notice = ('<p role="status">' + e(offer['customer_portal_mail_notice']) + '</p>'
                   if offer.get('customer_portal_mail_notice') else '')
    return f'''<section class="card" data-offer-delivery data-pdf-url="{e(ingress('offer/' + oid + '/pdf'))}" data-filename="{e('FTST-Leistungsvorschlag-' + oid + '.pdf')}">
<h2>Leistungsvorschlag versenden</h2>{mail_notice}<p>Kundendaten aus Billomat prüfen oder für diesen Versand ergänzen. E-Mail direkt mit PDF-Anhang vorbereiten oder die PDF über Ihre E-Mail-App bzw. WhatsApp teilen.</p>
<form method="post" action="{e(ingress('offer/' + oid + '/email'))}">{form_identity}
<div class="grid"><div class="field"><label for="delivery-email">E-Mail des Kunden</label><input id="delivery-email" name="recipient" type="email" autocomplete="off" maxlength="254" value="{e(value('email', 'email_address'))}"></div>
<div class="field"><label for="delivery-phone">WhatsApp-Nummer des Kunden</label><input id="delivery-phone" type="tel" autocomplete="off" placeholder="+49 …" value="{e(value('mobile', 'mobile_phone', 'phone', 'phone_number'))}"><p class="small">Deutsche Nummern mit 0 werden in +49 umgewandelt. Andere Länder bitte mit +Ländervorwahl eingeben.</p></div></div>
<div class="field"><label for="delivery-subject">Betreff</label><input id="delivery-subject" name="subject" value="{e(subject)}" maxlength="200"></div>
<details><summary>E-Mail-Text prüfen und bearbeiten</summary><div class="field"><label for="delivery-email-text">Ausführliche E-Mail</label><textarea id="delivery-email-text" name="text" style="min-height:300px" maxlength="4000">{e(email_text)}</textarea></div></details>
<p><button class="btn" style="background:#16803c" type="submit" name="action" value="edit">Weiter zur E-Mail-Prüfung</button></p>
{portal_actions}
<p class="small">Ihre Änderungen werden in den nächsten Schritt übernommen. Es wird noch nichts versendet.</p>
<div class="field"><label for="delivery-whatsapp-text">Kurzer WhatsApp-Text</label><textarea id="delivery-whatsapp-text" maxlength="1000">{e(whatsapp_text)}</textarea></div>
<button class="btn" type="button" data-deliver="email">PDF für E-Mail vorbereiten</button>
<button class="btn" style="background:#16803c" type="button" data-deliver="whatsapp">PDF für WhatsApp vorbereiten</button>
<p class="small">Danach „PDF an WhatsApp teilen“ wählen, WhatsApp öffnen und den Kunden auswählen. Ein reiner Chat-Link überträgt keine Datei.</p>
<div data-delivery-result aria-live="polite"></div></form></section>'''

