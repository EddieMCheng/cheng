"""Fit the editable endpoints of changing radial shapes from a single raster."""
from dataclasses import dataclass
import math

import cv2
import numpy as np

# Endpoint order is radial offset, major radius, tilt in turns, then RGB.
UNITS = np.array([1.05, .85, .028, 10, 10, 10])
CHANGE = np.array([4, 2.6, .05, 29, 29, 29])
UPPER = np.array([256,60,.21,255,255,255])


@dataclass(frozen=True)
class Mark:
    label: int
    turn: float
    value: tuple
    stroke: float


@dataclass(frozen=True)
class Band:
    count: int
    first: float
    mode: str
    start: tuple
    end: tuple
    stroke: float


@dataclass(frozen=True)
class Hypothesis:
    band: Band
    rms: tuple
    peak: float

    @property
    def error(self):
        return float(np.mean(np.square(self.rms)))

    def supported(self):
        start,end=self.band.start,self.band.end
        return (max(self.rms)<=1.45 and self.peak<=3.6 and
                min(start[0],end[0])>=8 and min(start[1],end[1])>=3 and
                min(start[2],end[2])>=-.016 and max(start[2],end[2])<=.218 and
                min(*start[3:],*end[3:])>=-13 and max(*start[3:],*end[3:])<=268)

    def clipped(self):
        band=self.band
        return Band(band.count,band.first,band.mode,tuple(np.clip(band.start,0,UPPER)),
                    tuple(np.clip(band.end,0,UPPER)),band.stroke)


def wrap(turn):
    return (turn+.5) % 1-.5


def progression(t, mode):
    return 1-abs(2*t-1) if mode == 'return' else t


def contour_ellipse(contour):
    (x, y), (w, h), theta = cv2.fitEllipse(contour)
    major, minor = max(w,h)/2, min(w,h)/2
    direction = math.radians(theta+(90 if h>w else 0))
    return np.array([x,y]), major, minor, direction


def measure_marks(pixels, signal, mask, center, extent):
    _, labels, stats, centroids = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    marks = []
    for label, (left,top,width,height,area) in enumerate(stats[1:], 1):
        if not 26<=area<=2700 or min(width,height)<7 or max(width,height)>89:
            continue
        if not .16*extent < math.dist(centroids[label]+.5,center) < .91*extent:
            continue
        region = np.s_[top:top+height,left:left+width]
        component = labels[region] == label
        strengths = signal[region]
        peak = float(np.quantile(strengths[component],.9))
        core = component & (strengths >= max(12,.48*peak))
        contours, links = cv2.findContours(core.astype(np.uint8),cv2.RETR_CCOMP,cv2.CHAIN_APPROX_NONE)
        if not contours:
            continue
        tree = links.reshape(-1,4)
        exterior = max((i for i,row in enumerate(tree) if row[3]<0),key=lambda i:cv2.contourArea(contours[i]))
        outline = contours[exterior]
        perimeter_area = cv2.contourArea(outline)
        if len(outline)<12 or perimeter_area<18:
            continue
        origin,a,b,direction = contour_ellipse(outline)
        if not 2.4<b<=a<=43:
            continue
        if not .85 <= perimeter_area/(math.pi*a*b) <= 1.14:
            continue
        inner = [contours[i] for i,row in enumerate(tree) if row[3]==exterior and
                 len(contours[i])>=8 and cv2.contourArea(contours[i])>.24*perimeter_area]
        stroke = 0.
        if len(inner)==1:
            inside, c, d, _ = contour_ellipse(inner[0])
            if math.dist(origin,inside) > 1 or not 2<d<=b or c>a*(1+.025):
                continue
            # Contours trace the centers of edge pixels; averaging the two edges estimates the centerline.
            stroke = max(.8, (.5+(a-c)+(b-d))/2)
            origin, a, b = (origin+inside)/2, (a+c)/2, (b+d)/2
        elif not inner and core.sum() >= .85*perimeter_area:
            a, b = a+.43, b+.43
        else:
            continue
        if b/a<.90:
            axis=np.array([math.cos(direction),math.sin(direction)])
        else:
            axis=None
        xy=origin+np.array([left+.5,top+.5])-center
        distance = float(np.linalg.norm(xy))
        if axis is not None and abs(axis@xy)/distance<.965:
            continue
        turn = math.atan2(xy[0],-xy[1])/math.tau
        tilt = math.acos(min(1,b/a))/math.tau
        ink = np.median(pixels[region][component & (strengths>=.81*peak)],axis=0)
        marks.append(Mark(label,turn,(distance,a,tilt,*map(float,ink)),stroke))
    return marks, labels


def hypotheses(marks):
    count = len(marks)
    if not 6<=count<=24:
        return
    widths = np.array([m.stroke for m in marks])
    if (widths.min()==0 and widths.max()>0) or np.ptp(widths)>1.5:
        return
    turns=np.array([m.turn for m in marks])
    moment=np.exp(1j*math.tau*count*turns).mean()
    if abs(moment)<.85:
        return
    origin=np.angle(moment)/(math.tau*count)
    slots=np.rint((turns-origin)*count).astype(int)
    if len(set(slots%count))!=count or max(abs((turns-origin)*count-slots))>.18:
        return
    ordered=np.argsort(slots%count)
    values=np.asarray([marks[j].value for j in ordered])
    if np.max(np.ptp(values,axis=0)/CHANGE)<1:
        return

    stroke=float(np.median(widths))
    samples=np.arange(1,count+1)/count
    for mode in ('ramp','return'):
        design=np.column_stack((np.ones(count),progression(samples,mode)))
        inverse=np.linalg.pinv(design)
        for seam in range(count):
            observed=np.roll(values,-seam,axis=0)
            fit=inverse@observed
            residual=(observed-design@fit)/UNITS
            start, end=fit[0], fit.sum(axis=0)
            band=Band(count,wrap(origin+seam/count),mode,tuple(start),tuple(end),stroke)
            yield Hypothesis(band,tuple(np.sqrt(np.mean(residual**2,axis=0))),float(np.max(abs(residual))))


def fit_band(marks):
    options=(candidate for candidate in hypotheses(marks) if candidate.supported())
    best=min(options,key=lambda candidate: candidate.error,default=None)
    return best.clipped() if best else None


def find_bands(pixels, signal, mask, center, extent, decoder=fit_band):
    marks,labels=measure_marks(pixels,signal,mask,center,extent)
    marks.sort(key=lambda m: (bool(m.stroke),m.value[0]))
    edges=[0]
    for i,(previous,current) in enumerate(zip(marks,marks[1:]),1):
        if bool(previous.stroke)!=bool(current.stroke) or current.value[0]-previous.value[0]>max(6,.067*extent):
            edges.append(i)
    result,used=[],[]
    for a,b in zip(edges,edges[1:]+[len(marks)],strict=True):
        group=marks[a:b]
        band=decoder(group)
        if band is not None:
            result.append(band)
            used.extend(m.label for m in group)
    return result,np.isin(labels,used)
