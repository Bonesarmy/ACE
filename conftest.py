"""Root conftest. Fixtures live in framework/fixtures; re-exported here so they take
precedence over pytest-playwright's built-in `base_url`/`browser_context_args`."""

import pytest

pytest.register_assert_rewrite("framework")

from framework.fixtures.core import base_url, browser_context_args  # noqa: E402

pytest_plugins = ["framework.fixtures.core"]
__all__ = ["base_url", "browser_context_args"]
