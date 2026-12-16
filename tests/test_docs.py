from scripts.check_docs import local_links, report_rows, tracked_secrets


def test_documentation_audit():
    assert local_links() == []
    assert len(report_rows()) == 10
    assert tracked_secrets() == []
