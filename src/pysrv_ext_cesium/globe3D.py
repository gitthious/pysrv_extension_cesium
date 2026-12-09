# -*- coding: utf-8 -*-
"""
CesiumGlobe : globe 3D CesiumJS, hors ligne par défaut.

    globe = CesiumGlobe(center=(2.35, 48.85), altitude=8_000_000)
    globe.view_state.subscribe(lambda view: ...)      # View(x, y, altitude, heading, pitch)
    globe.fly_to((4.84, 45.76), altitude=50_000)
    globe.shape = BoundingBox(2.2, 48.5, 2.6, 49.0)   # affichée, vue recadrée dessus

Coordonnées en (x, y) = (longitude, latitude), comme Cesium lui-même
(Cartesian3.fromDegrees(x, y, z)) : aucune inversion n'est nécessaire.

Hors ligne : Cesium ion, Bing et le géocodeur sont désactivés ; le fond est
l'imagerie Natural Earth II livrée avec Cesium (basse résolution), le globe
est un ellipsoïde lisse. Rien ne sort de la machine.

Comme LeafletMap, le globe se construit dès qu'il est visible (inutile
d'appeler build()) et respecte le contrat commun des cartes
(pysrv_ext_geo.protocol). Le dessin à la souris arrive en phase 2 ; en
attendant, une forme donnée par programme ou par un champ lié (bind_shape)
est affichée.

Rendu à la demande (requestRenderMode) : Cesium ne redessine que quand
quelque chose change, au lieu de 60 images/s en permanence.
"""
from browser import window, timer, aio, html

from pysrv_ext_geo.shapes import BoundingBox, Polygon
from pysrvgui.base.widget import Widget
from pysrvgui.base.notify import notify
from pysrvgui.commons.loader import PluginLoader
from pysrvgui.interactive.state import ReactiveState
from pysrvgui.theme.manager import ThemeManager

from .assets import BASE_URL, CSS_URLS, JS_URLS
from .view import View

__all__ = ['CesiumGlobe']

SCENE_MODES = {'3d': 'SCENE3D', '2d': 'SCENE2D', 'columbus': 'COLUMBUS_VIEW'}
SHAPE_COLOR = '#3388ff'           # même bleu que les formes de Leaflet
RESIZE_DEBOUNCE_MS = 100
FIT_MARGIN = 0.15                 # marge autour d'une forme cadrée (fraction de sa taille)
NATURAL_EARTH_CREDIT = 'Natural Earth II'


class CesiumGlobe(Widget, html.DIV):
    """
    Globe CesiumJS.

    - center (x, y), altitude (m), heading, pitch (degrés) : vue initiale ;
    - scene_mode : '3d', '2d' ou 'columbus' ;
    - home_button, scene_mode_picker, fullscreen_button, navigation_help : contrôles ;
    - ion_token : jeton Cesium ion (None : ion désactivé, logo masqué).

    États réactifs : `view_state` (View), `shape_state` (BoundingBox, Polygon
    ou None), `tool_state` ('rectangle' ou 'polygon').

    Le Viewer Cesium est accessible par `viewer` (et, pour les tests ou le
    débogage, par la propriété JavaScript `cesiumViewer` de l'élément).
    """
    default_class = 'cesium-globe'
    _count = 0
    # Contrat commun des cartes (pysrv_ext_geo.protocol) : membres créés par le constructeur
    instance_members = ('shape_state', 'tool_state')

    def __init__(self, center=(0.0, 30.0), altitude=20_000_000, heading=0.0, pitch=-90.0,
                 scene_mode='3d', home_button=True, scene_mode_picker=True,
                 fullscreen_button=True, navigation_help=False, ion_token=None, **kwargs):
        if scene_mode not in SCENE_MODES:
            raise ValueError(f"scene_mode : {', '.join(SCENE_MODES)} (reçu {scene_mode!r})")
        CesiumGlobe._count += 1
        self.map_id = f"cesium-globe-{CesiumGlobe._count}"
        super().__init__(id=self.map_id, **kwargs)
        if ion_token is None:
            self.add_class('cesium-globe--no-ion')

        self.scene_mode = scene_mode
        self.home_button = home_button
        self.scene_mode_picker = scene_mode_picker
        self.fullscreen_button = fullscreen_button
        self.navigation_help = navigation_help
        self.ion_token = ion_token

        self.viewer = None
        self._building = False
        self._resize_timer = None
        self._shape_entity = None
        self._displayed = None           # forme affichée (ou à afficher à la construction)
        self._pending_fly = None

        x, y = center
        self.view_state = ReactiveState(View(x, y, altitude, heading, pitch))
        self.tool_state = ReactiveState('rectangle')
        self.shape_state = ReactiveState(None)      # BoundingBox, Polygon ou None

    def _post_init(self):
        super()._post_init()
        # Construit le globe dès qu'il a une taille (inséré et visible),
        # puis ajuste son rendu à chaque redimensionnement.
        self._resize_observer = window.ResizeObserver.new(self._on_resize)
        self._resize_observer.observe(self)

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    def build(self):
        """Construit le globe (une seule fois ; appelé automatiquement)."""
        if self.viewer is not None or self._building:
            return
        self._building = True
        aio.run(self._async_build())

    async def _async_build(self):
        # Avant Cesium.js : l'URL d'où il charge ses workers, assets et wasm
        window.CESIUM_BASE_URL = BASE_URL
        try:
            await PluginLoader.load_dependencies(JS_URLS, CSS_URLS)
        except Exception as e:
            self._building = False
            notify('error', f"Globe : impossible de charger Cesium ({e}). "
                            "Est-il installé (tools/fetch_cesium.py) ?")
            return

        Cesium = window.Cesium
        Cesium.Ion.defaultAccessToken = self.ion_token or ''
        natural_earth = Cesium.TileMapServiceImageryProvider.fromUrl(
            Cesium.buildModuleUrl('Assets/Textures/NaturalEarthII'),
            {'credit': NATURAL_EARTH_CREDIT})
        self.viewer = Cesium.Viewer.new(self.map_id, {
            'baseLayer': Cesium.ImageryLayer.fromProviderAsync(natural_earth),
            'terrainProvider': Cesium.EllipsoidTerrainProvider.new(),
            'sceneMode': getattr(Cesium.SceneMode, SCENE_MODES[self.scene_mode]),
            # Rien qui parte sur le réseau : ni ion, ni Bing, ni géocodeur
            'baseLayerPicker': False,
            'geocoder': False,
            'homeButton': self.home_button,
            'sceneModePicker': self.scene_mode_picker,
            'fullscreenButton': self.fullscreen_button,
            'navigationHelpButton': self.navigation_help,
            'projectionPicker': False,
            'vrButton': False,
            'timeline': False,
            'animation': False,
            'infoBox': False,
            'selectionIndicator': False,
            # Rendu à la demande
            'requestRenderMode': True,
            'maximumRenderTimeChange': window.Infinity,
        })
        window.document.getElementById(self.map_id).cesiumViewer = self.viewer

        self.viewer.camera.moveEnd.addEventListener(self._on_move_end)
        self._building = False

        fly = self._pending_fly
        self._pending_fly = None
        self._set_camera(self.view_state.value)
        if fly is not None:
            self.fly_to(*fly[0], **fly[1])
        if self._displayed is not None:
            self.update_shape(self._displayed, force_update=True)
        self._on_move_end()

    def _on_resize(self, entries, observer):
        rect = entries[0].contentRect
        if rect.width <= 0 or rect.height <= 0:      # caché (onglet inactif...)
            return
        if self.viewer is None:
            self.build()
            return
        if self._resize_timer:
            timer.clear_timeout(self._resize_timer)
        self._resize_timer = timer.set_timeout(self.refresh, RESIZE_DEBOUNCE_MS)

    def refresh(self, delay=0):
        """Recalcule la taille du globe (après un changement de mise en page) et le redessine."""
        if self.viewer is None or self.viewer.isDestroyed():
            return
        if delay > 0:
            timer.set_timeout(self.refresh, delay)
            return
        self.viewer.resize()
        self.viewer.scene.requestRender()

    def destroy(self):
        """
        Libère le globe et son contexte WebGL (le navigateur en limite le
        nombre, ~16) : à appeler quand le globe est retiré de la page.
        """
        if getattr(self, '_resize_observer', None) is not None:
            self._resize_observer.disconnect()
            self._resize_observer = None
        if self.viewer is not None and not self.viewer.isDestroyed():
            self.viewer.destroy()
        self.viewer = None
        self._shape_entity = None
        self._building = False

    # ------------------------------------------------------------------
    # Caméra
    # ------------------------------------------------------------------

    def _orientation(self, view):
        Math = window.Cesium.Math
        return {'heading': Math.toRadians(view.heading), 'pitch': Math.toRadians(view.pitch), 'roll': 0}

    def _set_camera(self, view):
        Cesium = window.Cesium
        self.viewer.camera.setView({
            'destination': Cesium.Cartesian3.fromDegrees(view.x, view.y, view.altitude),
            'orientation': self._orientation(view),
        })
        self.viewer.scene.requestRender()

    def _on_move_end(self, *args):
        """Fin d'un mouvement de caméra (souris, fly_to...) -> view_state."""
        if self.viewer is None:
            return
        Math = window.Cesium.Math
        camera = self.viewer.camera
        position = camera.positionCartographic
        self.view_state.value = View(Math.toDegrees(position.longitude), Math.toDegrees(position.latitude),
                                     position.height, Math.toDegrees(camera.heading),
                                     Math.toDegrees(camera.pitch))

    def fly_to(self, center, altitude=None, heading=None, pitch=None, duration=1.5):
        """
        Déplace la caméra au-dessus de center (x, y), en gardant par défaut
        l'altitude, le cap et l'inclinaison courants ; duration en secondes
        (0 : immédiat).
        """
        if self.viewer is None:
            self._pending_fly = ((center,), {'altitude': altitude, 'heading': heading,
                                             'pitch': pitch, 'duration': 0})
            return
        current = self.view_state.value
        view = View(center[0], center[1],
                    current.altitude if altitude is None else altitude,
                    current.heading if heading is None else heading,
                    current.pitch if pitch is None else pitch)
        if duration <= 0:
            self._set_camera(view)
            self._on_move_end()
            return
        Cesium = window.Cesium
        self.viewer.camera.flyTo({
            'destination': Cesium.Cartesian3.fromDegrees(view.x, view.y, view.altitude),
            'orientation': self._orientation(view),
            'duration': duration,
        })

    def fit(self, shape, duration=1.0, margin=FIT_MARGIN):
        """
        Cadre la vue (verticale) sur une BoundingBox ou un Polygon, avec une
        marge (fraction de la taille de la forme) pour qu'elle reste visible
        en entier.
        """
        bbox = shape.BoundingBox if isinstance(shape, Polygon) else shape
        if self.viewer is None or bbox is None:
            return
        dx, dy = bbox.width * margin, bbox.height * margin
        west, east = bbox.xmin - dx, bbox.xmax + dx
        if bbox.width + 2 * dx >= 360:
            west, east = -180, 180
        else:                                # Cesium accepte west > east (antiméridien)
            west, east = (west + 180) % 360 - 180, (east + 180) % 360 - 180
        south, north = max(bbox.ymin - dy, -90), min(bbox.ymax + dy, 90)
        Cesium = window.Cesium
        self.viewer.camera.flyTo({
            'destination': Cesium.Rectangle.fromDegrees(west, south, east, north),
            'duration': duration,
        })

    # ------------------------------------------------------------------
    # Formes (affichage ; le dessin à la souris arrive en phase 2)
    # ------------------------------------------------------------------

    def update_shape(self, shape, force_update=False):
        """
        Affiche *shape* (BoundingBox ou Polygon) sur le globe et cadre la vue
        dessus ; None l'efface. Sans effet si c'est déjà la forme affichée,
        sauf force_update. Comme pour LeafletMap, shape_state n'est pas
        modifié : il ne suit que les formes venues du globe (et `shape = …`).
        """
        if not isinstance(shape, (BoundingBox, Polygon)):
            shape = None
        if not force_update and self._is_drawn(shape):
            return
        self._displayed = shape
        if self.viewer is None:          # globe pas encore construit :
            return                       # la forme sera affichée à la construction
        Cesium = window.Cesium
        if self._shape_entity is not None:
            self.viewer.entities.remove(self._shape_entity)
            self._shape_entity = None
        if shape is not None:
            color = Cesium.Color.fromCssColorString(SHAPE_COLOR)
            style = {'material': color.withAlpha(0.2), 'outline': True, 'outlineColor': color,
                     'outlineWidth': 2, 'height': 0}
            if isinstance(shape, BoundingBox):
                style['coordinates'] = Cesium.Rectangle.fromDegrees(shape.xmin, shape.ymin,
                                                                     shape.xmax, shape.ymax)
                entity = {'rectangle': style}
            else:
                flat = [v for point in shape for v in point]
                style['hierarchy'] = Cesium.Cartesian3.fromDegreesArray(flat)
                entity = {'polygon': style}
            self._shape_entity = self.viewer.entities.add(entity)
            self.fit(shape)
        self.viewer.scene.requestRender()

    def _is_drawn(self, shape):
        """Vrai si *shape* est déjà la forme affichée (écho d'un champ lié)."""
        current = self._displayed
        if shape is None or current is None:
            return shape is None and current is None
        return type(current) is type(shape) and str(current) == str(shape)

    # ------------------------------------------------------------------
    # API (contrat commun des cartes)
    # ------------------------------------------------------------------

    @property
    def shape(self):
        return self.shape_state.value

    @shape.setter
    def shape(self, shape):
        """Change la forme et l'affiche."""
        self.shape_state.value = shape
        self.update_shape(shape)

    @property
    def tool(self):
        return self.tool_state.value

    @tool.setter
    def tool(self, tool):
        self.tool_state.value = tool

    def subscribe_tool(self, callback):
        return self.tool_state.subscribe(callback)

    def subscribe_shape(self, callback):
        return self.shape_state.subscribe(callback)

    def subscribe_view(self, callback):
        return self.view_state.subscribe(callback)


# Cesium a besoin d'une taille explicite : le globe occupe l'espace disponible.
ThemeManager.define_widget('.cesium-globe', {
    'flex': '1',
    'position': 'relative',
    'width': '100%',
    'height': '100%',
    'min-width': '400px',
    'min-height': '400px',
})
# Sans Cesium ion, son logo n'a pas lieu d'être (les crédits des données restent).
# !important : la feuille de Cesium, hors couche CSS, l'emporterait sinon.
ThemeManager.define_widget('.cesium-globe--no-ion .cesium-credit-logoContainer', {
    'display': 'none !important',
})
