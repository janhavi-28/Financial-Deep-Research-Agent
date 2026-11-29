import sys
from pathlib import Path
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from benchmarks.harness import offline

@pytest.fixture
def env():
    with offline() as environment:
        yield environment

@pytest.fixture
def client(env):
    from fastapi.testclient import TestClient
    with TestClient(env.app) as c:
        yield c
