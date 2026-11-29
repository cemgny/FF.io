import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def midgame() -> dict:
    return json.loads((FIXTURES / "allgamedata_midgame.json").read_text(encoding="utf-8"))
