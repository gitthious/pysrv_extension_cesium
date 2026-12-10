# -*- coding: utf-8 -*-
"""
Fond livré avec Cesium : Natural Earth II (basse résolution, niveaux 0 à 2,
grille géographique), servi avec les assets de Cesium, donc hors ligne.

C'est une couche comme les autres (pysrv_ext_geo.layers) : elle figure dans
LayerPanel(globe) avec son interrupteur et son opacité. Globe seulement
(grille WGS84 : Leaflet ne la lit pas).

>>> base = NaturalEarth()
>>> base.kind, base.scheme, base.builtin, base.online
('imagery', 'InspireCRS84Quad', 'natural_earth', False)
>>> base.url
'/ext/cesium/1.148.1/Assets/Textures/NaturalEarthII'
"""
from pysrv_ext_geo.layers import ImageryLayer

from .assets import BASE_URL

__all__ = ['NaturalEarth', 'NATURAL_EARTH_CREDIT']

NATURAL_EARTH_CREDIT = 'Natural Earth II'


class NaturalEarth(ImageryLayer):
    """Fond Natural Earth II de Cesium (défaut de CesiumGlobe)."""
    builtin = 'natural_earth'        # construit par l'adaptateur Cesium (TileMapServiceImageryProvider)

    def __init__(self, title="Fond Natural Earth II", **kwargs):
        kwargs.setdefault('attribution', NATURAL_EARTH_CREDIT)
        super().__init__(BASE_URL + 'Assets/Textures/NaturalEarthII', title=title, min_zoom=0, max_zoom=2,
                         scheme='InspireCRS84Quad', **kwargs)
