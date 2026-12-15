# -*- coding: utf-8 -*-
"""
Adaptateur des couches de pysrv_ext_geo (layers.py, layer_manager.py) pour
CesiumGlobe : tuiles (UrlTemplateImageryProvider), objets (GeoJsonDataSource),
relief (CesiumTerrainProvider). Rien ne sort de la machine, sauf une couche
en ligne demandée explicitement (OSMOnline).
"""
import math

from browser import window

__all__ = ['CesiumLayers']

TWO_PI = 6.283185307179586


class CesiumLayers:
    def __init__(self, globe):
        self.globe = globe
        self._sources = {}           # layer.id -> GeoJsonDataSource affichée
        self._tokens = {}            # layer.id -> numéro du dernier affichage demandé

    @property
    def viewer(self):
        return self.globe.viewer

    def _render(self):
        if self.viewer is not None:
            self.viewer.scene.requestRender()

    # --- Vue ---

    def view_zoom(self):
        """
        Niveau d'affichage équivalent (convention des cartes : 256 pixels pour le tour de la
        Terre au niveau 0), estimé à partir de l'altitude de la caméra et de la taille d'un
        pixel au centre de l'écran (vue verticale) ; None avant le globe.
        """
        if self.viewer is None:
            return None
        camera = self.viewer.camera
        carto = camera.positionCartographic
        height = max(1.0, carto.height)
        pixels = self.viewer.scene.canvas.clientHeight or 1
        fovy = getattr(camera.frustum, 'fovy', None) or math.radians(60)
        meters_px = 2 * height * math.tan(fovy / 2) / pixels
        circumference = 40075016.686 * max(0.01, math.cos(carto.latitude))
        return math.log2(circumference / (256 * meters_px))

    def view_bbox(self):
        """Emprise visible (x, y) ; None si le globe est vu de trop loin (pas de rectangle)."""
        Cesium = window.Cesium
        viewer = self.viewer
        if viewer is None:
            return None
        rect = viewer.camera.computeViewRectangle(viewer.scene.globe.ellipsoid)
        if not Cesium.defined(rect):
            return None
        deg = Cesium.Math.toDegrees
        west, south, east, north = deg(rect.west), deg(rect.south), deg(rect.east), deg(rect.north)
        if rect.width >= TWO_PI - 1e-9:
            west, east = -180.0, 180.0
        return (west, south, east, north)

    # --- Images ---

    def add_imagery(self, layer):
        Cesium = window.Cesium
        if getattr(layer, 'vector', False):
            # Tuiles vectorielles : dessinées par le moteur commun (pysrv_ext_geo static/vt/vtrender.js)
            provider = window.PysrvVT.cesiumProvider(Cesium, {
                'tiles': layer.url, 'style': layer.style, 'tileSize': layer.tile_size,
                'zoomOffset': layer.zoom_offset, 'minZoom': layer.min_zoom, 'maxZoom': layer.max_zoom,
                'attribution': layer.attribution or '', 'detail': getattr(layer, 'detail', 2)})
            handle = Cesium.ImageryLayer.new(provider)
            self.viewer.imageryLayers.add(handle)
            self.set_imagery(handle, layer)
            return handle
        if getattr(layer, 'builtin', None) == 'natural_earth':
            # Fond livré avec Cesium (TMS) : toujours sous les autres images
            provider = Cesium.TileMapServiceImageryProvider.fromUrl(
                Cesium.buildModuleUrl('Assets/Textures/NaturalEarthII'), {'credit': layer.attribution})
            handle = Cesium.ImageryLayer.fromProviderAsync(provider)
            self.viewer.imageryLayers.add(handle, 0)
            self.set_imagery(handle, layer)
            return handle
        scheme = (Cesium.WebMercatorTilingScheme.new() if layer.scheme == 'GoogleMapsCompatible'
                  else Cesium.GeographicTilingScheme.new())
        options = {'url': layer.url, 'tilingScheme': scheme, 'maximumLevel': layer.max_zoom,
                   'tileWidth': layer.tile_size, 'tileHeight': layer.tile_size}
        if layer.bounds:
            options['rectangle'] = Cesium.Rectangle.fromDegrees(*layer.bounds)
        if layer.attribution:
            options['credit'] = layer.attribution
        handle = self.viewer.imageryLayers.addImageryProvider(Cesium.UrlTemplateImageryProvider.new(options))
        self.set_imagery(handle, layer)
        return handle

    def set_imagery(self, handle, layer):
        handle.show = layer.visible
        handle.alpha = layer.opacity
        self._render()

    def visible_tiles(self, handle):
        """Tuiles vectorielles affichées (statistiques de l'atelier)."""
        return window.PysrvVT.visibleTiles(handle, self.viewer)

    def remove_imagery(self, handle):
        provider = getattr(handle, 'imageryProvider', None)
        source = getattr(provider, 'pysrvSource', None) if provider else None
        if source is not None:
            source.dispose()                   # tuiles vectorielles : cache des workers libéré
        if self.viewer is not None:
            self.viewer.imageryLayers.remove(handle, True)
            self._render()

    # --- Objets ---

    def show_features(self, layer, data):
        Cesium = window.Cesium
        color = Cesium.Color.fromCssColorString
        token = self._tokens.get(layer.id, 0) + 1
        self._tokens[layer.id] = token
        options = {'stroke': color(layer.stroke), 'fill': color(layer.fill).withAlpha(layer.opacity),
                   'strokeWidth': layer.width, 'clampToGround': False}
        if layer.attribution:
            options['credit'] = layer.attribution

        def loaded(source):
            if self._tokens.get(layer.id) != token or self.viewer is None:
                return                                   # remplacé entre-temps
            point_color, outline = color(layer.fill), color(layer.stroke)
            for entity in source.entities.values:       # points : ronds plutôt qu'épingles
                if entity.billboard:
                    entity.billboard = None
                    entity.point = {'pixelSize': layer.point_size, 'color': point_color,
                                    'outlineColor': outline, 'outlineWidth': 1}
            self._remove(layer)
            self.viewer.dataSources.add(source)
            self._sources[layer.id] = source
            self._render()

        Cesium.GeoJsonDataSource.load(data, options).then(loaded)

    def _remove(self, layer):
        source = self._sources.pop(layer.id, None)
        if source is not None and self.viewer is not None:
            self.viewer.dataSources.remove(source, True)

    def clear_features(self, layer):
        self._tokens[layer.id] = self._tokens.get(layer.id, 0) + 1
        self._remove(layer)
        self._render()

    # --- Relief ---

    def set_terrain(self, layer):
        Cesium = window.Cesium
        if layer is None:
            self.viewer.terrainProvider = Cesium.EllipsoidTerrainProvider.new()
            self._render()
            return

        def loaded(provider):
            self.viewer.terrainProvider = provider
            self._render()
        Cesium.CesiumTerrainProvider.fromUrl(layer.url).then(loaded)
