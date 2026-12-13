import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("OPENAI_API_KEY", "test-key-not-used")


@pytest.fixture
def clean_output():
    """Each test starts and ends with no output folder."""
    output = ROOT / "output"
    shutil.rmtree(output, ignore_errors=True)
    yield output
    shutil.rmtree(output, ignore_errors=True)
