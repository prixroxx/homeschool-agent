import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_demo_prints_what_the_post_shows():
    out = subprocess.run([sys.executable, "examples/part01_demo.py"], cwd=ROOT, capture_output=True,
                         text=True, check=True).stdout
    assert out == (ROOT / "examples" / "part01_demo.expected.txt").read_text()
