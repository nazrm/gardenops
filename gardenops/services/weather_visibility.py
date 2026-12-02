"""Owner scope for plant details embedded in garden weather alerts."""

from __future__ import annotations

from typing import Any

from gardenops.db import DbConn


def visible_weather_alert_rows(
    db: DbConn,
    garden_id: int,
    rows: list[dict[str, Any]],
    *,
    owner_user_id: int | None,
) -> list[tuple[dict[str, Any], list[str]]]:
    """Keep a viewer's own linked alerts and unlinked garden-wide alerts."""
    plant_ids_by_alert: dict[int, list[str]] = {int(row["id"]): [] for row in rows}
    linked_count_by_alert: dict[int, int] = dict.fromkeys(plant_ids_by_alert, 0)
    if plant_ids_by_alert:
        plant_rows = db.execute(
            """
            SELECT wap.alert_id, wap.plt_id, po.owner_user_id
            FROM weather_alert_plants wap
            LEFT JOIN plant_ownership po ON po.plt_id = wap.plt_id
              AND po.garden_id = %s
            WHERE wap.alert_id = ANY(%s)
            ORDER BY wap.alert_id ASC, wap.plt_id ASC
            """,
            (garden_id, list(plant_ids_by_alert)),
        ).fetchall()
        for plant_row in plant_rows:
            alert_id = int(plant_row["alert_id"])
            linked_count_by_alert[alert_id] += 1
            if owner_user_id is None or plant_row["owner_user_id"] == owner_user_id:
                plant_ids_by_alert[alert_id].append(str(plant_row["plt_id"]))

    return [
        (row, plant_ids_by_alert[int(row["id"])])
        for row in rows
        if owner_user_id is None
        or linked_count_by_alert[int(row["id"])] == 0
        or plant_ids_by_alert[int(row["id"])]
    ]


def visible_weather_alert_metadata(
    metadata: dict[str, Any], plant_ids: list[str], *, owner_user_id: int | None
) -> dict[str, Any]:
    """Remove other owners' plant advice without changing shared forecast data."""
    if owner_user_id is None or "plant_advice" not in metadata:
        return metadata
    visible_ids = set(plant_ids)
    advice = metadata["plant_advice"]
    return {
        **metadata,
        "plant_advice": [
            item
            for item in advice
            if isinstance(item, dict) and str(item.get("plt_id", "")) in visible_ids
        ]
        if isinstance(advice, list)
        else [],
    }
