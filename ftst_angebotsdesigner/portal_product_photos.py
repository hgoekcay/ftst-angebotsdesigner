"""Explicit account/offer/product-bound picture choices, frozen in new snapshots."""
import hashlib
import io
import json
import re
from pathlib import Path
from PIL import Image, ImageOps
from asset_library import catalog

KIND = 'website_portal_product_photos'
TARGET_BYTES = 128 * 1024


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
    matches = [key for key, image in images.items() if image.get('article_approval') == exact]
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
                and (entry.get('asset_id') in images or entry.get('asset_id') == NO_PHOTO)):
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
        if choices.get(line_id) == '@illustration':
            kind = illustration(item.get('title') or '')
            if not kind and line_id in allowed and line_id not in defaults:
                kind = device_example(item, n, offer)
                if kind:
                    if previous_choices is None:
                        previous_choices = remembered(store, identity, offer)
                    line = lines[line_id]
                    target = next(o for o in line['options'] if o['id'] == line['selected_option']) if line['editable'] else line
                    if line_id in previous_choices or target.get('product_image_id') or target.get('product_photo_id'):
                        raise ValueError('Die bestehende Bildentscheidung hat Vorrang.')
            if not kind:
                raise ValueError('Für diese Position ist keine Beispielabbildung verfügbar.')
            examples[line_id] = kind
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
        caption = 'Freigegebenes Produktbild: ' + str(item.get('title') or 'Komponente')
        descriptors.append(dict(id=photo_id, caption=caption[:300]))
        payload[photo_id] = data
        target = next(option for option in line['options'] if option['id'] == line['selected_option']) if line['editable'] else line
        target.pop('product_image_id', None)
        target.pop('product_image_note', None)
        target['product_photo_id'] = photo_id
        if not automatic:
            binding[line_id] = dict(product_identity=product_identity(item), asset_id=asset_id)
    excluded = {'position-' + str(n) for n, item in enumerate(offer.get('items') or [], 1)
                if not device_item(item) or is_service(item.get('title') or '')}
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
    return payload, binding
