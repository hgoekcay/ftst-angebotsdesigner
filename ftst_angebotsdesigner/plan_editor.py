"""Manual, immutable camera-plan variants, scoped to the current image library."""
import base64
import hashlib
import hmac
import io
import json
import math
import secrets
import uuid
from pathlib import Path

from flask import abort, redirect, request, session
from PIL import Image, ImageDraw, ImageFont

from asset_library import catalog


DIRECTIONS = ('rechts', 'rechts unten', 'unten', 'links unten',
              'links', 'links oben', 'oben', 'rechts oben')


def point_list(raw):
    points = json.loads(raw)
    if not isinstance(points, list) or len(points) > 64:
        raise ValueError
    labels, locations = set(), set()
    for point in points:
        if not isinstance(point, list) or len(point) not in (3, 4):
            raise ValueError
        x, y, label = point[:3]
        if any(type(v) is not int or not 0 <= v <= 10000 for v in (x, y)):
            raise ValueError
        if (x, y) in locations:
            raise ValueError
        locations.add((x, y))
        if len(point) == 4 and (type(point[3]) is not int or point[3] not in range(0, 360, 45)):
            raise ValueError
        if label is not None:
            if type(label) is not int or not 1 <= label <= 999 or label in labels:
                raise ValueError
            labels.add(label)
    return points


def render(path, points):
    with Image.open(path) as source:
        picture = source.copy() if source.mode in ('RGB', 'RGBA') else source.convert('RGBA')
    draw = ImageDraw.Draw(picture)
    size = max(9, round(min(picture.size) / 28))
    font = ImageFont.load_default(size=size)
    dots = [(round(p[0] * (picture.width - 1) / 10000),
             round(p[1] * (picture.height - 1) / 10000)) for p in points]
    occupied = []
    for index, (point, (px, py)) in enumerate(zip(points, dots)):
        if any(abs(px-x) <= 6 and abs(py-y) <= 6 for x, y in dots[:index]):
            raise ValueError
        label = point[2]
        width = 2*size + (math.ceil(draw.textlength(str(label), font=font)) if label else 0) + 6
        height = 2*size
        # Shift only the badge near edges. A hidden label must not become a second assignment.
        for left, top in ((px+4, py-size), (px-width-4, py-size),
                          (px-size, py+4), (px-size, py-height-4)):
            left = max(0, min(left, picture.width-width))
            top = max(0, min(top, picture.height-height))
            right, bottom = left+width, top+height
            if width > picture.width or height > picture.height:
                raise ValueError
            if any(left-3 <= x < right+3 and top-3 <= y < bottom+3 for x, y in dots):
                continue
            if not any(left < r and right > l and top < b and bottom > t for l,t,r,b in occupied):
                break
        else:
            raise ValueError
        occupied.append((left, top, right, bottom))
        ink = '#183448'
        draw.rectangle((left, top, right-1, bottom-1), fill='white', outline=ink)
        angle = math.radians(point[3] if len(point) == 4 else 0)
        co, si = math.cos(angle), math.sin(angle)

        def vertex(a, b):
            return (round(left+size+size*(a*co-b*si)), round(top+size+size*(a*si+b*co)))

        draw.polygon([vertex(-.7,-.4), vertex(.15,-.4), vertex(.15,.4), vertex(-.7,.4)],fill=ink)
        draw.polygon([vertex(.05,0), vertex(.68,-.4), vertex(.68,.4)],fill=ink)
        if len(point) == 4:
            draw.line([vertex(.78,-.37), vertex(.78,.37)],fill='#ab172c',width=max(1,size//9))
        if label:
            draw.text((left+2*size, top+size), str(label), font=font, fill=ink, anchor='lm')
    for px, py in dots:
        draw.ellipse((px-3, py-3, px+3, py+3), fill='#ab172c', outline='white')
    data = io.BytesIO()
    picture.save(data, format='PNG')
    if data.tell() > 2*1024*1024:
        raise ValueError
    return data.getvalue()


def register(app, base, ingress, escape, get_store, account):
    @app.route('/materials/<key>/plan', methods=['GET','POST'])
    def plan(key):
        store, identity = get_store(), account()
        images = catalog(store, identity)
        entry = images.get(key)
        if not entry or entry.get('bundled'):
            abort(404)
        points, source_key = [], key
        saved = None
        if entry.get('plan_variant'):
            record = store.record(identity, 'plan_reference', key) or {}
            saved = record.get('plan_editor')
            if not isinstance(saved, dict) or saved.get('version') != 1:
                abort(404)
            source_key = saved.get('source')
            try:
                points = point_list(json.dumps(saved.get('points')))
            except (TypeError, ValueError):
                abort(409)
        source = images.get(source_key)
        if not source or source.get('bundled') or source.get('plan_variant'):
            abort(409, 'Originalplan ist nicht mehr verfügbar.')
        # Hash and draw the same bytes, even if the source changes during this request.
        data = Path(source['path']).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if saved and saved.get('sha256') != digest:
            abort(409, 'Originalplan hat sich geändert. Die bisherige Variante bleibt erhalten.')
        nonce = session.setdefault('plan_nonce', secrets.token_hex(32))
        token = hmac.digest(nonce.encode(), json.dumps([identity,key,source_key,digest]).encode(), 'sha256').hex()
        if request.method == 'POST':
            if not hmac.compare_digest(request.form.get('csrf','').encode(), token.encode()):
                abort(403, 'Plan neu öffnen und Original prüfen.')
            try:
                if len(request.form['points']) > 4096:
                    raise ValueError
                points = point_list(request.form['points'])
                selected = int(request.form['selected'])
                if not -1 <= selected < len(points):
                    raise ValueError
                action = request.form['action']
                if action in ('set', 'adjust'):
                    if action == 'adjust' and selected < 0:
                        raise ValueError
                    label = request.form.get('number','').strip()
                    angle = request.form.get('angle','').strip()
                    coords = (points[selected][:2] if action == 'adjust' else
                              [int(request.form['x']), int(request.form['y'])])
                    point = coords + [int(label) if label else None]
                    if angle:
                        point.append(int(angle))
                    if selected == -1:
                        points.append(point)
                    else:
                        points[selected] = point
                    points = point_list(json.dumps(points))
                elif action == 'remove' and selected >= 0:
                    points.pop(selected)
                elif action != 'save' or not points:
                    raise ValueError
                image = render(io.BytesIO(data), points)
            except (KeyError, TypeError, ValueError, OSError):
                abort(400,'Positionen, Abstand, eindeutige Nummern und Bildgröße prüfen (maximal 2 MB).')
            if action == 'save':
                dest = uuid.uuid4().hex
                file = store.directory/'images'/(dest+'.png')
                with file.open('xb') as out:
                    out.write(image)
                try:
                    store.put_record(identity,'plan_reference',dest,dict(
                        title='Plan – geplante Kamerapositionen',
                        description='Punkt: Montageort. Rote Kante: gewählte Blickrichtung. ' + source.get('title',''),
                        category=source.get('category','Kombination'),
                        plan_editor=dict(version=1,source=source_key,sha256=digest,points=points)))
                except Exception:
                    file.unlink()
                    raise
                return redirect(ingress('materials'))
            url = 'data:image/png;base64,' + base64.b64encode(image).decode()
        else:
            url = ingress('materials/'+key)
        options = '<option value="-1">Neuer Punkt</option>'
        for n,p in enumerate(points):
            angle = p[3] if len(p)==4 else ''
            number = p[2] or ''
            caption = (f'Kamera Nr. {number}' if number else f'Markierung {n+1} ohne Nummer')
            if angle != '':
                caption += f' · {angle}°'
            options += f'<option value="{n}" data-number="{number}" data-angle="{angle}">{caption}</option>'
        angles = ''.join(f'<option value="{i*45}">{i*45}° · {label}</option>' for i,label in enumerate(DIRECTIONS))
        body = f"""<div class="card"><h1>Geplante Kamerapositionen</h1>
        <p>Eine bestätigte Position im Plan antippen. Zum Verschieben zuerst die Markierung auswählen.</p>
        <form method="post" id="plan-form"><input type="hidden" name="csrf" value="{escape(token)}"><input type="hidden" name="points" value="{escape(json.dumps(points))}">
        <label>Markierung<select name="selected">{options}</select></label>
        <label>Kamera-Nr. laut Plan (optional)<input type="number" min="1" max="999" name="number" inputmode="numeric"></label>
        <label>Blickrichtung im Plan<select name="angle"><option value="">Keine Angabe</option>{angles}</select></label>
        <input type="hidden" name="x"><input type="hidden" name="y"><button hidden name="action" value="set" type="submit"></button>
        <button type="submit" class="btn light" name="action" value="adjust" disabled>Nummer und Richtung übernehmen</button>
        <img id="plan-image" alt="Planvorschau – geplante Kamerapositionen" src="{url}" style="display:block;width:100%;height:auto;cursor:crosshair;margin:12px 0">
        <p class="small">Punkt = Montageort · Rote Kante = gewählte Blickrichtung. Die Nummer wird manuell vergeben.</p>
        <button class="btn light" name="action" value="remove" type="submit" disabled>Ausgewählte Markierung entfernen</button>
        <button class="btn" name="action" value="save" type="submit" {'' if points else 'disabled'}>Als neue Planvariante speichern</button></form></div>
        <script src="{ingress('ui-assets/'+app.config['CHAT_ASSET_VERSION']+'/plan-editor.js')}" defer></script>"""
        return base('Plan markieren',body)
