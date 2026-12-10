"""Côté serveur : fichiers de Cesium et code GUI servis par l'extension."""
import os
import pytest
from starlette.testclient import TestClient

from pysrv import Page
from pysrv.core import app
from pysrv.main import mount_static_files
from pysrv_ext_cesium.assets import (ASSETS_DIR, BASE_URL, CESIUM_VERSION, CSS_URLS, JS_URLS,
                                     PYTHON_URL, installed_version)
from pysrv_ext_cesium.extension import CesiumExtension, IMMUTABLE

requires_cesium = pytest.mark.skipif(installed_version() != CESIUM_VERSION,
                                     reason="Cesium absent : python tools/fetch_cesium.py")


@Page('/test-cesium')
def page():
    pass


@pytest.fixture(scope='module')
def http():
    mount_static_files(app)
    CesiumExtension().setup_server(app)
    CesiumExtension().setup_server(app)       # idempotent
    return TestClient(app)


def test_url_versionnee():
    assert BASE_URL == f'/ext/cesium/{CESIUM_VERSION}/'


@requires_cesium
def test_chaque_url_correspond_a_un_fichier_existant():
    for url in JS_URLS + CSS_URLS:
        relative = url[len(BASE_URL):]
        assert os.path.isfile(os.path.join(ASSETS_DIR, *relative.split('/'))), url


@requires_cesium
def test_version_installee_et_elagage():
    names = set(os.listdir(ASSETS_DIR))
    assert {'Cesium.js', 'Workers', 'Assets', 'ThirdParty', 'Widgets'} <= names
    assert not names & {'index.js', 'index.cjs'}
    with open(os.path.join(ASSETS_DIR, 'Cesium.js'), encoding='utf-8') as f:
        assert f'Version {CESIUM_VERSION}' in f.read(400)


@requires_cesium
@pytest.mark.parametrize('relative, media_type', [
    ('Cesium.js', 'text/javascript'),
    ('Workers/createGeometry.js', 'text/javascript'),          # workers : modules ES
    ('ThirdParty/draco_decoder.wasm', 'application/wasm'),
    ('Widgets/widgets.css', 'text/css'),
    ('Assets/approximateTerrainHeights.json', 'application/json'),
    ('Assets/Textures/NaturalEarthII/tilemapresource.xml', 'application/xml'),
])
def test_types_mime_et_cache_long(http, relative, media_type):
    r = http.get(BASE_URL + relative)
    assert r.status_code == 200
    assert r.headers['content-type'].startswith(media_type)
    assert r.headers['cache-control'] == IMMUTABLE


@requires_cesium
def test_fichier_absent(http):
    assert http.get(BASE_URL + 'nexiste-pas.js').status_code == 404


@pytest.mark.parametrize('module', ['__init__.py', 'globe3D.py', 'drawing.py', '_geometry.py', 'view.py', 'assets.py'])
def test_code_gui_servi_a_brython(http, module):
    r = http.get(f'{PYTHON_URL}/pysrv_ext_cesium/{module}')
    assert r.status_code == 200
    assert r.headers['cache-control'] == 'no-cache'


def test_pythonpath_de_la_page(http):
    html = http.get('/test-cesium').text
    assert PYTHON_URL in html.split('pythonpath="')[1].split('"')[0]


def test_cesium_absent_signale(tmp_path, caplog, monkeypatch):
    """Sans fetch_cesium.py : rien n'est monté, une erreur dit quoi faire."""
    from starlette.applications import Starlette
    from pysrv_ext_cesium import extension

    class Settings:
        def add_urls(self, *args):
            pass

    other = Starlette()
    other.settings = Settings()
    monkeypatch.setattr(extension, 'installed_version', lambda: None)
    CesiumExtension().setup_server(other)
    names = [getattr(r, 'name', None) for r in other.router.routes]
    assert 'ext-cesium' not in names and 'ext-cesium-py' in names
    assert 'fetch_cesium.py' in caplog.text
