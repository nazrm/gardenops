#!/usr/bin/env python3
"""Seed and inspect the disposable complete-journey database."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

from psycopg import sql

from gardenops.db import close_pool, current_timestamp_ms, executemany, get_db, return_db
from gardenops.routers.map_objects import snapshot_map_objects
from gardenops.security import generate_passkey_user_handle, hash_password

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
PHASE_TWO_ORACLE_PATH = (
    REPOSITORY_ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_two_oracle.json"
)
PHASE_THREE_ORACLE_PATH = (
    REPOSITORY_ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_three_oracle.json"
)
PHASE_FOUR_ORACLE_PATH = (
    REPOSITORY_ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_four_oracle.json"
)
PHASE_FIVE_ORACLE_PATH = (
    REPOSITORY_ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_five_oracle.json"
)
PHASE_SIX_ORACLE_PATH = (
    REPOSITORY_ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_six_oracle.json"
)
PHASE_SEVEN_ORACLE_PATH = (
    REPOSITORY_ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_seven_oracle.json"
)


def _load_phase_two_oracle() -> tuple[dict[str, Any], str]:
    try:
        raw = PHASE_TWO_ORACLE_PATH.read_bytes()
        payload = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Complete journey Phase 2 oracle is unavailable or invalid") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != 1:
        raise RuntimeError("Complete journey Phase 2 oracle schema is unsupported")
    phase_two = payload.get("phase_two")
    if not isinstance(phase_two, dict) or not isinstance(phase_two.get("fixture"), dict):
        raise RuntimeError("Complete journey Phase 2 oracle fixture contract is missing")
    return payload, sha256(raw).hexdigest()


PHASE_TWO_ORACLE, PHASE_TWO_ORACLE_SHA256 = _load_phase_two_oracle()
PHASE_TWO_ORACLE_FIXTURE = PHASE_TWO_ORACLE["phase_two"]["fixture"]


def _load_phase_three_oracle() -> tuple[dict[str, Any], str]:
    try:
        raw = PHASE_THREE_ORACLE_PATH.read_bytes()
        payload = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Complete journey Phase 3 oracle is unavailable or invalid") from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != 2:
        raise RuntimeError("Complete journey Phase 3 oracle schema is unsupported")
    phase_three = payload.get("phase_three")
    if (
        not isinstance(phase_three, dict)
        or not isinstance(phase_three.get("fixture"), dict)
        or not isinstance(phase_three.get("profile_boundaries"), dict)
        or not isinstance(phase_three.get("whole_table_mutation_accounting"), dict)
    ):
        raise RuntimeError("Complete journey Phase 3 oracle fixture contract is missing")
    return payload, sha256(raw).hexdigest()


PHASE_THREE_ORACLE, PHASE_THREE_ORACLE_SHA256 = _load_phase_three_oracle()
PHASE_THREE_ORACLE_FIXTURE = PHASE_THREE_ORACLE["phase_three"]["fixture"]


def _load_phase_four_oracle() -> tuple[dict[str, Any], str]:
    try:
        raw = PHASE_FOUR_ORACLE_PATH.read_bytes()
        payload = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Complete journey Phase 4 oracle is unavailable or invalid") from exc
    phase_four = payload.get("phase_four") if isinstance(payload, dict) else None
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != 1
        or not isinstance(phase_four, dict)
        or not isinstance(phase_four.get("fixture"), dict)
        or not isinstance(phase_four.get("database_boundaries"), dict)
        or not isinstance(phase_four.get("support"), dict)
    ):
        raise RuntimeError("Complete journey Phase 4 oracle fixture contract is missing")
    return payload, sha256(raw).hexdigest()


PHASE_FOUR_ORACLE, PHASE_FOUR_ORACLE_SHA256 = _load_phase_four_oracle()
PHASE_FOUR_ORACLE_FIXTURE = PHASE_FOUR_ORACLE["phase_four"]["fixture"]


def _load_phase_five_oracle() -> tuple[dict[str, Any], str]:
    try:
        raw = PHASE_FIVE_ORACLE_PATH.read_bytes()
        payload = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Complete journey Phase 5 oracle is unavailable or invalid") from exc
    phase_five = payload.get("phase_five") if isinstance(payload, dict) else None
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != 2
        or not isinstance(phase_five, dict)
        or not isinstance(phase_five.get("fixture"), dict)
        or not isinstance(phase_five.get("database_boundaries"), dict)
        or not isinstance(phase_five.get("auth_state"), dict)
        or not isinstance(phase_five.get("challenge_projection"), dict)
        or not isinstance(phase_five.get("audit_scope"), dict)
        or not isinstance(phase_five.get("support"), dict)
    ):
        raise RuntimeError("Complete journey Phase 5 oracle fixture contract is missing")
    return payload, sha256(raw).hexdigest()


PHASE_FIVE_ORACLE, PHASE_FIVE_ORACLE_SHA256 = _load_phase_five_oracle()
PHASE_FIVE_ORACLE_FIXTURE = PHASE_FIVE_ORACLE["phase_five"]["fixture"]


def _load_phase_six_oracle() -> tuple[dict[str, Any], str]:
    try:
        raw = PHASE_SIX_ORACLE_PATH.read_bytes()
        payload = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Complete journey Phase 6 oracle is unavailable or invalid") from exc
    phase_six = payload.get("phase_six") if isinstance(payload, dict) else None
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != 1
        or not isinstance(phase_six, dict)
        or not isinstance(phase_six.get("fixture"), dict)
        or not isinstance(phase_six.get("browser_contract"), dict)
        or not isinstance(phase_six.get("database_boundaries"), dict)
        or not isinstance(phase_six.get("support"), dict)
    ):
        raise RuntimeError("Complete journey Phase 6 oracle contract is missing")
    return payload, sha256(raw).hexdigest()


PHASE_SIX_ORACLE, PHASE_SIX_ORACLE_SHA256 = _load_phase_six_oracle()


def _load_phase_seven_oracle() -> tuple[dict[str, Any], str]:
    try:
        raw = PHASE_SEVEN_ORACLE_PATH.read_bytes()
        payload = json.loads(raw)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError("Complete journey Phase 7 oracle is unavailable or invalid") from exc
    phase_seven = payload.get("phase_seven") if isinstance(payload, dict) else None
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != 1
        or not isinstance(phase_seven, dict)
        or not isinstance(phase_seven.get("fixture"), dict)
        or not isinstance(phase_seven.get("browser_contract"), dict)
        or not isinstance(phase_seven.get("database_boundaries"), dict)
        or not isinstance(phase_seven.get("support"), dict)
        or not isinstance(phase_seven["fixture"].get("weather"), dict)
        or not isinstance(phase_seven["fixture"]["weather"].get("stale_age_ms"), int)
        or int(phase_seven["fixture"]["weather"]["stale_age_ms"]) <= 0
    ):
        raise RuntimeError("Complete journey Phase 7 oracle contract is missing")
    return payload, sha256(raw).hexdigest()


PHASE_SEVEN_ORACLE, PHASE_SEVEN_ORACLE_SHA256 = _load_phase_seven_oracle()

ADMIN_USERNAME = os.environ.get(
    "GARDENOPS_COMPLETE_JOURNEYS_E2E_USERNAME", "complete_journeys_e2e_admin"
)
ADMIN_PASSWORD = os.environ.get(
    "GARDENOPS_COMPLETE_JOURNEYS_E2E_PASSWORD",
    "CompleteJourneysE2E!Passphrase2026",
)
EDITOR_LOGIN = ("complete_journeys_e2e_editor", "CompleteJourneysEditorE2E!Passphrase2026")
VIEWER_LOGIN = ("complete_journeys_e2e_viewer", "CompleteJourneysViewerE2E!Passphrase2026")
ONBOARDING_LOGIN = (
    "complete_journeys_e2e_onboarding",
    "CompleteJourneysOnboardingE2E!Passphrase2026",
)
MOBILE_ONBOARDING_LOGIN = (
    "complete_journeys_e2e_onboarding_mobile",
    "CompleteJourneysMobileOnboardingE2E!Passphrase2026",
)
PHASE_FIVE_INVITEE_LOGIN = (
    str(PHASE_FIVE_ORACLE_FIXTURE["invitee_username"]),
    "CompleteJourneysPhaseFiveInvitee!Passphrase2026",
)
PHASE_FIVE_VIEWER_INVITEE_LOGIN = (
    str(PHASE_FIVE_ORACLE_FIXTURE["viewer_invitee_username"]),
    "CompleteJourneysPhaseFiveViewer!Passphrase2026",
)

PHASE_ONE_LARGE_GARDEN_SLUG = "complete-journeys-phase-one-large"
PHASE_ONE_LARGE_GARDEN_NAME = "Complete Journeys Large Garden"
SCALE_PROFILE_NOW_MS = 1_783_857_600_000
SCALE_PROFILE_PREFIX = "complete-journeys-scale-"
SCALE_PROFILE_TABLES = (
    "gardens",
    "garden_memberships",
    "plots",
    "plot_ownership",
    "plants",
    "plant_ownership",
    "plot_plants",
    "garden_tasks",
    "garden_task_plants",
    "garden_task_plots",
    "garden_journal_entries",
    "garden_journal_entry_plants",
    "garden_issues",
    "garden_issue_plants",
    "media_assets",
    "media_links",
    "notification_events",
    "harvest_entries",
    "harvest_entry_plants",
    "weather_cache",
    "indoor_assignments",
    "inventory_items",
    "inventory_transactions",
    "user_saved_views",
)
SCALE_PROFILE_SPECS: dict[str, tuple[dict[str, Any], ...]] = {
    "small": (
        {
            "slug": f"{SCALE_PROFILE_PREFIX}small",
            "name": "Complete Journeys Scale Small",
            "plants": 24,
            "plots": 12,
            "tasks": 18,
            "journal": 12,
            "issues": 4,
            "media": 6,
            "notifications": 12,
            "harvest": 4,
            "weather": 4,
            "inventory": 12,
            "ledger_per_item": 3,
        },
    ),
    "large": (
        {
            "slug": f"{SCALE_PROFILE_PREFIX}large",
            "name": "Complete Journeys Scale Large",
            "plants": 900,
            "plots": 600,
            "tasks": 900,
            "journal": 300,
            "issues": 150,
            "media": 450,
            "notifications": 900,
            "harvest": 300,
            "weather": 30,
            "inventory": 300,
            "ledger_per_item": 6,
        },
    ),
    "history-heavy": (
        {
            "slug": f"{SCALE_PROFILE_PREFIX}history-heavy",
            "name": "Complete Journeys Scale History Heavy",
            "plants": 120,
            "plots": 60,
            "tasks": 2000,
            "journal": 1000,
            "issues": 300,
            "media": 120,
            "notifications": 240,
            "harvest": 600,
            "weather": 300,
            "inventory": 240,
            "ledger_per_item": 10,
        },
    ),
    "multi-garden": tuple(
        {
            "slug": f"{SCALE_PROFILE_PREFIX}multi-{index:02d}",
            "name": "Complete Journeys Shared Garden",
            "plants": 60,
            "plots": 40,
            "tasks": 120,
            "journal": 24,
            "issues": 8,
            "media": 12,
            "notifications": 36,
            "harvest": 12,
            "weather": 12,
            "inventory": 30,
            "ledger_per_item": 4,
        }
        for index in range(1, 5)
    ),
}
PHASE_ONE_INDOOR_PLOT_ID = "COMPLETE-PHASE-ONE-INDOOR"
PHASE_ONE_INDOOR_PLANT_ID = "COMPLETE-PHASE-ONE-BASIL"
PHASE_ONE_INDOOR_PLANT_NAME = "Complete Phase One Indoor Basil"
PHASE_ONE_BETA_INDOOR_PLOT_ID = "COMPLETE-PHASE-ONE-BETA-INDOOR"
PHASE_ONE_BETA_INDOOR_ROOM_LABEL = "Beta greenhouse shelf"
PHASE_ONE_VIEWER_GARDENS = {
    "alpha": {
        "latin": "Mentha spicata",
        "plant_id": "COMPLETE-P1-VIEWER-ALPHA-PLANT",
        "plant_name": "Complete Phase One Viewer Alpha Mint",
        "plot_id": "COMPLETE-P1-VIEWER-ALPHA-PLOT",
    },
    "beta": {
        "latin": "Salvia officinalis",
        "plant_id": "COMPLETE-P1-VIEWER-BETA-PLANT",
        "plant_name": "Complete Phase One Viewer Beta Sage",
        "plot_id": "COMPLETE-P1-VIEWER-BETA-PLOT",
    },
}
PHASE_ONE_MAP_UNIT_ID = "mapunit_complete_phase_one_alpha_bench"
PHASE_ONE_MAP_UNIT_NAME = "Complete Phase One Basil Bench"
PHASE_ONE_CANONICAL_CONTAINER_ID = "CONT-2fb4ad001b29a50d80e91cd3fb24908b"
PHASE_ONE_SAVED_VIEW_LABEL = "Complete Phase One Basil View"
PHASE_ONE_MOBILE_SNAPSHOT_NAME = "Complete Phase One Mobile Action Snapshot"
PHASE_ONE_BROWSER_PLANT_ID = "PLT-001"
PHASE_ONE_BROWSER_SAVED_VIEW_LABEL = "Phase 1 Browser Plant View"
PHASE_ONE_QUICK_ACTION_NOTE = "Phase 1 mobile quick action"
PHASE_ONE_QUICK_ACTION_QUANTITY = 1.0
PHASE_ONE_QUICK_ACTION_UNIT = "kg"
PHASE_ONE_QUICK_ACTION_QUALITY = "good"
PHASE_ONE_DESKTOP_ONBOARDING_GARDEN_NAME = "Phase 1 Onboarding Garden"
PHASE_ONE_MOBILE_ONBOARDING_GARDEN_NAME = "Phase 1 Mobile Onboarding Garden"
PHASE_ONE_DESKTOP_ONBOARDING_GARDEN_SLUG = "complete-journeys-e2e-onboarding-s-garden"
PHASE_ONE_MOBILE_ONBOARDING_GARDEN_SLUG = "complete-journeys-e2e-onboarding-mobile-s-garden"
PHASE_ONE_ONBOARDING_DEFAULT_GARDEN_NAME = "Default Garden"
PHASE_ONE_ONBOARDING_DEFAULT_GARDEN_SLUG = "default"
PHASE_ONE_ONBOARDING_ADDRESS = "Phase 1 onboarding address"
PHASE_ONE_ONBOARDING_GRID_COLS = 12
PHASE_ONE_ONBOARDING_GRID_ROWS = 12
PHASE_ONE_ONBOARDING_HOUSE = {
    "col": 2,
    "grid_cols": PHASE_ONE_ONBOARDING_GRID_COLS,
    "grid_rows": PHASE_ONE_ONBOARDING_GRID_ROWS,
    "height": 3,
    "north_degrees": 0,
    "row": 2,
    "width": 3,
}
PHASE_ONE_ONBOARDING_LATITUDE = 59.91
PHASE_ONE_ONBOARDING_LONGITUDE = 10.75
PHASE_TWO_NOW_MS = 1_783_857_600_000
PHASE_TWO_DATE = str(PHASE_TWO_ORACLE_FIXTURE["date"])
PHASE_TWO_MANUAL_DATE = "2026-07-18"
PHASE_TWO_SNOOZE_CORRECTION_DUE_DATE = "2026-07-12"
PHASE_TWO_SNOOZE_CORRECTION_DEFAULT_DATE = "2026-07-19"
PHASE_TWO_OFFLINE_SNOOZE_DATE = "2026-07-13"
PHASE_TWO_OFFLINE_RESCHEDULE_DATE = "2026-07-20"
PHASE_TWO_ALPHA_PLOT_ID = "COMPLETE-P2-ALPHA-BED"
PHASE_TWO_BETA_PLOT_ID = "COMPLETE-P2-BETA-BED"
PHASE_TWO_CALENDAR_PUBLIC_ID = str(PHASE_TWO_ORACLE_FIXTURE["calendar"]["event_public_id"])
PHASE_TWO_CALENDAR_EVENT_ON = str(PHASE_TWO_ORACLE_FIXTURE["calendar"]["seeded_event_on"])
PHASE_TWO_CALENDAR_DESCRIPTION = str(PHASE_TWO_ORACLE_FIXTURE["calendar"]["seeded_description"])
PHASE_TWO_NOTIFICATION_PUBLIC_ID = "note_complete_p2_admin"
PHASE_TWO_DELIVERY_ELIGIBLE_NOTIFICATION_PUBLIC_ID = str(
    PHASE_TWO_ORACLE_FIXTURE["preference_delivery"]["eligible"]["public_id"]
)
PHASE_TWO_DELIVERY_INELIGIBLE_NOTIFICATION_PUBLIC_ID = str(
    PHASE_TWO_ORACLE_FIXTURE["preference_delivery"]["ineligible"]["public_id"]
)
PHASE_TWO_DELIVERY_ELIGIBLE_ISSUE_PUBLIC_ID = str(
    PHASE_TWO_ORACLE_FIXTURE["preference_delivery"]["eligible"]["issue_public_id"]
)
PHASE_TWO_DELIVERY_INELIGIBLE_ISSUE_PUBLIC_ID = str(
    PHASE_TWO_ORACLE_FIXTURE["preference_delivery"]["ineligible"]["issue_public_id"]
)
PHASE_TWO_DELIVERY_ELIGIBLE_TITLE = str(
    PHASE_TWO_ORACLE_FIXTURE["preference_delivery"]["eligible"]["title"]
)
PHASE_TWO_DELIVERY_ELIGIBLE_BODY = str(
    PHASE_TWO_ORACLE_FIXTURE["preference_delivery"]["eligible"]["body"]
)
PHASE_TWO_DELIVERY_INELIGIBLE_TITLE = str(
    PHASE_TWO_ORACLE_FIXTURE["preference_delivery"]["ineligible"]["title"]
)
PHASE_TWO_DELIVERY_INELIGIBLE_BODY = str(
    PHASE_TWO_ORACLE_FIXTURE["preference_delivery"]["ineligible"]["body"]
)
PHASE_TWO_TASKS = {
    "bloom_desktop": "tsk_complete_p2_bloom_desktop",
    "fertilize_grouped": "tsk_complete_p2_fertilize_grouped",
    "snooze_correction": "tsk_complete_p2_snooze_correction",
    "prune_desktop": "tsk_complete_p2_prune_desktop",
    "batch_a": "tsk_complete_p2_batch_a",
    "batch_b": "tsk_complete_p2_batch_b",
    "bloom_mobile": "tsk_complete_p2_bloom_mobile",
    "fertilize_mobile": "tsk_complete_p2_fertilize_mobile",
    "editor_prune": "tsk_complete_p2_editor_prune",
    "editor_offline": "tsk_complete_p2_editor_offline",
    "viewer_read_only": "tsk_complete_p2_viewer_read_only",
    "plot_drawer": "tsk_complete_p2_plot_drawer",
    "stale_generated_water": "tsk_complete_p2_stale_generated_water",
    "stale_manual_water": "tsk_complete_p2_stale_manual_water",
    "rain_outdoor": "tsk_complete_p2_rain_outdoor",
    "rain_indoor": "tsk_complete_p2_rain_indoor",
    "rain_unplaced": "tsk_complete_p2_rain_unplaced",
}
PHASE_EIGHT_COMPLETION_TASK_PUBLIC_ID = "tsk_complete_p8_completion_validation"
PHASE_EIGHT_COMPLETION_TASK_TITLE = "Fertilize Phase 8 accessibility pair"
PHASE_TWO_PLANTS = {
    "bloom_desktop": ("COMPLETE-P2-BLOOM-DESKTOP", "Phase 2 Desktop Astrantia", "H5"),
    "fertilize_a": ("COMPLETE-P2-FERT-A", "Phase 2 Fertilize A", "H5"),
    "fertilize_b": ("COMPLETE-P2-FERT-B", "Phase 2 Fertilize B", "H5"),
    "snooze_correction": ("COMPLETE-P2-SNOOZE-CORRECTION", "Phase 2 Correction Aster", "H5"),
    "prune_desktop": ("COMPLETE-P2-PRUNE-DESKTOP", "Phase 2 Desktop Rose", "H5"),
    "batch_a": ("COMPLETE-P2-BATCH-A", "Phase 2 Batch Thyme", "H5"),
    "batch_b": ("COMPLETE-P2-BATCH-B", "Phase 2 Batch Sage", "H5"),
    "bloom_mobile": ("COMPLETE-P2-BLOOM-MOBILE", "Phase 2 Mobile Campanula", "H5"),
    "fertilize_mobile": ("COMPLETE-P2-FERT-MOBILE", "Phase 2 Mobile Tomato", "H1"),
    "editor_prune": ("COMPLETE-P2-EDITOR-PRUNE", "Phase 2 Editor Currant", "H5"),
    "editor_offline": ("COMPLETE-P2-EDITOR-OFFLINE", "Phase 2 Offline Parsley", "H5"),
    "viewer_read_only": ("COMPLETE-P2-VIEWER", "Phase 2 Viewer Lavender", "H5"),
    "plot_drawer": ("COMPLETE-P2-PLOT-DRAWER", "Phase 2 Plot Drawer Chive", "H5"),
    "stale_generated_water": ("COMPLETE-P2-STALE-WATER", "Phase 2 Stale Water Mint", "H5"),
    "stale_manual_water": ("COMPLETE-P2-MANUAL-WATER", "Phase 2 Manual Water Mint", "H5"),
    "rain_outdoor": ("COMPLETE-P2-RAIN-OUTDOOR", "Phase 2 Rain Outdoor Basil", "H1"),
    "rain_indoor": ("COMPLETE-P2-RAIN-INDOOR", "Phase 2 Rain Indoor Basil", "H1"),
    "rain_unplaced": ("COMPLETE-P2-RAIN-UNPLACED", "Phase 2 Rain Unplaced Basil", "H1"),
}
PHASE_TWO_MAINTENANCE_EXPECTATIONS = PHASE_TWO_ORACLE["phase_two"]["maintenance"]
PHASE_THREE_DATE = str(PHASE_THREE_ORACLE_FIXTURE["date"])
PHASE_THREE_BLOOM_EDIT_DATE = str(PHASE_THREE_ORACLE_FIXTURE["bloom_edit_date"])


def _frozen_attention_clock() -> dict[str, Any]:
    frozen_date = os.environ.get("GARDENOPS_ATTENTION_FROZEN_DATE", "").strip()
    frozen_now_ms = os.environ.get("GARDENOPS_ATTENTION_FROZEN_NOW_MS", "").strip()
    if not frozen_date or not frozen_now_ms:
        raise RuntimeError("Complete journey E2E requires a frozen attention clock")
    try:
        expected_date = date.fromisoformat(frozen_date)
        now_ms = int(frozen_now_ms)
        observed_date = datetime.fromtimestamp(now_ms / 1000, tz=UTC).date()
    except (OSError, OverflowError, ValueError) as exc:
        raise RuntimeError("Complete journey attention clock is invalid") from exc
    if now_ms <= 0 or observed_date != expected_date:
        raise RuntimeError("Complete journey attention clock date and timestamp must agree")
    return {"attention_date": frozen_date, "attention_now_ms": now_ms}


def _git_state() -> dict[str, Any]:
    status = subprocess.run(
        ["git", "status", "--porcelain=v1", "--untracked-files=all"],
        capture_output=True,
        check=True,
        cwd=REPOSITORY_ROOT,
    ).stdout
    index_diff = subprocess.run(
        ["git", "diff", "--no-ext-diff", "--binary", "--cached", "HEAD"],
        capture_output=True,
        check=True,
        cwd=REPOSITORY_ROOT,
    ).stdout
    worktree_diff = subprocess.run(
        ["git", "diff", "--no-ext-diff", "--binary", "HEAD"],
        capture_output=True,
        check=True,
        cwd=REPOSITORY_ROOT,
    ).stdout
    untracked_paths = subprocess.run(
        ["git", "ls-files", "--others", "--exclude-standard", "-z"],
        capture_output=True,
        check=True,
        cwd=REPOSITORY_ROOT,
    ).stdout.split(b"\0")
    fingerprint = sha256()
    for value in (status, index_diff, worktree_diff):
        fingerprint.update(value)
        fingerprint.update(b"\0")
    for relative_path in sorted(path for path in untracked_paths if path):
        candidate = REPOSITORY_ROOT / os.fsdecode(relative_path)
        fingerprint.update(relative_path)
        fingerprint.update(b"\0")
        try:
            candidate_stat = candidate.lstat()
            if stat.S_ISREG(candidate_stat.st_mode):
                kind = b"file"
                content = candidate.read_bytes()
            elif stat.S_ISLNK(candidate_stat.st_mode):
                kind = b"symlink"
                content = os.fsencode(os.readlink(candidate))
            else:
                kind = b"other"
                content = b""
        except OSError:
            kind = b"missing"
            content = b""
        fingerprint.update(kind)
        fingerprint.update(b"\0")
        fingerprint.update(content)
        fingerprint.update(b"\0")
    return {
        "dirty": bool(status.strip()),
        "sha": subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            check=True,
            text=True,
            cwd=REPOSITORY_ROOT,
        ).stdout.strip(),
        "worktree_fingerprint": fingerprint.hexdigest(),
    }


def _require_expected_head() -> str:
    expected = os.environ.get("GARDENOPS_COMPLETE_JOURNEYS_E2E_EXPECTED_HEAD", "").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", expected):
        raise RuntimeError(
            "Complete journey E2E requires a 40-character review-gated expected HEAD"
        )
    observed = subprocess.run(
        ["git", "rev-parse", "--verify", "HEAD"],
        capture_output=True,
        check=True,
        text=True,
        cwd=REPOSITORY_ROOT,
    ).stdout.strip()
    if observed != expected:
        raise RuntimeError(
            f"Complete journey review-gated HEAD mismatch: expected {expected}, found {observed}"
        )
    return expected


def _assert_phase_two_oracle_seed_contract() -> None:
    fixture = PHASE_TWO_ORACLE_FIXTURE
    calendar = fixture["calendar"]
    if {
        "event_public_id": PHASE_TWO_CALENDAR_PUBLIC_ID,
        "seeded_description": PHASE_TWO_CALENDAR_DESCRIPTION,
        "seeded_event_on": PHASE_TWO_CALENDAR_EVENT_ON,
        "seeded_title": "Phase 2 seeded calendar event",
    } != calendar:
        raise RuntimeError("Complete journey Phase 2 calendar seed diverged from its oracle")
    expected_alpha = {
        str(item["id"]): str(item["name"]) for item in fixture.get("maintenance_alpha_plants", [])
    }
    observed_alpha = {
        plant_id: name
        for plant_id, name, _hardiness in PHASE_TWO_PLANTS.values()
        if plant_id in expected_alpha
    }
    if observed_alpha != expected_alpha:
        raise RuntimeError("Complete journey Phase 2 maintenance plants diverged from its oracle")
    if not isinstance(PHASE_TWO_MAINTENANCE_EXPECTATIONS, dict):
        raise RuntimeError("Complete journey Phase 2 maintenance oracle is invalid")


def _require_child_environment() -> None:
    if os.environ.get("GARDENOPS_COMPLETE_JOURNEYS_E2E_CHILD") != "1":
        raise RuntimeError("Complete journey E2E must run as the disposable runner child")
    _require_expected_head()
    if os.environ.get("APP_ENV") != "test":
        raise RuntimeError("Complete journey E2E requires APP_ENV=test")
    if os.environ.get("AUTH_REQUIRED") != "true" or os.environ.get("AUTH_MODE") != "session":
        raise RuntimeError("Complete journey E2E requires session authentication")
    if os.environ.get("GARDENOPS_COMPLETE_JOURNEYS_E2E_ALLOW_TRUNCATE") != "1":
        raise RuntimeError("Complete journey E2E truncation guard is required")
    required = (
        "DATABASE_URL",
        "GARDENOPS_DISPOSABLE_POSTGRES_URL",
        "GARDENOPS_DISPOSABLE_POSTGRES_MARKER",
        "GARDENOPS_DISPOSABLE_POSTGRES_SYSTEM_IDENTIFIER",
    )
    if any(not os.environ.get(name) for name in required):
        raise RuntimeError("Complete journey E2E requires runner-issued disposable evidence")
    if os.environ["DATABASE_URL"] != os.environ["GARDENOPS_DISPOSABLE_POSTGRES_URL"]:
        raise RuntimeError("Complete journey DATABASE_URL must match the runner-issued URL")
    system_identifier = os.environ["GARDENOPS_DISPOSABLE_POSTGRES_SYSTEM_IDENTIFIER"]
    marker = os.environ["GARDENOPS_DISPOSABLE_POSTGRES_MARKER"]
    if not system_identifier.isdecimal() or not marker.startswith(f"{system_identifier}."):
        raise RuntimeError("Complete journey disposable marker is not bound to the runner cluster")
    if os.environ.get("PYTHON_DOTENV_DISABLED") != "1":
        raise RuntimeError("Complete journey E2E must disable dotenv loading")
    _frozen_attention_clock()
    _assert_phase_two_oracle_seed_contract()


def _configure_reused_seed_guard() -> None:
    os.environ["GARDENOPS_ALLOW_DESTRUCTIVE_E2E"] = "1"
    os.environ["GARDENOPS_OPTIMIZATION_JOURNEYS_E2E_ALLOW_TRUNCATE"] = "1"
    os.environ["GARDENOPS_OPTIMIZATION_JOURNEYS_E2E_USERNAME"] = ADMIN_USERNAME
    os.environ["GARDENOPS_OPTIMIZATION_JOURNEYS_E2E_PASSWORD"] = ADMIN_PASSWORD


def _insert_user(
    conn,
    *,
    username: str,
    password: str,
    role: str,
    subscription_tier: str = "home",
) -> int:
    row = conn.execute(
        """
        INSERT INTO auth_users (
            username, password_hash, password_auth_disabled, passkey_user_handle,
            role, is_active, must_change_password, subscription_tier
        )
        VALUES (%s, %s, 0, %s, %s, 1, 0, %s)
        RETURNING id
        """,
        (
            username,
            hash_password(password),
            generate_passkey_user_handle(),
            role,
            subscription_tier,
        ),
    ).fetchone()
    if not row:
        raise RuntimeError(f"Complete journey E2E failed to create {role} user")
    return int(row["id"])


def _seed_viewer_owned_garden_content(
    conn,
    *,
    garden_id: int,
    key: str,
    viewer_id: int,
) -> None:
    spec = PHASE_ONE_VIEWER_GARDENS[key]
    conn.execute(
        """
        INSERT INTO plots (
            plot_id, garden_id, zone_code, zone_name, plot_number,
            grid_row, grid_col, sub_zone, notes, color
        )
        VALUES (%s, %s, 'V', 'Viewer verification', 1, 9, 10, %s,
                'Disposable Phase 1 viewer-owned fixture', '#5f8c74')
        """,
        (spec["plot_id"], garden_id, spec["plant_name"]),
    )
    conn.execute(
        "INSERT INTO plot_ownership (plot_id, owner_user_id, garden_id) VALUES (%s, %s, %s)",
        (spec["plot_id"], viewer_id, garden_id),
    )
    conn.execute(
        """
        INSERT INTO plants (
            plt_id, name, latin, category, bloom_month, color, hardiness,
            height_cm, light, link, care_watering, care_soil, care_planting,
            care_maintenance, care_notes, year_planted, seen_growing, seen_growing_date
        )
        VALUES (%s, %s, %s, 'herb', 'July', '#75a16a', 'H5', 45,
                'part sun', '', 'keep evenly moist', 'moist fertile soil',
                'contain vigorous roots', 'harvest regularly',
                'Disposable Phase 1 viewer-owned fixture', '2026', 1, '2026-07-01')
        """,
        (spec["plant_id"], spec["plant_name"], spec["latin"]),
    )
    conn.execute(
        "INSERT INTO plant_ownership (plt_id, owner_user_id, garden_id) VALUES (%s, %s, %s)",
        (spec["plant_id"], viewer_id, garden_id),
    )
    conn.execute(
        """
        INSERT INTO plot_plants (
            plot_id, plt_id, quantity, seen_growing, seen_growing_date, room_label
        )
        VALUES (%s, %s, 1, 1, '2026-07-01', '')
        """,
        (spec["plot_id"], spec["plant_id"]),
    )


def _add_role_fixtures(
    conn,
    *,
    garden_ids: list[int],
    viewer_garden_ids: dict[str, int],
) -> None:
    editor_id = _insert_user(
        conn,
        username=EDITOR_LOGIN[0],
        password=EDITOR_LOGIN[1],
        role="editor",
        subscription_tier="pro",
    )
    viewer_id = _insert_user(
        conn,
        username=VIEWER_LOGIN[0],
        password=VIEWER_LOGIN[1],
        role="viewer",
        subscription_tier="pro",
    )
    for garden_id in garden_ids:
        for user_id, role in ((editor_id, "editor"), (viewer_id, "viewer")):
            conn.execute(
                "INSERT INTO garden_memberships (garden_id, user_id, role) VALUES (%s, %s, %s)",
                (garden_id, user_id, role),
            )
    if set(viewer_garden_ids) != set(PHASE_ONE_VIEWER_GARDENS):
        raise RuntimeError("Complete journey viewer garden fixtures are incomplete")
    for key, garden_id in viewer_garden_ids.items():
        _seed_viewer_owned_garden_content(
            conn,
            garden_id=garden_id,
            key=key,
            viewer_id=viewer_id,
        )


def _seed_phase_one_fixtures(conn, optimization_seed: Any) -> None:
    """Add deterministic Phase 1 records after the reusable base seed."""
    admin = conn.execute(
        "SELECT id FROM auth_users WHERE username = %s", (ADMIN_USERNAME,)
    ).fetchone()
    alpha = conn.execute(
        "SELECT id FROM gardens WHERE slug = %s", (optimization_seed.GARDEN_A_SLUG,)
    ).fetchone()
    beta = conn.execute(
        "SELECT id FROM gardens WHERE slug = %s", (optimization_seed.GARDEN_B_SLUG,)
    ).fetchone()
    if not admin or not alpha or not beta:
        raise RuntimeError("Complete journey Phase 1 base fixtures are missing")
    admin_id = int(admin["id"])
    alpha_id = int(alpha["id"])
    beta_id = int(beta["id"])

    _insert_user(conn, username=ONBOARDING_LOGIN[0], password=ONBOARDING_LOGIN[1], role="editor")
    _insert_user(
        conn,
        username=MOBILE_ONBOARDING_LOGIN[0],
        password=MOBILE_ONBOARDING_LOGIN[1],
        role="editor",
    )
    large = conn.execute(
        """
        INSERT INTO gardens (
            slug, name, grid_rows, grid_cols, latitude, longitude, address,
            onboarding_complete, owner_user_id
        )
        VALUES (%s, %s, 48, 64, 59.9139, 10.7522, 'Disposable Phase 1 fixture', 1, %s)
        RETURNING id
        """,
        (PHASE_ONE_LARGE_GARDEN_SLUG, PHASE_ONE_LARGE_GARDEN_NAME, admin_id),
    ).fetchone()
    if not large:
        raise RuntimeError("Failed to create Complete journey Phase 1 large garden")
    large_id = int(large["id"])
    conn.execute(
        "INSERT INTO garden_memberships (garden_id, user_id, role) VALUES (%s, %s, 'admin')",
        (large_id, admin_id),
    )
    conn.execute(
        """
        INSERT INTO layout_state (
            garden_id, house_row, house_col, house_width, house_height,
            north_degrees, grid_rows, grid_cols
        )
        VALUES (%s, 2, 2, 5, 4, 18, 48, 64)
        """,
        (large_id,),
    )
    conn.execute(
        """
        INSERT INTO plots (
            plot_id, garden_id, zone_code, zone_name, plot_number,
            grid_row, grid_col, sub_zone, notes, color, plot_kind, environment
        )
        VALUES (%s, %s, 'I', 'Indoor growing', 1, NULL, NULL, 'Greenhouse shelf',
                'Disposable Phase 1 indoor fixture', '#6f91a6', 'indoor', 'indoor')
        """,
        (PHASE_ONE_INDOOR_PLOT_ID, alpha_id),
    )
    conn.execute(
        "INSERT INTO plot_ownership (plot_id, owner_user_id, garden_id) VALUES (%s, %s, %s)",
        (PHASE_ONE_INDOOR_PLOT_ID, admin_id, alpha_id),
    )
    conn.execute(
        """
        INSERT INTO plots (
            plot_id, garden_id, zone_code, zone_name, plot_number,
            grid_row, grid_col, sub_zone, notes, color, plot_kind, environment
        )
        VALUES (%s, %s, 'I', 'Indoor growing', 1, NULL, NULL, %s,
                'Disposable Phase 1 Beta indoor fixture', '#8796ad', 'indoor', 'indoor')
        """,
        (PHASE_ONE_BETA_INDOOR_PLOT_ID, beta_id, PHASE_ONE_BETA_INDOOR_ROOM_LABEL),
    )
    conn.execute(
        "INSERT INTO plot_ownership (plot_id, owner_user_id, garden_id) VALUES (%s, %s, %s)",
        (PHASE_ONE_BETA_INDOOR_PLOT_ID, admin_id, beta_id),
    )
    conn.execute(
        """
        INSERT INTO plot_plants (
            plot_id, plt_id, quantity, seen_growing, seen_growing_date, room_label
        )
        VALUES (%s, %s, 1, 1, '2026-07-01', %s)
        """,
        (
            PHASE_ONE_BETA_INDOOR_PLOT_ID,
            optimization_seed._GARDEN_SPECS[1]["plant_id"],
            PHASE_ONE_BETA_INDOOR_ROOM_LABEL,
        ),
    )
    conn.execute(
        """
        INSERT INTO plants (
            plt_id, name, latin, category, bloom_month, color, hardiness,
            height_cm, light, link, care_watering, care_soil, care_planting,
            care_maintenance, care_notes, year_planted, seen_growing, seen_growing_date
        )
        VALUES (%s, %s, 'Ocimum basilicum', 'herb', 'July', '#7aa65d', 'H5', 35,
                'bright light', '', 'keep evenly moist', 'light potting mix',
                'pinch after six leaves', 'harvest often', 'Disposable Phase 1 indoor fixture',
                '2026', 1, '2026-07-01')
        """,
        (PHASE_ONE_INDOOR_PLANT_ID, PHASE_ONE_INDOOR_PLANT_NAME),
    )
    conn.execute(
        "INSERT INTO plant_ownership (plt_id, owner_user_id, garden_id) VALUES (%s, %s, %s)",
        (PHASE_ONE_INDOOR_PLANT_ID, admin_id, alpha_id),
    )
    conn.execute(
        """
        INSERT INTO plot_plants (
            plot_id, plt_id, quantity, seen_growing, seen_growing_date, room_label
        )
        VALUES (%s, %s, 3, 1, '2026-07-01', 'Greenhouse shelf')
        """,
        (PHASE_ONE_INDOOR_PLOT_ID, PHASE_ONE_INDOOR_PLANT_ID),
    )
    map_object = conn.execute(
        "SELECT id FROM garden_map_objects WHERE public_id = %s AND garden_id = %s",
        (optimization_seed._GARDEN_SPECS[0]["object_id"], alpha_id),
    ).fetchone()
    if not map_object:
        raise RuntimeError("Complete journey Phase 1 Alpha map object is missing")
    now_ms = 1_783_483_200_000
    conn.execute(
        """
        INSERT INTO garden_map_object_units (
            public_id, garden_id, map_object_id, unit_type, name, shape_type,
            geometry_json, style_json, sort_order, created_at_ms, updated_at_ms
        )
        VALUES (%s, %s, %s, 'planter', %s, 'rectangle', %s, %s, 1, %s, %s)
        """,
        (
            PHASE_ONE_MAP_UNIT_ID,
            alpha_id,
            int(map_object["id"]),
            PHASE_ONE_MAP_UNIT_NAME,
            json.dumps({"x": 1, "y": 1, "width": 2, "height": 1}, sort_keys=True),
            json.dumps({"color": "#b7c98a"}, sort_keys=True),
            now_ms,
            now_ms,
        ),
    )
    conn.execute(
        """
        INSERT INTO plots (
            plot_id, garden_id, zone_code, zone_name, plot_number,
            grid_row, grid_col, plot_kind, display_name, container_type,
            parent_map_object_id, container_position_x,
            container_position_y, environment
        )
        VALUES (%s, %s, 'C', 'Containers', 0, NULL, NULL, 'container',
                %s, 'planter', %s, 0, 0, 'covered')
        """,
        (
            PHASE_ONE_CANONICAL_CONTAINER_ID,
            alpha_id,
            PHASE_ONE_MAP_UNIT_NAME,
            int(map_object["id"]),
        ),
    )
    conn.execute(
        "INSERT INTO plot_ownership (plot_id, owner_user_id, garden_id) VALUES (%s, %s, %s)",
        (PHASE_ONE_CANONICAL_CONTAINER_ID, admin_id, alpha_id),
    )
    conn.execute(
        """
        INSERT INTO user_saved_views (
            user_id, garden_id, view_type, label, filter_json, is_preset, sort_order,
            created_at_ms, updated_at_ms
        )
        VALUES (%s, %s, 'plants', %s, %s, 0, 1, %s, %s)
        """,
        (
            admin_id,
            alpha_id,
            PHASE_ONE_SAVED_VIEW_LABEL,
            json.dumps({"q": "Complete Phase One"}, sort_keys=True),
            now_ms,
            now_ms,
        ),
    )


def _seed_phase_two_task(
    conn,
    *,
    public_id: str,
    garden_id: int,
    actor_user_id: int,
    task_type: str,
    title: str,
    plant_ids: tuple[str, ...],
    plot_ids: tuple[str, ...],
    due_on: str = PHASE_TWO_DATE,
    rule_source: str = "",
    window_start_on: str | None = None,
    window_end_on: str | None = None,
) -> None:
    row = conn.execute(
        """
        INSERT INTO garden_tasks (
            public_id, garden_id, task_type, title, description, status, severity,
            due_on, snoozed_until, rule_source, metadata_json, created_by_user_id,
            completed_by_user_id, completed_at_ms, created_at_ms, updated_at_ms,
            window_start_on, window_end_on, window_kind
        )
        VALUES (
            %s, %s, %s, %s, %s, 'pending', 'normal',
            %s, NULL, %s, %s, %s,
            NULL, NULL, %s, %s, %s, %s,
            %s
        )
        RETURNING id
        """,
        (
            public_id,
            garden_id,
            task_type,
            title,
            f"Deterministic Phase 2 task fixture for {title}.",
            due_on,
            rule_source,
            json.dumps({"fixture": "complete_journeys_phase_2"}, sort_keys=True),
            actor_user_id,
            PHASE_TWO_NOW_MS,
            PHASE_TWO_NOW_MS,
            window_start_on,
            window_end_on,
            "recommended" if window_start_on is not None else None,
        ),
    ).fetchone()
    if not row:
        raise RuntimeError(f"Failed to create Complete journey Phase 2 task {public_id}")
    task_id = int(row["id"])
    for plant_id in plant_ids:
        conn.execute(
            "INSERT INTO garden_task_plants (task_id, plt_id) VALUES (%s, %s)",
            (task_id, plant_id),
        )
    for plot_id in plot_ids:
        conn.execute(
            "INSERT INTO garden_task_plots (task_id, plot_id) VALUES (%s, %s)",
            (task_id, plot_id),
        )


def _reset_phase_two_weather_cache(
    conn,
    *,
    alpha_id: int,
    beta_id: int,
) -> dict[str, Any]:
    """Restore deterministic forecasts after earlier journeys invalidate the cache."""
    alpha_forecast = {
        "daily": {
            "time": [
                "2026-07-12",
                "2026-07-13",
                "2026-07-14",
                "2026-07-15",
                "2026-07-16",
                "2026-07-17",
                "2026-07-18",
            ],
            "temperature_2m_min": [-3.0, 12.0, 13.0, 14.0, 13.0, 12.0, 11.0],
            "temperature_2m_max": [20.0, 31.0, 32.0, 33.0, 24.0, 23.0, 22.0],
            "precipitation_sum": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
            "precipitation_probability_max": [0, 0, 0, 0, 0, 0, 0],
            "wind_speed_10m_max": [3.0, 3.0, 4.0, 4.0, 3.0, 2.0, 2.0],
        }
    }
    beta_forecast = {
        "daily": {
            "time": [
                "2026-07-12",
                "2026-07-13",
                "2026-07-14",
                "2026-07-15",
                "2026-07-16",
                "2026-07-17",
                "2026-07-18",
            ],
            "temperature_2m_min": [11.0, 12.0, 12.0, 13.0, 13.0, 12.0, 11.0],
            "temperature_2m_max": [18.0, 19.0, 20.0, 20.0, 19.0, 18.0, 18.0],
            "precipitation_sum": [6.0, 5.0, 5.0, 0.0, 0.0, 0.0, 0.0],
            "precipitation_probability_max": [90, 85, 80, 10, 10, 10, 10],
            "wind_speed_10m_max": [5.0, 5.0, 4.0, 3.0, 3.0, 2.0, 2.0],
        }
    }
    garden_ids = sorted([alpha_id, beta_id])
    location_rows = conn.execute(
        """
        SELECT id, latitude, longitude
        FROM gardens
        WHERE id = ANY(%s)
        """,
        (garden_ids,),
    ).fetchall()
    locations = {
        int(row["id"]): (float(row["latitude"]), float(row["longitude"]))
        for row in location_rows
        if row["latitude"] is not None and row["longitude"] is not None
    }
    if set(locations) != set(garden_ids):
        raise RuntimeError("Complete journey Phase 2 weather gardens need configured locations")

    for garden_id, forecast in (
        (alpha_id, alpha_forecast),
        (beta_id, beta_forecast),
    ):
        latitude, longitude = locations[garden_id]
        rows = conn.execute(
            "SELECT id FROM weather_cache WHERE garden_id = %s ORDER BY id",
            (garden_id,),
        ).fetchall()
        forecast_json = json.dumps(forecast, sort_keys=True)
        if len(rows) == 1:
            conn.execute(
                """
                UPDATE weather_cache
                SET fetched_at_ms = %s, forecast_json = %s, latitude = %s, longitude = %s
                WHERE id = %s
                """,
                (PHASE_TWO_NOW_MS, forecast_json, latitude, longitude, int(rows[0]["id"])),
            )
        else:
            conn.execute("DELETE FROM weather_cache WHERE garden_id = %s", (garden_id,))
            conn.execute(
                """
                INSERT INTO weather_cache (
                    garden_id, fetched_at_ms, forecast_json, latitude, longitude
                )
                VALUES (%s, %s, %s, %s, %s)
                """,
                (garden_id, PHASE_TWO_NOW_MS, forecast_json, latitude, longitude),
            )
    return {
        "fetched_at_ms": PHASE_TWO_NOW_MS,
        "garden_ids": garden_ids,
        "weather_cache_rows": 2,
    }


def _prepare_phase_seven_weather(conn, optimization_seed: Any) -> dict[str, Any]:
    """Age the selected garden forecast immediately before Phase 7 browser proof."""
    weather_fixture = PHASE_SEVEN_ORACLE["phase_seven"]["fixture"]["weather"]
    stale_age_ms = int(weather_fixture["stale_age_ms"])
    row = conn.execute(
        "SELECT id FROM gardens WHERE slug = %s",
        (optimization_seed.GARDEN_A_SLUG,),
    ).fetchone()
    if row is None:
        raise RuntimeError("Complete journey Phase 7 garden is missing")
    garden_id = int(row["id"])
    fetched_at_ms = PHASE_TWO_NOW_MS - stale_age_ms
    updated = conn.execute(
        "UPDATE weather_cache SET fetched_at_ms = %s WHERE garden_id = %s",
        (fetched_at_ms, garden_id),
    )
    if updated.rowcount != 1:
        raise RuntimeError("Complete journey Phase 7 weather cache is incomplete")
    conn.commit()
    return {
        "fetched_at_ms": fetched_at_ms,
        "garden_id": garden_id,
        "stale_age_ms": stale_age_ms,
    }


def _seed_phase_two_fixtures(conn, optimization_seed: Any) -> None:
    """Add deterministic daily-attention fixtures after role memberships exist."""
    users = {
        str(row["username"]): int(row["id"])
        for row in conn.execute(
            "SELECT id, username FROM auth_users WHERE username = ANY(%s)",
            ([ADMIN_USERNAME, EDITOR_LOGIN[0], VIEWER_LOGIN[0]],),
        ).fetchall()
    }
    gardens = {
        str(row["slug"]): int(row["id"])
        for row in conn.execute(
            "SELECT id, slug FROM gardens WHERE slug = ANY(%s)",
            ([optimization_seed.GARDEN_A_SLUG, optimization_seed.GARDEN_B_SLUG],),
        ).fetchall()
    }
    if len(users) != 3 or len(gardens) != 2:
        raise RuntimeError("Complete journey Phase 2 users or gardens are missing")
    admin_id = users[ADMIN_USERNAME]
    viewer_id = users[VIEWER_LOGIN[0]]
    alpha_id = gardens[optimization_seed.GARDEN_A_SLUG]
    beta_id = gardens[optimization_seed.GARDEN_B_SLUG]

    for plot_id, garden_id, zone_name in (
        (PHASE_TWO_ALPHA_PLOT_ID, alpha_id, "Phase 2 daily work"),
        (PHASE_TWO_BETA_PLOT_ID, beta_id, "Phase 2 rain work"),
    ):
        conn.execute(
            """
            INSERT INTO plots (
                plot_id, garden_id, zone_code, zone_name, plot_number,
                grid_row, grid_col, sub_zone, notes, color
            )
            VALUES (%s, %s, 'P2', %s, 1, 11, 11, '',
                    'Disposable Phase 2 attention fixture', '#5f8c74')
            """,
            (plot_id, garden_id, zone_name),
        )
        conn.execute(
            "INSERT INTO plot_ownership (plot_id, owner_user_id, garden_id) VALUES (%s, %s, %s)",
            (plot_id, admin_id, garden_id),
        )

    alpha_plant_keys = {
        "bloom_desktop",
        "fertilize_a",
        "fertilize_b",
        "snooze_correction",
        "prune_desktop",
        "batch_a",
        "batch_b",
        "bloom_mobile",
        "fertilize_mobile",
        "editor_prune",
        "editor_offline",
        "viewer_read_only",
        "plot_drawer",
        "stale_generated_water",
        "stale_manual_water",
    }
    for key, (plant_id, name, hardiness) in PHASE_TWO_PLANTS.items():
        garden_id = alpha_id if key in alpha_plant_keys else beta_id
        owner_id = viewer_id if key in {"viewer_read_only", "rain_outdoor"} else admin_id
        conn.execute(
            """
            INSERT INTO plants (
                plt_id, name, latin, category, bloom_month, color, hardiness,
                height_cm, light, link, care_watering, care_soil, care_planting,
                care_maintenance, care_notes, year_planted, seen_growing,
                seen_growing_date
            )
            VALUES (%s, %s, '', 'perennial', 'July', '#6f936f', %s, 60,
                    'part sun', '', 'water regularly', '', '', '',
                    'Disposable Phase 2 attention fixture', '2026', 1, '2026-07-01')
            """,
            (plant_id, name, hardiness),
        )
        conn.execute(
            "INSERT INTO plant_ownership (plt_id, owner_user_id, garden_id) VALUES (%s, %s, %s)",
            (plant_id, owner_id, garden_id),
        )

    for key in sorted(alpha_plant_keys):
        plant_id = PHASE_TWO_PLANTS[key][0]
        conn.execute(
            """
            INSERT INTO plot_plants (
                plot_id, plt_id, quantity, seen_growing, seen_growing_date, room_label
            )
            VALUES (%s, %s, 1, 1, '2026-07-01', '')
            """,
            (PHASE_TWO_ALPHA_PLOT_ID, plant_id),
        )
    conn.execute(
        """
        INSERT INTO plot_plants (
            plot_id, plt_id, quantity, seen_growing, seen_growing_date, room_label
        )
        VALUES (%s, %s, 1, 1, '2026-07-01', '')
        """,
        (PHASE_TWO_BETA_PLOT_ID, PHASE_TWO_PLANTS["rain_outdoor"][0]),
    )
    conn.execute(
        """
        INSERT INTO plot_plants (
            plot_id, plt_id, quantity, seen_growing, seen_growing_date, room_label
        )
        VALUES (%s, %s, 1, 1, '2026-07-01', %s)
        """,
        (
            PHASE_ONE_BETA_INDOOR_PLOT_ID,
            PHASE_TWO_PLANTS["rain_indoor"][0],
            PHASE_ONE_BETA_INDOOR_ROOM_LABEL,
        ),
    )

    alpha_tasks = (
        (
            "bloom_desktop",
            "observe_bloom",
            "Observe bloom: Phase 2 Desktop Astrantia",
            ("bloom_desktop",),
        ),
        (
            "fertilize_grouped",
            "fertilize",
            "Fertilize Phase 2 pair",
            ("fertilize_a", "fertilize_b"),
        ),
        ("prune_desktop", "prune", "Prune Phase 2 Desktop Rose", ("prune_desktop",)),
        ("batch_a", "deadhead", "Deadhead Phase 2 Batch Thyme", ("batch_a",)),
        ("batch_b", "deadhead", "Deadhead Phase 2 Batch Sage", ("batch_b",)),
        (
            "bloom_mobile",
            "observe_bloom",
            "Observe bloom: Phase 2 Mobile Campanula",
            ("bloom_mobile",),
        ),
        ("fertilize_mobile", "fertilize", "Fertilize Phase 2 Mobile Tomato", ("fertilize_mobile",)),
        ("editor_prune", "prune", "Prune Phase 2 Editor Currant", ("editor_prune",)),
        ("editor_offline", "deadhead", "Deadhead Phase 2 Offline Parsley", ("editor_offline",)),
        ("viewer_read_only", "prune", "Prune Phase 2 Viewer Lavender", ("viewer_read_only",)),
        ("plot_drawer", "deadhead", "Deadhead Phase 2 Plot Drawer Chive", ("plot_drawer",)),
    )
    for task_key, task_type, title, plant_keys in alpha_tasks:
        window_end = "2026-07-14" if task_type == "prune" else None
        _seed_phase_two_task(
            conn,
            public_id=PHASE_TWO_TASKS[task_key],
            garden_id=alpha_id,
            actor_user_id=admin_id,
            task_type=task_type,
            title=title,
            plant_ids=tuple(PHASE_TWO_PLANTS[key][0] for key in plant_keys),
            plot_ids=(PHASE_TWO_ALPHA_PLOT_ID,),
            window_start_on=PHASE_TWO_DATE if window_end else None,
            window_end_on=window_end,
        )

    _seed_phase_two_task(
        conn,
        public_id=PHASE_EIGHT_COMPLETION_TASK_PUBLIC_ID,
        garden_id=alpha_id,
        actor_user_id=admin_id,
        task_type="fertilize",
        title=PHASE_EIGHT_COMPLETION_TASK_TITLE,
        plant_ids=(
            PHASE_TWO_PLANTS["fertilize_a"][0],
            PHASE_TWO_PLANTS["fertilize_b"][0],
        ),
        plot_ids=(PHASE_TWO_ALPHA_PLOT_ID,),
    )

    # This task is outside the maintenance upcoming window. It isolates the immediate
    # one-week snooze plus transient Change date correction path from later offline actions.
    _seed_phase_two_task(
        conn,
        public_id=PHASE_TWO_TASKS["snooze_correction"],
        garden_id=alpha_id,
        actor_user_id=admin_id,
        task_type="fertilize",
        title="Fertilize Phase 2 correction aster",
        plant_ids=(PHASE_TWO_PLANTS["snooze_correction"][0],),
        plot_ids=(PHASE_TWO_ALPHA_PLOT_ID,),
        due_on=PHASE_TWO_SNOOZE_CORRECTION_DUE_DATE,
    )

    _seed_phase_two_task(
        conn,
        public_id=PHASE_TWO_TASKS["stale_generated_water"],
        garden_id=alpha_id,
        actor_user_id=admin_id,
        task_type="water",
        title="Water Phase 2 stale generated mint",
        plant_ids=(PHASE_TWO_PLANTS["stale_generated_water"][0],),
        plot_ids=(PHASE_TWO_ALPHA_PLOT_ID,),
        due_on="2026-06-20",
        rule_source="water:COMPLETE-P2-STALE-WATER:2026-06-20",
    )
    _seed_phase_two_task(
        conn,
        public_id=PHASE_TWO_TASKS["stale_manual_water"],
        garden_id=alpha_id,
        actor_user_id=admin_id,
        task_type="water",
        title="Water Phase 2 manual overdue mint",
        plant_ids=(PHASE_TWO_PLANTS["stale_manual_water"][0],),
        plot_ids=(PHASE_TWO_ALPHA_PLOT_ID,),
        due_on="2026-06-20",
    )
    for task_key, plant_key, plot_ids in (
        ("rain_outdoor", "rain_outdoor", (PHASE_TWO_BETA_PLOT_ID,)),
        ("rain_indoor", "rain_indoor", (PHASE_ONE_BETA_INDOOR_PLOT_ID,)),
        ("rain_unplaced", "rain_unplaced", ()),
    ):
        plant_id, name, _hardiness = PHASE_TWO_PLANTS[plant_key]
        _seed_phase_two_task(
            conn,
            public_id=PHASE_TWO_TASKS[task_key],
            garden_id=beta_id,
            actor_user_id=admin_id,
            task_type="water",
            title=f"Water {name}",
            plant_ids=(plant_id,),
            plot_ids=plot_ids,
            rule_source=f"water:{plant_id}:{PHASE_TWO_DATE}",
        )

    event = conn.execute(
        """
        INSERT INTO garden_calendar_events (
            public_id, garden_id, title, description, event_on,
            created_by_user_id, updated_by_user_id, created_at_ms, updated_at_ms
        )
        VALUES (%s, %s, 'Phase 2 seeded calendar event', %s, %s,
                %s, %s, %s, %s)
        RETURNING id
        """,
        (
            PHASE_TWO_CALENDAR_PUBLIC_ID,
            alpha_id,
            PHASE_TWO_CALENDAR_DESCRIPTION,
            PHASE_TWO_CALENDAR_EVENT_ON,
            admin_id,
            admin_id,
            PHASE_TWO_NOW_MS,
            PHASE_TWO_NOW_MS,
        ),
    ).fetchone()
    if not event:
        raise RuntimeError("Failed to create Complete journey Phase 2 calendar event")
    conn.execute(
        "INSERT INTO garden_calendar_event_plants (event_id, plt_id) VALUES (%s, %s)",
        (int(event["id"]), PHASE_TWO_PLANTS["bloom_desktop"][0]),
    )
    conn.execute(
        "INSERT INTO garden_calendar_event_plots (event_id, plot_id) VALUES (%s, %s)",
        (int(event["id"]), PHASE_TWO_ALPHA_PLOT_ID),
    )

    for username, user_id in users.items():
        conn.execute(
            """
            INSERT INTO user_notification_preferences (
                user_id, in_app_enabled, email_enabled, email_address, digest_frequency,
                quiet_hours_json, task_due_enabled, task_overdue_enabled, rules_json,
                created_at_ms, updated_at_ms
            )
            VALUES (%s, 1, %s, %s, 'daily', %s, 1, 1, '{}', %s, %s)
            """,
            (
                user_id,
                0,
                "complete-phase-2@example.invalid" if username == ADMIN_USERNAME else "",
                json.dumps({"start": "22:15", "end": "07:45"}, sort_keys=True),
                PHASE_TWO_NOW_MS,
                PHASE_TWO_NOW_MS,
            ),
        )
        conn.execute(
            """
            INSERT INTO user_attention_preferences (
                user_id, preset, rules_json, quiet_hours_json, show_no_action_history,
                metadata_json, created_at_ms, updated_at_ms
            )
            VALUES (%s, 'balanced', '{}', %s, 1, '{}', %s, %s)
            """,
            (
                user_id,
                json.dumps(
                    {
                        "digest": {
                            "enabled": True,
                            "start": "22:15",
                            "end": "07:45",
                        }
                    },
                    sort_keys=True,
                ),
                PHASE_TWO_NOW_MS,
                PHASE_TWO_NOW_MS,
            ),
        )

    for public_id, garden_id, user_id, notification_type, title, body in (
        (
            PHASE_TWO_NOTIFICATION_PUBLIC_ID,
            alpha_id,
            admin_id,
            "issue_created",
            "Phase 2 attention conflict",
            "Alpha phase 2 scoped notification.",
        ),
        (
            "note_complete_p2_beta_conflict",
            beta_id,
            admin_id,
            "issue_created",
            "Phase 2 attention conflict",
            "Beta phase 2 scoped notification.",
        ),
        (
            "note_complete_p2_editor",
            alpha_id,
            users[EDITOR_LOGIN[0]],
            "system",
            "Phase 2 editor reminder",
            "Editor phase 2 scoped notification.",
        ),
    ):
        conn.execute(
            """
            INSERT INTO notification_events (
                public_id, garden_id, user_id, notification_type, notification_subtype,
                severity, title, body, target_type, target_id, metadata_json,
                dismissed, created_at_ms, expires_at_ms
            )
            VALUES (%s, %s, %s, %s, NULL, 'normal', %s,
                    %s, 'system', %s,
                    '{}', 0, %s, %s)
            """,
            (
                public_id,
                garden_id,
                user_id,
                notification_type,
                title,
                body,
                public_id,
                PHASE_TWO_NOW_MS,
                PHASE_TWO_NOW_MS + 604_800_000,
            ),
        )

    _reset_phase_two_weather_cache(conn, alpha_id=alpha_id, beta_id=beta_id)


def _phase_one_fixture_state(conn, optimization_seed: Any) -> dict[str, Any]:
    alpha = conn.execute(
        "SELECT id FROM gardens WHERE slug = %s", (optimization_seed.GARDEN_A_SLUG,)
    ).fetchone()
    beta = conn.execute(
        "SELECT id FROM gardens WHERE slug = %s", (optimization_seed.GARDEN_B_SLUG,)
    ).fetchone()
    large = conn.execute(
        "SELECT id, name FROM gardens WHERE slug = %s", (PHASE_ONE_LARGE_GARDEN_SLUG,)
    ).fetchone()
    snapshot = conn.execute(
        "SELECT COUNT(*) AS count FROM layout_snapshots WHERE name = %s",
        (PHASE_ONE_MOBILE_SNAPSHOT_NAME,),
    ).fetchone()
    if not alpha or not beta or not large:
        raise RuntimeError("Complete journey Phase 1 base gardens are missing")
    alpha_id = int(alpha["id"])

    def viewer_payload(key: str, garden_id: int) -> dict[str, Any]:
        spec = PHASE_ONE_VIEWER_GARDENS[key]
        row = conn.execute(
            """
            SELECT plot_value.plot_id, plant_value.plt_id, plant_value.name
            FROM plots plot_value
            JOIN plot_ownership plot_owner
              ON plot_owner.plot_id = plot_value.plot_id
             AND plot_owner.garden_id = plot_value.garden_id
            JOIN auth_users owner ON owner.id = plot_owner.owner_user_id
            JOIN plot_plants assignment ON assignment.plot_id = plot_value.plot_id
            JOIN plants plant_value ON plant_value.plt_id = assignment.plt_id
            JOIN plant_ownership plant_owner
              ON plant_owner.plt_id = plant_value.plt_id
             AND plant_owner.garden_id = plot_value.garden_id
             AND plant_owner.owner_user_id = owner.id
            WHERE plot_value.garden_id = %s
              AND plot_value.plot_id = %s
              AND plant_value.plt_id = %s
              AND owner.username = %s
            """,
            (garden_id, spec["plot_id"], spec["plant_id"], VIEWER_LOGIN[0]),
        ).fetchone()
        if not row:
            raise RuntimeError(f"Complete journey viewer {key} content is missing")
        return {
            "garden_id": garden_id,
            "plant_id": str(row["plt_id"]),
            "plant_name": str(row["name"]),
            "plot_id": str(row["plot_id"]),
            "owner_username": VIEWER_LOGIN[0],
        }

    return {
        "indoor": {
            "garden_id": alpha_id,
            "plant_id": PHASE_ONE_INDOOR_PLANT_ID,
            "plant_name": PHASE_ONE_INDOOR_PLANT_NAME,
            "plot_id": PHASE_ONE_INDOOR_PLOT_ID,
            "quantity": 3,
            "room_label": "Greenhouse shelf",
            "seen_growing": True,
            "seen_growing_date": "2026-07-01",
            "owner_username": ADMIN_USERNAME,
        },
        "large_garden": {
            "id": int(large["id"]),
            "name": str(large["name"]),
            "slug": PHASE_ONE_LARGE_GARDEN_SLUG,
        },
        "map_unit": {
            "garden_id": alpha_id,
            "name": PHASE_ONE_MAP_UNIT_NAME,
            "public_id": PHASE_ONE_MAP_UNIT_ID,
        },
        "canonical_container": {
            "archived_at_ms": None,
            "color": None,
            "container_type": "planter",
            "container_position_x": 0,
            "container_position_y": 0,
            "display_name": PHASE_ONE_MAP_UNIT_NAME,
            "environment": "covered",
            "garden_id": alpha_id,
            "grid_col": None,
            "grid_row": None,
            "notes": "",
            "owner_username": ADMIN_USERNAME,
            "parent_object_public_id": optimization_seed._GARDEN_SPECS[0]["object_id"],
            "plot_id": PHASE_ONE_CANONICAL_CONTAINER_ID,
            "plot_kind": "container",
            "plot_number": 0,
            "sub_zone": "",
            "zone_code": "C",
            "zone_name": "Containers",
        },
        "mobile_snapshot": {
            "count": int(snapshot["count"] if snapshot else 0),
            "garden_id": alpha_id,
            "name": PHASE_ONE_MOBILE_SNAPSHOT_NAME,
            "owner_username": ADMIN_USERNAME,
        },
        "onboarding": {
            "address": PHASE_ONE_ONBOARDING_ADDRESS,
            "desktop_garden_name": PHASE_ONE_DESKTOP_ONBOARDING_GARDEN_NAME,
            "desktop_garden_slug": PHASE_ONE_DESKTOP_ONBOARDING_GARDEN_SLUG,
            "desktop_username": ONBOARDING_LOGIN[0],
            "grid_cols": PHASE_ONE_ONBOARDING_GRID_COLS,
            "grid_rows": PHASE_ONE_ONBOARDING_GRID_ROWS,
            "house": PHASE_ONE_ONBOARDING_HOUSE,
            "latitude": PHASE_ONE_ONBOARDING_LATITUDE,
            "longitude": PHASE_ONE_ONBOARDING_LONGITUDE,
            "mobile_garden_slug": PHASE_ONE_MOBILE_ONBOARDING_GARDEN_SLUG,
            "mobile_garden_name": PHASE_ONE_MOBILE_ONBOARDING_GARDEN_NAME,
            "mobile_username": MOBILE_ONBOARDING_LOGIN[0],
        },
        "saved_view": {
            "garden_id": alpha_id,
            "label": PHASE_ONE_SAVED_VIEW_LABEL,
            "owner_username": ADMIN_USERNAME,
            "view_type": "plants",
        },
        "viewer": {
            "alpha": viewer_payload("alpha", alpha_id),
            "beta": viewer_payload("beta", int(beta["id"])),
        },
    }


def _json_object(value: object, *, label: str) -> dict[str, Any]:
    try:
        parsed = json.loads(str(value))
    except (TypeError, ValueError) as exc:
        raise RuntimeError(f"Complete journey {label} is not valid JSON") from exc
    if not isinstance(parsed, dict):
        raise RuntimeError(f"Complete journey {label} must be a JSON object")
    return parsed


def _garden_graph(conn, *, garden_id: int) -> dict[str, Any]:
    """Return the semantic garden graph that restore/import must preserve exactly."""
    garden = conn.execute(
        """
        SELECT
            garden_value.id,
            garden_value.slug,
            garden_value.name,
            garden_value.grid_rows,
            garden_value.grid_cols,
            garden_value.latitude,
            garden_value.longitude,
            garden_value.address,
            garden_value.onboarding_complete,
            owner.username AS owner_username
        FROM gardens garden_value
        LEFT JOIN auth_users owner ON owner.id = garden_value.owner_user_id
        WHERE garden_value.id = %s
        """,
        (garden_id,),
    ).fetchone()
    layout = conn.execute(
        """
        SELECT house_row, house_col, house_width, house_height, north_degrees, grid_rows, grid_cols
        FROM layout_state
        WHERE garden_id = %s
        """,
        (garden_id,),
    ).fetchone()
    if not garden or not layout:
        raise RuntimeError("Complete journey garden graph is missing its garden or layout")

    plot_rows = conn.execute(
        """
        SELECT
            plot_value.plot_id,
            plot_value.garden_id,
            plot_value.zone_code,
            plot_value.zone_name,
            plot_value.plot_number,
            plot_value.grid_row,
            plot_value.grid_col,
            plot_value.sub_zone,
            plot_value.notes,
            plot_value.color,
            plot_value.plot_kind,
            plot_value.display_name,
            plot_value.container_type,
            plot_value.container_position_x,
            plot_value.container_position_y,
            parent.public_id AS parent_object_public_id,
            plot_value.environment,
            plot_value.archived_at_ms,
            owner.username AS owner_username
        FROM plots plot_value
        LEFT JOIN plot_ownership ownership
          ON ownership.plot_id = plot_value.plot_id
         AND ownership.garden_id = plot_value.garden_id
        LEFT JOIN auth_users owner ON owner.id = ownership.owner_user_id
        LEFT JOIN garden_map_objects parent
          ON parent.id = plot_value.parent_map_object_id
         AND parent.garden_id = plot_value.garden_id
        WHERE plot_value.garden_id = %s
        ORDER BY plot_value.plot_id
        """,
        (garden_id,),
    ).fetchall()
    plant_rows = conn.execute(
        """
        SELECT
            plant_value.plt_id,
            plant_value.name,
            plant_value.latin,
            plant_value.category,
            plant_value.bloom_month,
            plant_value.color,
            plant_value.hardiness,
            plant_value.height_cm,
            plant_value.light,
            plant_value.link,
            plant_value.year_planted,
            plant_value.seen_growing,
            plant_value.deer_resistant,
            plant_value.care_watering,
            plant_value.care_soil,
            plant_value.care_planting,
            plant_value.care_maintenance,
            plant_value.care_notes,
            plant_value.seen_growing_date,
            ownership.garden_id,
            owner.username AS owner_username
        FROM plant_ownership ownership
        JOIN plants plant_value ON plant_value.plt_id = ownership.plt_id
        LEFT JOIN auth_users owner ON owner.id = ownership.owner_user_id
        WHERE ownership.garden_id = %s
        ORDER BY plant_value.plt_id
        """,
        (garden_id,),
    ).fetchall()
    assignment_rows = conn.execute(
        """
        SELECT
            assignment.plot_id,
            assignment.plt_id,
            assignment.quantity,
            assignment.seen_growing,
            assignment.seen_growing_date,
            assignment.room_label,
            plot_value.garden_id AS plot_garden_id,
            plot_owner.username AS plot_owner_username,
            plant_ownership.garden_id AS plant_garden_id,
            plant_owner.username AS plant_owner_username
        FROM plot_plants assignment
        JOIN plots plot_value ON plot_value.plot_id = assignment.plot_id
        LEFT JOIN plot_ownership plot_ownership
          ON plot_ownership.plot_id = assignment.plot_id
         AND plot_ownership.garden_id = plot_value.garden_id
        LEFT JOIN auth_users plot_owner ON plot_owner.id = plot_ownership.owner_user_id
        LEFT JOIN plant_ownership plant_ownership
          ON plant_ownership.plt_id = assignment.plt_id
         AND plant_ownership.garden_id = plot_value.garden_id
        LEFT JOIN auth_users plant_owner ON plant_owner.id = plant_ownership.owner_user_id
        WHERE plot_value.garden_id = %s
        ORDER BY assignment.plot_id, assignment.plt_id
        """,
        (garden_id,),
    ).fetchall()
    map_object_rows = conn.execute(
        """
        SELECT
            object_value.id,
            object_value.public_id,
            object_value.object_type,
            object_value.name,
            object_value.shape_type,
            object_value.geometry_json,
            object_value.style_json,
            object_value.z_index,
            object_value.has_internal_layout,
            object_value.internal_layout_json,
            owner.username AS created_by_username
        FROM garden_map_objects object_value
        LEFT JOIN auth_users owner ON owner.id = object_value.created_by_user_id
        WHERE object_value.garden_id = %s
        ORDER BY object_value.z_index, object_value.id
        """,
        (garden_id,),
    ).fetchall()
    unit_rows = conn.execute(
        """
        SELECT
            unit_value.map_object_id,
            unit_value.public_id,
            unit_value.unit_type,
            unit_value.name,
            unit_value.shape_type,
            unit_value.geometry_json,
            unit_value.style_json,
            unit_value.sort_order
        FROM garden_map_object_units unit_value
        JOIN garden_map_objects object_value ON object_value.id = unit_value.map_object_id
        WHERE unit_value.garden_id = %s AND object_value.garden_id = %s
        ORDER BY object_value.z_index, object_value.id, unit_value.sort_order, unit_value.id
        """,
        (garden_id, garden_id),
    ).fetchall()
    units_by_object: dict[int, list[dict[str, Any]]] = {}
    for row in unit_rows:
        units_by_object.setdefault(int(row["map_object_id"]), []).append(
            {
                "geometry": _json_object(row["geometry_json"], label="map-unit geometry"),
                "name": str(row["name"]),
                "public_id": str(row["public_id"]),
                "shape_type": str(row["shape_type"]),
                "sort_order": int(row["sort_order"]),
                "style": _json_object(row["style_json"], label="map-unit style"),
                "unit_type": str(row["unit_type"]),
            }
        )

    return {
        "assignments": [
            {
                "plant_garden_id": (
                    int(row["plant_garden_id"]) if row["plant_garden_id"] is not None else None
                ),
                "plant_owner_username": (
                    str(row["plant_owner_username"])
                    if row["plant_owner_username"] is not None
                    else None
                ),
                "plot_garden_id": int(row["plot_garden_id"]),
                "plot_id": str(row["plot_id"]),
                "plot_owner_username": (
                    str(row["plot_owner_username"])
                    if row["plot_owner_username"] is not None
                    else None
                ),
                "plant_id": str(row["plt_id"]),
                "quantity": int(row["quantity"]),
                "room_label": str(row["room_label"] or ""),
                "seen_growing": bool(row["seen_growing"]),
                "seen_growing_date": str(row["seen_growing_date"] or ""),
            }
            for row in assignment_rows
        ],
        "garden": {
            "address": str(garden["address"] or ""),
            "grid_cols": int(garden["grid_cols"]),
            "grid_rows": int(garden["grid_rows"]),
            "id": int(garden["id"]),
            "latitude": float(garden["latitude"]) if garden["latitude"] is not None else None,
            "longitude": float(garden["longitude"]) if garden["longitude"] is not None else None,
            "name": str(garden["name"]),
            "onboarding_complete": bool(garden["onboarding_complete"]),
            "owner_username": (
                str(garden["owner_username"]) if garden["owner_username"] is not None else None
            ),
            "slug": str(garden["slug"]),
        },
        "layout": {
            "col": int(layout["house_col"]),
            "grid_cols": int(layout["grid_cols"]),
            "grid_rows": int(layout["grid_rows"]),
            "height": int(layout["house_height"]),
            "north_degrees": int(layout["north_degrees"]),
            "row": int(layout["house_row"]),
            "width": int(layout["house_width"]),
        },
        "map_objects": [
            {
                "created_by_username": (
                    str(row["created_by_username"])
                    if row["created_by_username"] is not None
                    else None
                ),
                "geometry": _json_object(row["geometry_json"], label="map-object geometry"),
                "has_internal_layout": bool(row["has_internal_layout"]),
                "internal_layout": _json_object(
                    row["internal_layout_json"], label="map-object internal layout"
                ),
                "name": str(row["name"]),
                "object_type": str(row["object_type"]),
                "public_id": str(row["public_id"]),
                "shape_type": str(row["shape_type"]),
                "style": _json_object(row["style_json"], label="map-object style"),
                "units": units_by_object.get(int(row["id"]), []),
                "z_index": int(row["z_index"]),
            }
            for row in map_object_rows
        ],
        "plants": [
            {
                "bloom_month": str(row["bloom_month"] or ""),
                "care_maintenance": str(row["care_maintenance"] or ""),
                "care_notes": str(row["care_notes"] or ""),
                "care_planting": str(row["care_planting"] or ""),
                "care_soil": str(row["care_soil"] or ""),
                "care_watering": str(row["care_watering"] or ""),
                "category": str(row["category"]),
                "color": str(row["color"] or ""),
                "deer_resistant": bool(row["deer_resistant"]),
                "garden_id": int(row["garden_id"]),
                "hardiness": str(row["hardiness"] or ""),
                "height_cm": int(row["height_cm"]) if row["height_cm"] is not None else None,
                "latin": str(row["latin"] or ""),
                "light": str(row["light"] or ""),
                "link": str(row["link"] or ""),
                "name": str(row["name"]),
                "owner_username": (
                    str(row["owner_username"]) if row["owner_username"] is not None else None
                ),
                "plant_id": str(row["plt_id"]),
                "seen_growing": bool(row["seen_growing"]),
                "seen_growing_date": str(row["seen_growing_date"] or ""),
                "year_planted": str(row["year_planted"] or ""),
            }
            for row in plant_rows
        ],
        "plots": [
            {
                "archived_at_ms": (
                    int(row["archived_at_ms"]) if row["archived_at_ms"] is not None else None
                ),
                "color": str(row["color"]) if row["color"] is not None else None,
                "container_type": (
                    str(row["container_type"]) if row["container_type"] is not None else None
                ),
                "container_position_x": (
                    int(row["container_position_x"])
                    if row["container_position_x"] is not None
                    else None
                ),
                "container_position_y": (
                    int(row["container_position_y"])
                    if row["container_position_y"] is not None
                    else None
                ),
                "display_name": (
                    str(row["display_name"]) if row["display_name"] is not None else None
                ),
                "environment": str(row["environment"]),
                "garden_id": int(row["garden_id"]),
                "grid_col": int(row["grid_col"]) if row["grid_col"] is not None else None,
                "grid_row": int(row["grid_row"]) if row["grid_row"] is not None else None,
                "notes": str(row["notes"] or ""),
                "owner_username": (
                    str(row["owner_username"]) if row["owner_username"] is not None else None
                ),
                "parent_object_public_id": (
                    str(row["parent_object_public_id"])
                    if row["parent_object_public_id"] is not None
                    else None
                ),
                "plot_id": str(row["plot_id"]),
                "plot_kind": str(row["plot_kind"]),
                "plot_number": int(row["plot_number"]),
                "sub_zone": str(row["sub_zone"] or ""),
                "zone_code": str(row["zone_code"]),
                "zone_name": str(row["zone_name"]),
            }
            for row in plot_rows
        ],
    }


def _snapshot_payload_projection(
    conn: Any, *, garden_id: int, graph: dict[str, Any]
) -> dict[str, Any]:
    """Build the exact payload shape emitted by the snapshot endpoint."""
    return {
        "house": graph["layout"],
        "map_objects": [
            {key: value for key, value in item.items() if key not in {"units", "containers"}}
            for item in snapshot_map_objects(conn, garden_id)
        ],
        "plots": [
            {
                "archived_at_ms": plot["archived_at_ms"],
                "color": plot["color"],
                "container_type": plot["container_type"],
                "container_position_x": plot["container_position_x"],
                "container_position_y": plot["container_position_y"],
                "display_name": plot["display_name"],
                "environment": plot["environment"],
                "grid_col": plot["grid_col"],
                "grid_row": plot["grid_row"],
                "notes": plot["notes"],
                "parent_object_public_id": plot["parent_object_public_id"],
                "plot_id": plot["plot_id"],
                "plot_kind": plot["plot_kind"],
                "plot_number": plot["plot_number"],
                "sub_zone": plot["sub_zone"],
                "zone_code": plot["zone_code"],
                "zone_name": plot["zone_name"],
            }
            for plot in graph["plots"]
        ],
        "schema_version": 2,
    }


def _semantic_table_rows(
    conn: Any,
    *,
    table: str,
    where_sql: str = "TRUE",
    params: tuple[Any, ...] = (),
) -> list[dict[str, Any]]:
    """Return a deterministic, complete semantic projection of selected table rows."""
    rows = conn.execute(
        sql.SQL(
            """
            SELECT to_jsonb(row_value)::text AS payload
            FROM {} AS row_value
            WHERE {}
            ORDER BY to_jsonb(row_value)::text
            """
        ).format(sql.Identifier(table), sql.SQL(where_sql)),
        params,
    ).fetchall()
    return [_json_object(row["payload"], label=f"{table} semantic row") for row in rows]


def _phase_one_stable_domain_projection(
    conn: Any, *, alpha_id: int, beta_id: int
) -> dict[str, list[dict[str, Any]]]:
    """Keep every non-retained Phase 1 row byte-for-byte semantic-equivalent."""
    onboarding_scope = (
        "garden_id NOT IN (SELECT id FROM gardens WHERE slug = %s OR name IN (%s, %s))"
    )
    onboarding_params = (
        PHASE_ONE_ONBOARDING_DEFAULT_GARDEN_SLUG,
        PHASE_ONE_DESKTOP_ONBOARDING_GARDEN_NAME,
        PHASE_ONE_MOBILE_ONBOARDING_GARDEN_NAME,
    )
    restored_scope = f"garden_id NOT IN (%s, %s) AND {onboarding_scope}"
    restored_params = (alpha_id, beta_id, *onboarding_params)
    phase_two_task_ids = list(PHASE_TWO_TASKS.values())
    phase_two_journal_source_scope = (
        "COALESCE(COALESCE(metadata_json, '{}')::jsonb ->> 'source_task_id', '') <> ALL(%s)"
    )
    journal_scope = (
        "entry_id NOT IN ("
        "SELECT entry.id FROM garden_journal_entries entry "
        "WHERE entry.notes = %s "
        "OR COALESCE(COALESCE(entry.metadata_json, '{}')::jsonb ->> 'source_task_id', '') "
        "= ANY(%s)"
        ")"
    )
    journal_params = (PHASE_ONE_QUICK_ACTION_NOTE, phase_two_task_ids)
    harvest_scope = "entry_id NOT IN (SELECT id FROM harvest_entries WHERE notes = %s)"
    return {
        "app_settings": _semantic_table_rows(
            conn,
            table="app_settings",
            where_sql="key NOT LIKE %s",
            params=(f"harvest_rollup:{alpha_id}:%",),
        ),
        "garden_journal_entries": _semantic_table_rows(
            conn,
            table="garden_journal_entries",
            where_sql=f"notes <> %s AND {phase_two_journal_source_scope}",
            params=(PHASE_ONE_QUICK_ACTION_NOTE, phase_two_task_ids),
        ),
        "garden_journal_entry_plants": _semantic_table_rows(
            conn,
            table="garden_journal_entry_plants",
            where_sql=journal_scope,
            params=journal_params,
        ),
        "garden_journal_entry_plots": _semantic_table_rows(
            conn,
            table="garden_journal_entry_plots",
            where_sql=journal_scope,
            params=journal_params,
        ),
        "garden_map_object_units": _semantic_table_rows(
            conn,
            table="garden_map_object_units",
            where_sql="garden_id NOT IN (%s, %s)",
            params=(alpha_id, beta_id),
        ),
        "garden_map_objects": _semantic_table_rows(
            conn,
            table="garden_map_objects",
            where_sql="garden_id NOT IN (%s, %s)",
            params=(alpha_id, beta_id),
        ),
        "garden_memberships": _semantic_table_rows(
            conn,
            table="garden_memberships",
            where_sql=onboarding_scope,
            params=onboarding_params,
        ),
        "gardens": _semantic_table_rows(
            conn,
            table="gardens",
            where_sql="id NOT IN (%s, %s) AND slug <> %s AND name NOT IN (%s, %s)",
            params=(alpha_id, beta_id, *onboarding_params),
        ),
        "harvest_entries": _semantic_table_rows(
            conn,
            table="harvest_entries",
            where_sql="notes <> %s",
            params=(PHASE_ONE_QUICK_ACTION_NOTE,),
        ),
        "harvest_entry_plants": _semantic_table_rows(
            conn,
            table="harvest_entry_plants",
            where_sql=harvest_scope,
            params=(PHASE_ONE_QUICK_ACTION_NOTE,),
        ),
        "harvest_entry_plots": _semantic_table_rows(
            conn,
            table="harvest_entry_plots",
            where_sql=harvest_scope,
            params=(PHASE_ONE_QUICK_ACTION_NOTE,),
        ),
        "layout_snapshots": _semantic_table_rows(
            conn,
            table="layout_snapshots",
            where_sql="name <> %s",
            params=(PHASE_ONE_MOBILE_SNAPSHOT_NAME,),
        ),
        "layout_state": _semantic_table_rows(
            conn,
            table="layout_state",
            where_sql=restored_scope,
            params=restored_params,
        ),
        "plot_ownership": _semantic_table_rows(
            conn,
            table="plot_ownership",
            where_sql=restored_scope,
            params=restored_params,
        ),
        "plots": _semantic_table_rows(
            conn,
            table="plots",
            where_sql=restored_scope,
            params=restored_params,
        ),
    }


def _entry_link_ids(conn: Any, *, table: str, entry_id: int, column: str) -> list[str]:
    rows = conn.execute(
        sql.SQL("SELECT {} FROM {} WHERE entry_id = %s ORDER BY {}").format(
            sql.Identifier(column), sql.Identifier(table), sql.Identifier(column)
        ),
        (entry_id,),
    ).fetchall()
    return [str(row[column]) for row in rows]


def _quick_action_records(conn: Any, *, alpha_id: int) -> dict[str, Any]:
    """Project the sole retained quick-action harvest, journal, links, and rollup."""
    harvest_rows = conn.execute(
        """
        SELECT
            harvest.id,
            harvest.public_id,
            harvest.garden_id,
            harvest.occurred_on,
            harvest.quantity,
            harvest.unit,
            harvest.quality,
            harvest.notes,
            harvest.metadata_json,
            actor.username AS actor_username
        FROM harvest_entries harvest
        LEFT JOIN auth_users actor ON actor.id = harvest.actor_user_id
        WHERE harvest.notes = %s
        ORDER BY harvest.id
        """,
        (PHASE_ONE_QUICK_ACTION_NOTE,),
    ).fetchall()
    journal_rows = conn.execute(
        """
        SELECT
            journal.id,
            journal.public_id,
            journal.garden_id,
            journal.event_type,
            journal.occurred_on,
            journal.title,
            journal.notes,
            journal.metadata_json,
            actor.username AS actor_username
        FROM garden_journal_entries journal
        LEFT JOIN auth_users actor ON actor.id = journal.actor_user_id
        WHERE journal.notes = %s
        ORDER BY journal.id
        """,
        (PHASE_ONE_QUICK_ACTION_NOTE,),
    ).fetchall()
    rollup_rows = conn.execute(
        """
        SELECT key, value
        FROM app_settings
        WHERE key LIKE %s
        ORDER BY key
        """,
        (f"harvest_rollup:{alpha_id}:%",),
    ).fetchall()
    return {
        "harvest_rollups": [
            {
                "key": str(row["key"]),
                "value": _json_object(row["value"], label="quick-action harvest rollup"),
            }
            for row in rollup_rows
        ],
        "harvests": [
            {
                "actor_username": (
                    str(row["actor_username"]) if row["actor_username"] is not None else None
                ),
                "garden_id": int(row["garden_id"]),
                "metadata": _json_object(
                    row["metadata_json"], label="quick-action harvest metadata"
                ),
                "notes": str(row["notes"] or ""),
                "occurred_on": str(row["occurred_on"]),
                "plant_ids": _entry_link_ids(
                    conn,
                    table="harvest_entry_plants",
                    entry_id=int(row["id"]),
                    column="plt_id",
                ),
                "plot_ids": _entry_link_ids(
                    conn,
                    table="harvest_entry_plots",
                    entry_id=int(row["id"]),
                    column="plot_id",
                ),
                "public_id": str(row["public_id"]),
                "quality": str(row["quality"]),
                "quantity": float(row["quantity"]),
                "unit": str(row["unit"]),
            }
            for row in harvest_rows
        ],
        "journals": [
            {
                "actor_username": (
                    str(row["actor_username"]) if row["actor_username"] is not None else None
                ),
                "event_type": str(row["event_type"]),
                "garden_id": int(row["garden_id"]),
                "metadata": _json_object(
                    row["metadata_json"], label="quick-action journal metadata"
                ),
                "notes": str(row["notes"] or ""),
                "occurred_on": str(row["occurred_on"]),
                "plant_ids": _entry_link_ids(
                    conn,
                    table="garden_journal_entry_plants",
                    entry_id=int(row["id"]),
                    column="plt_id",
                ),
                "plot_ids": _entry_link_ids(
                    conn,
                    table="garden_journal_entry_plots",
                    entry_id=int(row["id"]),
                    column="plot_id",
                ),
                "public_id": str(row["public_id"]),
                "title": str(row["title"] or ""),
            }
            for row in journal_rows
        ],
    }


def _onboarding_default_context(conn: Any) -> dict[str, Any]:
    """Capture the shared default context created for the two onboarding users."""
    garden_rows = conn.execute(
        """
        SELECT
            garden_value.id,
            garden_value.slug,
            garden_value.name,
            garden_value.grid_rows,
            garden_value.grid_cols,
            garden_value.latitude,
            garden_value.longitude,
            garden_value.address,
            garden_value.onboarding_complete,
            owner.username AS owner_username,
            (SELECT COUNT(*) FROM layout_state WHERE garden_id = garden_value.id) AS layout_count,
            (SELECT COUNT(*) FROM garden_map_objects WHERE garden_id = garden_value.id)
                AS map_object_count,
            (SELECT COUNT(*) FROM plots WHERE garden_id = garden_value.id) AS plot_count
        FROM gardens garden_value
        LEFT JOIN auth_users owner ON owner.id = garden_value.owner_user_id
        WHERE garden_value.slug = %s
        ORDER BY garden_value.id
        """,
        (PHASE_ONE_ONBOARDING_DEFAULT_GARDEN_SLUG,),
    ).fetchall()
    membership_rows = conn.execute(
        """
        SELECT membership.garden_id, membership.role, users.username
        FROM garden_memberships membership
        JOIN gardens garden_value ON garden_value.id = membership.garden_id
        JOIN auth_users users ON users.id = membership.user_id
        WHERE garden_value.slug = %s
        ORDER BY users.username
        """,
        (PHASE_ONE_ONBOARDING_DEFAULT_GARDEN_SLUG,),
    ).fetchall()
    return {
        "gardens": [
            {
                "address": str(row["address"] or ""),
                "grid_cols": int(row["grid_cols"]),
                "grid_rows": int(row["grid_rows"]),
                "id": int(row["id"]),
                "latitude": float(row["latitude"]) if row["latitude"] is not None else None,
                "layout_count": int(row["layout_count"]),
                "longitude": (float(row["longitude"]) if row["longitude"] is not None else None),
                "map_object_count": int(row["map_object_count"]),
                "name": str(row["name"]),
                "onboarding_complete": bool(row["onboarding_complete"]),
                "owner_username": (
                    str(row["owner_username"]) if row["owner_username"] is not None else None
                ),
                "plot_count": int(row["plot_count"]),
                "slug": str(row["slug"]),
            }
            for row in garden_rows
        ],
        "memberships": [
            {
                "garden_id": int(row["garden_id"]),
                "role": str(row["role"]),
                "username": str(row["username"]),
            }
            for row in membership_rows
        ],
    }


def _phase_one_runtime_state(conn, optimization_seed: Any) -> dict[str, Any]:
    onboarding_gardens = conn.execute(
        """
        SELECT u.username, g.slug, g.name, g.onboarding_complete, gm.role
        FROM auth_users u
        JOIN garden_memberships gm ON gm.user_id = u.id
        JOIN gardens g ON g.id = gm.garden_id
        WHERE u.username IN (%s, %s)
        ORDER BY u.username, g.slug
        """,
        (ONBOARDING_LOGIN[0], MOBILE_ONBOARDING_LOGIN[0]),
    ).fetchall()
    onboarding_target_rows = conn.execute(
        """
        SELECT
            g.id,
            g.name,
            g.slug,
            g.grid_rows,
            g.grid_cols,
            g.latitude,
            g.longitude,
            g.address,
            g.onboarding_complete,
            owner.username AS owner_username,
            member.username AS membership_username,
            gm.role AS membership_role,
            layout.house_row AS layout_row,
            layout.house_col AS layout_col,
            layout.house_width AS layout_width,
            layout.house_height AS layout_height,
            layout.north_degrees AS layout_north_degrees,
            layout.grid_rows AS layout_grid_rows,
            layout.grid_cols AS layout_grid_cols
        FROM gardens g
        LEFT JOIN auth_users owner ON owner.id = g.owner_user_id
        LEFT JOIN garden_memberships gm ON gm.garden_id = g.id
        LEFT JOIN auth_users member ON member.id = gm.user_id
        LEFT JOIN layout_state layout ON layout.garden_id = g.id
        WHERE g.name IN (%s, %s)
        ORDER BY g.id, member.username, gm.role
        """,
        (PHASE_ONE_DESKTOP_ONBOARDING_GARDEN_NAME, PHASE_ONE_MOBILE_ONBOARDING_GARDEN_NAME),
    ).fetchall()
    alpha = conn.execute(
        "SELECT id, address FROM gardens WHERE slug = %s",
        (optimization_seed.GARDEN_A_SLUG,),
    ).fetchone()
    beta = conn.execute(
        "SELECT id FROM gardens WHERE slug = %s",
        (optimization_seed.GARDEN_B_SLUG,),
    ).fetchone()
    if not alpha or not beta:
        raise RuntimeError("Complete journey Alpha/Beta gardens are missing")
    alpha_id = int(alpha["id"])
    beta_id = int(beta["id"])
    map_object = conn.execute(
        """
        SELECT geometry_json, style_json
        FROM garden_map_objects
        WHERE garden_id = %s AND public_id = %s
        """,
        (alpha_id, optimization_seed._GARDEN_SPECS[0]["object_id"]),
    ).fetchone()
    map_unit = conn.execute(
        """
        SELECT public_id, geometry_json, style_json, name
        FROM garden_map_object_units
        WHERE garden_id = %s AND public_id = %s
        """,
        (alpha_id, PHASE_ONE_MAP_UNIT_ID),
    ).fetchone()
    indoor = conn.execute(
        """
        SELECT
            pp.plot_id,
            pp.plt_id,
            pp.quantity,
            pp.seen_growing,
            pp.seen_growing_date,
            pp.room_label,
            plot_ownership.garden_id AS plot_garden_id,
            plant_ownership.garden_id AS plant_garden_id,
            plot_owner.username AS plot_owner_username,
            plant_owner.username AS plant_owner_username
        FROM plot_plants pp
        JOIN plot_ownership ON plot_ownership.plot_id = pp.plot_id
        JOIN auth_users plot_owner ON plot_owner.id = plot_ownership.owner_user_id
        JOIN plant_ownership
          ON plant_ownership.plt_id = pp.plt_id
         AND plant_ownership.garden_id = plot_ownership.garden_id
        JOIN auth_users plant_owner ON plant_owner.id = plant_ownership.owner_user_id
        WHERE pp.plot_id = %s AND pp.plt_id = %s
        """,
        (PHASE_ONE_INDOOR_PLOT_ID, PHASE_ONE_INDOOR_PLANT_ID),
    ).fetchone()
    saved_view_rows = conn.execute(
        """
        SELECT sv.garden_id, sv.is_preset, sv.label, sv.view_type, user_value.username
        FROM user_saved_views sv
        LEFT JOIN auth_users user_value ON user_value.id = sv.user_id
        WHERE sv.label = %s
        ORDER BY sv.id
        """,
        (PHASE_ONE_SAVED_VIEW_LABEL,),
    ).fetchall()
    mobile_snapshot_rows = conn.execute(
        """
        SELECT
            snapshot.garden_id,
            snapshot.public_id,
            snapshot.name,
            snapshot.data,
            owner.username AS garden_owner_username
        FROM layout_snapshots snapshot
        JOIN gardens garden_value ON garden_value.id = snapshot.garden_id
        LEFT JOIN auth_users owner ON owner.id = garden_value.owner_user_id
        WHERE snapshot.name = %s
        ORDER BY snapshot.garden_id, snapshot.public_id
        """,
        (PHASE_ONE_MOBILE_SNAPSHOT_NAME,),
    ).fetchall()
    mobile_harvest_rows = conn.execute(
        """
        SELECT harvest.garden_id, actor.username AS actor_username
        FROM harvest_entries harvest
        LEFT JOIN auth_users actor ON actor.id = harvest.actor_user_id
        WHERE harvest.notes = %s
        ORDER BY harvest.id
        """,
        (PHASE_ONE_QUICK_ACTION_NOTE,),
    ).fetchall()
    mobile_journal_rows = conn.execute(
        """
        SELECT journal.garden_id, actor.username AS actor_username
        FROM garden_journal_entries journal
        LEFT JOIN auth_users actor ON actor.id = journal.actor_user_id
        WHERE journal.notes = %s
        ORDER BY journal.id
        """,
        (PHASE_ONE_QUICK_ACTION_NOTE,),
    ).fetchall()
    counts = conn.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM plants WHERE name LIKE 'Phase 1 Browser Mint%%') AS temp_plants,
            (SELECT COUNT(*) FROM user_saved_views
             WHERE label LIKE 'Phase 1 Browser Plant View%%') AS temp_views,
            (SELECT COUNT(*) FROM garden_map_objects
             WHERE name LIKE 'Phase 1 %%') AS temp_map_objects,
            (SELECT COUNT(*) FROM layout_snapshots WHERE name = %s) AS mobile_snapshots,
            (SELECT COUNT(*) FROM harvest_entries WHERE notes = %s) AS harvests,
            (SELECT COUNT(*) FROM garden_journal_entries WHERE notes = %s) AS journals,
            (SELECT COUNT(*) FROM garden_map_object_units
             WHERE garden_id = %s) AS alpha_map_unit_count
        """,
        (
            PHASE_ONE_MOBILE_SNAPSHOT_NAME,
            PHASE_ONE_QUICK_ACTION_NOTE,
            PHASE_ONE_QUICK_ACTION_NOTE,
            alpha_id,
        ),
    ).fetchone()
    lifecycle = conn.execute(
        """
        SELECT
            (SELECT COUNT(*) FROM plants WHERE plt_id = %s) AS plant_rows,
            (SELECT COUNT(*) FROM plant_ownership WHERE plt_id = %s) AS plant_ownership_rows,
            (SELECT COUNT(*) FROM plot_plants WHERE plt_id = %s) AS plant_assignment_rows,
            (SELECT COUNT(*) FROM user_saved_views WHERE label LIKE %s) AS saved_view_rows,
            (SELECT COUNT(*) FROM user_saved_views
             WHERE label LIKE %s AND garden_id = %s) AS saved_view_alpha_rows
        """,
        (
            PHASE_ONE_BROWSER_PLANT_ID,
            PHASE_ONE_BROWSER_PLANT_ID,
            PHASE_ONE_BROWSER_PLANT_ID,
            f"{PHASE_ONE_BROWSER_SAVED_VIEW_LABEL}%",
            f"{PHASE_ONE_BROWSER_SAVED_VIEW_LABEL}%",
            alpha_id,
        ),
    ).fetchone()
    cross_garden_links = conn.execute(
        """
        SELECT
            (
                SELECT COUNT(*)
                FROM plot_plants pp
                JOIN plot_ownership plot_owner ON plot_owner.plot_id = pp.plot_id
                LEFT JOIN plant_ownership plant_owner
                  ON plant_owner.plt_id = pp.plt_id
                 AND plant_owner.garden_id = plot_owner.garden_id
                WHERE plot_owner.garden_id IN (%s, %s)
                  AND plant_owner.plt_id IS NULL
            ) AS assignments_without_matching_ownership,
            (
                SELECT COUNT(*)
                FROM plot_plants pp
                JOIN plot_ownership plot_owner ON plot_owner.plot_id = pp.plot_id
                JOIN plant_ownership plant_owner ON plant_owner.plt_id = pp.plt_id
                WHERE plot_owner.garden_id IN (%s, %s)
                  AND plant_owner.garden_id IN (%s, %s)
                  AND plant_owner.garden_id <> plot_owner.garden_id
            ) AS assignments_with_cross_garden_ownership,
            (
                SELECT COUNT(*)
                FROM garden_map_object_units unit_value
                JOIN garden_map_objects object_value ON object_value.id = unit_value.map_object_id
                WHERE unit_value.garden_id IN (%s, %s)
                  AND unit_value.garden_id <> object_value.garden_id
            ) AS map_unit_parent_garden_mismatch,
            (
                SELECT COUNT(*)
                FROM user_saved_views saved_view
                LEFT JOIN garden_memberships membership
                  ON membership.garden_id = saved_view.garden_id
                 AND membership.user_id = saved_view.user_id
                WHERE saved_view.garden_id IN (%s, %s)
                  AND saved_view.user_id IS NOT NULL
                  AND membership.user_id IS NULL
            ) AS saved_views_without_membership,
            (
                SELECT COUNT(*)
                FROM layout_snapshots
                WHERE name = %s AND garden_id = %s
            ) AS mobile_snapshot_in_beta,
            (
                SELECT COUNT(*)
                FROM harvest_entries
                WHERE notes = %s AND garden_id = %s
            ) AS mobile_harvest_in_beta,
            (
                SELECT COUNT(*)
                FROM garden_journal_entries
                WHERE notes = %s AND garden_id = %s
            ) AS mobile_journal_in_beta
        """,
        (
            alpha_id,
            beta_id,
            alpha_id,
            beta_id,
            alpha_id,
            beta_id,
            alpha_id,
            beta_id,
            alpha_id,
            beta_id,
            PHASE_ONE_MOBILE_SNAPSHOT_NAME,
            beta_id,
            PHASE_ONE_QUICK_ACTION_NOTE,
            beta_id,
            PHASE_ONE_QUICK_ACTION_NOTE,
            beta_id,
        ),
    ).fetchone()
    lifecycle_audit = conn.execute(
        """
        SELECT
            COUNT(*) FILTER (
                WHERE method = 'POST' AND path = '/api/plants' AND status_code = 201
                  AND actor_username = %s AND garden_id = %s
            ) AS plant_create_count,
            COUNT(*) FILTER (
                WHERE method = 'PATCH' AND path LIKE '/api/plants/%%' AND status_code = 200
                  AND actor_username = %s AND garden_id = %s
            ) AS plant_update_count,
            COUNT(*) FILTER (
                WHERE method = 'DELETE' AND path LIKE '/api/plants/%%' AND status_code = 200
                  AND actor_username = %s AND garden_id = %s
            ) AS plant_delete_count,
            COUNT(*) FILTER (
                WHERE method = 'POST' AND path LIKE '/api/plots/%%/plants/%%' AND status_code = 201
                  AND actor_username = %s AND garden_id = %s
            ) AS assignment_create_count,
            COUNT(*) FILTER (
                WHERE method = 'DELETE' AND path LIKE '/api/plots/%%/plants/%%'
                  AND status_code = 204
                  AND actor_username = %s AND garden_id = %s
            ) AS assignment_delete_count,
            COUNT(*) FILTER (
                WHERE method = 'POST' AND path = '/api/saved-views' AND status_code = 201
                  AND actor_username = %s AND garden_id = %s
            ) AS saved_view_create_count,
            COUNT(*) FILTER (
                WHERE method = 'DELETE' AND path LIKE '/api/saved-views/%%' AND status_code = 200
                  AND actor_username = %s AND garden_id = %s
            ) AS saved_view_delete_count,
            COUNT(*) FILTER (
                WHERE method = 'POST'
                  AND path LIKE '/api/gardens/%%/map-objects/%%/units'
                  AND status_code = 201 AND actor_username = %s AND garden_id = %s
            ) AS nested_unit_create_count,
            COUNT(*) FILTER (
                WHERE method = 'PATCH'
                  AND path LIKE '/api/gardens/%%/map-objects/%%/units/%%'
                  AND status_code = 200 AND actor_username = %s AND garden_id = %s
            ) AS nested_unit_update_count,
            COUNT(*) FILTER (
                WHERE method = 'DELETE'
                  AND path LIKE '/api/gardens/%%/map-objects/%%/units/%%'
                  AND status_code = 200 AND actor_username = %s AND garden_id = %s
            ) AS nested_unit_direct_delete_count
        FROM audit_events
        """,
        (
            ADMIN_USERNAME,
            alpha_id,
            ADMIN_USERNAME,
            alpha_id,
            ADMIN_USERNAME,
            alpha_id,
            ADMIN_USERNAME,
            alpha_id,
            ADMIN_USERNAME,
            alpha_id,
            ADMIN_USERNAME,
            alpha_id,
            ADMIN_USERNAME,
            alpha_id,
            ADMIN_USERNAME,
            alpha_id,
            ADMIN_USERNAME,
            alpha_id,
            ADMIN_USERNAME,
            alpha_id,
        ),
    ).fetchone()
    alpha_graph = _garden_graph(conn, garden_id=alpha_id)
    beta_graph = _garden_graph(conn, garden_id=beta_id)
    onboarding_targets: dict[int, dict[str, Any]] = {}
    for row in onboarding_target_rows:
        garden_id = int(row["id"])
        target = onboarding_targets.setdefault(
            garden_id,
            {
                "address": str(row["address"] or ""),
                "grid_cols": int(row["grid_cols"]),
                "grid_rows": int(row["grid_rows"]),
                "id": garden_id,
                "latitude": float(row["latitude"]) if row["latitude"] is not None else None,
                "layout": {
                    "col": (int(row["layout_col"]) if row["layout_col"] is not None else None),
                    "grid_cols": (
                        int(row["layout_grid_cols"])
                        if row["layout_grid_cols"] is not None
                        else None
                    ),
                    "grid_rows": (
                        int(row["layout_grid_rows"])
                        if row["layout_grid_rows"] is not None
                        else None
                    ),
                    "height": (
                        int(row["layout_height"]) if row["layout_height"] is not None else None
                    ),
                    "north_degrees": (
                        int(row["layout_north_degrees"])
                        if row["layout_north_degrees"] is not None
                        else None
                    ),
                    "row": (int(row["layout_row"]) if row["layout_row"] is not None else None),
                    "width": (
                        int(row["layout_width"]) if row["layout_width"] is not None else None
                    ),
                },
                "longitude": (float(row["longitude"]) if row["longitude"] is not None else None),
                "memberships": [],
                "name": str(row["name"]),
                "onboarding_complete": bool(row["onboarding_complete"]),
                "owner_username": (
                    str(row["owner_username"]) if row["owner_username"] is not None else None
                ),
                "slug": str(row["slug"]),
            },
        )
        if row["membership_username"] is not None:
            target["memberships"].append(
                {
                    "role": str(row["membership_role"]),
                    "username": str(row["membership_username"]),
                }
            )
    onboarding_target_values = sorted(
        onboarding_targets.values(), key=lambda garden: (str(garden["name"]), int(garden["id"]))
    )
    onboarding_target_graphs = {
        str(garden["name"]): _garden_graph(conn, garden_id=int(garden["id"]))
        for garden in onboarding_target_values
    }
    alpha_snapshot_payload = _snapshot_payload_projection(
        conn,
        garden_id=alpha_id,
        graph=alpha_graph,
    )
    stable_domain_projection = _phase_one_stable_domain_projection(
        conn,
        alpha_id=alpha_id,
        beta_id=beta_id,
    )
    quick_action_records = _quick_action_records(conn, alpha_id=alpha_id)
    onboarding_default_context = _onboarding_default_context(conn)
    return {
        "alpha_address": str(alpha["address"] or ""),
        "alpha_id": alpha_id,
        "alpha_snapshot_payload": alpha_snapshot_payload,
        "alpha_map_object": (
            {
                "geometry": json.loads(str(map_object["geometry_json"])),
                "style": json.loads(str(map_object["style_json"])),
            }
            if map_object
            else None
        ),
        "alpha_map_unit": (
            {
                "geometry": json.loads(str(map_unit["geometry_json"])),
                "name": str(map_unit["name"]),
                "public_id": str(map_unit["public_id"]),
                "style": json.loads(str(map_unit["style_json"])),
            }
            if map_unit
            else None
        ),
        "beta_id": beta_id,
        "browser_lifecycle": {
            key: int(lifecycle[key] if lifecycle else 0)
            for key in (
                "plant_assignment_rows",
                "plant_ownership_rows",
                "plant_rows",
                "saved_view_alpha_rows",
                "saved_view_rows",
            )
        },
        "cross_garden_links": {
            key: int(cross_garden_links[key] if cross_garden_links else 0)
            for key in (
                "assignments_without_matching_ownership",
                "assignments_with_cross_garden_ownership",
                "map_unit_parent_garden_mismatch",
                "mobile_harvest_in_beta",
                "mobile_journal_in_beta",
                "mobile_snapshot_in_beta",
                "saved_views_without_membership",
            )
        },
        "harvest_count": int(counts["harvests"]),
        "indoor_assignment": (
            {
                "plant_garden_id": int(indoor["plant_garden_id"]),
                "plant_id": str(indoor["plt_id"]),
                "plant_owner_username": str(indoor["plant_owner_username"]),
                "plot_garden_id": int(indoor["plot_garden_id"]),
                "plot_id": str(indoor["plot_id"]),
                "plot_owner_username": str(indoor["plot_owner_username"]),
                "quantity": int(indoor["quantity"]),
                "room_label": str(indoor["room_label"] or ""),
                "seen_growing": bool(indoor["seen_growing"]),
                "seen_growing_date": str(indoor["seen_growing_date"] or ""),
            }
            if indoor
            else None
        ),
        "indoor_room_label": str(indoor["room_label"] or "") if indoor else None,
        "journal_count": int(counts["journals"]),
        "lifecycle_audit": {
            key: int(lifecycle_audit[key] if lifecycle_audit else 0)
            for key in (
                "assignment_create_count",
                "assignment_delete_count",
                "nested_unit_create_count",
                "nested_unit_direct_delete_count",
                "nested_unit_update_count",
                "plant_create_count",
                "plant_delete_count",
                "plant_update_count",
                "saved_view_create_count",
                "saved_view_delete_count",
            )
        },
        "mobile_harvests": [
            {
                "actor_username": (
                    str(row["actor_username"]) if row["actor_username"] is not None else None
                ),
                "garden_id": int(row["garden_id"]),
            }
            for row in mobile_harvest_rows
        ],
        "mobile_journals": [
            {
                "actor_username": (
                    str(row["actor_username"]) if row["actor_username"] is not None else None
                ),
                "garden_id": int(row["garden_id"]),
            }
            for row in mobile_journal_rows
        ],
        "mobile_snapshot_count": int(counts["mobile_snapshots"]),
        "mobile_snapshots": [
            {
                "garden_id": int(row["garden_id"]),
                "garden_owner_username": (
                    str(row["garden_owner_username"])
                    if row["garden_owner_username"] is not None
                    else None
                ),
                "name": str(row["name"]),
                "payload": _json_object(row["data"], label="mobile snapshot payload"),
                "public_id": str(row["public_id"]),
            }
            for row in mobile_snapshot_rows
        ],
        "onboarding_gardens": [
            {
                "name": str(row["name"]),
                "onboarding_complete": bool(row["onboarding_complete"]),
                "role": str(row["role"]),
                "slug": str(row["slug"]),
                "username": str(row["username"]),
            }
            for row in onboarding_gardens
        ],
        "onboarding_default_context": onboarding_default_context,
        "onboarding_target_gardens": onboarding_target_values,
        "onboarding_target_graphs": onboarding_target_graphs,
        "quick_action_records": quick_action_records,
        "seeded_saved_views": [
            {
                "garden_id": int(row["garden_id"]),
                "is_preset": bool(row["is_preset"]),
                "label": str(row["label"]),
                "owner_username": str(row["username"]) if row["username"] is not None else None,
                "view_type": str(row["view_type"]),
            }
            for row in saved_view_rows
        ],
        "restore_import_graphs": {
            "alpha": alpha_graph,
            "beta": beta_graph,
        },
        "stable_domain_projection": stable_domain_projection,
        "alpha_map_unit_count": int(counts["alpha_map_unit_count"]),
        "temp_map_object_count": int(counts["temp_map_objects"]),
        "temp_plant_count": int(counts["temp_plants"]),
        "temp_saved_view_count": int(counts["temp_views"]),
    }


def _phase_two_delivery_issue_rows(conn) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT issue.public_id, issue.garden_id, issue.issue_type, issue.title,
               issue.description, issue.severity, issue.status, issue.follow_up_on,
               issue.metadata_json, issue.created_at_ms, issue.updated_at_ms,
               creator.username AS creator_username
        FROM garden_issues issue
        JOIN auth_users creator ON creator.id = issue.created_by_user_id
        WHERE issue.public_id = ANY(%s)
        ORDER BY issue.public_id
        """,
        (
            [
                PHASE_TWO_DELIVERY_ELIGIBLE_ISSUE_PUBLIC_ID,
                PHASE_TWO_DELIVERY_INELIGIBLE_ISSUE_PUBLIC_ID,
            ],
        ),
    ).fetchall()
    return [
        {
            "created_at_ms": int(row["created_at_ms"]),
            "creator_username": str(row["creator_username"]),
            "description": str(row["description"]),
            "follow_up_on": str(row["follow_up_on"]),
            "garden_id": int(row["garden_id"]),
            "issue_type": str(row["issue_type"]),
            "metadata": _json_object(
                row["metadata_json"] or "{}", label="Phase 2 preference delivery issue metadata"
            ),
            "public_id": str(row["public_id"]),
            "severity": str(row["severity"]),
            "status": str(row["status"]),
            "title": str(row["title"]),
            "updated_at_ms": int(row["updated_at_ms"]),
        }
        for row in rows
    ]


def _phase_two_runtime_state(conn, optimization_seed: Any) -> dict[str, Any]:
    gardens = {
        str(row["slug"]): int(row["id"])
        for row in conn.execute(
            "SELECT id, slug FROM gardens WHERE slug = ANY(%s)",
            ([optimization_seed.GARDEN_A_SLUG, optimization_seed.GARDEN_B_SLUG],),
        ).fetchall()
    }
    alpha_id = gardens[optimization_seed.GARDEN_A_SLUG]
    beta_id = gardens[optimization_seed.GARDEN_B_SLUG]
    task_rows = conn.execute(
        """
        SELECT
            task_value.id, task_value.public_id, task_value.garden_id,
            task_value.task_type, task_value.title, task_value.status,
            task_value.due_on, task_value.snoozed_until, task_value.rule_source,
            task_value.metadata_json, task_value.window_start_on,
            task_value.window_end_on, task_value.window_kind,
            task_value.completed_at_ms, task_value.created_at_ms, task_value.updated_at_ms,
            completed_by.username AS completed_by_username
        FROM garden_tasks task_value
        LEFT JOIN auth_users completed_by ON completed_by.id = task_value.completed_by_user_id
        WHERE task_value.public_id = ANY(%s)
        ORDER BY task_value.public_id
        """,
        (list(PHASE_TWO_TASKS.values()),),
    ).fetchall()
    task_ids = [int(row["id"]) for row in task_rows]
    task_plants: dict[int, list[str]] = {task_id: [] for task_id in task_ids}
    task_plots: dict[int, list[str]] = {task_id: [] for task_id in task_ids}
    if task_ids:
        for row in conn.execute(
            """
            SELECT task_id, plt_id
            FROM garden_task_plants
            WHERE task_id = ANY(%s)
            ORDER BY task_id, plt_id
            """,
            (task_ids,),
        ).fetchall():
            task_plants[int(row["task_id"])].append(str(row["plt_id"]))
        for row in conn.execute(
            """
            SELECT task_id, plot_id
            FROM garden_task_plots
            WHERE task_id = ANY(%s)
            ORDER BY task_id, plot_id
            """,
            (task_ids,),
        ).fetchall():
            task_plots[int(row["task_id"])].append(str(row["plot_id"]))

    phase_two_plant_ids = [value[0] for value in PHASE_TWO_PLANTS.values()]
    plant_observation_rows = conn.execute(
        """
        SELECT plt_id, seen_growing, seen_growing_date
        FROM plants
        WHERE plt_id = ANY(%s)
        ORDER BY plt_id
        """,
        (phase_two_plant_ids,),
    ).fetchall()
    assignment_observation_rows = conn.execute(
        """
        SELECT plot_id, plt_id, seen_growing, seen_growing_date
        FROM plot_plants
        WHERE plt_id = ANY(%s)
        ORDER BY plot_id, plt_id
        """,
        (phase_two_plant_ids,),
    ).fetchall()

    journal_rows = conn.execute(
        """
        SELECT
            entry.id, entry.public_id, entry.garden_id, entry.event_type,
            entry.occurred_on, entry.title,
            entry.metadata_json, actor.username AS actor_username
        FROM garden_journal_entries entry
        LEFT JOIN auth_users actor ON actor.id = entry.actor_user_id
        WHERE entry.garden_id IN (%s, %s)
          AND COALESCE(entry.metadata_json, '{}')::jsonb ->> 'source_task_id' = ANY(%s)
        ORDER BY entry.id
        """,
        (alpha_id, beta_id, list(PHASE_TWO_TASKS.values())),
    ).fetchall()
    journal_ids = [int(row["id"]) for row in journal_rows]
    journal_plants: dict[int, list[str]] = {entry_id: [] for entry_id in journal_ids}
    journal_plots: dict[int, list[str]] = {entry_id: [] for entry_id in journal_ids}
    if journal_ids:
        for row in conn.execute(
            """
            SELECT entry_id, plt_id
            FROM garden_journal_entry_plants
            WHERE entry_id = ANY(%s)
            ORDER BY entry_id, plt_id
            """,
            (journal_ids,),
        ).fetchall():
            journal_plants[int(row["entry_id"])].append(str(row["plt_id"]))
        for row in conn.execute(
            """
            SELECT entry_id, plot_id
            FROM garden_journal_entry_plots
            WHERE entry_id = ANY(%s)
            ORDER BY entry_id, plot_id
            """,
            (journal_ids,),
        ).fetchall():
            journal_plots[int(row["entry_id"])].append(str(row["plot_id"]))

    calendar_rows = conn.execute(
        """
        SELECT event.id, event.public_id, event.garden_id, event.title,
               event.description, event.event_on, creator.username AS creator_username,
               updater.username AS updater_username
        FROM garden_calendar_events event
        JOIN auth_users creator ON creator.id = event.created_by_user_id
        JOIN auth_users updater ON updater.id = event.updated_by_user_id
        WHERE event.public_id = %s OR event.title LIKE 'Phase 2 Browser%%'
        ORDER BY event.public_id
        """,
        (PHASE_TWO_CALENDAR_PUBLIC_ID,),
    ).fetchall()
    calendar_ids = [int(row["id"]) for row in calendar_rows]
    calendar_plants: dict[int, list[str]] = {event_id: [] for event_id in calendar_ids}
    calendar_plots: dict[int, list[str]] = {event_id: [] for event_id in calendar_ids}
    if calendar_ids:
        for row in conn.execute(
            """
            SELECT event_id, plt_id
            FROM garden_calendar_event_plants
            WHERE event_id = ANY(%s)
            ORDER BY event_id, plt_id
            """,
            (calendar_ids,),
        ).fetchall():
            calendar_plants[int(row["event_id"])].append(str(row["plt_id"]))
        for row in conn.execute(
            """
            SELECT event_id, plot_id
            FROM garden_calendar_event_plots
            WHERE event_id = ANY(%s)
            ORDER BY event_id, plot_id
            """,
            (calendar_ids,),
        ).fetchall():
            calendar_plots[int(row["event_id"])].append(str(row["plot_id"]))

    subscription_rows = conn.execute(
        """
        SELECT subscription.public_id, subscription.garden_id,
               owner.username AS owner_username, creator.username AS creator_username,
               subscription.label, subscription.preset_key, subscription.token_hint,
               length(subscription.token_hash) AS token_hash_length,
               subscription.scope_json, subscription.revoked_at_ms
        FROM calendar_subscriptions subscription
        JOIN auth_users owner ON owner.id = subscription.owner_user_id
        JOIN auth_users creator ON creator.id = subscription.created_by_user_id
        WHERE subscription.label LIKE 'Phase 2%%'
        ORDER BY subscription.public_id
        """
    ).fetchall()
    preference_rows = conn.execute(
        """
        SELECT users.username,
               legacy.in_app_enabled, legacy.email_enabled, legacy.email_address,
               legacy.digest_frequency, legacy.quiet_hours_json AS legacy_quiet_hours_json,
               legacy.rules_json AS notification_rules_json,
               attention.preset, attention.rules_json AS attention_rules_json,
               attention.quiet_hours_json AS attention_quiet_hours_json,
               attention.show_no_action_history, attention.metadata_json
        FROM auth_users users
        LEFT JOIN user_notification_preferences legacy ON legacy.user_id = users.id
        LEFT JOIN user_attention_preferences attention ON attention.user_id = users.id
        WHERE users.username = ANY(%s)
        ORDER BY users.username
        """,
        ([ADMIN_USERNAME, EDITOR_LOGIN[0], VIEWER_LOGIN[0]],),
    ).fetchall()
    notification_rows = conn.execute(
        """
        SELECT event.public_id, event.garden_id, users.username,
               event.notification_type, event.notification_subtype, event.severity,
               event.title, event.target_type, event.target_id, event.dismissed,
               event.read_at_ms, event.emailed_at_ms, event.cleared_at_ms,
               event.clear_reason, event.metadata_json, event.body,
               event.created_at_ms, event.expires_at_ms
        FROM notification_events event
        LEFT JOIN auth_users users ON users.id = event.user_id
        WHERE event.public_id LIKE 'note_complete_p2%%'
           OR event.target_id = ANY(%s)
        ORDER BY event.public_id
        """,
        (list(PHASE_TWO_TASKS.values()),),
    ).fetchall()
    weather_rows = conn.execute(
        """
        SELECT alert.id, alert.garden_id, alert.alert_type, alert.severity,
               alert.title, alert.valid_from, alert.valid_until,
               alert.metadata_json, alert.dismissed, alert.created_at_ms
        FROM weather_alerts alert
        WHERE alert.garden_id IN (%s, %s)
        ORDER BY alert.garden_id, alert.alert_type, alert.valid_from, alert.id
        """,
        (alpha_id, beta_id),
    ).fetchall()
    weather_ids = [int(row["id"]) for row in weather_rows]
    weather_plants: dict[int, list[str]] = {alert_id: [] for alert_id in weather_ids}
    if weather_ids:
        for row in conn.execute(
            """
            SELECT alert_id, plt_id
            FROM weather_alert_plants
            WHERE alert_id = ANY(%s)
            ORDER BY alert_id, plt_id
            """,
            (weather_ids,),
        ).fetchall():
            weather_plants[int(row["alert_id"])].append(str(row["plt_id"]))
    outcome_rows = conn.execute(
        """
        SELECT public_id, garden_id, provider, outcome_type, source_type,
               source_id, source_public_id, target_type, target_id,
               plant_ids_json, plot_ids_json, recovery_action_json,
               metadata_json, occurred_at_ms, expires_at_ms
        FROM attention_outcomes
        WHERE garden_id IN (%s, %s)
          AND (
              target_id = ANY(%s)
              OR source_public_id LIKE 'water:COMPLETE-P2%%'
          )
        ORDER BY public_id
        """,
        (alpha_id, beta_id, list(PHASE_TWO_TASKS.values())),
    ).fetchall()
    item_state_rows = conn.execute(
        """
        SELECT users.username, state.garden_id, state.item_id, state.user_state,
               state.snoozed_until_ms, state.reason, state.metadata_json
        FROM user_attention_item_state state
        JOIN auth_users users ON users.id = state.user_id
        WHERE state.garden_id IN (%s, %s)
          AND (state.item_id LIKE 'attn:weather:alert:%%'
               OR state.item_id LIKE 'attn:task:tsk_complete_p2%%')
        ORDER BY users.username, state.garden_id, state.item_id
        """,
        (alpha_id, beta_id),
    ).fetchall()
    operation_rows = conn.execute(
        """
        SELECT operation_id, garden_id, endpoint, target_type, target_id,
               result_id, request_fingerprint
        FROM offline_create_operations
        WHERE operation_id LIKE 'phase2-%%'
           OR target_id = ANY(%s)
        ORDER BY operation_id
        """,
        (list(PHASE_TWO_TASKS.values()),),
    ).fetchall()
    maintenance_rows = _phase_two_maintenance_semantic_rows(conn, alpha_id)

    return {
        "calendar_events": [
            {
                "creator_username": str(row["creator_username"]),
                "description": str(row["description"]),
                "event_on": str(row["event_on"]),
                "garden_id": int(row["garden_id"]),
                "plant_ids": calendar_plants[int(row["id"])],
                "plot_ids": calendar_plots[int(row["id"])],
                "public_id": str(row["public_id"]),
                "title": str(row["title"]),
                "updater_username": str(row["updater_username"]),
            }
            for row in calendar_rows
        ],
        "calendar_subscriptions": [
            {
                "creator_username": str(row["creator_username"]),
                "garden_id": int(row["garden_id"]),
                "label": str(row["label"]),
                "owner_username": str(row["owner_username"]),
                "preset_key": str(row["preset_key"]),
                "public_id": str(row["public_id"]),
                "revoked": row["revoked_at_ms"] is not None,
                "scope": _json_object(row["scope_json"], label="Phase 2 calendar scope"),
                "token_hash_length": int(row["token_hash_length"]),
                "token_hint": str(row["token_hint"]),
            }
            for row in subscription_rows
        ],
        "item_states": [
            {
                "garden_id": int(row["garden_id"]),
                "item_id": str(row["item_id"]),
                "metadata": _json_object(row["metadata_json"], label="Phase 2 attention state"),
                "reason": str(row["reason"]),
                "snoozed_until_ms": (
                    int(row["snoozed_until_ms"]) if row["snoozed_until_ms"] is not None else None
                ),
                "user_state": str(row["user_state"]),
                "username": str(row["username"]),
            }
            for row in item_state_rows
        ],
        "journal": [
            {
                "actor_username": (
                    str(row["actor_username"]) if row["actor_username"] is not None else None
                ),
                "event_type": str(row["event_type"]),
                "garden_id": int(row["garden_id"]),
                "metadata": _json_object(row["metadata_json"], label="Phase 2 journal metadata"),
                "occurred_on": str(row["occurred_on"]),
                "plant_ids": journal_plants[int(row["id"])],
                "plot_ids": journal_plots[int(row["id"])],
                "public_id": str(row["public_id"]),
                "title": str(row["title"]),
            }
            for row in journal_rows
        ],
        "maintenance_rows": maintenance_rows,
        "notifications": [
            {
                "body": str(row["body"]),
                "clear_reason": (
                    str(row["clear_reason"]) if row["clear_reason"] is not None else None
                ),
                "cleared": row["cleared_at_ms"] is not None,
                "created_at_ms": int(row["created_at_ms"]),
                "dismissed": bool(row["dismissed"]),
                "emailed": row["emailed_at_ms"] is not None,
                "expires_at_ms": (
                    int(row["expires_at_ms"]) if row["expires_at_ms"] is not None else None
                ),
                "garden_id": int(row["garden_id"]),
                "metadata": _json_object(
                    row["metadata_json"] or "{}", label="Phase 2 notification metadata"
                ),
                "notification_subtype": str(row["notification_subtype"] or ""),
                "notification_type": str(row["notification_type"]),
                "public_id": str(row["public_id"]),
                "read": row["read_at_ms"] is not None,
                "severity": str(row["severity"] or "normal"),
                "target_id": str(row["target_id"] or ""),
                "target_type": str(row["target_type"] or ""),
                "title": str(row["title"]),
                "username": str(row["username"]) if row["username"] is not None else None,
            }
            for row in notification_rows
        ],
        "preference_delivery_issues": _phase_two_delivery_issue_rows(conn),
        "offline_operations": [dict(row) for row in operation_rows],
        "outcomes": [
            {
                "expires_at_ms": int(row["expires_at_ms"]),
                "garden_id": int(row["garden_id"]),
                "metadata": _json_object(row["metadata_json"], label="Phase 2 outcome metadata"),
                "occurred_at_ms": int(row["occurred_at_ms"]),
                "outcome_type": str(row["outcome_type"]),
                "plant_ids": json.loads(str(row["plant_ids_json"])),
                "plot_ids": json.loads(str(row["plot_ids_json"])),
                "provider": str(row["provider"]),
                "public_id": str(row["public_id"]),
                "recovery_action": _json_object(
                    row["recovery_action_json"], label="Phase 2 recovery action"
                ),
                "source_id": str(row["source_id"]),
                "source_public_id": str(row["source_public_id"]),
                "source_type": str(row["source_type"]),
                "target_id": str(row["target_id"]),
                "target_type": str(row["target_type"]),
            }
            for row in outcome_rows
        ],
        "plant_observations": {
            "assignments": [
                {
                    "plant_id": str(row["plt_id"]),
                    "plot_id": str(row["plot_id"]),
                    "seen_growing": bool(row["seen_growing"]),
                    "seen_growing_date": str(row["seen_growing_date"] or ""),
                }
                for row in assignment_observation_rows
            ],
            "plants": [
                {
                    "plant_id": str(row["plt_id"]),
                    "seen_growing": bool(row["seen_growing"]),
                    "seen_growing_date": str(row["seen_growing_date"] or ""),
                }
                for row in plant_observation_rows
            ],
        },
        "preferences": [
            {
                "attention_metadata": _json_object(
                    row["metadata_json"] or "{}", label="Phase 2 attention metadata"
                ),
                "attention_quiet_hours": _json_object(
                    row["attention_quiet_hours_json"] or "{}", label="Phase 2 attention quiet hours"
                ),
                "attention_rules": _json_object(
                    row["attention_rules_json"] or "{}", label="Phase 2 attention rules"
                ),
                "digest_frequency": str(row["digest_frequency"] or ""),
                "email_address": str(row["email_address"] or ""),
                "email_enabled": bool(row["email_enabled"]),
                "in_app_enabled": bool(row["in_app_enabled"]),
                "legacy_quiet_hours": _json_object(
                    row["legacy_quiet_hours_json"] or "{}", label="Phase 2 legacy quiet hours"
                ),
                "notification_rules": _json_object(
                    row["notification_rules_json"] or "{}", label="Phase 2 notification rules"
                ),
                "preset": str(row["preset"] or ""),
                "show_no_action_history": bool(row["show_no_action_history"]),
                "username": str(row["username"]),
            }
            for row in preference_rows
        ],
        "tasks": [
            {
                "completed_at_ms": (
                    int(row["completed_at_ms"]) if row["completed_at_ms"] is not None else None
                ),
                "completed_by_username": (
                    str(row["completed_by_username"])
                    if row["completed_by_username"] is not None
                    else None
                ),
                "created_at_ms": int(row["created_at_ms"]),
                "due_on": str(row["due_on"]),
                "garden_id": int(row["garden_id"]),
                "metadata": _json_object(row["metadata_json"], label="Phase 2 task metadata"),
                "plant_ids": task_plants[int(row["id"])],
                "plot_ids": task_plots[int(row["id"])],
                "public_id": str(row["public_id"]),
                "rule_source": str(row["rule_source"] or ""),
                "snoozed_until": (
                    str(row["snoozed_until"]) if row["snoozed_until"] is not None else None
                ),
                "status": str(row["status"]),
                "task_type": str(row["task_type"]),
                "title": str(row["title"]),
                "window_end_on": (
                    str(row["window_end_on"]) if row["window_end_on"] is not None else None
                ),
                "window_kind": str(row["window_kind"] or ""),
                "window_start_on": (
                    str(row["window_start_on"]) if row["window_start_on"] is not None else None
                ),
                "updated_at_ms": int(row["updated_at_ms"]),
            }
            for row in task_rows
        ],
        "weather_alerts": [
            {
                "alert_type": str(row["alert_type"]),
                "created_at_ms": int(row["created_at_ms"]),
                "dismissed": bool(row["dismissed"]),
                "garden_id": int(row["garden_id"]),
                "id": int(row["id"]),
                "metadata": _json_object(row["metadata_json"], label="Phase 2 weather metadata"),
                "plant_ids": weather_plants[int(row["id"])],
                "severity": str(row["severity"]),
                "title": str(row["title"]),
                "valid_from": str(row["valid_from"]),
                "valid_until": str(row["valid_until"]),
            }
            for row in weather_rows
        ],
    }


def _phase_two_fixture_state(conn, optimization_seed: Any) -> dict[str, Any]:
    runtime = _phase_two_runtime_state(conn, optimization_seed)
    oracle_fixture = PHASE_TWO_ORACLE_FIXTURE
    return {
        "calendar": dict(oracle_fixture["calendar"]),
        "date": PHASE_TWO_DATE,
        "manual_date": PHASE_TWO_MANUAL_DATE,
        "oracle": {
            "path": "scripts/e2e/fixtures/complete_journeys_phase_two_oracle.json",
            "schema_version": PHASE_TWO_ORACLE["schema_version"],
            "sha256": PHASE_TWO_ORACLE_SHA256,
        },
        "snooze_correction": {
            "default_date": PHASE_TWO_SNOOZE_CORRECTION_DEFAULT_DATE,
            "due_date": PHASE_TWO_SNOOZE_CORRECTION_DUE_DATE,
        },
        "offline": {
            "reschedule_date": PHASE_TWO_OFFLINE_RESCHEDULE_DATE,
            "snooze_date": PHASE_TWO_OFFLINE_SNOOZE_DATE,
        },
        "notification_fixture": {
            "body": "Alpha phase 2 scoped notification.",
            "public_id": PHASE_TWO_NOTIFICATION_PUBLIC_ID,
        },
        "preference_delivery": {
            **oracle_fixture["preference_delivery"],
            "occurred_at_ms": PHASE_TWO_NOW_MS,
        },
        "notification_public_id": PHASE_TWO_NOTIFICATION_PUBLIC_ID,
        "plant_ids": {key: value[0] for key, value in PHASE_TWO_PLANTS.items()},
        "plant_names": {key: value[1] for key, value in PHASE_TWO_PLANTS.items()},
        "plot_ids": {
            "alpha": PHASE_TWO_ALPHA_PLOT_ID,
            "beta": PHASE_TWO_BETA_PLOT_ID,
            "beta_indoor": PHASE_ONE_BETA_INDOOR_PLOT_ID,
        },
        "seeded_state": runtime,
        "task_ids": PHASE_TWO_TASKS,
        "task_titles": {row["public_id"]: row["title"] for row in runtime["tasks"]},
    }


def _phase_three_runtime_state(conn, optimization_seed: Any) -> dict[str, Any]:
    alpha = conn.execute(
        "SELECT id FROM gardens WHERE slug = %s",
        (optimization_seed.GARDEN_A_SLUG,),
    ).fetchone()
    if not alpha:
        raise RuntimeError("Complete journey Phase 3 garden is missing")
    garden_id = int(alpha["id"])
    labels = list(PHASE_THREE_ORACLE_FIXTURE["labels"].values())
    operation_prefix = "phase-3-%"

    journal_rows = conn.execute(
        """
        SELECT e.id, e.public_id, e.event_type, e.occurred_on, e.title, e.notes,
               e.metadata_json, e.actor_user_id,
               COALESCE((
                   SELECT array_agg(link.plt_id ORDER BY link.plt_id)
                   FROM garden_journal_entry_plants link WHERE link.entry_id = e.id
               ), ARRAY[]::text[]) AS plant_ids,
               COALESCE((
                   SELECT array_agg(link.plot_id ORDER BY link.plot_id)
                   FROM garden_journal_entry_plots link WHERE link.entry_id = e.id
               ), ARRAY[]::text[]) AS plot_ids
        FROM garden_journal_entries e
        WHERE e.garden_id = %s AND (e.title = ANY(%s) OR e.notes = ANY(%s))
        ORDER BY e.public_id
        """,
        (garden_id, labels, labels),
    ).fetchall()
    issue_rows = conn.execute(
        """
        SELECT i.id, i.public_id, i.issue_type, i.title, i.description, i.severity,
               i.status, i.suspected_cause, i.treatment_plan, i.follow_up_on,
               i.metadata_json, i.resolved_at_ms,
               COALESCE((
                   SELECT array_agg(link.plt_id ORDER BY link.plt_id)
                   FROM garden_issue_plants link WHERE link.issue_id = i.id
               ), ARRAY[]::text[]) AS plant_ids,
               COALESCE((
                   SELECT array_agg(link.plot_id ORDER BY link.plot_id)
                   FROM garden_issue_plots link WHERE link.issue_id = i.id
               ), ARRAY[]::text[]) AS plot_ids
        FROM garden_issues i
        WHERE i.garden_id = %s AND i.title = ANY(%s)
        ORDER BY i.public_id
        """,
        (garden_id, labels),
    ).fetchall()
    harvest_rows = conn.execute(
        """
        SELECT h.id, h.public_id, h.occurred_on, h.quantity, h.unit, h.quality,
               h.notes, h.metadata_json,
               COALESCE((
                   SELECT array_agg(link.plt_id ORDER BY link.plt_id)
                   FROM harvest_entry_plants link WHERE link.entry_id = h.id
               ), ARRAY[]::text[]) AS plant_ids,
               COALESCE((
                   SELECT array_agg(link.plot_id ORDER BY link.plot_id)
                   FROM harvest_entry_plots link WHERE link.entry_id = h.id
               ), ARRAY[]::text[]) AS plot_ids
        FROM harvest_entries h
        WHERE h.garden_id = %s AND h.notes = ANY(%s)
        ORDER BY h.public_id
        """,
        (garden_id, labels),
    ).fetchall()
    target_ids = sorted(
        {
            *(str(row["public_id"]) for row in journal_rows),
            *(str(row["public_id"]) for row in issue_rows),
            *(str(row["public_id"]) for row in harvest_rows),
            PHASE_TWO_PLANTS["bloom_desktop"][0],
            PHASE_TWO_PLANTS["prune_desktop"][0],
            PHASE_TWO_PLANTS["fertilize_mobile"][0],
        }
    )
    media_rows = conn.execute(
        """
        SELECT a.asset_id, a.storage_key, a.preview_storage_key, a.original_filename,
               a.mime_type, a.bytes, a.preview_bytes, a.width, a.height,
               l.target_type, l.target_id,
               l.sort_order
        FROM media_assets a
        JOIN media_links l ON l.asset_id = a.asset_id
        WHERE a.garden_id = %s AND l.target_id = ANY(%s)
        ORDER BY a.asset_id, l.target_type, l.target_id
        """,
        (garden_id, target_ids),
    ).fetchall()
    operation_rows = conn.execute(
        """
        SELECT endpoint, operation_id, request_fingerprint, target_type, target_id,
               result_id, created_at_ms, expires_at_ms
        FROM offline_create_operations
        WHERE garden_id = %s AND operation_id LIKE %s
        ORDER BY endpoint, operation_id
        """,
        (garden_id, operation_prefix),
    ).fetchall()
    prior_operation_rows = conn.execute(
        """
        SELECT garden_id, endpoint, operation_id, created_at_ms, expires_at_ms
        FROM offline_create_operations
        WHERE operation_id LIKE 'phase2-%%'
           OR target_id = ANY(%s)
        ORDER BY garden_id, endpoint, operation_id
        """,
        (list(PHASE_TWO_TASKS.values()),),
    ).fetchall()
    cleanup_table = conn.execute(
        "SELECT to_regclass('public.media_cleanup_jobs') AS table_name"
    ).fetchone()
    cleanup_rows = []
    if cleanup_table and cleanup_table["table_name"]:
        cleanup_rows = conn.execute(
            """
            SELECT storage_key, preview_storage_key, attempts, last_error,
                   created_at_ms, last_attempt_at_ms
            FROM media_cleanup_jobs
            ORDER BY storage_key, preview_storage_key
            """
        ).fetchall()

    issue_followup_rows = conn.execute(
        """
        SELECT t.public_id, t.title, t.status, t.due_on, t.rule_source, t.metadata_json,
               COALESCE((
                   SELECT array_agg(link.plt_id ORDER BY link.plt_id)
                   FROM garden_task_plants link WHERE link.task_id = t.id
               ), ARRAY[]::text[]) AS plant_ids,
               COALESCE((
                   SELECT array_agg(link.plot_id ORDER BY link.plot_id)
                   FROM garden_task_plots link WHERE link.task_id = t.id
               ), ARRAY[]::text[]) AS plot_ids
        FROM garden_tasks t
        WHERE t.garden_id = %s AND t.rule_source LIKE 'auto:issue_followup:%%'
        ORDER BY t.rule_source, t.public_id
        """,
        (garden_id,),
    ).fetchall()
    issue_source_ids = [
        str(row["rule_source"]).removeprefix("auto:issue_followup:") for row in issue_followup_rows
    ]
    issue_task_ids = [str(row["public_id"]) for row in issue_followup_rows]
    issue_journal_rows = []
    issue_notification_rows = []
    if issue_source_ids:
        issue_journal_rows = conn.execute(
            """
            SELECT e.public_id, e.event_type, e.occurred_on, e.title, e.notes,
                   e.metadata_json,
                   COALESCE((
                       SELECT array_agg(link.plt_id ORDER BY link.plt_id)
                       FROM garden_journal_entry_plants link WHERE link.entry_id = e.id
                   ), ARRAY[]::text[]) AS plant_ids,
                   COALESCE((
                       SELECT array_agg(link.plot_id ORDER BY link.plot_id)
                       FROM garden_journal_entry_plots link WHERE link.entry_id = e.id
                   ), ARRAY[]::text[]) AS plot_ids
            FROM garden_journal_entries e
            WHERE e.garden_id = %s
              AND e.metadata_json::jsonb ->> 'issue_id' = ANY(%s)
            ORDER BY e.public_id
            """,
            (garden_id, issue_source_ids),
        ).fetchall()
        issue_notification_rows = conn.execute(
            """
            SELECT public_id, notification_type, severity, target_type, target_id,
                   dismissed, cleared_at_ms, clear_reason, metadata_json
            FROM notification_events
            WHERE garden_id = %s
              AND (
                  (target_type = 'issue' AND target_id = ANY(%s))
                  OR (target_type = 'task' AND target_id = ANY(%s))
              )
            ORDER BY public_id
            """,
            (garden_id, issue_source_ids, issue_task_ids),
        ).fetchall()

    harvest_rollup_rows = conn.execute(
        "SELECT key, value FROM app_settings WHERE key LIKE %s ORDER BY key",
        (f"harvest_rollup:{garden_id}:%",),
    ).fetchall()
    harvest_total_rows = conn.execute(
        """
        SELECT SUBSTRING(occurred_on FROM 1 FOR 4) AS year, unit,
               SUM(quantity) AS total_qty, COUNT(*) AS entry_count
        FROM harvest_entries
        WHERE garden_id = %s
        GROUP BY SUBSTRING(occurred_on FROM 1 FOR 4), unit
        ORDER BY year, unit
        """,
        (garden_id,),
    ).fetchall()
    seen_rows = conn.execute(
        """
        SELECT p.plt_id, p.seen_growing, p.seen_growing_date,
               pp.plot_id, pp.seen_growing AS assignment_seen_growing,
               pp.seen_growing_date AS assignment_seen_growing_date
        FROM plants p
        LEFT JOIN plot_plants pp
          ON pp.plt_id = p.plt_id AND pp.plot_id = %s
        WHERE p.plt_id = ANY(%s)
        ORDER BY p.plt_id
        """,
        (
            PHASE_TWO_ALPHA_PLOT_ID,
            [
                PHASE_TWO_PLANTS["bloom_desktop"][0],
                PHASE_TWO_PLANTS["prune_desktop"][0],
                PHASE_TWO_PLANTS["fertilize_mobile"][0],
            ],
        ),
    ).fetchall()
    identified_plant_count = conn.execute(
        """
        SELECT COUNT(*) AS count
        FROM plants p
        JOIN plant_ownership po ON po.plt_id = p.plt_id
        WHERE po.garden_id = %s AND p.name = %s
        """,
        (garden_id, str(PHASE_THREE_ORACLE_FIXTURE["labels"]["identified_plant"])),
    ).fetchone()
    provider_usage_rows = conn.execute(
        """
        SELECT usage.usage_day, usage.feature, usage.scope_type, usage.scope_id,
               usage.request_count, users.username AS scope_username
        FROM provider_daily_usage usage
        LEFT JOIN auth_users users
          ON usage.scope_type = 'user' AND users.id = usage.scope_id
        WHERE usage.feature IN ('ai-identify', 'ai-diagnose')
        ORDER BY usage.feature, usage.scope_type, usage.scope_id
        """
    ).fetchall()

    def metadata(row: dict[str, Any], label: str) -> dict[str, Any]:
        return _json_object(row["metadata_json"] or "{}", label=label)

    return {
        "cleanup_jobs": [dict(row) for row in cleanup_rows],
        "harvest_rollups": [
            {"key": str(row["key"]), "value": _json_object(row["value"], label="harvest rollup")}
            for row in harvest_rollup_rows
        ],
        "harvest_totals": [
            {
                "entries": int(row["entry_count"]),
                "total_qty": float(row["total_qty"]),
                "unit": str(row["unit"]),
                "year": int(row["year"]),
            }
            for row in harvest_total_rows
        ],
        "harvests": [
            {
                "metadata": metadata(row, "Phase 3 harvest metadata"),
                "notes": str(row["notes"]),
                "occurred_on": str(row["occurred_on"]),
                "plant_ids": [str(value) for value in row["plant_ids"]],
                "plot_ids": [str(value) for value in row["plot_ids"]],
                "public_id": str(row["public_id"]),
                "quality": str(row["quality"]),
                "quantity": float(row["quantity"]),
                "unit": str(row["unit"]),
            }
            for row in harvest_rows
        ],
        "issues": [
            {
                "description": str(row["description"]),
                "follow_up_on": str(row["follow_up_on"] or ""),
                "issue_type": str(row["issue_type"]),
                "metadata": metadata(row, "Phase 3 issue metadata"),
                "plant_ids": [str(value) for value in row["plant_ids"]],
                "plot_ids": [str(value) for value in row["plot_ids"]],
                "public_id": str(row["public_id"]),
                "resolved_at_ms": (
                    int(row["resolved_at_ms"]) if row["resolved_at_ms"] is not None else None
                ),
                "severity": str(row["severity"]),
                "status": str(row["status"]),
                "suspected_cause": str(row["suspected_cause"]),
                "title": str(row["title"]),
                "treatment_plan": str(row["treatment_plan"]),
            }
            for row in issue_rows
        ],
        "issue_followups": [
            {
                "due_on": str(row["due_on"]),
                "metadata": metadata(row, "Phase 3 issue follow-up metadata"),
                "plant_ids": [str(value) for value in row["plant_ids"]],
                "plot_ids": [str(value) for value in row["plot_ids"]],
                "public_id": str(row["public_id"]),
                "rule_source": str(row["rule_source"]),
                "status": str(row["status"]),
                "title": str(row["title"]),
            }
            for row in issue_followup_rows
        ],
        "issue_journals": [
            {
                "event_type": str(row["event_type"]),
                "metadata": metadata(row, "Phase 3 issue journal metadata"),
                "notes": str(row["notes"]),
                "occurred_on": str(row["occurred_on"]),
                "plant_ids": [str(value) for value in row["plant_ids"]],
                "plot_ids": [str(value) for value in row["plot_ids"]],
                "public_id": str(row["public_id"]),
                "title": str(row["title"]),
            }
            for row in issue_journal_rows
        ],
        "issue_notifications": [
            {
                "clear_reason": str(row["clear_reason"] or ""),
                "cleared": row["cleared_at_ms"] is not None,
                "dismissed": bool(row["dismissed"]),
                "metadata": metadata(row, "Phase 3 issue notification metadata"),
                "notification_type": str(row["notification_type"]),
                "public_id": str(row["public_id"]),
                "severity": str(row["severity"]),
                "target_id": str(row["target_id"]),
                "target_type": str(row["target_type"]),
            }
            for row in issue_notification_rows
        ],
        "identified_plant_count": int(identified_plant_count["count"]),
        "journals": [
            {
                "event_type": str(row["event_type"]),
                "metadata": metadata(row, "Phase 3 journal metadata"),
                "notes": str(row["notes"]),
                "occurred_on": str(row["occurred_on"]),
                "plant_ids": [str(value) for value in row["plant_ids"]],
                "plot_ids": [str(value) for value in row["plot_ids"]],
                "public_id": str(row["public_id"]),
                "title": str(row["title"]),
            }
            for row in journal_rows
        ],
        "media": [
            {
                "asset_id": str(row["asset_id"]),
                "bytes": int(row["bytes"]),
                "height": int(row["height"]),
                "mime_type": str(row["mime_type"]),
                "original_filename": str(row["original_filename"]),
                "preview_storage_key": str(row["preview_storage_key"]),
                "preview_bytes": int(row["preview_bytes"]),
                "sort_order": int(row["sort_order"]),
                "storage_key": str(row["storage_key"]),
                "target_id": str(row["target_id"]),
                "target_type": str(row["target_type"]),
                "width": int(row["width"]),
            }
            for row in media_rows
        ],
        "offline_operations": [dict(row) for row in operation_rows],
        "prior_offline_operations": [dict(row) for row in prior_operation_rows],
        "provider_usage": [
            {
                "feature": str(row["feature"]),
                "request_count": int(row["request_count"]),
                "scope_id": int(row["scope_id"]),
                "scope_type": str(row["scope_type"]),
                "scope_username": str(row["scope_username"] or ""),
                "usage_day": str(row["usage_day"]),
            }
            for row in provider_usage_rows
        ],
        "seen_state": [
            {
                "assignment_seen_growing": (
                    bool(row["assignment_seen_growing"])
                    if row["assignment_seen_growing"] is not None
                    else None
                ),
                "assignment_seen_growing_date": str(row["assignment_seen_growing_date"] or ""),
                "plant_id": str(row["plt_id"]),
                "plot_id": str(row["plot_id"] or ""),
                "seen_growing": (
                    bool(row["seen_growing"]) if row["seen_growing"] is not None else None
                ),
                "seen_growing_date": str(row["seen_growing_date"] or ""),
            }
            for row in seen_rows
        ],
    }


def _phase_three_fixture_state(conn, optimization_seed: Any) -> dict[str, Any]:
    return {
        "bloom_edit_date": PHASE_THREE_BLOOM_EDIT_DATE,
        "date": PHASE_THREE_DATE,
        "labels": dict(PHASE_THREE_ORACLE_FIXTURE["labels"]),
        "media": dict(PHASE_THREE_ORACLE_FIXTURE["media"]),
        "operation_slots": dict(PHASE_THREE_ORACLE_FIXTURE["operation_slots"]),
        "oracle": {
            "path": "scripts/e2e/fixtures/complete_journeys_phase_three_oracle.json",
            "schema_version": PHASE_THREE_ORACLE["schema_version"],
            "sha256": PHASE_THREE_ORACLE_SHA256,
        },
        "plant_ids": {
            "harvest": PHASE_TWO_PLANTS["fertilize_mobile"][0],
            "issue": PHASE_TWO_PLANTS["prune_desktop"][0],
            "journal": PHASE_TWO_PLANTS["bloom_desktop"][0],
        },
        "plot_ids": {"alpha": PHASE_TWO_ALPHA_PLOT_ID, "beta": PHASE_TWO_BETA_PLOT_ID},
        "seeded_state": _phase_three_runtime_state(conn, optimization_seed),
    }


def _phase_four_runtime_state(conn, optimization_seed: Any) -> dict[str, Any]:
    gardens = {
        str(row["slug"]): int(row["id"])
        for row in conn.execute(
            "SELECT id, slug FROM gardens WHERE slug = ANY(%s)",
            ([optimization_seed.GARDEN_A_SLUG, optimization_seed.GARDEN_B_SLUG],),
        ).fetchall()
    }
    alpha_id = gardens[optimization_seed.GARDEN_A_SLUG]
    beta_id = gardens[optimization_seed.GARDEN_B_SLUG]
    garden_ids = [alpha_id, beta_id]

    inventory_rows = conn.execute(
        """
        SELECT item.id, item.public_id, item.garden_id, item.plt_id, item.label,
               item.inventory_type, item.unit, item.created_at_ms,
               COALESCE(SUM(tx.delta), 0) AS quantity
        FROM inventory_items item
        LEFT JOIN inventory_transactions tx
          ON tx.item_id = item.id AND tx.garden_id = item.garden_id
        WHERE item.garden_id = ANY(%s)
        GROUP BY item.id
        ORDER BY item.garden_id, item.public_id
        """,
        (garden_ids,),
    ).fetchall()
    transaction_rows = conn.execute(
        """
        SELECT tx.id, tx.item_id, tx.garden_id, item.public_id AS item_public_id,
               tx.delta, tx.reason, tx.source_name, tx.cost_minor, tx.occurred_on,
               tx.storage_location, tx.notes, actor.username AS actor_username,
               journal.public_id AS journal_public_id, tx.created_at_ms
        FROM inventory_transactions tx
        JOIN inventory_items item
          ON item.id = tx.item_id AND item.garden_id = tx.garden_id
        LEFT JOIN auth_users actor ON actor.id = tx.actor_user_id
        LEFT JOIN garden_journal_entries journal ON journal.id = tx.journal_entry_id
        WHERE tx.garden_id = ANY(%s)
        ORDER BY tx.garden_id, tx.id
        """,
        (garden_ids,),
    ).fetchall()
    procurement_rows = conn.execute(
        """
        SELECT procurement.id, procurement.public_id, procurement.garden_id,
               procurement.label, procurement.inventory_type, procurement.linked_plt_id,
               procurement.linked_plot_id, procurement.vendor_name, procurement.vendor_url,
               procurement.status, procurement.cost_minor, procurement.currency,
               procurement.quantity, procurement.unit, procurement.ordered_on,
               procurement.expected_on, procurement.received_on, procurement.notes,
               procurement.metadata_json, procurement.receipt_inventory_item_id,
               procurement.receipt_inventory_transaction_id, recipient.username AS received_by,
               procurement.received_at_ms, creator.username AS created_by,
               procurement.created_at_ms, procurement.updated_at_ms
        FROM procurement_items procurement
        LEFT JOIN auth_users creator ON creator.id = procurement.created_by_user_id
        LEFT JOIN auth_users recipient ON recipient.id = procurement.received_by_user_id
        WHERE procurement.garden_id = ANY(%s)
        ORDER BY procurement.garden_id, procurement.public_id
        """,
        (garden_ids,),
    ).fetchall()
    goal_rows = conn.execute(
        """
        SELECT key, value
        FROM app_settings
        WHERE key LIKE 'planner_goal:%'
        ORDER BY key
        """
    ).fetchall()
    workflow_rows = conn.execute(
        """
        SELECT task.id, task.public_id, task.garden_id, task.task_type, task.title,
               task.description, task.status, task.due_on, task.rule_source,
               task.metadata_json, creator.username AS created_by,
               task.created_at_ms, task.updated_at_ms,
               COALESCE(array_agg(DISTINCT plant.plt_id)
                 FILTER (WHERE plant.plt_id IS NOT NULL), '{}') AS plant_ids,
               COALESCE(array_agg(DISTINCT plot.plot_id)
                 FILTER (WHERE plot.plot_id IS NOT NULL), '{}') AS plot_ids
        FROM garden_tasks task
        LEFT JOIN auth_users creator ON creator.id = task.created_by_user_id
        LEFT JOIN garden_task_plants plant ON plant.task_id = task.id
        LEFT JOIN garden_task_plots plot ON plot.task_id = task.id
        WHERE task.garden_id = ANY(%s) AND task.rule_source LIKE %s
        GROUP BY task.id, creator.username
        ORDER BY task.garden_id, task.rule_source
        """,
        (garden_ids, "workflow:%"),
    ).fetchall()

    def optional_int(value: object) -> int | None:
        return int(value) if value is not None else None

    return {
        "garden_ids": {"alpha": alpha_id, "beta": beta_id},
        "inventory_items": [
            {
                "created_at_ms": int(row["created_at_ms"]),
                "garden_id": int(row["garden_id"]),
                "inventory_type": str(row["inventory_type"]),
                "label": str(row["label"] or ""),
                "plant_id": str(row["plt_id"]) if row["plt_id"] else None,
                "public_id": str(row["public_id"]),
                "quantity": str(row["quantity"]),
                "row_id": int(row["id"]),
                "unit": str(row["unit"]),
            }
            for row in inventory_rows
        ],
        "inventory_transactions": [
            {
                "actor_username": str(row["actor_username"])
                if row["actor_username"] is not None
                else None,
                "cost_minor": optional_int(row["cost_minor"]),
                "created_at_ms": int(row["created_at_ms"]),
                "delta": str(row["delta"]),
                "garden_id": int(row["garden_id"]),
                "item_public_id": str(row["item_public_id"]),
                "journal_public_id": str(row["journal_public_id"])
                if row["journal_public_id"] is not None
                else None,
                "notes": str(row["notes"] or ""),
                "occurred_on": str(row["occurred_on"]),
                "reason": str(row["reason"] or ""),
                "row_id": int(row["id"]),
                "source_name": str(row["source_name"] or ""),
                "storage_location": str(row["storage_location"] or ""),
            }
            for row in transaction_rows
        ],
        "planner_goal_preferences": [
            {"key": str(row["key"]), "value": str(row["value"])} for row in goal_rows
        ],
        "procurement_items": [
            {
                "cost_minor": int(row["cost_minor"]),
                "created_at_ms": int(row["created_at_ms"]),
                "created_by": str(row["created_by"]) if row["created_by"] else None,
                "currency": str(row["currency"]),
                "expected_on": str(row["expected_on"]) if row["expected_on"] else None,
                "garden_id": int(row["garden_id"]),
                "inventory_type": str(row["inventory_type"]),
                "label": str(row["label"]),
                "linked_plant_id": str(row["linked_plt_id"]) if row["linked_plt_id"] else None,
                "linked_plot_id": str(row["linked_plot_id"]) if row["linked_plot_id"] else None,
                "metadata": _json_object(
                    row["metadata_json"] or "{}", label="Phase 4 procurement metadata"
                ),
                "notes": str(row["notes"] or ""),
                "ordered_on": str(row["ordered_on"]) if row["ordered_on"] else None,
                "public_id": str(row["public_id"]),
                "quantity": str(row["quantity"]),
                "receipt_inventory_item_id": optional_int(row["receipt_inventory_item_id"]),
                "receipt_inventory_transaction_id": optional_int(
                    row["receipt_inventory_transaction_id"]
                ),
                "received_at_ms": optional_int(row["received_at_ms"]),
                "received_by": str(row["received_by"]) if row["received_by"] else None,
                "received_on": str(row["received_on"]) if row["received_on"] else None,
                "row_id": int(row["id"]),
                "status": str(row["status"]),
                "unit": str(row["unit"]),
                "updated_at_ms": int(row["updated_at_ms"]),
                "vendor_name": str(row["vendor_name"] or ""),
                "vendor_url": str(row["vendor_url"] or ""),
            }
            for row in procurement_rows
        ],
        "report_source_rows": {
            "harvest": [
                {
                    "garden_id": int(row["garden_id"]),
                    "occurred_on": str(row["occurred_on"]),
                    "public_id": str(row["public_id"]),
                    "quantity": str(row["quantity"]),
                    "unit": str(row["unit"]),
                }
                for row in conn.execute(
                    """SELECT public_id, garden_id, occurred_on, quantity, unit
                       FROM harvest_entries WHERE garden_id = ANY(%s)
                       ORDER BY garden_id, public_id""",
                    (garden_ids,),
                ).fetchall()
            ],
            "issues": [
                {
                    "follow_up_on": str(row["follow_up_on"]) if row["follow_up_on"] else None,
                    "garden_id": int(row["garden_id"]),
                    "public_id": str(row["public_id"]),
                    "status": str(row["status"]),
                }
                for row in conn.execute(
                    """SELECT public_id, garden_id, status, follow_up_on
                       FROM garden_issues WHERE garden_id = ANY(%s)
                       ORDER BY garden_id, public_id""",
                    (garden_ids,),
                ).fetchall()
            ],
            "plots": [
                {
                    "garden_id": int(row["garden_id"]),
                    "plot_id": str(row["plot_id"]),
                    "plot_kind": str(row["plot_kind"]),
                    "zone_code": str(row["zone_code"] or ""),
                }
                for row in conn.execute(
                    """SELECT ownership.garden_id, plot.plot_id, plot.plot_kind, plot.zone_code
                       FROM plots plot
                       JOIN plot_ownership ownership ON ownership.plot_id = plot.plot_id
                       WHERE ownership.garden_id = ANY(%s)
                       ORDER BY ownership.garden_id, plot.plot_id""",
                    (garden_ids,),
                ).fetchall()
            ],
            "tasks": [
                {
                    "due_on": str(row["due_on"]),
                    "garden_id": int(row["garden_id"]),
                    "public_id": str(row["public_id"]),
                    "rule_source": str(row["rule_source"] or ""),
                    "snoozed_until": str(row["snoozed_until"]) if row["snoozed_until"] else None,
                    "status": str(row["status"]),
                }
                for row in conn.execute(
                    """SELECT public_id, garden_id, status, due_on, snoozed_until, rule_source
                       FROM garden_tasks WHERE garden_id = ANY(%s)
                       ORDER BY garden_id, public_id""",
                    (garden_ids,),
                ).fetchall()
            ],
        },
        "workflow_tasks": [
            {
                "created_at_ms": int(row["created_at_ms"]),
                "created_by": str(row["created_by"]) if row["created_by"] else None,
                "description": str(row["description"] or ""),
                "due_on": str(row["due_on"]),
                "garden_id": int(row["garden_id"]),
                "metadata": _json_object(
                    row["metadata_json"] or "{}", label="Phase 4 workflow metadata"
                ),
                "plant_ids": sorted(str(value) for value in row["plant_ids"]),
                "plot_ids": sorted(str(value) for value in row["plot_ids"]),
                "public_id": str(row["public_id"]),
                "row_id": int(row["id"]),
                "rule_source": str(row["rule_source"]),
                "status": str(row["status"]),
                "task_type": str(row["task_type"]),
                "title": str(row["title"]),
                "updated_at_ms": int(row["updated_at_ms"]),
            }
            for row in workflow_rows
        ],
    }


def _phase_four_fixture_state() -> dict[str, Any]:
    return {
        **PHASE_FOUR_ORACLE_FIXTURE,
        "oracle": {
            "path": "scripts/e2e/fixtures/complete_journeys_phase_four_oracle.json",
            "schema_version": int(PHASE_FOUR_ORACLE["schema_version"]),
            "sha256": PHASE_FOUR_ORACLE_SHA256,
        },
        "support": dict(PHASE_FOUR_ORACLE["phase_four"]["support"]),
    }


def _phase_five_runtime_state(conn, optimization_seed: Any) -> dict[str, Any]:
    snapshot_at_ms = current_timestamp_ms()
    tracked_usernames = [
        ADMIN_USERNAME,
        EDITOR_LOGIN[0],
        VIEWER_LOGIN[0],
        PHASE_FIVE_INVITEE_LOGIN[0],
        PHASE_FIVE_VIEWER_INVITEE_LOGIN[0],
    ]
    user_rows = conn.execute(
        """
        SELECT users.id, users.username, users.role, users.is_active,
               users.password_auth_disabled, users.mfa_totp_enabled,
               users.must_change_password,
               COUNT(DISTINCT passkeys.id) AS passkey_count,
               COUNT(DISTINCT sessions.token_hash) AS session_count,
               COUNT(DISTINCT recovery.id) FILTER (WHERE recovery.used_at_ms IS NULL)
                   AS unused_recovery_count,
               COUNT(DISTINCT pending.user_id) AS pending_enrollment_count
        FROM auth_users users
        LEFT JOIN auth_passkeys passkeys ON passkeys.user_id = users.id
        LEFT JOIN auth_sessions sessions ON sessions.user_id = users.id
        LEFT JOIN auth_mfa_recovery_codes recovery ON recovery.user_id = users.id
        LEFT JOIN auth_mfa_pending_enrollments pending ON pending.user_id = users.id
        WHERE users.username = ANY(%s)
        GROUP BY users.id
        ORDER BY users.username
        """,
        (tracked_usernames,),
    ).fetchall()
    auth_user_projection_rows = conn.execute(
        """
        SELECT users.username, creator.username AS creator_username, users.role,
               users.is_active, users.password_hash IS NOT NULL AS has_password,
               users.password_auth_disabled,
               users.passkey_user_handle IS NOT NULL AS has_passkey_handle,
               users.passkey_prompt_dismissed_until_ms, users.must_change_password,
               users.deactivated_at, users.deactivated_reason, users.created_at,
               users.last_login_at, users.mfa_totp_secret IS NOT NULL AS has_mfa_secret,
               users.mfa_totp_enabled, users.mfa_enrolled_at, users.language,
               users.last_totp_counter, users.subscription_tier
        FROM auth_users users
        LEFT JOIN auth_users creator ON creator.id = users.created_by_user_id
        ORDER BY users.username
        """
    ).fetchall()
    auth_session_projection_rows = conn.execute(
        """
        SELECT sessions.token_hash, users.username, sessions.expires_at_ms,
               sessions.created_at_ms, sessions.last_seen_at_ms,
               sessions.reauthenticated_at_ms, sessions.mfa_authenticated_at_ms,
               sessions.mfa_setup_required, sessions.device_label, sessions.location_hint
        FROM auth_sessions sessions
        JOIN auth_users users ON users.id = sessions.user_id
        ORDER BY users.username, sessions.created_at_ms, sessions.token_hash
        """
    ).fetchall()
    invitation_rows = conn.execute(
        """
        SELECT 'personal_garden' AS scope, NULL::text AS garden_slug,
               invitation.id, invitation.invitee_username, invitation.role,
               invitation.created_at_ms, invitation.expires_at_ms,
               invitation.accepted_at_ms, invitation.revoked_at_ms,
               accepted.username AS accepted_username
        FROM auth_user_invitations invitation
        LEFT JOIN auth_users accepted ON accepted.id = invitation.accepted_user_id
        WHERE invitation.invitee_username LIKE 'complete_journeys_e2e_phase_five%%'
        UNION ALL
        SELECT 'garden' AS scope, gardens.slug AS garden_slug,
               invitation.id, invitation.invitee_username, invitation.role,
               invitation.created_at_ms, invitation.expires_at_ms,
               invitation.accepted_at_ms, invitation.revoked_at_ms,
               accepted.username AS accepted_username
        FROM garden_invitations invitation
        JOIN gardens ON gardens.id = invitation.garden_id
        LEFT JOIN auth_users accepted ON accepted.id = invitation.accepted_user_id
        WHERE invitation.invitee_username LIKE 'complete_journeys_e2e_phase_five%%'
        ORDER BY scope, id
        """
    ).fetchall()
    passkey_rows = conn.execute(
        """
        SELECT passkeys.id, users.username, passkeys.nickname,
               passkeys.credential_device_type, passkeys.credential_backed_up,
               passkeys.created_at_ms, passkeys.updated_at_ms, passkeys.last_used_at_ms
        FROM auth_passkeys passkeys
        JOIN auth_users users ON users.id = passkeys.user_id
        WHERE users.username = ANY(%s)
        ORDER BY users.username, passkeys.id
        """,
        (tracked_usernames,),
    ).fetchall()
    membership_rows = conn.execute(
        """
        SELECT gardens.slug, users.username, memberships.role
        FROM garden_memberships memberships
        JOIN gardens ON gardens.id = memberships.garden_id
        JOIN auth_users users ON users.id = memberships.user_id
        WHERE users.username = ANY(%s)
        ORDER BY gardens.slug, users.username
        """,
        (tracked_usernames,),
    ).fetchall()
    setting_rows = conn.execute(
        """
        SELECT users.username, meanings.pattern, meanings.label, meanings.description
        FROM auth_user_plot_assignment_meanings meanings
        JOIN auth_users users ON users.id = meanings.user_id
        WHERE users.username = ANY(%s)
        ORDER BY users.username, meanings.pattern
        """,
        (tracked_usernames,),
    ).fetchall()
    challenge_rows = conn.execute(
        """
        SELECT challenges.id, challenges.token_hash, challenges.flow, users.username,
               challenges.session_token_hash IS NOT NULL AS has_session_binding,
               challenges.invitation_token_hash IS NOT NULL AS has_invitation_binding,
               challenges.invitation_scope, challenges.invitee_username,
               challenges.created_at_ms, challenges.expires_at_ms, challenges.used_at_ms
        FROM auth_passkey_challenges challenges
        LEFT JOIN auth_users users ON users.id = challenges.user_id
        ORDER BY challenges.id
        """
    ).fetchall()
    runtime_flag_rows = conn.execute(
        """
        SELECT key, value
        FROM security_runtime_flags
        WHERE key IN ('emergency_read_only', 'emergency_read_only_expires_at_ms')
        ORDER BY key
        """
    ).fetchall()
    alpha_id = int(
        conn.execute(
            "SELECT id FROM gardens WHERE slug = %s",
            (optimization_seed.GARDEN_A_SLUG,),
        ).fetchone()["id"]
    )

    def optional_int(value: object) -> int | None:
        return int(value) if value is not None else None

    user_categories = {
        ADMIN_USERNAME: "fixture_admin",
        EDITOR_LOGIN[0]: "fixture_editor",
        VIEWER_LOGIN[0]: "fixture_viewer",
        ONBOARDING_LOGIN[0]: "fixture_onboarding",
        MOBILE_ONBOARDING_LOGIN[0]: "fixture_onboarding_mobile",
        PHASE_FIVE_INVITEE_LOGIN[0]: "phase_five_editor_invitee",
        PHASE_FIVE_VIEWER_INVITEE_LOGIN[0]: "phase_five_viewer_invitee",
    }

    def opaque_identity(namespace: str, value: object) -> str:
        return sha256(f"{namespace}:{value}".encode()).hexdigest()

    def user_category(username: object) -> str:
        if username is None:
            return "unbound"
        return user_categories.get(str(username), "untracked_user")

    def optional_text(value: object) -> str | None:
        return str(value) if value is not None else None

    auth_users_projection = [
        {
            "category": user_category(row["username"]),
            "created_at": str(row["created_at"]),
            "creator_identity_digest": (
                opaque_identity("auth-user", row["creator_username"])
                if row["creator_username"] is not None
                else None
            ),
            "deactivated_at": optional_text(row["deactivated_at"]),
            "deactivated_reason": optional_text(row["deactivated_reason"]),
            "has_mfa_secret": bool(row["has_mfa_secret"]),
            "has_passkey_handle": bool(row["has_passkey_handle"]),
            "has_password": bool(row["has_password"]),
            "identity_digest": opaque_identity("auth-user", row["username"]),
            "is_active": bool(row["is_active"]),
            "language": str(row["language"]),
            "last_login_at": optional_text(row["last_login_at"]),
            "last_totp_counter": int(row["last_totp_counter"]),
            "mfa_enrolled_at": optional_text(row["mfa_enrolled_at"]),
            "mfa_totp_enabled": bool(row["mfa_totp_enabled"]),
            "must_change_password": bool(row["must_change_password"]),
            "passkey_prompt_dismissed_until_ms": int(row["passkey_prompt_dismissed_until_ms"]),
            "password_auth_disabled": bool(row["password_auth_disabled"]),
            "role": str(row["role"]),
            "subscription_tier": str(row["subscription_tier"]),
        }
        for row in auth_user_projection_rows
    ]
    auth_sessions_projection = [
        {
            "category": user_category(row["username"]),
            "created_at_ms": int(row["created_at_ms"]),
            "device_label": str(row["device_label"] or ""),
            "expires_at_ms": int(row["expires_at_ms"]),
            "identity_digest": opaque_identity("auth-session", row["token_hash"]),
            "last_seen_at_ms": int(row["last_seen_at_ms"]),
            "location_hint": str(row["location_hint"] or ""),
            "mfa_authenticated_at_ms": int(row["mfa_authenticated_at_ms"]),
            "mfa_setup_required": bool(row["mfa_setup_required"]),
            "reauthenticated_at_ms": int(row["reauthenticated_at_ms"]),
            "user_identity_digest": opaque_identity("auth-user", row["username"]),
        }
        for row in auth_session_projection_rows
    ]
    session_counts: dict[str, dict[str, object]] = {
        row["identity_digest"]: {
            "category": row["category"],
            "count": 0,
            "user_identity_digest": row["identity_digest"],
        }
        for row in auth_users_projection
    }
    for row in auth_sessions_projection:
        session_counts[row["user_identity_digest"]]["count"] = (
            int(session_counts[row["user_identity_digest"]]["count"]) + 1
        )
    challenge_projection = []
    for row in challenge_rows:
        invitation_bound = bool(row["has_invitation_binding"])
        owner_name = row["username"] if row["username"] is not None else row["invitee_username"]
        used_at_ms = optional_int(row["used_at_ms"])
        created_at_ms = int(row["created_at_ms"])
        expires_at_ms = int(row["expires_at_ms"])
        challenge_projection.append(
            {
                "consumed_state": (
                    "unused"
                    if used_at_ms is None
                    else "consumed_valid"
                    if created_at_ms <= used_at_ms < expires_at_ms
                    else "consumed_invalid"
                ),
                "flow": str(row["flow"]),
                "expires_at_ms": expires_at_ms,
                "identity_digest": opaque_identity("passkey-challenge", row["token_hash"]),
                "domain_identity_digest": sha256(
                    json.dumps(
                        {"id": int(row["id"])}, separators=(",", ":"), sort_keys=True
                    ).encode("utf-8")
                ).hexdigest(),
                "invitation_binding_present": invitation_bound,
                "invitation_scope": (str(row["invitation_scope"]) if invitation_bound else None),
                "lifetime_valid": expires_at_ms > created_at_ms,
                "owner_category": user_category(owner_name),
                "session_binding_present": bool(row["has_session_binding"]),
            }
        )

    return {
        "alpha_garden_id": alpha_id,
        "auth_sessions_projection": auth_sessions_projection,
        "auth_users_projection": auth_users_projection,
        "challenge_projection": challenge_projection,
        "invitations": [
            {
                "accepted_at_ms": optional_int(row["accepted_at_ms"]),
                "accepted_username": (
                    str(row["accepted_username"]) if row["accepted_username"] is not None else None
                ),
                "created_at_ms": int(row["created_at_ms"]),
                "expires_at_ms": int(row["expires_at_ms"]),
                "garden_slug": str(row["garden_slug"]) if row["garden_slug"] else None,
                "invitee_username": str(row["invitee_username"]),
                "revoked_at_ms": optional_int(row["revoked_at_ms"]),
                "role": str(row["role"]),
                "row_id": int(row["id"]),
                "scope": str(row["scope"]),
            }
            for row in invitation_rows
        ],
        "memberships": [
            {
                "garden_slug": str(row["slug"]),
                "role": str(row["role"]),
                "username": str(row["username"]),
            }
            for row in membership_rows
        ],
        "passkeys": [
            {
                "backed_up": bool(row["credential_backed_up"]),
                "created_at_ms": int(row["created_at_ms"]),
                "device_type": str(row["credential_device_type"] or ""),
                "last_used_at_ms": optional_int(row["last_used_at_ms"]),
                "nickname": str(row["nickname"]),
                "row_id": int(row["id"]),
                "updated_at_ms": int(row["updated_at_ms"]),
                "username": str(row["username"]),
            }
            for row in passkey_rows
        ],
        "runtime_flags": {str(row["key"]): str(row["value"]) for row in runtime_flag_rows},
        "snapshot_at_ms": snapshot_at_ms,
        "session_counts_by_user": sorted(
            session_counts.values(), key=lambda row: str(row["user_identity_digest"])
        ),
        "settings": [
            {
                "description": str(row["description"] or ""),
                "label": str(row["label"]),
                "pattern": str(row["pattern"]),
                "username": str(row["username"]),
            }
            for row in setting_rows
        ],
        "users": [
            {
                "is_active": bool(row["is_active"]),
                "mfa_enabled": bool(row["mfa_totp_enabled"]),
                "must_change_password": bool(row["must_change_password"]),
                "passkey_count": int(row["passkey_count"]),
                "password_auth_disabled": bool(row["password_auth_disabled"]),
                "pending_enrollment_count": int(row["pending_enrollment_count"]),
                "role": str(row["role"]),
                "session_count": int(row["session_count"]),
                "unused_recovery_count": int(row["unused_recovery_count"]),
                "username": str(row["username"]),
            }
            for row in user_rows
        ],
    }


def _phase_five_fixture_state() -> dict[str, Any]:
    return {
        **PHASE_FIVE_ORACLE_FIXTURE,
        "oracle": {
            "path": "scripts/e2e/fixtures/complete_journeys_phase_five_oracle.json",
            "schema_version": int(PHASE_FIVE_ORACLE["schema_version"]),
            "sha256": PHASE_FIVE_ORACLE_SHA256,
        },
        "support": dict(PHASE_FIVE_ORACLE["phase_five"]["support"]),
    }


def _phase_six_fixture_state() -> dict[str, Any]:
    return {
        "fixture": dict(PHASE_SIX_ORACLE["phase_six"]["fixture"]),
        "oracle": {
            "path": "scripts/e2e/fixtures/complete_journeys_phase_six_oracle.json",
            "schema_version": PHASE_SIX_ORACLE["schema_version"],
            "sha256": PHASE_SIX_ORACLE_SHA256,
        },
        "support": dict(PHASE_SIX_ORACLE["phase_six"]["support"]),
    }


def _phase_seven_runtime_state(conn, optimization_seed: Any) -> dict[str, Any]:
    gardens = {
        str(row["slug"]): int(row["id"])
        for row in conn.execute(
            "SELECT id, slug FROM gardens WHERE slug = ANY(%s)",
            ([optimization_seed.GARDEN_A_SLUG, optimization_seed.GARDEN_B_SLUG],),
        ).fetchall()
    }
    alpha_id = gardens[optimization_seed.GARDEN_A_SLUG]
    usage_rows = conn.execute(
        """
        SELECT usage.feature, usage.scope_type, usage.scope_id, usage.request_count,
               users.username AS scope_username
        FROM provider_daily_usage usage
        LEFT JOIN auth_users users
          ON usage.scope_type = 'user' AND users.id = usage.scope_id
        WHERE usage.feature = 'ai-garden-chat'
        ORDER BY usage.scope_type, usage.scope_id
        """
    ).fetchall()
    weather_row = conn.execute(
        "SELECT fetched_at_ms, forecast_json FROM weather_cache WHERE garden_id = %s",
        (alpha_id,),
    ).fetchone()
    weather = (
        {
            "fetched_at_ms": int(weather_row["fetched_at_ms"]),
            "forecast_json": str(weather_row["forecast_json"]),
        }
        if weather_row is not None
        else None
    )
    provider_setting_rows = conn.execute(
        """
        SELECT key, value
        FROM app_settings
        WHERE key = ANY(%s)
        ORDER BY key
        """,
        (
            [
                "ai_provider",
                "openai_fast_model",
                "openai_model",
            ],
        ),
    ).fetchall()
    provider_secret_rows = conn.execute(
        """
        SELECT key
        FROM app_secrets
        WHERE key = ANY(%s)
        ORDER BY key
        """,
        (
            [
                "openai_api_key",
                "plantnet_api_key",
            ],
        ),
    ).fetchall()
    return {
        "alpha": {
            # A location edit can legitimately invalidate this cache. Phase 7
            # prepares it explicitly before its browser journey begins.
            "weather": weather,
        },
        "beta": {},
        "provider_usage": [
            {
                "feature": str(row["feature"]),
                "request_count": int(row["request_count"]),
                "scope_id": int(row["scope_id"]),
                "scope_type": str(row["scope_type"]),
                "scope_username": str(row["scope_username"] or ""),
            }
            for row in usage_rows
        ],
        "provider_settings": {
            "database_secrets": [str(row["key"]) for row in provider_secret_rows],
            "database_settings": [
                {"key": str(row["key"]), "value": str(row["value"])}
                for row in provider_setting_rows
            ],
        },
    }


def _phase_seven_fixture_state() -> dict[str, Any]:
    return {
        "fixture": dict(PHASE_SEVEN_ORACLE["phase_seven"]["fixture"]),
        "oracle": {
            "path": "scripts/e2e/fixtures/complete_journeys_phase_seven_oracle.json",
            "schema_version": PHASE_SEVEN_ORACLE["schema_version"],
            "sha256": PHASE_SEVEN_ORACLE_SHA256,
        },
        "support": dict(PHASE_SEVEN_ORACLE["phase_seven"]["support"]),
    }


def _phase_eight_runtime_state(conn) -> dict[str, Any]:
    task = conn.execute(
        """
        SELECT task_value.public_id, task_value.status, task_value.completed_at_ms,
               task_value.updated_at_ms, completed_by.username AS completed_by_username,
               ARRAY(
                   SELECT link.plt_id FROM garden_task_plants link
                   WHERE link.task_id = task_value.id ORDER BY link.plt_id
               ) AS plant_ids,
               ARRAY(
                   SELECT link.plot_id FROM garden_task_plots link
                   WHERE link.task_id = task_value.id ORDER BY link.plot_id
               ) AS plot_ids
        FROM garden_tasks task_value
        LEFT JOIN auth_users completed_by ON completed_by.id = task_value.completed_by_user_id
        WHERE task_value.public_id = %s
        """,
        (PHASE_EIGHT_COMPLETION_TASK_PUBLIC_ID,),
    ).fetchone()
    if task is None:
        raise RuntimeError("Phase 8 completion-validation task is missing")
    journals = conn.execute(
        """
        SELECT entry.id, entry.public_id, entry.garden_id, entry.event_type,
               entry.occurred_on, entry.metadata_json,
               actor.username AS actor_username,
               ARRAY(
                   SELECT link.plt_id FROM garden_journal_entry_plants link
                   WHERE link.entry_id = entry.id ORDER BY link.plt_id
               ) AS plant_ids,
               ARRAY(
                   SELECT link.plot_id FROM garden_journal_entry_plots link
                   WHERE link.entry_id = entry.id ORDER BY link.plot_id
               ) AS plot_ids
        FROM garden_journal_entries entry
        LEFT JOIN auth_users actor ON actor.id = entry.actor_user_id
        WHERE entry.metadata_json::jsonb ->> 'source_task_id' = %s
        ORDER BY entry.public_id
        """,
        (PHASE_EIGHT_COMPLETION_TASK_PUBLIC_ID,),
    ).fetchall()
    notifications = conn.execute(
        """
        SELECT event.public_id, recipient.username AS recipient_username,
               event.garden_id, event.notification_type, event.target_type,
               event.target_id, event.dismissed, event.cleared_at_ms,
               event.clear_reason,
               to_jsonb(event) - 'cleared_at_ms' - 'clear_reason' AS stable_payload
        FROM notification_events event
        LEFT JOIN auth_users recipient ON recipient.id = event.user_id
        WHERE event.target_type = 'task'
          AND event.target_id = %s
          AND event.notification_type IN ('task_due', 'task_overdue', 'task_upcoming')
        ORDER BY event.public_id
        """,
        (PHASE_EIGHT_COMPLETION_TASK_PUBLIC_ID,),
    ).fetchall()
    return {
        "completion_validation_task": {
            "public_id": str(task["public_id"]),
            "status": str(task["status"]),
            "completed_at_ms": (
                int(task["completed_at_ms"]) if task["completed_at_ms"] is not None else None
            ),
            "completed_by_username": (
                str(task["completed_by_username"])
                if task["completed_by_username"] is not None
                else None
            ),
            "updated_at_ms": int(task["updated_at_ms"]),
            "plant_ids": [str(value) for value in task["plant_ids"]],
            "plot_ids": [str(value) for value in task["plot_ids"]],
        },
        "journal": [
            {
                "public_id": str(entry["public_id"]),
                "garden_id": int(entry["garden_id"]),
                "event_type": str(entry["event_type"]),
                "occurred_on": str(entry["occurred_on"]),
                "metadata": _json_object(entry["metadata_json"], label="Phase 8 journal metadata"),
                "actor_username": (
                    str(entry["actor_username"]) if entry["actor_username"] is not None else None
                ),
                "plant_ids": [str(value) for value in entry["plant_ids"]],
                "plot_ids": [str(value) for value in entry["plot_ids"]],
            }
            for entry in journals
        ],
        "task_notifications": [
            {
                "public_id": str(event["public_id"]),
                "recipient_username": (
                    str(event["recipient_username"])
                    if event["recipient_username"] is not None
                    else None
                ),
                "garden_id": int(event["garden_id"]),
                "notification_type": str(event["notification_type"]),
                "target_type": str(event["target_type"]),
                "target_id": str(event["target_id"]),
                "dismissed": int(event["dismissed"]),
                "cleared_at_ms": (
                    int(event["cleared_at_ms"]) if event["cleared_at_ms"] is not None else None
                ),
                "clear_reason": (
                    str(event["clear_reason"]) if event["clear_reason"] is not None else None
                ),
                "stable_digest": sha256(
                    json.dumps(
                        event["stable_payload"], separators=(",", ":"), sort_keys=True
                    ).encode("utf-8")
                ).hexdigest(),
            }
            for event in notifications
        ],
    }


def _phase_eight_fixture_state() -> dict[str, Any]:
    return {
        "completion_validation_task": {
            "public_id": PHASE_EIGHT_COMPLETION_TASK_PUBLIC_ID,
            "title": PHASE_EIGHT_COMPLETION_TASK_TITLE,
        },
    }


def _scale_profile_users(conn) -> dict[str, int]:
    expected_roles = {
        ADMIN_USERNAME: "admin",
        EDITOR_LOGIN[0]: "editor",
        VIEWER_LOGIN[0]: "viewer",
    }
    rows = conn.execute(
        "SELECT id, username, role FROM auth_users WHERE username = ANY(%s)",
        (list(expected_roles),),
    ).fetchall()
    observed = {str(row["username"]): row for row in rows}
    if set(observed) != set(expected_roles):
        raise RuntimeError(
            "Complete journey scale profiles require existing admin/editor/viewer users"
        )
    for username, role in expected_roles.items():
        if str(observed[username]["role"]) != role:
            raise RuntimeError(f"Complete journey scale profile role mismatch for {username}")
    return {username: int(observed[username]["id"]) for username in expected_roles}


def _remove_scale_profiles(conn) -> None:
    slugs = [spec["slug"] for gardens in SCALE_PROFILE_SPECS.values() for spec in gardens]
    garden_rows = conn.execute(
        "SELECT id FROM gardens WHERE slug = ANY(%s)",
        (slugs,),
    ).fetchall()
    garden_ids = [int(row["id"]) for row in garden_rows]
    if not garden_ids:
        return
    plant_rows = conn.execute(
        "SELECT plt_id FROM plant_ownership WHERE garden_id = ANY(%s)",
        (garden_ids,),
    ).fetchall()
    plant_ids = [str(row["plt_id"]) for row in plant_rows]
    if plant_ids:
        conn.execute("DELETE FROM plot_plants WHERE plt_id = ANY(%s)", (plant_ids,))
    conn.execute("DELETE FROM gardens WHERE id = ANY(%s)", (garden_ids,))
    if plant_ids:
        conn.execute("DELETE FROM plants WHERE plt_id = ANY(%s)", (plant_ids,))


def _scale_profile_date(profile: str, index: int) -> str:
    anchor = date(2022, 1, 1) if profile == "history-heavy" else date(2026, 1, 1)
    span = 1_460 if profile == "history-heavy" else 365
    return (anchor + timedelta(days=index % span)).isoformat()


def _scale_task_due_date(profile: str, index: int) -> str:
    """Keep the smallest profile on the same actionable Tasks path as large."""
    if profile == "small":
        return "2026-07-12"
    return _scale_profile_date(profile, index)


def _scale_profile_timestamp(
    profile: str,
    index: int,
    *,
    default_step_ms: int,
    history_step_days: int = 1,
) -> int:
    step_ms = history_step_days * 86_400_000 if profile == "history-heavy" else default_step_ms
    return SCALE_PROFILE_NOW_MS - index * step_ms


def _seed_scale_profile_garden(
    conn,
    *,
    profile: str,
    garden_number: int,
    spec: dict[str, Any],
    users: dict[str, int],
) -> None:
    admin_id = users[ADMIN_USERNAME]
    garden = conn.execute(
        """
        INSERT INTO gardens (
            slug, name, grid_rows, grid_cols, latitude, longitude, address,
            onboarding_complete, owner_user_id
        )
        VALUES (%s, %s, 64, 64, 59.9139, 10.7522,
                'Disposable scale profile fixture', 1, %s)
        RETURNING id
        """,
        (spec["slug"], spec["name"], admin_id),
    ).fetchone()
    if not garden:
        raise RuntimeError(f"Failed to create scale profile garden {spec['slug']}")
    garden_id = int(garden["id"])
    executemany(
        conn,
        "INSERT INTO garden_memberships (garden_id, user_id, role) VALUES (%s, %s, %s)",
        (
            (garden_id, users[ADMIN_USERNAME], "admin"),
            (garden_id, users[EDITOR_LOGIN[0]], "editor"),
            (garden_id, users[VIEWER_LOGIN[0]], "viewer"),
        ),
    )

    scale_prefix = f"{profile.replace('-', '_').upper()}-G{garden_number:02d}"
    content_marker = f"{profile.replace('-', ' ').title()} G{garden_number:02d}"
    plant_ids = [
        f"SCALE-{scale_prefix}-PLANT-{index:04d}" for index in range(1, spec["plants"] + 1)
    ]
    plot_ids = [f"SCALE-{scale_prefix}-PLOT-{index:04d}" for index in range(1, spec["plots"] + 1)]
    executemany(
        conn,
        """
        INSERT INTO plants (
            plt_id, name, latin, category, bloom_month, color, hardiness,
            height_cm, light, link, year_planted, seen_growing, care_watering,
            care_soil, care_planting, care_maintenance, care_notes, seen_growing_date
        )
        VALUES (%s, %s, %s, %s, %s, %s, 'H5', %s, %s, '', %s, 1,
                'Water when the top soil is dry', 'Well-drained loam',
                'Plant at deterministic spacing', 'Inspect weekly',
                'Disposable scale profile fixture', %s)
        """,
        (
            (
                plant_id,
                f"Scale {content_marker} Plant {(index % 75) + 1:02d}",
                f"Deterministica species {(index % 40) + 1}",
                ("vegetable", "herb", "flower", "fruit")[index % 4],
                ("May", "June", "July", "August")[index % 4],
                ("#5f8c74", "#ba6658", "#d6a84b", "#6c7fb0")[index % 4],
                30 + index % 170,
                ("full sun", "part sun", "shade")[index % 3],
                str(2022 + index % 4),
                _scale_profile_date(profile, index),
            )
            for index, plant_id in enumerate(plant_ids)
        ),
    )
    executemany(
        conn,
        """
        INSERT INTO plots (
            plot_id, garden_id, zone_code, zone_name, plot_number,
            grid_row, grid_col, sub_zone, notes, color
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s,
                'Disposable scale profile fixture', %s)
        """,
        (
            (
                plot_id,
                garden_id,
                chr(ord("A") + index % 6),
                f"Shared Zone {(index % 8) + 1}",
                index + 1,
                index // 30 + 1,
                index % 30 + 1,
                f"Bed {(index % 24) + 1}",
                ("#5f8c74", "#ba6658", "#d6a84b")[index % 3],
            )
            for index, plot_id in enumerate(plot_ids)
        ),
    )
    executemany(
        conn,
        "INSERT INTO plant_ownership (plt_id, owner_user_id, garden_id) VALUES (%s, %s, %s)",
        ((plant_id, admin_id, garden_id) for plant_id in plant_ids),
    )
    executemany(
        conn,
        "INSERT INTO plot_ownership (plot_id, owner_user_id, garden_id) VALUES (%s, %s, %s)",
        ((plot_id, admin_id, garden_id) for plot_id in plot_ids),
    )
    indoor_plot_id = f"SCALE-{scale_prefix}-INDOOR"
    indoor_room_label = f"Scale {content_marker} Propagation Shelf"
    conn.execute(
        """
        INSERT INTO plots (
            plot_id, garden_id, zone_code, zone_name, plot_number,
            grid_row, grid_col, sub_zone, notes, color, plot_kind, environment
        )
        VALUES (%s, %s, 'I', 'Indoor', 0, NULL, NULL, '',
                'Disposable scale profile indoor fixture', '#6f91a6', 'indoor', 'indoor')
        """,
        (indoor_plot_id, garden_id),
    )
    conn.execute(
        "INSERT INTO plot_ownership (plot_id, owner_user_id, garden_id) VALUES (%s, %s, %s)",
        (indoor_plot_id, admin_id, garden_id),
    )
    executemany(
        conn,
        """
        INSERT INTO plot_plants
            (plot_id, plt_id, quantity, seen_growing, seen_growing_date, room_label)
        VALUES (%s, %s, %s, 1, %s, '')
        """,
        (
            (
                plot_ids[index % len(plot_ids)],
                plant_id,
                1 + index % 4,
                _scale_profile_date(profile, index),
            )
            for index, plant_id in enumerate(plant_ids)
        ),
    )
    conn.execute(
        """
        INSERT INTO plot_plants
            (plot_id, plt_id, quantity, seen_growing, seen_growing_date, room_label)
        VALUES (%s, %s, 3, 1, %s, %s)
        """,
        (
            indoor_plot_id,
            plant_ids[0],
            _scale_profile_date(profile, garden_number),
            indoor_room_label,
        ),
    )
    saved_view_label = f"Scale {content_marker} Indoor View"
    conn.execute(
        """
        INSERT INTO user_saved_views (
            user_id, garden_id, view_type, label, filter_json, is_preset,
            sort_order, created_at_ms, updated_at_ms
        )
        VALUES (%s, %s, 'plants', %s, %s, 0, 1, %s, %s)
        """,
        (
            admin_id,
            garden_id,
            saved_view_label,
            json.dumps(
                {"plot_id": indoor_plot_id, "q": f"Scale {content_marker}"},
                sort_keys=True,
            ),
            SCALE_PROFILE_NOW_MS,
            SCALE_PROFILE_NOW_MS,
        ),
    )

    task_public_ids = [
        f"tsk_scale_{profile.replace('-', '_')}_g{garden_number:02d}_{index:05d}"
        for index in range(1, spec["tasks"] + 1)
    ]
    executemany(
        conn,
        """
        INSERT INTO garden_tasks (
            public_id, garden_id, task_type, title, description, status, severity,
            due_on, rule_source, metadata_json, created_by_user_id,
            completed_by_user_id, completed_at_ms, created_at_ms, updated_at_ms
        )
        VALUES (%s, %s, %s, %s, 'Deterministic scale task', %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s)
        """,
        (
            (
                public_id,
                garden_id,
                ("water", "prune", "fertilize", "harvest")[index % 4],
                f"Scale {content_marker} queued work {(index % 120) + 1:03d}",
                "completed"
                if (
                    (profile == "history-heavy" and index % 3)
                    or (profile in {"large", "multi-garden"} and index % 4 == 0)
                )
                else "pending",
                "high" if index % 11 == 0 else "normal",
                _scale_task_due_date(profile, index),
                f"scale-profile:{profile}",
                json.dumps({"profile": profile, "sequence": index}, sort_keys=True),
                admin_id,
                admin_id
                if (
                    (profile == "history-heavy" and index % 3)
                    or (profile in {"large", "multi-garden"} and index % 4 == 0)
                )
                else None,
                SCALE_PROFILE_NOW_MS - index * 86_400_000
                if (
                    (profile == "history-heavy" and index % 3)
                    or (profile in {"large", "multi-garden"} and index % 4 == 0)
                )
                else None,
                _scale_profile_timestamp(profile, index, default_step_ms=60_000),
                _scale_profile_timestamp(profile, index, default_step_ms=60_000),
            )
            for index, public_id in enumerate(task_public_ids)
        ),
    )
    task_rows = conn.execute(
        "SELECT id, public_id FROM garden_tasks WHERE garden_id = %s ORDER BY public_id",
        (garden_id,),
    ).fetchall()
    executemany(
        conn,
        "INSERT INTO garden_task_plants (task_id, plt_id) VALUES (%s, %s)",
        (
            (int(row["id"]), plant_ids[index % len(plant_ids)])
            for index, row in enumerate(task_rows)
        ),
    )
    executemany(
        conn,
        "INSERT INTO garden_task_plots (task_id, plot_id) VALUES (%s, %s)",
        ((int(row["id"]), plot_ids[index % len(plot_ids)]) for index, row in enumerate(task_rows)),
    )

    journal_public_ids = [
        f"jrn_scale_{profile.replace('-', '_')}_g{garden_number:02d}_{index:05d}"
        for index in range(1, spec["journal"] + 1)
    ]
    executemany(
        conn,
        """
        INSERT INTO garden_journal_entries (
            public_id, garden_id, event_type, occurred_on, title, notes,
            metadata_json, actor_user_id, created_at_ms, updated_at_ms
        )
        VALUES (%s, %s, %s, %s, %s, 'Deterministic multi-season observation',
                %s, %s, %s, %s)
        """,
        (
            (
                public_id,
                garden_id,
                ("observed", "watered", "fertilized", "harvested")[index % 4],
                _scale_profile_date(profile, index * 2),
                f"Scale {content_marker} journal {(index % 180) + 1:03d}",
                json.dumps({"profile": profile, "season": index % 4}, sort_keys=True),
                admin_id,
                _scale_profile_timestamp(
                    profile, index, default_step_ms=120_000, history_step_days=2
                ),
                _scale_profile_timestamp(
                    profile, index, default_step_ms=120_000, history_step_days=2
                ),
            )
            for index, public_id in enumerate(journal_public_ids)
        ),
    )
    journal_rows = conn.execute(
        "SELECT id FROM garden_journal_entries WHERE garden_id = %s ORDER BY public_id",
        (garden_id,),
    ).fetchall()
    executemany(
        conn,
        "INSERT INTO garden_journal_entry_plants (entry_id, plt_id) VALUES (%s, %s)",
        (
            (int(row["id"]), plant_ids[index % len(plant_ids)])
            for index, row in enumerate(journal_rows)
        ),
    )

    issue_public_ids = [
        f"iss_scale_{profile.replace('-', '_')}_g{garden_number:02d}_{index:05d}"
        for index in range(1, spec["issues"] + 1)
    ]
    executemany(
        conn,
        """
        INSERT INTO garden_issues (
            public_id, garden_id, issue_type, title, description, severity, status,
            suspected_cause, treatment_plan, metadata_json, created_by_user_id,
            created_at_ms, updated_at_ms
        )
        VALUES (%s, %s, %s, %s, 'Deterministic scale issue', %s, %s,
                'Scale fixture cause', 'Scale fixture treatment', %s, %s, %s, %s)
        """,
        (
            (
                public_id,
                garden_id,
                ("pest", "disease", "damage")[index % 3],
                f"Scale {content_marker} issue {(index % 60) + 1:02d}",
                "critical" if index % 7 == 0 else "normal",
                "resolved" if profile == "history-heavy" and index % 2 else "open",
                json.dumps({"profile": profile, "sequence": index}, sort_keys=True),
                admin_id,
                _scale_profile_timestamp(
                    profile, index, default_step_ms=180_000, history_step_days=7
                ),
                _scale_profile_timestamp(
                    profile, index, default_step_ms=180_000, history_step_days=7
                ),
            )
            for index, public_id in enumerate(issue_public_ids)
        ),
    )
    issue_rows = conn.execute(
        "SELECT id FROM garden_issues WHERE garden_id = %s ORDER BY public_id",
        (garden_id,),
    ).fetchall()
    executemany(
        conn,
        "INSERT INTO garden_issue_plants (issue_id, plt_id) VALUES (%s, %s)",
        (
            (int(row["id"]), plant_ids[index % len(plant_ids)])
            for index, row in enumerate(issue_rows)
        ),
    )

    harvest_public_ids = [
        f"hrv_scale_{profile.replace('-', '_')}_g{garden_number:02d}_{index:05d}"
        for index in range(1, spec["harvest"] + 1)
    ]
    executemany(
        conn,
        """
        INSERT INTO harvest_entries (
            public_id, garden_id, occurred_on, quantity, unit, quality, notes,
            metadata_json, actor_user_id, created_at_ms, updated_at_ms
        )
        VALUES (%s, %s, %s, %s, 'kg', %s, 'Deterministic scale harvest',
                %s, %s, %s, %s)
        """,
        (
            (
                public_id,
                garden_id,
                _scale_profile_date(profile, index * 3),
                round(0.25 + (index % 20) * 0.1, 2),
                ("good", "excellent", "fair")[index % 3],
                json.dumps({"profile": profile, "season": index % 4}, sort_keys=True),
                admin_id,
                SCALE_PROFILE_NOW_MS - index * 240_000,
                SCALE_PROFILE_NOW_MS - index * 240_000,
            )
            for index, public_id in enumerate(harvest_public_ids)
        ),
    )
    harvest_rows = conn.execute(
        "SELECT id FROM harvest_entries WHERE garden_id = %s ORDER BY public_id",
        (garden_id,),
    ).fetchall()
    executemany(
        conn,
        "INSERT INTO harvest_entry_plants (entry_id, plt_id) VALUES (%s, %s)",
        (
            (int(row["id"]), plant_ids[index % len(plant_ids)])
            for index, row in enumerate(harvest_rows)
        ),
    )

    asset_ids = [
        f"media_scale_{profile.replace('-', '_')}_g{garden_number:02d}_{index:05d}"
        for index in range(1, spec["media"] + 1)
    ]
    executemany(
        conn,
        """
        INSERT INTO media_assets (
            asset_id, garden_id, storage_key, preview_storage_key, original_filename,
            mime_type, bytes, width, height, created_at_ms, actor_user_id
        )
        VALUES (%s, %s, %s, %s, %s, 'image/png', %s, %s, %s, %s, %s)
        """,
        (
            (
                asset_id,
                garden_id,
                f"original/scale/{profile}/g{garden_number:02d}/{index:05d}.png",
                f"preview/scale/{profile}/g{garden_number:02d}/{index:05d}.png",
                f"scale-{index:05d}.png",
                128 + index % 64,
                64 + index % 16,
                64 + index % 16,
                SCALE_PROFILE_NOW_MS - index * 300_000,
                admin_id,
            )
            for index, asset_id in enumerate(asset_ids)
        ),
    )
    executemany(
        conn,
        """
        INSERT INTO media_links (asset_id, target_type, target_id, sort_order)
        VALUES (%s, 'plant', %s, 0)
        """,
        ((asset_id, plant_ids[index % len(plant_ids)]) for index, asset_id in enumerate(asset_ids)),
    )

    executemany(
        conn,
        """
        INSERT INTO notification_events (
            public_id, garden_id, user_id, notification_type, title, body,
            target_type, target_id, metadata_json, dismissed, created_at_ms
        )
        VALUES (%s, %s, %s, %s, %s, 'Deterministic queued work notification',
                'task', %s, %s, %s, %s)
        """,
        (
            (
                f"note_scale_{profile.replace('-', '_')}_g{garden_number:02d}_{index:05d}",
                garden_id,
                (users[ADMIN_USERNAME], users[EDITOR_LOGIN[0]], users[VIEWER_LOGIN[0]])[index % 3],
                "system"
                if profile == "history-heavy" and index == 0
                else ("task_due" if index % 2 else "task_overdue"),
                f"Scale {content_marker} inbox proof"
                if profile == "history-heavy" and index == 0
                else (f"Scale {content_marker} notification {(index % 90) + 1:02d}"),
                task_public_ids[index % len(task_public_ids)],
                json.dumps({"profile": profile, "sequence": index}, sort_keys=True),
                0 if profile == "history-heavy" and index == 0 else (1 if index % 5 == 0 else 0),
                _scale_profile_timestamp(
                    profile, index, default_step_ms=360_000, history_step_days=7
                ),
            )
            for index in range(spec["notifications"])
        ),
    )
    executemany(
        conn,
        """
        INSERT INTO weather_cache (
            garden_id, fetched_at_ms, forecast_json, latitude, longitude
        )
        VALUES (%s, %s, %s, %s, %s)
        """,
        (
            (
                garden_id,
                _scale_profile_timestamp(
                    profile, index, default_step_ms=86_400_000, history_step_days=7
                ),
                json.dumps(
                    {
                        "profile": profile,
                        "season": index % 4,
                        "temperature_c": -5 + index % 31,
                    },
                    sort_keys=True,
                ),
                59.9139,
                10.7522,
            )
            for index in range(spec["weather"])
        ),
    )

    inventory_public_ids = [
        f"inv_scale_{profile.replace('-', '_')}_g{garden_number:02d}_{index:05d}"
        for index in range(1, spec["inventory"] + 1)
    ]
    executemany(
        conn,
        """
        INSERT INTO inventory_items (
            public_id, garden_id, plt_id, label, inventory_type, unit, created_at_ms
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        """,
        (
            (
                public_id,
                garden_id,
                plant_ids[index % len(plant_ids)] if index % 3 == 0 else None,
                f"Scale {content_marker} Inventory {(index % 90) + 1:02d}",
                ("seed", "bulb", "tuber", "division", "other")[index % 5],
                ("packets", "pcs", "kg")[index % 3],
                _scale_profile_timestamp(
                    profile, index, default_step_ms=420_000, history_step_days=5
                ),
            )
            for index, public_id in enumerate(inventory_public_ids)
        ),
    )
    inventory_rows = conn.execute(
        "SELECT id, public_id FROM inventory_items WHERE garden_id = %s ORDER BY public_id",
        (garden_id,),
    ).fetchall()
    executemany(
        conn,
        """
        INSERT INTO inventory_transactions (
            item_id, garden_id, delta, reason, source_name, cost_minor,
            occurred_on, storage_location, notes, actor_user_id,
            journal_entry_id, created_at_ms
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s,
                'Disposable deterministic scale ledger', %s, NULL, %s)
        """,
        (
            (
                int(row["id"]),
                garden_id,
                10 + ledger_index if ledger_index % 3 == 0 else -1,
                ("purchased", "sowed", "adjusted")[ledger_index % 3],
                f"Scale supplier {(item_index % 12) + 1:02d}",
                500 + item_index * 10 if ledger_index % 3 == 0 else None,
                _scale_profile_date(
                    profile,
                    item_index * spec["ledger_per_item"] + ledger_index,
                ),
                f"Shelf {(item_index % 16) + 1:02d}",
                admin_id,
                _scale_profile_timestamp(
                    profile,
                    item_index * spec["ledger_per_item"] + ledger_index,
                    default_step_ms=480_000,
                    history_step_days=2,
                ),
            )
            for item_index, row in enumerate(inventory_rows)
            for ledger_index in range(spec["ledger_per_item"])
        ),
    )


def _scale_profile_projection(conn) -> dict[str, Any]:
    count_queries = {
        "gardens": "SELECT COUNT(*) AS count FROM gardens WHERE id = ANY(%s)",
        "garden_memberships": (
            "SELECT COUNT(*) AS count FROM garden_memberships WHERE garden_id = ANY(%s)"
        ),
        "plots": (
            "SELECT COUNT(*) AS count FROM plots WHERE garden_id = ANY(%s) AND zone_code <> 'I'"
        ),
        "plot_ownership": (
            "SELECT COUNT(*) AS count FROM plot_ownership WHERE garden_id = ANY(%s) "
            "AND plot_id IN (SELECT plot_id FROM plots WHERE zone_code <> 'I')"
        ),
        "plants": (
            "SELECT COUNT(DISTINCT plt_id) AS count FROM plant_ownership WHERE garden_id = ANY(%s)"
        ),
        "plant_ownership": (
            "SELECT COUNT(*) AS count FROM plant_ownership WHERE garden_id = ANY(%s)"
        ),
        "plot_plants": (
            "SELECT COUNT(*) AS count FROM plot_plants WHERE plot_id IN "
            "(SELECT plot_id FROM plots WHERE garden_id = ANY(%s) AND zone_code <> 'I')"
        ),
        "garden_tasks": "SELECT COUNT(*) AS count FROM garden_tasks WHERE garden_id = ANY(%s)",
        "garden_task_plants": (
            "SELECT COUNT(*) AS count FROM garden_task_plants WHERE task_id IN "
            "(SELECT id FROM garden_tasks WHERE garden_id = ANY(%s))"
        ),
        "garden_task_plots": (
            "SELECT COUNT(*) AS count FROM garden_task_plots WHERE task_id IN "
            "(SELECT id FROM garden_tasks WHERE garden_id = ANY(%s))"
        ),
        "garden_journal_entries": (
            "SELECT COUNT(*) AS count FROM garden_journal_entries WHERE garden_id = ANY(%s)"
        ),
        "garden_journal_entry_plants": (
            "SELECT COUNT(*) AS count FROM garden_journal_entry_plants WHERE entry_id IN "
            "(SELECT id FROM garden_journal_entries WHERE garden_id = ANY(%s))"
        ),
        "garden_issues": "SELECT COUNT(*) AS count FROM garden_issues WHERE garden_id = ANY(%s)",
        "garden_issue_plants": (
            "SELECT COUNT(*) AS count FROM garden_issue_plants WHERE issue_id IN "
            "(SELECT id FROM garden_issues WHERE garden_id = ANY(%s))"
        ),
        "media_assets": "SELECT COUNT(*) AS count FROM media_assets WHERE garden_id = ANY(%s)",
        "media_links": (
            "SELECT COUNT(*) AS count FROM media_links WHERE asset_id IN "
            "(SELECT asset_id FROM media_assets WHERE garden_id = ANY(%s))"
        ),
        "notification_events": (
            "SELECT COUNT(*) AS count FROM notification_events WHERE garden_id = ANY(%s)"
        ),
        "harvest_entries": (
            "SELECT COUNT(*) AS count FROM harvest_entries WHERE garden_id = ANY(%s)"
        ),
        "harvest_entry_plants": (
            "SELECT COUNT(*) AS count FROM harvest_entry_plants WHERE entry_id IN "
            "(SELECT id FROM harvest_entries WHERE garden_id = ANY(%s))"
        ),
        "weather_cache": "SELECT COUNT(*) AS count FROM weather_cache WHERE garden_id = ANY(%s)",
        "indoor_assignments": (
            "SELECT COUNT(*) AS count FROM plot_plants WHERE plot_id IN "
            "(SELECT plot_id FROM plots WHERE garden_id = ANY(%s) AND zone_code = 'I')"
        ),
        "inventory_items": (
            "SELECT COUNT(*) AS count FROM inventory_items WHERE garden_id = ANY(%s)"
        ),
        "inventory_transactions": (
            "SELECT COUNT(*) AS count FROM inventory_transactions WHERE garden_id = ANY(%s)"
        ),
        "user_saved_views": (
            "SELECT COUNT(*) AS count FROM user_saved_views WHERE garden_id = ANY(%s)"
        ),
    }
    profiles: dict[str, Any] = {}
    for profile, specs in SCALE_PROFILE_SPECS.items():
        slugs = sorted(str(spec["slug"]) for spec in specs)
        garden_rows = conn.execute(
            "SELECT id FROM gardens WHERE slug = ANY(%s) ORDER BY slug",
            (slugs,),
        ).fetchall()
        garden_ids = [int(row["id"]) for row in garden_rows]
        if len(garden_ids) != len(slugs):
            raise RuntimeError(f"Complete journey scale profile is incomplete: {profile}")
        counts: dict[str, int] = {}
        for table in SCALE_PROFILE_TABLES:
            row = conn.execute(count_queries[table], (garden_ids,)).fetchone()
            counts[table] = int(row["count"] if row else 0)
        identifiers = conn.execute(
            """
            SELECT
                (SELECT MIN(public_id) FROM garden_tasks WHERE garden_id = ANY(%s))
                    AS first_task,
                (SELECT MAX(public_id) FROM garden_tasks WHERE garden_id = ANY(%s))
                    AS last_task,
                (SELECT MIN(plt_id) FROM plant_ownership WHERE garden_id = ANY(%s))
                    AS first_plant,
                (SELECT MAX(plt_id) FROM plant_ownership WHERE garden_id = ANY(%s))
                    AS last_plant
            """,
            (garden_ids, garden_ids, garden_ids, garden_ids),
        ).fetchone()
        profiles[profile] = {
            "counts": counts,
            "identifiers": {
                "first_plant": str(identifiers["first_plant"]),
                "first_task": str(identifiers["first_task"]),
                "last_plant": str(identifiers["last_plant"]),
                "last_task": str(identifiers["last_task"]),
            },
            "fixtures": [
                {
                    "content_marker": f"{profile.replace('-', ' ').title()} G{index:02d}",
                    "indoor_plot_id": (
                        f"SCALE-{profile.replace('-', '_').upper()}-G{index:02d}-INDOOR"
                    ),
                    "indoor_plant_id": (
                        f"SCALE-{profile.replace('-', '_').upper()}-G{index:02d}-PLANT-0001"
                    ),
                    "inventory_item_id": (
                        f"inv_scale_{profile.replace('-', '_')}_g{index:02d}_00001"
                    ),
                    "saved_view_label": (
                        f"Scale {profile.replace('-', ' ').title()} G{index:02d} Indoor View"
                    ),
                    "slug": slugs[index - 1],
                }
                for index, garden_id in enumerate(garden_ids, start=1)
            ],
            "slugs": slugs,
        }
    return {"profiles": profiles, "schema_version": 1}


def _apply_scale_profiles(conn) -> dict[str, Any]:
    users = _scale_profile_users(conn)
    _remove_scale_profiles(conn)
    for profile, specs in SCALE_PROFILE_SPECS.items():
        for garden_number, spec in enumerate(specs, start=1):
            _seed_scale_profile_garden(
                conn,
                profile=profile,
                garden_number=garden_number,
                spec=spec,
                users=users,
            )
    return _scale_profile_projection(conn)


def _count(conn, table: str) -> int:
    allowed = {
        "attention_outcomes",
        "auth_users",
        "calendar_subscriptions",
        "garden_calendar_events",
        "garden_journal_entries",
        "garden_memberships",
        "garden_map_objects",
        "garden_tasks",
        "gardens",
        "layout_state",
        "notification_events",
        "offline_create_operations",
        "plant_ownership",
        "plants",
        "plot_ownership",
        "plot_plants",
        "plots",
        "user_attention_item_state",
        "user_attention_preferences",
        "user_notification_preferences",
        "weather_alerts",
    }
    if table not in allowed:
        raise RuntimeError(f"Unsupported complete journey snapshot table: {table}")
    row = conn.execute(f'SELECT COUNT(*) AS count FROM "{table}"').fetchone()
    return int(row["count"] if row else 0)


def _domain_table_state(conn) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT tablename
        FROM pg_tables
        WHERE schemaname = 'public'
          AND tablename <> 'schema_migrations'
          AND tablename NOT IN ('audit_events', 'auth_sessions', 'auth_users')
        ORDER BY tablename
        """
    ).fetchall()
    state: dict[str, dict[str, Any]] = {}
    for row in rows:
        table = str(row["tablename"])
        identity_candidates = conn.execute(
            """
            SELECT candidate.indisprimary,
                   array_agg(attribute.attname ORDER BY key_column.ordinality) AS columns
            FROM pg_index candidate
            JOIN LATERAL unnest(candidate.indkey::smallint[]) WITH ORDINALITY
              AS key_column(attnum, ordinality)
              ON key_column.ordinality <= candidate.indnkeyatts
            JOIN pg_attribute attribute
              ON attribute.attrelid = candidate.indrelid
             AND attribute.attnum = key_column.attnum
            WHERE candidate.indrelid = to_regclass(%s)
              AND candidate.indisunique
              AND candidate.indpred IS NULL
              AND candidate.indexprs IS NULL
              AND key_column.attnum > 0
            GROUP BY candidate.indexrelid, candidate.indisprimary
            """,
            (f"public.{table}",),
        ).fetchall()
        safe_natural_columns = {"key", "operation_id", "plt_id", "plot_id", "public_id", "slug"}

        def identity_score(candidate: dict[str, Any]) -> tuple[int, int, tuple[str, ...]]:
            columns = tuple(str(value) for value in candidate["columns"])
            contains_sensitive_column = any(
                re.search(r"(?:password|secret|token|hash)", column, re.IGNORECASE)
                for column in columns
            )
            natural = any(column in safe_natural_columns for column in columns)
            return (
                3
                if contains_sensitive_column
                else 0
                if "public_id" in columns
                else 1
                if natural
                else 2,
                0 if bool(candidate["indisprimary"]) else 1,
                columns,
            )

        if not identity_candidates:
            raise RuntimeError(
                f"Complete journey domain table has no stable unique identity: {table}"
            )
        identity_columns = [
            str(value) for value in min(identity_candidates, key=identity_score)["columns"]
        ]
        projected_rows = conn.execute(
            sql.SQL("SELECT to_jsonb(row_value) AS payload FROM {} AS row_value").format(
                sql.Identifier(table)
            )
        ).fetchall()
        row_projections: list[dict[str, str]] = []
        for projected in projected_rows:
            payload = projected["payload"]
            if not isinstance(payload, dict):
                raise RuntimeError(f"Complete journey row projection is invalid: {table}")
            identity = {column: payload.get(column) for column in identity_columns}
            identity_bytes = json.dumps(identity, separators=(",", ":"), sort_keys=True).encode(
                "utf-8"
            )
            row_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
            row_projections.append(
                {
                    "identity_digest": sha256(identity_bytes).hexdigest(),
                    "row_digest": sha256(row_bytes).hexdigest(),
                }
            )
        row_projections.sort(key=lambda value: (value["identity_digest"], value["row_digest"]))
        if len({value["identity_digest"] for value in row_projections}) != len(row_projections):
            raise RuntimeError(f"Complete journey domain identity is not unique: {table}")
        result = conn.execute(
            sql.SQL(
                """
                SELECT
                    COUNT(*) AS count,
                    md5(COALESCE(
                        string_agg(to_jsonb(row_value)::text, E'\\n'
                            ORDER BY to_jsonb(row_value)::text),
                        ''
                    )) AS digest,
                    COALESCE(
                        array_agg(
                            md5(to_jsonb(row_value)::text)
                            ORDER BY md5(to_jsonb(row_value)::text)
                        ),
                        ARRAY[]::text[]
                    ) AS row_digests
                FROM {} AS row_value
                """
            ).format(sql.Identifier(table))
        ).fetchone()
        state[table] = {
            "count": int(result["count"] if result else 0),
            "digest": str(result["digest"] if result else ""),
            "identity_columns": identity_columns,
            "row_digests": [str(value) for value in (result["row_digests"] or [])],
            "row_projections": row_projections,
        }
    return state


def _auth_state(conn) -> dict[str, Any]:
    user = conn.execute(
        "SELECT id, last_login_at FROM auth_users WHERE username = %s",
        (ADMIN_USERNAME,),
    ).fetchone()
    if not user:
        raise RuntimeError("Complete journey fixture administrator is missing")
    session = conn.execute(
        "SELECT COUNT(*) AS count FROM auth_sessions WHERE user_id = %s",
        (int(user["id"]),),
    ).fetchone()
    digest = conn.execute(
        """
        WITH normalized AS (
            SELECT jsonb_set(
                jsonb_set(
                    to_jsonb(user_value),
                    '{last_login_at}',
                    CASE
                        WHEN username IN (%s, %s, %s, %s, %s) THEN 'null'::jsonb
                        ELSE COALESCE(to_jsonb(last_login_at), 'null'::jsonb)
                    END
                ),
                '{passkey_prompt_dismissed_until_ms}',
                CASE
                    WHEN username IN (%s, %s, %s, %s, %s) THEN '0'::jsonb
                    ELSE to_jsonb(passkey_prompt_dismissed_until_ms)
                END
            ) AS value
            FROM auth_users AS user_value
        )
        SELECT md5(COALESCE(
            string_agg(value::text, E'\\n' ORDER BY value::text),
            ''
        )) AS digest
        FROM normalized
        """,
        (
            ADMIN_USERNAME,
            EDITOR_LOGIN[0],
            VIEWER_LOGIN[0],
            ONBOARDING_LOGIN[0],
            MOBILE_ONBOARDING_LOGIN[0],
            ADMIN_USERNAME,
            EDITOR_LOGIN[0],
            VIEWER_LOGIN[0],
            ONBOARDING_LOGIN[0],
            MOBILE_ONBOARDING_LOGIN[0],
        ),
    ).fetchone()
    dismissed_prompt_rows = conn.execute(
        """
        SELECT username
        FROM auth_users
        WHERE username = ANY(%s)
          AND passkey_prompt_dismissed_until_ms > 0
        ORDER BY username
        """,
        (
            [
                ADMIN_USERNAME,
                EDITOR_LOGIN[0],
                VIEWER_LOGIN[0],
                ONBOARDING_LOGIN[0],
                MOBILE_ONBOARDING_LOGIN[0],
            ],
        ),
    ).fetchall()
    session_rows = conn.execute(
        """
        SELECT users.username, COUNT(sessions.token_hash) AS count
        FROM auth_users AS users
        LEFT JOIN auth_sessions AS sessions ON sessions.user_id = users.id
        GROUP BY users.username
        ORDER BY users.username
        """
    ).fetchall()
    invalid_session = conn.execute(
        """
        SELECT COUNT(*) AS count
        FROM auth_sessions
        WHERE expires_at_ms <= created_at_ms
           OR expires_at_ms - created_at_ms <> 43200000
           OR last_seen_at_ms < created_at_ms
           OR length(token_hash) <> 64
           OR (reauthenticated_at_ms <> 0 AND reauthenticated_at_ms < created_at_ms)
           OR (mfa_authenticated_at_ms <> 0 AND mfa_authenticated_at_ms < created_at_ms)
        """
    ).fetchone()
    invalid_reasons = conn.execute(
        """
        SELECT
            COUNT(*) FILTER (WHERE expires_at_ms <= created_at_ms) AS nonpositive_lifetime,
            COUNT(*) FILTER (WHERE expires_at_ms - created_at_ms <> 43200000) AS lifetime_not_12h,
            COUNT(*) FILTER (WHERE last_seen_at_ms < created_at_ms) AS last_seen_before_created,
            COUNT(*) FILTER (WHERE length(token_hash) <> 64) AS invalid_token_hash_length,
            COUNT(*) FILTER (
                WHERE reauthenticated_at_ms <> 0 AND reauthenticated_at_ms < created_at_ms
            ) AS reauthenticated_before_created,
            COUNT(*) FILTER (
                WHERE mfa_authenticated_at_ms <> 0 AND mfa_authenticated_at_ms < created_at_ms
            ) AS mfa_before_created
        FROM auth_sessions
        """
    ).fetchone()
    return {
        "admin_last_login_at": (
            str(user["last_login_at"]) if user["last_login_at"] is not None else None
        ),
        "admin_session_count": int(session["count"] if session else 0),
        "invalid_session_count": int(invalid_session["count"] if invalid_session else 0),
        "invalid_session_reasons": {
            key: int(invalid_reasons[key] if invalid_reasons else 0)
            for key in (
                "invalid_token_hash_length",
                "last_seen_before_created",
                "lifetime_not_12h",
                "mfa_before_created",
                "nonpositive_lifetime",
                "reauthenticated_before_created",
            )
        },
        "passkey_prompt_dismissed_usernames": [
            str(row["username"]) for row in dismissed_prompt_rows
        ],
        "session_user_counts": {str(row["username"]): int(row["count"]) for row in session_rows},
        "users_expected_digest": str(digest["digest"] if digest else ""),
    }


def _audit_state(conn) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT
            COUNT(*) AS total_count,
            COUNT(*) FILTER (
                WHERE method = 'POST'
                  AND path = '/api/auth/login'
                  AND status_code = 200
                  AND actor_user_id IS NOT NULL
                  AND actor_username <> 'anonymous'
                  AND actor_role IN ('admin', 'editor', 'viewer')
                  AND actor_auth_type = 'session'
                  AND garden_id IS NULL
                  AND remote_host IN ('127.0.0.1', '::1')
                  AND detail LIKE 'auth.login.password %%'
            ) AS expected_login_count,
            COUNT(*) FILTER (
                WHERE method = 'POST'
                  AND path = '/api/snapshots'
                  AND status_code = 201
                  AND actor_username = %s
            ) AS expected_phase_one_snapshot_count
        FROM audit_events
        """,
        (ADMIN_USERNAME,),
    ).fetchone()
    total = int(row["total_count"] if row else 0)
    expected = int(row["expected_login_count"] if row else 0)
    event_rows = conn.execute(
        """
        SELECT method, path, status_code, COUNT(*) AS count
        FROM audit_events
        GROUP BY method, path, status_code
        ORDER BY method, path, status_code
        """
    ).fetchall()

    def normalized_path(path: str) -> str:
        value = re.sub(r"/gardens/\d+", "/gardens/{garden_id}", path)
        value = re.sub(r"/(?:mapobj|mapunit|snap)_[a-z0-9]+", "/{public_id}", value)
        value = re.sub(r"/saved-views/\d+", "/saved-views/{saved_view_id}", value)
        value = re.sub(r"^/api/plants/[^/]+$", "/api/plants/{created_plant_id}", value)
        value = value.replace("/PLT-001", "/{created_plant_id}")
        value = re.sub(r"^/api/journal/[^/]+$", "/api/journal/{entry_id}", value)
        value = re.sub(r"^/api/issues/[^/]+/resolve$", "/api/issues/{issue_id}/resolve", value)
        value = re.sub(r"^/api/issues/[^/]+$", "/api/issues/{issue_id}", value)
        value = re.sub(r"^/api/harvest/[^/]+$", "/api/harvest/{entry_id}", value)
        value = re.sub(
            r"^/api/inventory/[^/]+/transactions$",
            "/api/inventory/{item_id}/transactions",
            value,
        )
        value = re.sub(r"^/api/inventory/[^/]+$", "/api/inventory/{item_id}", value)
        value = re.sub(
            r"^/api/procurement/[^/]+/transition$",
            "/api/procurement/{item_id}/transition",
            value,
        )
        value = re.sub(r"^/api/procurement/[^/]+$", "/api/procurement/{item_id}", value)
        value = re.sub(
            r"^/api/media/plants/[^/]+/cover$", "/api/media/plants/{plant_id}/cover", value
        )
        value = re.sub(r"^/api/media/[^/]+/links$", "/api/media/{asset_id}/links", value)
        if value not in {"/api/media/summaries", "/api/media/upload"}:
            value = re.sub(r"^/api/media/[^/]+$", "/api/media/{asset_id}", value)
        return value

    record_rows = conn.execute(
        """
        SELECT id, occurred_at_ms, actor_username, actor_role, actor_auth_type,
               garden_id, method, path, status_code, request_id
        FROM audit_events
        ORDER BY id
        """
    ).fetchall()

    normalized_events: dict[tuple[str, str, int], int] = {}
    for event in event_rows:
        key = (
            str(event["method"]),
            normalized_path(str(event["path"])),
            int(event["status_code"]),
        )
        normalized_events[key] = normalized_events.get(key, 0) + int(event["count"])

    return {
        "events": [
            {"count": count, "method": method, "path": path, "status_code": status_code}
            for (method, path, status_code), count in sorted(normalized_events.items())
        ],
        "expected_login_count": expected,
        "records": [
            {
                "actor_auth_type": str(record["actor_auth_type"]),
                "actor_role": str(record["actor_role"]),
                "actor_username": str(record["actor_username"]),
                "garden_id": int(record["garden_id"]) if record["garden_id"] is not None else None,
                "id": int(record["id"]),
                "method": str(record["method"]),
                "occurred_at_ms": int(record["occurred_at_ms"]),
                "path": normalized_path(str(record["path"])),
                "request_id": str(record["request_id"]),
                "status_code": int(record["status_code"]),
            }
            for record in record_rows
        ],
        "total_count": total,
        "expected_phase_one_snapshot_count": int(
            row["expected_phase_one_snapshot_count"] if row else 0
        ),
    }


def _snapshot(conn, optimization_seed: Any) -> dict[str, Any]:
    garden_rows = conn.execute(
        "SELECT id, slug, name FROM gardens WHERE slug = ANY(%s) ORDER BY slug",
        ([optimization_seed.GARDEN_A_SLUG, optimization_seed.GARDEN_B_SLUG],),
    ).fetchall()
    gardens_by_slug = {str(row["slug"]): row for row in garden_rows}

    def garden_payload(spec: dict[str, str], notification_title: str) -> dict[str, Any]:
        row = gardens_by_slug.get(spec["slug"])
        if not row:
            raise RuntimeError(f"Missing complete journey garden {spec['slug']}")
        return {
            "id": int(row["id"]),
            "name": str(row["name"]),
            "notification_title": notification_title,
            "object_label": spec["object_name"],
            "object_public_id": spec["object_id"],
            "plot_id": spec["plot_id"],
            "plant_name": spec["plant_name"],
            "slug": spec["slug"],
        }

    tables = (
        "attention_outcomes",
        "auth_users",
        "calendar_subscriptions",
        "garden_calendar_events",
        "garden_journal_entries",
        "garden_memberships",
        "garden_map_objects",
        "garden_tasks",
        "gardens",
        "layout_state",
        "notification_events",
        "offline_create_operations",
        "plant_ownership",
        "plants",
        "plot_ownership",
        "plot_plants",
        "plots",
        "user_attention_item_state",
        "user_attention_preferences",
        "user_notification_preferences",
        "weather_alerts",
    )
    return {
        "database_snapshot": {
            "audit_state": _audit_state(conn),
            "auth_state": _auth_state(conn),
            "domain_counts": {table: _count(conn, table) for table in tables},
            "domain_tables": _domain_table_state(conn),
            "phase_one_state": _phase_one_runtime_state(conn, optimization_seed),
            "phase_two_state": _phase_two_runtime_state(conn, optimization_seed),
            "phase_three_state": _phase_three_runtime_state(conn, optimization_seed),
            "phase_four_state": _phase_four_runtime_state(conn, optimization_seed),
            "phase_five_state": _phase_five_runtime_state(conn, optimization_seed),
            "phase_seven_state": _phase_seven_runtime_state(conn, optimization_seed),
            "phase_eight_state": _phase_eight_runtime_state(conn),
        },
        "gardens": {
            "alpha": garden_payload(
                optimization_seed._GARDEN_SPECS[0],
                optimization_seed.GARDEN_A_NOTIFICATION,
            ),
            "beta": garden_payload(
                optimization_seed._GARDEN_SPECS[1],
                optimization_seed.GARDEN_B_NOTIFICATION,
            ),
        },
        "clock": _frozen_attention_clock(),
        "git": _git_state(),
        "phase_one": _phase_one_fixture_state(conn, optimization_seed),
        "phase_two": _phase_two_fixture_state(conn, optimization_seed),
        "phase_three": _phase_three_fixture_state(conn, optimization_seed),
        "phase_four": _phase_four_fixture_state(),
        "phase_five": _phase_five_fixture_state(),
        "phase_six": _phase_six_fixture_state(),
        "phase_seven": _phase_seven_fixture_state(),
        "phase_eight": _phase_eight_fixture_state(),
        "roles": {
            "admin": ADMIN_USERNAME,
            "editor": EDITOR_LOGIN[0],
            "onboarding": ONBOARDING_LOGIN[0],
            "onboarding_mobile": MOBILE_ONBOARDING_LOGIN[0],
            "viewer": VIEWER_LOGIN[0],
        },
        "suite": "complete-journeys-e2e",
    }


def _write_json_exclusive(output_path: Path, payload: dict[str, Any]) -> None:
    artifact_raw = os.environ.get("GARDENOPS_COMPLETE_JOURNEYS_E2E_ARTIFACT_DIR", "")
    if not artifact_raw:
        raise RuntimeError("Complete journey artifact directory is required")
    artifact_dir = Path(artifact_raw).resolve(strict=True)
    if (
        output_path.name != "fixture.json"
        or output_path.parent.resolve(strict=True) != artifact_dir
    ):
        raise RuntimeError(
            "Complete journey fixture output must be fixture.json in the artifact directory"
        )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    descriptor = os.open(output_path, flags, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, separators=(",", ":"), sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        output_path.unlink(missing_ok=True)
        raise


def _phase_two_maintenance_semantic_rows(conn, garden_id: int) -> dict[str, list[dict[str, Any]]]:
    """Capture the full semantic rows maintenance may create or alter for one garden."""
    task_rows = conn.execute(
        """
        SELECT id, public_id, garden_id, task_type, title, status, severity, due_on,
               snoozed_until, rule_source, metadata_json, completed_at_ms,
               created_at_ms, updated_at_ms
        FROM garden_tasks
        WHERE garden_id = %s
        ORDER BY id
        """,
        (garden_id,),
    ).fetchall()
    task_ids = [int(row["id"]) for row in task_rows]
    task_plants: dict[int, list[str]] = {task_id: [] for task_id in task_ids}
    task_plots: dict[int, list[str]] = {task_id: [] for task_id in task_ids}
    if task_ids:
        for row in conn.execute(
            """
            SELECT task_id, plt_id
            FROM garden_task_plants
            WHERE task_id = ANY(%s)
            ORDER BY task_id, plt_id
            """,
            (task_ids,),
        ).fetchall():
            task_plants[int(row["task_id"])].append(str(row["plt_id"]))
        for row in conn.execute(
            """
            SELECT task_id, plot_id
            FROM garden_task_plots
            WHERE task_id = ANY(%s)
            ORDER BY task_id, plot_id
            """,
            (task_ids,),
        ).fetchall():
            task_plots[int(row["task_id"])].append(str(row["plot_id"]))

    notification_rows = conn.execute(
        """
        SELECT event.id, event.public_id, event.garden_id, users.username,
               event.notification_type, event.notification_subtype, event.severity,
               event.title, event.body, event.target_type, event.target_id,
               event.metadata_json, event.dismissed, event.read_at_ms, event.emailed_at_ms,
               event.cleared_at_ms, event.clear_reason, event.created_at_ms, event.expires_at_ms
        FROM notification_events event
        LEFT JOIN auth_users users ON users.id = event.user_id
        WHERE event.garden_id = %s
        ORDER BY event.id
        """,
        (garden_id,),
    ).fetchall()
    weather_rows = conn.execute(
        """
        SELECT id, garden_id, alert_type, severity, title, description, valid_from,
               valid_until, metadata_json, dismissed, created_at_ms
        FROM weather_alerts
        WHERE garden_id = %s
        ORDER BY id
        """,
        (garden_id,),
    ).fetchall()
    weather_ids = [int(row["id"]) for row in weather_rows]
    weather_plants: dict[int, list[str]] = {alert_id: [] for alert_id in weather_ids}
    if weather_ids:
        for row in conn.execute(
            """
            SELECT alert_id, plt_id
            FROM weather_alert_plants
            WHERE alert_id = ANY(%s)
            ORDER BY alert_id, plt_id
            """,
            (weather_ids,),
        ).fetchall():
            weather_plants[int(row["alert_id"])].append(str(row["plt_id"]))

    return {
        "tasks": [
            {
                "created_at_ms": int(row["created_at_ms"]),
                "completed_at_ms": (
                    int(row["completed_at_ms"]) if row["completed_at_ms"] is not None else None
                ),
                "due_on": str(row["due_on"]),
                "garden_id": int(row["garden_id"]),
                "metadata": _json_object(row["metadata_json"], label="maintenance task metadata"),
                "plant_ids": task_plants[int(row["id"])],
                "plot_ids": task_plots[int(row["id"])],
                "public_id": str(row["public_id"]),
                "row_id": int(row["id"]),
                "rule_source": str(row["rule_source"] or ""),
                "severity": str(row["severity"]),
                "snoozed_until": str(row["snoozed_until"])
                if row["snoozed_until"] is not None
                else None,
                "status": str(row["status"]),
                "task_type": str(row["task_type"]),
                "title": str(row["title"]),
                "updated_at_ms": int(row["updated_at_ms"]),
            }
            for row in task_rows
        ],
        "notifications": [
            {
                "body": str(row["body"]),
                "clear_reason": str(row["clear_reason"] or ""),
                "cleared_at_ms": int(row["cleared_at_ms"])
                if row["cleared_at_ms"] is not None
                else None,
                "created_at_ms": int(row["created_at_ms"]),
                "dismissed": bool(row["dismissed"]),
                "emailed_at_ms": int(row["emailed_at_ms"])
                if row["emailed_at_ms"] is not None
                else None,
                "expires_at_ms": int(row["expires_at_ms"])
                if row["expires_at_ms"] is not None
                else None,
                "garden_id": int(row["garden_id"]),
                "metadata": _json_object(
                    row["metadata_json"] or "{}", label="maintenance notification metadata"
                ),
                "notification_subtype": str(row["notification_subtype"] or ""),
                "notification_type": str(row["notification_type"]),
                "public_id": str(row["public_id"]),
                "read_at_ms": int(row["read_at_ms"]) if row["read_at_ms"] is not None else None,
                "row_id": int(row["id"]),
                "severity": str(row["severity"] or "normal"),
                "target_id": str(row["target_id"] or ""),
                "target_type": str(row["target_type"] or ""),
                "title": str(row["title"]),
                "username": str(row["username"]) if row["username"] is not None else None,
            }
            for row in notification_rows
        ],
        "weather_alerts": [
            {
                "alert_type": str(row["alert_type"]),
                "created_at_ms": int(row["created_at_ms"]),
                "description": str(row["description"]),
                "dismissed": bool(row["dismissed"]),
                "garden_id": int(row["garden_id"]),
                "metadata": _json_object(
                    row["metadata_json"], label="maintenance weather metadata"
                ),
                "plant_ids": weather_plants[int(row["id"])],
                "row_id": int(row["id"]),
                "severity": str(row["severity"]),
                "title": str(row["title"]),
                "valid_from": str(row["valid_from"]),
                "valid_until": str(row["valid_until"]),
            }
            for row in weather_rows
        ],
    }


def _phase_two_maintenance_delta(
    before: dict[str, list[dict[str, Any]]], after: dict[str, list[dict[str, Any]]]
) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """Separate every maintenance-created row from every maintenance mutation."""
    delta: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for table in ("tasks", "notifications", "weather_alerts"):
        before_by_id = {int(row["row_id"]): row for row in before[table]}
        after_by_id = {int(row["row_id"]): row for row in after[table]}
        if not set(before_by_id).issubset(after_by_id):
            raise RuntimeError(f"Phase 2 maintenance deleted existing {table}")
        created = [after_by_id[row_id] for row_id in sorted(set(after_by_id) - set(before_by_id))]
        mutated = [
            {
                "after": after_by_id[row_id],
                "before": before_by_id[row_id],
            }
            for row_id in sorted(before_by_id)
            if json.dumps(before_by_id[row_id], sort_keys=True, separators=(",", ":"))
            != json.dumps(after_by_id[row_id], sort_keys=True, separators=(",", ":"))
        ]
        delta[table] = {"created": created, "mutated_existing": mutated}
    return delta


def _run_phase_two_maintenance(conn, optimization_seed: Any) -> dict[str, Any]:
    from gardenops.services.notification_service import run_notification_maintenance_for_garden

    alpha = conn.execute(
        "SELECT id FROM gardens WHERE slug = %s",
        (optimization_seed.GARDEN_A_SLUG,),
    ).fetchone()
    if not alpha:
        raise RuntimeError("Complete journey Phase 2 maintenance garden is missing")
    deliveries: list[dict[str, int]] = []

    def record_delivery(recipient: str, subject: str, body: str) -> None:
        deliveries.append(
            {
                "body_length": len(body),
                "recipient_length": len(recipient),
                "subject_length": len(subject),
            }
        )

    before = _phase_two_maintenance_semantic_rows(conn, int(alpha["id"]))
    summary = run_notification_maintenance_for_garden(
        conn,
        garden_id=int(alpha["id"]),
        email_sender=record_delivery,
        now_ms=PHASE_TWO_NOW_MS,
    )
    after = _phase_two_maintenance_semantic_rows(conn, int(alpha["id"]))
    maintenance_created = _phase_two_maintenance_delta(before, after)
    conn.commit()
    return {
        "delivery_count": len(deliveries),
        "deliveries": deliveries,
        "garden_id": int(alpha["id"]),
        "maintenance_semantic_state": {
            "frozen_now_ms": PHASE_TWO_NOW_MS,
            "maintenance_created": maintenance_created,
            "rows_after": after,
            "rows_before": before,
        },
        "summary": summary,
    }


def _run_phase_two_preference_delivery(conn, optimization_seed: Any) -> dict[str, Any]:
    """Create post-save fixtures and run the deterministic delivery boundary once."""
    from gardenops.services.notification_service import (
        deliver_pending_email_digests,
        get_unread_count,
    )

    target = conn.execute(
        """
        SELECT garden.id AS garden_id, users.id AS user_id,
               legacy.email_enabled, legacy.digest_frequency,
               legacy.rules_json AS notification_rules_json,
               attention.rules_json AS attention_rules_json
        FROM gardens garden
        JOIN auth_users users ON users.username = %s
        JOIN user_notification_preferences legacy ON legacy.user_id = users.id
        JOIN user_attention_preferences attention ON attention.user_id = users.id
        WHERE garden.slug = %s
        """,
        (ADMIN_USERNAME, optimization_seed.GARDEN_A_SLUG),
    ).fetchone()
    if not target:
        raise RuntimeError("Complete journey Phase 2 preference delivery target is missing")
    notification_rules = _json_object(
        target["notification_rules_json"], label="Phase 2 saved notification rules"
    )
    attention_rules = _json_object(
        target["attention_rules_json"], label="Phase 2 saved attention rules"
    )
    issue_notification_rule = notification_rules.get("issue_created")
    issue_due_attention_rule = attention_rules.get("issue_follow_up_due")
    issue_overdue_attention_rule = attention_rules.get("issue_follow_up_overdue")
    expected_issue_attention_rule = {
        "digest": True,
        "inbox": True,
        "min_severity": "normal",
        "panel": True,
    }
    if (
        not bool(target["email_enabled"])
        or str(target["digest_frequency"]) != "weekly"
        or not isinstance(issue_notification_rule, dict)
        or issue_notification_rule
        != {
            "email_enabled": True,
            "in_app_enabled": True,
            "min_severity": "normal",
        }
        or issue_due_attention_rule != expected_issue_attention_rule
        or issue_overdue_attention_rule != expected_issue_attention_rule
    ):
        raise RuntimeError("Phase 2 browser did not save the required delivery preferences")

    existing_notifications = conn.execute(
        "SELECT public_id FROM notification_events WHERE public_id = ANY(%s)",
        (
            [
                PHASE_TWO_DELIVERY_ELIGIBLE_NOTIFICATION_PUBLIC_ID,
                PHASE_TWO_DELIVERY_INELIGIBLE_NOTIFICATION_PUBLIC_ID,
            ],
        ),
    ).fetchall()
    existing_issues = conn.execute(
        "SELECT public_id FROM garden_issues WHERE public_id = ANY(%s)",
        (
            [
                PHASE_TWO_DELIVERY_ELIGIBLE_ISSUE_PUBLIC_ID,
                PHASE_TWO_DELIVERY_INELIGIBLE_ISSUE_PUBLIC_ID,
            ],
        ),
    ).fetchall()
    if existing_notifications or existing_issues:
        raise RuntimeError("Phase 2 preference delivery fixtures were created more than once")
    created_at_ms = PHASE_TWO_NOW_MS
    expires_at_ms = created_at_ms + 7 * 86_400_000
    for public_id, severity, title, description in (
        (
            PHASE_TWO_DELIVERY_ELIGIBLE_ISSUE_PUBLIC_ID,
            "high",
            PHASE_TWO_DELIVERY_ELIGIBLE_TITLE,
            PHASE_TWO_DELIVERY_ELIGIBLE_BODY,
        ),
        (
            PHASE_TWO_DELIVERY_INELIGIBLE_ISSUE_PUBLIC_ID,
            "low",
            PHASE_TWO_DELIVERY_INELIGIBLE_TITLE,
            PHASE_TWO_DELIVERY_INELIGIBLE_BODY,
        ),
    ):
        conn.execute(
            """
            INSERT INTO garden_issues (
                public_id, garden_id, issue_type, title, description, severity, status,
                suspected_cause, treatment_plan, follow_up_on, metadata_json,
                created_by_user_id, created_at_ms, updated_at_ms
            )
            VALUES (%s, %s, 'other', %s, %s, %s, 'open', '', '', %s, %s, %s, %s, %s)
            """,
            (
                public_id,
                int(target["garden_id"]),
                title,
                description,
                severity,
                PHASE_TWO_DATE,
                json.dumps(
                    {"fixture": "complete_journeys_phase_2", "preference_delivery": True},
                    sort_keys=True,
                ),
                int(target["user_id"]),
                created_at_ms,
                created_at_ms,
            ),
        )
    for public_id, issue_public_id, severity, title, body in (
        (
            PHASE_TWO_DELIVERY_ELIGIBLE_NOTIFICATION_PUBLIC_ID,
            PHASE_TWO_DELIVERY_ELIGIBLE_ISSUE_PUBLIC_ID,
            "high",
            PHASE_TWO_DELIVERY_ELIGIBLE_TITLE,
            PHASE_TWO_DELIVERY_ELIGIBLE_BODY,
        ),
        (
            PHASE_TWO_DELIVERY_INELIGIBLE_NOTIFICATION_PUBLIC_ID,
            PHASE_TWO_DELIVERY_INELIGIBLE_ISSUE_PUBLIC_ID,
            "low",
            PHASE_TWO_DELIVERY_INELIGIBLE_TITLE,
            PHASE_TWO_DELIVERY_INELIGIBLE_BODY,
        ),
    ):
        conn.execute(
            """
            INSERT INTO notification_events (
                public_id, garden_id, user_id, notification_type, notification_subtype,
                severity, title, body, target_type, target_id, metadata_json,
                dismissed, created_at_ms, expires_at_ms
            )
            VALUES (%s, %s, %s, 'issue_created', NULL, %s, %s, %s, 'issue', %s,
                    %s, 0, %s, %s)
            """,
            (
                public_id,
                int(target["garden_id"]),
                int(target["user_id"]),
                severity,
                title,
                body,
                issue_public_id,
                json.dumps(
                    {"fixture": "complete_journeys_phase_2", "preference_delivery": True},
                    sort_keys=True,
                ),
                created_at_ms,
                expires_at_ms,
            ),
        )

    deliveries: list[dict[str, int]] = []

    def record_delivery(recipient: str, subject: str, body: str) -> None:
        deliveries.append(
            {
                "body_length": len(body),
                "recipient_length": len(recipient),
                "subject_length": len(subject),
            }
        )

    summary = deliver_pending_email_digests(
        conn,
        garden_id=int(target["garden_id"]),
        email_sender=record_delivery,
        now_ms=PHASE_TWO_NOW_MS,
    )
    conn.commit()
    delivery_rows = conn.execute(
        """
        SELECT public_id, notification_type, notification_subtype, severity,
               target_type, target_id, created_at_ms, emailed_at_ms,
               read_at_ms, dismissed, cleared_at_ms
        FROM notification_events
        WHERE garden_id = %s
          AND user_id = %s
          AND emailed_at_ms = %s
        ORDER BY public_id
        """,
        (int(target["garden_id"]), int(target["user_id"]), PHASE_TWO_NOW_MS),
    ).fetchall()
    fixture_rows = conn.execute(
        """
        SELECT public_id, notification_type, notification_subtype, severity,
               target_type, target_id, created_at_ms, emailed_at_ms,
               read_at_ms, dismissed, cleared_at_ms
        FROM notification_events
        WHERE public_id = ANY(%s)
        ORDER BY public_id
        """,
        (
            [
                PHASE_TWO_DELIVERY_ELIGIBLE_NOTIFICATION_PUBLIC_ID,
                PHASE_TWO_DELIVERY_INELIGIBLE_NOTIFICATION_PUBLIC_ID,
            ],
        ),
    ).fetchall()
    if len(fixture_rows) != 2:
        raise RuntimeError("Phase 2 preference delivery fixture rows are incomplete")
    return {
        "delivery_badge_count": get_unread_count(
            conn,
            int(target["garden_id"]),
            int(target["user_id"]),
            now_ms=PHASE_TWO_NOW_MS,
        ),
        "delivery_count": len(deliveries),
        "deliveries": deliveries,
        "delivery_notifications": [dict(row) for row in delivery_rows],
        "garden_id": int(target["garden_id"]),
        "preference_delivery_issues": _phase_two_delivery_issue_rows(conn),
        "preference_delivery_rows": [dict(row) for row in fixture_rows],
        "summary": summary,
        "triggered_at_ms": PHASE_TWO_NOW_MS,
    }


def _prepare_phase_two(conn, optimization_seed: Any) -> dict[str, Any]:
    gardens = {
        str(row["slug"]): int(row["id"])
        for row in conn.execute(
            "SELECT id, slug FROM gardens WHERE slug = ANY(%s)",
            ([optimization_seed.GARDEN_A_SLUG, optimization_seed.GARDEN_B_SLUG],),
        ).fetchall()
    }
    if len(gardens) != 2:
        raise RuntimeError("Complete journey Phase 2 preparation gardens are missing")
    evidence = _reset_phase_two_weather_cache(
        conn,
        alpha_id=gardens[optimization_seed.GARDEN_A_SLUG],
        beta_id=gardens[optimization_seed.GARDEN_B_SLUG],
    )
    conn.commit()
    return evidence


def main() -> None:
    _require_child_environment()
    _configure_reused_seed_guard()
    from scripts import seed_optimization_journeys_e2e as optimization_seed

    database_url = os.environ.get("DATABASE_URL", "")
    optimization_seed.require_optimization_journeys_e2e_database(database_url)
    snapshot_only = sys.argv[1:] == ["--snapshot"]
    apply_scale_profiles = sys.argv[1:] == ["--apply-scale-profiles"]
    prepare_phase_two = sys.argv[1:] == ["--prepare-phase-two"]
    prepare_phase_seven = sys.argv[1:] == ["--prepare-phase-seven"]
    phase_two_maintenance = sys.argv[1:] == ["--phase-two-maintenance"]
    phase_two_preference_delivery = sys.argv[1:] == ["--phase-two-preference-delivery"]
    output_path = Path(sys.argv[2]) if len(sys.argv) == 3 and sys.argv[1] == "--output" else None
    if (
        sys.argv[1:]
        and not snapshot_only
        and not apply_scale_profiles
        and not prepare_phase_two
        and not prepare_phase_seven
        and not phase_two_maintenance
        and not phase_two_preference_delivery
        and output_path is None
    ):
        raise SystemExit(
            "Usage: seed_complete_journeys_e2e.py "
            "[--snapshot | --apply-scale-profiles | --prepare-phase-two | --prepare-phase-seven "
            "| --phase-two-maintenance | --phase-two-preference-delivery | --output PATH]"
        )

    conn = None
    try:
        conn = get_db()
        try:
            optimization_seed.verify_optimization_journeys_e2e_database_marker(conn)
            if apply_scale_profiles:
                result = _apply_scale_profiles(conn)
                conn.commit()
                print(json.dumps(result, separators=(",", ":"), sort_keys=True))
                return
            if prepare_phase_two:
                print(
                    json.dumps(
                        _prepare_phase_two(conn, optimization_seed),
                        separators=(",", ":"),
                        sort_keys=True,
                    )
                )
                return
            if prepare_phase_seven:
                print(
                    json.dumps(
                        _prepare_phase_seven_weather(conn, optimization_seed),
                        separators=(",", ":"),
                        sort_keys=True,
                    )
                )
                return
            if phase_two_maintenance:
                print(
                    json.dumps(
                        _run_phase_two_maintenance(conn, optimization_seed),
                        separators=(",", ":"),
                        sort_keys=True,
                    )
                )
                return
            if phase_two_preference_delivery:
                print(
                    json.dumps(
                        _run_phase_two_preference_delivery(conn, optimization_seed),
                        separators=(",", ":"),
                        sort_keys=True,
                    )
                )
                return
            if not snapshot_only:
                optimization_seed.seed(conn)
                conn.execute(
                    "DELETE FROM gardens WHERE slug = %s",
                    (optimization_seed.DELETE_TARGET_SLUG,),
                )
                _seed_phase_one_fixtures(conn, optimization_seed)
                garden_rows = conn.execute(
                    "SELECT id, slug FROM gardens WHERE slug = ANY(%s) ORDER BY id",
                    (
                        [
                            optimization_seed.GARDEN_A_SLUG,
                            optimization_seed.GARDEN_B_SLUG,
                            PHASE_ONE_LARGE_GARDEN_SLUG,
                        ],
                    ),
                ).fetchall()
                garden_ids_by_slug = {str(row["slug"]): int(row["id"]) for row in garden_rows}
                _add_role_fixtures(
                    conn,
                    garden_ids=list(garden_ids_by_slug.values()),
                    viewer_garden_ids={
                        "alpha": garden_ids_by_slug[optimization_seed.GARDEN_A_SLUG],
                        "beta": garden_ids_by_slug[optimization_seed.GARDEN_B_SLUG],
                    },
                )
                _seed_phase_two_fixtures(conn, optimization_seed)
                conn.commit()
            result = _snapshot(conn, optimization_seed)
            if output_path is not None:
                _write_json_exclusive(output_path, result)
            else:
                print(json.dumps(result, separators=(",", ":"), sort_keys=True))
        except Exception:
            conn.rollback()
            raise
    finally:
        if conn is not None:
            return_db(conn)
        close_pool()


if __name__ == "__main__":
    main()
