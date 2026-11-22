"""Read a narrow three-branch arrow from one raster component."""

import math

import cv2
import numpy as np


def thin(component):
    mask=np.pad(component.astype(bool),1)
    pixels=mask[1:-1,1:-1]
    neighbors=(mask[:-2,1:-1],mask[:-2,2:],mask[1:-1,2:],mask[2:,2:],
               mask[2:,1:-1],mask[2:,:-2],mask[1:-1,:-2],mask[:-2,:-2])
    # Zhang–Suen thinning. Removing only simple boundary pixels preserves junctions.
    while True:
        changed=False
        for first_pass in (True,False):
            n,e,s,w=neighbors[::2]
            count=sum(neighbors)
            rises=sum(~u&v for u,v in zip(neighbors,neighbors[1:]+neighbors[:1],strict=True))
            first=(n&e&s) if first_pass else (n&e&w)
            second=(e&s&w) if first_pass else (n&s&w)
            remove=pixels&(count>=2)&(count<=6)&(rises==1)&~first&~second
            if np.any(remove):
                pixels[remove]=False
                changed=True
        if not changed:
            return pixels


def branches(skeleton):
    points=set(zip(*np.nonzero(skeleton)[::-1],strict=True))
    graph={}
    for x,y in points:
        graph[x,y]=[(x+dx,y+dy) for dy in (-1,0,1) for dx in (-1,0,1)
                    if (dx or dy) and (x+dx,y+dy) in points and
                    (not dx or not dy or ((x+dx,y) not in points and (x,y+dy) not in points))]
    tips=sorted(p for p,links in graph.items() if len(links)==1)
    paths=[]
    for tip in tips:
        path=[tip,graph[tip][0]]
        while len(graph[path[-1]])==2 and len(path)<=len(points):
            path.append(next(p for p in graph[path[-1]] if p!=path[-2]))
        if len(graph[path[-1]])>=3:
            paths.append(np.asarray(path))
    return paths


def arrow_segments(component):
    """Return the wing tips, junction, shaft polyline, and stroke width."""
    height,width=component.shape
    if min(width,height)<18 or max(width,height)<46:
        return None
    area=int(component.sum())
    if area>.72*width*height:
        return None
    distance=cv2.distanceTransform(np.pad(component.astype(np.uint8),1),cv2.DIST_L2,5)[1:-1,1:-1]
    skeleton=thin(component)
    paths=branches(skeleton)
    if not paths:
        return None
    stroke=2*float(np.median(distance[skeleton]))-1
    paths=[path for path in paths if math.dist(path[0],path[-1])>=.55*stroke]
    if len(paths)!=3 or not 6<=stroke<=35:
        return None
    paths.sort(key=lambda path:math.dist(path[0],path[-1]))
    tips=np.asarray([path[0] for path in paths],dtype=float)
    joints=np.asarray([path[-1] for path in paths],dtype=float)
    hinge=joints.mean(axis=0)
    if np.max(np.linalg.norm(joints-hinge,axis=1))>.4*stroke:
        return None
    vectors=tips-hinge
    lengths=np.linalg.norm(vectors,axis=1)
    if lengths[1]>1.55*lengths[0] or lengths[2]<1.6*lengths[1]:
        return None
    unit=vectors[:2]/lengths[:2,None]
    if not -.86<np.dot(*unit)<.55:
        return None
    shaft=cv2.approxPolyDP(paths[2][::-1].astype(np.float32),stroke*.32,False)[:,0].astype(float)
    if not 2<=len(shaft)<=4 or np.dot(unit.sum(axis=0),shaft[1]-hinge)<=0:
        return None
    # Thinning puts a three-way junction inside the head. Extend to the tip.
    direction=unit.sum(axis=0)
    hinge-=direction/np.linalg.norm(direction)*stroke*.45
    shaft[0]=hinge
    return tips[:2],hinge,shaft,stroke
