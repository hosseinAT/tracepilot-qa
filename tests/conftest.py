import os
from pathlib import Path

import pytest

from tracepilot.domain import DEMO
from tracepilot.ingest import load_sources


@pytest.fixture(scope="session")
def artifacts():
    return load_sources(Path("examples"))


@pytest.fixture(scope="session")
def db(artifacts):
    from tracepilot.encoder import Encoder
    from tracepilot.store import Store, migrate

    if os.getenv("TRACE_AUTH") != "demo" or not os.getenv("TRACE_DB"):
        pytest.fail("Use a disposable TRACE_DB and set TRACE_AUTH=demo for integration tests")
    migrate()
    store = Store(Encoder())
    store.index(DEMO.model_copy(update={"role": "ops"}), artifacts, replace_demo=True)
    yield store
    store.close()
