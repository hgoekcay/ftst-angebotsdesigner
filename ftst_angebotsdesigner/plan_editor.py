"""Manual, non-destructive camera annotations on a library image."""
import base64
import hmac
import io
import json
import secrets
import uuid

from flask import abort, redirect, request, session
from PIL import Image, ImageDraw, ImageFont

from asset_library import catalog


def point_list(raw):
    points = json.loads(raw)
    if not isinstance(points, list) or len(points) > 64:
        raise ValueError
    labels = set()
    for point in points:
        if not isinstance(point, list) or len(point) != 3:
            raise ValueError
        x, y, label = point
        if any(type(v) is not int or not 0 <= v <= 10000 for v in (x, y)):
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
    size = max(8, round(min(picture.size) / 44))
    font = ImageFont.load_default(size=size)
    for x, y, label in points:
        px = round(x * (picture.width - 1) / 10000)
        py = round(y * (picture.height - 1) / 10000)
        # The central dot stays on the exact selected pixel, also near an edge.
        label_width = round(draw.textlength(str(label), font=font)) if label else 0
        width = 2*size + label_width + 6
        left = max(0, min(px+4, picture.width-width))
        top = max(0, min(py-size, picture.height-size-4))
        draw.rectangle((left, top, left+width-1, top+size+3), fill='white', outline='#183448')
        draw.rectangle((left+2, top+3, left+size, top+size), fill='#183448')
        draw.polygon([(left+size,top+size//2),(left+size+size//2,top+2),(left+size+size//2,top+size)],fill='#183448')
        if label:
            draw.text((left+2*size,top),str(label),font=font,fill='#183448')
        draw.ellipse((px-2, py-2, px+2, py+2), fill='#ab172c', outline='white')
    data = io.BytesIO()
    picture.save(data, format='PNG')
    if data.tell() > 2*1024*1024:
        raise ValueError
    return data.getvalue()


def register(app, base, ingress, escape, get_store, account):
    @app.route('/materials/<key>/plan', methods=['GET','POST'])
    def plan(key):
        store = get_store()
        source = catalog(store, account()).get(key)
        if not source or source.get('bundled') or source.get('plan_variant'):
            abort(404)
        nonce = session.setdefault('plan_nonce',secrets.token_hex(32))
        points = []
        if request.method == 'POST':
            if not hmac.compare_digest(request.form.get('csrf','').encode(),nonce.encode()):
                abort(403)
            try:
                if len(request.form['points']) > 4096:
                    raise ValueError
                points = point_list(request.form['points'])
                selected = int(request.form['selected'])
                if not -1 <= selected < len(points):
                    raise ValueError
                action = request.form['action']
                if action == 'set':
                    label = request.form.get('number','').strip()
                    point = [int(request.form['x']),int(request.form['y']),int(label) if label else None]
                    if selected == -1:
                        points.append(point)
                    else:
                        points[selected] = point
                    points = point_list(json.dumps(points))
                elif action == 'remove' and selected >= 0:
                    points.pop(selected)
                elif action != 'save' or not points:
                    raise ValueError
                image = render(source['path'],points)
            except (KeyError, TypeError, ValueError, OSError):
                abort(400,'Markierungen oder Bildgröße prüfen (maximal 2 MB).')
            if action == 'save':
                dest = uuid.uuid4().hex
                file = store.directory/'images'/(dest+'.png')
                with file.open('xb') as out:
                    out.write(image)
                try:
                    store.put_record(account(),'plan_reference',dest,dict(title='Plan – geplante Kamerapositionen',description='Kamerasymbol mit Punkt: geplante Montageposition. ' + source.get('title',''),category=source.get('category','Kombination')))
                except Exception:
                    file.unlink()
                    raise
                return redirect(ingress('materials'))
            url = 'data:image/png;base64,' + base64.b64encode(image).decode()
        else:
            url = ingress('materials/'+key)
        options = '<option value="-1">Neuer Punkt</option>'+''.join(f'<option value="{n}" data-number="{p[2] or ""}">Markierung {n+1}'+(f' · Nr. {p[2]}' if p[2] else '')+'</option>' for n,p in enumerate(points))
        body = f"""<div class="card"><h1>Geplante Kamerapositionen</h1><p>Für jede bestätigte Position auf den vorhandenen Punkt im Plan tippen. Zum Verschieben die Markierung auswählen und erneut auf den Plan tippen.</p>
        <form method="post" id="plan-form"><input type="hidden" name="csrf" value="{escape(nonce)}"><input type="hidden" name="points" value="{escape(json.dumps(points))}">
        <label>Markierung<select name="selected">{options}</select></label><label>Nummer im Plan (optional)<input type="number" min="1" max="999" name="number"></label>
        <input type="hidden" name="x"><input type="hidden" name="y"><button hidden name="action" value="set" type="submit"></button>
        <img id="plan-image" alt="Planvorschau – geplante Kamerapositionen" src="{url}" style="display:block;width:100%;height:auto;cursor:crosshair">
        <button name="action" value="remove" type="submit">Ausgewählte Markierung entfernen</button>
        <button name="action" value="save" type="submit" {'' if points else 'disabled'}>Als neue Planvariante speichern</button></form></div>
        <script src="{ingress('ui-assets/'+app.config['CHAT_ASSET_VERSION']+'/plan-editor.js')}" defer></script>"""
        return base('Plan markieren',body)
