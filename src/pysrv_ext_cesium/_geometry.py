# -*- coding: utf-8 -*-
"""
Calculs du dessin d'emprise, sans navigateur (testés côté serveur) : coins
d'un rectangle tracé à la souris, écarts de longitude, contour d'une emprise.
Coordonnées en (x, y) = (longitude, latitude).
"""
import math

from pysrv_ext_geo.shapes import BoundingBox, normalize_lon

__all__ = ['bbox_from_corners', 'delta_lon', 'rectangle_ring']

MAX_EDGE_STEP = 45
"""Degrés : les bords nord et sud d'une emprise sont découpés en pas plus courts."""


def bbox_from_corners(a, b):
    """
    BoundingBox de deux coins opposés (x, y), ou None si elle est dégénérée.
    Une largeur de plus de 180° se lit comme une emprise qui traverse
    l'antiméridien (le plus court chemin).

    >>> bbox_from_corners((9.7, 51.9), (-6.1, 44.9))
    (-6.1, 44.9, 9.7, 51.9)
    >>> bbox_from_corners((175, -10), (-175, 5))           # à cheval sur l'antiméridien
    (175.0, -10.0, -175.0, 5.0)
    >>> bbox_from_corners((2, 48), (2, 49)) is None        # simple clic ou trait
    True
    """
    (x1, y1), (x2, y2) = a, b
    if abs(x2 - x1) > 180:
        west, east = max(x1, x2), min(x1, x2)
    else:
        west, east = min(x1, x2), max(x1, x2)
    try:
        return BoundingBox(west, min(y1, y2), east, max(y1, y2))
    except ValueError:
        return None


def delta_lon(a, b):
    """
    Écart b - a en longitude, ramené dans [-180, 180].

    >>> delta_lon(170, -170), delta_lon(-170, 170), delta_lon(2, 5)
    (20, -20, 3)
    """
    d = (b - a) % 360
    return d - 360 if d > 180 else d


def rectangle_ring(bbox):
    """
    Contour fermé d'une emprise (points (x, y)), bords nord et sud découpés
    en pas d'au plus MAX_EDGE_STEP degrés : tracés en lignes de rhumb, ils
    suivent bien les parallèles, même pour une emprise de plus de 180°.

    >>> rectangle_ring(BoundingBox(0, 0, 10, 5))
    [(0.0, 5.0), (10.0, 5.0), (10.0, 0.0), (0.0, 0.0), (0.0, 5.0)]
    >>> len(rectangle_ring(BoundingBox(-100, 0, 100, 5)))     # 200° : 5 pas en haut et en bas
    13
    """
    steps = max(1, math.ceil(bbox.width / MAX_EDGE_STEP))
    top = [(normalize_lon(bbox.xmin + bbox.width * i / steps), bbox.ymax) for i in range(steps + 1)]
    bottom = [(x, bbox.ymin) for x, _ in reversed(top)]
    return top + bottom + [top[0]]
