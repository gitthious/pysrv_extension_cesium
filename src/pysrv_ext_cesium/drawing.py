# -*- coding: utf-8 -*-
"""
Dessin d'emprise sur un globe Cesium : rectangle et polygone, édition,
suppression. Cesium n'a pas d'équivalent de Leaflet.draw ; ce module le
remplace avec un ScreenSpaceEventHandler.

    drawing = GlobeDrawing(viewer, on_change=..., on_state=...)
    drawing.start('rectangle')      # ou 'polygon' ; drawing.cancel()
    drawing.toggle_edit()           # poignées aux sommets, déplacement de la forme
    drawing.delete()
    drawing.set_shape(shape)        # forme venue de l'extérieur (champ...), sans notification

Gestes :

- rectangle : clic-glisser (la navigation est suspendue tant que l'outil est armé) ;
- polygone : un clic par sommet ; double-clic, ou clic sur le premier sommet,
  pour fermer ; Échap annule, Retour arrière retire le dernier sommet ;
- édition : glisser une poignée (sommet, ou milieu d'un côté du polygone pour
  ajouter un sommet), ou glisser l'intérieur de la forme pour la déplacer.

Coordonnées en (x, y) = (longitude, latitude). Les formes affichées sont
recalculées à partir de l'état Python (CallbackProperty) : une seule paire
d'entités sert pendant le tracé, l'édition et l'affichage, sans clignotement.
"""
import math

from browser import window, document

from pysrv_ext_geo.shapes import BoundingBox, Polygon, normalize_lon

from ._geometry import bbox_from_corners, delta_lon, rectangle_ring

__all__ = ['GlobeDrawing']

SHAPE_COLOR = '#3388ff'           # même bleu que les formes de Leaflet
CLOSE_DISTANCE_PX = 12            # clic à moins de 12 px du premier sommet : fermeture
HANDLE_SIZE_PX = 11


class GlobeDrawing:
    """
    Outils de dessin d'un Viewer Cesium.

    - on_change(shape) : forme modifiée à la souris (BoundingBox, Polygon ou
      None), y compris pendant le tracé d'un polygone et pendant l'édition ;
    - on_state() : outil, édition ou interaction changés (barre d'outils) ;
    - tools : outils proposés, parmi 'rectangle' et 'polygon'.

    Attributs lisibles : `mode` (None, 'rectangle' ou 'polygon' : outil armé),
    `editing`, `interacting` (tracé ou glissement en cours), `shape`.
    """

    def __init__(self, viewer, on_change=None, on_state=None, tools=('rectangle', 'polygon')):
        self.viewer = viewer
        self.Cesium = Cesium = window.Cesium
        self.on_change = on_change or (lambda shape: None)
        self.on_state = on_state or (lambda: None)
        self.tools = tuple(tools)

        self.shape = None            # forme affichée (hors tracé)
        self.mode = None             # outil armé
        self.editing = False
        self.interacting = False

        self._points = []            # sommets du polygone en cours de tracé
        self._floating = None        # position de la souris pendant le tracé du polygone
        self._corners = None         # [début, fin] du rectangle en cours de tracé
        self._drag = None            # glissement en édition
        self._handles = []           # entités des poignées : (entity, rôle, indice)

        # Géométries courantes, recalculées seulement quand l'état change
        self._js_rect = None
        self._js_hierarchy = None
        self._js_outline = None

        color = Cesium.Color.fromCssColorString(SHAPE_COLOR)
        self._color = color
        constant = False
        entities = viewer.entities
        self._fill_rect = entities.add({'rectangle': {
            'coordinates': Cesium.CallbackProperty.new(lambda *a: self._js_rect, constant),
            'material': color.withAlpha(0.2), 'height': 0}, 'show': False})
        self._fill_polygon = entities.add({'polygon': {
            'hierarchy': Cesium.CallbackProperty.new(lambda *a: self._js_hierarchy, constant),
            'material': color.withAlpha(0.2), 'height': 0}, 'show': False})
        self._outline = entities.add({'polyline': {
            'positions': Cesium.CallbackProperty.new(lambda *a: self._js_outline, constant),
            'width': 2, 'material': color, 'arcType': Cesium.ArcType.RHUMB}, 'show': False})

        events = Cesium.ScreenSpaceEventType
        self._handler = Cesium.ScreenSpaceEventHandler.new(viewer.scene.canvas)
        for name, method in (('LEFT_DOWN', self._on_down), ('LEFT_UP', self._on_up),
                             ('MOUSE_MOVE', self._on_move), ('LEFT_CLICK', self._on_click),
                             ('LEFT_DOUBLE_CLICK', self._on_double_click)):
            self._handler.setInputAction(method, getattr(events, name))
        # Double-clic : ici il ferme un polygone, il ne doit pas suivre une entité
        viewer.cesiumWidget.screenSpaceEventHandler.removeInputAction(events.LEFT_DOUBLE_CLICK)
        document.bind('keydown', self._on_key)

    # ------------------------------------------------------------------
    # API
    # ------------------------------------------------------------------

    def start(self, tool):
        """Arme l'outil 'rectangle' ou 'polygon' (le même outil, déjà armé, est désarmé)."""
        if tool not in self.tools:
            raise ValueError(f"outil indisponible : {tool!r} (outils : {self.tools})")
        was = self.mode
        self.cancel()
        if was == tool:
            return
        self.mode = tool
        if self.editing:
            self.editing = False
            self._update_handles()
        self._set_camera_inputs(tool != 'rectangle')     # le rectangle se trace en glissant
        self._set_cursor('crosshair')
        self.on_state()

    def cancel(self):
        """Abandonne le tracé en cours : la forme précédente réapparaît."""
        drawing_polygon = self.mode == 'polygon' and self._points
        self.mode = None
        self._points, self._floating, self._corners, self._drag = [], None, None, None
        self._set_camera_inputs(True)
        self._set_cursor('')
        self._set_interacting(False)
        self._refresh()
        if drawing_polygon:            # les sommets provisoires avaient été publiés
            self.on_change(self.shape)
        self.on_state()

    def toggle_edit(self):
        """Active ou désactive l'édition (poignées) de la forme affichée."""
        if self.mode is not None:
            self.cancel()
        self.editing = not self.editing
        self._update_handles()
        self.on_state()

    def delete(self):
        """Efface la forme (notifiée : None)."""
        self.cancel()
        self.shape = None
        self._update_handles()
        self._refresh()
        self.on_change(None)
        self.on_state()

    def set_shape(self, shape):
        """Affiche une forme venue de l'extérieur, sans notification."""
        self.shape = shape if isinstance(shape, (BoundingBox, Polygon)) else None
        self._update_handles()
        self._refresh()

    def destroy(self):
        if self._handler is not None and not self._handler.isDestroyed():
            self._handler.destroy()
        self._handler = None
        document.unbind('keydown', self._on_key)

    # ------------------------------------------------------------------
    # Outils internes
    # ------------------------------------------------------------------

    def _defined(self, value):
        return value is not None and bool(self.Cesium.defined(value))

    def _pick(self, position):
        """(x, y) du sol sous une position d'écran, ou None (hors du globe)."""
        if not self._defined(position):
            return None
        scene = self.viewer.scene
        cartesian = None
        ray = scene.camera.getPickRay(position)
        if self._defined(ray):
            cartesian = scene.globe.pick(ray, scene)
        if not self._defined(cartesian):
            cartesian = scene.camera.pickEllipsoid(position, scene.globe.ellipsoid)
        if not self._defined(cartesian):
            return None
        Cesium = self.Cesium
        carto = Cesium.Cartographic.fromCartesian(cartesian)
        return (normalize_lon(Cesium.Math.toDegrees(carto.longitude)),
                max(-90.0, min(90.0, Cesium.Math.toDegrees(carto.latitude))))

    def _screen(self, point):
        """Position d'écran (Cartesian2) d'un point (x, y), ou None."""
        Cesium = self.Cesium
        position = Cesium.SceneTransforms.worldToWindowCoordinates(
            self.viewer.scene, Cesium.Cartesian3.fromDegrees(point[0], point[1]))
        return position if self._defined(position) else None

    def _set_camera_inputs(self, enabled):
        self.viewer.scene.screenSpaceCameraController.enableInputs = enabled

    def _set_cursor(self, cursor):
        self.viewer.scene.canvas.style.cursor = cursor

    def _set_interacting(self, flag):
        if self.interacting != flag:
            self.interacting = flag
            self.on_state()

    def _render(self):
        self.viewer.scene.requestRender()

    # ------------------------------------------------------------------
    # Géométrie affichée
    # ------------------------------------------------------------------

    def _current(self):
        """Forme à afficher : tracé en cours, sinon la forme courante."""
        if self._corners is not None:
            return bbox_from_corners(*self._corners)
        if self.mode == 'polygon' and self._points:
            points = self._points + ([self._floating] if self._floating else [])
            return points                      # liste de points : polygone partiel
        return self.shape

    def _refresh(self):
        Cesium = self.Cesium
        current = self._current()
        show_rect = show_polygon = show_outline = False
        if isinstance(current, BoundingBox):
            self._js_rect = Cesium.Rectangle.fromDegrees(current.xmin, current.ymin, current.xmax, current.ymax)
            ring = rectangle_ring(current)
            self._outline.polyline.arcType = Cesium.ArcType.RHUMB
            show_rect = show_outline = True
        elif current:                          # Polygon ou liste de points en cours de tracé
            points = list(current)
            ring = points + [points[0]] if len(points) >= 3 else points
            if len(points) >= 3:
                flat = [v for point in points for v in point]
                self._js_hierarchy = Cesium.PolygonHierarchy.new(Cesium.Cartesian3.fromDegreesArray(flat))
                show_polygon = True
            self._outline.polyline.arcType = Cesium.ArcType.GEODESIC
            show_outline = len(ring) >= 2
        else:
            ring = []
        if show_outline:
            self._js_outline = Cesium.Cartesian3.fromDegreesArray([v for point in ring for v in point])
        self._fill_rect.show = show_rect
        self._fill_polygon.show = show_polygon
        self._outline.show = show_outline
        self._render()

    # ------------------------------------------------------------------
    # Poignées d'édition
    # ------------------------------------------------------------------

    def _handle_points(self):
        """[(rôle, indice, (x, y))] des poignées de la forme courante."""
        shape = self.shape
        if not self.editing or shape is None:
            return []
        if isinstance(shape, BoundingBox):
            corners = list(shape.polygon)               # SO, NO, NE, SE
            return [('corner', i, p) for i, p in enumerate(corners)]
        handles = [('vertex', i, p) for i, p in enumerate(shape)]
        unwrapped = shape.unwrapped()
        for i in range(len(unwrapped)):
            (x1, y1), (x2, y2) = unwrapped[i], unwrapped[(i + 1) % len(unwrapped)]
            x2 = x1 + delta_lon(x1, x2)
            handles.append(('mid', i, (normalize_lon((x1 + x2) / 2), (y1 + y2) / 2)))
        return handles

    def _update_handles(self):
        """Crée, place ou retire les poignées selon la forme et le mode édition."""
        Cesium = self.Cesium
        wanted = self._handle_points()
        if [(r, i) for r, i, _ in wanted] != [(r, i) for _, r, i in self._handles]:
            for entity, _, _ in self._handles:
                self.viewer.entities.remove(entity)
            self._handles = []
            for role, index, point in wanted:
                vertex = role != 'mid'
                entity = self.viewer.entities.add({
                    'position': Cesium.Cartesian3.fromDegrees(*point),
                    'point': {
                        'pixelSize': HANDLE_SIZE_PX if vertex else HANDLE_SIZE_PX - 3,
                        # (Cesium.Color.WHITE est mal vu par Brython : couleur construite)
                        'color': Cesium.Color.fromCssColorString('#ffffff' if vertex else 'rgba(255,255,255,0.6)'),
                        'outlineColor': self._color, 'outlineWidth': 2,
                        'disableDepthTestDistance': window.Infinity,
                    }})
                self._handles.append((entity, role, index))
        else:
            for (entity, _, _), (_, _, point) in zip(self._handles, wanted):
                entity.position = Cesium.Cartesian3.fromDegrees(*point)
        self._render()

    def _picked_handle(self, position):
        picked = self.viewer.scene.pick(position)
        if not self._defined(picked) or not self._defined(picked.id):
            return None, False
        # Comparaison par identifiant : `==` entre objets JS lève une erreur sous Brython
        target = str(getattr(picked.id, 'id', ''))
        for entity, role, index in self._handles:
            if target == str(entity.id):
                return (role, index), False
        return None, target in (str(self._fill_rect.id), str(self._fill_polygon.id), str(self._outline.id))

    # ------------------------------------------------------------------
    # Événements souris et clavier
    # ------------------------------------------------------------------

    def _on_down(self, event):
        if self.mode == 'rectangle':
            point = self._pick(event.position)
            if point is not None:
                self._corners = [point, point]
                self._set_interacting(True)
            return
        if self.editing and self.mode is None and self.shape is not None:
            handle, inside = self._picked_handle(event.position)
            if handle is None and not inside:
                return                              # navigation normale
            start = self._pick(event.position)
            if start is None:
                return
            if handle is not None and handle[0] == 'mid':      # milieu : nouveau sommet
                points = list(self.shape)
                points.insert(handle[1] + 1, start)
                self.shape = Polygon(*points)
                handle = ('vertex', handle[1] + 1)
                self._update_handles()
            self._drag = {'handle': handle, 'start': start, 'shape': self.shape}
            self._set_camera_inputs(False)
            self._set_interacting(True)

    def _on_move(self, event):
        if self._corners is not None:
            point = self._pick(event.endPosition)
            if point is not None:
                self._corners[1] = point
                self._refresh()
        elif self.mode == 'polygon' and self._points:
            self._floating = self._pick(event.endPosition)
            self._refresh()
        elif self._drag is not None:
            point = self._pick(event.endPosition)
            if point is None:
                return
            shape = self._dragged_shape(point)
            if shape is not None:
                self.shape = shape
                self._update_handles()
                self._refresh()
                self.on_change(shape)

    def _on_up(self, event):
        if self._corners is not None:
            bbox = bbox_from_corners(*self._corners)
            self._corners = None
            if bbox is not None:                     # un simple clic ne crée rien
                self.shape = bbox
            self.mode = None
            self._set_camera_inputs(True)
            self._set_cursor('')
            self._set_interacting(False)
            self._refresh()
            if bbox is not None:
                self.on_change(bbox)
            self.on_state()
        elif self._drag is not None:
            self._drag = None
            self._set_camera_inputs(True)
            self._set_interacting(False)

    def _on_click(self, event):
        if self.mode != 'polygon':
            return
        point = self._pick(event.position)
        if point is None:
            return
        if len(self._points) >= 3 and self._near_first(event.position):
            self._finish_polygon()
            return
        if self._points and self._points[-1] == point:
            return                                   # second clic d'un double-clic
        self._points.append(point)
        self._set_interacting(True)
        self._refresh()
        self.on_change(Polygon(*self._points))

    def _on_double_click(self, event):
        if self.mode == 'polygon' and len(self._points) >= 3:
            self._finish_polygon()

    def _on_key(self, event):
        if self.mode is None:
            return
        if event.key == 'Escape':
            self.cancel()
        elif event.key == 'Backspace' and self.mode == 'polygon' and self._points:
            event.preventDefault()
            self._points.pop()
            self._refresh()
            self.on_change(Polygon(*self._points) if self._points else self.shape)

    def _near_first(self, position):
        first = self._screen(self._points[0])
        if first is None:
            return False
        return math.hypot(first.x - position.x, first.y - position.y) <= CLOSE_DISTANCE_PX

    def _finish_polygon(self):
        points = []
        for point in self._points:                  # sommets répétés (double-clic) retirés
            if not points or points[-1] != point:
                points.append(point)
        if len(points) >= 2 and points[0] == points[-1]:
            points.pop()
        shape = Polygon(*points) if len(points) >= 3 else self.shape
        self._points, self._floating = [], None
        self.shape = shape
        self.mode = None
        self._set_cursor('')
        self._set_interacting(False)
        self._refresh()
        self.on_change(shape)
        self.on_state()

    def _dragged_shape(self, point):
        """Forme modifiée par le glissement en cours jusqu'à point (x, y), ou None si invalide."""
        drag = self._drag
        shape0, handle = drag['shape'], drag['handle']
        try:
            if handle is None:                       # déplacement de toute la forme
                dx = delta_lon(drag['start'][0], point[0])
                dy = point[1] - drag['start'][1]
                if isinstance(shape0, BoundingBox):
                    if shape0.ymin + dy < -90 or shape0.ymax + dy > 90:
                        return None
                    return BoundingBox(normalize_lon(shape0.xmin + dx), shape0.ymin + dy,
                                       normalize_lon(shape0.xmax + dx), shape0.ymax + dy)
                if any(not -90 <= y + dy <= 90 for _, y in shape0):
                    return None
                return Polygon(*[(normalize_lon(x + dx), y + dy) for x, y in shape0])
            role, index = handle
            if role == 'corner':                     # coin opposé fixe
                corners = list(shape0.polygon)
                return bbox_from_corners(corners[(index + 2) % 4], point)
            points = list(self.shape)
            points[index] = point
            return Polygon(*points)
        except ValueError:
            return None
