import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("part", ["part01", "part02"])
def test_demo_prints_what_the_post_shows(part):
    out = subprocess.run([sys.executable, f"examples/{part}_demo.py"], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout
    assert out == (ROOT / "examples" / f"{part}_demo.expected.txt").read_text()
