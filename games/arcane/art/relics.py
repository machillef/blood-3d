"""The sun compass turns up on the masonry, build sites and the guarded relic."""

import math
from math import cos, sin, tau

import numpy as np

from craft import Batch, circle, radial, tint
from courts import grain
from materials import (clear_scene, export_glb, fbm, loop, mat_simple_gloss, mix,
                       pbr_surface, pivot, rgb, smoothstep)

GOLD = "#f0bb68"
HONEY = "#b07d44"
PATINA = "#4d8280"
SLATE = "#414c56"
IVORY = "#e6ddc4"
STEEL = "#c3e0e1"


def alloy():
    """Brushed, slightly oxidised alloy, tinted at each vertex."""
    aged = fbm(389,4,16,39,n=128)
    brush = fbm(33,(5,84),(18,123),n=128)
    oxide = smoothstep(.56,.74,aged)
    patina = mix(rgb("#eff0ec"),rgb("#8eaca4"),oxide)
    return pbr_surface("Fire gilt",patina,aged*.004+brush*.002,
                       .19+.15*brush+.28*oxide,.79-.47*oxide,.72)


def jewel(name, low, high, light, n=128):
    """Stratified crystal with a luminous vein and darker edges."""
    y,x = np.mgrid[:n,:n]/n
    cloud = fbm(16,(7,2),(25,6),(65,14),n=n)
    vein = .5 + .5*np.sin(tau*(2*x+.3*np.sin(y*tau)+.9*cloud))
    t = np.clip(.52*cloud+.48*vein,0,1)
    color = mix(rgb(low),rgb(high),smoothstep(.24,.88,t))
    glow = color*smoothstep(.26,.79,t)[...,None]
    mat = pbr_surface(name,color,cloud*.004,.11+.13*cloud,.25,.67,
                      glow=glow,glow_strength=light)
    mat["blood_scroll"] = [.04,.12]
    return mat


def compass(stone, trim, light, radius, z):
    """The same eight notches fit the foundation of every tower."""
    stone.lathe(0,0,[(radius,-.07),(radius,z-.044),(.96*radius,z)],"#727677",16,tau/32)
    stone.lathe(0,0,[(radius*.83,z),(radius*.79,z+.032)],"#485053",16,tau/32)
    trim.inset(0,0,z+.006,radius*.83,radius*.88,0,tau,GOLD,32)
    trim.inset(0,0,z+.036,radius*.49,radius*.515,0,tau,HONEY,32)
    for i in range(8):
        a = tau*i/8
        col = GOLD if i%2==0 else "#ba9859"
        trim.slab([radial(0,0,r*radius,a+da,0)[:2] for da,r in
                   [(-.081,.82),(0,.65),(.081,.82),(0,1.03)]],z-.01,z+.06,col,.012)
        light.inset(0,0,z+.04,.685*radius,.72*radius,a+.114,a+.67,"#fff8dd",4)


def pad(path):
    clear_scene()
    stone = Batch("Carved slate",grain("Slate",149,128),1.)
    trim = Batch("Bearings",alloy(),1.)
    light = Batch("Mark of the ward",mat_simple_gloss("Sunstone","#fff0bd",.32,.39,"#ffcb70",1.42))
    compass(stone,trim,light,.834,.108)
    # Four tapered arms read as a plus even in the small window.
    for i in range(4):
        a = tau*i/4
        q = [(r*cos(a)-x*sin(a),r*sin(a)+x*cos(a)) for r,x in
             [(.034,.055),(.193,.053),(.305,0),(.193,-.053),(.034,-.055)]]
        light.slab(q,.144,.162,"#fff3c9",.008)
        trim.inset(0,0,.149,.337,.36,a+.15,a+tau/4-.15,GOLD,6)
    light.lathe(0,0,[(.09,.144),(.077,.176)],"#fffff0",4,tau/8)
    for batch in (stone,trim,light):
        batch.object()
    export_glb(path)


def vortex():
    """A polar flow map. Noise travels around the rim as the spiral narrows."""
    n = 256
    r,a = np.mgrid[:n,:n]/n
    fleck = fbm(139,(8,13),(16,39),(57,125),n=n)
    fog = fbm(851,(5,5),(11,18),(43,83),n=n)
    edge = .841+.052*np.sin(tau*3*a)+.14*(fog-.5)
    halo = np.exp(-np.square((r-edge)*11))
    core = np.exp(-np.square((r-edge)*54))
    swirl = .5+.5*np.cos(tau*(a*5+r*2.1+.67*fleck))
    t = np.minimum(1.,(.26+.74*swirl)*smoothstep(.14,.85,fog)*smoothstep(.04,.78,r)+.7*halo)
    dye = mix(rgb("#0e061f"),rgb("#9432ee"),t)
    dye = mix(dye,rgb("#ffc8ff"),np.minimum(1.,core*.94+.13*halo))
    shimmer = (fleck>.802)&(r>.23)&(r<.89)
    dye[shimmer] = rgb("#ffc2f9")
    gas = pbr_surface("The breach",dye,fog*.008,.74,0,glow=dye,glow_strength=3.7)
    gas["blood_scroll"] = [-.15,0.]
    mist = Batch("Eye of dusk",gas,smooth=True)
    uvs = []
    for i in range(10):
        t = .003+.997*i/9
        for k in range(49):
            a = k*tau/48
            x = .929*t*cos(a)
            z = 1.38+1.146*t*sin(a)
            y = .16*z + .67*(1-t)**2 - .087
            mist.vertex((x,y,z),"#71439b")
            uvs.append((k/48+.58*(1-t)**1.65,t*.967))
            if k and i:
                v = len(uvs)-1
                mist.faces.append((v-50,v-1,v,v-49))
    mist.object(uvs=uvs)


def portal(path):
    clear_scene()
    arch = Batch("Shard gate",grain("Obsidian",78,128),.78)
    trim = Batch("Old silver",alloy(),1.)
    rune = Batch("Wards",mat_simple_gloss("Lost glyph","#ba83ff",.28,.25,"#d45cff",3.15))
    arch.lathe(0,0,[(1.29,-.07),(1.29,.11),(1.22,.17),(1.1,.17),(1.09,.226)],"#483e5b",12)
    trim.inset(0,0,.18,1.132,1.186,0,tau,STEEL,32)
    rune.inset(0,0,.23,.95,.969,0,tau,IVORY,32)
    vortex()

    def rim(a,r=1.,offset=0.):
        z = 1.38 + 1.146*r*sin(a)
        return (.929*r*cos(a), .16*z+offset, z)

    for k in range(19):
        a,b = (k+.028)*tau/19,(k+.972)*tau/19
        mid = (a+b)*.5
        d = 1.14+.066*cos(5*mid)**2
        outer = [rim(a,.968,-.08),rim(a,d,-.113),rim(b,d,-.113),rim(b,.968,-.08)]
        front = arch.ring(outer,tint("#665975",.89+.12*sin(k*2.2)))
        back = arch.ring([(x,y+.39,z) for x,y,z in outer],"#2d2a44")
        arch.join(back,front)
        arch.faces.extend((front,back[::-1]))
        trim.sweep([rim(a,1.03,-.123),rim(mid,1.08,-.132),rim(b,1.03,-.123)],.028,STEEL,4)
        if k%2==0:
            rune.beam(rim(mid,1.03,-.145),rim(mid,1.146,-.147),.027,IVORY,.014,4)
    trim.sweep([rim(i*tau/44,.958,-.118) for i in range(44)],.047,"#b99686",6,True)
    for sign in (-1,1):
        x = sign*1.047
        arch.lathe(x,0,[(.369,.12),(.387,.29),(.318,.38),(.219,.98),(.254,1.13)],SLATE,7)
        trim.lathe(x,0,[(.345,.33),(.368,.404),(.342,.454)],GOLD,7)
        for j in (0,1):
            spine = [(x,-.148+j*.39,.77),(sign*(1.27+j*.1),-.098+j*.37,1.51),
                     (sign*(1.31+j*.12),.119+j*.39,2.06+j*.21),(sign*(1.14+j*.15),.32+j*.42,2.54+j*.35)]
            arch.sweep(spine,[.157,.216,.138,.008],"#48394a",5)
            trim.sweep([(a,b-.17,c) for a,b,c in spine[:3]],[.033,.052,.009],GOLD,5)
        trim.sweep([(sign*1.11,-.16,.74),(sign*1.16,-.184,1.13),(sign*1.29,-.293,1.43)],
                   [.142,.087,.009],GOLD,5)
    arch.blade((0,.23,2.15),(-.38,.34,2.72),(0,.52,3.34),(.38,.34,2.72),
               (0,.064,2.71),"#746783",(0,.58,0))
    rune.blade((0,.01,2.48),(-.126,.023,2.737),(0,.13,3.084),(.126,.023,2.737),
               (0,-.049,2.75),"#ecacff",(0,.33,0))
    for batch in (arch,trim): batch.object()
    loop(pivot(rune.object(),(0,.22,1.38)),2,grow=.012)
    export_glb(path)


def sanctum(path):
    clear_scene()
    altar = Batch("Shrine",grain("First marble",353,128),1.03)
    trim = Batch("Crown of the sun",alloy(),.85)
    light = Batch("Sigil",mat_simple_gloss("Aether","#b1fff5",.26,.1,"#66ffed",2.23))
    heart = Batch("Heart of dawn",jewel("Celestite","#085b82","#8affff",3.11),.83)
    altar.lathe(0,0,[(1.26,-.084),(1.26,.093),(1.17,.156),(1.07,.175),
                     (1.07,.268),(.963,.332),(.966,.429),(.92,.46)],IVORY,12)
    trim.lathe(0,0,[(1.082,.217),(1.107,.24),(1.07,.29)],GOLD,12)
    trim.inset(0,0,.467,.84,.913,0,tau,GOLD,36)
    light.inset(0,0,.467,.537,.587,0,tau,IVORY,36)
    altar.lathe(0,0,[(.47,.451),(.415,.548),(.286,.631),(.369,.766)],SLATE,10)
    trim.lathe(0,0,[(.363,.719),(.43,.807),(.372,.836)],GOLD,10)
    for i in range(8):
        a = i*tau/8
        trim.inset(0,0,.466,.628,.79,a-.048,a+.048,HONEY,2)
        light.inset(0,0,.468,.73,.831,a+.326,a+.459,IVORY,2)

    # Stone arches bend like the ribs of a reliquary. The front opens onto the road.
    for sign in (-1,1):
        path_out = [(sign*.925,.264,.29),(sign*.983,.344,1.02),(sign*.893,.384,1.82),
                    (sign*.596,.493,2.31),(sign*.092,.625,2.847)]
        altar.sweep(path_out,[.25,.226,.174,.118,.008],IVORY,7)
        trim.sweep([(x*.82,y-.14,z) for x,y,z in path_out],[.079,.064,.05,.067,.009],GOLD,5)
        trim.sweep([(sign*.92,.28,1.06),(sign*1.19,.29,1.49),(sign*1.295,.42,1.983)],
                   [.093,.11,.009],GOLD,5)
        altar.sweep([(sign*.65,-.422,.375),(sign*.78,-.56,.818),(sign*.7,-.495,1.206)],
                    [.157,.085,.003],IVORY,6)
        trim.lathe(sign*.756,-.54,[(.128,.694),(.14,.74),(.102,.788)],GOLD,6)
    trim.sweep([(.867*cos(i*tau/48),.476+.26*sin(i*tau/48),1.7+.94*sin(i*tau/48))
                for i in range(48)],.041,GOLD,6,True)
    light.blade((0,.47,2.43),(-.14,.46,2.76),(0,.65,3.12),(.14,.46,2.76),
                (0,.386,2.74),"#befff4",(0,.33,0))
    heart.lathe(0,0,[(.012,.871),(.327,1.48),(.45,1.95),(.325,2.07),(.009,2.574)],"#9ff6ff",6,.17)
    for k in range(3):
        a = k*tau/3
        x,y = .53*cos(a),.53*sin(a)
        z = 1.53+.16*sin(a+.14)
        heart.lathe(x,y,[(.005,z-.29),(.105,z+.012),(.082,z+.077),(.004,z+.29)],"#c7fff9",5)
    for batch in (altar,trim,light): batch.object()
    loop(pivot(heart.object(),(0,0,1.68)),4,turn=(0,0,1),lift=.119)
    export_glb(path)
