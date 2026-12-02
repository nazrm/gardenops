"""Weather router -- forecast, alerts, and weather-aware guidance."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from gardenops.db import DB, DbConn, current_timestamp_ms
from gardenops.router_helpers import (
    active_garden_id as _active_garden_id,
)
from gardenops.router_helpers import (
    auth_context as _auth_context,
)
from gardenops.router_helpers import (
    require_write as _require_write,
)
from gardenops.router_helpers import visible_owner_user_id
from gardenops.services.attention import set_user_attention_state
from gardenops.services.attention.types import attention_request_clock
from gardenops.services.notification_service import (
    clear_weather_alert_notifications,
    reconcile_weather_alert_work,
)
from gardenops.services.weather_service import (
    check_weather_and_generate_alerts,
    find_frost_vulnerable_plants,
    find_watering_sensitive_plants,
    forecast_cache_status,
    forecast_without_cache_status,
    get_cached_forecast,
    get_or_fetch_forecast,
)
from gardenops.services.weather_visibility import (
    visible_weather_alert_metadata,
    visible_weather_alert_rows,
)
from gardenops.sql_dates import offset_days_iso

router = APIRouter()


def _weather_request_clock() -> tuple[int, str]:
    now_ms, frozen_date = attention_request_clock(now_ms=current_timestamp_ms())
    return now_ms, frozen_date or offset_days_iso(0)


# ── Helpers ──────────────────────────────────────────────────


def _get_garden_location(db: DbConn, garden_id: int) -> tuple[float, float]:
    """Return (latitude, longitude) or raise 422 if not configured."""
    row = db.execute(
        "SELECT latitude, longitude FROM gardens WHERE id = %s",
        (garden_id,),
    ).fetchone()
    if not row or row["latitude"] is None or row["longitude"] is None:
        raise HTTPException(
            status_code=422,
            detail="Garden location (latitude/longitude) not configured.",
        )
    return (float(row["latitude"]), float(row["longitude"]))


def _serialize_alert(
    row: dict[str, Any], plant_ids: list[str], *, owner_user_id: int | None = None
) -> dict:
    metadata: dict = {}
    try:
        parsed_metadata = json.loads(row["metadata_json"] or "{}")
        metadata = parsed_metadata if isinstance(parsed_metadata, dict) else {}
    except (
        json.JSONDecodeError,
        TypeError,
    ):
        pass
    metadata = visible_weather_alert_metadata(metadata, plant_ids, owner_user_id=owner_user_id)
    return {
        "id": int(row["id"]),
        "garden_id": int(row["garden_id"]),
        "alert_type": str(row["alert_type"]),
        "severity": str(row["severity"]),
        "title": str(row["title"]),
        "description": str(row["description"]),
        "valid_from": str(row["valid_from"]),
        "valid_until": str(row["valid_until"]),
        "metadata": metadata,
        "dismissed": bool(row["dismissed"]),
        "created_at_ms": int(row["created_at_ms"]),
        "plant_ids": plant_ids,
    }


def _forecast_trust_fields(forecast: dict | None) -> dict[str, object]:
    status = forecast_cache_status(forecast)
    return {
        "forecast_source": status.get("source"),
        "forecast_fetched_at_ms": status.get("fetched_at_ms"),
        "forecast_age_ms": status.get("age_ms"),
        "forecast_stale": bool(status.get("stale")),
        "forecast_fallback": bool(status.get("fallback")),
    }


def _load_active_alerts(
    db: DbConn,
    garden_id: int,
    *,
    user_id: int | None = None,
    owner_user_id: int | None = None,
) -> list[dict]:
    """Load active (non-dismissed, not expired) alerts with linked plants."""
    _now_ms, today_iso = _weather_request_clock()
    if user_id is None:
        rows = db.execute(
            """
            SELECT * FROM weather_alerts
            WHERE garden_id = %s AND dismissed = 0 AND valid_until >= %s
            ORDER BY
                CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1
                    WHEN 'normal' THEN 2 ELSE 3 END,
                valid_from ASC
            """,
            (garden_id, today_iso),
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT * FROM weather_alerts
            WHERE garden_id = %s
              AND dismissed = 0
              AND valid_until >= %s
              AND NOT EXISTS (
                  SELECT 1
                  FROM user_attention_item_state state
                  WHERE state.garden_id = weather_alerts.garden_id
                    AND state.user_id = %s
                    AND state.item_id = 'attn:weather:alert:' || weather_alerts.id::text
                    AND state.user_state = 'dismissed'
              )
            ORDER BY
                CASE severity WHEN 'critical' THEN 0 WHEN 'high' THEN 1
                    WHEN 'normal' THEN 2 ELSE 3 END,
                valid_from ASC
            """,
            (garden_id, today_iso, user_id),
        ).fetchall()

    return [
        _serialize_alert(row, plant_ids, owner_user_id=owner_user_id)
        for row, plant_ids in visible_weather_alert_rows(
            db, garden_id, rows, owner_user_id=owner_user_id
        )
    ]


# ── Endpoints ────────────────────────────────────────────────


@router.get("/weather/forecast")
def get_forecast(request: Request, db: DB) -> dict:
    """Get cached or fresh 7-day forecast for the active garden."""
    context = _auth_context(request)
    garden_id = _active_garden_id(context)
    lat, lng = _get_garden_location(db, garden_id)
    try:
        forecast = get_or_fetch_forecast(db, garden_id, lat, lng)
        # Cache writes are intentionally committed at the request boundary.
        db.commit()
    except Exception:
        db.rollback()
        raise
    if not forecast or "daily" not in forecast:
        return {"forecast_available": False, "daily": {}}
    return {
        "forecast_available": True,
        **forecast_without_cache_status(forecast),
        **_forecast_trust_fields(forecast),
    }


@router.get("/weather/alerts")
def get_alerts(request: Request, db: DB) -> dict:
    """List active (non-dismissed) weather alerts."""
    context = _auth_context(request)
    garden_id = _active_garden_id(context)
    alerts = _load_active_alerts(
        db,
        garden_id,
        user_id=context.user_id,
        owner_user_id=visible_owner_user_id(context),
    )
    return {"alerts": alerts, "total": len(alerts)}


@router.post("/weather/check")
def check_weather(request: Request, db: DB) -> dict:
    """Trigger weather check and alert generation."""
    context = _auth_context(request)
    garden_id = _active_garden_id(context)
    _require_write(context)
    lat, lng = _get_garden_location(db, garden_id)
    now_ms, _ = _weather_request_clock()

    try:
        result = check_weather_and_generate_alerts(db, garden_id, lat, lng)
        reconcile_weather_alert_work(
            db,
            garden_id=garden_id,
            alerts=list(result.get("alerts", [])),
            actor_user_id=context.user_id,
            now_ms=now_ms,
            replace_forecast_alerts=bool(result.get("forecast_available")),
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "forecast_available": result["forecast_available"],
        "alerts_created": result["alerts_created"],
        "alerts_skipped": result["alerts_skipped"],
    }


@router.post("/weather/alerts/{alert_id}/dismiss")
def dismiss_alert(alert_id: int, request: Request, db: DB) -> dict:
    """Dismiss a weather alert."""
    context = _auth_context(request)
    garden_id = _active_garden_id(context)
    if context.user_id is None:
        raise HTTPException(status_code=403, detail="Authentication required")

    now_ms, _ = _weather_request_clock()
    try:
        row = db.execute(
            """
            SELECT id, alert_type, valid_from
            FROM weather_alerts
            WHERE id = %s AND garden_id = %s
            FOR UPDATE
            """,
            (alert_id, garden_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Alert not found")

        set_user_attention_state(
            db,
            garden_id=garden_id,
            user_id=int(context.user_id),
            item_id=f"attn:weather:alert:{alert_id}",
            user_state="dismissed",
            now_ms=now_ms,
        )
        clear_weather_alert_notifications(
            db,
            garden_id=garden_id,
            user_id=int(context.user_id),
            alert_type=str(row["alert_type"]),
            valid_from=str(row["valid_from"]),
            now_ms=now_ms,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"status": "dismissed", "id": alert_id}


@router.get("/weather/summary")
def get_summary(request: Request, db: DB) -> dict:
    """Combined weather summary: forecast + active alerts + vulnerable plants."""
    context = _auth_context(request)
    garden_id = _active_garden_id(context)

    # Get garden location -- return graceful empty if not configured
    row = db.execute(
        "SELECT latitude, longitude FROM gardens WHERE id = %s",
        (garden_id,),
    ).fetchone()
    if not row or row["latitude"] is None or row["longitude"] is None:
        return {
            "forecast_available": False,
            "forecast_days": [],
            "alerts": [],
            "frost_vulnerable_plants": [],
            "watering_sensitive_plants": [],
            **_forecast_trust_fields(None),
        }

    # Use cached forecast only (don't trigger fetch on read)
    forecast = get_cached_forecast(
        db,
        garden_id,
        allow_stale=True,
        latitude=float(row["latitude"]),
        longitude=float(row["longitude"]),
    )
    forecast_days: list[dict] = []
    if forecast and "daily" in forecast:
        daily = forecast["daily"]
        dates = daily.get("time", [])
        temp_min = daily.get("temperature_2m_min", [])
        temp_max = daily.get("temperature_2m_max", [])
        precip_list = daily.get("precipitation_sum", [])
        precip_prob = daily.get("precipitation_probability_max", [])
        wind = daily.get("wind_speed_10m_max", [])
        for i, d in enumerate(dates):
            forecast_days.append(
                {
                    "date": d,
                    "temp_min": temp_min[i] if i < len(temp_min) else None,
                    "temp_max": temp_max[i] if i < len(temp_max) else None,
                    "precipitation": precip_list[i] if i < len(precip_list) else None,
                    "precipitation_probability": (precip_prob[i] if i < len(precip_prob) else None),
                    "wind_speed": wind[i] if i < len(wind) else None,
                }
            )

    # Active alerts
    owner_user_id = visible_owner_user_id(context)
    alerts = _load_active_alerts(
        db, garden_id, user_id=context.user_id, owner_user_id=owner_user_id
    )

    # Frost-vulnerable plants (if any frost alert active)
    frost_plants: list[dict] = []
    for alert in alerts:
        if alert["alert_type"] == "frost_warning":
            coldest = alert.get("metadata", {}).get("coldest", 0)
            frost_plants = find_frost_vulnerable_plants(
                db, garden_id, float(coldest), owner_user_id=owner_user_id
            )
            break

    # Watering-sensitive plants (if dry/rain alert active)
    watering_plants: list[dict] = []
    for alert in alerts:
        if alert["alert_type"] in ("heat_wave", "dry_spell", "rain_surplus"):
            watering_plants = find_watering_sensitive_plants(
                db, garden_id, owner_user_id=owner_user_id
            )
            break

    return {
        "forecast_available": bool(forecast_days),
        "forecast_days": forecast_days,
        "alerts": alerts,
        "frost_vulnerable_plants": frost_plants,
        "watering_sensitive_plants": watering_plants,
        **_forecast_trust_fields(forecast),
    }
