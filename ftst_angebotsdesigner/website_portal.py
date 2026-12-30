"""Revision-bound customer portal. No Billomat writes or outbound message sends."""
import base64
import hashlib
import hmac
import json
import os
import logging
import threading
import re
from pathlib import Path
from copy import deepcopy
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from html import escape
from uuid import uuid4
from urllib.parse import urlsplit

from flask import abort, redirect, request, send_file
from materials import account
from billomat_client import BillomatClient
from offer_mail import csrf, form_identity
from offer_delivery import instant
from website_portal_client import PortalClient, PortalError
from ftst_product_images import product_image as ftst_product_image
import portal_product_photos

KIND = 'website_portal_offer'
CENT = Decimal('.01')


def amount(value):
    try:
        d = Decimal(str(value))
        if not d.is_finite() or d < 0 or d > Decimal('99999999.99'):
            raise ValueError
        return d.quantize(CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise ValueError('Ungültiger oder negativer Betrag.') from None


def money(value):
    return format(amount(value), '.2f')


def configured():
    return os.getenv('WEBSITE_PORTAL_ENABLED', '').lower() == 'true'


def client():
    if not configured():
        raise ValueError('Kundenportal ist noch nicht eingerichtet.')
    return PortalClient(os.getenv('WEBSITE_PORTAL_URL', ''),
                        os.getenv('WEBSITE_PORTAL_SECRET', ''),
                        site_service_token=os.getenv('WEBSITE_PORTAL_SITE_TOKEN') or None)


def customer_link_origin(backend_url, alias=''):
    """Use only administrator-configured HTTPS DNS origins for link presentation."""
    if not alias:
        return ''
    label = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
    dns_origin = rf'https://(?:{label}\.)+[a-z]{{2,63}}/?'
    for origin in (backend_url, alias):
        if not re.fullmatch(dns_origin, origin, re.ASCII) or len(origin.removeprefix('https://').rstrip('/')) > 253:
            raise ValueError('Für den Kundenlink werden vollständige HTTPS-Domains benötigt.')
    return alias.rstrip('/')


def customer_link_for_storage(link, proposal_id, backend_url, alias_origin=''):
    """Validate the server-minted link before rendering it with the optional alias."""
    try:
        original = link['customer_url']
        parsed = urlsplit(original)
        backend = urlsplit(backend_url)
        if (parsed.scheme != 'https' or parsed.netloc != backend.netloc
                or parsed.path != '/angebot/' + proposal_id
                or not re.fullmatch(r'[A-Za-z0-9_-]{43}', parsed.fragment)
                or (alias_origin and original != 'https://' + parsed.netloc + parsed.path + '#' + parsed.fragment)):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ValueError('Unerwarteter Kundenlink.') from None
    if not alias_origin:
        return link
    return dict(link, customer_url=alias_origin + parsed.path + '#' + parsed.fragment)


def fingerprint(offer, legacy=False):
    # Only frozen commercial and public presentation fields, never account secrets.
    public = {k: offer.get(k) for k in ('id', 'status', 'is_draft', 'date', 'validity_date',
              'validity_days', 'offer_number', 'number', 'customer_title', 'customer_intro',
              'project_summary', 'items', 'total_net', 'total_gross', 'tax_amount', 'client', 'reference_image_ids', 'reference_images', 'company_profile')}
    if not legacy:
        public.update(reduction=offer.get('reduction'), total_reduction=offer.get('total_reduction'))
    return hashlib.sha256(json.dumps(public, sort_keys=True, ensure_ascii=False,
                                     default=str).encode()).hexdigest()


def photo_review_digest(offer):
    digest = fingerprint(offer)
    keys = [portal_product_photos.line_source(offer, n)
            for n in range(1, len(offer.get('items') or []) + 1)]
    if not any(keys):
        return digest
    return hashlib.sha256(json.dumps([digest, keys]).encode()).hexdigest()


def same_photo_source(saved, offer):
    return 'photo_review_digest' not in saved or saved['photo_review_digest'] == photo_review_digest(offer)


def attach(store, identity, offer):
    result = dict(offer)
    result.pop("_reviewed_layout", None)
    for field in ('customer_portal_url', 'customer_portal_expires_at',
                  'customer_portal_request_started_at', 'customer_portal_request_finished_at', 'customer_portal_mail_notice'):
        result.pop(field, None)
    if not configured(): return result
    saved = store.record(identity, KIND, str(offer['id']))
    matches = bool(saved and saved['source_digest'] == fingerprint(offer))
    if saved and not matches and not saved.get('snapshot', {}).get('pricing') and saved.get('original_offer'):
        try:
            matches = (saved['source_digest'] == fingerprint(offer, legacy=True)
                       and document_pricing(saved['original_offer']) == document_pricing(offer))
        except ValueError:
            matches = False
    matches = matches and same_photo_source(saved, offer)
    if matches and saved.get('photo_review_digest'):
        result['_reviewed_layout'] = True
    if saved and not saved.get('revoked') and matches:
        link = saved.get('link') if isinstance(saved.get('link'), dict) else {}
        expires = instant(link.get('expires_at'))
        if expires is None:
            result['customer_portal_mail_notice'] = 'Für den gespeicherten Kundenlink fehlt ein prüfbarer Ablaufzeitpunkt. Die E-Mail-Vorlage enthält nur den PDF-Verweis.'
        elif expires > datetime.now(timezone.utc) and link.get('customer_url'):
            result['customer_portal_url'] = link['customer_url']
            result['customer_portal_expires_at'] = link['expires_at']
            result['customer_portal_request_started_at'] = saved.get('link_request_started_at')
            result['customer_portal_request_finished_at'] = saved.get('link_request_finished_at')
    return result


def category(title):
    t = title.lower()
    if any(x in t for x in ('montage', 'inbetriebnahme', 'home assistant', 'home-assistant', 'software', 'dienstleistung', 'arbeitszeit', 'anfahrt', 'abfahrt', 'fahrtskosten')):
        return 'service'
    if any(x in t for x in ('kamera', 'camera', 'turret', 'bullet', 'dome')): return 'camera'
    if any(x in t for x in ('curtain outdoor', 'curtainoutdoor', 'dualcurtain', 'perimeter', 'außenschutz', 'aussenschutz')): return 'perimeter'
    if any(x in t for x in ('outdoor', 'aussen', 'außen')) and any(x in t for x in ('motion', 'bewegung')): return 'outdoor_motion'
    if any(x in t for x in ('streetsiren', 'außensirene', 'aussensirene')): return 'outdoor_siren'
    if 'hub' in t: return 'hub'
    compact = re.sub(r'[^a-z0-9]', '', t)
    if any(x in compact for x in ('doorprotect', 'magnetkontakt', 'tuerkontakt')) or any(x in t for x in ('öffnung', 'türkontakt')): return 'contact'
    if 'glassprotect' in compact or 'glasbruch' in t: return 'contact'
    if re.search(r'\b(tag|pass|chip|transponder)\b', t): return 'keypad'
    if any(x in t for x in ('motion', 'bewegung')): return 'motion'
    if any(x in t for x in ('siren', 'sirene')): return 'siren'
    if any(x in t for x in ('keypad', 'tastatur')): return 'keypad'
    return 'other'


def quantity_editable(item):
    title = item.get('title') or ''
    cat = category(title)
    optional_service = cat == 'service' and any(x in title.lower() for x in ('home assistant', 'home-assistant', 'software'))
    if cat == 'service' and not optional_service:
        return False
    try:
        q = Decimal(str(item['quantity']))
        net = amount(item['total_net'])
        return (q.is_finite() and 0 < q <= (1 if optional_service else 50)
                and q == int(q) and amount(amount(net / q) * q) == net)
    except (KeyError, ValueError, InvalidOperation, TypeError):
        return False


def default_editable(item):
    return quantity_editable(item) and category(item.get('title') or '') != 'other'


def document_pricing(offer):
    raw = str(offer.get('reduction') or '0').strip()
    percent = raw.endswith('%')
    value = raw[:-1] if percent else raw
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]{1,2})?', value):
        raise ValueError('Angebotsrabatt ist nicht eindeutig lesbar.')
    value = amount(value)
    if percent and value > 100:
        raise ValueError('Angebotsrabatt überschreitet 100 %.')
    return dict(tax_rounding='total_net', discount=dict(kind='percent' if percent else 'amount', value=money(value)))


def commercial_totals(subtotal, pricing):
    discount = pricing['discount']
    value = amount(discount['value'])
    if pricing['tax_rounding'] != 'total_net' or discount['kind'] not in ('percent', 'amount'):
        raise ValueError('Unbekannte Preisberechnung.')
    if discount['kind'] == 'percent' and value > 100:
        raise ValueError('Ungültiger Rabatt.')
    reduction = amount(subtotal * value / 100) if discount['kind'] == 'percent' else value
    if reduction > subtotal:
        raise ValueError('Die Auswahl unterschreitet den festen Angebotsrabatt.')
    net = amount(subtotal - reduction)
    tax = amount(net * Decimal('.19'))
    return dict(net=money(net), tax=money(tax), gross=money(net + tax))


OBJECT_TYPES = {'industrial': 'Industrieobjekt', 'commercial': 'Gewerbeobjekt',
                'residential': 'Wohnobjekt', 'unknown': 'Neutral'}


def project_object_type(offer, choice):
    if choice != 'auto':
        if choice not in OBJECT_TYPES:
            raise ValueError('Unbekannte Objektart.')
        return choice
    # Only entire project labels and explicitly labelled project lines are evidence.
    matches = set()
    for field in ('customer_title', 'project_summary'):
        for line in str(offer.get(field) or '').splitlines():
            label = re.sub(r'^(?:objektart|objekttyp|objekt)\s*:\s*', '', line.strip(), flags=re.I)
            for code, name in OBJECT_TYPES.items():
                if label.casefold() == name.casefold():
                    matches.add(code)
    return matches.pop() if len(matches) == 1 else 'unknown'


def snapshot(offer, revision, editable_ids=(), extra_articles=()):
    if offer.get('is_draft') or offer.get('status') == 'DRAFT':
        raise ValueError('Entwürfe können nicht veröffentlicht werden.')
    if offer.get('currency_code', 'EUR') != 'EUR':
        raise ValueError('Das Portal unterstützt EUR.')
    today = date.today()
    try:
        issued = date.fromisoformat(str(offer.get('date') or today))
        valid = date.fromisoformat(str(offer['validity_date'])) if offer.get('validity_date') else issued + timedelta(days=int(offer.get('validity_days') or 30))
    except (ValueError, TypeError):
        raise ValueError('Ausstellungsdatum und Gültigkeit prüfen.') from None
    if valid < today:
        raise ValueError('Der Leistungsvorschlag ist nicht mehr gültig.')
    lines, net, tax = [], Decimal(0), Decimal(0)
    for n, item in enumerate(offer.get('items') or [], 1):
        quantity = Decimal(str(item['quantity']))
        if not quantity.is_finite() or quantity <= 0:
            raise ValueError('Mengen müssen positiv sein.')
        line_net = amount(item['total_net'])
        unit = amount(item['unit_price'])
        line_id = 'position-' + str(n)
        cat = category(item.get('title', ''))
        # Commercial discounts are already included in the effective unit.
        effective = amount(line_net / quantity)
        exact = amount(effective * quantity) == line_net
        optional = cat == 'service' and any(x in item.get('title', '').lower() for x in ('home assistant', 'home-assistant', 'software'))
        editable = line_id in editable_ids and exact and quantity == int(quantity) and quantity <= 50
        if line_id in editable_ids and not editable:
            raise ValueError('Diese Position kann nicht centgenau zur Auswahl freigegeben werden.')
        if cat == 'service' and not optional: editable = False
        if optional and editable and quantity != 1:
            raise ValueError('Optionale Leistung muss eine Pauschale mit Menge 1 sein.')
        rate = str(item.get('tax_rate') or '19')
        if Decimal(rate) != 19:
            raise ValueError('Diese Integration unterstützt geprüfte 19%-Positionen.')
        optional_flag = str(item.get('optional') or '0')
        if optional_flag not in ('0', '1'):
            raise ValueError('Unbekannter Optionalstatus.')
        source_optional = optional_flag == '1'
        if source_optional:
            quantity = Decimal(0)
            line_net = Decimal(0)
        line_tax = amount(line_net * Decimal('.19'))
        options = [{'id': 'original', 'title': item.get('title') or 'Leistung',
                    'description': (item.get('description') or '')[:2000], 'manufacturer': '',
                    'supplier_sku': '', 'variant': '', 'color': '',
                    'effective_unit_net': money(effective)}] if editable else []
        visual = original_visual(offer, n, item)
        if editable: options[0].update(visual)
        lines.append(dict(id=line_id, title=item.get('title') or 'Leistung',
                          description=item.get('description') or '', quantity=str(int(quantity)) if editable else str(quantity),
                          unit=('Pauschale' if cat == 'service' else item.get('unit') or 'Stück'),
                          unit_net=money(unit), line_net=money(line_net), tax_rate='19',
                          line_tax=money(line_tax), editable=editable,
                          min_quantity=1 if cat == 'hub' and editable and not source_optional else 0,
                          max_quantity=1 if optional else 50,
                          selected_option='original' if editable else None,
                          options=options, visual_category=('other' if portal_product_photos.illustration(item.get('title', '')) == 'anschlussdose' else cat),
                          **(visual if not editable else {}),
                          **({'optional_service': True} if optional and editable else {})))
        net += line_net
        tax += line_tax
    pricing = document_pricing(offer)
    totals = commercial_totals(net, pricing)
    if offer.get('total_reduction') is not None and amount(offer['total_reduction']) != net - amount(totals['net']):
        raise ValueError('Gesamtrabatt stimmt nicht mit Billomat überein.')
    if offer.get('total_net_unreduced') is not None and amount(offer['total_net_unreduced']) != net:
        raise ValueError('Zwischensumme stimmt nicht mit Billomat überein.')
    if not lines or len(lines) > 30 or totals['net'] != money(offer['total_net']) or totals['gross'] != money(offer['total_gross']):
        raise ValueError('Positionssummen, Rabatt oder Steuer weichen ab. Keine Veröffentlichung.')
    for article in extra_articles:
        aid = str(article['id'])
        title = article['title']
        options = [dict(id='original', title=title, description=(article.get('description') or '')[:2000],
                        manufacturer='Ajax', supplier_sku='', variant='', color='',
                        effective_unit_net=money(article['sales_price']))]
        photo = product_image(title)
        if photo and (article.get('_review_required') or portal_product_photos.variant_fields(article)
                      or photo != product_image(title, article.get('description') or '')):
            photo = None
        if photo: options[0]['product_image_id'] = photo
        lines.append(dict(id='article-' + aid, title=title, description=article.get('description') or '',
                          quantity='0', unit=article['unit'], unit_net=money(article['sales_price']),
                          line_net='0.00', tax_rate='19', line_tax='0.00', editable=True,
                          min_quantity=0, max_quantity=20, selected_option='original', options=options,
                          visual_category=category(title)))
    if len(lines) > 30: raise ValueError('Höchstens 30 freigegebene Positionen.')
    c = offer.get('client') or {}
    display = c.get('company') or c.get('name') or ' '.join(str(c.get(k) or '') for k in ('first_name', 'last_name')).strip() or 'Kunde'
    address = ', '.join(str(c.get(k) or '') for k in ('street', 'zip', 'city')).strip(', ')
    return dict(schema_version='ftst.customer-proposal.v1', document_id='billomat-' + hashlib.sha256(os.getenv('BILLOMAT_ID', '').strip().lower().encode()).hexdigest()[:16] + '-' + str(offer['id']),
                revision=revision, number=str(offer.get('offer_number') or offer.get('number') or offer['id']),
                issued_at=issued.isoformat(), valid_until=valid.isoformat(), approved_for_customer=True,
                title=offer.get('customer_title') or offer.get('title') or 'Ihr Sicherheitsprojekt',
                intro=offer.get('customer_intro') or '', customer_display=display, object_address=address,
                company=dict(name='FT Sicherheitstechnik', contact='Hafenbahnstraße 15, 68305 Mannheim',
                             email='info@ftst.eu', phone='+49 621 159 647 34'),
                project_summary=offer.get('project_summary') or '', currency='EUR', price_source='BILLOMAT',
                catalog_at=today.isoformat(), lines=lines, pricing=pricing, totals=totals,
                images=[], phases=[])




def product_image(title, description=''):
    if portal_product_photos.single_device_conflict(title, description or '') or re.search(r'^(?:zubehör|halterung|sockel|ersatzteil|adapter|wartung|pauschale)\b|\b(?:halterung|sockel|ersatzteil|adapter) für\b', title.casefold()):
        return None
    ftst_photo = ftst_product_image(title, description)
    if ftst_photo in {'ftst-fc-8d-pro', 'ftst-fb-8a-max', 'ftst-fb-8a-pro', 'ftst-fb-8b'}:
        # These variants require an explicitly approved offer image.
        return None
    if ftst_photo:
        if re.search(r'\bajax\b', title, re.I):
            return None
        return ftst_photo
    # Exact advertised model/colour only. Similar models must not share a guessed photo.
    t = re.sub(r'[^a-z0-9]+', '', title.lower().replace('weiß', 'weiss'))
    color_text = (title + ' ' + (description or '')).lower().replace('ß', 'ss')
    variant = re.sub(r'[^a-z0-9]+', '', color_text)
    if ('motionprotect' in t and any(marker in variant for marker in
                                     ('motionprotectcurtain', 'motionprotectsplus'))):
        return None
    if 'streetsiren' in t and any(marker in variant for marker in ('doubledeck', 'markenblende')):
        return None
    white = bool(re.search(r'\b(?:weiss[a-z]*|white)\b', color_text))
    black = bool(re.search(r'\b(?:schwarz[a-z]*|black)\b', color_text))
    if white == black: return None
    families = ('keypad', 'doorprotect', 'motionprotect', 'motioncam', 'glassprotect',
                'streetsiren', 'homesiren', 'turretcam', 'dualcurtain', 'bulletcam', 'domecam', 'hub2')
    if sum(name in variant for name in families) > 1:
        return None
    if re.search(r'\b(?:kompatibel|passend|geeignet|compatible|ersatzteil|ersatzgehäuse|montageplatte)\b', color_text):
        return None
    if any(name in t for name in families):
        if re.search(r'\b(?:g[2-9]|gen(?:eration)?\s*\d+|v\d+|pro|ultra|lite|plus\s*plus)\b', color_text):
            return None
        if any(extra in variant for extra in ('touchscreen', 'fibra', 'masksensor', 'keypadoutdoor')):
            return None
        if re.search(r'\b(?:superior|outdoor|plus|curtain)\b', color_text) and not any(
                x in t for x in ('superiorglassprotect', 'motionprotectoutdoor', 'dualcurtainoutdoor',
                                 'hub2plus', 'keypadplus', 'doorprotectplus', 'motionprotectplus')):
            return None
    # A memory size such as 128 GB is not an optical specification.
    if 'turretcam' in t:
        lenses = set(re.findall(r'(?<![\d.,])\d+(?:[.,]\d+)?(?=\s*mm\b)', color_text.replace(',', '.')))
        resolution = set(re.findall(r'(?<!\d)\d+(?=\s*mp\b)', color_text))
        if (not white or '8mp' not in t or '28' not in t or lenses != {'2.8'} or resolution != {'8'}
                or re.search(r'\d\s*(?:/|bis|oder|–|-)\s*\d+(?:[.,]\d+)?\s*(?:mm|mp)\b', color_text)):
            return None
        return 'ax-turretcam-8mp-2.8-w'
    if white and 'motionprotectoutdoor' in t and 'motioncam' not in t:
        return 'ax-motion-protect-outdoor-w'
    if white and 'dualcurtainoutdoor' in t:
        return 'ax-dual-curtain-outdoor-w'
    suffix = 'w' if white else 'b'
    if 'streetsiren' in t and 'doubledeck' not in t:
        return 'ax-street-siren-' + suffix
    if 'superiorglassprotect' in t and 'fibra' not in t:
        return 'ax-superior-glass-protect-' + suffix
    primary = re.sub(r'^\s*(?:\[[^\]]+\]\s*)*', '', title).lower()
    camera_context = bool(re.search(r'kamera|camera|bullet|dome|turret|rekorder|recorder|aufzeichnungs|\bnvr\b|\bdvr\b|tag\s*[/ -]\s*nacht|day\s*[/ -]?\s*night', primary))
    if (not camera_context and 'superior' not in t
            and re.match(r'^(?:ajax[\s-]+)?(?:rfid[\s-]+)?tag\b', primary)):
        return 'ax-tag-' + suffix
    if any(x in t for x in ('outdoor', 'fibra', 'superior', 'motioncam', 'hub2g', 'hub4g')): return None
    exact = [('hub2plus', 'hub-2-plus'), ('hub24g', 'hub-2-4g'),
             ('doorprotectplus', 'door-protect-plus'), ('doorprotect', 'door-protect'),
             ('motionprotectplus', 'motion-protect-plus'), ('motionprotect', 'motion-protect'),
             ('glassprotect', 'glass-protect'), ('homesiren', 'home-siren'), ('keypadplus', 'keypad-plus'), ('keypad', 'keypad')]
    for model, asset in exact:
        if model in t:
            # Reject appended unknown variants and do not fall through to the base model.
            tail = t.split(model, 1)[1]
            if tail and not re.fullmatch(
                    r'(?:jeweller|weiss|white|schwarz|black|magnetkontakt|glasbruchmelder|'
                    r'bewegungsmelder|bedienteil|innensirene|ffnungsmelder|'
                    r'fensterkontakt|trkontakt|funk|alarmanlage|zentrale|alarmzentrale)+', tail):
                return None
            if model in ('keypad', 'doorprotect', 'motionprotect') and 'plus' in variant:
                return None
            return 'ax-' + asset + '-' + suffix
    return None


def original_visual(offer, n, item):
    if (n in offer.get('_photo_variant_lines', ()) or portal_product_photos.variant_fields(item)
            or not portal_product_photos.device_item(item) or n in offer.get('_non_device_photo_lines', ())):
        return {}
    return product_visual(item.get('title') or '', item.get('description') or '')


def product_visual(title, description=''):
    photo = product_image(title, description)
    if photo:
        return dict(product_image_id=photo)
    color_text = (title + ' ' + (description or '')).lower().replace('ß', 'ss')
    if re.search(r'\b(?:weiss[a-z]*|white|schwarz[a-z]*|black)\b', color_text):
        return {}
    # Model-specific illustration only: never infer an ordered colour.
    photo = product_image(title + ' weiß', description)
    return dict(product_image_id=photo, product_image_note='Beispielabbildung; Farbe nach Abstimmung.') if photo else {}


def published_position_photos(store, identity, offer):
    saved = store.record(identity, KIND, str(offer['id'])) or {}
    if (not saved.get('illustrated_revision') or saved.get('source_digest') != fingerprint(offer)
            or not same_photo_source(saved, offer)):
        return {}
    revision = store.record(identity, 'website_portal_revision', saved['proposal_id']) or {}
    result = {}
    for n, line in enumerate(revision.get('snapshot', {}).get('lines', []), 1):
        if n > len(offer['items']):
            break
        target = next(o for o in line['options'] if o['id'] == line['selected_option']) if line['editable'] else line
        encoded = revision.get('pdf_photo_data', {}).get(target.get('product_photo_id'))
        if encoded:
            data = base64.b64decode(encoded, validate=True)
            result[n] = (data, 'Beispielabbildung') if target.get('product_image_note') == 'Beispielabbildung' else data
    return result


def approved_images(offer):
    # Exactly the pictures selected for the customer PDF, not the whole account gallery.
    descriptors, payload = [], {}
    for n, image in enumerate(offer.get('reference_images', [])[:4], 1):
        image_id = 'reference-' + str(n)
        data = Path(image['path']).read_bytes()
        if len(data) > 2 * 1024 * 1024:
            raise ValueError('Freigegebenes Bild überschreitet 2 MB; zuvor verkleinern.')
        if not (data.startswith(b'\x89PNG\r\n\x1a\n') or data.startswith(b'\xff\xd8\xff')):
            raise ValueError('Freigegebenes Bild benötigt PNG/JPEG.')
        descriptors.append(dict(id=image_id, caption=image.get('title') or 'Freigegebenes Referenzbild',
                                role='reference', kind='reference'))
        payload[image_id] = data
    return descriptors, payload

def additional_catalog(raw):
    if raw.get('settings', {}).get('net_gross') != 'NET' or raw.get('settings', {}).get('currency_code') != 'EUR':
        raise ValueError('Zusatzartikel benötigen Billomat-Netto-EUR-Preise.')
    units = {str(u['id']): u.get('name') for u in raw['units']}
    result = {}
    for article in raw['articles']:
        title = str(article.get('title') or '')
        if 'ajax' not in title.lower() or category(title) not in ('camera', 'outdoor_motion', 'perimeter', 'outdoor_siren'):
            continue
        aid = str(article.get('id'))
        if not aid.isascii() or not aid.isdigit() or not units.get(str(article.get('unit_id'))): continue
        if (article.get('currency_code') or 'EUR') != 'EUR': continue
        if article.get('sales_price') in (None, ''): continue
        price = money(article['sales_price'])
        result[aid] = dict(id=aid, title=title, description=article.get('description') or '',
                           sales_price=price, unit=units[str(article['unit_id'])])
        if portal_product_photos.variant_fields(article):
            result[aid]['_review_required'] = True
    return result


def read_catalog():
    return additional_catalog(BillomatClient(os.getenv('BILLOMAT_ID'),
                                            os.getenv('BILLOMAT_API_KEY')).draft_catalog())

def accepted_configuration(saved, response):
    s = saved['snapshot']
    if (response.get('kind') != 'approval' or response.get('status') != 'customer_confirmed'
            or response.get('confirmed') is not True or response.get('revision') != s['revision']
            or response.get('document_id') != s['document_id']):
        raise ValueError('Keine bestätigte Konfiguration dieser Revision.')
    choices = response.get('selections', [])
    if not isinstance(choices, list) or len(choices) != sum(l['editable'] for l in s['lines']):
        raise ValueError('Auswahl ist unvollständig.')
    selected = {c['line_id']: c for c in choices}
    if len(selected) != len(choices): raise ValueError('Doppelte Auswahl.')
    items, net, tax = [], Decimal(0), Decimal(0)
    for n, line in enumerate(s['lines'], 1):
        title, desc, qty, unit = line['title'], line['description'], line['quantity'], line['unit_net']
        picture_source = line
        line_net = amount(line['line_net'])
        if line['editable']:
            choice = selected.pop(line['id'], None)
            if not choice: raise ValueError('Auswahl fehlt.')
            option = next((o for o in line['options'] if o['id'] == choice.get('option_id')), None)
            q = choice.get('quantity')
            if (not option or not isinstance(q, str) or not q.isascii() or not q.isdigit()
                    or not line['min_quantity'] <= int(q) <= line['max_quantity']):
                raise ValueError('Nicht freigegebene Variante oder Menge.')
            picture_source = option
            title, desc, qty, unit = option['title'], option['description'], q, option['effective_unit_net']
            line_net = amount(Decimal(unit) * Decimal(q))
        net += line_net
        tax += amount(line_net * Decimal(line['tax_rate']) / 100)
        if Decimal(qty) > 0:
            source_item = saved['original_offer']['items'][n - 1] if n <= len(saved['original_offer']['items']) else {}
            items.append(dict(position=len(items) + 1, title=title, description=desc, quantity=qty,
                              unit=line['unit'], unit_price=unit, total_net=money(line_net),
                              optional=0 if line['editable'] else source_item.get('optional', 0),
                              reduction='' if line['editable'] else source_item.get('reduction', '')))
            photo_id = picture_source.get('product_photo_id')
            if photo_id in saved.get('pdf_photo_data', {}):
                items[-1]['revision_photo_id'] = photo_id
                if picture_source.get('product_image_note') == 'Beispielabbildung':
                    items[-1]['revision_photo_example'] = True
    if selected: raise ValueError('Unbekannte Position.')
    totals = commercial_totals(net, s['pricing']) if s.get('pricing') else dict(net=money(net), tax=money(tax), gross=money(net + tax))
    if response.get('preview_totals') != totals or response.get('final_totals') != totals: raise ValueError('Bestätigte Summen weichen ab.')
    # Never copy caller-provided prices, titles or arbitrary source properties.
    return dict(id=uuid4().hex, source_document_id=s['document_id'], source_revision=s['revision'],
                response_id=response['request_id'], status='customer_confirmed', items=items, totals=totals,
                total_gross_unreduced=money(net + amount(net * Decimal('.19'))),
                total_net_unreduced=money(net), total_reduction=money(net - amount(totals['net'])),
                customer_display=s['customer_display'], title=s['title'], signature=response.get('signature'),
                confirmed_at=response.get('created_at'))


def register(app, base, ingress, clean, get_store, get_offer, make_pdf):
    def failure(message, status=422):
        body = '<section class="card"><h1>Kundenportal konnte nicht vorbereitet werden</h1><p role="alert">' + clean(message) + '</p><p>Es wurde keine Nachricht versendet. Bitte prüfen Sie die Angaben vor einem erneuten Versuch.</p><p><a class="btn" href="' + clean(ingress('offer/' + request.view_args.get('oid', ''))) + '">Zurück zum Leistungsvorschlag</a></p></section>'
        return base('Kundenportal – Hinweis', body), status

    def check_post():
        if not hmac.compare_digest(request.form.get('csrf', '').encode(), csrf().encode()) or request.form.get('account') != account():
            abort(400, 'Formularsitzung abgelaufen.')

    @app.route('/offer/<oid>/portal', methods=['GET', 'POST'])
    def offer_portal(oid):
        store, identity = get_store(), account()
        if request.method == 'POST':
            check_post()
        try:
            offer = get_offer(oid)
        except Exception:
            return failure('Billomat ist zurzeit nicht erreichbar. Die aktuellen Angebotsdaten konnten nicht geprüft werden.', 503)
        if request.method == 'POST':
            if request.form.get('action') == 'revoke':
                saved = store.record(identity, KIND, oid)
                if not saved: abort(404)
                client().revoke(saved['link']['link_id'])
                store.put_record(identity, KIND, oid, dict(saved, revoked=True))
                return redirect(ingress('offer/' + oid + '/portal'))
            if request.form.get('approved') != 'yes': abort(400, 'Freigabe fehlt.')
            previous = store.record(identity, KIND, oid) or {}
            if request.form.get('digest') != photo_review_digest(offer): abort(409, 'Angebot geändert. Neu prüfen.')
            try:
                backend_url = os.getenv('WEBSITE_PORTAL_URL') or ''
                alias_origin = customer_link_origin(backend_url, os.getenv('WEBSITE_PORTAL_CUSTOMER_URL') or '')
                extra_ids = list(dict.fromkeys(request.form.getlist('extra_article')))
                catalog = read_catalog() if extra_ids else {}
                if any(aid not in catalog for aid in extra_ids):
                    raise ValueError('Zusatzartikel ist nicht freigegeben.')
                try:
                    s = snapshot(offer, int(previous.get('snapshot', {}).get('revision', 0)) + 1, request.form.getlist('editable'), [catalog[aid] for aid in extra_ids])
                except ValueError as error:
                    return failure(str(error))
                manual_object = request.form.get('object_type', 'auto')
                if len(request.form.getlist('object_type')) > 1:
                    raise ValueError('Bitte genau eine Objektart wählen.')
                s['object_type'] = project_object_type(offer, manual_object)
                s['images'], image_bytes = approved_images(offer)
                choices = {key[len('product_photo:'):]: request.form.get(key, '') for key in request.form if key.startswith('product_photo:') and request.form.get(key)}
                product_bytes, photo_binding = portal_product_photos.apply(store, identity, offer, s, choices, lambda title: category(title) == 'service')
                position_photos = {}
                for row, line in enumerate(s['lines'], 1):
                    target = next(o for o in line['options'] if o['id'] == line['selected_option']) if line['editable'] else line
                    photo_id = target.get('product_photo_id')
                    if photo_id in product_bytes:
                        position_photos[row] = ((product_bytes[photo_id], 'Beispielabbildung')
                                               if target.get('product_image_note') == 'Beispielabbildung' else product_bytes[photo_id])
                pdf = (make_pdf(dict(offer, _reviewed_layout=True), position_photos=position_photos) if position_photos else make_pdf(offer)).getvalue()
                remote = client().publish(s, pdf, image_bytes, product_images=product_bytes) if product_bytes else client().publish(s, pdf, image_bytes)
                link_started = datetime.now(timezone.utc).isoformat()
                link = customer_link_for_storage(client().create_link(remote['proposal_id']),
                                                 remote['proposal_id'], backend_url, alias_origin)
                saved = dict(illustrated_revision=True, photo_review_digest=photo_review_digest(offer), snapshot=s, object_choice=manual_object, source_digest=fingerprint(offer), original_offer=offer,
                             proposal_id=remote['proposal_id'], link=link, revoked=False,
                             link_request_started_at=link_started, link_request_finished_at=datetime.now(timezone.utc).isoformat())
                revision = dict(saved)
                if product_bytes:
                    revision['pdf_photo_data'] = {key: base64.b64encode(data).decode('ascii') for key, data in product_bytes.items()}
                store.put_record(identity, 'website_portal_revision', remote['proposal_id'], revision)
                store.put_record(identity, KIND, oid, saved)
                store.put_record(identity, portal_product_photos.KIND, oid, photo_binding)
            except ValueError as error:
                return failure(str(error) or 'Produktbilder oder Angebotsdaten konnten nicht geprüft werden.')
            except (PortalError, RuntimeError):
                return failure('Die Verbindung zu Billomat oder zum Kundenportal ist vorübergehend fehlgeschlagen. Ein Kundenlink konnte nicht bestätigt werden.', 503)
            return redirect(ingress('offer/' + oid))
        saved = store.record(identity, KIND, oid)
        rows = '<h2>Gerätemengen für den Kunden</h2><p>Erkannte Geräte sind vorausgewählt. Die Angebotsmenge wird übernommen; der Kunde kann sie anschließend ändern. Haken entfernen, um eine Position festzulegen.</p>'
        rows += '<p>Produktbilder für Kameras, Rekorder, Türsprechanlagen und Zubehör gezielt prüfen. Fehlende Bilder zuerst in der <a href="' + clean(ingress('materials')) + '">Bilderbibliothek</a> hochladen. Bereits veröffentlichte Links bleiben unverändert.</p>'
        selected_object = (saved or {}).get('object_choice', 'auto')
        object_choices = {'auto': 'Aus Projektangaben erkennen', **OBJECT_TYPES}
        rows += '<label>Objektart auf der persönlichen Startseite<select name="object_type">' + ''.join(
            f'<option value="{key}"' + (' selected' if key == selected_object else '') + f'>{label}</option>'
            for key, label in object_choices.items()) + '</select></label>'
        product_assets = portal_product_photos.available(store, identity)
        article_photos = portal_product_photos.article_defaults(product_assets, offer)
        remembered_photos = portal_product_photos.remembered(store, identity, offer)
        for n, item in enumerate(offer.get('items', []), 1):
            title = clean(item.get('title') or 'Leistung')
            quantity = clean(str(item.get('quantity') or '0'))
            if quantity_editable(item):
                checked = ' checked' if default_editable(item) else ''
                rows += '<label><input type="checkbox" name="editable" value="position-' + str(n) + '"' + checked + '> ' + title + ' · Ausgangsmenge ' + quantity + ' · Menge anpassbar</label><br>'
            else:
                rows += '<p>' + title + ' · ' + quantity + ' · bleibt fest</p>'
            line_id = 'position-' + str(n)
            chosen = remembered_photos.get(line_id, '')
            suggested = portal_product_photos.suggested_example(item, n, offer)
            preselect = bool(suggested and portal_product_photos.suggested_selection(item, saved, chosen))
            service_label = portal_product_photos.specialized_illustrations.SERVICE_LABELS.get(suggested)
            if service_label and chosen in ('', '@none', '@illustration') and line_id not in article_photos:
                selected = ' selected' if preselect else ''
                rows += ('<label>Bild für ' + title + ' <select name="product_photo:' + line_id + '">'
                         '<option value="@none">Ohne Bild</option><option value="@illustration"' + selected +
                         '>' + clean(service_label) + ' · Beispielabbildung</option></select></label>')
            elif portal_product_photos.illustration(item.get('title') or '') == 'techniker':
                none = '@none' if suggested else ''
                fallback = article_photos.get(line_id) if portal_product_photos.mount_article_photo(item) else None
                selected = ' selected' if preselect else ''
                image_option = (f'<option value="@article:{clean(fallback)}"{selected}>Freigegebenes Montagefoto · Beispielabbildung</option>'
                                if fallback else '<option value="@illustration"' + selected + '>Techniker · Beispielabbildung</option>')
                rows += ('<label>Bild für ' + title + ' <select name="product_photo:' + line_id + '">'
                         '<option value="' + none + '">Ohne Bild</option>' + image_option + '</select></label>')
            elif portal_product_photos.device_item(item) and (category(item.get('title') or '') != 'service'
                    or suggested in portal_product_photos.catalog_illustrations.ACCESSORY_LABELS):
                automatic = original_visual(offer, n, item)
                default_label = 'Automatische Modellabbildung verwenden' if automatic else 'Kein eindeutiges Modellbild – geprüftes Produktfoto wählen'
                if portal_product_photos.recorder_title(item.get('title')):
                    path = portal_product_photos.recorder_display_file(store)
                    default_label = ('Gemeinsame Rekorderabbildung (Beispielabbildung)'
                                     if path.is_file() and not path.is_symlink() else 'Kein Rekorderfoto hinterlegt')
                options = '<option value="">' + clean(default_label) + '</option>'
                fallback = article_photos.get(line_id)
                if fallback:
                    selected = ' selected' if chosen in ('', '@illustration') else ''
                    options += f'<option value="@article:{clean(fallback)}"{selected}>Freigegebenes Artikelbild verwenden</option>'
                selected = ' selected' if chosen == portal_product_photos.NO_PHOTO else ''
                options += f'<option value="@none"{selected}>Ohne Produktfoto</option>'
                options += ''.join('<option value="' + clean(key) + '"' + (' selected' if key == chosen else '') + '>' + clean(image.get('title') or 'Bibliotheksbild') + '</option>' for key, image in product_assets.items())
                if portal_product_photos.illustration(item.get('title') or '') == 'anschlussdose' and not suggested:
                    options += '<option value="@illustration">Anschlussdose · Beispielabbildung</option>'
                elif chosen in ('', '@illustration') and not fallback and not automatic:
                    device_example = suggested or portal_product_photos.device_example(item, n, offer)
                    if device_example:
                        label = portal_product_photos.EXAMPLE_LABELS[device_example]
                        selected = ' selected' if preselect else ''
                        options += '<option value="@illustration"' + selected + '>' + label + ' · Beispielabbildung</option>'
                preview_key = '' if chosen in (portal_product_photos.NO_PHOTO, '@illustration') else chosen or fallback
                preview = '<img style="max-width:120px;max-height:120px" alt="Intern zu prüfende Produktabbildung"' + (' src="' + clean(ingress('materials/' + preview_key)) + '"' if preview_key else ' hidden') + '>'
                rows += '<div class="field"><label>Geprüftes Produktbild für ' + title + '</label><select name="product_photo:' + line_id + '" data-product-photo-select data-preview-base="' + clean(ingress('materials/')) + '">' + options + '</select>' + preview + '</div>'
            if str(item.get('optional') or '0') == '1':
                rows += '<small>Optionale Position: startet beim Kunden mit Menge 0.</small><br>'
        try:
            cached = store.record(identity, 'catalog', 'shared') or {}
            extra = additional_catalog(cached['data']) if configured() and cached.get('data') else {}
        except Exception:
            extra = {}
        rows += '<h2>Optionale Ajax-Erweiterungen</h2><p>Ausgewählte Zusatzartikel starten mit Menge 0. Der Kunde kann sie zum freigegebenen Billomat-Verkaufspreis netto plus 19 % hinzufügen.</p>'
        rows += ''.join('<label><input type="checkbox" name="extra_article" value="' + clean(aid) + '"> ' + clean(article['title']) + ' · ' + clean(article['sales_price']) + ' EUR netto</label><br>' for aid, article in extra.items())
        if not extra: rows += '<p>Kein passender gespeicherter Netto-EUR-Katalog verfügbar. Bitte den Billomat-Katalog in der Entwurfsbearbeitung aktualisieren. Vor Freigabe werden ausgewählte Zusatzpreise erneut live geprüft.</p>'
        existing = ('<p><a href="' + clean(saved['link']['customer_url']) + '" target="_blank" rel="noopener noreferrer">Persönlichen Kundenlink in neuem Fenster öffnen</a></p><p>Die Angebotsapp bleibt geöffnet. Nach der Vorschau können Sie hier weiterarbeiten.</p>') if saved and not saved.get('revoked') else ''
        body = '<section class="card"><h1>Persönlicher Kundenlink</h1><p>Nur geprüfte Positionen freigeben. Der Kunde kann ausgewählte Mengen selbst ändern und zum berechneten Endpreis bestätigen. Montage bleibt fest.</p>'
        body += '<p>Angebotsrabatt: ' + clean(str(offer.get('reduction') or '0')) + '. Dieser gilt auch für freigegebene Mengenänderungen und Zusatzartikel. Mehrwertsteuer: 19 % auf das rabattierte Gesamtnetto.</p>'
        if existing:
            body += '<p>Der vorhandene Kundenlink behält seine bisherige Freigabe. Erstellen Sie mit diesen Einstellungen einen neuen Kundenlink, damit Mengenänderungen und Produktbilder übernommen werden.</p>'
        body += existing + '<form method="post">' + form_identity() + '<input type="hidden" name="digest" value="' + photo_review_digest(offer) + '">' + rows + '<label><input type="checkbox" name="approved" value="yes" required> Darstellung, Preise, Auswahlgrenzen und genaue Zuordnung der ausgewählten Produktbilder für den Kunden freigegeben</label><p><button class="btn">Kundenlink mit dieser Auswahl erstellen</button></p></form>'
        if saved and not saved.get('revoked'):
            body += '<form method="post">' + form_identity() + '<button class="btn light" name="action" value="revoke">Kundenlink widerrufen</button></form>'
        body += '''<script>document.querySelectorAll('[data-product-photo-select]').forEach(select=>select.addEventListener('change',()=>{const image=select.parentElement.querySelector('img');const key=['@none','@illustration'].includes(select.value)?'':select.value.replace(/^@article:/,'');image.hidden=!key;if(key)image.src=select.dataset.previewBase+encodeURIComponent(key);else image.removeAttribute('src');}));</script>'''
        return base('Kundenportal', body + '</section>')

    @app.post('/portal/sync')
    def portal_sync():
        check_post()
        try:
            synchronize(get_store(), account(), make_pdf)
        except (PortalError, ValueError, KeyError, TypeError, OSError):
            abort(503, 'Portalantworten konnten nicht sicher übernommen werden. Cursor bleibt erhalten.')
        return redirect(ingress('portal/responses'))

    @app.get('/portal/responses')
    def portal_responses():
        store, identity = get_store(), account()
        rows = ''
        for key, value in store.records(identity, 'website_portal_response').items():
            accepted = store.record(identity, 'website_portal_accepted', key)
            rows += '<li>' + clean(value.get('kind')) + ': ' + clean(value.get('message', ''))
            if accepted:
                rows += ' · ' + clean(accepted['totals']['gross']) + ' EUR <a href="' + ingress('portal/accepted/' + key + '/pdf') + '">Bestätigte Auswahl als PDF</a>'
            rows += '</li>'
        return base('Kundenantworten', '<section class="card"><h1>Kundenantworten</h1><form method="post" action="' + ingress('portal/sync') + '">' + form_identity() + '<button class="btn">Antworten abrufen</button></form><ul>' + rows + '</ul></section>')

    @app.get('/portal/accepted/<key>/pdf')
    def accepted_pdf(key):
        store, identity = get_store(), account()
        accepted = store.record(identity, 'website_portal_accepted', key)
        if not accepted: abort(404)
        response = store.record(identity, 'website_portal_response', key)
        saved = store.record(identity, 'website_portal_revision', response['proposal_id'])
        return send_file(final_pdf(store, saved, accepted, make_pdf), mimetype='application/pdf',
                         download_name='FTST-Bestaetigte-Auswahl.pdf')


def final_pdf(store, saved, accepted, make_pdf):
    # Retain exact bytes for transport retries; ReportLab creation metadata varies.
    path = Path(store.directory) / 'portal-pdfs' / (accepted['id'] + '.pdf')
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        offer = deepcopy(saved['original_offer'])
        offer['_reviewed_layout'] = bool(saved.get('photo_review_digest'))
        offer.update(items=accepted['items'], total_net=accepted['totals']['net'],
                     total_net_unreduced=accepted.get('total_net_unreduced', accepted['totals']['net']),
                     total_gross_unreduced=accepted.get('total_gross_unreduced', accepted['totals']['gross']),
                     total_reduction=accepted.get('total_reduction', '0.00'),
                     total_gross=accepted['totals']['gross'], tax_amount=accepted['totals']['tax'],
                     taxes=[{'amount': accepted['totals']['tax']}],
                     project_summary='Bestätigte Kundenauswahl: ' + '; '.join(str(i['quantity']) + ' × ' + i['title'] for i in accepted['items']),
                     customer_title=accepted['title'] + ' – bestätigte Kundenauswahl', is_draft=False)
        frozen = {}
        if (accepted.get('source_document_id') == saved['snapshot']['document_id']
                and accepted.get('source_revision') == saved['snapshot']['revision']):
            frozen = saved.get('pdf_photo_data', {})
        pictures = {row: base64.b64decode(frozen[item['revision_photo_id']], validate=True)
                    for row, item in enumerate(accepted['items'], 1) if item.get('revision_photo_id') in frozen}
        for row, item in enumerate(accepted['items'], 1):
            if row in pictures and item.get('revision_photo_example'):
                pictures[row] = (pictures[row], 'Beispielabbildung')
        data = (make_pdf(offer, position_photos=pictures) if pictures else make_pdf(offer)).getvalue()
        temporary = path.parent / (uuid4().hex + '.tmp')
        try:
            with open(temporary, 'xb') as target:
                os.chmod(temporary, 0o600)
                target.write(data)
                target.flush()
                os.fsync(target.fileno())
            # Exclusive creation prevents concurrent readers seeing partial writes.
            try: os.link(temporary, path)
            except FileExistsError: pass
        finally:
            temporary.unlink(missing_ok=True)
    return path


_sync_lock = threading.Lock()


def synchronize(store, identity, make_pdf, transport=None):
    with _sync_lock:
        transport = transport or client()
        state = store.record(identity, 'website_portal_cursor', 'current') or {'after': 0}
        result = transport.responses(state['after'])
        for response in result['responses']:
            saved = store.record(identity, 'website_portal_revision', response['proposal_id'])
            if not saved: continue
            key = response['request_id']
            if store.record(identity, 'website_portal_response', key): continue
            if response['kind'] == 'approval':
                accepted = store.record(identity, 'website_portal_accepted', key)
                if not accepted:
                    accepted = accepted_configuration(saved, response)
                    store.put_record(identity, 'website_portal_accepted', key, accepted)
                pdf = final_pdf(store, saved, accepted, make_pdf).read_bytes()
                transport.publish_final_pdf(response['proposal_id'], key, pdf)
            store.put_record(identity, 'website_portal_response', key, response)
        store.put_record(identity, 'website_portal_cursor', 'current', {'after': result['next_cursor']})


def start_sync(get_store, make_pdf):
    if not configured(): return
    identity = os.getenv('BILLOMAT_ID', '').strip().lower()
    if not identity: return
    def run():
        interval = threading.Event()
        while True:
            try: synchronize(get_store(), identity, make_pdf)
            except Exception:
                logging.getLogger('ftst.portal').warning('Kundenportal-Abgleich fehlgeschlagen; keine Daten überschrieben.')
            interval.wait(60)
    threading.Thread(target=run, name='ftst-portal-sync', daemon=True).start()
