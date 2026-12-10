# -*- coding: utf-8 -*-
"""
pysrv_ext_cesium : globe 3D CesiumJS pour pysrvgui.

    from pysrv_ext_cesium import CesiumGlobe, View

Coordonnées toujours en (x, y) = (longitude, latitude), comme dans pysrv_ext_geo.
"""
from pysrvcommons import is_brython_environment

from .view import View

if is_brython_environment():
    from pysrvgui.base.lazy import lazy_exports

    # Le widget n'est chargé qu'au premier usage (une requête par module sous Brython).
    __getattr__, __dir__, __all__ = lazy_exports(__name__, {
        'CesiumGlobe': '.globe3D',
        'NaturalEarth': '.base_layers',
    })
    __all__ = __all__ + ['View']
else:
    from .base_layers import NaturalEarth
