# -*- coding: utf-8 -*-
"""
Extension pysrv, découverte au démarrage du serveur grâce à l'entry point
`pysrv.extensions` déclaré dans pyproject.toml (voir pysrv.main.load_extensions).
"""
import logging
import os

from starlette.staticfiles import StaticFiles

from pysrvcommons.extension import BaseExtension
from pysrv.main import RevalidatedStaticFiles

from .assets import ASSETS_DIR, BASE_URL, CESIUM_VERSION, MIME_TYPES, PYTHON_URL, installed_version

PACKAGE_DIR = os.path.dirname(os.path.realpath(__file__))

IMMUTABLE = 'public, max-age=31536000, immutable'


class CesiumStaticFiles(StaticFiles):
    """
    Fichiers de Cesium : cache long sans revalidation (l'URL porte la version)
    et types MIME imposés (MIME_TYPES), indépendants du registre de Windows.
    """
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code in (200, 304):
            response.headers['Cache-Control'] = IMMUTABLE
        media_type = MIME_TYPES.get(os.path.splitext(path)[1].lower())
        if media_type and response.status_code == 200:
            response.headers['Content-Type'] = media_type
        return response


class CesiumExtension(BaseExtension):
    name = "cesium"
    version = "0.1"

    def setup_server(self, app):
        """
        - BASE_URL (/ext/cesium/<version>/) : fichiers de Cesium ;
        - PYTHON_URL/pysrv_ext_cesium : code GUI du paquet, pour Brython.
        """
        mounted = {getattr(route, 'name', None) for route in app.router.routes}
        if 'ext-cesium' not in mounted:
            found = installed_version()
            if found != CESIUM_VERSION:
                logging.error(
                    "Extension cesium : Cesium %s attendu dans %s, %s. "
                    "Lancer : python tools/fetch_cesium.py (dépôt pysrv_extension_cesium).",
                    CESIUM_VERSION, ASSETS_DIR, f"version {found} trouvée" if found else "absent")
            else:
                app.mount(BASE_URL.rstrip('/'), CesiumStaticFiles(directory=ASSETS_DIR), name='ext-cesium')
        if 'ext-cesium-py' not in mounted:
            app.mount(f'{PYTHON_URL}/pysrv_ext_cesium', RevalidatedStaticFiles(directory=PACKAGE_DIR),
                      name='ext-cesium-py')
        app.settings.add_urls('pythonpaths', [PYTHON_URL])
