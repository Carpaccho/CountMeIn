import xml.etree.ElementTree as ET
from pathlib import Path

from load.run import ROUTES, measure


def test_local_targets_and_session_scope():
    root = ET.parse(Path(__file__).resolve().parents[1] / "load/countmein.jmx")
    samplers = root.findall(".//HTTPSamplerProxy")
    assert [s.findtext("stringProp[@name='HTTPSampler.path']") for s in samplers] == [
        "/api/v1/auth/login", *ROUTES]
    for s in samplers:
        assert s.findtext("stringProp[@name='HTTPSampler.domain']") == "127.0.0.1"
        assert s.findtext("stringProp[@name='HTTPSampler.follow_redirects']") == "false"
    assert root.find(".//OnceOnlyController/../hashTree/HTTPSamplerProxy[@testname='login']") is not None
    assert root.find(".//CookieManager") is not None


def test_measure_half_open_window_and_nearest_rank():
    def row(t, label, ms, ok=True):
        return dict(timeStamp=str(t), label=label, elapsed=str(ms), success=str(ok).lower())
    rows = [row(0, ROUTES[0], 999), row(1, "login", 10), row(2001, ROUTES[1], 999)]
    rows.extend(row(i, ROUTES[0], i, i != 20) for i in range(1, 21))
    rows.append(row(2000, ROUTES[1], 7))
    selected, table = measure(rows, 1, 2001)
    assert len(selected) == 21
    assert table == [[ROUTES[0], 20, 10, 10.5, 19, 20, 1, 5], [ROUTES[1], 1, .5, 7, 7, 7, 0, 0]]
