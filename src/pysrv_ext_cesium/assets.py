# -*- coding: utf-8 -*-
"""
Fichiers de CesiumJS servis par l'extension (module sans dépendance au
navigateur ni à pysrvgui : partagé par le serveur, la GUI, les tests et
tools/fetch_cesium.py).

Cesium est servi à une URL qui contient sa version : les fichiers d'une
version ne changent jamais, le navigateur peut les garder en cache sans les
revalider (Cesium en charge des centaines). Changer de version change l'URL.
"""
import os

CESIUM_VERSION = '1.148.1'
"""Version de CesiumJS épinglée ; tools/fetch_cesium.py télécharge celle-ci par défaut."""

ASSETS_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'cesium')
"""Build/Cesium élagué (hors git, rempli par tools/fetch_cesium.py, inclus dans la wheel)."""

VERSION_FILE = 'VERSION'
"""Fichier écrit par fetch_cesium.py dans ASSETS_DIR : la version effectivement installée."""

BASE_URL = f'/ext/cesium/{CESIUM_VERSION}/'
"""URL de base de Cesium (window.CESIUM_BASE_URL)."""

JS_URLS = [BASE_URL + 'Cesium.js']
CSS_URLS = [BASE_URL + 'Widgets/widgets.css']

PYTHON_URL = '/ext/py'
"""URL ajoutée au pythonpath de Brython (partagée avec les autres extensions)."""

MIME_TYPES = {
    '.js': 'text/javascript; charset=utf-8',
    '.mjs': 'text/javascript; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.json': 'application/json',
    '.wasm': 'application/wasm',
    '.xml': 'application/xml',
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.ktx2': 'image/ktx2',
    '.glb': 'model/gltf-binary',
    '.gltf': 'model/gltf+json',
}
"""
Types MIME imposés, sans passer par le module mimetypes : sous Windows, il lit
le registre, où .js peut valoir text/plain (les workers de Cesium, des modules
ES, refusent alors de démarrer) et .wasm être absent.
"""


def installed_version(assets_dir=ASSETS_DIR):
    """Version de Cesium présente dans assets_dir, ou None s'il n'y en a pas."""
    try:
        with open(os.path.join(assets_dir, VERSION_FILE), encoding='utf-8') as f:
            return f.read().strip() or None
    except OSError:
        return None
