"""Robust bias regression for midday NDFD. Feature order also used in the browser."""
from datetime import date
from math import sin,cos,pi
def features(local,hour,lead,temp):
    # Fixed leap-calendar phase keeps month/day consistent across years.
    day=(date(2000,local//100%100,local%100)-date(2000,1,1)).days
    a=2*pi*day/366
    b=2*pi*hour/24
    year=[1,sin(a),cos(a),sin(2*a),cos(2*a)]
    clock=[1,sin(b),cos(b),sin(2*b),cos(2*b),sin(3*b),cos(3*b)]
    z=(temp-50)/30
    l=(lead-24)/24
    return [x*y for x in year for y in clock]+[z*x for x in year]+[z*x for x in clock[1:5]]+[l*x for x in clock[:5]]+[l*z,z*z]
def adjust(weights,local,hour,lead,temp):
    raw=sum(x*y for x,y in zip(features(local,hour,lead,temp),weights))
    return max(-6,min(6,raw))
