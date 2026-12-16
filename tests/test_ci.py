from xml.etree import ElementTree as ET

import pytest

from check_junit import REQUIRED, check


def report():
    suite = ET.Element("testsuite")
    for test in sorted(REQUIRED):
        module, name = test.rsplit(".", 1)
        ET.SubElement(suite, "testcase", classname=module, name=name)
    return suite


def test_complete_report():
    check(report())


@pytest.mark.parametrize("index", [0, 1])
def test_missing_integration_test(index):
    suite = report()
    suite.remove(suite[index])
    with pytest.raises(ValueError, match="Missing tests"):
        check(suite)


@pytest.mark.parametrize("result", ["skipped", "failure", "error"])
def test_unsuccessful_test(result):
    suite = report()
    ET.SubElement(suite[0], result)
    with pytest.raises(ValueError, match="did not pass"):
        check(suite)
