import os
import tempfile
from pathlib import Path

# Must be set before any app module is imported.
_tmp = Path(tempfile.mkdtemp(prefix="vendorgate-test-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(_tmp / "storage")
os.environ["STAGE_DELAY_MS"] = "0"
os.environ["GEMINI_API_KEY"] = ""  # tests must pass with no LLM

import pytest  # noqa: E402

from app.db import init_db  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _db():
    init_db()
    yield
