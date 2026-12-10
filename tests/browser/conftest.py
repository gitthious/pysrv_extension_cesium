"""
Tests navigateur des démos (Chromium piloté par Playwright).

    uv pip install -e ".[test,browser]" && python -m playwright install chromium
    python -m pytest tests -m browser

pysrvgui doit être importable (installé, ou son dossier src/ dans PYTHONPATH).
PYSRV_CHROMIUM : chemin optionnel d'un exécutable Chromium/Chrome.
"""
import os, re, secrets, socket, subprocess, sys, tempfile, time, pathlib
import pytest

DEMOS = pathlib.Path(__file__).resolve().parents[2] / 'demos'
NOISE = ('Failed to load resource', 'Trying to import', 'upgrade needed')
LOCAL = re.compile(r'^(https?://(127\.0\.0\.1|localhost)[:/]|data:|blob:)')


def pytest_collection_modifyitems(config, items):
    if 'browser' in (config.getoption('-m') or ''):
        return
    skip = pytest.mark.skip(reason="test navigateur : lancer avec -m browser")
    for item in items:
        if 'browser' in item.keywords:
            item.add_marker(skip)


def _free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def start_demo(modules):
    """
    Lance une démo (modules importés comme par `python demo.py`) ; renvoie
    (process, url, log). La sortie du serveur va dans un fichier : un pipe non
    lu se remplit vite sous Windows et bloque le serveur.
    """
    port = _free_port()
    # Jeton de session (S2) comme en usage réel : l'adresse le porte, la page l'échange contre un cookie
    jeton = secrets.token_urlsafe(32)
    code = f"import {modules}\nfrom pysrv import run\nrun(port={port}, launch_browser=False, jeton={jeton!r})"
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(filter(None, [str(DEMOS), os.environ.get('PYTHONPATH')])))
    log = tempfile.NamedTemporaryFile(prefix='pysrv-demo-', suffix='.log', delete=False)
    proc = subprocess.Popen([sys.executable, '-c', code], cwd=DEMOS, env=env,
                            stdout=log, stderr=subprocess.STDOUT)
    deadline = time.time() + 30
    while time.time() < deadline:
        try:
            socket.create_connection(('127.0.0.1', port), timeout=0.5).close()
            return proc, f"http://127.0.0.1:{port}/?jeton={jeton}", log.name
        except OSError:
            if proc.poll() is not None:
                raise RuntimeError(_read(log.name))
            time.sleep(0.2)
    proc.kill()
    raise RuntimeError(f"La démo {modules} n'a pas démarré")


def _read(path, tail=60):
    with open(path, encoding='utf-8', errors='replace') as f:
        return ''.join(f.readlines()[-tail:])


def _playwright(config):
    """
    Module playwright.sync_api. Absent : les tests sont sautés, sauf s'ils ont
    été demandés (-m browser) : échec avec la marche à suivre, plutôt que des
    tests « skipped » qu'on prendrait pour un succès.
    """
    try:
        import playwright.sync_api as pw
        return pw
    except ImportError:
        message = ("Playwright n'est pas installé : uv pip install -e \".[test,browser]\" "
                   "puis python -m playwright install chromium")
        if 'browser' in (config.getoption('-m') or ''):
            pytest.fail(message, pytrace=False)
        pytest.skip(message)


@pytest.fixture(scope='session')
def browser(request):
    pw = _playwright(request.config)
    with pw.sync_playwright() as p:
        exe = os.environ.get('PYSRV_CHROMIUM')
        # WebGL logiciel (SwiftShader) : le globe s'affiche aussi sans carte graphique
        args = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist']
        b = p.chromium.launch(executable_path=exe, args=args) if exe else p.chromium.launch(args=args)
        yield b
        b.close()


@pytest.fixture
def open_demo(browser):
    """
    open_demo('main_globe_offline') -> page chargée ; page.errors : erreurs JS/console ;
    page.external : requêtes vers une autre machine (bloquées : le globe doit marcher hors ligne).
    """
    procs, pages, logs = [], [], []

    def _open(modules):
        proc, url, log = start_demo(modules)
        procs.append(proc)
        logs.append(log)
        page = browser.new_page(viewport={'width': 1300, 'height': 800})
        page.errors, page.console, page.external = [], [], []
        page.on('pageerror', lambda e: page.errors.append(str(e)))
        page.on('console', lambda m: page.console.append(f"[{m.type}] {m.text}"))
        page.on('requestfailed', lambda r: page.console.append(f"[échec] {r.url} {r.failure}"))
        page.on('response', lambda r: page.console.append(f"[HTTP {r.status}] {r.url}")
                if r.status >= 400 else None)
        page.on('console', lambda m: page.errors.append(m.text)
                if m.type == 'error' and not any(n in m.text for n in NOISE) else None)
        page.on('dialog', lambda d: d.dismiss())
        def block_external(route):
            if LOCAL.match(route.request.url):
                route.continue_()
            else:
                page.external.append(route.request.url)
                route.abort()
        page.route('**/*', block_external)
        page.goto(url)
        pages.append(page)
        return page

    yield _open
    # Diagnostic : pytest n'affiche cette sortie que pour les tests en échec
    for page in pages:
        print("\n--- Console du navigateur ---\n" + "\n".join(page.console[-60:]))
        page.close()
    for proc in procs:
        proc.terminate()
        proc.wait(timeout=10)
    for log in logs:
        print(f"\n--- Serveur ({log}) ---\n" + _read(log))
        try:
            os.unlink(log)
        except OSError:
            pass
