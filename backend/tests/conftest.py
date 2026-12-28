from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure isolated test environment BEFORE importing app
_TEST_TMP = Path(tempfile.mkdtemp(prefix="devmind_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_TMP / 'test.db'}"
os.environ["PROJECTS_STORAGE_DIR"] = str(_TEST_TMP / "workspaces")
os.environ["UPLOADS_DIR"] = str(_TEST_TMP / "uploads")
os.environ["CHROMA_PERSIST_DIR"] = str(_TEST_TMP / "chroma")
os.environ["APP_ENV"] = "development"
os.environ["SECRET_KEY"] = "test-secret-key-for-automated-pytest-only-64-bytes-long"
os.environ["ENCRYPTION_KEY"] = "test-encryption-key-for-automated-pytest"
os.environ["EXECUTION_WORKER_URL"] = "http://127.0.0.1:59999"

from app.core.rate_limit import auth_rate_limiter  # noqa: E402
from app.database.session import init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def setup_db():
    init_db()
    yield


@pytest.fixture(autouse=True)
def reset_limits():
    auth_rate_limiter.reset()
    yield


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as c:
        yield c
