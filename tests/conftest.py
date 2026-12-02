"""Shared test setup."""
import gc

import pytest


@pytest.fixture(autouse=True)
def _collect_gui_garbage(request):
    """Windows of a finished GUI test are Python-side garbage with a live C++ object behind them. If the cyclic GC
    frees them later, it can happen inside another test's `processEvents()` and Qt aborts ("pure virtual method
    called"), depending on how many objects the whole run has allocated. Collect right after each GUI test, at a
    point where no event loop is running."""
    yield
    if "gui" in request.module.__name__:
        gc.collect()


@pytest.fixture(autouse=True)
def _bbb_is_the_platform_of_these_tests(request, monkeypatch):
    """The software default platform is the EBAZ4205 since 2026-12-02 (`platforms.DEFAULT`, `[platform] name`). Most tests
    were written for the BeagleBone's pin map (P8/P9) and do not name a platform, so they keep it: this fixture makes
    `config.load()` and `platforms.DEFAULT` say "bbb" for them. A test that is about the real default marks itself
    `@pytest.mark.real_default_platform`."""
    if request.node.get_closest_marker("real_default_platform"):
        return
    from sadiy import config, platforms

    real_load = config.load

    def load(path=None):
        cfg = real_load(path)
        if path is None or "name" not in _toml_sections(path).get("platform", {}):
            cfg["platform"]["name"] = "bbb"
        return cfg

    monkeypatch.setattr(config, "load", load)
    monkeypatch.setattr(platforms, "DEFAULT", "bbb")


def _toml_sections(path):
    try:
        import tomllib
    except ModuleNotFoundError:  # pragma: no cover
        import tomli as tomllib
    with open(path, "rb") as fh:
        return tomllib.load(fh)


def pytest_configure(config):
    config.addinivalue_line("markers", "real_default_platform: the test is about the real default platform (EBAZ4205)")
