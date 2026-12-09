"""
Le client de test de Starlette se présente comme l'hôte « testserver » ; le
middleware de sécurité de pysrv (S2, pysrv/securite.py) n'accepte que les noms
locaux : on l'autorise le temps des tests.
"""
import pytest
from pysrv import securite


@pytest.fixture(autouse=True, scope='session')
def hote_de_test():
    securite.HOTES.add('testserver')
    yield
    securite.HOTES.discard('testserver')
