"""Pytest configuration for Bridge backend tests."""

from __future__ import annotations

import sys
from pathlib import Path

# Add project root to Python path for backend and engine imports
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
