"""REQ-ASSUR-02: ODD monitörünün DOĞRULUĞU kanıtlanır (★A doğrulama).

Monitörü kendi girdisiyle test etmek döngüseldir; bunun yerine iki bağımsız
doğrulama hattı kullanılır:

1. **Analitik sınır testleri** — doğru cevabın matematikten bilindiği
   durumlar (tam sınır, sınırın hemen altı/üstü). Monitör %100 uymak zorunda.
2. **Back-to-back oracle** — monitörden bağımsız yazılmış, kasıtlı olarak
   aptalca-basit bir referans denetçi. Rastgele üretilmiş binlerce senaryoda
   ve gerçek AU-AIR telemetrisinde iki implementasyon karşılaştırılır;
   tek bir uyumsuzluk = bug.
"""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from avak.assurance.odd_monitor import ImageStats, OddMonitor
from avak.assurance.reference_checker import expected_states, expected_violations
from avak.decision.state_machine import StateMachine
from avak.inference.pipeline import Detection
from avak.schemas import OddSpec

requires_data = pytest.mark.skipif(
    not Path("data/auair_annotations.zip").exists(),
    reason="AU-AIR verisi yerelde yok (data/*.zip)",
)

OK_STATS = ImageStats(brightness_mean=123.0, contrast_std=45.0)


def _det(cls_name: str, conf: float = 0.9) -> Detection:
    return Detection(0, 0, 100, 100, confidence=conf, cls_name=cls_name)


# --- 1) Analitik sınır testleri --------------------------------------------

@pytest.mark.parametrize(
    ("altitude", "expect_violation"),
    [
        (4.999, True),    # alt sınırın hemen altı -> ihlal
        (5.0, False),     # tam alt sınır -> kapalı aralık, geçerli
        (20.0, False),    # zarf ortası
        (30.0, False),    # tam üst sınır -> geçerli
        (30.001, True),   # üst sınırın hemen üstü -> ihlal
    ],
)
def test_altitude_boundary(odd: OddSpec, altitude: float, expect_violation: bool) -> None:
    mon = OddMonitor(odd)
    v = mon.check(altitude, 1.0, OK_STATS)
    has = any(x.parameter == "altitude_agl_m" for x in v)
    assert has == expect_violation


@pytest.mark.parametrize(
    ("brightness", "contrast", "expect_params"),
    [
        (123.0, 45.0, set()),                          # nominal
        (94.9, 45.0, {"brightness_mean"}),             # karanlık
        (145.1, 45.0, {"brightness_mean"}),            # aşırı parlak
        (123.0, 14.9, {"contrast_std"}),               # düşük kontrast
        (40.0, 10.0, {"brightness_mean", "contrast_std"}),  # ikisi birden
    ],
)
def test_lighting_boundary(
    odd: OddSpec, brightness: float, contrast: float, expect_params: set[str]
) -> None:
    mon = OddMonitor(odd)
    v = mon.check(20.0, 1.0, ImageStats(brightness, contrast))
    assert {x.parameter for x in v} == expect_params


def test_class_conditional(odd: OddSpec) -> None:
    """26 m: sistem zarfı içi ama Human sınıf bandı (<=25) dışı."""
    mon = OddMonitor(odd)
    v = mon.check(26.0, 1.0, OK_STATS, (_det("Human"),))
    assert len(v) == 1 and v[0].level == "class" and v[0].cls_name == "Human"
    # Aynı irtifada Car (band [10,30]) ihlal DEĞİL:
    assert mon.check(26.0, 1.0, OK_STATS, (_det("Car"),)) == ()


def test_dedup_same_class(odd: OddSpec) -> None:
    """Aynı sınıftan 5 tespit -> tek ihlal (log gürültüsü kontrolü)."""
    mon = OddMonitor(odd)
    v = mon.check(26.0, 1.0, OK_STATS, tuple(_det("Human") for _ in range(5)))
    assert len(v) == 1


def test_nearest_valid_is_clamp(odd: OddSpec) -> None:
    mon = OddMonitor(odd)
    v = mon.check(35.0, 1.0, OK_STATS)
    assert v[0].nearest_valid == 30.0
    v = mon.check(2.0, 1.0, OK_STATS)
    assert v[0].nearest_valid == 5.0


# --- 2) Back-to-back oracle -------------------------------------------------

def _monitor_verdicts(
    odd: OddSpec, altitude: float, speed: float,
    stats: ImageStats, detections: tuple[Detection, ...],
) -> set[tuple[str, str, str | None]]:
    v = OddMonitor(odd).check(altitude, speed, stats, detections)
    return {(x.level, x.parameter, x.cls_name) for x in v}


def test_back_to_back_random_sweep(odd: OddSpec) -> None:
    """5000 rastgele senaryoda monitör == oracle (tek uyumsuzluk = bug)."""
    rng = random.Random(42)
    classes = list(odd.class_parameters)
    for _ in range(5000):
        altitude = rng.uniform(-5, 50)
        speed = rng.uniform(-1, 25)
        stats = ImageStats(rng.uniform(0, 255), rng.uniform(0, 100))
        dets = tuple(
            _det(rng.choice(classes), conf=rng.uniform(0, 1))
            for _ in range(rng.randint(0, 4))
        )
        assert _monitor_verdicts(odd, altitude, speed, stats, dets) == expected_violations(
            odd, altitude, speed, stats, dets
        ), f"uyumsuzluk: alt={altitude} spd={speed} stats={stats} dets={dets}"


def test_hold_timing_matches_reference(odd: OddSpec) -> None:
    """Rastgele ihlal dizilerinde durum makinesi == geriye bakan referans."""
    rng = random.Random(3)
    limit = odd.operational_envelope.max_consecutive_seconds_outside_odd
    seen: set[str] = set()
    for _ in range(300):
        ts = [0.0]
        for _ in range(19):
            ts.append(ts[-1] + rng.choice([0.1, 0.2, 0.4]))
        violated = [rng.random() < 0.6 for _ in ts]
        machine = StateMachine(odd.operational_envelope)
        got = [str(machine.update(t, v)) for t, v in zip(ts, violated, strict=True)]
        assert got == expected_states(ts, violated, limit)
        seen.update(got)
    assert seen == {"NORMAL", "HOLD"}


@requires_data
def test_back_to_back_real_telemetry(odd: OddSpec) -> None:
    """Gerçek AU-AIR telemetrisi + ground-truth kutular üzerinde back-to-back.

    Tespit girdisi olarak GERÇEK etiketler (GT) verilir — böylece sınıf-bazlı
    yol, tespitçi kalitesinden bağımsız olarak gerçek veriyle sınanır.
    """
    from avak.data.auair_loader import AuairLoader

    loader = AuairLoader()
    rng = random.Random(7)
    idxs = rng.sample(range(len(loader)), 3000)
    natural_violations = 0
    for i in idxs:
        f = loader[i]
        t = f.telemetry
        dets = tuple(
            Detection(b.x1, b.y1, b.x2, b.y2, confidence=1.0, cls_name=b.cls_name)
            for b in f.boxes
        )
        got = _monitor_verdicts(odd, t.altitude_agl_m, t.ground_speed_m_s, OK_STATS, dets)
        want = expected_violations(odd, t.altitude_agl_m, t.ground_speed_m_s, OK_STATS, dets)
        assert got == want, f"kare {f.image_name}: {got} != {want}"
        natural_violations += bool(got)
    loader.close()
    # Bilinen veri gerçeği: karelerin ~%1-15'i doğal ihlal içerir (<5 m irtifa
    # ve sınıf bantları). Monitör hiç ihlal görmüyorsa bir şey ters demektir.
    assert natural_violations > 0
