"""Projection helpers shared by the native group fitters."""
import numpy as np

from compare import hex_color, svg
from scene import Camera, SIZE

CAMERA = Camera(2, .5)


def world(points, camera=CAMERA):
    xy = (points + .5 - SIZE / 2) / (SIZE / 2) * (1, -1)
    radius = np.linalg.norm(xy, axis=1)
    scale = np.tan(radius / camera.vp) / np.maximum(radius, 1e-9) / camera.vu
    return xy * scale[:, None]


def projected_svg(renderer):
    groups = renderer.page.evaluate('''() => Np.map((_, j) => {
        const i = Np[Np.length-j-1];
        const mode = D[i][16] + D[i-D[i][2]][16];
        const start = dvi[j], end = dvi[j+1];
        const color = Bdc.slice(start,start+3).map(c => Math.round(255*c));
        const xy = [];
        for (let k=start; k<end; k+=4) {
            xy.push([(1+Bdv[k]/Bdv[k+3])*SW/2, (1-Bdv[k+1]/Bdv[k+3])*SH/2]);
        }
        return {mode, color, xy};
    })''')
    vectors = []
    for digits in (0, 1, 2):
        paths = {}
        for group in groups:
            mode = group['mode']
            if not group['xy'] or mode not in (1, 2, 3, 4, 5, 7):
                continue
            color = hex_color(group['color'])
            paint = f'fill="none" stroke="{color}"' if mode in (2, 3, 4) else f'fill="{color}"'
            points = [f'{x:.{digits}f} {y:.{digits}f}' for x, y in group['xy']]
            if mode == 1:
                data = ''.join('M'+point+'m-1 -1h2v2h-2z' for point in points)
            elif mode in (2, 5):
                size = 2 if mode == 2 else 3
                data = ''.join('M'+' '.join(points[i:i+size])+('z' if mode == 5 else '')
                               for i in range(0, len(points)-size+1, size))
            else:
                data = 'M'+' '.join(points)+('z' if mode in (3, 7) else '')
            paths.setdefault(paint, []).append(data)
        vectors.append((f'projected-{digits}', svg([
            f'<path {paint} d="{"".join(parts)}"/>' for paint, parts in paths.items()])))
    return vectors
