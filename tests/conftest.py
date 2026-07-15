"""Ortak pytest fixture'ları.

NOT: Bu dosyadan import YAPMA — site-packages'taki üçüncü parti bir 'tests'
paketi import'u gölgeleyebiliyor (yaşandı). Fixture'lar pytest tarafından
otomatik yüklenir; marker'ları test dosyasında tanımla.
"""

import pytest

from avak.schemas import OddSpec, load_odd


@pytest.fixture(scope="session")
def odd() -> OddSpec:
    return load_odd("specs/ODD.yaml")
