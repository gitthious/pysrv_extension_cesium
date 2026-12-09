# -*- coding: utf-8 -*-
"""
Télécharge CesiumJS et installe sa partie utile dans src/pysrv_ext_cesium/cesium/.

    python tools/fetch_cesium.py                 # version épinglée dans assets.py
    python tools/fetch_cesium.py --zip Cesium-1.148.1.zip    # depuis une archive déjà téléchargée
    python tools/fetch_cesium.py --version 1.149 # autre version (penser à mettre à jour assets.py)

Seul Build/Cesium est gardé (~14 Mo sur les 137 Mo de l'archive), sans
index.js / index.cjs (versions module ES et CommonJS de la bibliothèque,
inutiles pour un chargement par balise <script>) ni fichiers .map. La version
est vérifiée dans l'en-tête de Cesium.js puis écrite dans cesium/VERSION.

Bibliothèque standard uniquement ; respecte les variables HTTPS_PROXY.
"""
import argparse
import importlib.util
import os
import shutil
import sys
import tempfile
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
PACKAGE_DIR = os.path.join(ROOT, 'src', 'pysrv_ext_cesium')
URL = 'https://github.com/CesiumGS/cesium/releases/download/{version}/Cesium-{version}.zip'
PREFIX = 'Build/Cesium/'
EXCLUDED_TOP = {'index.js', 'index.cjs'}


def _assets():
    """assets.py chargé seul (sans le paquet, qui demande pysrvgui)."""
    spec = importlib.util.spec_from_file_location('_cesium_assets', os.path.join(PACKAGE_DIR, 'assets.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def download(version, target):
    url = URL.format(version=version)
    print(f"Téléchargement de {url}")
    with urllib.request.urlopen(url, timeout=60) as response, open(target, 'wb') as out:
        total = int(response.headers.get('Content-Length') or 0)
        done = 0
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done >> 20} / {total >> 20} Mo", end='', flush=True)
    print()


def kept(name):
    """Fichier de l'archive à garder : chemin relatif à Build/Cesium, ou None."""
    if not name.startswith(PREFIX) or name.endswith('/'):
        return None
    relative = name[len(PREFIX):]
    if relative in EXCLUDED_TOP or relative.endswith('.map'):
        return None
    return relative


def install(zip_path, version, dest):
    with zipfile.ZipFile(zip_path) as archive:
        header = archive.read(PREFIX + 'Cesium.js')[:400].decode('utf-8', 'replace')
        if f'Version {version}' not in header:
            raise SystemExit(f"L'archive ne contient pas Cesium {version} (en-tête de Cesium.js : "
                             f"{header.strip().splitlines()[3:4]})")
        tmp = dest + '.tmp'
        if os.path.exists(tmp):
            shutil.rmtree(tmp)
        count = size = 0
        for info in archive.infolist():
            relative = kept(info.filename)
            if relative is None:
                continue
            path = os.path.join(tmp, *relative.split('/'))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with archive.open(info) as src, open(path, 'wb') as out:
                shutil.copyfileobj(src, out)
            count += 1
            size += info.file_size
    with open(os.path.join(tmp, _assets().VERSION_FILE), 'w', encoding='utf-8') as f:
        f.write(version + '\n')
    # Remplacement en dernier : une installation interrompue laisse l'ancienne intacte
    old = dest + '.old'
    if os.path.exists(dest):
        os.replace(dest, old)
    os.replace(tmp, dest)
    if os.path.exists(old):
        shutil.rmtree(old, ignore_errors=True)
    print(f"Cesium {version} installé dans {dest} : {count} fichiers, {size / 1e6:.1f} Mo")


def main(argv=None):
    assets = _assets()
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument('--version', default=assets.CESIUM_VERSION,
                        help=f"version de CesiumJS (défaut : {assets.CESIUM_VERSION}, celle d'assets.py)")
    parser.add_argument('--zip', help="archive Cesium-<version>.zip déjà téléchargée")
    parser.add_argument('--keep-zip', help="garder l'archive téléchargée à ce chemin")
    args = parser.parse_args(argv)

    if args.version != assets.CESIUM_VERSION:
        print(f"Attention : assets.py épingle {assets.CESIUM_VERSION}, l'extension servira "
              f"/ext/cesium/{assets.CESIUM_VERSION}/ ; mettez CESIUM_VERSION à jour.", file=sys.stderr)
    if args.zip:
        install(args.zip, args.version, assets.ASSETS_DIR)
        return
    with tempfile.TemporaryDirectory() as tmp:
        target = args.keep_zip or os.path.join(tmp, f'Cesium-{args.version}.zip')
        download(args.version, target)
        install(target, args.version, assets.ASSETS_DIR)


if __name__ == '__main__':
    main()
