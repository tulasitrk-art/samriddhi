import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.session import get_db, init_database
from app.main import app
from app.models.scheme import Scheme
from app.services.mock_schemes_feed import get_mock_schemes_feed
from app.services.scheduler import IST_TIMEZONE, next_0200_ist_run
from app.services.scheme_sync import (
    _extract_rss_or_atom_schemes,
    _parse_feed_urls,
    fetch_external_schemes,
    normalize_scheme,
    run_scheme_sync,
)


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Scheme.__table__.create(bind=engine, checkfirst=True)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def test_scheme_model_columns_and_btree_indexes():
    col_names = set(Scheme.__table__.columns.keys())
    expected_cols = {
        "id",
        "scheme_code",
        "title",
        "state",
        "caste_category",
        "sector",
        "max_loan_amount",
        "interest_rate",
        "income_limit",
        "source_url",
        "source_hash",
        "status",
        "synced_at",
    }
    assert expected_cols.issubset(col_names)

    index_names = {idx.name for idx in Scheme.__table__.indexes}
    assert {
        "idx_schemes_state",
        "idx_schemes_caste_category",
        "idx_schemes_sector",
        "idx_schemes_income_limit",
    }.issubset(index_names)


def test_builtin_mock_feed_5050_and_normalization():
    feed = get_mock_schemes_feed()
    assert len(feed) == 5050
    sample = normalize_scheme(feed[0])
    assert len(sample["source_hash"]) == 64
    assert sample["status"] in ("active", "draft")


def test_sync_dedup_hash_upsert_and_skip_unchanged(db_session, monkeypatch):
    monkeypatch.setenv("EXTERNAL_SCHEMES_API_URL", "https://example.gov.in/schemes.json")

    external_payload = [
        {
            "scheme_code": "EXT_AP_001",
            "title": "Andhra Pradesh Green Solar E-Cart Scheme",
            "state": "AP",
            "caste_category": "SC",
            "sector": "GREEN_ENERGY",
            "max_loan_amount": 350000.0,
            "interest_rate": 4.5,
            "income_limit": 500000.0,
            "status": "active",
        },
        {
            "id": "EXT_TS_002",
            "name": "Telangana Tribal Dairy Cooperative Loan",
            "targetStateCode": "TS",
            "targetCaste": "ST",
            "category": "AGRI_WOMEN",
            "maxCost": 250000.0,
            "interestFemale": 4.0,
            "status": "draft",
        },
    ]

    with patch("app.services.scheme_sync.fetch_external_schemes", new=AsyncMock(return_value=external_payload)):
        first = asyncio.run(run_scheme_sync(db=db_session))
        assert first["success"] is True
        assert first["inserted"] == 2
        assert first["updated"] == 0
        assert first["skipped_unchanged"] == 0
        assert first["total_in_db"] == 2

        # Second run with identical payload must skip both via SHA-256 source_hash
        second = asyncio.run(run_scheme_sync(db=db_session))
        assert second["success"] is True
        assert second["inserted"] == 0
        assert second["updated"] == 0
        assert second["skipped_unchanged"] == 2
        assert second["total_in_db"] == 2

    # Third run with 1 modified scheme updates only the changed row
    modified_payload = [
        {**external_payload[0], "max_loan_amount": 450000.0},
        external_payload[1],
    ]
    with patch("app.services.scheme_sync.fetch_external_schemes", new=AsyncMock(return_value=modified_payload)):
        third = asyncio.run(run_scheme_sync(db=db_session))
        assert third["success"] is True
        assert third["inserted"] == 0
        assert third["updated"] == 1
        assert third["skipped_unchanged"] == 1

    updated_row = db_session.query(Scheme).filter(Scheme.scheme_code == "EXT_AP_001").first()
    assert float(updated_row.max_loan_amount) == 450000.0


def test_sync_timeout_preserves_existing_snapshot(db_session, monkeypatch):
    monkeypatch.setenv("EXTERNAL_SCHEMES_API_URL", "https://example.gov.in/schemes.json")

    seed_payload = [
        {
            "scheme_code": "SNAP_001",
            "title": "Existing Snapshot Scheme",
            "state": "AP",
            "caste_category": "SC",
            "sector": "MICRO",
            "max_loan_amount": 140000.0,
            "interest_rate": 5.0,
        }
    ]
    with patch("app.services.scheme_sync.fetch_external_schemes", new=AsyncMock(return_value=seed_payload)):
        res = asyncio.run(run_scheme_sync(db=db_session))
        assert res["total_in_db"] == 1

    # Simulate timeout on next sync
    with patch(
        "app.services.scheme_sync.fetch_external_schemes",
        new=AsyncMock(side_effect=httpx.ReadTimeout("Upstream external schemes API timed out")),
    ):
        failed = asyncio.run(run_scheme_sync(db=db_session))
        assert failed["success"] is False
        assert failed["status"] == "error_preserved_snapshot"
        assert failed["snapshot_preserved"] is True
        assert failed["total_in_db"] == 1

    # Snapshot still intact in DB
    assert db_session.query(Scheme).count() == 1
    assert db_session.query(Scheme).filter(Scheme.scheme_code == "SNAP_001").first() is not None


def test_financial_schemes_pagination_filters_and_admin_sync_endpoint(db_session, monkeypatch):
    monkeypatch.setenv("ADMIN_SYNC_KEY", "test_secret_sync_key")
    monkeypatch.delenv("EXTERNAL_SCHEMES_API_URL", raising=False)

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            # 1. Missing ADMIN_SYNC_KEY -> 401
            unauth = client.post("/api/v1/admin/sync-schemes")
            assert unauth.status_code == 401

            # 2. Wrong ADMIN_SYNC_KEY -> 403
            forbidden = client.post("/api/v1/admin/sync-schemes", headers={"ADMIN_SYNC_KEY": "wrong"})
            assert forbidden.status_code == 403

            # 3. Valid ADMIN_SYNC_KEY triggers fallback feed sync cleanly
            mock_subset = get_mock_schemes_feed(40)
            with patch("app.services.scheme_sync.get_mock_schemes_feed", return_value=mock_subset):
                ok_sync = client.post(
                    "/api/v1/admin/sync-schemes",
                    headers={"ADMIN_SYNC_KEY": "test_secret_sync_key"},
                )
            assert ok_sync.status_code == 200
            sync_body = ok_sync.json()
            assert sync_body["success"] is True
            assert sync_body["inserted"] == 40
            assert sync_body["total_in_db"] == 40

            # 4. Query paginated schemes endpoint
            page1 = client.get("/api/v1/financial/schemes?page=1&limit=12")
            assert page1.status_code == 200
            body1 = page1.json()
            assert len(body1["items"]) == 12
            assert body1["total"] == 40
            assert body1["catalog_total"] == 40
            assert body1["total_pages"] == 4
            assert body1["source"] == "postgresql"

            # 5. Filter by state, caste_category, sector, keyword
            filtered = client.get("/api/v1/financial/schemes?state=AP&caste_category=SC&sector=MICRO&keyword=Micro")
            assert filtered.status_code == 200
            f_body = filtered.json()
            assert f_body["total"] >= 1
            for item in f_body["items"]:
                assert item["state"] in ("ALL", "AP")
                assert item["caste_category"] in ("ALL", "SC")
                assert item["sector"] == "MICRO"

            # 6. Minority wildcard filter
            minority = client.get("/api/v1/financial/schemes?caste_category=MINORITY")
            assert minority.status_code == 200
            m_body = minority.json()
            assert m_body["total"] >= 1
            for item in m_body["items"]:
                assert item["caste_category"] == "ALL" or item["caste_category"].startswith("MIN_")
    finally:
        app.dependency_overrides.clear()


def test_scheduler_next_0200_ist_calculation():
    before = datetime(2026, 12, 22, 1, 15, tzinfo=IST_TIMEZONE)
    assert next_0200_ist_run(before) == datetime(2026, 12, 22, 2, 0, tzinfo=IST_TIMEZONE)

    after = datetime(2026, 12, 22, 2, 5, tzinfo=IST_TIMEZONE)
    assert next_0200_ist_run(after) == datetime(2026, 12, 23, 2, 0, tzinfo=IST_TIMEZONE)


def test_init_database_creates_schemes_table_and_indexes_idempotently():
    sqlite_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        init_database(target_engine=sqlite_engine)
        init_database(target_engine=sqlite_engine)  # Idempotent second call

        inspector = inspect(sqlite_engine)
        assert "schemes" in inspector.get_table_names()
        idx_names = {idx["name"] for idx in inspector.get_indexes("schemes")}
        assert {
            "idx_schemes_state",
            "idx_schemes_caste_category",
            "idx_schemes_sector",
            "idx_schemes_income_limit",
        }.issubset(idx_names)
    finally:
        sqlite_engine.dispose()


def test_lifespan_calls_init_database_before_scheduler(monkeypatch):
    call_order = []
    monkeypatch.setattr("app.main.init_database", lambda: call_order.append("init_database"))
    monkeypatch.setattr("app.main.start_scheme_scheduler", lambda: call_order.append("start_scheme_scheduler"))
    monkeypatch.setattr("app.main.stop_scheme_scheduler", lambda: call_order.append("stop_scheme_scheduler"))

    with TestClient(app) as client:
        resp = client.get("/")
        assert resp.status_code == 200

    assert call_order == ["init_database", "start_scheme_scheduler", "stop_scheme_scheduler"]


def test_parse_feed_urls_combines_multi_and_legacy_urls(monkeypatch):
    monkeypatch.setenv(
        "EXTERNAL_SCHEMES_API_URLS",
        " https://feed1.gov.in/schemes.json , https://feed2.gov.in/rss.xml , https://feed1.gov.in/schemes.json ",
    )
    urls = _parse_feed_urls("https://legacy.gov.in/api.json")
    assert urls == [
        "https://feed1.gov.in/schemes.json",
        "https://feed2.gov.in/rss.xml",
        "https://legacy.gov.in/api.json",
    ]


def test_extract_rss_and_atom_schemes_and_fetch_dispatch():
    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>MoSJE Welfare RSS</title>
        <item>
          <title>PM-DAKSH Skill Grant</title>
          <link>https://mosje.gov.in/pm-daksh</link>
          <guid>guid-pm-daksh-1</guid>
          <description>Skill training &amp; stipend support</description>
          <pubDate>Tue, 22 Dec 2026 02:00:00 GMT</pubDate>
        </item>
      </channel>
    </rss>"""

    atom_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <title>National Schemes Atom</title>
      <entry>
        <title>NSFDC Digital Artisan Credit</title>
        <link rel="alternate" href="https://nsfdc.nic.in/digital-artisan" />
        <id>urn:nsfdc:digital-artisan</id>
        <summary>Equipment support for artisans</summary>
        <updated>2026-12-22T02:00:00Z</updated>
      </entry>
    </feed>"""

    rss_items = _extract_rss_or_atom_schemes(rss_xml, "https://mosje.gov.in/rss.xml")
    assert len(rss_items) == 1
    assert rss_items[0]["scheme_code"].startswith("RSS-")
    assert rss_items[0]["title"] == "PM-DAKSH Skill Grant"
    assert rss_items[0]["source_url"] == "https://mosje.gov.in/pm-daksh"
    assert rss_items[0]["apex_corp"] == "mosje.gov.in"
    assert "Published: Tue, 22 Dec 2026" in rss_items[0]["description"]

    atom_items = _extract_rss_or_atom_schemes(atom_xml, "https://nsfdc.nic.in/atom.xml")
    assert len(atom_items) == 1
    assert atom_items[0]["scheme_code"].startswith("RSS-")
    assert atom_items[0]["title"] == "NSFDC Digital Artisan Credit"
    assert atom_items[0]["source_url"] == "https://nsfdc.nic.in/digital-artisan"

    # Verify fetch_external_schemes handles XML via httpx MockTransport
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(".xml"):
            return httpx.Response(200, text=rss_xml, headers={"content-type": "application/rss+xml"})
        return httpx.Response(200, json=[{"scheme_code": "JSON_01", "title": "JSON Scheme"}])

    transport = httpx.MockTransport(handler)
    orig_async_client = httpx.AsyncClient

    class PatchedClient(orig_async_client):
        def __init__(self, *args, **kwargs):
            kwargs["transport"] = transport
            super().__init__(*args, **kwargs)

    with patch("app.services.scheme_sync.httpx.AsyncClient", PatchedClient):
        fetched_xml = asyncio.run(fetch_external_schemes("https://mosje.gov.in/feed.xml"))
        fetched_json = asyncio.run(fetch_external_schemes("https://mosje.gov.in/feed.json"))

    assert len(fetched_xml) == 1 and fetched_xml[0]["title"] == "PM-DAKSH Skill Grant"
    assert len(fetched_json) == 1 and fetched_json[0]["scheme_code"] == "JSON_01"


def test_multi_url_partial_success_sync(db_session, monkeypatch):
    monkeypatch.setenv("EXTERNAL_SCHEMES_API_URLS", "https://broken.gov.in/rss.xml,https://good.gov.in/feed.json")
    monkeypatch.delenv("EXTERNAL_SCHEMES_API_URL", raising=False)

    async def fake_fetch(url: str, timeout_seconds: float = 15.0):
        if "broken" in url:
            raise httpx.ReadTimeout("Feed timed out")
        return [
            {
                "scheme_code": "MULTI_OK_1",
                "title": "Surviving Multi-Feed Scheme",
                "state": "AP",
                "caste_category": "SC",
                "sector": "MICRO",
                "max_loan_amount": 150000.0,
                "interest_rate": 5.0,
            }
        ]

    with patch("app.services.scheme_sync.fetch_external_schemes", side_effect=fake_fetch):
        res = asyncio.run(run_scheme_sync(db=db_session))

    assert res["success"] is True
    assert res["status"] == "synced"
    assert res["source"] == "https://good.gov.in/feed.json"
    assert res["inserted"] == 1
    assert res["total_in_db"] == 1
    assert "broken.gov.in" in (res["error"] or "")
