"""Comparable-quality size gate. Compare complete encoded files against raw F."""
import gzip
import hashlib
import io

import cv2
import imagecodecs
import numpy as np
import PIL
from PIL import Image, ImageOps

from scene import SIZE, serialize

TOLERANCE = .02
MAX_ERROR = .27
SCALES = (256, 128, 64)
QUALITIES = (25, 55, 85)
JXL_DISTANCES = (6, 2, .5)
PALETTES = (2, 4, 16, 64, 256)
RESAMPLING = Image.Resampling
CODEC_POLICY = {
    'version': 7, 'scales': SCALES, 'qualities': QUALITIES, 'jxl_distances': JXL_DISTANCES,
    'palettes': PALETTES, 'pillow': PIL.__version__, 'imagecodecs': imagecodecs.__version__,
    'opencv': cv2.__version__, 'tolerance': TOLERANCE, 'max_error': MAX_ERROR,
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normalize(image):
    fitted = ImageOps.contain(image.convert('RGBA'), (SIZE, SIZE), RESAMPLING.LANCZOS)
    target = Image.new('RGB', (SIZE, SIZE))
    target.paste(fitted, ((SIZE - fitted.width)//2, (SIZE - fitted.height)//2), fitted.getchannel('A'))
    return target


def load_image(data, suffix, renderer):
    if suffix.lower() in ('.svg', '.svgz'):
        if suffix.lower()=='.svgz':
            with gzip.GzipFile(fileobj=io.BytesIO(data)) as compressed:
                data=compressed.read(16*1024*1024+1)
            if len(data)>16*1024*1024:
                raise ValueError('Expanded SVG exceeds 16 MiB')
        return renderer.svg(data)
    if suffix.lower() == '.jxl':
        return normalize(Image.fromarray(imagecodecs.jpegxl_decode(data)))
    with Image.open(io.BytesIO(data)) as source:
        return normalize(ImageOps.exif_transpose(source))


def features(image):
    rgb = np.asarray(image, dtype=np.float32) / 255
    # Soft foreground masks keep thin, antialiased geometry measurable.
    mask = np.max(rgb, axis=2).clip(0, .25) * 4
    edge = (cv2.dilate(mask, np.ones((3, 3), np.uint8))
            - cv2.erode(mask, np.ones((3, 3), np.uint8)))
    return rgb, mask, edge


def error(reference, candidate):
    a, am, ae = reference
    b, bm, be = features(candidate)
    union = np.maximum(am, bm)
    mask_error = np.abs(am - bm).sum() / max(1, union.sum())
    # Tolerate a one-pixel shift in the edge comparison.
    edge_kernel = np.ones((3, 3), np.uint8)
    unmatched = np.maximum(0, ae - cv2.dilate(be, edge_kernel)).sum()
    unmatched += np.maximum(0, be - cv2.dilate(ae, edge_kernel)).sum()
    edge_error = unmatched / max(1, ae.sum() + be.sum())
    color_error = (np.abs(a - b).mean(axis=2) * union).sum() / max(1, union.sum())
    return float(.45 * mask_error + .25 * edge_error + .30 * color_error)


def encoded(image, fmt, **options):
    output = io.BytesIO()
    image.save(output, format=fmt, **options)
    raw = output.getvalue()
    with Image.open(io.BytesIO(raw)) as decoded:
        rgb = decoded.convert('RGB').resize((SIZE, SIZE), RESAMPLING.LANCZOS)
    return raw, rgb


def rasters(image, scales=SCALES):
    for side in scales:
        small = image.resize((side, side), RESAMPLING.LANCZOS)
        for fmt, options in [('PNG', {'optimize':True}), ('WEBP', {'lossless':True, 'method':6}), ('JPEG2000', {'no_jp2':True})]:
            yield fmt, f'{side}-lossless', *encoded(small, fmt, **options)
        for count in PALETTES:
            indexed = small.quantize(colors=count)
            yield 'GIF', f'{side}-{count}colors', *encoded(indexed, 'GIF', optimize=True)
            yield 'PNG', f'{side}-{count}colors', *encoded(indexed, 'PNG', optimize=True, bits={2:1,4:2,16:4}.get(count,8))
        for q in QUALITIES:
            for fmt, options in [('JPEG', {'optimize':True}), ('WEBP', {'method':4}), ('AVIF', {'speed':8})]:
                yield fmt, f'{side}-q{q}', *encoded(small, fmt, quality=q, **options)
        pixels = np.asarray(small)
        for distance in (*JXL_DISTANCES, 0):
            raw = imagecodecs.jpegxl_encode(pixels, lossless=distance==0,
                                            distance=distance, effort=3, numthreads=1)
            decoded = Image.fromarray(imagecodecs.jpegxl_decode(raw, numthreads=1))
            yield 'JPEG XL', f'{side}-d{distance}', raw, decoded.resize((SIZE, SIZE), RESAMPLING.LANCZOS)


def svg(nodes):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{SIZE}" height="{SIZE}" viewBox="0 0 {SIZE} {SIZE}">'
            + ''.join(nodes) + '</svg>').encode()


def hex_color(rgb):
    s = ''.join(f'{int(c):02x}' for c in rgb)
    return '#' + (s[::2] if s[::2] == s[1::2] else s)


def traced_svg(image, count, epsilon):
    pixels = np.asarray(image.quantize(colors=count).convert('RGB'))
    colors = np.unique(pixels.reshape(-1, 3), axis=0)
    nodes = []
    for color in colors:
        if max(color) < 4:
            continue
        mask = np.all(pixels == color, axis=2).astype(np.uint8)
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        paths = []
        for contour in contours:
            pts = cv2.approxPolyDP(contour, epsilon, True)[:, 0]
            if len(pts) >= 3:
                paths.append('M' + ' '.join(f'{x} {y}' for x,y in pts) + 'z')
            elif len(pts) == 2:
                (x,y),(u,v)=pts
                nodes.append(f'<path stroke="{hex_color(color)}" d="M{x} {y} {u} {v}"/>')
            elif len(pts) == 1:
                x,y=pts[0]
                nodes.append(f'<path stroke="{hex_color(color)}" d="M{x} {y}h1"/>')
        if paths:
            nodes.append(f'<path fill="{hex_color(color)}" fill-rule="evenodd" d="{"".join(paths)}"/>')
    return svg(nodes)


def geometry_svg(shapes):
    import math
    nodes = []
    for s in reversed(shapes):
        color = '#000' if s.cutout else hex_color((s.r, s.g, s.b))
        if s.kind == 'point':
            nodes.append(f'<path stroke="{color}" stroke-width="2" d="M{s.x-1} {s.y}h2"/>')
        elif s.kind == 'line':
            nodes.append(f'<path stroke="{color}" d="M{s.x} {s.y} {s.u} {s.v}"/>')
        elif s.kind=='bar':
            half=s.u*s.v/255
            nodes.append(f'<rect fill="{color}" x="{s.x-s.u}" y="{s.y-half:.2f}" width="{2*s.u}" height="{2*half:.2f}"/>')
        elif s.kind == 'ring':
            paint=f'fill="{color}"' if s.v else f'fill="none" stroke="{color}"'
            nodes.append(f'<circle {paint} cx="{s.x}" cy="{s.y}" r="{s.u}"/>')
        elif s.kind == 'repeat':
            right=min(255,s.x+s.u)
            path=''.join(f'M{s.x-1+(right-s.x)*i/(s.n-1):.1f} {s.y+(s.v-s.y)*i/(s.n-1):.1f}h2' for i in range(s.n))
            nodes.append(f'<path stroke="{color}" stroke-width="2" d="{path}"/>')
        else:
            sides = s.n%16 if s.kind == 'polygon' else 3
            phase = math.tau*((s.v//2)/128-.5) if s.kind=='polygon' else 0
            angles = (phase+math.tau*i/sides for i in range(sides))
            pts = ' '.join(f'{s.x+s.u*math.sin(a):.1f} {s.y-s.u*math.cos(a):.1f}' for a in angles)
            paint=f'fill="none" stroke="{color}"' if s.kind=='polygon' and not s.v%2 else f'fill="{color}"'
            nodes.append(f'<path {paint} d="M{pts}z"/>')
    return svg(nodes)


def source_encodings(source):
    raw = source.read_bytes()
    yield source.suffix.upper().lstrip('.'), 'supplied', raw
    if source.suffix.lower() == '.svg':
        yield 'SVGZ', 'supplied-gzip', gzip.compress(raw, compresslevel=9, mtime=0)


def competitors(target, shapes, renderer, source=None, render=None, geometry=()):
    if source is not None:
        encodings = source_encodings(source)
        fmt, variant, raw = next(encodings)
        decoded = load_image(raw, source.suffix, renderer)
        yield fmt, variant, raw, decoded
        for fmt, variant, raw in encodings:
            yield fmt, variant, raw, decoded
    vectors=list(geometry)
    if shapes is not None:
        vectors.append(('geometry', geometry_svg(shapes)))
    vectors.extend((f'trace-{colors}-{eps}',traced_svg(target,colors,eps))
                   for colors in (4,16) for eps in (.5,1.5))
    for (name,raw), image in zip(vectors,renderer.svg_batch([v[1] for v in vectors]),strict=True):
        yield 'SVG', name, raw, image
        yield 'SVGZ', name, gzip.compress(raw,compresslevel=9,mtime=0), image
    yield from rasters(target)
    # An approximation of the F render itself is also a valid alternative.
    if render is not None and render.tobytes() != target.tobytes():
        yield from ((fmt, 'from-render-'+name, raw, decoded)
                    for fmt,name,raw,decoded in rasters(render))


def decision(f, f_error, alternatives, max_error=MAX_ERROR):
    size = len(f.encode('utf-8'))
    best = min((rec for rec in alternatives if rec['error'] <= f_error+TOLERANCE),
               key=lambda rec: (rec['bytes'],rec['error'],rec['format']), default=None)
    if best is None:
        raise RuntimeError('Missing a comparable encoding; lossless PNG should always qualify')
    return {'accepted': f_error <= max_error and size <= best['bytes'],
            'quality_passed': f_error <= max_error, 'size_passed': size <= best['bytes'],
            'f_bytes':size,
            'f_error':f_error, 'smallest':best}


def compare(target, render, shapes, renderer, source=None, max_error=MAX_ERROR):
    return compare_f(target, render, serialize(shapes), renderer, source, max_error, shapes)


def compare_f(target, render, f, renderer, source=None, max_error=MAX_ERROR, shapes=None, geometry=()):
    reference = features(target)
    f_error = error(reference, render)
    def candidates():
        ceiling = float('inf')
        for fmt,variant,raw,decoded in competitors(target,shapes,renderer,source,render,geometry):
            if len(raw)>ceiling:
                continue
            delta=error(reference,decoded)
            if delta<=f_error+TOLERANCE:
                ceiling=len(raw)
                yield {'format':fmt,'variant':variant,'bytes':len(raw),'error':delta,'sha256':digest(raw)}
    records=candidates()
    return decision(f,f_error,records,max_error)


def smoke(renderer):
    image=Image.new('RGB',(SIZE,SIZE))
    image.paste((0,255,191),(32,32,100,100))
    records=list(rasters(image,(64,)))
    assert {r[0] for r in records} == {'PNG','GIF','JPEG','WEBP','AVIF','JPEG XL','JPEG2000'}
    assert all(len(r[2]) and r[3].size==(SIZE,SIZE) for r in records)
    renderer.svg(svg(['<path stroke="#fff" d="M1 1h50"/>']))
