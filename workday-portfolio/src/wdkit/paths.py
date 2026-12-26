import os
from pathlib import Path

ROOT = Path(os.environ.get("WDKIT_HOME", Path(__file__).resolve().parents[2]))
CONFIG = ROOT / "config"
CONTRACTS = ROOT / "contracts"
FIXTURES = ROOT / "fixtures" / "v1"
DATA = Path(os.environ.get("WDKIT_DATA", ROOT / "data"))
