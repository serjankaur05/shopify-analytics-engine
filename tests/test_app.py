"""Smoke-test the Streamlit app headlessly: both pages must run without exceptions
and the pipeline page must report the reconciled numbers."""
import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402


def test_dashboard_runs():
    at = AppTest.from_file("../app.py", default_timeout=300).run()
    assert not at.exception, at.exception


def test_pipeline_page_runs_and_reconciles():
    at = AppTest.from_file("../views/pipeline.py", default_timeout=300).run()
    assert not at.exception, at.exception
    html = " ".join(m.value for m in at.markdown)
    for expected in ("1,067,371", "805,549", "26,124", "36,969", "5,878"):
        assert expected in html, f"{expected} missing from the pipeline page"
    results = at.dataframe[0].value["Result"].tolist()
    assert results.count("PASS") == 4, results


def test_dashboard_view_runs():
    at = AppTest.from_file("../views/dashboard.py", default_timeout=300).run()
    assert not at.exception, at.exception
