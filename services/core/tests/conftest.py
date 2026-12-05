import pytest


@pytest.fixture(autouse=True)
def disable_live_business_telemetry(monkeypatch):
    """Business regression tests must never send usage events to a live service."""
    from superwiki_core.config import settings

    monkeypatch.setattr(settings, "telemetry_events_url", None)
