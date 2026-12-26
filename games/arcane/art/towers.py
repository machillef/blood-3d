"""Defences of the shrine. Each upgrade is a new silhouette on the same bearing."""

from math import cos, sin, tau
from random import Random

from craft import Batch, radial, tint
from courts import grain
from materials import clear_scene, export_glb, loop, mat_simple_gloss, pivot
from relics import GOLD, HONEY, IVORY, PATINA, SLATE, STEEL, alloy, jewel

# The powered inlay along the column, the centre of the stone and its light.
POWER = {
    "arcane": ("#bd71fd","#440e85","#faa6ff"),
    "pyro": ("#ff6424","#991304","#ffbb2c"),
    "frost": ("#73efff","#0255a7","#c4faff"),
    "storm": ("#ffc63c","#e5700a","#fffa90"),
}


def pedestal(kind, level, stone, brass, seams):
    h = {"arcane":.94, "pyro":.69, "frost":.67, "storm":.86}[kind]+(level-1)*.096
    sides = 8 if kind != "frost" else 6
    trim = STEEL if kind == "frost" else GOLD
    base = {"arcane":"#575070", "pyro":"#553b33", "frost":"#81aabe", "storm":"#435557"}[kind]
    phase = tau/(2*sides)
    stone.lathe(0,0,[(.661,.053),(.671,.136),(.53,.214),(.53,.292),(.47,.348),
                     (.365,h-.131),(.40,h-.064),(.4,h)],base,sides,phase)
    brass.lathe(0,0,[(.566,.224),(.585,.268),(.536,.306)],trim,sides,phase)
    brass.lathe(0,0,[(.396,h-.054),(.486,h-.014),(.46,h+.055),(.364,h+.081)],trim,sides,phase)
    seams.lathe(0,0,[(.405,h-.108),(.417,h-.061)],IVORY,sides,phase)
    for k in range(sides):
        a = tau*k/sides
        column = [radial(0,0,.536,a,.176),radial(0,0,.482,a,.42),radial(0,0,.382,a,h-.082)]
        stone.sweep(column,[.122,.085,.043],tint(base,1.48),4)
        if level>=2:
            brass.sweep([radial(0,0,r,a,z) for r,z in [(.614,.229),(.544,.458),(.412,h-.093)]],
                        [.056,.033,.013],trim,4)
        if level==3 or k%2==0:
            seams.beam(radial(0,0,.485,a+phase,.354),radial(0,0,.37,a+phase,h-.167),.018,IVORY,.03,4)
    return h


def arcane(level,h,stone,brass,light,gem):
    """A focusing lens held over an open crescent. Two more leaves fold out at each tier."""
    z = h+.704
    gem.lathe(0,0,[(.003,z-.55),(.243,z-.167),(.311,z+.086),(.268,z+.203),(.006,z+.579)],
              "#ffeaff",6,tau/12)
    light.lathe(0,0,[(.26,h+.075),(.165,h+.16),(.007,h+.41)],IVORY,6)
    for sign in (-1,1):
        outer = [(sign*.226,0,h+.061),(sign*.479,0,h+.379),(sign*.519,0,h+.77),
                 (sign*.414,0,h+1.094),(sign*.251,0,h+1.277)]
        brass.sweep(outer,[.117,.117,.082,.047,.006],GOLD,6)
        light.sweep([(x,y-.086,z) for x,y,z in outer[1:4]],[.026,.041,.012],IVORY,5)
        if level>=2:
            stone.blade((sign*.235,.06,h+.03),(sign*.695,.037,h+.321),(sign*.855,.134,h+.95),
                        (sign*.514,.18,h+.65),(sign*.615,-.089,h+.505),"#746489",(0,.267,0))
            brass.sweep([(sign*.422,0,h+.111),(sign*.692,.023,h+.325),(sign*.855,.126,h+.976)],
                        [.043,.039,.004],GOLD,5)
        if level==3:
            light.blade((sign*.567,.06,h+.25),(sign*.843,.061,h+.39),(sign*.965,.093,h+.665),
                        (sign*.752,.055,h+.52),(sign*.767,-.035,h+.43),IVORY,(0,.179,0))
    if level>=2:
        brass.sweep([(.647*cos(i*tau/36),.559*sin(i*tau/36),z+.228*cos(i*tau/36))
                     for i in range(36)],.028,GOLD,5,True)
    if level==3:
        brass.sweep([(.649*cos(i*tau/36),.564*sin(i*tau/36),z-.26*cos(i*tau/36))
                     for i in range(36)],.022,STEEL,5,True)
        for i in range(3):
            x,y,_ = radial(0,0,.632,i*tau/3,0)
            gem.lathe(x,y,[(.002,z-.116),(.084,z),(.006,z+.157)],"#ffeeff",5)
    loop(pivot(gem.object(),(0,0,z)),4,turn=(0,0,1),lift=.075)


def pyro(level,h,stone,brass,light,gem):
    """A furnace and elevating bombard. Local -Y is the firing direction."""
    ember,cast = "#8c3220","#412c26"
    brass.lathe(0,0,[(.344,h+.032),(.544,h+.225),(.544,h+.313),(.485,h+.377)],ember,10)
    light.lathe(0,0,[(.495,h+.315),(.509,h+.368)],IVORY,10)
    for sign in (-1,1):
        support = [(sign*.378,.014,h+.158),(sign*.49,.054,h+.52),(sign*.477,.128,h+.81)]
        stone.sweep(support,[.199,.152,.061],cast,5)
        brass.beam((sign*.31,0,h+.589),(sign*.63,0,h+.589),.199,HONEY,.171,8)
        light.beam((sign*.628,0,h+.589),(sign*.665,0,h+.589),.107,IVORY,.092,8)
        if level>=2:
            brass.sweep([(sign*.397,.14,h+.19),(sign*.719,.257,h+.683),(sign*.657,.396,h+1.147)],
                        [.144,.091,.005],GOLD,5)
            gem.sweep([(sign*.583,.218,h+.493),(sign*.678,.25,h+.838),(sign*.55,.32,h+1.076)],
                      [.152,.127,.008],"#ffab49",6)
    y,z = -.64,.77
    def muzzle(d,x):
        return (x,y*d,h+.289+z*d)
    count = 2 if level==3 else 1
    r = .311 if count==2 else .421
    for k in range(count):
        x = (k-.5)*.539 if count==2 else 0
        brass.beam(muzzle(-.37,x),muzzle(.83,x),r*.83,cast,r,10)
        for d in [.086,.38,.756]:
            brass.beam(muzzle(d,x),muzzle(d+.108,x),r*1.09,GOLD,r*1.13,10)
            light.beam(muzzle(d-.053,x),muzzle(d-.006,x),r*1.008,IVORY,r*1.009,10)
        brass.beam(muzzle(.857,x),muzzle(.9,x),r*.902,"#392925",r*.9,10)
        gem.beam(muzzle(.897,x),muzzle(.927,x),r*.726,IVORY,r*.744,10)
        light.beam(muzzle(.926,x),muzzle(.966,x),r*.393,IVORY,r*.226,8)
    if level==3:
        for k in range(3):
            x = (k-1)*.231
            brass.sweep([(x,.31,h+.429),(x*1.32,.61,h+.829),(x*1.43,.71,h+1.313-.21*(k%2))],
                        [.155,.084,.009],ember,6)
    loop(pivot(gem.object(),(0,-.515,h+.92)),1,grow=.049)


def frost(level,h,stone,brass,light,gem):
    """A white-metal crown grows into a spray of long, inclined ice crystals."""
    gem.lathe(0,0,[(.084,h+.18),(.324,h+.57),(.244,h+1.081),(.012,h+1.689)],IVORY,5)
    for k in range(6):
        a = tau*k/6
        root = radial(0,0,.282,a,h+.058)
        arm = radial(0,0,.489,a,h+.42)
        tip = radial(0,0,.399,a,h+.88)
        brass.sweep([root,arm,tip],[.146,.094,.005],STEEL,5)
        light.beam(radial(0,0,.468,a,h+.246),arm,.058,IVORY,.077,5)
        if level>=2 and (k!=1 and k!=4 or level==3):
            high = h + (.889 if k%2==0 else 1.142)
            gem.sweep([arm,radial(0,0,.56,a,h+.634),radial(0,0,.809,a,high)],
                      [.05,.15,.009],"#b1f2ff",5)
        if level==3:
            x,y,_ = radial(0,0,.719,a,0)
            light.sweep([(x,y,h+.04),(1.193*x,1.193*y,h+.246),(1.276*x,1.276*y,h+.416)],
                        [.011,.067,.006],STEEL,4)
    if level==3:
        brass.sweep([(.633*cos(tau*i/6),.633*sin(tau*i/6),h+.632) for i in range(6)],
                    .025,STEEL,5,True)
    loop(pivot(gem.object(),(0,0,h+.571)),2,lift=.064,sway=(0,0,.12))


def storm(level,h,stone,brass,light,gem):
    """Branching conductors on a stack of porcelain insulators."""
    stone.lathe(0,0,[(.34,h),(.225,h+.329),(.204,h+.73)],"#34455c",10)
    for k in range(3):
        z = h+.141+k*.173
        brass.lathe(0,0,[(.202,z),(.33,z+.057),(.32,z+.109),(.235,z+.123)],GOLD,10)
        light.lathe(0,0,[(.256,z+.116),(.245,z+.169)],IVORY,10)
    nodes = 2+level
    points = []
    for i in range(nodes):
        a = tau*i/nodes + tau/4
        pos = [(r*cos(a),r*sin(a),h+z) for r,z in
               [(.277,.118),(.562,.495),(.442,.819),(.515,1.117),(.42,1.348)]]
        brass.sweep(pos,[.148,.109,.089,.077,.009],GOLD,5)
        light.sweep([pos[2],pos[3],pos[4]],[.036,.101,.024],IVORY,5)
        points.append(pos[3])
        if level>=2:
            brass.sweep([pos[1],radial(0,0,.764,a,h+.663),radial(0,0,.824,a,h+1.079)],
                        [.109,.097,.004],PATINA,4)
    if level==3:
        for k,start in enumerate(points):
            end = points[k-1]
            mid = tuple((x+y)/2 for x,y in zip(start,end))
            light.sweep([start,mid,(mid[0]*1.22,mid[1]*1.22,mid[2]+.082),end],
                        [.022,.027,.034,.011],IVORY,3)
    gem.lathe(0,0,[(.02,h+.52),(.19,h+.771),(.236,h+1.05),(.037,h+1.393)],IVORY,5)
    rng = Random(321)
    for i in range(7):
        a = i*tau/7
        z = h+rng.uniform(.85,1.25)
        gem.beam(radial(0,0,.11,a,z),radial(0,0,.356,a+.22,z+.28),.091,IVORY,.009,4)
    loop(pivot(gem.object(),(0,0,h+1.0)),2,turn=(0,0,-1),lift=.082)


def tower(path,kind,level):
    clear_scene()
    color,low,high = POWER[kind]
    stone = Batch("Fluted plinth",grain("Quarried stone",324,128),1.43)
    brass = Batch("Armature",alloy(),.98)
    light = Batch("Inscriptions",mat_simple_gloss("Chased metal",high,.31,.22,color,2.71))
    gem = Batch("Focus",jewel("Channel",low,high,3.62),.86)
    h = pedestal(kind,level,stone,brass,light)
    draw = {"arcane":arcane,"pyro":pyro,"frost":frost,"storm":storm}
    draw[kind](level,h,stone,brass,light,gem)
    for batch in (stone,brass,light):
        batch.object()
    export_glb(path)
