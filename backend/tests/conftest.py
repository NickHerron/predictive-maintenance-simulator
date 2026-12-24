import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure the process before application modules create the engine.
_TEST_DB = Path("/tmp/pms-test-maintenance.db")
if _TEST_DB.exists():
    _TEST_DB.unlink()
os.environ["PMS_DATABASE_URL"] = f"sqlite:///{_TEST_DB}"
os.environ["PMS_HISTORY_HOURS"] = "6"
os.environ["PMS_SIM_SEED"] = "42"


@pytest.fixture()
def client():
    from app.config import get_settings
    from app.db import SessionLocal, init_db
    from app.main import app
    from app.models import (
        Alert,
        Asset,
        ChannelBaseline,
        FaultRecord,
        MaintenanceRecord,
        SensorReading,
        SimState,
        WorkOrder,
    )
    from app.services.store import reset_database
    from sqlalchemy import delete

    get_settings.cache_clear()
    init_db()
    db = SessionLocal()
    try:
        for table in (
            MaintenanceRecord,
            WorkOrder,
            Alert,
            ChannelBaseline,
            SensorReading,
            FaultRecord,
            Asset,
            SimState,
        ):
            db.execute(delete(table))
        db.commit()
        settings = get_settings()
        reset_database(db, settings.sim_seed, settings.history_hours)
    finally:
        db.close()

    with TestClient(app) as test_client:
        yield test_client
