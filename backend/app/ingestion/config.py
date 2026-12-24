import os
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parents[1] / "data"))
HISTORY_YEARS = 13   # stored
WINDOW_YEARS = 10    # selectable; the remainder is warm-up