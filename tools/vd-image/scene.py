"""Bounded image-space primitives and the canonical VD serializer."""
import math
from dataclasses import dataclass, replace

SIZE = 256
MAX_SHAPES = 32
KINDS = ('point', 'line', 'ring', 'polygon', 'repeat', 'triangle', 'bar')


@dataclass(frozen=True)
class Shape:
    kind: str
    x: int
    y: int
    u: int
    v: int
    n: int
    r: int
    g: int
    b: int

    def __post_init__(self):
        if self.kind not in KINDS or any(type(value) is not int or not 0 <= value < 256
                                        for value in self.values()):
            raise ValueError('Expected a supported shape and eight byte parameters')
        count = self.n - 16 if self.kind=='polygon' and self.n>=16 else self.n
        limit = {'polygon': (3, 12), 'repeat': (2, 32)}.get(self.kind, (0, 0))
        if not limit[0] <= count <= limit[1] or (count!=self.n and self.v%2!=1):
            raise ValueError('Invalid repetition or polygon count')
        if self.kind in ('point', 'triangle') and self.v:
            raise ValueError('This shape has no v parameter')
        if self.kind == 'ring' and self.v not in (0,1,2):
            raise ValueError('Ring v must select outline, fill, or cutout')
        if self.kind=='bar' and (not 1<=self.u<=160 or not self.v):
            raise ValueError('A bar needs a half width from 1 to 160 and positive thickness')
        if self.kind == 'point' and self.u:
            raise ValueError('A point uses the viewport point size')
        if self.kind in ('repeat', 'ring', 'polygon', 'triangle', 'bar') and not self.u:
            raise ValueError('Expected a nonzero extent')

    def values(self):
        return self.x, self.y, self.u, self.v, self.n, self.r, self.g, self.b

    def record(self):
        return [self.kind, *self.values()]

    @property
    def cutout(self):
        return self.kind=='ring' and self.v==2 or self.kind=='polygon' and self.n>=16


def number(x, places=3):
    s = f'{x:.{places}f}'
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    if s in ('0', '-0'):
        return '0'
    return s.replace('0.', '.', 1) if s.startswith(('0.', '-0.')) else s


def position(x, y):
    x, y = (x - 128) / 128, (128 - y) / 128
    radius = math.hypot(x, y)
    stretch = math.tan(radius) / radius if radius else 1
    return x * stretch, y * stretch


def prop(name, base, spread=0, default=0, *, places=3):
    amount = number(base, places)
    variation = number(spread, places)
    if variation == '0' and amount == number(default, places):
        return ''
    return '*' + ('' if amount == '1' else amount) + name + ('' if variation == '0' else '±' + variation)


def line_parameters(x, y, u, v):
    ax, ay = position(x, y)
    bx, by = position(u, v)
    return prop('x', bx, bx - ax) + prop('y', by, by - ay)


def child_form(s, center, radius=None):
    if s.kind == 'point':
        child = 'p' + center
    elif s.kind == 'line':
        child = 'ln*-2' + line_parameters(s.x, s.y, s.u, s.v) + '*2a'
    elif s.kind == 'repeat':
        x,y=position(s.x,s.y)
        bx, by = position(min(255, s.x + s.u), s.v)
        dx, dy = (bx - x) * s.n / (s.n - 1) / 2, (by - y) * s.n / (s.n - 1) / 2
        child = 'p*-'+str(s.n)+prop('x', x+dx, dx)+prop('y', y+dy, dy)
    elif s.kind=='bar':
        radius=math.sqrt(2)*math.tan(s.u/128)
        tilt=math.acos(s.v/255)/math.tau
        child='bar*-4'+center+prop('u',radius)+'*.125v±.5'+prop('w',tilt)+'*7a'
    else:
        radius = math.tan(s.u / 128) if radius is None else radius
        if s.kind == 'triangle':
            # VD's draw type 5 emits a triangle from three successive points.
            child = 't*-3'+center+prop('u', radius)+'*.5v±.5*5a'
        else:
            count = 48 if s.kind == 'ring' else s.n%16
            # The low bit selects fill. Polygons store a turn in the remaining bits.
            angle = prop('v', (s.v//2)/128 if s.kind=='polygon' else 0, .5)
            mode = '*-7a' if s.cutout else '*7a' if s.v%2 else '*3a'
            child = 'o*-' + str(count) + center + prop('u', radius) + angle + mode
    # p, o, and t are reserved property names in the VD parser.
    child = {'p':'pt', 'o':'out', 't':'tri'}.get(child[0], child[0]) + child[1:]
    return child


def spread_properties(axes, places, tolerance=.012):
    n=len(places)
    start,end=places[0],places[-1]
    step=tuple((z-a)/(n-1) for a,z in zip(start,end))
    if any(math.dist(p,tuple(a+j*d for a,d in zip(start,step)))>tolerance
           for j,p in enumerate(places)):
        return None
    return ''.join(prop(axis,z-d*n/2,d*n/2,default=int(axis=='u'))
                   for axis,z,d in zip(axes,end,step))


def parent_spread(centers):
    if math.dist(centers[0],centers[-1])<.002*(len(centers)-1):
        return None
    return spread_properties('xy',centers)


def arc_spread(centers):
    # Subtract the first point before solving for the circle center.
    x0,y0=centers[0]
    ax,ay=(v-u for v,u in zip(centers[len(centers)//2],centers[0]))
    bx,by=(v-u for v,u in zip(centers[-1],centers[0]))
    det=2*(ax*by-ay*bx)
    if abs(det)<1e-5:
        return None
    a,b=ax*ax+ay*ay,bx*bx+by*by
    x,y=x0+(a*by-b*ay)/det,y0+(ax*b-bx*a)/det
    radius=math.hypot(x0-x,y0-y)
    if not .04<=radius<=1.75:
        return None
    if any(abs(math.hypot(px-x,py-y)-radius)>.012 for px,py in centers):
        return None
    turns=[]
    for px,py in centers:
        t=math.atan2(px-x,py-y)/math.tau
        if turns:
            t+=round(turns[-1]-t)
        turns.append(t)
    if not .1<=abs(turns[-1]-turns[0])<=.98:
        return None
    sweep=spread_properties('v',[(t,) for t in turns],tolerance=.012/max(radius,.2)/math.tau)
    if sweep is None:
        return None
    return prop('x',x)+prop('y',y)+sweep, prop('y',radius)


def repeated_child(parts):
    s=parts[0]
    centers=[position(p.x,p.y) for p in parts]
    linear=parent_spread(centers)
    if all(p.u==s.u for p in parts):
        if linear is not None:
            return linear,child_form(s,'')
        if len(parts)>=3 and (s.kind=='point' or s.kind=='ring'):
            arc=arc_spread(centers)
            if arc:
                return arc[0],child_form(s,arc[1])
    elif linear is not None and len(parts)>=3:
        # Normalize the child's radius so the parent's u scales every copy.
        radii=[math.tan(p.u/128) for p in parts]
        unit=max(radii)
        if min(radii)<=0 or unit<=0:
            return None
        scale=spread_properties('u',[(r/unit,) for r in radii],tolerance=.012/unit)
        if scale is not None:
            return linear+scale,child_form(s,'',unit)
    return None


def repeated_motif(shapes):
    """Recognize a sequence of two-part rows in their authored order."""
    stride=2 if len(shapes)>=4 and shapes[0].kind=='ring' else 1
    if len(shapes)<3 or len(shapes)%stride:
        return None
    rows=[shapes[i:i+stride] for i in range(0,len(shapes),stride)]
    if any(row[-1].kind!='bar' or (stride==2 and row[0].kind!='ring') for row in rows):
        return None
    def signature(row):
        return tuple((s.kind,*s.values()[2:]) for s in row)
    if any(signature(row)!=signature(rows[0]) for row in rows):
        return None
    points=[[position(s.x,s.y) for s in row] for row in rows]
    row_centers=[p[-1] for p in points]
    parent=parent_spread(row_centers)
    if parent is None:
        return None
    offsets=[tuple(a-b for a,b in zip(p,row_centers[0])) for p in points[0]]
    if any(math.dist(d,tuple(a-b for a,b in zip(p,center)))>.018
           for row,center in zip(points,row_centers) for d,p in zip(offsets,row)):
        return None
    parts=[]
    for (dx,dy),s in zip(offsets,rows[0]):
        offset=prop('x',-dy)+prop('y',dx)
        color=''.join(prop(ch,v/255,default=1) for ch,v in zip('rgb',(s.r,s.g,s.b)))
        parts.append(child_form(s,offset)+color)
    return 'list*-'+str(len(rows))+parent+'*.25v='+'+'.join(parts)


def serialize(shapes):
    if not 1 <= len(shapes) <= MAX_SHAPES or any(not isinstance(s, Shape) for s in shapes):
        raise ValueError(f'Expected 1 to {MAX_SHAPES} validated shapes')
    motif=repeated_motif(shapes)
    if motif:
        return motif
    names=dict(point='pt',line='line',ring='ring',polygon='poly',repeat='row',triangle='tri',bar='band')
    groups=[]
    i=0
    while i<len(shapes):
        s=shapes[i]
        color=''.join(prop(ch,value/255,default=1) for ch,value in zip('rgb',(s.r,s.g,s.b)))
        name=names[s.kind]+(str(i) if i else '')
        end=i+1
        if s.kind in ('point','ring','polygon','triangle') and not s.cutout:
            # Additive copies commute, but never move a group across a cutout.
            signature=(s.kind,*s.values()[3:])
            while end<len(shapes) and (shapes[end].kind,*shapes[end].values()[3:])==signature:
                end+=1
        for count in range(end-i,1,-1):
            fit=repeated_child(shapes[i:i+count])
            if fit is not None:
                spread,child=fit
                groups.append(name+'*-'+str(count)+spread+color+'='+child)
                i+=count
                break
        else:
            x,y=position(s.x,s.y)
            if s.kind=='bar':
                groups.append(name+prop('x',x)+prop('y',y)+color+'*.25v='+child_form(s,''))
            else:
                groups.append(name+color+'='+child_form(s,prop('x',x)+prop('y',y)))
            i+=1
    return ','.join(groups)


@dataclass(frozen=True)
class Camera:
    vp: float = 1
    vu: float = 1
    vs: float = 2
    vb: float = 0
    bb: int = 1

    def __post_init__(self):
        for name, minimum in (('vp', .031), ('vu', .000001)):
            value = getattr(self,name)
            if type(value) not in (int,float) or not minimum <= value <= 32:
                raise ValueError(f'{name.upper()} must be a finite number between {minimum:g} and 32')
            object.__setattr__(self,name,round(value,12 if value<.031 else 3))
        for name, minimum in (('vs', .001), ('vb', 0)):
            value = getattr(self, name)
            if type(value) not in (int,float) or not math.isfinite(value) or value < minimum:
                raise ValueError('VS must be positive and VB must be nonnegative, both finite')
            object.__setattr__(self,name,round(value,3))
        if type(self.bb) is not int or self.bb not in (0, 1):
            raise ValueError('Bb must select opaque or additive rendering')

    def values(self):
        values = {'VP':self.vp, 'Vu':self.vu}
        if self.vs != 2:
            values['VS'] = self.vs
        if self.vb:
            values['VB'] = self.vb
        if self.bb == 0:
            values['Bb'] = 0
        return values

    def point_size(self):
        literal = number(self.vs)
        return literal if '.' in literal else literal+'.0'

    def g(self):
        rules = [key+'='+number(value,12 if value<.031 else 3)
                 for key,value in (('VP', self.vp), ('Vu', self.vu)) if value != 1]
        if self.vs != 2:
            rules.append("VS='"+self.point_size()+"'")
        if self.vb:
            rules.append('VB='+number(self.vb))
        if self.bb == 0:
            rules.append('Bb=0')
        return ','.join(rules) or '//'


def document(f, camera=Camera()):
    return ('D_Image_VD;SW:256;SH:256;VS:'+camera.point_size()+';LS:1;VB:'+number(camera.vb)
            +('' if camera.bb else ';Bb:0')+';G:'+camera.g()+';F:'+f+';\n')


def with_value(shape, index, value):
    field = tuple(Shape.__dataclass_fields__)[index + 1]
    try:
        return replace(shape, **{field: min(255, max(0, value))})
    except ValueError:
        return shape
