"""pytest plugin for V1: write down how many tests pytest set out to run.

Loaded with `-p count_collected`. V1 compares the number with the tests in the JUnit XML, so a
run that stops early is seen even when pytest itself exits 0 (as after `pytest.exit(returncode=0)`).
"""
import os


def pytest_collection_finish(session):
    with open(os.environ["V1_COLLECTED_LOG"], "w", encoding="utf-8") as f:
        f.write(str(len(session.items)))
