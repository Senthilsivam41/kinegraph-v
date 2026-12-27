"""The tests/ suite is offline; live provider gates are explicit entry points."""
import pytest


def pytest_collection_modifyitems(items):
    for item in items:
        if item.path.parent.name == "tests":
            item.add_marker(pytest.mark.smoke)
