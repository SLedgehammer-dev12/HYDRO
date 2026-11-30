"""Shared pytest configuration for the HYDRO repository.

The test suite spans three surfaces that have very different runtime needs:

* ``domain`` — pure calculation/domain tests under ``tests/``.
* ``ui`` — Tk desktop tests that create a real ``tk.Tk()`` root (needs a display
  or Xvfb and must run isolated from the rest of the suite).
* ``web`` — FastAPI backend tests under ``webapp/backend/tests/``.

Markers are assigned automatically from the test path/source so contributors do
not have to remember a per-file annotation.  Explicit markers declared on a test
(for example ``postgres`` or ``slow``) are preserved.
"""

from __future__ import annotations

from pathlib import Path

import pytest

UI_SOURCE_MARKER = "tk.Tk()"


def _is_ui_test(path: Path) -> bool:
    """Return True when a desktop test module builds a real Tk root."""

    try:
        return UI_SOURCE_MARKER in path.read_text(encoding="utf-8")
    except OSError:
        return False


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        path = Path(str(item.path))
        parts = path.parts

        if "webapp" in parts and "backend" in parts and "tests" in parts:
            item.add_marker(pytest.mark.web)
            continue

        if path.parent.name == "tests":
            item.add_marker(pytest.mark.domain)
            if _is_ui_test(path):
                item.add_marker(pytest.mark.ui)
