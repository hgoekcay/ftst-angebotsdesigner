"""Read-only manufacturer selection in the internal quote designer."""
import json
import secrets
from flask import abort, redirect, request, session
from html import escape
from pathlib import Path
from urllib.parse import urlencode, urlparse

MANUFACTURER_FILE = Path(__file__).parent / 'assets' / 'ajax_manufacturer.json'


def identity(value):
    return ' '.join(value.casefold().removeprefix('ajax ').split())


def exact_articles(articles):
    by_title = {}
    for article in articles:
        if article.get('type') == 'SERVICE' or str(article.get('archived')) == '1':
            continue
        name = article.get('title') or article.get('name') or ''
        number = article.get('article_number')
        if name and number:
            by_title.setdefault(identity(name), set()).add(str(number))
    return by_title


def selection_page(store, owner, key, articles, base, back_url):
    products = json.loads(MANUFACTURER_FILE.read_text(encoding='utf-8'))['products']
    kind = 'ajax_inquiry_shortlist'
    csrf = session.setdefault('ajax_selection_csrf', secrets.token_urlsafe(32))
    if request.method == 'POST':
        if not secrets.compare_digest(request.form.get('csrf', '').encode(), csrf.encode()):
            abort(403)
        name = request.form.get('name', '')
        variant = request.form.get('variant', '')
        model = request.form.get('model', '')
        entry = dict(name=name, variant=variant, model=model)
        action = request.form.get('action')
        if action == 'add':
            valid = any(p['name'] == name and (p.get('manufacturer_model') or '') == model
                        and variant in (p.get('variants') or ['']) for p in products)
            if not valid:
                abort(400)
        elif action != 'remove':
            abort(400)

        def update(value, _db):
            rows = (value or {}).get('entries', [])
            if action == 'remove':
                rows = [row for row in rows if row != entry]
            elif entry not in rows:
                rows = rows + [entry]
            return {'entries': rows}

        store.transact_record(owner, kind, key, update)
        params = urlencode({k: v for k, v in request.args.items() if k in {'q', 'category', 'page'}})
        return redirect(back_url + '/ajax' + ('?' + params if params else '') + '#merkliste', code=303)
    saved = store.record(owner, kind, key) or {}
    return base('Ajax-Herstellerkatalog', render_selection(
        products, articles, request.args, back_url, csrf, saved.get('entries', [])))


def render_selection(products, articles, args, back_url, csrf, saved):
    by_title = exact_articles(articles)
    query = args.get('q', '').strip()
    term = query.casefold()
    category = args.get('category', '')
    categories = sorted({p['category'] for p in products})
    options = ''.join(f'<option{" selected" if c == category else ""}>{escape(c)}</option>' for c in categories)
    rows = []
    for product in products:
        name = product['name']
        if category and category != product['category']:
            continue
        variants = product.get('variants') or []
        model = product.get('manufacturer_model') or ''
        general = by_title.get(identity(name), set())
        variants_display = []
        matches = set(general)
        for variant in variants:
            numbers = by_title.get(identity(name + ' ' + variant), set())
            matches.update(numbers)
            variant_status = ', '.join(sorted(numbers)) if numbers else 'Auf Anfrage'
            variants_display.append(escape(variant) + ' · ' + escape(variant_status))
        if term and term not in ' '.join([name, product['category'], model, *variants, *sorted(matches)]).casefold():
            continue
        status = '<br>'.join(variants_display)
        if general:
            status += ('<br>' if status else '') + ('Billomat · Farbe offen · ' if variants else 'Billomat · ') + escape(', '.join(sorted(general)))
        status = status or 'Auf Anfrage'
        url = product.get('source') or ''
        official = urlparse(url)
        source = (f' · <a href="{escape(url)}" rel="noreferrer">Herstellerangaben</a>'
                  if official.scheme == 'https' and official.hostname in {'ajax.systems', 'support.ajax.systems'} else '')
        fields = (f'<input type="hidden" name="csrf" value="{escape(csrf)}">'
                  f'<input type="hidden" name="name" value="{escape(name)}">'
                  f'<input type="hidden" name="model" value="{escape(model)}">')
        if variants:
            choices = ''.join(f'<option>{escape(v)}</option>' for v in variants)
            fields += (f'<label>Ausführung<select required name="variant">'
                       f'<option value="" selected disabled>Bitte wählen</option>{choices}</select></label>')
        note = product.get('manufacturer_note')
        if note:
            status += '<br>' + escape(note)
        details = (f'<details><summary>Für Anfrage vormerken</summary><form method="post">{fields}'
                   '<button class="btn light" name="action" value="add">Vormerken</button></form></details>')
        detail = f'<br><small>Herstellermodell {escape(model)}</small>' if model else ''
        rows.append(f'<tr><td data-label="Modell"><strong>{escape(name)}</strong>{detail}{source}</td>'
                    f'<td data-label="Kategorie">{escape(product["category"])}</td>'
                    f'<td data-label="Ausführung">{status}{details}</td></tr>')
    try:
        page = int(args.get('page', '1'))
    except ValueError:
        page = 1
    pages = max(1, (len(rows) + 24) // 25)
    page = max(1, min(page, pages))
    navigation = []
    for number, label in ((page - 1, 'Zurück'), (page + 1, 'Weiter')):
        if 1 <= number <= pages:
            params = urlencode({'q': query, 'category': category, 'page': number})
            navigation.append(f'<a class="btn light" href="?{escape(params)}">{label}</a>')
    saved_rows = []
    for entry in saved:
        fields = ''.join(f'<input type="hidden" name="{k}" value="{escape(v)}">' for k, v in entry.items())
        caption = ' · '.join(escape(v) for v in entry.values() if v)
        saved_rows.append(f'<li>{caption} <form method="post">{fields}<input type="hidden" name="csrf" value="{escape(csrf)}">'
                          '<button class="btn light" name="action" value="remove">Entfernen</button></form></li>')
    shortlist = ('<section class="card" id="merkliste"><h2>Für dieses Projekt vorgemerkt</h2>'
                 '<p>Interne Merkliste für spätere Anfragen. Die Kalkulation verwendet die im Entwurf gewählten Billomat-Artikel.</p>'
                 + ('<ul>' + ''.join(saved_rows) + '</ul>' if saved_rows else '<p>Merkliste leer.</p>') + '</section>')
    total = len(rows)
    rows = rows[(page - 1) * 25:page * 25]
    return (f'<div class="back"><a href="{escape(back_url)}">← Angebotsentwurf</a></div>'
            f'{shortlist}<section class="card"><h1>Ajax-Herstellerkatalog</h1>'
            '<p>Für die Kalkulation den passenden Billomat-Artikel im Entwurf wählen. '
            '„Auf Anfrage“ bedeutet, dass im geladenen Artikelstamm keine exakte Namenszuordnung für diese Ausführung vorliegt.</p>'
            '<form method="get"><label>Modell, Farbe oder Artikelnummer'
            f'<input name="q" value="{escape(query)}"></label><label>Kategorie<select name="category">'
            f'<option value="">Alle Kategorien</option>{options}</select></label><button class="btn">Filtern</button></form>'
            f'<p>{total} {"Modell" if total == 1 else "Modelle"} gefunden · Seite {page} von {pages}</p><table><thead><tr><th>Modell</th><th>Kategorie</th><th>Ausführung</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>{" ".join(navigation)}</section>')
