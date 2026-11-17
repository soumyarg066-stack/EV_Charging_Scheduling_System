"""Backward-compatible command alias for the isolated engine test runner."""

import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from tests.run_all_engine_tests import main


if __name__ == "__main__":
    sys.exit(main())
