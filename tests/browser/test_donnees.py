"""
Couches de données sur le globe (démo main_donnees_globe), avec un GeoPackage façon
Geofabrik fabriqué pour le test (pysrv_ext_geo.testing) : chargement selon la
vue, seuil, limite, filtre, visibilité, tuiles. Réseau extérieur interdit.
"""
import os

import pytest

from pysrv_ext_geo.testing import make_demo_gpkg

pytestmark = pytest.mark.browser

ZOOM_PARIS = """() => document.querySelector('.cesium-globe').cesiumViewer.camera.setView(
        {destination: Cesium.Cartesian3.fromDegrees(2.35, 48.856, 1500)})"""

PAN = """f => { const v = document.querySelector('.cesium-globe').cesiumViewer;
               const r = v.camera.computeViewRectangle(), c = v.camera.positionCartographic;
               v.camera.setView({destination: Cesium.Cartesian3.fromRadians(
                   c.longitude + (r.east - r.west) * f, c.latitude, c.height)}) }"""
CENTER = """() => { const c = document.querySelector('.cesium-globe').cesiumViewer.camera.positionCartographic;
                    return [Cesium.Math.toDegrees(c.longitude), Cesium.Math.toDegrees(c.latitude)] }"""


@pytest.fixture(scope='session')
def demo_gpkg(tmp_path_factory):
    folder = tmp_path_factory.mktemp('donnees')
    path = make_demo_gpkg(str(folder / 'demo.gpkg'))
    os.environ['PYSRV_GEO_DEMO_GPKG'] = path              # lu par pysrv_ext_geo.geofabrik.register_demo
    os.environ['PYSRV_GEO_CACHE'] = str(folder / 'cache')
    return path


@pytest.fixture
def page(demo_gpkg, open_demo):
    page = open_demo('main_donnees_globe')
    page.tiles = []
    page.on('request', lambda r: page.tiles.append(r.url) if '/ext/geo/gpkg/idf/fond/' in r.url else None)
    page.wait_for_selector('.layer-row', timeout=60000)
    page.wait_for_function("() => document.querySelectorAll('.layer-row').length >= 4", timeout=30000)
    page.wait_for_function("() => { const g = document.querySelector('.cesium-globe'); return g && g.cesiumViewer }",
                           timeout=60000)
    yield page
    assert page.external == []
    assert page.errors == []


def row(page, title):
    return page.locator('.layer-row', has=page.locator('.layer-title', has_text=title))


def status(page, title):
    return row(page, title).locator('.layer-status')


def wait_status(page, title, text, timeout=20000):
    page.wait_for_function(
        """([title, text]) => [...document.querySelectorAll('.layer-row')].some(r =>
             r.querySelector('.layer-title').textContent === title &&
             r.querySelector('.layer-status').textContent.includes(text))""",
        arg=[title, text], timeout=timeout)


def settings(page, title):
    r = row(page, title)
    r.locator('.layer-settings').locator('text=Réglages').first.click()
    page.wait_for_timeout(300)
    return r


def zoom_paris(page):
    page.evaluate(ZOOM_PARIS)


def test_couches_selon_la_vue(page):
    wait_status(page, 'Routes principales', '10 objets')           # filtre fclass = primary
    wait_status(page, 'Villes', '2 objets')                         # capitale + town, pas le village
    wait_status(page, 'Bâtiments', 'vue trop large')                # seuil 3 km
    for _ in range(60):                                             # le globe demande ses tuiles quand il dessine
        if page.tiles:
            break
        page.wait_for_timeout(250)
    assert page.tiles, "aucune tuile du fond demandée"
    zoom_paris(page)
    wait_status(page, 'Bâtiments', 'objets')                        # sous le seuil : chargés
    assert 'vue trop large' not in status(page, 'Bâtiments').inner_text()


def test_limite_et_seuil_reglables(page):
    zoom_paris(page)
    wait_status(page, 'Bâtiments', 'objets')
    r = settings(page, 'Bâtiments')
    limit = r.locator('input[name=limit]')
    limit.fill('50')
    limit.dispatch_event('change')
    wait_status(page, 'Bâtiments', 'limite atteinte (50)')
    threshold = r.locator('input[name=max_view_km]')
    threshold.fill('0.1')
    threshold.dispatch_event('change')
    wait_status(page, 'Bâtiments', 'vue trop large')


def test_filtre_par_valeurs(page):
    wait_status(page, 'Routes principales', '10 objets')
    r = settings(page, 'Routes principales')
    page.wait_for_selector('.layer-value', timeout=10000)
    assert r.locator('select[name=filter_column]').input_value() == 'fclass'
    chips = r.locator('input.layer-value')
    labels = [chips.nth(i).get_attribute('data-label') for i in range(chips.count())]
    assert labels == ['residential (30)', 'primary (10)']           # du plus au moins fréquent
    chips.nth(0).check()                                            # + residential
    wait_status(page, 'Routes principales', '40 objets')
    chips.nth(1).uncheck()                                          # - primary
    wait_status(page, 'Routes principales', '30 objets')
    chips.nth(0).uncheck()                                          # plus rien : pas de filtre
    wait_status(page, 'Routes principales', '40 objets')


def test_visibilite(page):
    wait_status(page, 'Villes', '2 objets')
    row(page, 'Villes').locator('input[name=visible]').uncheck()
    wait_status(page, 'Villes', 'masquée')
    row(page, 'Villes').locator('input[name=visible]').check()
    wait_status(page, 'Villes', '2 objets')


def test_fond_natural_earth_dans_le_panneau(page):
    base = "() => { const l = document.querySelector('.cesium-globe').cesiumViewer.imageryLayers.get(0); " \
           "return [l.show, l.alpha] }"
    title = page.locator('.layer-row .layer-title').first.inner_text()
    assert title == 'Fond Natural Earth II'                         # première couche : le fond
    assert page.evaluate(base) == [True, 1]
    row(page, 'Fond Natural Earth II').locator('input[name=visible]').uncheck()
    wait_status(page, 'Fond Natural Earth II', 'masquée')
    assert page.evaluate(base)[0] is False
    row(page, 'Fond Natural Earth II').locator('input[name=visible]').check()
    r = settings(page, 'Fond Natural Earth II')
    opacity = r.locator('input[name=opacity]')
    opacity.fill('30')
    opacity.dispatch_event('input')
    page.wait_for_function(
        "() => document.querySelector('.cesium-globe').cesiumViewer.imageryLayers.get(0).alpha < 0.31")
    assert page.evaluate(base)[0] is True


# --- Chargements pendant les déplacements ---

def _features(page, table):
    """Requêtes d'objets de *table* : [(url, bbox)] ; page.failed : abandonnées."""
    import urllib.parse
    out = []
    for url in page.feature_urls:
        if f'/{table}/features' in url:
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            out.append((url, [float(v) for v in q['bbox'][0].split(',')]))
    return out


@pytest.fixture
def watched(page):
    page.feature_urls, page.failed = [], []
    page.on('request', lambda r: page.feature_urls.append(r.url) if '/features?' in r.url else None)
    page.on('requestfailed', lambda r: page.failed.append((r.url, r.failure)) if '/features?' in r.url else None)
    return page


def test_petit_deplacement_sans_requete(watched):
    page = watched
    zoom_paris(page)
    wait_status(page, 'Bâtiments', 'objets')
    page.wait_for_timeout(800)
    before = len(_features(page, 'gis_osm_buildings_a_free'))
    _, bbox = _features(page, 'gis_osm_buildings_a_free')[-1]
    center = page.evaluate(CENTER)
    assert bbox[0] < center[0] < bbox[2] and bbox[1] < center[1] < bbox[3]
    page.evaluate(PAN, 0.1)                                         # reste dans la marge chargée
    page.wait_for_timeout(1500)
    assert len(_features(page, 'gis_osm_buildings_a_free')) == before
    assert 'objets' in status(page, 'Bâtiments').inner_text()
    page.evaluate(PAN, 1.5)                                         # sort de la zone chargée
    page.wait_for_timeout(1500)
    assert len(_features(page, 'gis_osm_buildings_a_free')) == before + 1


def test_requetes_perimees_abandonnees(watched):
    page = watched
    zoom_paris(page)
    wait_status(page, 'Bâtiments', 'objets')
    held = []
    start = len(_features(page, 'gis_osm_buildings_a_free'))
    page.route('**/features?*', lambda route: held.append(route))   # serveur « lent » : réponses retenues
    for _ in range(3):                                              # trois déplacements pendant l'attente
        before = len(held)
        page.evaluate(PAN, 1.5)
        for _ in range(50):                                         # attendre la requête du déplacement
            page.wait_for_timeout(100)                              # (rendu logiciel lent quand la machine
            if len(held) > before:                                  #  est chargée : délai variable)
                break
    page.unroute('**/features?*')
    for route in held:
        try:
            route.continue_()
        except Exception:
            pass                                                    # déjà abandonnée par la page
    wait_status(page, 'Bâtiments', 'objet')                         # hors des bâtiments du test : « 0 objet »
    # Toutes les requêtes parties pendant l'attente, sauf la dernière, ont été abandonnées.
    # (Leur nombre dépend du regroupement des fins de déplacement : au moins deux.)
    sent = [url for url, _ in _features(page, 'gis_osm_buildings_a_free')[start:]]
    aborted = [url for url, _ in page.failed if 'gis_osm_buildings_a_free' in url]
    assert len(sent) >= 2, sent
    assert aborted == sent[:-1], (sent, page.failed)
    _, bbox = _features(page, 'gis_osm_buildings_a_free')[-1]       # la dernière : vue finale
    center = page.evaluate(CENTER)
    assert bbox[0] < center[0] < bbox[2] and bbox[1] < center[1] < bbox[3]
