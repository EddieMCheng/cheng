"""Small line assemblies. Keep the 3-D endpoints separate from the VD sampler."""
from dataclasses import dataclass
from math import cos, sin, tau

O = (0,0,0)


def num(x):
    return f'{x:.5f}'.rstrip('0').rstrip('.').replace('0.', '.', 1) if abs(x)<1 else f'{x:.5f}'.rstrip('0').rstrip('.')


def pos(xyz,delta=O):
    return ''.join('*'+('' if x==1 else num(x))+k+('±'+num(d) if d else '')
                   for k,x,d in zip('xyz',xyz,delta) if abs(x)>1e-8 or abs(d)>1e-8)


def add(a,b):
    return tuple(x+y for x,y in zip(a,b))


def mul(a,k):
    return tuple(x*k for x in a)


@dataclass
class Wire:
    f: str
    edges: list

    def __add__(self,other):
        return Wire(','.join(filter(None,[self.f,other.f])), self.edges+other.edges)


def group(*parts):
    return Wire(','.join(p.f for p in parts), [e for p in parts for e in p.edges])


def line(a,b):
    return a,b


def path(*points):
    return list(zip(points,points[1:]))


def draw(*edges,origin=O,step=O,count=1,spin=False):
    """The k-th parent samples (k+1)/count. A two-point child samples 0 and 1/2."""
    assert edges and count>0
    d=mul(step,count/2)
    shift=add(origin,mul(step,count/2-1))
    # Compensate for the half-turn implicit in ±.5 on an odd-sized ring.
    rotation='*.5w±.5' if count%2 else '*w±.5'
    parent='P'+('*-'+str(count) if count>1 else '')+pos(shift,d)+(rotation if spin else '')+'*a'
    children=[]
    for a,b in edges:
        def body(a,b):
            return 'K*-2'+pos(b,add(b,mul(a,-1)))
        children.append(min(body(a,b),body(b,a),key=len))
    segments=[]
    for i in range(count):
        theta=tau*i/count if spin else 0
        def world(p):
            x,y,z=p
            point=(x*cos(theta)-z*sin(theta),y,z*cos(theta)+x*sin(theta))
            return add(add(origin,mul(step,i)),point)
        segments.extend((world(a),world(b)) for a,b in edges)
    return Wire(parent+'='+'+'.join(children),segments)


def stroke(*points):
    return draw(*path(*points))


def pair(axis,d,*edges):
    v=[0,0,0]
    v['xyz'.index(axis)]=d
    return draw(*edges,origin=mul(v,-1),step=mul(v,2),count=2)


def grid(n,start,step,*edges):
    return draw(*edges,origin=start,step=step,count=n)


def rect(x,y,z,a,b,c):
    # Half-extents, one zero for the normal to the rectangle.
    u,v=[tuple(r if j==i else 0 for j in range(3)) for i,r in enumerate((a,b,c)) if r]
    p=[add((x,y,z),add(mul(u,i),mul(v,j))) for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    return path(*p,p[0])


def frame(x,y,z,a,b,c):
    return draw(*rect(x,y,z,a,b,c))


def box(x,y,z,a,b,c):
    # Three repeated edge pairs. Use the same body for translated boxes.
    return (grid(2,(x-a,y,z),(2*a,0,0),*rect(0,0,0,0,b,c))+
            grid(2,(x,y-b,z),(0,2*b,0),*(((-a,0,i*c),(a,0,i*c)) for i in (-1,1))))


def posts(x,y,z,a,b,c):
    return grid(2,(x-a,y,z),(2*a,0,0),*(((0,-b,k*c),(0,b,k*c)) for k in (-1,1)))


def ring(x,y,z,r,axis='y',n=24):
    phase={'x':'*o±.5','y':'*.25v*w±.5','z':'*v±.5'}[axis]
    if n%2:
        phase=phase[:-5]+'*.5'+phase[-4:]
    pts=[]
    for j in range(n):
        co,si=cos(tau*j/n)*r,sin(tau*j/n)*r
        pts.append(add((x,y,z),{'x':(0,co,-si),'y':(co,0,si),'z':(si,co,0)}[axis]))
    return Wire('P=K*-'+str(n)+pos((x,y,z))+('*'+num(r) if r!=1 else '*')+'u'+phase+'*3a',path(*pts,pts[0]))


def lathe(x,z,*profile,n=8,sides=24):
    """Ordered (height,radius) pairs describe a turned solid."""
    rims=[ring(x,y,z,r,'y',sides) for y,r in profile if r]
    spokes=draw(*path(*[(r,y,0) for y,r in profile]),origin=(x,0,z),count=n,spin=True)
    return group(*rims,spokes)


def tube(x,y,z,r,h,axis='y',n=8):
    if axis=='y':
        return lathe(x,z,(y-h,r),(y+h,r),n=n)
    along=(h,0,0) if axis=='x' else (0,0,h)
    def pt(i,k):
        a,b=r*cos(tau*i/n),r*sin(tau*i/n)
        return add((x,y,z),(k*h,a,b) if axis=='x' else (a,b,k*h))
    return group(*(ring(*add((x,y,z),mul(along,k)),r,axis) for k in (-1,1)),
                 draw(*[(pt(i,-1),pt(i,1)) for i in range(n)]))


def wheel(x,y,z,r):
    return ring(x,y,z,r,'z')+draw(((x-r,y,z),(x+r,y,z)),((x,y-r,z),(x,y+r,z)))


def arch(x,y,z,r,h):
    return draw(*path((x,y+h,z),(x+r*.7,y+h,z),(x+r,y,z),(x+r*.7,y-h,z),(x,y-h,z)))


def roof(x,y,z,a,b,c):
    return group(*(stroke((x-a,y,z+t*c),(x,y+b,z+t*c),(x+a,y,z+t*c)) for t in [-1,1]),
                 stroke((x,y+b,z-c),(x,y+b,z+c)))


def item(names,use,base,*parts):
    names=names.split('|')
    key=names[0].replace(' ','-')
    assert key not in OBJECTS
    OBJECTS[key]=dict(names=names,use=use,parts=[('body',base),*parts])


OBJECTS={}
# Furniture and fittings
seat=frame(0,0,0,10,0,9)+posts(0,-9,0,9,9,8)
back=stroke((-9,0,-8),(-9,18,-8),(9,18,-8),(9,0,-8))
arms=pair('x',9,((0,8,-8),(0,8,7)),((0,8,7),(0,0,7)))
slats=grid(3,(-5,0,-8),(5,0,0),((0,0,0),(0,18,0)))
item('chair|dining chair|wooden chair','a seat with a tall back at the dining table',seat+back,('armrests',arms),('back slats',slats))
item('stool|bar stool|round stool','a high round seat at a bar',tube(0,15,0,11,1)+posts(0,0,0,7,14,7),('footrest',ring(0,-6,0,10)))
top=box(0,9,0,19,1,11)
legs=posts(0,-3,0,17,11,9)
item('table|dining table|kitchen table','a flat surface on four legs for dining',top+legs,('lower shelf',frame(0,-8,0,17,0,9)),('drawer',box(0,5,6,9,3,5)))
item('desk|writing desk|office desk','a work surface for writing with a cabinet on one end',top+pair('z',9,((-17,8,0),(-17,-14,0)))+box(11,-3,0,7,11,10),('drawer handles',grid(3,(11,-10,11),(0,7,0),((-3,0,0),(3,0,0)))))
item('bench|park bench|garden bench','a long outdoor seat in a park',frame(0,-4,0,22,0,7)+posts(0,-10,0,17,6,6)+pair('x',17,((0,-4,-6),(0,11,-8)))+frame(0,9,-8,22,4,0))
item('sofa|couch|settee','a long upholstered seat in the living room',box(0,-6,0,21,5,9)+box(0,4,-8,21,7,2),('side arms',pair('x',20,*rect(0,0,1,0,5,8))),('seat seams',pair('x',7,((0,-1,-6),(0,-1,9)))))
item('bed|double bed|bedstead','a frame and mattress for sleeping',box(0,-4,0,13,4,20)+posts(0,-10,0,12,2,18)+frame(0,2,-20,13,9,0),('pillow',box(0,2,-13,10,2,4)),('footboard',frame(0,-3,20,13,5,0)))
item('bookcase|bookshelf|shelving unit','a tall set of shelves for books',box(0,0,0,13,21,6)+grid(4,(0,-13,0),(0,8,0),*rect(0,0,0,13,0,6)))
item('wardrobe|closet|armoire','a tall cupboard for hanging clothes',box(0,0,0,13,21,9)+stroke((0,-21,9),(0,21,9)),('handles',pair('x',2,((0,-3,10),(0,3,10)))))
item('coffee table|low table','a low table in front of a couch',box(0,4,0,18,1,10)+posts(0,-2,0,15,5,8))
item('nightstand|bedside cabinet|bedside table','a little cabinet beside a bed',box(0,0,0,12,13,10)+grid(2,(0,0,10),(0,7,0),((-12,0,0),(12,0,0)))+grid(2,(0,-6,11),(0,10,0),((-3,0,0),(3,0,0))))
item('coat rack|coat stand','a standing pole to hang jackets on',ring(0,-21,0,9)+stroke((0,-21,0),(0,23,0))+draw(((0,12,0),(8,19,0)),count=6,spin=True))
item('floor lamp|standing lamp','a tall light beside a reading chair',ring(0,-22,0,9)+stroke((0,-22,0),(0,15,0))+lathe(0,0,(7,12),(21,7)),('pull chain',stroke((6,10,1),(6,-3,1))))
item('table lamp|bedside lamp|desk lamp','a small shaded light on a bedside table',lathe(0,0,(-16,10),(-13,10),(-7,3),(5,3))+lathe(0,0,(2,15),(16,7)))
item('chandelier|hanging light','multiple lights suspended from the ceiling',stroke((0,24,0),(0,-7,0))+draw(*path((0,-7,0),(15,-7,0),(15,0,0)),count=6,spin=True)+ring(0,-7,0,15))
item('ladder|step ladder|stepladder','two rails with rungs for climbing',pair('x',8,((0,-21,8),(0,21,0)),((0,21,0),(0,-21,-8)))+grid(6,(0,-15,48/7),(0,6,-8/7),((-8,0,0),(8,0,0))))
item('stairs|staircase|steps','a flight of steps to the next floor',grid(7,(0,-15,18),(0,5,-6),*rect(0,0,0,12,0,3)),('handrail',stroke((12,-15,18),(12,-4,18),(12,22,-18),(12,15,-18))))
item('window|window frame','a glazed opening with four panes',box(0,0,0,17,20,2)+draw(((-17,0,2),(17,0,2)),((0,-20,2),(0,20,2))))
item('door|front door','a hinged entrance to a room',box(0,0,0,11,22,2)+ring(7,-2,3,2,'z')+frame(0,9,2,7,9,0))
item('picture frame|photo frame','a raised border for a photograph',box(0,0,0,21,15,2)+frame(0,0,2,17,11,0))

# Kitchen and containers
lid=lathe(0,0,(12,11),(14,10),(14,3),(17,3))
item('mug|coffee cup|coffee mug','a cup for hot coffee',tube(0,0,0,11,12),('handle',arch(11,0,0,8,8)),('lid',lid))
item('drinking glass|tumbler|glass','an open glass to drink water from',lathe(0,0,(-16,9),(16,13)))
item('wine glass|goblet|wineglass','a stemmed glass for wine',lathe(0,0,(-21,10),(-19,1),(-5,1),(3,12),(18,10)))
item('martini glass|cocktail glass','a cocktail in a wide conical glass',lathe(0,0,(-20,10),(-18,1),(-1,1),(16,17)))
item('bottle|water bottle|glass bottle','a container with a narrow neck for drinking water',lathe(0,0,(-22,10),(6,10),(13,5),(21,5)),('cap',tube(0,23,0,6,2)))
item('thermos|vacuum flask','an insulated drinks flask',lathe(0,0,(-23,9),(11,9),(14,8),(22,8)),('carry handle',arch(9,-3,0,6,12)))
item('can|soda can|tin can','a cylindrical fizzy drink tin',lathe(0,0,(-17,9),(-14,11),(14,11),(17,9)),('pull tab',ring(0,17,3,3)))
item('jar|mason jar','a wide jar for jam or preserves',lathe(0,0,(-16,13),(10,13),(14,10),(17,10)),('lid',tube(0,18,0,11,2)))
item('bowl|soup bowl|salad bowl','a deep round dish for soup',lathe(0,0,(-10,9),(-4,15),(10,20),n=12))
item('plate|dinner plate|saucer','a shallow dish for serving a meal',lathe(0,0,(-3,12),(0,17),(3,22),n=12))
item('teapot|tea pot','a pot for pouring tea',lathe(0,0,(-12,10),(-3,14),(6,12),(11,8))+stroke((-12,2,0),(-22,11,0),(-18,11,0),(-13,-4,0)),('handle',arch(12,0,0,9,7)),('lid',lathe(0,0,(11,8),(14,3),(17,3))))
item('kettle|electric kettle','a jug that boils water',lathe(0,0,(-15,13),(-12,14),(14,9))+stroke((-10,12,0),(-18,15,0),(-12,5,0))+arch(11,0,0,9,11))
item('saucepan|cooking pot|pot','a metal pot for cooking on the stove',tube(0,0,0,15,10),('long handle',frame(21,6,0,6,0,2)),('lid',lathe(0,0,(10,15),(13,9),(13,3),(16,3))))
item('frying pan|skillet','a shallow pan for frying eggs',lathe(-6,0,(-4,14),(4,16))+frame(18,3,0,8,0,2))
item('pitcher|water jug|jug','an open jug to pour water',lathe(0,0,(-17,11),(8,13),(17,10))+arch(11,0,0,9,11)+stroke((-10,17,0),(-17,18,0),(-12,10,0)))
item('bucket|pail','a pail for carrying water',lathe(0,0,(-17,11),(8,15)),('bail handle',stroke((-15,6,0),(-13,15,0),(0,21,0),(13,15,0),(15,6,0))))
item('watering can|garden watering can','a container to water garden plants',tube(0,-3,0,12,12)+stroke((-12,-10,0),(-23,9,0),(-20,12,0),(-12,-3,0)),('rear grip',arch(12,-2,0,8,8)),('top handle',stroke((-8,9,0),(-5,19,0),(7,19,0),(10,9,0))))
item('vase|flower vase','a decorative vessel for cut flowers',lathe(0,0,(-21,9),(-9,15),(2,13),(12,6),(21,10),n=12))
item('flower pot|planter|plant pot','a terracotta pot for plants',lathe(0,0,(-15,10),(9,15),(9,17),(15,17)))
item('funnel|kitchen funnel','a cone that directs liquid into a bottle',lathe(0,0,(-19,3),(-4,3),(14,18)))
item('rolling pin|dough roller','a roller for flattening pastry',tube(0,0,0,6,15,'x',4)+stroke((-25,0,0),(25,0,0))+group(*(ring(i,0,0,2,'x') for i in [-24,24])))
item('cutting board|chopping board','a board for chopping vegetables',box(0,0,0,19,2,12)+ring(14,2,6,3))
item('toaster|bread toaster','a machine with two slots for browning bread',box(0,0,0,17,11,10)+pair('z',5,*rect(0,11,0,13,0,2)),('lever',stroke((17,7,0),(21,7,0),(21,4,0))))
item('microwave|microwave oven','a countertop oven to reheat food',box(0,0,0,19,12,12)+frame(-4,0,12,12,9,0)+ring(13,5,12,3,'z')+ring(13,-5,12,3,'z'))
item('refrigerator|fridge|freezer','a tall cold appliance for food storage',box(0,0,0,12,21,12)+frame(0,6,0,12,0,12),('door grips',draw(((-9,2,13),(-9,-12,13)),((-9,9,13),(-9,16,13)))))
item('stove|cooker|oven','an appliance with four burners and an oven',box(0,0,0,15,15,13)+frame(0,-3,13,11,8,0)+group(*(ring(i,15,j,5) for i in (-8,8) for j in (-7,7))))
item('blender|food blender','a jug with blades to blend smoothies',lathe(0,0,(-21,12),(-10,10),(-9,7),(15,12),(19,12)),('handle',arch(10,4,0,8,8)))
item('washing machine|washer','a front loading appliance to wash clothes',box(0,0,0,15,18,14)+ring(0,-2,14,11,'z')+ring(0,-2,14,9,'z')+ring(9,13,14,3,'z'))
item('trash can|bin|wastebasket','a basket for waste paper',lathe(0,0,(-18,11),(16,14),(18,15),n=16),('lid',lathe(0,0,(18,15),(21,12))))
item('basket|shopping basket','a basket for carrying groceries',box(0,-5,0,17,9,10)+pair('z',9,*path((-14,4,0),(-8,15,0),(8,15,0),(14,4,0)))+grid(4,(-10,-5,0),(7,0,0),*rect(0,0,0,0,9,10)))


# Transport, architecture and street furniture
def prism(depth,*profile):
    rim=[(x,y,0) for x,y in profile]
    return pair('z',depth,*path(*rim,rim[0]))+draw(*[((x,y,-depth),(x,y,depth)) for x,y in profile])


def axle(x,y,z,r):
    return Wire('P*-2*'+str(-z)+'z±'+str(2*z)+'=K*-20'+pos((x,y,0))+'*'+str(r)+'u*v±.5*3a',
                group(*(ring(x,y,i,r,'z',20) for i in [-z,z])).edges)


def fleet(x,y,z,r):
    return axle(-x,y,z,r)+axle(x,y,z,r)


def aircraft_body():
    return prism(3,(-23,-2),(-23,6),(-20,6),(-16,1),(15,2),(24,-1),(15,-4),(-13,-4))


def wing(span,x,width):
    # A half turn around x mirrors the entire wing, including its swept tips.
    side=stroke((x,0,3),(x+width,0,3),(x-1,0,span),(x-width,0,span),(x,0,3))
    return Wire(side.f.replace('P*a','P*-2*o±.5*a'),
                [tuple((a,b,c*k) for a,b,c in edge) for k in (-1,1) for edge in side.edges])


chassis=box(0,-3,0,21,4,9)+fleet(13,-8,9,5)
item('car|sedan|automobile','a passenger vehicle with four wheels and a roof',chassis+prism(8,(-15,1),(-9,9),(6,9),(13,1)),('window pillars',pair('z',8,((0,1,0),(0,9,0)))),('headlights',ring(21,-3,-5,2,'x')+ring(21,-3,5,2,'x')))
item('pickup truck|pickup|ute','a truck with an open cargo bed',chassis+box(8,6,0,7,5,8)+frame(-10,6,0,11,0,9)+pair('z',9,((-21,1,0),(-21,6,0))))
item('truck|delivery truck|lorry','a cargo box mounted behind a driving cab',fleet(14,-9,9,5)+box(-7,3,0,14,11,9)+prism(8,(8,-5),(8,9),(16,9),(22,1),(22,-5)))
item('bus|city bus|coach','a long vehicle with many windows for passengers',box(0,0,0,23,10,8)+fleet(15,-11,8,4)+grid(6,(-18,4,8),(7,0,0),*rect(0,0,0,3,4,0)))
item('van|minivan|delivery van','an enclosed cargo vehicle for deliveries',prism(9,(-22,-7),(-22,10),(10,10),(17,1),(22,-1),(22,-7))+fleet(14,-8,9,5)+pair('z',9,((4,10,0),(4,-7,0))))
item('tractor|farm tractor','a farm vehicle with big rear tires',axle(-12,-5,10,9)+axle(14,-9,9,5)+box(5,-1,0,14,5,7)+box(-9,10,0,8,6,7),('exhaust pipe',stroke((13,4,3),(13,15,3))))
item('trailer|utility trailer','a two wheeled load bed with a tow bar',box(-5,0,0,15,6,9)+axle(-7,-8,10,6)+stroke((10,-4,-9),(23,-4,0),(10,-4,9)))
item('skateboard|skate board','a long board on small wheels for skating',frame(0,0,0,19,0,6)+fleet(13,-4,6,3)+pair('z',6,((-19,0,0),(-24,4,0)),((19,0,0),(24,4,0))))
bikebody=wheel(-15,-6,0,9)+wheel(15,-6,0,9)+stroke((-15,-6,0),(-5,7,0),(9,7,0),(-1,-6,0),(-15,-6,0))+stroke((-7,12,0),(-1,-6,0))+stroke((-11,12,0),(-3,12,0))+stroke((15,-6,0),(7,13,0))
item('bicycle|bike|pedal bike','a two wheeler powered by pedals',bikebody+stroke((7,13,-8),(7,13,8)),('rear rack',frame(-15,6,0,6,0,4)),('pedals',stroke((-1,-6,-5),(-1,-6,5))))
item('motorcycle|motorbike','a two wheeled motor vehicle with handlebars',wheel(-15,-7,0,8)+wheel(15,-7,0,8)+prism(5,(-17,5),(-9,-7),(3,-7),(11,6),(3,9),(-5,5))+stroke((15,-7,0),(6,14,0))+stroke((6,14,-9),(6,14,9)))
item('wheelbarrow|garden cart','a garden tub pushed on one front wheel',wheel(-17,-8,0,6)+prism(9,(-18,9),(-12,-3),(8,-3),(13,9))+pair('z',4,((-17,-8,0),(23,3,0)),((6,-2,0),(7,-14,0))))
item('wheelchair|wheel chair','a rolling chair with two large side wheels',seat+back+axle(-4,-6,11,12)+axle(12,-14,8,4)+frame(15,-14,0,4,0,7))
item('shopping cart|shopping trolley|grocery cart','a wire trolley for groceries',prism(9,(-13,0),(-17,14),(17,14),(14,0))+grid(5,(-10,7,0),(5,0,0),*rect(0,0,0,0,7,9))+fleet(11,-12,8,4)+pair('z',8,*path((-22,16,0),(-14,12,0),(-11,-9,0),(14,-9,0))))
item('airplane|aeroplane|plane|jet','an aircraft with swept wings and a tail',aircraft_body()+wing(23,1,9),('tailplanes',wing(9,-17,4)),('engines',pair('z',12,*rect(2,-2,0,6,2,0))))
item('rocket|space rocket|missile','a spacecraft with a pointed nose and fins',lathe(0,0,(-19,9),(-14,7),(9,7),(23,0)),('fins',draw(*path((7,-3,0),(15,-18,0),(7,-15,0)),count=4,spin=True)),('porthole',ring(0,4,7,3,'z')))
hull=prism(8,(-23,0),(23,0),(16,-9),(-17,-9))
item('boat|rowboat|dinghy','a small open boat with cross benches',hull+grid(3,(-11,0,0),(11,0,0),((-1,0,-8),(-1,0,8))))
item('sailboat|sailing boat|yacht','a boat propelled by wind in its sails',hull+stroke((-2,0,0),(-2,24,0))+stroke((-2,23,0),(17,3,0),(-2,3,0)),('jib',stroke((-5,18,0),(-19,4,0),(-5,4,0),(-5,18,0))))
item('ship|ocean liner|ferry','a large passenger ship with a smokestack',hull+box(-3,4,0,14,4,6)+box(-4,11,0,8,3,5)+tube(-8,18,0,3,4))
item('submarine|sub','an underwater vessel with a periscope',tube(0,0,0,8,16,'x',4)+box(0,10,0,5,4,3)+stroke((1,14,0),(1,20,0),(5,20,0))+draw(((16,8,0),(23,0,0)),((16,-8,0),(23,0,0)),((-16,8,0),(-23,0,0)),((-16,-8,0),(-23,0,0))))
item('hot air balloon|balloon','a floating balloon with a hanging basket',lathe(0,0,(-10,5),(3,15),(13,14),(19,9),(22,0),n=10)+box(0,-19,0,5,4,5)+posts(0,-12,0,4,3,4))
item('traffic light|stoplight|traffic signal','a road signal with three stacked lights',box(0,5,0,6,16,5)+group(*(ring(0,y,5,4,'z') for y in [-5,5,15]))+stroke((0,-11,0),(0,-23,0)))
item('traffic cone|road cone','a tapered safety cone with a square base',box(0,-17,0,13,2,13)+lathe(0,0,(-15,12),(4,7),(10,5),(20,2)))
item('streetlight|street lamp|lamp post','a tall light over the street',tube(0,-3,0,2,20)+stroke((0,16,0),(6,21,0),(16,21,0))+box(15,19,0,6,2,4))
item('stop sign|road sign','an octagonal sign on a metal post',ring(0,8,0,14,'z',8)+tube(0,-15,0,1,9))
cottage=box(0,-4,0,16,11,12)+roof(0,7,0,17,12,13)+frame(0,-8,12,4,7,0)
item('house|cottage|home','a small home with a pitched roof',cottage,('chimney',box(-10,15,-5,3,7,3)),('windows',pair('x',10,*rect(0,0,12,4,4,0))))
item('barn|farm barn','a farm building with crossed double doors',box(0,-4,0,14,11,16)+roof(0,7,0,14,11,16)+frame(0,-6,16,9,9,0)+draw(((-9,-15,16),(9,3,16)),((-9,3,16),(9,-15,16))))
item('garage|car garage','a low building with a rolling door',box(0,0,0,16,11,16)+frame(0,-2,16,13,9,0)+grid(5,(0,-9,16),(0,3,0),((-13,0,0),(13,0,0))))
item('apartment block|apartment building|tower block','a tall building with floors of windows',box(0,0,0,14,22,10)+grid(6,(0,-16,10),(0,6,0),*rect(-7,0,0,4,2,0),*rect(7,0,0,4,2,0)))
item('skyscraper|high rise','a very tall tower with a spire',box(0,-6,0,11,17,10)+box(0,15,0,7,4,7)+stroke((0,19,0),(0,26,0))+grid(9,(0,-20,0),(0,3,0),*rect(0,0,0,11,0,10)))
item('lighthouse|beacon tower','a coastal tower with a lamp for ships',lathe(0,0,(-23,11),(9,6),(9,10),(11,10),(11,6),(20,6),(24,0)))
item('church|chapel','a building with a pointed bell tower',box(0,-10,0,11,7,16)+roof(0,-3,0,11,8,16)+box(0,-3,14,5,13,5)+draw(*[((x,10,z),(0,22,14)) for x in [-5,5] for z in [9,19]]))
item('tent|camping tent|ridge tent','a triangular shelter for camping',prism(15,(-17,-12),(0,15),(17,-12))+stroke((0,15,15),(0,-12,15)))
item('greenhouse|glasshouse','a glass gardening shed with roof ribs',box(0,-6,0,13,9,16)+roof(0,3,0,13,10,16)+grid(3,(0,0,-8),(0,0,8),*path((-13,-15,0),(-13,3,0),(0,13,0),(13,3,0),(13,-15,0))))
item('bridge|suspension bridge','a span between towers with hanging cables',box(0,-3,0,24,1,6)+pair('z',6,*path((-24,-2,0),(-14,14,0),(0,3,0),(14,14,0),(24,-2,0)))+posts(0,0,0,14,15,6))
item('pyramid|square pyramid','a square base with four triangular sides meeting at a point',frame(0,-13,0,16,0,16)+draw(*[((x,-13,z),(0,19,0)) for x in [-16,16] for z in [-16,16]]))
item('water tower|water tank','an elevated water tank on legs',lathe(0,0,(0,10),(4,14),(16,14),(22,0))+posts(0,-11,0,7,11,7))
item('fence|picket fence','a row of upright garden fence posts',grid(7,(-18,0,0),(6,0,0),*path((-2,-11,0),(-2,9,0),(0,12,0),(2,9,0),(2,-11,0),(-2,-11,0)))+box(0,4,-2,22,1,2)+frame(0,-5,-2,22,1,0))
item('well|water well','a roofed well for drawing water',tube(0,-10,0,13,7)+pair('x',12,((0,-4,0),(0,13,0)))+roof(0,12,0,17,8,10))
item('gazebo|pavilion','an open shelter with columns under a pointed roof',lathe(0,0,(-13,17),(8,17),(18,0),n=8,sides=8))
item('mailbox|letter box','a roadside box for letters on a post',box(0,8,0,9,7,16)+stroke((0,1,0),(0,-22,0)),('flag',stroke((9,7,10),(9,21,10),(9,21,2),(9,17,2),(9,17,10))))


# Electronics and objects on the desk
item('laptop|notebook computer|laptop computer','a portable computer with a hinged display',box(0,-8,0,18,1,11)+box(0,4,-10,18,11,1),('keyboard',grid(5,(0,-7,-5),(0,0,2),((-15,0,0),(15,0,0)))),('trackpad',frame(0,-7,7,5,0,3)))
item('monitor|computer screen|computer monitor','a desktop display with a stand',box(0,5,0,21,13,3)+frame(0,5,3,19,11,0)+box(0,-13,0,3,5,2)+frame(0,-18,0,11,0,6))
item('television|tv|tv set','a television set on twin feet',box(0,0,0,22,14,4)+frame(0,0,4,20,12,0)+pair('x',15,*path((0,-18,5),(0,-14,0),(0,-18,-5))),('antenna',stroke((-9,23,0),(0,14,0),(9,23,0))))
item('computer tower|desktop computer|pc tower','a tower case for a personal computer',box(0,0,0,9,20,16)+grid(3,(0,9,16),(0,4,0),((-8,0,0),(8,0,0)))+ring(0,-11,16,5,'z'))
item('smartphone|cell phone|mobile phone','a handheld touch screen device',box(0,0,0,11,21,2)+frame(0,1,2,10,17,0)+ring(0,-19,2,1,'z')+stroke((-3,20,2),(3,20,2)))
item('tablet|touch tablet','a thin handheld slate computer',box(0,0,0,20,15,1)+frame(0,0,1,17,14,0)+ring(-19,0,1,1,'z'))
item('keyboard|computer keyboard|typing keyboard','a grid of keys for typing',box(0,0,0,23,2,10)+grid(11,(-20,2,0),(4,0,0),((0,0,-10),(0,0,6)))+grid(4,(0,2,-6),(0,0,4),((-23,0,0),(23,0,0))))
item('computer mouse|mouse|optical mouse','a hand controlled desktop pointing device',prism(9,(-17,-5),(17,-5),(15,3),(4,8),(-9,6),(-17,1))+stroke((4,8,0),(15,3,0),(17,-5,0)),('cable',stroke((17,0,0),(24,0,0),(26,4,4))))
item('speaker|loudspeaker|speaker box','a sound cabinet with a woofer and tweeter',box(0,0,0,12,20,10)+ring(0,-7,10,10,'z')+ring(0,-7,10,4,'z')+ring(0,11,10,5,'z'))
item('radio|portable radio|transistor radio','a portable receiver with a tuning knob',box(0,0,0,19,11,7)+ring(-8,0,7,9,'z')+ring(10,-4,7,4,'z')+frame(10,6,7,7,2,0),('aerial',stroke((13,11,-4),(-4,24,-4))),('handle',stroke((-12,11,0),(-12,18,0),(12,18,0),(12,11,0))))
item('camera|photo camera|digital camera','a camera body with a projecting lens',box(0,0,0,18,12,6)+tube(0,0,12,10,6,'z',4),('viewfinder',box(0,14,0,6,2,4)),('shutter button',tube(12,13,0,3,1)))
item('printer|office printer','a machine that prints on sheets of paper',box(0,-4,0,18,9,12)+frame(0,12,-10,13,8,0)+frame(0,-10,18,14,0,6))
item('remote control|tv remote|remote','a handheld controller for television',box(0,0,0,7,2,22)+ring(0,2,-11,5)+grid(5,(0,2,1),(0,0,4),((-5,0,0),(5,0,0))))
item('battery|battery cell|aa battery','a cylindrical power cell with a raised terminal',tube(0,0,0,8,19)+tube(0,20,0,3,1))
item('light bulb|lightbulb|bulb','a glass bulb with a screw base',lathe(0,0,(-21,6),(-11,6),(0,13),(10,13),(18,8),(21,0),n=10)+group(*(ring(0,y,0,6) for y in [-18,-15,-12])))
item('alarm clock|bedside clock','a timepiece with two bells',tube(0,0,0,15,5,'z',4)+stroke((-7,5,5),(0,0,5),(0,11,5))+pair('x',8,((0,-12,0),(0,-19,0))),('bells',ring(-10,15,0,6,'z')+ring(10,15,0,6,'z')))
item('watch|wristwatch','a timepiece strapped to the wrist',tube(0,0,0,11,3,'z',4)+pair('y',16,*rect(0,0,0,6,7,0))+stroke((-6,2,3),(0,0,3),(4,8,3)))
item('hourglass|sand timer','two glass chambers joined at a narrow waist',lathe(0,0,(-20,13),(-14,12),(0,1),(14,12),(20,13))+posts(0,0,0,10,20,10))
item('book|closed book|hardcover','bound pages between two covers',box(0,0,0,14,4,18)+pair('y',5,*rect(0,0,0,15,0,19)),('bookmark',frame(6,0,19,2,0,4)))
item('open book|open notebook','a book spread open to read',prism(14,(-21,3),(0,-4),(21,3),(21,-1),(0,-8),(-21,-1)))
item('pencil|graphite pencil','a writing tool with a sharpened point',lathe(0,0,(-25,0),(-16,4),(16,4),(22,4),n=6,sides=6))
item('pen|ballpoint pen|ink pen','a ballpoint writing instrument with a clip',lathe(0,0,(-24,0),(-18,3),(8,3),(9,4),(22,4))+stroke((4,20,0),(6,20,0),(6,6,0)))
item('eraser|rubber eraser','a rubber block to remove pencil marks',box(0,0,0,18,6,8)+frame(8,0,0,0,6,8))
item('ruler|measuring ruler','a long straight edge with graduation marks',box(0,0,0,24,1,5)+grid(23,(-22,1,5),(2,0,0),((0,0,0),(0,0,-4))))
item('scissors|shears','two crossed blades with finger holes',ring(-8,-11,1,6,'z')+ring(8,-11,-1,6,'z')+draw(*path((-5,-6,1),(12,21,1),(0,0,1)),*path((5,-6,-1),(-12,21,-1),(0,0,-1)))+tube(0,0,0,2,2,'z',4))
item('suitcase|luggage|travel case','a rectangular case with a carrying grip',box(0,-3,0,19,13,8)+frame(0,-3,0,19,13,0)+stroke((-6,10,0),(-6,16,0),(6,16,0),(6,10,0)),('straps',pair('x',11,*rect(0,-3,0,0,13,8))))
item('backpack|rucksack|school bag','a bag with two shoulder straps',box(0,0,0,13,18,7)+pair('x',7,*path((0,15,-7),(0,10,-15),(0,-10,-15),(0,-16,-7))),('front pocket',box(0,-8,10,11,7,3)))
item('briefcase|attache case','a slim case for office papers',box(0,-2,0,21,14,5)+frame(0,-2,0,21,14,0)+frame(0,15,0,7,3,0)+pair('x',13,*rect(0,10,5,2,3,0)))
item('gift box|gift|present','a wrapped parcel tied with ribbon',box(0,0,0,15,13,15)+frame(0,10,0,15,0,15)+frame(0,0,0,0,13,15)+frame(0,0,0,15,13,0),('bow',ring(-5,17,0,5,'z')+ring(5,17,0,5,'z')))
item('box|cardboard box|carton','a cardboard shipping container',box(0,0,0,18,13,12)+stroke((0,13,-12),(0,13,12)))
# Tools and outdoor items
item('hammer|mallet','a heavy head on a handle for striking nails',box(0,15,0,15,5,5)+tube(0,-6,0,3,16))
item('screwdriver|screw driver','a hand tool for driving screws',lathe(0,0,(-23,1),(0,1),(2,6),(17,6),(22,4))+stroke((-3,-23,0),(3,-23,0)))
item('nail|iron nail','a pointed metal fastener with a flat head',lathe(0,0,(-24,0),(-17,2),(18,2),(18,8),(20,8)))
item('bolt|hex bolt','a threaded fastener with a hexagonal head',lathe(0,0,(-21,5),(12,5),(12,11),(20,11),n=6,sides=6)+group(*(ring(0,y,0,5) for y in range(-19,5,4))))
item('nut|hex nut','a hexagonal fastener with a central hole',lathe(0,0,(-8,19),(8,19),n=6,sides=6)+tube(0,0,0,8,8))
item('shovel|spade','a broad digging blade on a shaft',prism(2,(-10,-5),(10,-5),(9,-19),(0,-24),(-9,-19))+stroke((0,-5,0),(0,17,0))+frame(0,20,0,6,3,0))
item('axe|hatchet','a wedge blade on a long wooden haft',tube(0,-1,0,2,21)+prism(3,(-5,10),(14,6),(14,22),(-5,18)))
item('rake|garden rake','a long handle with a row of teeth for leaves',stroke((0,-16,0),(0,22,0))+stroke((-16,-16,0),(16,-16,0))+grid(9,(-16,-16,0),(4,0,0),((0,0,0),(0,-6,5))))
item('broom|sweeping brush','a long shaft with a brush for sweeping floors',tube(0,6,0,1,17)+box(0,-13,0,15,2,4)+grid(11,(-15,-15,0),(3,0,0),((0,0,0),(0,-7,0))))
item('flashlight|torch|hand torch','a handheld battery light with a wide reflector',lathe(0,0,(-21,6),(5,6),(12,11),(20,11),(20,9),(12,3)))


# Sports, music, plants and solid shapes
def sphere(radius=20,n=8):
    hoops=group(*(ring(0,radius*sin(tau*i/16),0,radius*cos(tau*i/16)) for i in [-3,-2,-1,0,1,2,3]))
    meridians=[ring(0,0,0,radius,'z')]
    return hoops+Wire('P*-'+str(n)+'*.25w±.25=K*-24*'+str(radius)+'u*v±.5*3a',
                       [tuple((x*cos(tau*i/(2*n)),y,x*sin(tau*i/(2*n))) for x,y,z in edge)
                        for i in range(n) for edge in meridians[0].edges])


item('ball|sphere|globe','a round globe with latitude and longitude lines',sphere())
item('basketball|basket ball','a round ball with court seams',ring(0,0,0,20,'x')+ring(0,0,0,20,'y')+ring(0,0,0,20,'z')+group(*(ring(i,0,0,16,'x') for i in [-12,12])))
item('tennis racket|racket|racquet','a round string bed with a long handle',ring(0,9,0,13,'z')+tube(0,-15,0,2,9)+stroke((-7,-2,0),(0,-9,0),(7,-2,0))+grid(5,(-8,9,0),(4,0,0),((0,-10,0),(0,10,0)))+grid(5,(0,1,0),(0,4,0),((-10,0,0),(10,0,0))))
item('baseball bat|bat','a tapered club to hit a pitched ball',lathe(0,0,(-25,4),(-23,2),(-7,2),(9,5),(21,5),(24,3)))
item('dumbbell|hand weight','a short bar with weights for lifting',tube(0,0,0,2,14,'x',4)+group(*(tube(i,0,0,10,4,'x',4) for i in [-17,17])))
item('kettlebell|kettle bell','a round gym weight with a top loop',lathe(0,0,(-16,10),(-5,15),(4,12),(9,7))+stroke((-7,9,0),(-11,20,0),(11,20,0),(7,9,0)))
item('football goal|soccer goal|goalpost','a goal with a net for soccer practice',pair('x',21,*path((0,-12,7),(0,12,7),(0,-12,-8),(0,-12,7)))+draw(((-21,12,7),(21,12,7)),((-21,-12,-8),(21,-12,-8)))+grid(9,(-16,0,0),(4,0,0),((0,12,7),(0,-12,-8))))
item('basketball hoop|basketball net','a rim with a net and a backboard',frame(0,8,-11,19,12,0)+lathe(0,0,(0,11),(-14,7),n=12)+stroke((0,-21,-14),(0,8,-14),(0,8,-11)))
item('drum|snare drum','a cylindrical instrument with a stretched skin',tube(0,0,0,18,11,n=12)+pair('y',9,*rect(0,0,0,12,0,12)))
item('guitar|acoustic guitar','a stringed instrument with a neck and round sound hole',prism(3,(-10,-19),(-13,-12),(-7,-6),(-10,1),(-5,6),(5,6),(10,1),(7,-6),(13,-12),(10,-19))+ring(0,-5,3,4,'z')+box(0,15,0,3,9,2),('strings',grid(4,(-1.5,0,4),(1,0,0),((0,-14,0),(0,22,0)))))
item('piano|upright piano','a standing musical keyboard with pedals',box(0,2,-6,20,15,6)+box(0,-1,6,20,2,6)+grid(15,(-17.5,1,0),(2.5,0,0),((0,0,0),(0,0,12)))+pair('x',18,((0,-3,10),(0,-13,10))))
item('microphone|mic','a sound pickup on a vertical stand',lathe(0,0,(-22,13),(-21,2),(3,2),(6,7),(15,7),(19,5),(21,0)))
item('headphones|headset|earphones','two ear cups connected by an overhead band',group(*(tube(i,-6,0,10,3,'x',4) for i in [-15,15]))+stroke((-17,-6,0),(-17,11,0),(-10,18,0),(10,18,0),(17,11,0),(17,-6,0)))
item('record player|turntable','a platter with a tonearm to play vinyl',box(0,-3,0,20,3,16)+tube(-4,1,0,14,1)+ring(-4,2,0,5)+stroke((15,0,-12),(15,4,-12),(11,4,10),(7,4,11)))
item('chess pawn|pawn','a small chess piece with a round head',lathe(0,0,(-19,13),(-14,13),(-12,10),(-4,5),(3,5),(4,9),(6,6),(12,9),(18,6),(20,0)))
item('chess rook|rook','a castle shaped chess piece',lathe(0,0,(-19,14),(-14,14),(-9,9),(9,9),(13,14),(17,14))+draw(*rect(12,19,0,2,2,0),count=8,spin=True))
item('die|dice|game die','a numbered cube for board games',box(0,0,0,15,15,15)+ring(0,0,15,3,'z')+ring(-6,15,0,3)+ring(6,15,0,3)+group(*(ring(15,k,k,3,'x') for k in [-7,0,7])))
item('kite|diamond kite','a diamond frame flying on a string',stroke((0,22,0),(-15,8,0),(0,-12,0),(15,8,0),(0,22,0))+stroke((-15,8,0),(0,8,5),(15,8,0))+stroke((0,22,0),(0,8,5),(0,-12,0),(5,-18,0),(1,-24,0)))
item('umbrella|parasol','a rain canopy with a hooked handle',lathe(0,0,(5,21),(11,15),(15,0),n=12)+stroke((0,18,0),(0,-17,0),(3,-20,0),(7,-18,0),(7,-15,0)))
item('hat|top hat','a tall hat with a wide brim',lathe(0,0,(-8,22),(-8,14),(12,13),(14,11)))
item('eyeglasses|spectacles|glasses','a pair of lenses and folding temples for reading',ring(-11,0,7,9,'z')+ring(11,0,7,9,'z')+stroke((-2,0,7),(2,0,7))+pair('x',20,*path((0,0,7),(0,0,-12),(0,-6,-16))))
item('tree|pine tree|evergreen','a conifer with layered branches',tube(0,-16,0,3,8)+group(*(lathe(0,0,(y,r),(y+18,0)) for y,r in [(-12,16),(-2,13),(7,10)])))
item('cactus|saguaro','a desert plant with raised side branches',lathe(0,0,(-21,5),(17,5),(21,0),n=6)+pair('x',1,((0,-7,0),(0,10,0)))+group(*(tube(x,y,0,3,8) for x,y in [(-13,6),(13,0)]))+stroke((-13,-2,0),(0,-2,0),(0,-8,0),(13,-8,0)))
item('mushroom|toadstool','a rounded cap over a thick stem',lathe(0,0,(-17,6),(0,4),(0,18),(9,14),(15,7),(16,0),n=12))
item('apple|fruit','a round fruit with a short stem',lathe(0,0,(-17,4),(-12,13),(-2,17),(9,16),(15,9),(12,0),n=10)+stroke((0,12,0),(3,22,0))+stroke((2,18,0),(8,21,0),(14,20,0),(8,17,0),(2,18,0)))
item('pear|green pear','a bulbous fruit with a slim neck',lathe(0,0,(-19,8),(-12,14),(-3,15),(8,8),(17,5),(18,0))+stroke((0,18,0),(2,24,0)))
item('pumpkin|squash','a ridged squash with a stalk',lathe(0,0,(-13,5),(-15,12),(-8,19),(4,20),(13,15),(14,7),(10,0),n=16)+tube(0,15,0,3,5))
item('ice cream cone|ice cream','a scoop of ice cream in a cone',lathe(0,0,(-24,0),(6,13),(12,14),(19,10),(22,0),n=12))
item('cake|birthday cake','a round cake with icing',tube(0,-4,0,18,9,n=12)+ring(0,3,0,18),('candles',grid(5,(-12,5,0),(6,0,0),((0,0,0),(0,11,0)))))
item('candle|wax candle','a wax cylinder with a pointed flame',tube(0,-5,0,9,15)+stroke((0,10,0),(0,14,0))+lathe(0,0,(12,0),(16,3),(23,0),n=5))
item('cube|regular hexahedron','a solid with six square faces',box(0,0,0,16,16,16))
item('cone|circular cone','a round base narrowing to a single tip',lathe(0,0,(-16,17),(21,0),n=16))
item('cylinder|circular cylinder','a round solid with parallel circular ends',tube(0,0,0,14,18,n=12))
item('torus|donut|doughnut','a ring shaped solid with a hole in the middle',
     Wire('P*-20*w±.5=K*-16*15x*6u*v±.5*3a',[tuple((x*cos(tau*i/20),y,x*sin(tau*i/20)) for x,y,z in edge) for i in range(20) for edge in ring(15,0,0,6,'z',16).edges])+group(*(ring(0,y,0,r) for y,r in [(0,9),(0,21),(-6,15),(6,15)])))
item('tetrahedron|triangular pyramid','a solid with four triangular faces',lathe(0,0,(-10,20),(20,0),n=3,sides=3))
item('octahedron|diamond','a pair of square pyramids joined at their bases',lathe(0,0,(-22,0),(0,18),(22,0),n=4,sides=4))
item('hexagonal prism|hexagon prism','a prism with six sides',lathe(0,0,(-16,15),(16,15),n=6,sides=6))
item('spring|coil|helix', 'a helical metal coil', Wire('P=K*-145*10u*.25v*.14y±20.14*w±3.02*4a',
    path(*[(10*cos(tau*(1+3.02*(2*i/145-1))),.14+20.14*(2*i/145-1),10*sin(tau*(1+3.02*(2*i/145-1)))) for i in range(145)])))


# Living things, toys, workshop and travel
def orb(x,y,z,r):
    return lathe(x,z,(y-r,0),(y-r*.7,r*.7),(y,r),(y+r*.7,r*.7),(y+r,0),n=6,sides=12)


def animal(a,b,h):
    return box(0,0,0,a,b,6)+posts(0,-b-h,0,a-2,h,5)


ears=group(*(stroke((10,12,z),(13,19,z),(16,12,z)) for z in [-4,4]))
item('cat|kitten|kitty','a house pet with pointed ears and a raised tail',animal(13,5,5)+orb(13,8,0,7)+ears+stroke((-13,4,0),(-19,12,0),(-19,19,0),(-16,21,0)))
item('dog|puppy|hound','a barking pet with floppy ears and a long snout',animal(14,6,6)+box(13,9,0,6,6,6)+box(22,7,0,3,3,4)+pair('z',7,*path((9,14,0),(7,5,0),(13,10,0),(9,14,0)))+stroke((-14,3,0),(-22,12,0)))
item('horse|pony','a four legged animal with a mane for riding',animal(13,6,8)+stroke((7,6,0),(10,19,0),(16,18,0),(23,11,0),(20,8,0),(14,10,0),(13,5,0))+pair('z',2,((-12,4,0),(-21,-10,0))))
item('rabbit|bunny','an animal with long upright ears and a fluffy tail',orb(-3,-6,0,12)+orb(8,5,0,7)+pair('z',3,*path((6,11,0),(3,21,0),(6,24,0),(10,10,0)))+orb(-16,-9,0,4))
item('turtle|tortoise','a slow animal protected by a rounded shell',lathe(0,0,(-6,15),(0,15),(7,10),(10,0),n=12)+orb(18,-2,0,5)+posts(0,-8,0,9,3,9))
item('fish|goldfish','a swimming creature with fins and a tail',tube(0,0,0,9,10,'x',4)+stroke((-10,9,0),(-18,0,0),(-10,-9,0))+stroke((10,9,0),(22,-10,0),(22,10,0),(10,-9,0))+ring(-9,2,9,2,'z'))
item('bird|songbird|sparrow','a small feathered animal with a beak',orb(-3,-2,0,12)+orb(9,8,0,7)+stroke((15,11,0),(23,7,0),(15,5,0))+stroke((-13,1,0),(-23,6,0),(-14,-4,0))+pair('z',4,*path((0,-13,0),(0,-19,0),(4,-19,0))))
item('duck|duckling','a water bird with a wide flat bill',orb(0,-6,0,12)+orb(10,9,0,7)+frame(20,7,0,4,0,5)+stroke((-11,-2,0),(-20,5,0),(-11,-9,0)))
item('butterfly|moth','an insect with two pairs of wings',tube(0,0,0,2,12)+pair('x',10,*rect(0,7,4,8,9,0))+pair('x',9,*rect(0,-9,2,7,6,0))+stroke((-8,21,0),(0,12,0),(8,21,0)))
item('spider|arachnid','a creature with eight bent legs',orb(0,0,0,8)+draw(*path((7,0,0),(15,6,0),(22,-9,0)),count=8,spin=True))
item('snowman|snow figure','three stacked snowballs with a hat',orb(0,-13,0,11)+orb(0,2,0,8)+orb(0,14,0,6)+lathe(0,0,(19,9),(19,5),(25,5)))
item('robot|toy robot|android','a mechanical figure with a square head and antenna',box(0,0,0,10,9,6)+box(0,15,0,8,5,6)+pair('x',5,*rect(0,-16,0,0,7,4))+pair('x',13,((0,8,0),(0,-8,0)))+ring(-4,16,6,2,'z')+ring(4,16,6,2,'z')+stroke((0,20,0),(0,25,0)))
item('flower|daisy|blossom','a flower with petals around a center',stroke((0,-23,0),(0,4,0))+orb(0,6,0,4)+Wire('P*-8*6y*v±.5=K*-16*9y*5u*v±.5*3a',[tuple((x+9*sin(tau*i/8),y+9*cos(tau*i/8),z) for x,y,z in edge) for i in range(8) for edge in ring(0,6,0,5,'z',16).edges]))
item('palm tree|palm','a beach tree with spreading curved leaves',tube(0,-5,0,2,18)+draw(*path((0,13,0),(7,19,0),(15,17,0),(21,9,0),(13,14,0),(0,13,0)),count=7,spin=True))
item('christmas tree|holiday tree','a decorated evergreen with a point at the top',lathe(0,0,(-21,4),(-15,4),(-15,17),(-2,9),(-2,14),(10,6),(10,10),(23,0),n=10))
item('crown|royal crown','a royal headpiece with points',lathe(0,0,(-9,15),(-4,17),(2,17))+draw(*path((17,2,0),(18,15,7),(12,2,12)),count=8,spin=True))
item('ironing board|ironing table','a narrow padded board on folding crossed legs',frame(0,9,0,23,0,8)+pair('z',6,((-13,9,0),(14,-11,0)),((13,9,0),(-14,-11,0))))
item('iron|clothes iron','a pointed flat base with a hand grip for pressing clothes',pair('y',3,*path((-16,0,-10),(4,0,-10),(19,0,0),(4,0,10),(-16,0,10),(-16,0,-10)))+stroke((-12,3,0),(-12,13,0),(6,13,0),(9,3,0)))
item('toolbox|tool box','a carry case for hand tools',box(0,0,0,19,10,11)+frame(0,4,0,19,0,11)+stroke((-7,10,0),(-7,15,0),(7,15,0),(7,10,0))+frame(0,3,11,3,3,0))
item('saw|hand saw|handsaw','a cutting tool with a row of sharp teeth',prism(2,(-22,4),(10,7),(10,-5),(-22,-5))+grid(8,(-22,-5,0),(4,0,0),*path((0,0,0),(2,-4,0),(4,0,0)))+frame(16,0,0,6,9,0))
item('drill|power drill|electric drill','a motorized tool with a rotating bit',tube(0,8,0,8,12,'x',4)+box(-6,-8,0,5,9,4)+stroke((12,8,0),(24,8,0)))
item('traffic barrel|oil drum|barrel','a wide drum with hoops around the body',lathe(0,0,(-18,12),(-11,14),(0,15),(11,14),(18,12),n=12))
item('train|locomotive|steam engine','a locomotive with a boiler and smokestack',tube(4,1,0,8,13,'x',4)+box(-15,4,0,6,12,9)+fleet(13,-9,9,5)+axle(0,-9,9,5)+tube(12,13,0,3,5))
item('helicopter|chopper','an aircraft with a tail boom and spinning rotors',orb(5,0,0,10)+stroke((-5,0,0),(-23,3,0))+ring(-20,4,0,6,'z')+stroke((5,10,0),(5,14,0))+draw(((-13,14,0),(23,14,0)),((5,14,-18),(5,14,18)))+pair('z',6,*path((-6,-14,0),(16,-14,0),(17,-12,0))))
item('drone|quadcopter','a small flying device with four propellers',box(0,0,0,6,3,6)+draw(((-14,0,-14),(14,0,14)),((-14,0,14),(14,0,-14)))+group(*(ring(x,1,z,8) for x in (-14,14) for z in (-14,14))))
item('scooter|kick scooter','a narrow deck with a handlebar and two small wheels',frame(0,-10,0,15,0,4)+wheel(-15,-12,0,5)+wheel(15,-12,0,5)+stroke((15,-10,0),(13,19,0))+stroke((13,19,-9),(13,19,9)))
item('canoe|kayak','a slender boat pointed at both ends',pair('z',7,*path((-17,4,0),(-13,-6,0),(13,-6,0),(17,4,0)))+pair('x',17,((0,4,-7),(0,4,7)))+group(*(stroke((k*17,4,-7),(k*25,6,0),(k*17,4,7)) for k in (-1,1))))
item('windmill|wind mill','a tower with four sails turned by the wind',lathe(0,0,(-21,10),(7,6),(15,0))+Wire('P*-4*7y*8z*v±.5*a=K*-2*16y±16+K*-2*16y*4x±4+K*-2*16y±10*4x±4',[tuple((x*cos(tau*i/4)+y*sin(tau*i/4),7+y*cos(tau*i/4)-x*sin(tau*i/4),8) for x,y,z in edge) for i in range(4) for edge in path((0,0,0),(0,16,0),(4,16,0),(0,6,0))]))
item('fan|table fan|electric fan','a motor with blades inside a round guard',tube(0,6,0,15,4,'z',4)+stroke((0,-10,0),(0,-21,0))+ring(0,-21,0,10)+draw(((-15,6,0),(15,6,0)),((0,-9,0),(0,21,0))))
item('tripod|camera tripod','a three legged camera support',draw(((0,12,0),(17,-18,0)),count=3,spin=True)+tube(0,15,0,6,3))
item('crane|tower crane','a high lifting tower with a suspended hook',box(-9,-1,0,3,21,3)+stroke((-21,15,0),(22,15,0),(22,-2,0),(19,-5,0),(17,-3,0))+stroke((-21,15,0),(-9,22,0),(22,15,0))+grid(5,(-9,-19,3),(0,7,0),((-3,0,0),(3,7,0))))
item('swing|swing set|garden swing','a hanging seat on a playground frame',pair('x',16,*path((0,-15,11),(0,17,0),(0,-15,-11)))+stroke((-16,17,0),(16,17,0))+pair('x',9,((0,-7,0),(0,17,0)))+frame(0,-7,0,10,0,4))


# Bathroom, laundry and kitchen
item('bathtub|bath tub|bath','a deep tub for soaking in hot water',
     frame(0,8,0,22,0,12)+frame(0,-8,0,17,0,8)+group(*(stroke((17*i,-8,8*j),(22*i,8,12*j)) for i in (-1,1) for j in (-1,1)))+stroke((-17,8,0),(-17,15,0),(-10,15,0),(-10,12,0)))
item('sink|washbasin|wash basin','a basin on a pedestal for washing hands',
     lathe(0,0,(-19,8),(-17,6),(2,5),(5,11),(11,17))+stroke((0,11,-15),(0,19,-15),(0,19,-3),(0,15,-3)))
item('toilet|toilet bowl','a bathroom fixture with a flush tank',
     lathe(0,3,(-18,10),(-13,9),(-7,6),(-1,13),(4,13))+ring(0,4,3,10)+box(0,11,-12,12,10,4))
item('shower|shower stall','a glass cubicle with an overhead shower head',
     box(0,0,0,12,21,12)+frame(0,-18,0,12,0,12)+stroke((0,-4,-12),(0,17,-12),(0,17,1),(0,14,1))+lathe(0,1,(14,1),(11,6)))
item('toothbrush|tooth brush','a long brush with short bristles for cleaning teeth',
     box(-3,-3,0,20,2,3)+grid(6,(7,-1,0),(3,0,0),*path((0,0,-3),(0,8,-3),(0,8,3),(0,0,3))))
item('comb|hair comb','a flat handle with a row of teeth for hair',
     box(0,5,0,21,2,2)+grid(15,(-21,3,0),(3,0,0),*path((0,0,-2),(0,-13,0),(0,0,2))))
item('hair dryer|hairdryer|blow dryer','a handheld blower for drying hair',
     tube(-7,5,0,10,10,'x',4)+ring(18,5,0,5,'x')+pair('z',5,((3,14,0),(18,5,0)),((3,-4,0),(18,5,0)))+box(-8,-11,0,4,8,4))
item('soap dispenser|liquid soap pump','a pump bottle for liquid soap',
     lathe(0,0,(-17,11),(5,11),(9,5),(12,5),(13,2),(18,2))+stroke((-4,18,0),(12,18,0),(14,15,0)))
item('toilet paper|toilet roll|paper roll','a roll of tissue on a cardboard tube',
     tube(0,4,0,13,12,'x')+pair('x',12,*path((0,4,13),(0,-17,13)))+stroke((-12,-17,13),(12,-17,13))+group(*(ring(i,4,0,5,'x') for i in (-12,12))))
item('hanger|clothes hanger|coat hanger','a triangular jacket support with a curved hook',
     prism(2,(-23,-9),(0,7),(23,-9))+stroke((0,7,0),(0,12,0),(5,17,0),(1,21,0),(-4,20,0),(-5,17,0)))
item('vacuum cleaner|vacuum|hoover','a wheeled cleaning machine with suction hose and nozzle',
     box(-10,-5,0,11,8,8)+axle(-15,-10,8,5)+stroke((0,0,0),(5,12,0),(15,15,0),(19,9,0),(16,-11,0))+box(16,-13,0,4,2,10))
item('mop|floor mop','a floor cleaning stick with dangling strings',
     tube(0,2,0,2,20,n=4)+draw(((2,-15,0),(10,-23,0)),count=14,spin=True))
item('clothespin|clothes peg','a spring clip for hanging laundry',
     pair('y',3,*rect(0,0,0,21,0,4))+tube(2,0,0,3,5,'z',4)+stroke((-21,-3,-4),(-14,3,-4)))
item('fan heater|space heater|radiator','a portable heater with many fins',
     grid(9,(-16,0,0),(4,0,0),*rect(0,0,0,0,15,7))+box(0,0,0,17,12,3)+pair('x',12,((0,-16,-11),(0,-16,11))))
item('coffee maker|coffee machine|drip brewer','a countertop brewer with a glass carafe',
     box(0,-15,0,14,2,12)+box(0,1,-9,12,14,3)+box(0,15,0,14,4,12)+lathe(0,3,(-13,9),(-7,10),(1,7),(5,7))+arch(8,-5,3,5,6))
item('fork|dinner fork','an eating utensil with four tines',
     box(-9,0,0,14,1,2)+stroke((5,0,-6),(5,0,6))+grid(4,(5,0,-6),(0,0,4),*path((0,0,0),(9,0,0),(17,4,0))))
item('spoon|soup spoon|tablespoon','a utensil with a shallow curved bowl',
     lathe(12,0,(-5,3),(-3,7),(0,9))+box(-10,0,0,13,1,2))
item('kitchen knife|knife|chef knife','a sharp triangular blade with a handle',
     box(-14,0,0,9,3,3)+prism(1,(-5,4),(24,4),(15,-3),(-5,-6)))
item('salt shaker|pepper shaker','a table seasoning container with a pierced cap',
     lathe(0,0,(-18,12),(-14,12),(8,8),(10,9),(16,8),(18,4))+draw(((-2,18,0),(2,18,0)),count=3,spin=True))
item('wine rack|bottle rack','a shelf of diamond shaped bottle compartments',
     box(0,0,0,18,18,9)+pair('z',9,*path((0,18,0),(18,0,0),(0,-18,0),(-18,0,0),(0,18,0)),((-18,-18,0),(18,18,0)),((-18,18,0),(18,-18,0))))

# Music, sport, games and playgrounds
item('violin|fiddle','a bowed string instrument with a narrow waist',
     prism(4,(-6,-19),(6,-19),(9,-14),(5,-7),(8,0),(5,5),(-5,5),(-8,0),(-5,-7),(-9,-14))+
     box(0,14,0,2,9,2)+grid(4,(-1.5,-14,5),(1,0,0),((0,0,0),(0,36,0))))
item('trumpet|bugle','a brass horn with a flaring bell and three pistons',
     draw(*path((-23,5,0),(6,5,0),(8,0,0),(6,-6,0),(-13,-6,0),(-15,0,0),(-13,2,0),(8,2,0)))+
     grid(3,(-9,-5,0),(5,0,0),((0,0,0),(0,16,0)),((-2,16,0),(2,16,0)))+
     ring(20,2,0,10,'x')+pair('z',1,((8,2,0),(20,12,0)),((8,2,0),(20,-8,0))))
item('flute|recorder','a slim wind instrument with a row of finger holes',
     tube(0,0,0,3,23,'x',4)+group(*(ring(x,0,3,1.3,'z',12) for x in range(-14,15,4))))
item('harp|concert harp','a standing triangular instrument with vertical strings',
     prism(3,(-16,20),(-4,15),(9,18),(17,13),(-13,-20))+draw(*[((x,15,3),(x,x-7,3)) for x in range(-10,14,3)]))
item('xylophone|glockenspiel','a percussion instrument with a row of tuned wooden bars',
     pair('z',6,*rect(0,-2,0,21,2,0))+draw(*(e for i in range(7) for e in rect(-18+6*i,0,0,2,0,15-i))))
item('hockey stick|ice hockey stick','an angled stick for moving a puck on ice',prism(2,(-11,21),(-8,22),(1,-14),(17,-13),(17,-19),(-2,-19)))
item('bowling pin|skittle','a target for a heavy ball at a bowling alley',
     lathe(0,0,(-20,5),(-15,9),(-7,10),(6,4),(14,6),(19,4),(21,0)))
item('golf club|putter','a long shaft with a heavy striking end for golf',
     tube(-6,13,0,2,10,n=4)+stroke((-6,3,0),(0,-16,0))+box(7,-18,0,8,3,4))
item('ping pong paddle|table tennis bat','a round paddle with a short grip',
     tube(0,7,0,14,2,'z',4)+box(0,-14,0,4,8,2))
item('boxing ring|wrestling ring','a raised square platform surrounded by ropes',
     box(0,-7,0,18,3,18)+posts(0,3,0,18,7,18)+grid(3,(0,0,0),(0,5,0),*rect(0,0,0,18,0,18)))
item('chess king|king chess piece','the tallest chess piece with a cross on top',
     lathe(0,0,(-22,13),(-18,13),(-15,8),(2,5),(4,9),(6,6),(14,10))+draw(((0,14,0),(0,24,0)),((-5,20,0),(5,20,0))))
item('chess bishop|bishop chess piece','a chess piece with a pointed mitre',
     lathe(0,0,(-20,13),(-17,13),(-14,8),(3,4),(5,9),(7,5),(13,8),(21,0))+stroke((0,12,8),(6,18,0)))
item('chessboard|chess board|checkerboard','a square playing board divided into sixty four squares',
     box(0,0,0,20,2,20)+grid(7,(-15,2,0),(5,0,0),((0,0,-20),(0,0,20)))+grid(7,(0,2,-15),(0,0,5),((-20,0,0),(20,0,0))))

def gondolas():
    # Keep the seats level. Three offset groups cover the vertical,
    # horizontal and diagonal pairs, even as the view rotates.
    seat_edges=rect(0,0,0,3,0,4)
    d=18*sin(tau/8)
    repeats=group(grid(2,(0,-17,0),(0,36,0),*seat_edges),
                  grid(2,(-18,1,0),(36,0,0),*seat_edges),
                  pair('x',d,*rect(0,1-d,0,3,0,4),*rect(0,1+d,0,3,0,4)))
    endpoints=[edge for i in range(8)
               for edge in rect(18*sin(tau*i/8),1+18*cos(tau*i/8),0,3,0,4)]
    return Wire(repeats.f,endpoints)


item('ferris wheel|observation wheel','a large rotating amusement ride with suspended seats',
     axle(0,3,4,18)+pair('z',4,((0,-15,0),(0,21,0)),((-18,3,0),(18,3,0)),((-13,-10,0),(13,16,0)),((-13,16,0),(13,-10,0)))+
     pair('z',7,*path((-11,-22,0),(0,3,0),(11,-22,0)))+
     gondolas())
item('slide|playground slide','a play structure with a ladder leading to a sloping chute',
     pair('z',6,*path((-20,-13,0),(-12,13,0),(-5,13,0),(16,-13,0),(22,-13,0)))+grid(6,(-20,-13,0),(1.6,5.2,0),((0,0,-6),(0,0,6)))+pair('x',19,((0,-13,-6),(0,-13,6))))
item('seesaw|teeter totter','a playground beam balanced on a pivot',
     prism(6,(-5,-11),(0,0),(5,-11))+pair('z',4,((-23,-8,0),(23,8,0)))+stroke((-17,-6,-4),(-17,1,-4),(-17,1,4),(-17,-6,4))+stroke((17,6,-4),(17,13,-4),(17,13,4),(17,6,4)))

# Construction and rescue
item('excavator|digger|backhoe','a tracked vehicle with a jointed digging arm and bucket',
     box(-8,-12,0,13,5,9)+box(-13,0,0,7,7,7)+pair('z',4,*path((-6,0,0),(3,19,0),(17,8,0),(20,-7,0)))+
     prism(6,(20,-6),(23,-11),(21,-15),(14,-14),(13,-11))+axle(-15,-12,9,4)+axle(-2,-12,9,4))
item('forklift|fork lift|lift truck','a warehouse vehicle for lifting heavy pallets',
     box(-8,-5,0,12,6,9)+box(-10,9,0,8,8,8)+axle(-15,-13,9,5)+axle(3,-13,9,5)+
     pair('z',6,*path((7,19,0),(7,-11,0),(23,-11,0))))
item('fire engine|fire truck|firetruck','a rescue truck with an extending ladder',
     box(-8,-1,0,14,7,8)+box(14,2,0,7,10,8)+fleet(14,-10,8,5)+
     pair('z',4,((-21,8,0),(17,17,0)))+grid(9,(-21,8,0),(4,.95,0),((0,0,-4),(0,0,4))))
item('ambulance|emergency van','an emergency vehicle with a medical cross',
     box(-7,1,0,15,12,9)+box(15,-3,0,7,8,9)+fleet(14,-11,9,5)+box(3,15,0,4,2,7)+
     pair('z',9,((-13,1,0),(-1,1,0)),((-7,-5,0),(-7,7,0))))
item('bulldozer|dozer','a heavy earthmover with a wide blade',
     box(-5,-1,0,14,7,9)+box(-11,11,0,7,6,7)+axle(-13,-10,9,6)+axle(5,-10,9,6)+
     pair('z',10,((4,-9,0),(17,-9,0)))+prism(14,(16,-2),(18,-2),(21,-14),(17,-14)))
item('wheel loader|front end loader','a wheeled tractor with a scoop in front',
     box(-5,0,0,13,5,8)+box(-9,10,0,6,5,6)+axle(-13,-8,8,7)+axle(6,-8,8,7)+
     pair('z',6,((1,5,0),(17,0,0)))+prism(10,(16,3),(18,3),(24,-6),(18,-6)))
item('tractor trailer|semi truck|articulated lorry','a highway tractor towing a long freight container',
     box(-8,4,0,16,10,7)+box(16,0,0,7,8,7)+axle(-19,-8,7,4)+axle(-10,-8,7,4)+axle(11,-8,7,4)+axle(20,-8,7,4))
item('wheelchair ramp|access ramp','a ramp with sloping handrails on both sides',
     prism(10,(-20,-8),(20,-8),(20,6))+pair('z',10,*path((-20,-8,0),(-20,1,0),(20,15,0),(20,6,0))))
# Animals and fruit
item('elephant|elephant calf','a huge mammal with a flexible trunk and big ears',
     animal(13,8,9)+orb(12,5,0,9)+pair('z',8,*path((12,10,0),(4,15,0),(4,-1,0),(13,1,0),(12,10,0)))+
     stroke((20,7,0),(23,1,0),(21,-10,0),(25,-11,0))+stroke((-13,2,0),(-19,-9,0)))
item('giraffe|giraffe calf','a browsing animal with long legs and a high neck',
     box(-4,-2,0,10,5,5)+posts(-4,-12,0,8,7,4)+stroke((5,3,0),(9,18,0),(12,18,0),(8,1,0))+
     box(13,18,0,6,3,3)+pair('z',2,((10,21,0),(10,24,0))))
item('pig|piglet|hog','a stocky farm animal with a short snout',
     animal(13,7,5)+orb(13,2,0,7)+tube(20,1,0,4,3,'x',4)+pair('z',4,*path((10,7,0),(9,13,0),(15,8,0)))+
     stroke((-13,3,0),(-18,7,0))+ring(-20,7,0,3,'z'))
item('snail|garden snail','a creeping mollusk with a spiral shell and two feelers',
     prism(5,(-22,-9),(13,-9),(20,-4),(23,-13),(-21,-13))+tube(-5,4,0,13,6,'z',6)+
     pair('z',6,*path((-5,4,0),(-2,6,0),(-4,10,0),(-12,7,0),(-12,0,0),(-4,-6,0),(7,1,0)))+
     pair('z',4,((19,-5,0),(23,6,0))))
item('pineapple|ananas','a tropical fruit with a tuft of pointed leaves',
     lathe(0,0,(-20,7),(-14,12),(-3,13),(5,11),(10,6),n=10)+
     draw(*path((3,10,0),(11,22,0),(0,11,0)),count=9,spin=True))
item('banana|plantain','a long curved yellow fruit with a stem',
     prism(4,(-21,10),(-13,0),(2,-5),(15,-1),(20,9),(22,7),(20,-5),(10,-13),(-7,-12),(-18,-5),(-23,9)))
