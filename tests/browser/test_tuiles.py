"""
Tuiles vectorielles (démo main_tuiles_globe) : pyramide servie par pysrv_ext_geo, dessinée
par le moteur commun (static/vt/vtrender.js) selon le style Geofabrik.
GeoPackage façon Geofabrik fabriqué pour le test ; réseau extérieur interdit.
"""
import contextlib
import os
import shutil

import pytest

from pysrv_ext_geo.server.vt.style import STYLES_DIR

from pysrv_ext_geo.testing import make_demo_gpkg

pytestmark = pytest.mark.browser

WATER = (170, 211, 223)            # fill-color de la couche « eau » du style Geofabrik


@pytest.fixture(scope='session')
def demo_gpkg(tmp_path_factory):
    folder = tmp_path_factory.mktemp('tuiles')
    path = make_demo_gpkg(str(folder / 'demo.gpkg'))
    os.environ['PYSRV_GEO_DEMO_GPKG'] = path
    os.environ['PYSRV_GEO_CACHE'] = str(folder / 'cache')
    copy = folder / 'style.toml'                                  # style modifiable (rechargement à chaud)
    shutil.copy(os.path.join(STYLES_DIR, 'geofabrik.toml'), copy)
    os.environ['PYSRV_GEO_DEMO_STYLE'] = str(copy)
    return path


@contextlib.contextmanager
def edited_style(change):
    path = os.environ['PYSRV_GEO_DEMO_STYLE']
    with open(path, encoding='utf-8') as f:
        original = f.read()
    try:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(change(original))
        yield
    finally:
        with open(path, 'w', encoding='utf-8') as f:
            f.write(original)


@pytest.fixture
def page(demo_gpkg, open_demo):
    page = open_demo('main_tuiles_globe')
    page.mvt = []
    page.on('response', lambda r: page.mvt.append((r.status, r.url)) if '.mvt' in r.url else None)
    page.wait_for_selector('.layer-row', timeout=60000)
    page.wait_for_function("() => { const g = document.querySelector('.cesium-globe'); return g && g.cesiumViewer }", timeout=60000)
    page.wait_for_function("() => window.PysrvVT !== undefined", timeout=60000)
    yield page
    assert page.external == []
    assert page.errors == []


def row(page, title):
    return page.locator('.layer-row', has=page.locator('.layer-title', has_text=title))


def wait_tiles(page, minimum=1, timeout=30000):
    page.wait_for_function(f"() => {{ const s = window.__vtSource && window.__vtSource(); "
                           f"return s && s.stats.tuiles >= {minimum}; }}", timeout=timeout)


SOURCE_JS = {
    'leaflet': """() => { const m = document.querySelector('.leaflet-map').leafletMap; let s = null;
                   m.eachLayer(l => { if (l.pysrvSource) s = l.pysrvSource; }); return s; }""",
    'cesium': """() => { const v = document.querySelector('.cesium-globe').cesiumViewer;
                  for (let i = 0; i < v.imageryLayers.length; i++) {
                    const p = v.imageryLayers.get(i).imageryProvider;
                    if (p && p.pysrvSource) return p.pysrvSource; }
                  return null; }""",
}['cesium']


def install(page):
    page.evaluate(f"() => {{ window.__vtSource = {SOURCE_JS}; }}")


def test_tuiles_dessinees_selon_le_style(page):
    install(page)
    wait_tiles(page)
    for _ in range(100):                                          # une tuile non vide reçue
        if any(s == 200 for s, u in page.mvt):
            break
        page.wait_for_timeout(200)
    ok = [u for s, u in page.mvt if s == 200]
    assert ok and all('?v=' in u for u in ok)                     # adresse versionnée : cache long
    # Une tuile de la Seine (niveau de grille 11) contient la couleur de l'eau
    counts = page.evaluate("""async (water) => {
        const s = window.__vtSource();
        const c = document.createElement('canvas'); c.width = c.height = 512;
        const st = await s.render(c, 11, 1037, 704);
        const d = c.getContext('2d').getImageData(0, 0, 512, 512).data;
        let n = 0;
        for (let i = 0; i < d.length; i += 4)
          if (Math.abs(d[i] - water[0]) < 4 && Math.abs(d[i+1] - water[1]) < 4 && Math.abs(d[i+2] - water[2]) < 4) n++;
        return [n, st.objets];
    }""", list(WATER))
    assert counts[0] > 100 and counts[1] > 0


def test_expressions_du_style(page):
    install(page)
    r = page.evaluate("""() => {
        const e = window.PysrvVT.evaluate, f = {properties: {famille: 'villes', classe: 'farmland'}};
        return [e(['interpolate', ['linear'], ['zoom'], 6, 0.5, 16, 8], f, 11),
                e(['match', ['get', 'famille'], 'capitale', 5, 'villes', 4, 2], f, 10),
                e(['step', ['zoom'], 1, 10, 2, 14, 3], f, 12),
                e(['in', ['get', 'famille'], ['literal', ['a', 'villes']]], f, 0),
                e(['match', ['get', 'classe'], ['farmland', 'farmyard'], 'x', 'y'], f, 0)];
    }""")
    assert r == [4.25, 4, 2, True, 'x']


def test_visibilite_dans_le_panneau(page):
    install(page)
    wait_tiles(page)
    row(page, 'Île-de-France (tuiles)').locator('input[name=visible]').uncheck()
    page.wait_for_function("""() => document.querySelectorAll('.layer-status')[document.querySelectorAll('.layer-status').length - 1]
                               .textContent.includes('masquée')""", timeout=10000)


def test_style_recharge_a_chaud(page):
    install(page)
    wait_tiles(page)
    with edited_style(lambda text: text.replace('fill-color = "#aad3df"', 'fill-color = "#ff0000"', 1)):
        page.wait_for_function("""() => [...document.querySelectorAll('.layer-status')].some(s =>
            s.textContent.includes('rechargé'))""", timeout=20000)
        wait_tiles(page)                                           # nouvelle couche dessinée


def test_statistiques_des_tuiles(page):
    install(page)
    wait_tiles(page, 4)
    page.wait_for_timeout(1500)
    page.locator('.tile-stats-refresh').click()
    page.wait_for_selector('.tile-stats-layers tr:nth-child(2)', timeout=20000)
    totals = page.locator('.tile-stats-totals td').all_inner_texts()
    assert int(totals[1]) > 0


def test_niveau_affiche(page):
    install(page)
    wait_tiles(page)
    page.wait_for_function("() => (document.querySelector('.zoom-level') || {}).textContent"
                           "?.includes('tuiles dessinées')", timeout=20000)
    text = page.locator('.zoom-level').inner_text()
    level = float(text.split('≈ ')[1].split(' ')[0].replace(',', '.'))
    assert 9 < level < 13                                  # 60 km d'altitude, vue verticale : ≈ niveau 11
