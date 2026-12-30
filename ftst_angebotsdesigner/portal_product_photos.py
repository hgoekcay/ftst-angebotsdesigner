"""Explicit account/offer/product-bound picture choices, frozen in new snapshots."""
import hashlib
import io
import json
import re
from pathlib import Path
from PIL import Image, ImageOps
from asset_library import catalog
import catalog_illustrations
import specialized_illustrations
import verified_kit

KIND = 'website_portal_product_photos'
TARGET_BYTES = 128 * 1024


def variant_fields(item):
    return any(item.get(k) not in (None, '') for k in ('variant', 'variant_id', 'color', 'colour'))


def source_key(item):
    fields = ('article_id', 'variant', 'variant_id', 'color', 'colour', 'article_type', 'item_type', 'type')
    values = {key: str(item[key]) for key in fields if item.get(key) not in (None, '')}
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest() if values else ''


def line_source(offer, n):
    keys = offer.get('_photo_source_keys') or []
    if n <= len(keys):
        return keys[n - 1]
    return source_key(offer['items'][n - 1])


def product_identity(item):
    identity = {key: str(item.get(key) or '') for key in ('title', 'description', 'unit')}
    return hashlib.sha256(json.dumps(identity, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def available(store, identity):
    return {key: image for key, image in catalog(store, identity).items() if image.get('category') != 'Logo'}


NO_PHOTO = '@none'


def approved_article_photo(images, article_id, item):
    if not re.fullmatch(r'[1-9][0-9]{0,19}', article_id):
        return None
    exact = dict(article_id=article_id, title=item.get('title') or '',
                 description=item.get('description') or '')
    def comparable(approval):
        if isinstance(approval, dict) and mount_article_photo(item):
            return dict(approval, description=str(approval.get('description') or '').replace('\r\n', '\n'))
        return approval
    matches = [key for key, image in images.items() if comparable(image.get('article_approval')) == comparable(exact)]
    return matches[0] if len(matches) == 1 else None


def article_defaults(images, offer):
    return {'position-' + str(n): match
            for n, (article_id, item) in enumerate(zip(offer.get('_photo_article_ids', []),
                                                       offer.get('items', [])), 1)
            if (match := approved_article_photo(images, article_id, item))}


def remembered(store, identity, offer):
    saved = store.record(identity, KIND, str(offer['id'])) or {}
    images = available(store, identity)
    result = {}
    for n, item in enumerate(offer.get('items') or [], 1):
        entry = saved.get('position-' + str(n))
        if (isinstance(entry, dict) and entry.get('product_identity') == product_identity(item)
                and (entry.get('asset_id') == NO_PHOTO
                     or entry.get('source_key', '') == line_source(offer, n))
                and (entry.get('asset_id') in images or entry.get('asset_id') in (NO_PHOTO, '@illustration'))):
            result['position-' + str(n)] = entry['asset_id']
    return result


def normalized_png(path):
    """Strip private metadata, retain product content, and bound thumbnail bytes."""
    try:
        with Image.open(path) as original:
            image = ImageOps.exif_transpose(original)
            image = image.convert('RGBA' if image.mode in ('RGBA', 'LA') or 'transparency' in image.info else 'RGB')
            for bound in (800, 640, 512, 384, 256, 192, 128):
                thumb = image.copy()
                thumb.thumbnail((bound, bound))
                thumb.info.clear()
                output = io.BytesIO()
                thumb.save(output, format='PNG', optimize=True)
                payload = output.getvalue()
                if len(payload) <= TARGET_BYTES:
                    return payload
    except (OSError, ValueError, Image.DecompressionBombError):
        raise ValueError('Das ausgewählte Produktbild kann nicht kundengerecht aufbereitet werden.') from None
    raise ValueError('Das ausgewählte Produktbild lässt sich nicht ausreichend verkleinern.')


# Accept only a recorder as the primary product. Unknown qualifiers require review.
RECORDER_TITLE = re.compile(
    r'(?:ajax |ftronics |ftst |dahua |hybrid[- ]|netzwerk[- ]?|video[- ]?|'
    r'[0-9]+(?:[- ]?(?:kanal|ch|mp))?[- ]+)*'
    r'(?:rekorder|recorder|aufzeichnungsgerät|nvr|dvr|xvr)'
    r'(?:[- /]+(?:[0-9]+(?:mp)?|kanal|kanäle|ch|poe|nvr|xvi|bis|mit ki|pro|ki))*',
    re.IGNORECASE)
AJAX_RECORDER = re.compile(
    r'(?:ajax |ajax superior |superior )?NVR(?: (?:DC|HAC|HDC|H2DAC|H2D(?:AI)?(?:8|16)PAC))?'
    r' \((?:8|16|32)-ch\)(?: (?:schwarz|weiß|black|white))?', re.IGNORECASE)
RECORDER_MODELS = {'FN-8', 'FN-16', 'FN-32', 'FN-64 PRO', 'FN-64-PRO', 'FR-8X'}


def recorder_title(title):
    title = ' '.join(str(title or '').split())
    return title.upper() in RECORDER_MODELS or bool(RECORDER_TITLE.fullmatch(title) or AJAX_RECORDER.fullmatch(title))


def device_item(item):
    # Some older Billomat item rows do not include their article type.
    return all(str(item.get(key) or '').strip().upper() in ('', 'PRODUCT')
               for key in ('type', 'article_type', 'item_type'))


def recorder_file(store):
    return Path(store.directory) / 'rekorder-beispiel.png'


def recorder_display_file(store):
    private = recorder_file(store)
    if private.exists() or private.is_symlink():
        return private
    return Path(__file__).parent / 'assets' / 'illustrations' / 'rekorder.png'


def add_recorder_example(snapshot, descriptors, payload, path, excluded_lines=()):
    photo_id = None
    for line in snapshot['lines']:
        if line.get('id') in excluded_lines or line.get('visual_category') == 'service':
            continue
        for target in line['options'] if line['editable'] else [line]:
            if not recorder_title(target['title']) or target.get('product_photo_id'):
                continue
            target.pop('product_image_id', None)
            target.pop('product_image_note', None)
            if not path.is_file() or path.is_symlink():
                continue
            if photo_id is None:
                if len(descriptors) >= 30:
                    raise ValueError('Für das Rekorder-Beispielbild ist ein Bildplatz erforderlich. '
                                     'Bitte höchstens 29 weitere Produktbilder auswählen.')
                photo_id = 'product-' + str(len(descriptors) + 1)
                descriptors.append(dict(id=photo_id, caption='Beispielabbildung'))
                payload[photo_id] = normalized_png(path)
            target.update(product_photo_id=photo_id, product_image_note='Beispielabbildung')


def illustration(title):
    title = ' '.join(title.casefold().split())
    if title in {'dienstleistung techniker', 'dienstleistung system-techniker', 'montageleistung',
                 'it dienstleistung', 'it dienstleistung stunde', 'wartung/instandhaltung rauchmelder',
                 'wartung/instandhaltung alarmanlage'}:
        return 'techniker'
    if re.fullmatch(r'(?:montage|installation|inbetriebnahme|technikerstunde|arbeitszeit)(?: (?:der |von )?(?:videoüberwachung|videoanlage|kameras|videoüberwachungsanlage))?', title):
        return 'techniker'
    if re.fullmatch(r'(?:halterung/)?(?:abzweigdose|anschlussdose|anschlussbox)(?: für kamera(?: rund)?)?', title):
        return 'anschlussdose'
    return None


# Whole primary titles only. A compatibility mention in the description is never
# enough to classify a product. Use the description solely to veto conflicts.
SMOKE_TITLE = re.compile(
    r'(?:(?:optischer|foto[- ]?optischer|vernetzter|kabelloser) )?'
    r'(?:funk[- ]?)?rauch(?:warn)?melder'
    r'(?: funk, inkl\. 85db sirene, opt\. 3x1,5v(?: alkaline batt\.)?'
    r'| foto-optisch, standalone, 10-jahres-b(?:atterie)?)?')
CYLINDER_TITLE = re.compile(
    r'(?:elektronischer|digitaler) (?:schliess|doppelknauf|knauf|profil)zylinder')
ACCESSORY_OR_WORK = re.compile(
    r'zubehör|ersatzteil|halterung|montageplatte|montagesockel|batteriewechsel|'
    r'dienstleistung|wartung|instandhaltung|prüfung|prüfen|einbauleistung|montageleistung|'
    r'nur (?:die |der |das )?(?:batterie|sockel|zubehör)|attrappe')
SMOKE_CONFLICT = re.compile(
    r'kohl(?:en)?monoxid|\bco(?:2|₂)?\b|hitz|wärme|waerme|thermo|temperatur|heat|'
    r'multisensor|mehrkriter|kombimelder|gasmelder|fireprotect|fire-protect')


EXAMPLE_LABELS = {
    verified_kit.IMAGE: 'JK-110 Kit · Lieferumfang',
    **specialized_illustrations.LABELS, **catalog_illustrations.LABELS, 'anschlussdose': 'Kamera-Anschlussdose',
    'vorhangmelder': 'Vorhang-Bewegungsmelder', 'aussenmelder-foto': 'Außenmelder mit Kamera',
    'bewegungsmelder': 'Bewegungsmelder', 'oeffnungsmelder': 'Öffnungsmelder',
    'aussenbedienteil': 'Außenbedienteil', 'einzelkamera': 'Überwachungskamera',
    'rauchmelder': 'Rauchmelder', 'schliesszylinder': 'Elektronischer Schließzylinder',
}
AJAX_EXAMPLES = {
    'motionprotect curtain': 'vorhangmelder', 'motioncam outdoor jeweller': 'aussenmelder-foto',
    'superior motionprotect jeweller': 'bewegungsmelder', 'superior doorprotect plus jeweller': 'oeffnungsmelder',
    'keypad outdoor jeweller': 'aussenbedienteil',
}
SINGLE_CAMERA = re.compile(
    r'(?:full hd (?:dome innen|aussen) kamera(?: rund)? (?:2,8(?: ?- ?12)?(?:mm)?)(?: fix| netzwerk| m)?'
    r'|full hd ptz kamera 30x af-zoom objektiv'
    r'|(?:(?:5|8)mp dome|5mp bullet)kamera mit fixobjektiv [23],[68]mm(?: tag/nacht mit ki \(personenerkennung, fahrzeugerkennung\))?'
    r'|fisheye ip-kamera 5 megapixel|8mp panoramische dual-objektiv smart-light ip-kamera mit zwei-wege-audio(?: 180°)?'
    r'|(?:ip[- ]|bullet[- ]|dome[- ]|ptz[- ])kamera)')
NON_SINGLE = re.compile(r'\b(?:sets?|kits?|bundle|paket|pauschale|systempaket|komplettset|komplettsystem)\b|'
                        r'halterung für|ersatzteil für|montagesatz|\b(?:set|kit)[- ](?:mit|aus)\b')
DEVICE_CONFLICT = re.compile(
    r'\b(?:nur|lediglich|ausschliesslich) (?:eine? |die |der |das )?(?:zubehör|halterung|sockel|montageplatte|ersatzteil|adapter)|'
    r'\bohne (?:kamera|melder|rekorder|recorder|bedienteil)\b|'
    r'\b(?:inklusive|inkl\.?|mit|enthält|besteht aus) (?:[2-9]\d*|zwei|drei|vier|mehreren?) (?:kameras|melder[n]?|rekorder[n]?)\b')
NON_MOUNT_WORK = re.compile(
    r'demontage|wartungspauschale|fahrtkostenpauschale|'
    r'\b(?:nur|lediglich|ausschliesslich|reine) (?:anfahrt|fahrtkosten|fahrt|wartung|entsorgung)\b')


def single_device_conflict(title, description):
    text = (title + ' ' + description).casefold()
    return NON_SINGLE.search(text) or DEVICE_CONFLICT.search(text)


MOUNT_TITLE = re.compile(r'(?:montage|montageleistung)(?: (?:der |von )?(?:videoüberwachung|videoanlage|kameras|videoüberwachungsanlage))?')


def suggested_example(item, position, offer):
    title = ' '.join(str(item.get('title') or '').casefold().split())
    description = str(item.get('description') or '').casefold()
    if (title == verified_kit.TITLE and device_item(item) and position not in offer.get('_non_device_photo_lines', ())
            and 'pausch' not in str(item.get('unit') or '').casefold() and verified_kit.matches(title, description)):
        return verified_kit.IMAGE
    activity = specialized_illustrations.service(title, description)
    if activity and (activity == 'wartung-kameras' or (not single_device_conflict(title, description)
            and 'pausch' not in str(item.get('unit') or '').casefold())):
        return activity
    if single_device_conflict(title, description) or 'pausch' in str(item.get('unit') or '').casefold():
        return None
    if MOUNT_TITLE.fullmatch(title) or (title == 'dienstleistung techniker' and 'montage von sicherheitstechnik' in description):
        return None if NON_MOUNT_WORK.search(description) or 'pauschale' in description else 'techniker'
    if not device_item(item) or position in offer.get('_non_device_photo_lines', ()):
        return None
    if title == 'halterung/abzweigdose für kamera rund':
        return 'anschlussdose'
    if ACCESSORY_OR_WORK.search(title):
        return None
    plain = title.removeprefix('ajax ').removesuffix(' weiss').removesuffix(' white')
    if plain in AJAX_EXAMPLES and not re.search(r'\b(?:schwarz\w*|black|fibra)\b', description) and (title.endswith((' weiss', ' white')) or plain == 'motionprotect curtain'):
        return AJAX_EXAMPLES[plain]
    if SINGLE_CAMERA.fullmatch(title):
        return 'einzelkamera'
    return catalog_illustrations.classify(title, description) or specialized_illustrations.hardware(title, description)


def mount_article_photo(item):
    return (str(item.get('title') or '').strip().casefold() in {'dienstleistung techniker', 'montageleistung'}
            and suggested_example(item, 0, {}) == 'techniker')


def suggested_selection(item, saved, remembered_choice):
    if remembered_choice:
        return remembered_choice == '@illustration'
    if not saved:
        return True
    old = saved.get('original_offer', {}).get('items')
    return isinstance(old, list) and all(product_identity(previous) != product_identity(item) for previous in old)


def device_example(item, position, offer):
    if not device_item(item) or position in offer.get('_non_device_photo_lines', ()):
        return None
    title = ' '.join(str(item.get('title') or '').casefold().split())
    description = str(item.get('description') or '').casefold()
    if ACCESSORY_OR_WORK.search(description):
        return None
    if SMOKE_TITLE.fullmatch(title) and not SMOKE_CONFLICT.search(description):
        return 'rauchmelder'
    if CYLINDER_TITLE.fullmatch(title) and not re.search(
            r'mechanisch|türöffner|türschloss|schliessblech', description):
        return 'schliesszylinder'
    return None


def apply(store, identity, offer, snapshot, choices, is_service):
    images = available(store, identity)
    descriptors, payload, binding = [], {}, {}
    lines = {line['id']: line for line in snapshot['lines']}
    allowed = {'position-' + str(n): item for n, item in enumerate(offer.get('items') or [], 1)
               if device_item(item) and not is_service(item.get('title') or '')}
    examples = {}
    defaults = article_defaults(images, offer)
    previous_choices = None
    for n, item in enumerate(offer.get('items') or [], 1):
        line_id = 'position-' + str(n)
        if is_service(item.get('title') or '') and suggested_example(item, n, offer) in catalog_illustrations.ACCESSORY_LABELS:
            allowed[line_id] = item
        mount_photo = mount_article_photo(item) and line_id in defaults
        if mount_photo and choices.get(line_id) == '@article:' + defaults[line_id]:
            allowed[line_id] = item
        if choices.get(line_id) == '@illustration':
            if mount_photo:
                raise ValueError('Das freigegebene Montagebild hat Vorrang.')
            suggested = suggested_example(item, n, offer)
            if suggested in specialized_illustrations.SERVICE_LABELS:
                if previous_choices is None:
                    previous_choices = remembered(store, identity, offer)
                if line_id in defaults or previous_choices.get(line_id) not in (None, '@none', '@illustration'):
                    raise ValueError('Die bestehende Bildentscheidung hat Vorrang.')
                kind = suggested
            else:
                kind = illustration(item.get('title') or '')
            if suggested == 'anschlussdose':
                kind = None
            if not kind and line_id in allowed and line_id not in defaults:
                kind = suggested or device_example(item, n, offer)
                if kind:
                    if previous_choices is None:
                        previous_choices = remembered(store, identity, offer)
                    line = lines[line_id]
                    target = next(o for o in line['options'] if o['id'] == line['selected_option']) if line['editable'] else line
                    if previous_choices.get(line_id) not in (None, '@illustration') or target.get('product_image_id') or target.get('product_photo_id'):
                        raise ValueError('Die bestehende Bildentscheidung hat Vorrang.')
            if not kind:
                raise ValueError('Für diese Position ist keine Beispielabbildung verfügbar.')
            examples[line_id] = kind
            if suggested:
                binding[line_id] = dict(product_identity=product_identity(item), asset_id='@illustration')
        elif choices.get(line_id) == NO_PHOTO and suggested_example(item, n, offer) in ('techniker', *specialized_illustrations.SERVICE_LABELS):
            allowed[line_id] = item
    choices = {key: value for key, value in choices.items() if key not in examples}
    if not set(choices) <= set(allowed):
        raise ValueError('Produktbilder dürfen nur vorhandenen Gerätepositionen zugeordnet werden.')
    suppressed = set()
    for line_id, asset_id in choices.items():
        item = allowed[line_id]
        automatic = asset_id.startswith('@article:')
        if automatic:
            asset_id = asset_id.removeprefix('@article:')
            if defaults.get(line_id) != asset_id:
                raise ValueError('Artikelfreigabe geändert. Bitte die Vorschau neu öffnen.')
        if asset_id == NO_PHOTO:
            suppressed.add(line_id)
            line = lines[line_id]
            target = next(o for o in line['options'] if o['id'] == line['selected_option']) if line['editable'] else line
            for field in ('product_photo_id', 'product_image_id', 'product_image_note'):
                target.pop(field, None)
            binding[line_id] = dict(product_identity=product_identity(item), asset_id=NO_PHOTO)
            continue
        if not asset_id:
            continue
        if asset_id not in images:
            raise ValueError('Das Produktbild ist im angemeldeten Konto nicht verfügbar.')
        if len(descriptors) >= 30:
            raise ValueError('Höchstens 30 Produktbilder freigeben.')
        photo_id = 'product-' + str(len(descriptors) + 1)
        data = normalized_png(images[asset_id]['path'])
        item, line = allowed[line_id], lines[line_id]
        mount_photo = mount_article_photo(item)
        caption = 'Beispielabbildung' if mount_photo else 'Freigegebenes Produktbild: ' + str(item.get('title') or 'Komponente')
        descriptors.append(dict(id=photo_id, caption=caption[:300]))
        payload[photo_id] = data
        target = next(option for option in line['options'] if option['id'] == line['selected_option']) if line['editable'] else line
        target.pop('product_image_id', None)
        target.pop('product_image_note', None)
        target['product_photo_id'] = photo_id
        if mount_photo:
            target['product_image_note'] = 'Beispielabbildung'
            binding[line_id] = dict(product_identity=product_identity(item), asset_id='@illustration')
        if not automatic:
            binding[line_id] = dict(product_identity=product_identity(item), asset_id=asset_id)
    excluded = {'position-' + str(n) for n, item in enumerate(offer.get('items') or [], 1)
                if (not device_item(item) or n in offer.get('_non_device_photo_lines', ()) or is_service(item.get('title') or '')
                    or single_device_conflict(item.get('title') or '', item.get('description') or ''))}
    add_recorder_example(snapshot, descriptors, payload, recorder_display_file(store), excluded | suppressed)
    illustration_ids = {}
    for line_id, kind in examples.items():
        line = lines[line_id]
        target = next(o for o in line['options'] if o['id'] == line['selected_option']) if line['editable'] else line
        if kind not in illustration_ids:
            if len(descriptors) >= 30:
                raise ValueError('Höchstens 30 Produktbilder freigeben.')
            key = 'product-' + str(len(descriptors) + 1)
            payload[key] = normalized_png(Path(__file__).parent / 'assets' / 'illustrations' / (kind + '.png'))
            descriptors.append(dict(id=key, caption='Beispielabbildung'))
            illustration_ids[kind] = key
        target.pop('product_image_id', None)
        target.update(product_photo_id=illustration_ids[kind], product_image_note='Beispielabbildung')
    if descriptors:
        snapshot['product_images'] = descriptors
    for n in range(1, len(offer.get('items', [])) + 1):
        choice = binding.get('position-' + str(n))
        if choice is not None:
            choice['source_key'] = line_source(offer, n)
    return payload, binding
