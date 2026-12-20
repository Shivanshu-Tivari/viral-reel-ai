import sys
import os
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from unittest.mock import patch, AsyncMock
import pytest

if __name__ == "__main__":
    test_path = str(Path(__file__).resolve().parent / "test_duration_and_clip_count.py")
    ret = pytest.main(["-v", "-s", test_path])
    sys.exit(ret)
