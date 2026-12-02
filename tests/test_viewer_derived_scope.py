"""Derived garden views must preserve the plant and plot owner boundary."""

import json
import os
from datetime import date, timedelta
from unittest.mock import patch

import gardenops.db as db
from gardenops.services.attention.outcomes import upsert_attention_outcome
from gardenops.services.planting_planner import _load_recent_harvest_context
from tests.base import BaseApiTest


class TestViewerDerivedScope(BaseApiTest):
    def test_viewer_sees_own_derived_data_but_not_peer_records(self) -> None:
        viewer = self._create_test_user("derived_viewer", "viewerpass", role="viewer")
        peer = self._create_test_user("derived_peer", "peerpass", role="viewer")
        conn = db.get_db()
        try:
            garden_id = int(
                conn.execute("SELECT id FROM gardens WHERE slug = 'default'").fetchone()["id"]
            )
            conn.execute(
                "UPDATE gardens SET latitude = 59.9, longitude = 10.7 WHERE id = %s",
                (garden_id,),
            )
            for plot_id, zone, owner_id in (
                ("VO1", "VO", int(viewer["id"])),
                ("VP1", "VP", int(peer["id"])),
            ):
                conn.execute(
                    "INSERT INTO plots (plot_id, zone_code, zone_name, plot_number) "
                    "VALUES (%s, %s, %s, 1)",
                    (plot_id, zone, zone),
                )
                conn.execute(
                    "INSERT INTO plot_ownership (plot_id, owner_user_id, garden_id) "
                    "VALUES (%s, %s, %s)",
                    (plot_id, owner_id, garden_id),
                )
            for plant_id, name, month, owner_id, plot_id in (
                ("PLT-VIEW-OWN", "Own rosemary", "1", int(viewer["id"]), "VO1"),
                ("PLT-VIEW-PEER", "Peer lavender", "2", int(peer["id"]), "VP1"),
            ):
                conn.execute(
                    "INSERT INTO plants "
                    "(plt_id, name, category, bloom_month, hardiness, care_watering) "
                    "VALUES (%s, %s, 'herb', %s, 'H1', 'regular')",
                    (plant_id, name, month),
                )
                conn.execute(
                    "INSERT INTO plant_ownership (plt_id, owner_user_id, garden_id) "
                    "VALUES (%s, %s, %s)",
                    (plant_id, owner_id, garden_id),
                )
                conn.execute(
                    "INSERT INTO plot_plants (plot_id, plt_id, quantity) VALUES (%s, %s, 1)",
                    (plot_id, plant_id),
                )
            today = date.today()
            for plant_id, title, alert_type in (
                ("PLT-VIEW-OWN", "Own frost warning", "frost_warning"),
                ("PLT-VIEW-PEER", "Peer heat warning", "heat_wave"),
            ):
                alert = conn.execute(
                    "INSERT INTO weather_alerts "
                    "(garden_id, alert_type, severity, title, description, valid_from, "
                    "valid_until, metadata_json, created_at_ms) "
                    "VALUES (%s, %s, 'high', %s, '', %s, %s, %s, %s) "
                    "RETURNING id",
                    (
                        garden_id,
                        alert_type,
                        title,
                        today.isoformat(),
                        (today + timedelta(days=1)).isoformat(),
                        json.dumps({"coldest": -20}),
                        db.current_timestamp_ms(),
                    ),
                ).fetchone()
                conn.execute(
                    "INSERT INTO weather_alert_plants (alert_id, plt_id) VALUES (%s, %s)",
                    (int(alert["id"]), plant_id),
                )
            mixed_alert = conn.execute(
                "INSERT INTO weather_alerts "
                "(garden_id, alert_type, severity, title, description, valid_from, "
                "valid_until, metadata_json, created_at_ms) "
                "VALUES (%s, 'rain_surplus', 'high', 'Shared rain warning', '', %s, %s, %s, %s) "
                "RETURNING id",
                (
                    garden_id,
                    today.isoformat(),
                    (today + timedelta(days=1)).isoformat(),
                    json.dumps(
                        {
                            "plant_advice": [
                                {"plt_id": "PLT-VIEW-OWN", "name": "Own rosemary"},
                                {"plt_id": "PLT-VIEW-PEER", "name": "Peer lavender"},
                            ]
                        }
                    ),
                    db.current_timestamp_ms(),
                ),
            ).fetchone()
            for plant_id in ("PLT-VIEW-OWN", "PLT-VIEW-PEER"):
                conn.execute(
                    "INSERT INTO weather_alert_plants (alert_id, plt_id) VALUES (%s, %s)",
                    (int(mixed_alert["id"]), plant_id),
                )
            now_ms = db.current_timestamp_ms()
            for plant_id, plot_id, label in (
                ("PLT-VIEW-OWN", "VO1", "Own rain outcome"),
                ("PLT-VIEW-PEER", "VP1", "Peer rain outcome"),
            ):
                upsert_attention_outcome(
                    conn,
                    garden_id=garden_id,
                    provider="weather",
                    outcome_type="watering_covered_by_rain",
                    source_type="task_generator",
                    source_id=label,
                    source_public_id=label,
                    target_type="plant",
                    target_id=plant_id,
                    title=label,
                    explanation=f"{label}: {plant_id}",
                    plant_ids=(plant_id,),
                    plot_ids=(plot_id,),
                    metadata={"plant": plant_id},
                    occurred_at_ms=now_ms,
                    expires_at_ms=now_ms + 86_400_000,
                )
            conn.commit()
        finally:
            db.return_db(conn)

        with patch.dict(
            "os.environ",
            {
                "AUTH_REQUIRED": "true",
                "AUTH_MODE": "session",
                "AUTH_API_KEY": "",
                "GARDENOPS_ATTENTION_FROZEN_DATE": today.isoformat(),
                "GARDENOPS_ATTENTION_FROZEN_NOW_MS": str(db.current_timestamp_ms()),
            },
        ):
            client, headers = self._authenticated_client("derived_viewer", "viewerpass")
            for path in (
                "/api/statistics/actions",
                "/api/statistics/reports",
                "/api/exports/seasonal-summary?format=json",
                "/api/planner/suggestions",
                "/api/planner/garden-profile",
                "/api/weather/alerts",
                "/api/weather/summary",
                "/api/attention/today",
            ):
                with self.subTest(path=path):
                    response = client.get(path, headers=headers)
                    self.assertEqual(response.status_code, 200, response.text)
                    body = response.text
                    self.assertNotIn("PLT-VIEW-PEER", body)
                    self.assertNotIn("Peer lavender", body)
                    self.assertNotIn("Peer heat warning", body)
                    self.assertNotIn("Peer rain outcome", body)
                    self.assertNotIn("VP1", body)
            actions = client.get("/api/statistics/actions", headers=headers).json()
            attention = client.get("/api/attention/today", headers=headers).json()
            self.assertIn("Own frost warning", json.dumps(attention))
            self.assertIn("Own rain outcome", json.dumps(attention))
            self.assertIn(
                "PLT-VIEW-OWN",
                [item["plt_id"] for item in actions["no_year_plants"]],
            )
            report = client.get("/api/statistics/reports", headers=headers).json()
            self.assertEqual([zone["zone_code"] for zone in report["available_zones"]], ["VO"])
            alerts = client.get("/api/weather/alerts", headers=headers).json()["alerts"]
            self.assertEqual(
                [alert["title"] for alert in alerts],
                ["Own frost warning", "Shared rain warning"],
            )
            self.assertEqual(
                alerts[1]["metadata"]["plant_advice"],
                [{"plt_id": "PLT-VIEW-OWN", "name": "Own rosemary"}],
            )
            self._create_test_user("derived_editor", "editorpass", role="editor")
            editor_client, editor_headers = self._authenticated_client(
                "derived_editor", "editorpass"
            )
            editor_alerts = editor_client.get("/api/weather/alerts", headers=editor_headers)
            self.assertEqual(editor_alerts.status_code, 200, editor_alerts.text)
            mixed_for_editor = next(
                alert
                for alert in editor_alerts.json()["alerts"]
                if alert["title"] == "Shared rain warning"
            )
            self.assertEqual(len(mixed_for_editor["metadata"]["plant_advice"]), 2)
            editor_attention = editor_client.get("/api/attention/today", headers=editor_headers)
            self.assertEqual(editor_attention.status_code, 200, editor_attention.text)
            self.assertIn("Peer lavender", editor_attention.text)
            self.assertIn("Peer heat warning", editor_attention.text)
            companions = client.get(
                "/api/planner/companions?plot_id=VO1&plt_id=PLT-VIEW-PEER",
                headers=headers,
            )
            self.assertEqual(companions.status_code, 200)
            self.assertEqual(companions.json(), {"companions": [], "conflicts": []})

    def test_planner_owner_joins_stay_within_active_garden(self) -> None:
        viewer = self._create_test_user("cross_garden_viewer", "viewerpass", role="viewer")
        peer = self._create_test_user("cross_garden_peer", "peerpass", role="viewer")
        self._create_test_user("cross_garden_editor", "editorpass", role="editor")
        conn = db.get_db()
        try:
            garden_id = int(
                conn.execute("SELECT id FROM gardens WHERE slug = 'default'").fetchone()["id"]
            )
            other_garden = conn.execute(
                "INSERT INTO gardens (slug, name) VALUES (%s, 'Other garden') RETURNING id",
                (f"cross-garden-{os.urandom(4).hex()}",),
            ).fetchone()
            other_garden_id = int(other_garden["id"])
            conn.execute(
                "INSERT INTO garden_memberships (garden_id, user_id, role) "
                "VALUES (%s, %s, 'viewer')",
                (other_garden_id, int(viewer["id"])),
            )
            for plot_id in ("CROSS-PEER", "CROSS-OWN"):
                conn.execute(
                    "INSERT INTO plots (plot_id, zone_code, zone_name, plot_number) "
                    "VALUES (%s, 'CR', 'Cross garden', 1)",
                    (plot_id,),
                )
                conn.execute(
                    "INSERT INTO plot_ownership (plot_id, owner_user_id, garden_id) "
                    "VALUES (%s, %s, %s)",
                    (plot_id, int(viewer["id"]), garden_id),
                )
            for plant_id, category, owner_id, plot_id in (
                ("CROSS-OWN-PLANT", "trær", int(viewer["id"]), "CROSS-OWN"),
                ("CROSS-PEER-ONE", "trær", int(peer["id"]), "CROSS-PEER"),
                ("CROSS-PEER-TWO", "trær", int(peer["id"]), "CROSS-PEER"),
            ):
                conn.execute(
                    "INSERT INTO plants (plt_id, name, category) VALUES (%s, %s, %s)",
                    (plant_id, plant_id, category),
                )
                conn.execute(
                    "INSERT INTO plant_ownership (plt_id, owner_user_id, garden_id) "
                    "VALUES (%s, %s, %s)",
                    (plant_id, owner_id, garden_id),
                )
                conn.execute(
                    "INSERT INTO plot_plants (plot_id, plt_id, quantity) VALUES (%s, %s, 1)",
                    (plot_id, plant_id),
                )
                if owner_id == int(peer["id"]):
                    conn.execute(
                        "INSERT INTO plant_ownership (plt_id, owner_user_id, garden_id) "
                        "VALUES (%s, %s, %s)",
                        (plant_id, int(viewer["id"]), other_garden_id),
                    )
            entry = conn.execute(
                "INSERT INTO harvest_entries "
                "(public_id, garden_id, occurred_on, quantity, unit, quality, notes, "
                "actor_user_id, created_at_ms, updated_at_ms) "
                "VALUES ('hrv_cross_garden', %s, %s, 1, 'kg', 'good', '', NULL, %s, %s) "
                "RETURNING id",
                (
                    garden_id,
                    date.today().isoformat(),
                    db.current_timestamp_ms(),
                    db.current_timestamp_ms(),
                ),
            ).fetchone()
            conn.execute(
                "INSERT INTO harvest_entry_plants (entry_id, plt_id) VALUES (%s, %s)",
                (int(entry["id"]), "CROSS-PEER-ONE"),
            )
            conn.execute(
                "INSERT INTO harvest_entry_plots (entry_id, plot_id) VALUES (%s, %s)",
                (int(entry["id"]), "CROSS-PEER"),
            )
            conn.commit()
            self.assertEqual(
                _load_recent_harvest_context(
                    conn, garden_id, ["CROSS-PEER"], owner_user_id=int(viewer["id"])
                ),
                {},
            )
            self.assertEqual(
                _load_recent_harvest_context(conn, garden_id, ["CROSS-PEER"])["CROSS-PEER"][
                    "plant_name"
                ],
                "CROSS-PEER-ONE",
            )
        finally:
            db.return_db(conn)

        with patch.dict(
            "os.environ", {"AUTH_REQUIRED": "true", "AUTH_MODE": "session", "AUTH_API_KEY": ""}
        ):
            client, headers = self._authenticated_client(
                "cross_garden_viewer", "viewerpass", garden_id=garden_id
            )
            profile = client.get("/api/planner/garden-profile", headers=headers)
            self.assertEqual(profile.status_code, 200, profile.text)
            self.assertEqual(profile.json()["planted_plots"], 1)
            suggestions = client.get("/api/planner/suggestions", headers=headers)
            self.assertEqual(suggestions.status_code, 200, suggestions.text)
            self.assertIn("CROSS-PEER", [p["plot_id"] for p in suggestions.json()["plots"]])
            companions = client.get(
                "/api/planner/companions?plot_id=CROSS-PEER&plt_id=CROSS-OWN-PLANT",
                headers=headers,
            )
            self.assertEqual(companions.status_code, 200, companions.text)
            self.assertEqual(companions.json(), {"companions": [], "conflicts": []})
            editor_client, editor_headers = self._authenticated_client(
                "cross_garden_editor", "editorpass", garden_id=garden_id
            )
            editor_profile = editor_client.get(
                "/api/planner/garden-profile", headers=editor_headers
            )
            self.assertEqual(editor_profile.status_code, 200, editor_profile.text)
            self.assertEqual(editor_profile.json()["planted_plots"], 2)
            editor_companions = editor_client.get(
                "/api/planner/companions?plot_id=CROSS-PEER&plt_id=CROSS-OWN-PLANT",
                headers=editor_headers,
            )
            self.assertEqual(editor_companions.status_code, 200, editor_companions.text)
            self.assertEqual(len(editor_companions.json()["conflicts"]), 1)
