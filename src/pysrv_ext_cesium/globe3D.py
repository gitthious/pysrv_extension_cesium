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
(pysrv_ext_geo.protocol) : une barre d'outils permet de dessiner une emprise
rectangulaire ou polygonale, de l'éditer et de l'effacer (drawing.py) ; une
forme donnée par programme ou par un champ lié (bind_shape) est affichée et
la vue cadrée dessus.

Rendu à la demande (requestRenderMode) : Cesium ne redessine que quand
quelque chose change, au lieu de 60 images/s en permanence.
"""
from browser import window, timer, aio, html

from pysrv_ext_geo.shapes import BoundingBox, Polygon
from pysrv_ext_geo.layer_manager import LayerManager
from pysrvgui.base.widget import Widget
from pysrvgui.base.notify import notify
from pysrvgui.commons.loader import PluginLoader
from pysrvgui.interactive.state import ReactiveState
from pysrvgui.theme.manager import ThemeManager

from .assets import BASE_URL, CSS_URLS, JS_URLS
from .base_layers import NaturalEarth
from .drawing import GlobeDrawing
from .layers_adapter import CesiumLayers
from .view import View

__all__ = ['CesiumGlobe']

SCENE_MODES = {'3d': 'SCENE3D', '2d': 'SCENE2D', 'columbus': 'COLUMBUS_VIEW'}
RESIZE_DEBOUNCE_MS = 100
FIT_MARGIN = 0.15                 # marge autour d'une forme cadrée (fraction de sa taille)


class CesiumGlobe(Widget, html.DIV):
    """
    Globe CesiumJS.

    - center (x, y), altitude (m), heading, pitch (degrés) : vue initiale ;
    - scene_mode : '3d', '2d' ou 'columbus' ;
    - home_button, scene_mode_picker, fullscreen_button, navigation_help : contrôles ;
    - square_bounding_box : outil rectangle -> BoundingBox ;
    - polygone_bounding_box : outil polygone -> Polygon ;
    - layers : couches de pysrv_ext_geo.layers (tuiles, objets, relief) ;
      `globe.layers` (LayerManager) les gère, LayerPanel(globe) les règle ;
    - base : fond, en première couche (réglable dans LayerPanel comme les
      autres) ; True : NaturalEarth() livré avec Cesium ; None : aucun fond
      (globe bleu uni) ; ou une couche d'images ; `globe.base` ;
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
                 fullscreen_button=True, navigation_help=False,
                 square_bounding_box=True, polygone_bounding_box=False, layers=None, base=True, ion_token=None,
                 **kwargs):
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
        self.tools = tuple(t for t, on in (('rectangle', square_bounding_box),
                                           ('polygon', polygone_bounding_box)) if on)

        self.viewer = None
        self.drawing = None
        self._toolbar = None
        self._building = False
        self._resize_timer = None
        self._displayed = None           # forme affichée (ou à afficher à la construction)
        self._pending_fly = None

        x, y = center
        self.view_state = ReactiveState(View(x, y, altitude, heading, pitch))
        self.tool_state = ReactiveState(self.tools[0] if self.tools else 'rectangle')
        self.shape_state = ReactiveState(None)      # BoundingBox, Polygon ou None

        # Couches de données : mises en place quand le globe est construit
        self.layers = LayerManager(CesiumLayers(self), started=False)
        self.base = NaturalEarth() if base is True else (base or None)
        if self.base is not None:
            self.layers.add(self.base)
        for layer in layers or ():
            self.layers.add(layer)

        # Pendant un tracé ou une édition à la souris, les mises à jour venues
        # de l'extérieur (champ de saisie...) sont ignorées : ce sont des échos
        # du globe lui-même (comme pour LeafletMap).
        self._is_map_interacting = False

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
        self.viewer = Cesium.Viewer.new(self.map_id, {
            'baseLayer': False,                  # fond : self.base, géré avec les autres couches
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
        self.drawing = GlobeDrawing(self.viewer, on_change=self._on_drawn, on_state=self._on_drawing_state,
                                    tools=self.tools)
        if self.tools:
            self._build_toolbar()
        self._building = False

        fly = self._pending_fly
        self._pending_fly = None
        self._set_camera(self.view_state.value)
        if fly is not None:
            self.fly_to(*fly[0], **fly[1])
        if self._displayed is not None:
            self.update_shape(self._displayed, force_update=True)
        self._on_move_end()
        self.layers.start()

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
        if self.drawing is not None:
            self.drawing.destroy()
            self.drawing = None
        if self._toolbar is not None:
            self._toolbar.remove()
            self._toolbar = None
        if self.viewer is not None and not self.viewer.isDestroyed():
            self.viewer.destroy()
        self.viewer = None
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
        self.layers.view_changed()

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
    # Formes et dessin
    # ------------------------------------------------------------------

    def update_shape(self, shape, force_update=False):
        """
        Affiche *shape* (BoundingBox ou Polygon) sur le globe et cadre la vue
        dessus ; None l'efface. Sans effet pendant un tracé ou une édition à la
        souris, ou si c'est déjà la forme affichée, sauf force_update. Comme
        pour LeafletMap, shape_state n'est pas modifié : il ne suit que les
        formes venues du globe (et `shape = …`).
        """
        if not isinstance(shape, (BoundingBox, Polygon)):
            shape = None
        if not force_update and (self._is_map_interacting or self._is_drawn(shape)):
            return
        self._displayed = shape
        if self.drawing is None:         # globe pas encore construit :
            return                       # la forme sera affichée à la construction
        self.drawing.set_shape(shape)
        if shape is not None:
            self.fit(shape)

    def _on_drawn(self, shape):
        """Forme tracée ou modifiée à la souris -> shape_state (sans recadrer la vue)."""
        self._displayed = shape
        self.shape_state.value = shape

    def _on_drawing_state(self):
        drawing = self.drawing
        if drawing is None:
            return
        self._is_map_interacting = drawing.interacting
        if drawing.mode is not None and drawing.mode != self.tool_state.value:
            self.tool_state.value = drawing.mode
        if self._toolbar is not None:
            for button in self._toolbar.select('button'):
                tool = button.attrs['data-tool']
                active = drawing.editing if tool == 'edit' else drawing.mode == tool
                if active:
                    button.classList.add('active')
                else:
                    button.classList.remove('active')

    def _build_toolbar(self):
        """Barre d'outils de dessin, superposée au globe en haut à gauche."""
        buttons = []
        for tool, icon, title in (('rectangle', '▭', "Dessiner une emprise rectangulaire (glisser)"),
                                  ('polygon', '⬠', "Dessiner un polygone (clic par sommet ; "
                                                   "double-clic pour finir, Échap pour annuler)"),
                                  ('edit', '✎', "Modifier la forme (poignées, ou glisser l'intérieur)"),
                                  ('delete', '✕', "Effacer la forme")):
            if tool in ('rectangle', 'polygon') and tool not in self.tools:
                continue
            button = html.BUTTON(icon, title=title, type='button', Class=f'globe-tool globe-draw-{tool}')
            button.attrs['data-tool'] = tool
            button.bind('click', lambda evt, tool=tool: self._on_tool_button(tool))
            buttons.append(button)
        self._toolbar = html.DIV(buttons, Class='globe-toolbar')
        self <= self._toolbar

    def _on_tool_button(self, tool):
        if self.drawing is None:
            return
        if tool == 'edit':
            self.drawing.toggle_edit()
        elif tool == 'delete':
            self.drawing.delete()
        else:
            self.drawing.start(tool)

    def _is_drawn(self, shape):
        """Vrai si *shape* est déjà la forme affichée (écho d'un champ lié ou du globe)."""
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

    def add_layer(self, layer):
        """Ajoute une couche (pysrv_ext_geo.layers)."""
        return self.layers.add(layer)

    def remove_layer(self, layer):
        self.layers.remove(layer)


# Cesium a besoin d'une taille explicite : le globe occupe l'espace disponible.
ThemeManager.define_widget('.cesium-globe', {
    'flex': '1',
    'position': 'relative',
    'width': '100%',
    'height': '100%',
    'min-width': '400px',
    'min-height': '400px',
})
# Barre d'outils de dessin, au thème de l'appli
ThemeManager.define_widget('.cesium-globe .globe-toolbar', {
    'position': 'absolute',
    'top': '6px',
    'left': '6px',
    'z-index': '2',
    'display': 'flex',
    'flex-direction': 'column',
    'gap': '4px',
})
ThemeManager.define_widget('.cesium-globe .globe-tool', {
    'width': '32px',
    'height': '32px',
    'font-size': '18px',
    'line-height': '1',
    'cursor': 'pointer',
    'border-radius': 'var(--radius-md, 4px)',
    'border': '1px solid var(--border-color, #888)',
    'background': 'var(--bg-panel, #fff)',
    'color': 'var(--color-text, #222)',
    'box-shadow': 'var(--shadow-sm, none)',
})
ThemeManager.define_widget('.cesium-globe .globe-tool.active', {
    'background': 'var(--color-primary, #3388ff)',
    'color': '#fff',
})
# Sans Cesium ion, son logo n'a pas lieu d'être (les crédits des données restent).
# !important : la feuille de Cesium, hors couche CSS, l'emporterait sinon.
ThemeManager.define_widget('.cesium-globe--no-ion .cesium-credit-logoContainer', {
    'display': 'none !important',
})
