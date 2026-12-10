"""Scénarios utilisateur sur la démo du globe hors ligne (Chromium, WebGL logiciel)."""
import pytest

pytestmark = pytest.mark.browser

VIEWER = "document.querySelector('.cesium-globe').cesiumViewer"


def wait_globe(page):
    """Globe construit et premières tuiles (Natural Earth II) chargées."""
    page.wait_for_selector('.cesium-globe canvas', timeout=60000)
    page.wait_for_function(f"() => {VIEWER} && {VIEWER}.scene.globe.tilesLoaded", timeout=60000)


def view(page):
    return page.locator('pre.globe-view').inner_text()


def test_globe_hors_ligne(open_demo):
    page = open_demo('main_globe_offline')
    wait_globe(page)
    # Rien n'est parti hors de la machine (ion, Bing, géocodeur...)
    assert page.external == []
    # Vue initiale en (x, y) : au-dessus de Paris
    assert 'x=2.35' in view(page) and 'y=48.85' in view(page)
    assert page.evaluate(f"() => {VIEWER}.scene.requestRenderMode") is True
    # Logo Cesium ion masqué (ion non utilisé), crédit Natural Earth affiché
    assert not page.locator('.cesium-credit-logoContainer').first.is_visible()
    # (selon la place, Cesium range les crédits dans une fenêtre « Data attribution »)
    page.wait_for_function("() => document.body.innerHTML.includes('Natural Earth II')", timeout=10000)
    assert page.errors == []


def test_fly_to_met_a_jour_view_state(open_demo):
    page = open_demo('main_globe_offline')
    wait_globe(page)
    page.locator('button', has_text='Aller à Lyon').click()
    page.wait_for_function("() => document.querySelector('pre.globe-view').textContent.includes('x=4.84')",
                           timeout=20000)
    assert 'y=45.76' in view(page) and 'altitude=200000 m' in view(page)
    assert page.external == [] and page.errors == []


def test_champ_affiche_la_forme_sur_le_globe(open_demo):
    page = open_demo('main_globe_offline')
    wait_globe(page)
    field = page.locator('input[type=text]').first
    for text in ('2.2, 48.5, 2.6, 49', '170, -20, -170, 10'):        # dont l'antiméridien
        field.fill(text)
        field.dispatch_event('input')
        page.wait_for_timeout(300)
        assert page.evaluate(f"() => {VIEWER}.entities.values.filter(e => e.show && e.rectangle).length") == 1
    # La vue est recadrée sur la dernière forme (centre proche de 180°), à la fin du vol
    page.wait_for_function(
        "() => { const m = document.querySelector('pre.globe-view').textContent.match(/x=(-?[0-9.]+)/);"
        " return m && Math.abs(Math.abs(parseFloat(m[1])) - 180) < 15 }", timeout=20000)
    assert page.errors == []


def test_destroy_libere_le_globe(open_demo):
    page = open_demo('main_globe_offline')
    wait_globe(page)
    page.locator('button', has_text='Détruire le globe').click()
    page.wait_for_timeout(300)
    assert page.evaluate(f"() => {VIEWER}.isDestroyed()") is True
    assert page.errors == []
