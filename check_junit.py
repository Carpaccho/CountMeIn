"""Check the default pytest JUnit report for required integration tests."""

from xml.etree import ElementTree


REQUIRED = {
    "tests.test_database.test_postgres_migrations_and_transactions",
    "tests.test_restart.test_restart_payment",
}


def check(root):
    passed = set()
    for case in root.iter("testcase"):
        name = f"{case.get('classname')}.{case.get('name')}"
        if any(case.find(tag) is not None for tag in ("skipped", "failure", "error")):
            raise ValueError(f"Test did not pass: {name}")
        passed.add(name)
    missing = REQUIRED - passed
    if missing:
        raise ValueError(f"Missing tests: {sorted(missing)}")


if __name__ == "__main__":
    check(ElementTree.parse("pytest.xml").getroot())
