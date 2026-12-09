# -*- coding: utf-8 -*-
"""
Vue de la caméra d'un globe, en (x, y) comme toutes les coordonnées de
pysrv_ext_geo. Module sans dépendance au navigateur.
"""
from collections import namedtuple

__all__ = ['View']


class View(namedtuple('View', 'x y altitude heading pitch')):
    """
    Position et orientation de la caméra :

    - x, y : longitude, latitude du point sous la caméra (degrés) ;
    - altitude : hauteur au-dessus de l'ellipsoïde (mètres) ;
    - heading : cap (degrés dans [0, 360[, 0 = nord, sens horaire) ;
    - pitch : inclinaison (degrés, -90 = verticale vers le sol).

    >>> v = View(2.35, 48.85, 2_000_000)
    >>> v.heading, v.pitch
    (0.0, -90.0)
    >>> str(v)
    'x=2.35000, y=48.85000, altitude=2000000 m, cap=0°, inclinaison=-90°'
    >>> View(0, 0, 1000, heading=360).heading, View(0, 0, 1000, heading=-90).heading
    (0.0, 270.0)
    >>> str(View(0, 0, 1000, heading=359.8)).split(', ')[3]         # cap arrondi : jamais « 360° »
    'cap=0°'
    """
    __slots__ = ()

    def __new__(cls, x, y, altitude, heading=0.0, pitch=-90.0):
        return super().__new__(cls, float(x), float(y), float(altitude), float(heading) % 360, float(pitch))

    def __str__(self):
        return (f"x={self.x:.5f}, y={self.y:.5f}, altitude={self.altitude:.0f} m, "
                f"cap={round(self.heading) % 360}°, inclinaison={self.pitch:.0f}°")
