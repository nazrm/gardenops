from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

import pytest
import yaml

from scripts.seed_complete_journeys_e2e import (
    _frozen_attention_clock,
    _require_child_environment,
    _write_json_exclusive,
)
from scripts.seed_optimization_journeys_e2e import _weather_alert_window

ROOT = Path(__file__).resolve().parents[1]
RUNNER = ROOT / "scripts" / "run_complete_journeys_e2e.sh"
SEEDER = ROOT / "scripts" / "seed_complete_journeys_e2e.py"
CHECKER = ROOT / "scripts" / "check_complete_journeys_e2e.cjs"
ORACLE = ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_two_oracle.json"
PHASE_THREE_ORACLE = (
    ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_three_oracle.json"
)
PHASE_FOUR_ORACLE = (
    ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_four_oracle.json"
)
PHASE_FIVE_ORACLE = (
    ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_five_oracle.json"
)
PHASE_SIX_ORACLE = ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_six_oracle.json"
PHASE_SEVEN_ORACLE = (
    ROOT / "scripts" / "e2e" / "fixtures" / "complete_journeys_phase_seven_oracle.json"
)
EXPECTED_HEAD = subprocess.run(
    ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
).stdout.strip()


def _review_args(*args: str) -> tuple[str, ...]:
    return ("--expected-head", EXPECTED_HEAD, *args)


def _run_runner(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [str(RUNNER), *args],
        cwd=ROOT,
        env=env or os.environ.copy(),
        capture_output=True,
        check=False,
        text=True,
        timeout=20,
    )


def _javascript_function_containing(source: str, marker: str) -> str:
    marker_index = source.index(marker)
    starts = list(
        re.finditer(
            r"\bfunction\s+[A-Za-z_$][\w$]*\s*\([^)]*\)\s*\{",
            source[:marker_index],
        )
    )
    assert starts, f"No JavaScript function contains {marker!r}"
    start = starts[-1].start()
    brace_start = source.index("{", starts[-1].start())
    depth = 0
    for index in range(brace_start, len(source)):
        if source[index] == "{":
            depth += 1
        elif source[index] == "}":
            depth -= 1
            if depth == 0:
                assert index >= marker_index
                return source[start : index + 1]
    raise AssertionError(f"Unterminated JavaScript function containing {marker!r}")


def test_phase_zero_complete_journey_files_exist() -> None:
    expected = (
        RUNNER,
        SEEDER,
        CHECKER,
        ROOT / "scripts" / "e2e" / "completeJourneyBrowser.cjs",
        ROOT / "scripts" / "e2e" / "completeJourneyAssertions.cjs",
        ROOT / "scripts" / "e2e" / "completeJourneyApi.cjs",
        ROOT / "scripts" / "e2e" / "performanceFastapiApp.py",
        ROOT / "scripts" / "e2e" / "journeys" / "foundation.cjs",
        ROOT / "scripts" / "e2e" / "journeys" / "gardenMapPlants.cjs",
        ROOT / "scripts" / "e2e" / "journeys" / "dailyAttentionWork.cjs",
        ROOT / "scripts" / "e2e" / "journeys" / "observationToAction.cjs",
        ROOT / "scripts" / "e2e" / "journeys" / "providersAndWeather.cjs",
        ROOT / "scripts" / "e2e" / "journeys" / "accessibilityAndResponsive.cjs",
        ORACLE,
        PHASE_THREE_ORACLE,
        PHASE_SEVEN_ORACLE,
        ROOT / "scripts" / "e2e" / "fixtures" / "media" / "oriented-2x4.jpg.base64",
        ROOT / "scripts" / "e2e" / "fixtures" / "media" / "reference-3x2.png.base64",
    )
    assert all(path.is_file() for path in expected)


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (_review_args("--phase", "10"), "phase"),
        (_review_args("--phase", "0", "--phase", "1"), "usage"),
        (_review_args("--through-phase", "-1"), "phase"),
        (("--unknown",), "usage"),
        (("--child",), "usage"),
    ],
)
def test_runner_rejects_invalid_arguments_before_starting_children(
    args: tuple[str, ...], message: str
) -> None:
    result = _run_runner(*args)
    assert result.returncode == 2
    assert message.lower() in result.stderr.lower()
    assert "uvicorn" not in result.stdout


def test_runner_child_rejects_unverified_parent_before_environment() -> None:
    env = os.environ.copy()
    for name in (
        "APP_ENV",
        "DATABASE_URL",
        "GARDENOPS_DISPOSABLE_POSTGRES_URL",
        "GARDENOPS_DISPOSABLE_POSTGRES_MARKER",
        "GARDENOPS_DISPOSABLE_POSTGRES_SYSTEM_IDENTIFIER",
    ):
        env.pop(name, None)
    result = _run_runner(
        "--child",
        "0",
        "0",
        str(ROOT / "research" / "bad-child"),
        "--expected-head",
        EXPECTED_HEAD,
        env=env,
    )
    assert result.returncode == 2
    assert "run_fast_postgres_tests.py" in result.stderr


def test_seeder_rejects_missing_disposable_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in (
        "APP_ENV",
        "AUTH_MODE",
        "AUTH_REQUIRED",
        "DATABASE_URL",
        "GARDENOPS_COMPLETE_JOURNEYS_E2E_ALLOW_TRUNCATE",
        "GARDENOPS_COMPLETE_JOURNEYS_E2E_CHILD",
        "GARDENOPS_DISPOSABLE_POSTGRES_MARKER",
        "GARDENOPS_DISPOSABLE_POSTGRES_SYSTEM_IDENTIFIER",
        "GARDENOPS_DISPOSABLE_POSTGRES_URL",
    ):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="disposable runner child"):
        _require_child_environment()


def test_runner_accepts_phase_one_selection_before_parent_validation() -> None:
    result = _run_runner(
        "--child",
        "1",
        "1",
        str(ROOT / "research" / "phase-one-child"),
        "--expected-head",
        EXPECTED_HEAD,
    )
    assert result.returncode == 2
    assert "not implemented" not in result.stderr.lower()
    assert "run_fast_postgres_tests.py" in result.stderr


def test_runner_accepts_phase_two_selection_before_parent_validation() -> None:
    result = _run_runner(
        "--child",
        "2",
        "2",
        str(ROOT / "research" / "phase-two-child"),
        "--expected-head",
        EXPECTED_HEAD,
    )
    assert result.returncode == 2
    assert "not implemented" not in result.stderr.lower()
    assert "run_fast_postgres_tests.py" in result.stderr


def test_runner_rejects_preexisting_artifact_directory() -> None:
    artifact = ROOT / "research" / "optimization-map" / "runs" / "preexisting-phase-zero-test"
    artifact.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    env["GARDENOPS_COMPLETE_JOURNEYS_E2E_ARTIFACT_DIR"] = str(artifact)
    try:
        result = _run_runner(*_review_args("--phase", "0"), env=env)
        assert result.returncode == 2
        assert "newly created" in result.stderr.lower()
    finally:
        artifact.rmdir()


def test_runner_requires_matching_review_gated_head_before_artifacts_or_children() -> None:
    missing = _run_runner("--phase", "0")
    assert missing.returncode == 2
    assert "expected-head" in missing.stderr.lower()

    stale = _run_runner("--expected-head", "0" * 40, "--phase", "0")
    assert stale.returncode == 2
    assert "review-gated head mismatch" in stale.stderr.lower()


def test_runner_rejects_malformed_review_gated_head() -> None:
    result = _run_runner("--expected-head", "not-a-commit", "--phase", "0")
    assert result.returncode == 2
    assert "40-character" in result.stderr.lower()


def test_runner_creates_missing_ignored_research_root_in_fresh_checkout(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"
    (checkout / "scripts").mkdir(parents=True)
    shutil.copy2(RUNNER, checkout / "scripts" / RUNNER.name)
    shutil.copy2(ROOT / ".gitignore", checkout / ".gitignore")
    subprocess.run(["git", "init", "--quiet"], cwd=checkout, check=True, timeout=20)
    runner = checkout / "scripts" / "run_complete_journeys_e2e.sh"
    result = subprocess.run(
        ["bash", str(runner), "--expected-head", "0" * 40, "--phase", "9"],
        cwd=checkout,
        capture_output=True,
        check=False,
        text=True,
        timeout=20,
    )
    assert result.returncode == 2
    assert "review-gated" in result.stderr.lower()
    assert (checkout / "research").is_dir()


@pytest.mark.parametrize(
    ("ports", "expected_returncode"),
    [
        (("41000", "41001", "41002"), 0),
        (("5432", "41001", "41002"), 2),
        (("41000", "41000", "41002"), 2),
    ],
)
def test_runner_port_validation_is_behavioral(
    ports: tuple[str, str, str], expected_returncode: int
) -> None:
    result = _run_runner("--self-test-ports", *ports)
    assert result.returncode == expected_returncode


def test_runner_environment_scrub_is_behavioral() -> None:
    env = os.environ.copy()
    env.update(
        {
            "ANTHROPIC_API_KEY": "disposable-canary",
            "DATABASE_URL": "disposable-canary",
            "OPENAI_API_KEY": "disposable-canary",
            "VITE_E2E_CANARY": "disposable-canary",
        }
    )
    result = _run_runner("--self-test-scrub", env=env)
    assert result.returncode == 0, result.stderr


def test_runner_lock_cutoff_is_read_from_the_committed_lock(tmp_path: Path) -> None:
    lock = tmp_path / "uv.lock"
    cutoff = "2026-11-10T21:59:49.550295Z"
    lock.write_text(
        f'version = 1\n[options]\nexclude-newer = "{cutoff}"\n',
        encoding="utf-8",
    )
    valid = _run_runner("--self-test-lock-cutoff", str(lock))
    assert valid.returncode == 0, valid.stderr
    assert valid.stdout.splitlines() == [
        "sync",
        "--locked",
        "--all-groups",
        "--check",
        "--no-config",
        "--exclude-newer",
        cutoff,
    ]

    lock.write_text('version = 1\n[options]\nexclude-newer = "yesterday"\n', encoding="utf-8")
    invalid = _run_runner("--self-test-lock-cutoff", str(lock))
    assert invalid.returncode == 2
    assert "release-age cutoff" in invalid.stderr

    lock.write_text('version = 1\noptions = "invalid"\n', encoding="utf-8")
    invalid_options = _run_runner("--self-test-lock-cutoff", str(lock))
    assert invalid_options.returncode == 2
    assert "release-age cutoff" in invalid_options.stderr

    lock.write_text("version = 1\n", encoding="utf-8")
    absent = _run_runner("--self-test-lock-cutoff", str(lock))
    assert absent.returncode == 0, absent.stderr
    assert absent.stdout.splitlines() == [
        "sync",
        "--locked",
        "--all-groups",
        "--check",
        "--no-config",
    ]


def test_runner_dotenv_disable_contract_is_behavioral(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("GARDENOPS_E2E_DOTENV_CANARY=loaded\n", encoding="utf-8")
    env = os.environ.copy()
    env["PYTHON_DOTENV_DISABLED"] = "1"
    env.pop("GARDENOPS_E2E_DOTENV_CANARY", None)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import os; from dotenv import load_dotenv; "
                "load_dotenv(dotenv_path='.env'); "
                "raise SystemExit(1 if os.environ.get('GARDENOPS_E2E_DOTENV_CANARY') else 0)"
            ),
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_runner_uses_isolated_production_preview_and_locked_dependency_gate() -> None:
    source = RUNNER.read_text(encoding="utf-8")
    assert "--expected-head <40hex>" in source
    assert "verify_locked_dependencies" in source
    assert "UV_SYNC_ARGS=(sync --locked --all-groups --check --no-config)" in source
    assert 'UV_SYNC_ARGS+=(--exclude-newer "$lock_cutoff")' in source
    assert 'prepare_locked_uv_sync_args "$ROOT_DIR/uv.lock"' in source
    assert "npm ci --dry-run --ignore-scripts" in source
    assert "state.added !== 0 || state.changed !== 0 || state.removed !== 0" in source
    assert 'export HOME="$PRIVATE_DIR/home"' in source
    assert 'export XDG_CONFIG_HOME="$PRIVATE_DIR/xdg-config"' in source
    assert "export AUTH_FAIL_RATE_LIMIT=200" in source
    assert "export AUTH_LOGIN_RATE_LIMIT=200" in source
    assert "export AUTH_LOGIN_USERNAME_RATE_LIMIT=100" in source
    assert "export AUTH_LOGIN_ADMIN_USERNAME_RATE_LIMIT=100" in source
    assert "export AUTH_LOGIN_ADMIN_HOST_RATE_LIMIT=200" in source
    assert "tail -n 100" not in source
    assert "PYTHON_DOTENV_DISABLED=1" in source
    assert "VITE_ENV_DIR" in source
    assert '"$ROOT_DIR/frontend/node_modules/.bin/vite" build' in source
    assert '"$ROOT_DIR/frontend/node_modules/.bin/vite" preview' in source
    assert "import { defineConfig, mergeConfig } from 'vite'" not in source
    assert "const resolved = typeof baseConfig === 'function'" in source
    assert "npm run dev" not in source


def test_documented_complete_journey_commands_bind_the_exact_head() -> None:
    documents = (
        ROOT / "docs" / "development.md",
        ROOT
        / "docs"
        / "superpowers"
        / "plans"
        / "2026-07-11-complete-journey-verification-optimization.md",
    )
    for document in documents:
        commands = [
            line.strip()
            for line in document.read_text(encoding="utf-8").splitlines()
            if line.strip().startswith("scripts/run_complete_journeys_e2e.sh")
        ]
        assert commands, document
        assert all('--expected-head "$(git rev-parse HEAD)"' in command for command in commands)


def test_installed_node_metadata_ignores_absent_optional_dependency_placeholders() -> None:
    script = """
const { normalizedNodeDependencyTree } = require('./scripts/check_complete_journeys_e2e.cjs');
const normalized = normalizedNodeDependencyTree({
  installed: { version: '1.2.3', dependencies: { nested: { version: '4.5.6' } } },
  missingOptional: {},
});
if (JSON.stringify(normalized) !== JSON.stringify({
  installed: { dependencies: { nested: { dependencies: {}, version: '4.5.6' } }, version: '1.2.3' },
})) process.exit(3);
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_map_first_geometry_measures_the_visible_map_viewport() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    geometry = source.split("async function assertMapFirstGeometry", 1)[1].split(
        "async function completeBloomTask", 1
    )[0]

    assert 'document.querySelector("#map-viewport")' in geometry
    assert 'document.querySelector("#map-grid")' not in geometry


@pytest.mark.parametrize("variable", ["BASH_ENV", "PYTHONPATH", "NODE_OPTIONS"])
def test_runner_entrypoint_strips_interpreter_startup_overrides(variable: str) -> None:
    env = os.environ.copy()
    env[variable] = "/tmp/disallowed-startup-override"
    result = _run_runner("--self-test-ports", "41000", "41001", "41002", env=env)
    assert result.returncode == 0, result.stderr


def test_runner_process_group_teardown_is_behavioral() -> None:
    result = _run_runner("--self-test-process-group")
    assert result.returncode == 0, result.stderr


def test_runner_success_cleanup_and_failure_retention_are_behavioral() -> None:
    result = _run_runner("--self-test-cleanup")
    assert result.returncode == 0, result.stderr
    assert "retained" in result.stderr.lower()


def test_seeder_exclusive_output_rejects_symlink_and_hardlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GARDENOPS_COMPLETE_JOURNEYS_E2E_ARTIFACT_DIR", str(tmp_path))
    victim = tmp_path / "victim"
    victim.write_text("unchanged", encoding="utf-8")
    output = tmp_path / "fixture.json"
    output.symlink_to(victim)
    with pytest.raises(FileExistsError):
        _write_json_exclusive(output, {"safe": True})
    assert victim.read_text(encoding="utf-8") == "unchanged"
    output.unlink()
    os.link(victim, output)
    with pytest.raises(FileExistsError):
        _write_json_exclusive(output, {"safe": True})
    assert victim.read_text(encoding="utf-8") == "unchanged"


def test_seeder_rejects_marker_not_bound_to_system_identifier(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    values = {
        "APP_ENV": "test",
        "AUTH_MODE": "session",
        "AUTH_REQUIRED": "true",
        "DATABASE_URL": "postgresql://127.0.0.1:55432/gardenops_test",
        "GARDENOPS_COMPLETE_JOURNEYS_E2E_ALLOW_TRUNCATE": "1",
        "GARDENOPS_COMPLETE_JOURNEYS_E2E_CHILD": "1",
        "GARDENOPS_ATTENTION_FROZEN_DATE": "2026-07-12",
        "GARDENOPS_ATTENTION_FROZEN_NOW_MS": "1783857600000",
        "GARDENOPS_DISPOSABLE_POSTGRES_MARKER": "999.marker",
        "GARDENOPS_DISPOSABLE_POSTGRES_SYSTEM_IDENTIFIER": "123",
        "GARDENOPS_DISPOSABLE_POSTGRES_URL": ("postgresql://127.0.0.1:55432/gardenops_test"),
        "GARDENOPS_COMPLETE_JOURNEYS_E2E_EXPECTED_HEAD": EXPECTED_HEAD,
        "PYTHON_DOTENV_DISABLED": "1",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError, match="not bound"):
        _require_child_environment()


def test_seeder_rejects_stale_review_gated_head(monkeypatch: pytest.MonkeyPatch) -> None:
    values = {
        "APP_ENV": "test",
        "AUTH_MODE": "session",
        "AUTH_REQUIRED": "true",
        "DATABASE_URL": "postgresql://127.0.0.1:55432/gardenops_test",
        "GARDENOPS_ATTENTION_FROZEN_DATE": "2026-07-12",
        "GARDENOPS_ATTENTION_FROZEN_NOW_MS": "1783857600000",
        "GARDENOPS_COMPLETE_JOURNEYS_E2E_ALLOW_TRUNCATE": "1",
        "GARDENOPS_COMPLETE_JOURNEYS_E2E_CHILD": "1",
        "GARDENOPS_COMPLETE_JOURNEYS_E2E_EXPECTED_HEAD": "0" * 40,
        "GARDENOPS_DISPOSABLE_POSTGRES_MARKER": "123.marker",
        "GARDENOPS_DISPOSABLE_POSTGRES_SYSTEM_IDENTIFIER": "123",
        "GARDENOPS_DISPOSABLE_POSTGRES_URL": "postgresql://127.0.0.1:55432/gardenops_test",
        "PYTHON_DOTENV_DISABLED": "1",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError, match="review-gated HEAD mismatch"):
        _require_child_environment()


def test_seeder_requires_a_consistent_frozen_attention_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GARDENOPS_ATTENTION_FROZEN_DATE", raising=False)
    monkeypatch.delenv("GARDENOPS_ATTENTION_FROZEN_NOW_MS", raising=False)
    with pytest.raises(RuntimeError, match="requires a frozen attention clock"):
        _frozen_attention_clock()

    monkeypatch.setenv("GARDENOPS_ATTENTION_FROZEN_DATE", "2026-07-12")
    monkeypatch.setenv("GARDENOPS_ATTENTION_FROZEN_NOW_MS", "1783857600000")
    assert _frozen_attention_clock() == {
        "attention_date": "2026-07-12",
        "attention_now_ms": 1783857600000,
    }

    monkeypatch.setenv("GARDENOPS_ATTENTION_FROZEN_DATE", "2026-07-11")
    with pytest.raises(RuntimeError, match="date and timestamp must agree"):
        _frozen_attention_clock()


def test_optimization_weather_fixture_survives_midnight_boundary() -> None:
    assert _weather_alert_window(today=date(2026, 7, 12)) == (
        "2026-07-10",
        "2026-07-19",
    )


def test_runner_source_contains_required_safety_boundaries() -> None:
    source = RUNNER.read_text(encoding="utf-8")
    for required in (
        "run_fast_postgres_tests.py",
        "GARDENOPS_DISPOSABLE_POSTGRES_URL",
        "GARDENOPS_DISPOSABLE_POSTGRES_MARKER",
        "GARDENOPS_DISPOSABLE_POSTGRES_SYSTEM_IDENTIFIER",
        "git check-ignore",
        "realpath",
        "mktemp -d",
        "umask 077",
        "setsid",
        "kill -TERM",
        "kill -KILL",
        "127.0.0.1",
        "5432",
        "seed_complete_journeys_e2e.py",
        "check_complete_journeys_e2e.cjs",
        "GARDENOPS_ATTENTION_FROZEN_DATE",
        "GARDENOPS_ATTENTION_FROZEN_NOW_MS",
    ):
        assert required in source
    for secret_family in (
        "OPENAI_",
        "ANTHROPIC_",
        "PLANTNET_",
        "SHADEMAP_",
        "AWS_",
        "AZURE_",
        "GCP_",
        "DATABASE_URL",
        "BASH_ENV",
        "NODE_OPTIONS",
        "PYTHONPATH",
    ):
        assert secret_family in source
    seeder_source = SEEDER.read_text(encoding="utf-8")
    assert "pg_control_system()" in (
        ROOT / "scripts" / "seed_optimization_journeys_e2e.py"
    ).read_text(encoding="utf-8")
    assert "verify_optimization_journeys_e2e_database_marker" in seeder_source


def test_phase_one_fixture_and_journey_wiring_are_declared() -> None:
    seeder_source = SEEDER.read_text(encoding="utf-8")
    journey_source = (ROOT / "scripts" / "e2e" / "journeys" / "gardenMapPlants.cjs").read_text(
        encoding="utf-8"
    )
    app_source = (ROOT / "frontend" / "src" / "app.ts").read_text(encoding="utf-8")
    checker_source = CHECKER.read_text(encoding="utf-8")
    for marker in (
        "PHASE_ONE_INDOOR_PLOT_ID",
        "PHASE_ONE_INDOOR_PLANT_ID",
        "PHASE_ONE_CANONICAL_CONTAINER_ID",
        "PHASE_ONE_BETA_INDOOR_PLOT_ID",
        "PHASE_ONE_BETA_INDOOR_ROOM_LABEL",
        "PHASE_ONE_VIEWER_GARDENS",
        "PHASE_ONE_SAVED_VIEW_LABEL",
        "PHASE_ONE_MOBILE_SNAPSHOT_NAME",
        "PHASE_ONE_BROWSER_PLANT_ID",
        "PHASE_ONE_ONBOARDING_HOUSE",
        "_frozen_attention_clock",
        "_garden_graph",
        "_seed_phase_one_fixtures",
        "_seed_viewer_owned_garden_content",
        "_phase_one_fixture_state",
        "_snapshot_payload_projection",
        "_phase_one_stable_domain_projection",
        "_quick_action_records",
        "alpha_snapshot_payload",
        "onboarding_default_context",
        "onboarding_target_gardens",
        "onboarding_target_graphs",
        "cross_garden_links",
        "assignments_with_cross_garden_ownership",
        "lifecycle_audit",
        "restore_import_graphs",
        "stable_domain_projection",
        'subscription_tier="pro"',
    ):
        assert marker in seeder_source
    for marker in (
        "delayGardenSwitchResponses",
        "runOnboardingProfile",
        "assertGlobalSearch",
        "exercisePlantAndSavedView",
        "mutateIndoorPlant",
        "exerciseDiscoverableMobilePlotEdit",
        "createMobileEditorPlot",
        "exerciseCanonicalContainerDesktop",
        "exerciseCanonicalContainerMobile",
        "exerciseCanonicalContainerKeyboard",
        "createCanonicalArea",
        "createCanonicalContainer",
        "placePlantIntoContainer",
        "movePlantFromLocation",
        "exerciseEditorMapObjectWrite",
        "exerciseSnapshotsAndImport",
        "exerciseMobileMapImport",
        "submitMobileQuickAction",
        "assertViewerDenied",
        "viewerFixtureGarden",
        '"viewer-owned plant record"',
        '"viewer-owned read-only plot"',
        "assertEditorAffordances",
        'assignmentPlotId: "P1EDITORASSIGN"',
        "assertMobileFocusReturn",
        "assertRejectedMapImport",
        "assertMalformedMapImportRejectedClientSide",
        "observeMapRenderChurn",
        "observeMapReplaceChildren",
        "captureLayoutDomState",
        "exerciseEditorGardenSettingsAndLayoutWrite",
        "import_rejection_render_churn",
        "successful_map_state_transitions",
        "saveMobileSnapshot",
        "editor_m1_m3_supported_writes",
        "viewer_m1_m3_read_only_behavior",
        "viewer_a3_m4_write_unavailable",
        "role_cross_garden_response_isolation",
        "role_delayed_surfaces",
    ):
        assert marker in journey_source
    quick_action = _javascript_function_containing(
        journey_source,
        "quick action harvest form",
    )
    assert "input[name='plot_ids']" not in quick_action
    assert 'plotPicker.locator(".chip-input__field").fill(alpha.plot_id)' in quick_action
    assert 'plotPicker.locator(".chip-input__option")' in quick_action
    assert 'plotPicker.locator(".chip-input__chip")' in quick_action
    assert "waitFor(() => page.locator" not in journey_source
    for substantive_marker in (
        "#onb-garden-name",
        ".onb-validation--error",
        "#create-plant-form",
        "#edit-plant-form",
        "#plants-mobile-list",
        ".saved-views-save-btn",
        ".indoor-room-input",
        ".drawer-edit-plot-btn",
        "#edit-plot-form",
        ".map-object-intent-form",
        ".map-container-row",
        ".plant-location-picker",
        ".plant-location-picker-option",
        ".plant-location-picker-status",
        "canonical_container_desktop",
        "canonical_container_mobile",
        "canonical_container_keyboard_reflow",
        ".map-object-interaction-surface",
        "has no non-interactive browser hit-test point",
        ".snapshot-restore",
        "#import-map-input",
        "#mobile-import-map-btn",
        "#mobile-map-tools-btn",
        "structurally-incomplete-map.json",
        "malformed-map.json",
        "oversized-map.json",
        "cross-garden map import",
        "divergent-successful-map.json",
        "replace_children_calls",
        "[data-quick-action='log-harvest']",
        "admin-settings",
        "admin_settings_draft_isolation",
        "beta_response_arrived",
        "beta_response_completion_count",
        "response.finished()",
        "plot-alerts",
        "plots",
        "beta_held_surfaces",
    ):
        assert substantive_marker in journey_source
    for obsolete_skip in (
        "onboarding-and-garden-lifecycle-mutation-not-yet-wired",
        "map-object-and-snapshot-restore-mutations-require-existing-reauthorization-flow",
        "offline-provider-and-file-import-dimensions-not-applicable-to-phase-one-browser-slice",
    ):
        assert obsolete_skip not in journey_source
    assert journey_source.count("page.evaluate(async") == 0
    assert "const unitUpdate = await issueBrowserRequest" not in journey_source
    assert "route.fulfill" not in journey_source
    mobile_canonical = journey_source.split("async function exerciseCanonicalContainerMobile", 1)[1]
    mobile_canonical = mobile_canonical.split(
        "async function exerciseCanonicalContainerKeyboard", 1
    )[0]
    assert 'await openIndoor(page, "mobile")' in mobile_canonical
    assert "fixture.phase_one.indoor.room_label" in mobile_canonical
    assert "restored indoor room after canonical mobile move" in mobile_canonical
    delay_start = journey_source.index("async function delayGardenSwitchResponses")
    delay_end = journey_source.index("async function assertGlobalSearch", delay_start)
    delay_source = journey_source[delay_start:delay_end]
    assert "await route.fallback()" in delay_source
    assert "await route.continue()" not in delay_source
    assert "assertDelayedRouteFallsThroughToNetworkGuard" in delay_source
    assert "ROUTE_GUARD_PROBE_URL" in delay_source
    assert "assertions.skipped.push" not in journey_source
    assert '{ profile: "desktop", role: "editor"' in journey_source
    assert '{ profile: "mobile", role: "editor"' in journey_source
    assert '{ profile: "mobile", role: "viewer"' in journey_source
    desktop_admin_start = journey_source.index('} else if (profile === "desktop") {')
    desktop_admin_end = journey_source.index("      } else {", desktop_admin_start)
    desktop_admin_branch = journey_source[desktop_admin_start:desktop_admin_end]
    for marker in (
        "exercisePlantAndSavedView(",
        "mutateIndoorPlant(",
        '"admin desktop"',
        "desktop_admin_mutation_workflows = true",
    ):
        assert marker in desktop_admin_branch
    assert "runGardenMapPlants" in checker_source
    assert '"schema_version": 2' in seeder_source
    lifecycle_contract = checker_source.split("const expectedLifecycleAudit = {", 1)[1].split(
        "};", 1
    )[0]
    for expected in (
        "assignment_create_count: 6",
        "assignment_delete_count: 4",
        "plant_create_count: 3",
        "plant_delete_count: 3",
        "plant_update_count: 6",
    ):
        assert expected in lifecycle_contract
    assert "fitPersistedHouseSizeToGrid" in app_source
    assert "state.houseSize = fitPersistedHouseSizeToGrid(house);" in app_source
    assert "phaseSelected(1)" in checker_source
    assert "snapshotRestore.replace_children_calls === 1" in checker_source
    assert "beta_response_completion_count" in checker_source
    assert "expected_phase_one_viewer_denial_count" not in checker_source
    assert "role_cross_garden_response_isolation" in checker_source
    assert "role_delayed_surfaces" in checker_source
    for marker in (
        "assertExactPhaseOneOnboardingOwnership",
        "assertExactPhaseOneOnboardingGraphs",
        "assertExactPhaseOneOnboardingDefaultContext",
        "assertExactPhaseOneQuickActionRecords",
        "assertExactPhaseOneMobileSnapshot",
        "assertExactPhaseOneRestoreImportGraphs",
        "assertPhaseOneStableDomainProjection",
        "assertNoCrossGardenLinks",
        "assertNoLifecycleResidue",
        "assertNoUnexpectedBackendErrors",
        "assertPhaseOneAuditContract",
        "assertPhaseOneProfileEvidence",
        "assertPhaseZeroProfileEvidence",
        "assertSourceRevisionStable",
        "safeUtcTimestamp",
        "sourceProvenance",
        "canonical_container_desktop",
        "canonical_container_mobile",
        "canonical_container_keyboard_reflow",
        "saved_view_delete_confirmation",
        "indoor_reload_persistence",
        "garden_settings_reload_persistence",
        "editor_settings_layout_reload_persistence",
        "malformed_json",
        "runtime touch evidence",
    ):
        assert marker in checker_source


def test_passkey_prompt_wait_only_skips_explicitly_ineligible_sessions() -> None:
    script = """
const assert = require('node:assert/strict');
const { dismissProactivePasskeyPrompt } = require('./scripts/e2e/completeJourneyBrowser.cjs');
(async () => {
  for (const profile of [null, {}, { passkey_prompt_eligible: true },
    { passkey_prompt_eligible: false }, { passkey_prompt_eligible: 0 }]) {
    const calls = [];
    const dialog = {
      filter: () => dialog, last: () => dialog,
      count: async () => 0,
      waitFor: async (options) => calls.push(options),
      locator: () => ({ click: async () => calls.push('dismiss') }),
    };
    const page = {
      locator: () => dialog,
      waitForResponse: (predicate) => {
        const response = {
          request: () => ({ method: () => 'POST' }),
          url: () => 'http://127.0.0.1/api/auth/passkeys/prompt/dismiss',
          ok: () => true,
        };
        assert.equal(predicate(response), true);
        return Promise.resolve(response);
      },
    };
    const ineligible = profile?.passkey_prompt_eligible === false;
    assert.equal(await dismissProactivePasskeyPrompt(page, 5000, profile), !ineligible);
    assert.deepEqual(calls, ineligible ? [] : [
      { state: 'visible', timeout: 5000 }, 'dismiss', { state: 'detached' },
    ]);
  }
  await assert.rejects(() => dismissProactivePasskeyPrompt({
    locator: () => ({ count: async () => 1 }),
  }, 5000, { passkey_prompt_eligible: false }), /Ineligible session/);
})().catch((error) => { console.error(error); process.exitCode = 1; });
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0, result.stderr
    source = (ROOT / "scripts/e2e/journeys/gardenMapPlants.cjs").read_text(encoding="utf-8")
    assert "await dismissProactivePasskeyPrompt(page, 5_000, profileData);" in source


def test_mobile_plot_hit_test_allows_plot_role_but_rejects_nested_controls() -> None:
    source = (ROOT / "scripts/e2e/journeys/gardenMapPlants.cjs").read_text(encoding="utf-8")
    hit_test = source.split("async function tapMapTarget", 1)[1].split(
        "async function editMobilePlotThroughBottomSheet", 1
    )[0]

    assert "const interactive = hit?.closest" in hit_test
    assert "interactive === element" in hit_test
    assert "!hit.closest" not in hit_test


def test_mobile_surface_cleanup_does_not_clear_focused_map_object_selection() -> None:
    journey_source = (ROOT / "scripts" / "e2e" / "journeys" / "gardenMapPlants.cjs").read_text(
        encoding="utf-8"
    )
    helper_start = journey_source.index("async function closeMobileSurfaces(page)")
    helper_end = journey_source.index("async function openMobileUtility", helper_start)
    helper_source = journey_source[helper_start:helper_end]
    map_sheet_start = helper_source.index("body.mobile-map-sheet-open")
    map_sheet_source = helper_source[map_sheet_start:]

    assert 'page.keyboard.press("Escape")' not in map_sheet_source
    assert '".mobile-map-sheet--open [data-mobile-map-sheet-initial-focus]"' in map_sheet_source
    assert "#mobile-map-layers-close-btn:visible" not in map_sheet_source
    assert "await closeButton.click()" in map_sheet_source
    assert 'page.locator("#mobile-map-sheet-backdrop").click' in map_sheet_source


def test_phase_two_fixture_and_journey_wiring_are_declared() -> None:
    journey_path = ROOT / "scripts" / "e2e" / "journeys" / "dailyAttentionWork.cjs"
    journey_source = journey_path.read_text(encoding="utf-8")
    checker_source = CHECKER.read_text(encoding="utf-8")
    runner_source = RUNNER.read_text(encoding="utf-8")

    assert "MAX_IMPLEMENTED_PHASE=9" in runner_source
    assert "runDailyAttentionWork" in journey_source
    assert 'require("./e2e/journeys/dailyAttentionWork.cjs")' in checker_source
    assert "phaseSelected(2)" in checker_source
    assert "preparePhaseTwoFixtures" in checker_source
    assert '"--prepare-phase-two"' in checker_source
    for journey_id in ("D1", "D2", "D3", "D4", "D5", "R1"):
        assert f'"{journey_id}"' in checker_source


def test_phase_two_weather_fixture_uses_the_current_garden_locations() -> None:
    source = SEEDER.read_text(encoding="utf-8")
    weather_reset = source.split("def _reset_phase_two_weather_cache", 1)[1].split(
        "def _prepare_phase_seven_weather", 1
    )[0]

    assert "SELECT id, latitude, longitude" in weather_reset
    assert "FROM gardens" in weather_reset
    assert "locations[garden_id]" in weather_reset
    assert "weather gardens need configured locations" in weather_reset
    assert "(beta_id, beta_forecast, 59.9239, 10.7622)" not in weather_reset


def test_phase_three_fixture_and_journey_wiring_are_declared() -> None:
    journey_source = (ROOT / "scripts" / "e2e" / "journeys" / "observationToAction.cjs").read_text(
        encoding="utf-8"
    )
    checker_source = CHECKER.read_text(encoding="utf-8")
    runner_source = RUNNER.read_text(encoding="utf-8")
    oracle = json.loads(PHASE_THREE_ORACLE.read_text(encoding="utf-8"))

    assert "MAX_IMPLEMENTED_PHASE=9" in runner_source
    assert "GARDENOPS_E2E_LOOPBACK_PROVIDER=1" in runner_source
    assert "APP_SECRETS_ENCRYPTION_KEY" in runner_source
    assert "readiness-failure.log" in runner_source
    assert "runObservationToAction" in journey_source
    assert 'require("./e2e/journeys/observationToAction.cjs")' in checker_source
    assert "phaseSelected(3)" in checker_source
    assert "assertPhaseThreeMediaGraph" in checker_source
    assert "assertPhaseThreeBoundaryEvidence" in checker_source
    assert "phaseThreeExactMutationContract" in checker_source
    assert oracle["schema_version"] == 2
    assert list(oracle["phase_three"]["profile_boundaries"]) == [
        "admin:desktop",
        "editor:desktop",
        "admin:mobile",
        "editor:mobile",
        "viewer:desktop",
        "viewer:mobile",
    ]
    assert set(oracle["phase_three"]["whole_table_mutation_accounting"]["table_counts"]) == {
        "auth_passkey_challenges",
        "garden_issue_plants",
        "garden_issue_plots",
        "garden_issues",
        "garden_journal_entries",
        "garden_journal_entry_plants",
        "garden_journal_entry_plots",
        "garden_task_plants",
        "garden_task_plots",
        "garden_tasks",
        "harvest_entries",
        "harvest_entry_plants",
        "harvest_entry_plots",
        "media_assets",
        "media_cleanup_jobs",
        "media_links",
        "notification_events",
        "offline_create_operations",
        "plant_media_covers",
        "plants",
        "plot_plants",
        "provider_daily_usage",
        "shademap_cache",
    }
    assert oracle["phase_three"]["fixture"]["media"]["oriented_jpeg"] == {
        "filename": "oriented-2x4.jpg",
        "normalized_height": 4,
        "normalized_width": 2,
        "path": "scripts/e2e/fixtures/media/oriented-2x4.jpg.base64",
        "sha256": "4ce41bd8be69a5ae99e787869d6919e01a88274cfd6411bd2cc3f032ec776776",
        "source_sha256": "7c7fb42e73a095e0fdd87a1337e972c20c8266e0a0a58b78e5f710977dcb6365",
    }
    for journey_id in ("I2", "I3", "P1", "P2", "P3", "P5"):
        assert f'"{journey_id}"' in checker_source


def test_phase_three_lost_ack_and_reopen_are_real_user_flows() -> None:
    journey_source = (ROOT / "scripts" / "e2e" / "journeys" / "observationToAction.cjs").read_text(
        encoding="utf-8"
    )
    issue_component = (ROOT / "frontend" / "src" / "components" / "issues.ts").read_text(
        encoding="utf-8"
    )
    issue_tab = (ROOT / "frontend" / "src" / "tabs" / "issuesTab.ts").read_text(encoding="utf-8")

    assert "window.__phaseThreeAckDropped = true" in journey_source
    assert "journal server commit before simulated acknowledgement loss" in journey_source
    assert "journal replay response evidence before lost-ack reload" in journey_source
    assert "response_ack_loss_simulated: true" in journey_source
    generated_id_check = journey_source.index("assertGeneratedOfflineOperationIds(generatedQueued)")
    deterministic_rewrite = journey_source.index(
        "assignOfflineOperationSlots(page, phaseThree.operation_slots)"
    )
    assert generated_id_check < deterministic_rewrite
    assert "exerciseDelayedIssueGardenSwitch" in journey_source
    assert 'await page.route("**/api/issues*", handler)' in journey_source
    assert "stale_response_rejected_after_garden_switch" in journey_source
    assert "lost-ack-simulation-not-feasible" not in journey_source
    assert (
        journey_source.count('form.locator(".media-file-input").setInputFiles(mediaInput(options))')
        >= 3
    )
    assert 't("issues.action_reopen")' in issue_component
    assert "onReopen" in issue_component
    assert "handleReopenIssue" in issue_tab
    assert 'updateIssueApi(issue.id, { status: "open" })' in issue_tab


def test_phase_three_photo_advisories_cover_mobile_and_role_boundaries() -> None:
    journey_source = (ROOT / "scripts" / "e2e" / "journeys" / "observationToAction.cjs").read_text(
        encoding="utf-8"
    )
    checker_source = CHECKER.read_text(encoding="utf-8")
    oracle = json.loads(PHASE_THREE_ORACLE.read_text(encoding="utf-8"))

    assert "exerciseIdentifyAdvisory" in journey_source
    assert "exerciseDiagnosisAdvisory" in journey_source
    assert "dismissProactivePasskeyPrompt" in journey_source
    assert 'result.checks.last_completed_step = "mobile-identify-advisory"' in journey_source
    assert "identification_write_entry_disabled" in journey_source
    assert "diagnosis_write_entry_hidden" in journey_source
    assert "Phase 3 editor photo advisory proof is incomplete" in checker_source
    assert "Phase 3 viewer photo-to-action denial proof is incomplete" in checker_source
    assert '"/api/auth/passkeys/prompt/dismiss"' in checker_source
    diagnosis_lifecycle = _javascript_function_containing(
        journey_source, "const title = phaseThree.labels.issue_online;"
    )
    assert 'issueDialog.waitFor({ state: "detached" })' not in diagnosis_lifecycle
    assert oracle["phase_three"]["profile_boundaries"]["editor:desktop"]["provider_counts"] == {
        "users": {
            "admin": {"diagnose": 1, "identify": 1},
            "editor": {"diagnose": 1, "identify": 1},
        },
    }
    assert oracle["phase_three"]["profile_boundaries"]["admin:mobile"]["provider_counts"] == {
        "users": {
            "admin": {"diagnose": 2, "identify": 2},
            "editor": {"diagnose": 1, "identify": 1},
        },
    }


def test_phase_three_exact_mutation_contract_selects_rollup_baseline_variant() -> None:
    script = """
const fs = require('node:fs');
const {
  phaseThreeExactMutationContract,
  phaseThreeOracle,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = { phase_three: { date: '2026-07-11' } };
const oracle = phaseThreeOracle();
const missing = phaseThreeExactMutationContract({ harvest_rollups: [] }, fixture, oracle);
if (missing.rollupVariant !== 'rollup_missing') process.exit(2);
if (missing.accounting.app_settings.expected_added !== 1
  || missing.accounting.app_settings.expected_removed !== 0
  || missing.accounting.app_settings.expected_identity_added !== 1) process.exit(3);
const present = phaseThreeExactMutationContract(
  { harvest_rollups: [{ key: 'harvest_rollup:1:2026' }] }, fixture, oracle,
);
if (present.rollupVariant !== 'rollup_present') process.exit(4);
if (present.accounting.app_settings.expected_added !== 1
  || present.accounting.app_settings.expected_removed !== 1
  || present.accounting.app_settings.expected_identity_updated !== 1) process.exit(5);
if (present.allowedTables.size !== 24) process.exit(6);
const expired = phaseThreeExactMutationContract(
  { harvest_rollups: [] }, fixture, oracle,
  { auth_passkey_challenges: ['a'.repeat(64)], offline_create_operations: ['b'.repeat(64)] },
);
if (expired.accounting.auth_passkey_challenges.expected_removed !== 1
  || expired.accounting.auth_passkey_challenges.expected_identity_removed !== 1
  || expired.accounting.offline_create_operations.expected_removed !== 1
  || expired.accounting.offline_create_operations.expected_identity_removed !== 1
  || expired.accounting.auth_passkey_challenges.expected_removed_identity_digests[0]
    !== 'a'.repeat(64)
  || expired.accounting.offline_create_operations.expected_removed_identity_digests[0]
    !== 'b'.repeat(64)) process.exit(7);
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_phase_three_expiry_cleanup_requires_matching_expired_row_identities() -> None:
    script = """
const crypto = require('node:crypto');
const {
  assertExpiredPasskeyChallengeCleanup, assertPhaseThreeExpiryCleanup,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const hash = (value) => crypto.createHash('sha256').update(JSON.stringify(value)).digest('hex');
const challengeId = hash({ id: 12 });
const operations = Array.from({ length: 4 }, (_, index) => ({
  endpoint: '/api/gardens/tasks', garden_id: 1,
  operation_id: `00000000-0000-4000-8000-00000000000${index}`,
}));
const operationIds = operations.map((row) => hash(row));
const projection = (ids) => ids.map((id) => ({
  identity_digest: id, row_digest: 'f'.repeat(64),
}));
const before = {
  phase_five_state: { challenge_projection: [{
    domain_identity_digest: challengeId, expires_at_ms: 100,
    identity_digest: 'a'.repeat(64),
  }] },
  phase_two_state: { offline_operations: operations },
  phase_three_state: { prior_offline_operations: operations.map((row) => ({
    ...row, created_at_ms: 1, expires_at_ms: 100,
  })) },
  domain_tables: {
    auth_passkey_challenges: { row_projections: projection([challengeId]) },
    offline_create_operations: { row_projections: projection(operationIds) },
  },
};
const after = {
  phase_five_state: { challenge_projection: [], snapshot_at_ms: 200 },
  phase_three_state: { prior_offline_operations: [] },
  domain_tables: {
    auth_passkey_challenges: { row_projections: [] },
    offline_create_operations: { row_projections: [] },
  },
};
const cleanup = assertPhaseThreeExpiryCleanup(before, after, true);
if (cleanup.auth_passkey_challenges[0] !== challengeId
  || cleanup.offline_create_operations.length !== 4) process.exit(2);
if (assertExpiredPasskeyChallengeCleanup(before, after, 'Phase 4')[0] !== challengeId)
  process.exit(7);
before.phase_three_state.prior_offline_operations[0].expires_at_ms = 201;
try { assertPhaseThreeExpiryCleanup(before, after, true); process.exit(3); }
catch (error) {
  if (!String(error.message).includes('exactly the expired Phase 2')) process.exit(4);
}
before.phase_three_state.prior_offline_operations[0].expires_at_ms = 100;
before.domain_tables.auth_passkey_challenges.row_projections[0].identity_digest = 'b'.repeat(64);
try { assertPhaseThreeExpiryCleanup(before, after, true); process.exit(5); }
catch (error) {
  if (!String(error.message).includes('different database row')) process.exit(6);
}
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_phase_three_prior_offline_query_includes_uuid_task_operations() -> None:
    source = SEEDER.read_text(encoding="utf-8")
    phase_three = source.split("def _phase_three_runtime_state(", 1)[1].split(
        "def _phase_four_runtime_state(", 1
    )[0]
    prior_query = phase_three.split("prior_operation_rows = conn.execute(", 1)[1].split(
        ").fetchall()", 1
    )[0]
    assert "operation_id LIKE 'phase2-%%'" in prior_query
    assert "OR target_id = ANY(%s)" in prior_query
    assert "(list(PHASE_TWO_TASKS.values()),)" in prior_query


def test_phase_three_boundary_contract_rejects_profile_state_drift() -> None:
    script = """
const {
  assertPhaseThreeBoundaryEvidence,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const profile = 'viewer:desktop';
const emptyState = {
  cleanup_jobs: [], harvests: [], identified_plant_count: 0, issue_followups: [],
  issue_journals: [], issue_notifications: [], issues: [], journals: [], media: [],
  offline_operations: [], provider_usage: [], seen_state: [{ plant_id: 'PLT-A' }],
};
const filesystem = { files: [] };
const fixture = { gardens: { alpha: { id: 1 } }, roles: { admin: 'admin' } };
const contract = {
  cleanup_jobs: 0, filesystem_files: 0, harvests: 0, identified_plant_count: 0,
  issue_followups: 0, issue_journals: 0, issue_notifications: 0, issues: 0,
  journals: 0, media: 0, offline_operations: 0,
  provider_counts: { diagnose: 0, identify: 0 },
};
const oracle = { phase_three: { profile_boundaries: { [profile]: contract } } };
const boundary = { database: structuredClone(emptyState), filesystem, profile };
assertPhaseThreeBoundaryEvidence([boundary], emptyState, fixture, oracle);
boundary.database.issues.push({ public_id: 'unexpected' });
try {
  assertPhaseThreeBoundaryEvidence([boundary], emptyState, fixture, oracle);
  process.exit(2);
} catch (error) {
  if (!String(error.message).includes('issues count diverged')) process.exit(3);
}
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_phase_four_fixture_journey_and_database_contract_are_declared() -> None:
    journey = ROOT / "scripts" / "e2e" / "journeys" / "planningAndReporting.cjs"
    journey_source = journey.read_text(encoding="utf-8")
    checker_source = CHECKER.read_text(encoding="utf-8")
    seeder_source = SEEDER.read_text(encoding="utf-8")
    runner_source = RUNNER.read_text(encoding="utf-8")
    oracle = json.loads(PHASE_FOUR_ORACLE.read_text(encoding="utf-8"))

    assert "MAX_IMPLEMENTED_PHASE=9" in runner_source
    assert 'require("./e2e/journeys/planningAndReporting.cjs")' in checker_source
    assert "phaseSelected(4)" in checker_source
    assert "runPlanningAndReporting" in checker_source
    assert "assertPhaseFourDatabaseState" in checker_source
    assert "assertPhaseFourAuditEvents" in checker_source
    assert "_phase_four_runtime_state" in seeder_source
    assert "phase_four_state" in seeder_source
    assert "task.rule_source LIKE %s" in seeder_source
    assert '(garden_ids, "workflow:%")' in seeder_source
    assert "SELECT plot.public_id" not in seeder_source
    assert oracle["schema_version"] == 1
    assert oracle["phase_four"]["profile_order"] == [
        "admin:desktop",
        "editor:desktop",
        "admin:mobile",
        "editor:mobile",
        "viewer:desktop",
        "viewer:mobile",
    ]
    assert oracle["phase_four"]["database_boundaries"]["owned_tables"] == [
        "app_settings",
        "garden_tasks",
        "inventory_items",
        "inventory_transactions",
        "procurement_items",
        "user_calendar_preferences",
    ]
    for journey_id in ("P4", "P6", "I1", "L1", "L2", "R2", "R3"):
        assert f'"{journey_id}"' in checker_source
    for contract in (
        "expected_quantity",
        "receipt_inventory_transaction_id",
        "planner_goal_preferences",
        "report_source_rows",
        "cross_garden_rows_unchanged",
    ):
        assert contract in checker_source or contract in seeder_source
    assert "exerciseDelayedGardenResponses" in journey_source
    for marker in (
        "createInventoryLedgerThroughUi",
        "createProcurementLifecycleThroughUi",
        "exercisePlannerAndReportsThroughUi",
        "waitForApiResponse",
        '"#inv-tx-qty"',
        '"#procurement-save-btn"',
        '"Start workflow"',
        'openSubMode(page, "insights", "statistics", "#statistics-view")',
        'name: "Export CSV"',
        'name: "Export JSON"',
        "const [download] = await Promise.all([",
        "procurement receipt inventory row",
        '"#inventory-table-body:visible tr, #inventory-mobile-list:visible .inventory-card"',
        "openMobileUtilityIfPresent",
        'page.locator("#mobile-global-plant-search")',
        "waitForGardenRefresh",
        "{ requireContent: false }",
        "completeWorkflowTaskThroughUi",
        'entry.id === "midsummer_check"',
        'step.id === "pest_check"',
        'data-tasks-view="month"',
        'selectOption("completed")',
        'target: "tasks", view: "overdue"',
    ):
        assert marker in journey_source
    for endpoint in (
        "**/api/inventory*",
        "**/api/procurement*",
        "**/api/planner/suggestions*",
        "**/api/statistics/reports*",
    ):
        assert endpoint in journey_source


def test_phase_four_oracle_keeps_unsupported_scope_honest() -> None:
    oracle = json.loads(PHASE_FOUR_ORACLE.read_text(encoding="utf-8"))["phase_four"]
    assert oracle["support"] == {
        "backup_restore": "unsupported",
        "care_local_catalogue": "proven",
        "external_catalogue": "not_applicable",
        "generic_import": "unsupported",
        "ics_import": "unsupported",
        "suggestion_acceptance": "unsupported",
        "workflow_instance_lifecycle": "unsupported",
        "zip_export": "unsupported",
    }
    journey_source = (ROOT / "scripts" / "e2e" / "journeys" / "planningAndReporting.cjs").read_text(
        encoding="utf-8"
    )
    for forbidden_claim in ("restoreBackup", "importIcs", "acceptSuggestion", "downloadZip"):
        assert forbidden_claim not in journey_source


def test_phase_four_csv_parser_preserves_formula_escape_and_quoted_fields() -> None:
    script = r"""
const { parseCsv } = require('./scripts/e2e/journeys/planningAndReporting.cjs');
const rows = parseCsv('label,quantity,date\r\n"\'  =Phase 4, ""Ledger"" seeds",8,2026-07-15\r\n');
if (rows.length !== 1) process.exit(2);
if (rows[0].label !== '\'  =Phase 4, "Ledger" seeds') process.exit(3);
if (rows[0].quantity !== '8' || rows[0].date !== '2026-07-15') process.exit(4);
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_phase_four_static_product_contracts_exist_before_browser_execution() -> None:
    inventory = (ROOT / "gardenops" / "routers" / "inventory.py").read_text(encoding="utf-8")
    procurement = (ROOT / "gardenops" / "routers" / "procurement.py").read_text(encoding="utf-8")
    planner = (ROOT / "gardenops" / "routers" / "planner.py").read_text(encoding="utf-8")
    workflows = (ROOT / "gardenops" / "routers" / "workflows.py").read_text(encoding="utf-8")
    statistics = (ROOT / "gardenops" / "routers" / "statistics.py").read_text(encoding="utf-8")
    statistics_tab = (ROOT / "frontend" / "src" / "tabs" / "statisticsTab.ts").read_text(
        encoding="utf-8"
    )
    inventory_tab = (ROOT / "frontend" / "src" / "tabs" / "inventoryTab.ts").read_text(
        encoding="utf-8"
    )
    procurement_tab = (ROOT / "frontend" / "src" / "tabs" / "procurementTab.ts").read_text(
        encoding="utf-8"
    )

    assert "delta: Decimal" in inventory
    assert "Transaction would make stock negative" in inventory
    assert "receipt_inventory_transaction_id" in procurement
    assert "Received procurement items are immutable" in procurement
    assert '@router.get("/planner/goal")' in planner
    assert '@router.put("/planner/goal")' in planner
    assert "pg_advisory_xact_lock" in workflows
    assert '@router.get("/statistics/reports")' in statistics
    assert "fetchPlannerGoalApi" in statistics_tab
    assert "savePlannerGoalApi" in statistics_tab
    assert "isCurrentStatisticsRequest" in statistics_tab
    assert "isCurrentInventoryRequest" in inventory_tab
    assert "isCurrentProcurementRequest" in procurement_tab


def test_phase_five_fixture_journey_and_identity_contract_are_declared() -> None:
    journey = ROOT / "scripts" / "e2e" / "journeys" / "identityAndRoles.cjs"
    journey_source = journey.read_text(encoding="utf-8")
    checker_source = CHECKER.read_text(encoding="utf-8")
    seeder_source = SEEDER.read_text(encoding="utf-8")
    runner_source = RUNNER.read_text(encoding="utf-8")
    oracle = json.loads(PHASE_FIVE_ORACLE.read_text(encoding="utf-8"))

    assert "MAX_IMPLEMENTED_PHASE=9" in runner_source
    assert 'require("./e2e/journeys/identityAndRoles.cjs")' in checker_source
    assert "phaseSelected(5)" in checker_source
    assert "runIdentityAndRoles" in checker_source
    assert "assertPhaseFiveDatabaseState" in checker_source
    assert "assertPhaseFiveAuditEvents" in checker_source
    assert "_phase_five_runtime_state" in seeder_source
    assert "phase_five_state" in seeder_source
    assert "AUTH_MFA_SECRET_KEY" in runner_source
    assert "complete-journeys-e2e-mfa-key-only" in runner_source
    assert oracle["schema_version"] == 2
    assert oracle["phase_five"]["profile_order"] == [
        "admin:desktop",
        "admin:mobile",
        "editor:desktop",
        "editor:mobile",
        "viewer:desktop",
        "viewer:mobile",
    ]
    assert {
        "auth_passkey_challenges",
        "gardens",
        "layout_state",
        "plots",
        "plot_ownership",
        "provider_daily_usage",
        "security_runtime_flags",
        "shademap_cache",
    }.issubset(oracle["phase_five"]["database_boundaries"]["owned_tables"])
    assert oracle["phase_five"]["read_side_effects"] == {
        "exact_counts": {
            "provider_daily_usage": {"added": 0, "removed": 0},
            "shademap_cache": {"added": 0, "removed": 0},
        },
        "exact_identity_counts": {
            "provider_daily_usage": {"added": 0, "removed": 0, "updated": 0},
            "shademap_cache": {"added": 0, "removed": 0, "updated": 0},
        },
    }
    for marker in (
        "phaseFiveExpectedAdded",
        "phaseFiveExpectedGardenAdditions",
        "phaseFiveReadSideEffects",
        "passkey_challenge_retention_exact",
        "incident_control_restored_exact",
        "auth_users_exact",
        "audit_incident_503_correlated",
        "challenge_count_derived_from_profiles",
        "idle_and_absolute_session_expiry",
        "live_role_refresh",
        "revoked_passkey_denial",
        "passwordless_invitation",
        "passwordless_passkey_redundancy",
        "cross_garden_and_stale_csrf_denials",
        "mobile_membership_invitation",
        "mobile_session_revocation",
    ):
        assert marker in checker_source
    for journey_id in ("A1", "A2", "A4", "C1", "C3", "C5", "CROSS-02"):
        assert f'"{journey_id}"' in checker_source
    for marker in (
        'client.send("WebAuthn.enable")',
        'client.send("WebAuthn.addVirtualAuthenticator"',
        "createUserInvitation",
        "createGardenInvitation",
        "acceptInvitation",
        "exerciseInvalidInvitation",
        "exercisePasskeys",
        "exerciseTotp",
        "exerciseSessionRevocation",
        "exerciseIncidentControl",
        "exerciseRoleSurface",
        "backupAuthenticatorId",
        "holdRegistrationOptions",
        "Passwordless passkey sign-in failed",
        "Revoked browser session remained authorized",
        "Invalid invitation attempt changed account or invitation counts",
    ):
        assert marker in journey_source
    for forbidden in ("route.fulfill(", "context.addCookies(", "page.setContent("):
        assert forbidden not in journey_source


def test_phase_five_mobile_profiles_own_mobile_identity_operations() -> None:
    source = (ROOT / "scripts" / "e2e" / "journeys" / "identityAndRoles.cjs").read_text(
        encoding="utf-8"
    )
    run_profile = source.split("async function runProfile(options, shared)", 1)[1]
    admin_mobile = run_profile.split('role === "admin" && profile === "mobile"', 1)[1].split(
        'role === "editor" && profile === "mobile"', 1
    )[0]
    editor_mobile = run_profile.rsplit('role === "editor" && profile === "mobile"', 1)[1].split(
        'role === "viewer" && profile === "mobile"', 1
    )[0]

    assert "createGardenInvitation(page, fixture, profile, options.password)" in admin_mobile
    assert "exerciseSessionRevocation(options, page, profile)" in admin_mobile
    assert "mobile_membership_invitation" in admin_mobile
    assert "mobile_session_revocation" in admin_mobile
    session_revocation = source.split("async function exerciseSessionRevocation", 1)[1].split(
        "function ageDisposableSession", 1
    )[0]
    assert (
        "await confirmVisibleDialog(page);\n    assert((await revokePending).ok()"
        in session_revocation
    )
    assert "acceptInvitation(" in editor_mobile
    assert "exercisePasswordlessPasskeyRedundancy(" in editor_mobile
    assert "exerciseEditorAuthorizationDenials(" in editor_mobile


def test_phase_six_offline_browser_journey_and_harness_are_registered() -> None:
    journey = ROOT / "scripts/e2e/journeys/offlineAndFailureRecovery.cjs"
    journey_source = journey.read_text(encoding="utf-8")
    checker_source = CHECKER.read_text(encoding="utf-8")
    seeder_source = SEEDER.read_text(encoding="utf-8")
    runner_source = RUNNER.read_text(encoding="utf-8")
    oracle = json.loads(PHASE_SIX_ORACLE.read_text(encoding="utf-8"))

    assert "MAX_IMPLEMENTED_PHASE=9" in runner_source
    assert 'require("./e2e/journeys/offlineAndFailureRecovery.cjs")' in checker_source
    assert "phaseSelected(6)" in checker_source
    assert "runOfflineAndFailureRecovery" in checker_source
    assert "assertPhaseSixAuditEvents" in checker_source
    assert "assertPhaseSixProfileEvidence" in checker_source
    assert 'phaseSelected(6) ? ["OFF-01"]' in checker_source
    assert "_load_phase_six_oracle" in seeder_source
    assert '"phase_six": _phase_six_fixture_state()' in seeder_source
    assert oracle["schema_version"] == 1
    assert oracle["phase_six"]["profile_order"] == ["admin:desktop", "admin:mobile"]
    assert oracle["phase_six"]["fixture"]["profiles"] == {
        "desktop": {
            "journal_title": "Phase 6 lost acknowledgement observation desktop",
            "retry_as_new_title": "Recovered issue observation desktop",
        },
        "mobile": {
            "journal_title": "Phase 6 lost acknowledgement observation mobile",
            "retry_as_new_title": "Recovered issue observation mobile",
        },
    }
    assert oracle["phase_six"]["browser_contract"]["failed_families"] == [
        "journal",
        "issues",
        "harvest",
        "task_action",
        "media_upload",
    ]
    assert oracle["phase_six"]["browser_contract"]["recovery_collapsed_by_default"] is True
    assert oracle["phase_six"]["browser_contract"]["retry_as_new_replacement_count"] == 1
    assert oracle["phase_six"]["audit_contract"]["additional_login_count"] == 2
    assert sum(event["count"] for event in oracle["phase_six"]["audit_contract"]["events"]) == 31
    assert any(
        event
        == {
            "actor": "anonymous",
            "count": 2,
            "garden": None,
            "method": "POST",
            "path": "/api/client-errors",
            "status_code": 204,
        }
        for event in oracle["phase_six"]["audit_contract"]["events"]
    )
    assert oracle["phase_six"]["read_side_effects"] == {
        "exact_counts": {
            "garden_issues": {"added": 2, "removed": 0},
            "garden_journal_entries": {"added": 4, "removed": 0},
            "garden_tasks": {"added": 2, "removed": 0},
            "notification_events": {"added": 4, "removed": 0},
            "offline_create_operations": {"added": 4, "removed": 0},
            "provider_daily_usage": {"added": 0, "removed": 0},
            "shademap_cache": {"added": 0, "removed": 0},
        },
        "exact_identity_counts": {
            "garden_issues": {"added": 2, "removed": 0, "updated": 0},
            "garden_journal_entries": {"added": 4, "removed": 0, "updated": 0},
            "garden_tasks": {"added": 2, "removed": 0, "updated": 0},
            "notification_events": {"added": 4, "removed": 0, "updated": 0},
            "offline_create_operations": {"added": 4, "removed": 0, "updated": 0},
            "provider_daily_usage": {"added": 0, "removed": 0, "updated": 0},
            "shademap_cache": {"added": 0, "removed": 0, "updated": 0},
        },
    }
    assert {"provider_daily_usage", "shademap_cache"}.issubset(
        oracle["phase_six"]["database_boundaries"]["owned_tables"]
    )
    for marker in (
        "route.fetch()",
        'route.abort("failed")',
        "captureNetworkFailures",
        "consumeExpectedNetworkFailure",
        "setOffline(true)",
        "setOffline(false)",
        "independent postcondition",
        "Retry as new",
        "failed-work recovery was not collapsed by default",
        "retry-as-new did not create exactly one replacement",
        "logout retained another account's drafts",
        "Garden A draft replayed into Garden B",
        "#mobile-tab-activity",
        "#mobile-garden-select",
        "#mobile-auth-btn",
        "profileFixture",
        "waitForLostAckTelemetry",
    ):
        assert marker in journey_source
    assert "phase_six_map_bootstrap_read_side_effect_oracle" in checker_source
    for forbidden in ("route.fulfill(", "page.setContent("):
        assert forbidden not in journey_source


def test_phase_seven_provider_weather_journey_and_harness_are_registered() -> None:
    journey = ROOT / "scripts" / "e2e" / "journeys" / "providersAndWeather.cjs"
    fixture = ROOT / "scripts" / "e2e" / "providers" / "deterministicLoopbackProvider.cjs"
    journey_source = journey.read_text(encoding="utf-8")
    fixture_source = fixture.read_text(encoding="utf-8")
    checker_source = CHECKER.read_text(encoding="utf-8")
    seeder_source = SEEDER.read_text(encoding="utf-8")
    runner_source = RUNNER.read_text(encoding="utf-8")
    oracle = json.loads(PHASE_SEVEN_ORACLE.read_text(encoding="utf-8"))

    assert "MAX_IMPLEMENTED_PHASE=9" in runner_source
    assert "GARDENOPS_E2E_LOOPBACK_PROVIDER=1" in runner_source
    assert 'require("./e2e/journeys/providersAndWeather.cjs")' in checker_source
    assert "phaseSelected(7)" in checker_source
    assert "runProvidersAndWeather" in checker_source
    assert "assertPhaseSevenDatabaseState" in checker_source
    assert '"Phase 7 stale-weather fixture was not prepared"' in checker_source
    assert "assertPhaseSevenAuditEvents" in checker_source
    assert "assertPhaseSevenProfileEvidence" in checker_source
    assert "provider_budgets_exact" in checker_source
    assert "preparePhaseSevenFixtures" in checker_source
    assert "_load_phase_seven_oracle" in seeder_source
    assert "_prepare_phase_seven_weather" in seeder_source
    assert '"weather": weather' in seeder_source
    assert '"Complete journey Phase 7 weather cache is missing"' not in seeder_source
    assert '"phase_seven": _phase_seven_fixture_state()' in seeder_source
    assert oracle["schema_version"] == 1
    assert oracle["phase_seven"]["profile_order"] == [
        "admin:desktop",
        "admin:mobile",
        "editor:desktop",
        "viewer:desktop",
    ]
    assert oracle["phase_seven"]["fixture"]["weather"]["stale_age_ms"] > 0
    assert {"auth_passkey_challenges"}.issubset(
        oracle["phase_seven"]["database_boundaries"]["owned_tables"]
    )
    assert any(
        event["path"] == "/api/ai/garden-chat" and event["status_code"] == 429
        for event in oracle["phase_seven"]["audit_contract"]["events"]
    )
    chat_writes = {
        (event["actor"], event["status_code"]): event["count"]
        for event in oracle["phase_seven"]["audit_contract"]["events"]
        if event["method"] == "POST" and event["path"] == "/api/ai/garden-chat"
    }
    assert chat_writes == {
        ("admin", 200): 2,
        ("admin", 429): 1,
        ("editor", 200): 1,
        ("viewer", 200): 1,
    }
    assert any(
        event["path"] == "/api/weather/check" and event["status_code"] == 200
        for event in oracle["phase_seven"]["audit_contract"]["events"]
    )
    provider_writes = {
        (event["actor"], event["status_code"]): event["count"]
        for event in oracle["phase_seven"]["audit_contract"]["events"]
        if event["method"] == "PUT" and event["path"] == "/api/admin/provider-settings"
    }
    assert provider_writes == {("admin", 200): 2, ("editor", 403): 1, ("viewer", 403): 1}
    assert oracle["phase_seven"]["database_boundaries"]["provider_settings"] == {
        "database_secrets": [],
        "database_settings": [
            {"key": "ai_provider", "value": "openai"},
            {"key": "openai_fast_model", "value": "gpt-5.4-mini"},
            {"key": "openai_model", "value": "gpt-5.5"},
        ],
    }
    for marker in (
        "provider_fixture_redacted",
        "exerciseProviderSettingsAdmin",
        "assertProviderSettingsRoleBoundary",
        "MANAGED_PROVIDER_SECRET",
        "provider_settings",
        '"/api/admin/provider-settings"',
        "reauthentication_enforced",
        "Phase 7 editor",
        "Phase 7 viewer",
        "exerciseStaleWeather",
        "#mobile-admin-btn:visible",
    ):
        assert marker in journey_source
    for marker in (
        '"127.0.0.1"',
        '"timeout"',
        '"malformed"',
        '"quota"',
        '"unauthorized"',
        '"partial"',
        '"/__fixture__/state"',
    ):
        assert marker in fixture_source
    for forbidden in ("route.fulfill(", "context.addCookies(", "page.setContent("):
        assert forbidden not in journey_source
    assert "addInitScript(" not in journey_source


def test_phase_eight_accessibility_responsive_journey_and_harness_are_registered() -> None:
    journey = ROOT / "scripts" / "e2e" / "journeys" / "accessibilityAndResponsive.cjs"
    inventory = ROOT / "tests" / "accessibility_expectations.yaml"
    journey_source = journey.read_text(encoding="utf-8")
    inventory_source = inventory.read_text(encoding="utf-8")
    checker_source = CHECKER.read_text(encoding="utf-8")
    runner_source = RUNNER.read_text(encoding="utf-8")

    assert "MAX_IMPLEMENTED_PHASE=9" in runner_source
    assert 'require("./e2e/journeys/accessibilityAndResponsive.cjs")' in checker_source
    assert "phaseSelected(8)" in checker_source
    assert "runAccessibilityAndResponsive" in checker_source
    assert "assertPhaseEightProfileEvidence" in checker_source
    assert "assertPhaseEightDatabaseState" in checker_source
    assert "screen_reader_boundary" in checker_source
    assert "phaseEightDatabaseBaseline," in checker_source
    assert "const PHASE_EIGHT_ALLOWED_TABLES" in checker_source
    assert "const phaseEightAllowedTables = new Set(PHASE_EIGHT_ALLOWED_TABLES);" in checker_source
    assert "function assertPhaseEightWholeTableMutationAccounting" in checker_source
    assert "phase_eight_grouped_fertilize_completion" in checker_source
    assert "initial?.phase_eight_state?.completion_validation_task" in checker_source
    assert "fixture?.phase_eight?.completion_validation_task?.public_id" in checker_source
    assert "options.fixture.phase_eight?.completion_validation_task?.public_id" in journey_source
    assert "options.fixture.phase_two.task_ids.fertilize_grouped" not in journey_source
    assert journey_source.index('["admin", "tablet"]') < journey_source.index(
        '["admin", "desktop"]'
    )
    for marker in (
        "assertAxeState",
        "chromiumAXTree",
        "assertFocusVisibleAndUnobscured",
        "task-completion-list input[type='checkbox']",
        "assertTouchTargets",
        'const mobileFab = page.locator("#mobile-fab:visible")',
        "desktop-reflow-200",
        "desktop-reduced-motion",
        "mobile-reduced-motion",
        "task-completion-validation",
        "notification-panel",
        "read-only-map-and-tasks",
    ):
        assert marker in journey_source
    for state_id in (
        "authenticated-map",
        "today-attention",
        "task-completion-validation",
        "notification-panel",
        "read-only-map-and-tasks",
        "invitation-loading-and-retry",
        "journal-and-issue-composers",
        "offline-terminal-recovery",
        "provider-chat-recovery",
    ):
        assert f"id: {state_id}" in inventory_source
    for forbidden in ("route.fulfill(", "context.addCookies(", "page.setContent("):
        assert forbidden not in journey_source


def test_phase_nine_runner_selects_the_test_performance_app_through_seasonal_wrapper() -> None:
    runner_source = RUNNER.read_text(encoding="utf-8")
    seasonal_source = (ROOT / "scripts" / "e2e" / "seasonalWorkflowTestApp.py").read_text(
        encoding="utf-8"
    )
    performance_source = (ROOT / "scripts" / "e2e" / "performanceFastapiApp.py").read_text(
        encoding="utf-8"
    )
    phase_app = "scripts.e2e.seasonalWorkflowTestApp:app"
    default_match = re.search(
        r"(?m)^(?P<variable>[A-Z][A-Z0-9_]*)=(?:\"|')?gardenops\.main:app(?:\"|')?\s*$",
        runner_source,
    )

    assert "MAX_IMPLEMENTED_PHASE=9" in runner_source
    assert default_match, "The runner must default to the production ASGI app"
    seasonal_selection = re.search(
        r"if\s+\(\(\s*THROUGH_PHASE\s*>=\s*4\s*\)\)\s*;?\s*then"
        r"(?P<body>.*?)\n\s*fi\b",
        runner_source,
        re.DOTALL,
    )
    assert seasonal_selection, "The seasonal backend must start at phase 4"
    variable = default_match.group("variable")
    assert re.search(
        rf"(?m)^\s*{re.escape(variable)}=(?:\"|')?{re.escape(phase_app)}(?:\"|')?\s*$",
        seasonal_selection.group("body"),
    )
    performance_selection = re.search(
        r"if\s+\(\(\s*THROUGH_PHASE\s*>=\s*9\s*\)\)\s*;?\s*then"
        r"(?P<body>.*?)\n\s*fi\b",
        runner_source,
        re.DOTALL,
    )
    assert performance_selection, "Phase 9 query evidence must be selected by THROUGH_PHASE"
    assert (
        "export GARDENOPS_PERFORMANCE_QUERY_EVIDENCE_PATH="
        '"$ARTIFACT_DIR/phase-nine-query-evidence.jsonl"'
    ) in performance_selection.group("body")
    assert runner_source.count(phase_app) == 1
    assert "scripts.e2e.performanceFastapiApp:app" not in runner_source
    assert (
        'if int(os.environ.get("GARDENOPS_COMPLETE_JOURNEYS_E2E_THROUGH_PHASE", "0")) >= 9:'
        in seasonal_source
    )
    assert "from scripts.e2e.performanceFastapiApp import app as app" in seasonal_source
    assert "else:\n    from gardenops.main import app as app" in seasonal_source
    assert 'os.environ.get("APP_ENV") != "test"' in seasonal_source
    assert 'os.environ.get("GARDENOPS_COMPLETE_JOURNEYS_E2E_CHILD") != "1"' in seasonal_source
    assert (
        'os.environ.get("DATABASE_URL") != os.environ.get("GARDENOPS_DISPOSABLE_POSTGRES_URL")'
        in seasonal_source
    )
    assert "require_disposable_e2e_environment(environment)" in performance_source
    uvicorn_command = runner_source[runner_source.index('bin/uvicorn"') :]
    assert re.search(rf"\$\{{?{re.escape(variable)}\}}?", uvicorn_command)


def test_phase_nine_checker_prepares_scale_profiles_with_the_complete_journey_seeder() -> None:
    checker_source = CHECKER.read_text(encoding="utf-8")
    helper = _javascript_function_containing(checker_source, '"--apply-scale-profiles"')
    phase_nine_runner = _javascript_function_containing(
        checker_source,
        "assertPhaseNineScaleFixtures(preparePhaseNineFixtures())",
    )

    assert re.search(r"function\s+preparePhaseNineFixtures\s*\(", helper)
    assert "seed_complete_journeys_e2e.py" in helper
    assert "execFileSync" in helper
    assert "phaseSelected(9)" in phase_nine_runner
    assert "preparePhaseNineFixtures(" in phase_nine_runner


def test_phase_nine_checker_runs_authenticated_dual_device_real_backend_probes() -> None:
    checker_source = CHECKER.read_text(encoding="utf-8")
    probe = _javascript_function_containing(checker_source, "check_page_performance.cjs")
    focus_probe_start = checker_source.index("function runPhaseNinePerformanceProbes()")
    focus_probe_end = checker_source.index(
        "\nfunction assertPhaseNineScaleFixtures", focus_probe_start
    )
    focus_probe = checker_source[focus_probe_start:focus_probe_end]
    auth_boundary = _javascript_function_containing(
        checker_source,
        "Phase 9 performance bootstrap created unexpected user sessions",
    )
    result_path = _javascript_function_containing(
        checker_source,
        "Phase 9 performance evidence must remain directly inside the artifact directory",
    )

    assert '"--scenario"' in probe
    assert '"app-auth-large-tabs"' in probe
    assert '"app-auth-focus-matrix"' in focus_probe
    assert '"--no-api-stubs"' in probe
    assert re.search(
        r"PHASE_NINE_DEVICE_PROFILES\s*=\s*\[\s*[\"']desktop[\"']\s*,"
        r"\s*[\"']pixel-7[\"']\s*\]",
        checker_source,
    )
    assert '"--device-profile"' in probe
    assert '"--output"' in probe
    assert "phaseNineFocusMatrixResultPath" in focus_probe
    assert "readPhaseNineFocusMatrixResult" in focus_probe
    assert "path.resolve(ARTIFACT_DIR" in result_path
    assert "path.dirname(target) === path.resolve(ARTIFACT_DIR)" in result_path

    for name in (
        "GARDENOPS_PAGE_PERF_USERNAME",
        "GARDENOPS_PAGE_PERF_PASSWORD",
        "GARDENOPS_PAGE_PERF_GARDEN_NAME",
    ):
        assert name in probe
        assert f"process.env.{name}" not in checker_source
    assert re.search(r"\benv\s*:\s*\{", probe)
    assert re.search(
        r"GARDENOPS_PAGE_PERF_GARDEN_NAME\s*:\s*[^,\n]*(?:large|scale)[^,\n]*name",
        probe,
        re.IGNORECASE,
    )
    assert "PHASE_NINE_AUTH_BOOTSTRAP_COUNT = PHASE_NINE_DEVICE_PROFILES.length * 2 + 1" in (
        checker_source
    )
    assert "PHASE_NINE_AUTH_BOOTSTRAP_COUNT" in auth_boundary
    for forbidden in ("/tmp", "os.tmpdir", "mkdtemp", '"--serve"'):
        assert forbidden not in probe


def test_phase_nine_focus_matrix_proof_is_private_and_manifested_as_metrics_only() -> None:
    checker_source = CHECKER.read_text(encoding="utf-8")
    validator = _javascript_function_containing(
        checker_source, "Phase 9 focus-matrix proof has an invalid user-facing interaction boundary"
    )
    sanitizer = _javascript_function_containing(checker_source, "const focusMatrixProfiles")

    for focus_id in ("M3", "D1", "D2", "D4", "D5", "P1", "P2", "P4", "R2", "CROSS-01"):
        assert f'"{focus_id}"' in checker_source
    for field in (
        "activeGarden",
        "expectedVisibleSeededContent",
        "scopedRequests",
        "browserPostFrameMs",
        "browserReadyMs",
    ):
        assert field in validator
    assert "focus_metrics_p75_ms" in sanitizer
    for unsafe_field in (
        "activeGarden",
        "expectedVisibleSeededContent",
        "scopedRequests",
        "observed",
    ):
        assert unsafe_field not in sanitizer


def test_phase_nine_query_evidence_is_private_and_manifested_only_as_safe_aggregates() -> None:
    checker_source = CHECKER.read_text(encoding="utf-8")
    path_helper = _javascript_function_containing(checker_source, "phase-nine-query-evidence.jsonl")
    probe = _javascript_function_containing(
        checker_source, "GARDENOPS_PERFORMANCE_QUERY_EVIDENCE_PATH"
    )
    validator = _javascript_function_containing(checker_source, "Phase 9 query evidence is missing")
    sanitizer = _javascript_function_containing(checker_source, "query_evidence: {")

    assert "GARDENOPS_PERFORMANCE_QUERY_EVIDENCE_PATH" in probe
    assert "path.dirname(target) === path.resolve(ARTIFACT_DIR)" in path_helper
    assert "statement_fingerprints" in validator
    assert "probe_label" in validator
    assert "isPhaseNineReadOnlyQueryRequest" in validator
    assert "phase-nine-small-desktop" in validator
    assert "query count changed between equivalent" in validator
    assert "statement_fingerprints" not in sanitizer
    assert "scale_comparison" in sanitizer
    assert "total_query_count" in sanitizer


def test_phase_nine_query_evidence_allows_only_registered_read_requests() -> None:
    script = r"""
const {
  isPhaseNineReadOnlyQueryRequest,
} = require('./scripts/check_complete_journeys_e2e.cjs');
for (const [method, path] of [
  ['GET', '/api/tasks'],
  ['POST', '/api/media/summaries'],
]) {
  if (!isPhaseNineReadOnlyQueryRequest(method, path)) process.exit(3);
}
for (const [method, path] of [
  ['POST', '/api/media/upload'],
  ['POST', '/api/tasks/batch-action'],
  ['PATCH', '/api/attention/preferences'],
]) {
  if (isPhaseNineReadOnlyQueryRequest(method, path)) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )

    assert result.returncode == 0, result.stderr


def test_phase_nine_database_snapshot_buffer_supports_scale_profile_projections() -> None:
    checker_source = CHECKER.read_text(encoding="utf-8")
    snapshot = _javascript_function_containing(checker_source, '"--snapshot"')

    assert "function databaseSnapshot" in snapshot
    assert "maxBuffer: 64 * 1024 * 1024" in snapshot


def test_phase_six_audit_contract_rejects_scope_tampering() -> None:
    script = r"""
const {
  assertPhaseSixAuditEvents,
  phaseSixOracle,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const oracle = phaseSixOracle();
const fixture = {
  gardens: { alpha: { id: 11 }, beta: { id: 22 } },
  roles: { admin: 'phase-six-admin' },
};
const prior = { id: 900 };
let id = 901;
const records = oracle.phase_six.audit_contract.events.flatMap((event) => {
  const actor = event.actor === 'admin' ? {
    actor_auth_type: 'session', actor_role: 'admin', actor_username: fixture.roles.admin,
  } : {
    actor_auth_type: 'none', actor_role: 'anonymous', actor_username: 'anonymous',
  };
  const garden_id = event.garden === null ? null : fixture.gardens[event.garden].id;
  return Array.from({ length: event.count }, () => ({
    ...actor, garden_id, id: id++, method: event.method,
    path: event.path, status_code: event.status_code,
  }));
});
const evidence = assertPhaseSixAuditEvents(
  { records: [prior] },
  { records: [prior, ...records] },
  fixture,
  oracle,
);
if (!evidence.audit_events_exact || evidence.audit_event_count !== records.length) process.exit(3);
const cumulativeRecords = records.filter((record) => (
  record.path !== '/api/auth/passkeys/prompt/dismiss'
));
const cumulativeEvidence = assertPhaseSixAuditEvents(
  { records: [prior] },
  { records: [prior, ...cumulativeRecords] },
  fixture,
  oracle,
  true,
);
if (!cumulativeEvidence.audit_events_exact
    || cumulativeEvidence.audit_event_count !== cumulativeRecords.length) process.exit(6);
const tampered = structuredClone(records);
tampered.at(-1).garden_id = 999;
try {
  assertPhaseSixAuditEvents(
    { records: [prior] },
    { records: [prior, ...tampered] },
    fixture,
    oracle,
  );
  process.exit(4);
} catch (error) {
  if (!String(error.message).includes('audit delta')) process.exit(5);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_seven_audit_contract_preserves_fresh_and_cumulative_dismissals() -> None:
    script = r"""
const {
  assertPhaseSevenAuditEvents,
  phaseSevenOracle,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const oracle = phaseSevenOracle();
const fixture = {
  gardens: { alpha: { id: 11 } },
  roles: { admin: 'admin', editor: 'editor', viewer: 'viewer' },
};
const actors = {
  admin: ['session', 'admin', 'admin'],
  editor: ['session', 'editor', 'editor'],
  viewer: ['session', 'viewer', 'viewer'],
  anonymous: ['none', 'anonymous', 'anonymous'],
};
let id = 1;
const records = oracle.phase_seven.audit_contract.events.flatMap((event) => (
  Array.from({ length: event.count }, () => ({
    id: id++,
    actor_auth_type: actors[event.actor][0],
    actor_role: actors[event.actor][1],
    actor_username: actors[event.actor][2],
    garden_id: event.garden === null ? null : fixture.gardens.alpha.id,
    method: event.method,
    path: event.path,
    status_code: event.status_code,
  }))
));
const fresh = assertPhaseSevenAuditEvents({ records: [] }, { records }, fixture, oracle);
if (fresh.audit_event_count !== records.length) process.exit(2);
const cumulativeRecords = records.filter((record) => (
  record.path !== '/api/auth/passkeys/prompt/dismiss'
));
const cumulative = assertPhaseSevenAuditEvents(
  { records: [] }, { records: cumulativeRecords }, fixture, oracle, true,
);
if (cumulative.audit_event_count !== cumulativeRecords.length) process.exit(3);
try {
  assertPhaseSevenAuditEvents({ records: [] }, { records: cumulativeRecords }, fixture, oracle);
  process.exit(4);
} catch (error) {
  if (!String(error.message).includes('audit delta')) process.exit(5);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_six_accounts_for_deterministic_map_bootstrap_side_effects() -> None:
    checker_source = CHECKER.read_text(encoding="utf-8")
    oracle = json.loads(PHASE_SIX_ORACLE.read_text(encoding="utf-8"))

    assert "phase_six_map_bootstrap_read_side_effect_oracle" in checker_source
    contract = oracle["phase_six"]["read_side_effects"]
    for table in ("provider_daily_usage", "shademap_cache"):
        assert contract["exact_counts"][table] == {"added": 0, "removed": 0}
        assert contract["exact_identity_counts"][table] == {
            "added": 0,
            "removed": 0,
            "updated": 0,
        }

    script = r"""
const {
  assertWholeTableMutationAccounting,
  phaseSixOracle,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const row = (prefix, count) => ({
  count,
  digest: prefix.repeat(32),
  identity_columns: ['id'],
  row_digests: Array.from(
    { length: count }, (_, index) => String(index + 1).padStart(32, prefix),
  ),
  row_projections: Array.from({ length: count }, (_, index) => ({
    identity_digest: String(index + 1).padStart(64, prefix),
    row_digest: String(index + 1).padStart(64, prefix),
  })),
});
const contract = phaseSixOracle().phase_six.read_side_effects;
const tables = ['provider_daily_usage', 'shademap_cache'];
const accounting = Object.fromEntries(tables.map((table) => [table, {
  allow_row_delta: true,
  evidence: 'phase_six_map_bootstrap_read_side_effect_oracle',
  expected_added: contract.exact_counts[table].added,
  expected_removed: contract.exact_counts[table].removed,
  expected_identity_added: contract.exact_identity_counts[table].added,
  expected_identity_removed: contract.exact_identity_counts[table].removed,
  expected_identity_updated: contract.exact_identity_counts[table].updated,
}]));
const initial = {
  provider_daily_usage: row('a', 0),
  shademap_cache: row('b', 0),
};
const final = {
  provider_daily_usage: row('a', 0),
  shademap_cache: row('b', 0),
};
assertWholeTableMutationAccounting(initial, final, new Set(tables), accounting);
try {
  assertWholeTableMutationAccounting(initial, {
    provider_daily_usage: row('a', 3),
    shademap_cache: row('b', 0),
  }, new Set(tables), accounting);
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('expected_added')) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_five_totp_generator_matches_rfc_vector() -> None:
    script = r"""
const { currentTotp } = require('./scripts/e2e/journeys/identityAndRoles.cjs');
const secret = 'GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ';
if (currentTotp(secret, 59000) !== '287082') process.exit(2);
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_phase_five_exact_auth_projection_rejects_unrelated_substitutions_and_sessions() -> None:
    script = r"""
const {
  assertPhaseFiveExactAuthState,
  phaseFiveOracle,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const identity = (character) => character.repeat(64);
const user = (id, category, state = 'initial') => ({
  category, identity_digest: identity(id), state,
});
const session = (id, owner) => ({
  category: owner.category,
  identity_digest: identity(id),
  state: 'active',
  user_identity_digest: owner.identity_digest,
});
const state = (users, sessions) => ({
  auth_sessions_projection: sessions,
  auth_users_projection: users,
  challenge_projection: [],
  session_counts_by_user: users.map((row) => ({
    category: row.category,
    count: sessions.filter((entry) => entry.user_identity_digest === row.identity_digest).length,
    user_identity_digest: row.identity_digest,
  })).sort((left, right) => left.user_identity_digest.localeCompare(right.user_identity_digest)),
});
const admin = user('a', 'fixture_admin');
const editor = user('b', 'fixture_editor');
const viewer = user('c', 'fixture_viewer');
const unrelated = user('d', 'untracked_user');
const initial = state([admin, editor, viewer, unrelated], []);
const finalAdmin = { ...admin, state: 'logged-in' };
const invitedEditor = user('e', 'phase_five_editor_invitee', 'created');
const invitedViewer = user('f', 'phase_five_viewer_invitee', 'created');
const adminSession = session('1', finalAdmin);
const final = state(
  [finalAdmin, editor, viewer, unrelated, invitedEditor, invitedViewer],
  [adminSession],
);
const profiles = [{
  profile: 'desktop', role: 'admin', requests: [{
    method: 'POST', path: '/api/auth/login', statusCode: 200,
  }],
}];
assertPhaseFiveExactAuthState(initial, final, profiles, phaseFiveOracle());

const withUnrelatedSession = structuredClone(final);
withUnrelatedSession.auth_sessions_projection.push(session('2', unrelated));
withUnrelatedSession.session_counts_by_user.find(
  (row) => row.user_identity_digest === unrelated.identity_digest,
).count += 1;
try {
  assertPhaseFiveExactAuthState(initial, withUnrelatedSession, profiles, phaseFiveOracle());
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('outside the six-profile')) process.exit(4);
}

const substitutedUser = structuredClone(final);
substitutedUser.auth_users_projection = substitutedUser.auth_users_projection.filter(
  (row) => row.identity_digest !== invitedViewer.identity_digest,
);
substitutedUser.auth_users_projection.push(user('9', 'untracked_user', 'created'));
substitutedUser.session_counts_by_user = substitutedUser.auth_users_projection.map((row) => ({
  category: row.category,
  count: substitutedUser.auth_sessions_projection.filter(
    (entry) => entry.user_identity_digest === row.identity_digest,
  ).length,
  user_identity_digest: row.identity_digest,
})).sort((left, right) => left.user_identity_digest.localeCompare(right.user_identity_digest));
try {
  assertPhaseFiveExactAuthState(initial, substitutedUser, profiles, phaseFiveOracle());
  process.exit(5);
} catch (error) {
  if (!String(error.message).includes('additions diverged')) process.exit(6);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_five_challenge_projection_rejects_substitutions_and_extras() -> None:
    script = r"""
const {
  assertPhaseFiveChallengeProjection,
  phaseFiveOracle,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const row = (id, values) => ({
  consumed_state: 'consumed_valid',
  expires_at_ms: 2000,
  flow: 'registration',
  identity_digest: id.repeat(64),
  invitation_binding_present: false,
  invitation_scope: null,
  lifetime_valid: true,
  owner_category: 'fixture_admin',
  session_binding_present: true,
  ...values,
});
const profiles = [{ requests: [
  { method: 'POST', path: '/api/auth/passkeys/register/options', statusCode: 200 },
  { method: 'POST', path: '/api/auth/passkeys/login/options', statusCode: 200 },
  { method: 'POST', path: '/api/auth/invitations/passkey/register/options', statusCode: 200 },
] }];
const initial = { challenge_projection: [], snapshot_at_ms: 1000 };
const final = { challenge_projection: [
  row('a', {}),
  row('b', {
    flow: 'authentication', invitation_binding_present: false,
    owner_category: 'fixture_admin', session_binding_present: false,
  }),
  row('c', {
    invitation_binding_present: true, invitation_scope: 'personal_garden',
    owner_category: 'phase_five_editor_invitee', session_binding_present: false,
  }),
], snapshot_at_ms: 1500 };
assertPhaseFiveChallengeProjection(initial, final, profiles, phaseFiveOracle());
for (const mutate of [
  (value) => { value.challenge_projection[0].lifetime_valid = false; },
  (value) => { value.challenge_projection[1].owner_category = 'untracked_user'; },
  (value) => { value.challenge_projection[2].session_binding_present = true; },
  (value) => { value.challenge_projection.push(row('d', {})); },
]) {
  const changed = structuredClone(final);
  mutate(changed);
  try {
    assertPhaseFiveChallengeProjection(initial, changed, profiles, phaseFiveOracle());
    process.exit(3);
  } catch { /* expected */ }
}
const expired = row('d', {
  consumed_state: 'unused', expires_at_ms: 1400, flow: 'authentication_denied',
  owner_category: 'unbound', session_binding_present: false,
});
assertPhaseFiveChallengeProjection(
  { challenge_projection: [expired], snapshot_at_ms: 1300 },
  { challenge_projection: [], snapshot_at_ms: 1500 },
  [],
  phaseFiveOracle(),
);
try {
  assertPhaseFiveChallengeProjection(
    { challenge_projection: [{ ...expired, expires_at_ms: 1600 }], snapshot_at_ms: 1300 },
    { challenge_projection: [], snapshot_at_ms: 1500 },
    [],
    phaseFiveOracle(),
  );
  process.exit(4);
} catch (error) {
  if (!String(error.message).includes('before its expiry')) process.exit(5);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_five_audit_correlation_rejects_substitutions_extras_and_mismatches() -> None:
    script = r"""
const { assertPhaseFiveAuditEvents, phaseFiveOracle } = require(
  './scripts/check_complete_journeys_e2e.cjs'
);
const requestId = (suffix) => `123e4567-e89b-42d3-a456-4266141740${suffix}`;
const request = {
  actorAuthType: 'session', actorRole: 'admin', actorUsername: 'admin', gardenId: '7',
  method: 'PATCH', path: '/api/auth/users/42', requestId: requestId('01'), statusCode: 200,
};
const incident = {
  actorAuthType: 'session', actorRole: 'admin', actorUsername: 'admin', gardenId: '7',
  method: 'POST', path: '/api/journal', requestId: requestId('02'), statusCode: 503,
};
const event = (id, value) => ({
  actor_auth_type: value.actorAuthType,
  actor_role: value.actorRole,
  actor_username: value.actorUsername,
  garden_id: Number(value.gardenId),
  id,
  method: value.method,
  occurred_at_ms: 1000 + id,
  path: value.path,
  request_id: value.requestId,
  status_code: value.statusCode,
});
const before = { records: [] };
const profiles = [{ requests: [request, incident] }];
const final = { records: [event(1, request), event(2, incident)] };
assertPhaseFiveAuditEvents(before, final, profiles, phaseFiveOracle());
for (const field of [
  'request_id', 'method', 'path', 'status_code', 'actor_username',
  'actor_auth_type', 'actor_role', 'garden_id',
]) {
  const changed = structuredClone(final);
  changed.records[0][field] = field === 'status_code' || field === 'garden_id'
    ? 201 : `mismatch-${field}`;
  try {
    assertPhaseFiveAuditEvents(before, changed, profiles, phaseFiveOracle());
    process.exit(3);
  } catch { /* expected */ }
}
const extra = structuredClone(final);
extra.records.push({ ...event(3, request), request_id: requestId('03') });
try {
  assertPhaseFiveAuditEvents(before, extra, profiles, phaseFiveOracle());
  process.exit(4);
} catch (error) {
  if (!String(error.message).includes('Unexpected Phase 5')) process.exit(5);
}
try {
  assertPhaseFiveAuditEvents(
    before, { records: [event(2, incident)] }, profiles, phaseFiveOracle(),
  );
  process.exit(6);
} catch (error) {
  if (!String(error.message).includes('lacked exact audit events')) process.exit(7);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_d4_provider_boundary_is_proven_by_local_smtp() -> None:
    coverage = yaml.safe_load(
        (ROOT / "tests" / "journey_coverage.yaml").read_text(encoding="utf-8")
    )
    d4 = next(journey for journey in coverage["journeys"] if journey["id"] == "D4")

    assert d4["provider"] == "proven"
    assert (
        "local loopback SMTP integration test verifies the production smtplib sender"
        in d4["notes"]["provider"]
    )
    assert "tests/test_notifications.py" in d4["evidence"]["provider"]


def test_phase_two_adversarial_attention_evidence_contract_is_declared() -> None:
    journey_source = (ROOT / "scripts" / "e2e" / "journeys" / "dailyAttentionWork.cjs").read_text(
        encoding="utf-8"
    )
    checker_source = CHECKER.read_text(encoding="utf-8")
    seed_source = (ROOT / "scripts" / "seed_complete_journeys_e2e.py").read_text(encoding="utf-8")

    for marker in (
        "exerciseCalendarSubscriptionFeed",
        "page.waitForResponse",
        "feed_path",
        "page-origin feed fetch",
        "page.waitForRequest",
        "exportRequest.url()",
        'searchParams.get("garden_id")',
        "assertCalendarExportIcs",
        "unescapeIcsText",
        "Calendar export leaked credential material",
        "exercisePostMutationReload",
        'page.reload({ waitUntil: "domcontentloaded" })',
        "exerciseMobileCalendarAndNotifications",
        "mobile notification trigger focus return",
        "exerciseNotificationSettingsRace",
        "**/api/notifications/preferences",
        "assertDeduplicatedWeatherCheck",
        "runConcurrentWeatherChecks",
        "Concurrent visible weather checks created or failed to deduplicate a logical alert",
        "exerciseEditorWeatherDeduplication",
        "Offline task actions reached the server before connectivity returned",
        "exerciseImmediateSnoozeCorrection",
        "calendar week view for immediate snooze correction",
        "Calendar correction task remained in the visible week after its +1 week snooze",
        "2s Change date correction action after immediate snooze",
        "immediate one-week snooze mutation",
        "Quick Actions date-dialog parent restoration after submit",
        "Quick Actions completion-dialog parent restoration after submit",
        'action: "complete"',
        'action: "skip"',
        'action: "snooze"',
        'action: "reschedule"',
        "Muted legacy issue-created notification returned after reload",
        "issueCreatedRuleControls",
        "New issues: Email",
        "exercisePersonalNotificationPreferencePersistence",
        "contract.saved_severity",
        "completed desktop bloom journal card after reload",
        "mobile grouped fertilize journal after reload",
        "Mobile Quick Actions did not expose dialog semantics",
        "Mobile Quick Actions did not inert the main background surface",
        "mobile Quick Actions FAB focus restoration",
    ):
        assert marker in journey_source
    assert "navigator.clipboard.readText" not in journey_source
    assert "systemRuleControls" not in journey_source

    for marker in (
        "writePrivateFailure",
        "complete-journeys-browser-error.log",
        "expectedPhaseTwoCanonicalAttentionRules",
        'preset: "custom"',
        "issue_follow_up_due",
        "issue_follow_up_overdue",
        "offlineTaskKeys",
        "snooze_correction",
        "calendar_feed_token_revocation",
        "calendar_export_selected_garden_scope",
        "ics_export_integrity_scope_redaction",
        "weather_idempotency_cross_surface_refresh",
        "weather_concurrent_identity_deduplication",
        "mobile_quick_actions_accessibility",
        "mobile_calendar_month_week_list_navigation",
        "editor_weather_deduplicated_surfaces",
        "post_mutation_reload_journal_records",
        "expectedPhaseTwoNotificationRules",
        'notification_type: "issue_created"',
        "saved issue-created eligibility rule",
        "Phase 2 canonical quiet hours retained legacy top-level keys",
        "Phase 2 deterministic weather preparation was unexpected",
    ):
        assert marker in checker_source

    for marker in (
        "PHASE_TWO_CALENDAR_DESCRIPTION",
        "PHASE_TWO_OFFLINE_SNOOZE_DATE",
        "PHASE_TWO_OFFLINE_RESCHEDULE_DATE",
        "PHASE_TWO_SNOOZE_CORRECTION_DUE_DATE",
        "_reset_phase_two_weather_cache",
        'sys.argv[1:] == ["--prepare-phase-two"]',
        '"seeded_description": PHASE_TWO_CALENDAR_DESCRIPTION',
        "expected_issue_attention_rule",
        '"offline": {',
    ):
        assert marker in seed_source
    assert '"token":' not in seed_source
    assert '"feed_url":' not in seed_source


def test_phase_one_passkey_challenges_have_a_separate_exact_boundary() -> None:
    checker_source = CHECKER.read_text(encoding="utf-8")

    assert "const phaseOneBoundaryDeltaTables" in checker_source
    assert '"auth_passkey_challenges"' in checker_source
    assert "phaseOneBoundaryDeltaTables.has(table)" in checker_source
    assert "phaseFiveChallengeStarts(profiles)" in checker_source
    assert "cleaned_before_boundary_count" in checker_source
    assert "retained_rows_exact: true" in checker_source
    assert "passkey_challenge_projection: phaseOneChallengeEvidence" in checker_source
    assert "phase_two_cumulative_browser_challenge_projection" in checker_source
    assert "passkey_challenge_projection: phaseTwoChallengeEvidence" in checker_source

    script = r"""
const { assertPhaseOneChallengeProjection } = require('./scripts/check_complete_journeys_e2e.cjs');
const row = (identity, expiresAt) => ({
  consumed_state: 'unused',
  expires_at_ms: expiresAt,
  flow: 'authentication_denied',
  identity_digest: identity.repeat(64),
  invitation_binding_present: false,
  invitation_scope: null,
  lifetime_valid: true,
  owner_category: 'unbound',
  session_binding_present: false,
});
const state = (rows, snapshot = 100) => ({ challenge_projection: rows, snapshot_at_ms: snapshot });
const profiles = [{ requests: [{
  method: 'POST', path: '/api/auth/passkeys/login/options', statusCode: 200,
}] }];
const evidence = assertPhaseOneChallengeProjection(state([]), state([row('a', 200)]), profiles);
if (evidence.retained_count !== 1 || evidence.cleaned_before_boundary_count !== 0) {
  process.exit(2);
}
const cumulativeEvidence = assertPhaseOneChallengeProjection(
  state([]),
  state([row('a', 200)]),
  [...profiles, ...profiles],
  'Phase 2 cumulative',
);
if (cumulativeEvidence.retained_count !== 1
    || cumulativeEvidence.cleaned_before_boundary_count !== 1) {
  process.exit(7);
}
const expired = { ...row('b', 90), domain_identity_digest: 'f'.repeat(64) };
const phaseEightEvidence = assertPhaseOneChallengeProjection(
  state([expired]), state([row('a', 200)], 120), profiles,
  'Phase 8', { allowExpiredRemovals: true },
);
if (phaseEightEvidence.retained_count !== 1
    || phaseEightEvidence.expired_removed_identity_digests[0] !== 'f'.repeat(64)) {
  process.exit(8);
}
try {
  assertPhaseOneChallengeProjection(
    state([{ ...expired, expires_at_ms: 130 }]), state([row('a', 200)], 120), profiles,
    'Phase 8', { allowExpiredRemovals: true },
  );
  process.exit(9);
} catch (error) {
  if (!String(error.message).includes('diverged from browser challenge starts')) process.exit(10);
}
try {
  assertPhaseOneChallengeProjection(
    state([]), state([row('a', 200), row('c', 200)]), profiles,
  );
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('diverged from browser challenge starts')) process.exit(4);
}
try {
  assertPhaseOneChallengeProjection(
    state([]), state([{ ...row('a', 200), owner_category: 'tracked_user' }]), profiles,
  );
  process.exit(5);
} catch (error) {
  if (!String(error.message).includes('retained an invalid')) process.exit(6);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_eight_allows_only_profile_bound_passkey_challenge_starts() -> None:
    checker_source = CHECKER.read_text(encoding="utf-8")

    assert (
        "function assertPhaseEightDatabaseState("
        "initial, final, profiles, fixture, phaseTwoRan = false)" in checker_source
    )
    assert "function assertPhaseEightAuthState(initial, final, profiles)" in checker_source
    assert "function assertPhaseEightAuditState(initial, final, profiles)" in checker_source
    assert "function assertPhaseEightTaskCompletion(initial, final, fixture)" in checker_source
    assert "for (const table of allowedTables)" in checker_source
    assert '"auth_passkey_challenges"' in checker_source
    assert '"garden_journal_entries"' in checker_source
    assert '"provider_daily_usage"' in checker_source
    assert '"shademap_cache"' in checker_source
    assert "audit_events_bound_to_requests: true" in checker_source
    assert "grouped_task_completion_exact: true" in checker_source


def test_phase_eight_clears_only_its_three_task_notifications() -> None:
    script = r"""
const { assertPhaseEightNotificationClear } = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = {
  gardens: { alpha: { id: 1 } },
  roles: { admin: 'admin', editor: 'editor', viewer: 'viewer' },
  phase_eight: { completion_validation_task: { public_id: 'tsk_p8' } },
};
const before = ['admin', 'editor', 'viewer'].map((recipient, index) => ({
  public_id: `note_${index}`,
  recipient_username: recipient,
  garden_id: 1,
  notification_type: 'task_due',
  target_type: 'task',
  target_id: 'tsk_p8',
  dismissed: 0,
  cleared_at_ms: null,
  clear_reason: null,
  stable_digest: String(index + 1).repeat(64),
}));
const after = before.map((row) => ({
  ...row, cleared_at_ms: 100, clear_reason: 'completed',
}));
const wrap = (rows) => ({ phase_eight_state: { task_notifications: rows } });
const evidence = assertPhaseEightNotificationClear(wrap(before), wrap(after), fixture, true);
if (evidence.cleared_count !== 3 || evidence.updated_identity_digests.length !== 3) {
  process.exit(2);
}
const fresh = assertPhaseEightNotificationClear(wrap([]), wrap([]), fixture, false);
if (fresh.cleared_count !== 0) process.exit(3);
for (const tampered of [
  [{ ...after[0], stable_digest: 'f'.repeat(64) }, ...after.slice(1)],
  [{ ...after[0], clear_reason: 'dismissed' }, ...after.slice(1)],
]) {
  try {
    assertPhaseEightNotificationClear(wrap(before), wrap(tampered), fixture, true);
    process.exit(4);
  } catch (error) {
    if (!String(error.message).includes('beyond the expected completion clear')) process.exit(5);
  }
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_accounts_for_deterministic_read_side_effects() -> None:
    """Retired shade requests must no longer create cache or quota rows."""
    oracle = json.loads(ORACLE.read_text())["phase_two"]["whole_table_mutation_accounting"]
    for scope in oracle["exact_counts"].values():
        for table in ("provider_daily_usage", "shademap_cache"):
            assert scope[table] == {"added": 0, "removed": 0}
    script = r"""
const { assertPhaseOneExactSideEffects } = require('./scripts/check_complete_journeys_e2e.cjs');
const row = (count) => ({
  count, digest: String(count).repeat(32), identity_columns: ['id'],
  row_digests: Array.from({length:count}, (_,i)=>String(i).padStart(32,'a')),
  row_projections: Array.from({length:count}, (_,i)=>({
    identity_digest:String(i).padStart(64,'a'),row_digest:String(i).padStart(64,'b'),
  })),
});
const initial={garden_map_object_units:row(1),provider_daily_usage:row(0),shademap_cache:row(0)};
const final={...initial,garden_map_object_units:row(0)};
assertPhaseOneExactSideEffects(initial,final,{}, {}, {});
for (const table of ['provider_daily_usage','shademap_cache']) {
  let rejected=false;
  try { assertPhaseOneExactSideEffects(initial,{...final,[table]:row(1)}, {}, {}, {}); }
  catch (error) { rejected=String(error.message).includes('expected_added'); }
  if (!rejected) throw new Error('Unexpected retired read side effect accepted: '+table);
}
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_phase_two_subscription_probe_is_wired_to_classified_diagnostics() -> None:
    journey_path = ROOT / "scripts" / "e2e" / "journeys" / "dailyAttentionWork.cjs"
    journey_source = journey_path.read_text(encoding="utf-8")
    helper_start = journey_source.index("async function exerciseCalendarSubscriptionFeed(")
    helper_end = journey_source.index("async function exerciseCalendarLifecycle", helper_start)
    helper_source = journey_source[helper_start:helper_end]
    lifecycle_source = journey_source[
        helper_end : journey_source.index("async function openNotifications", helper_end)
    ]

    assert (
        "async function exerciseCalendarSubscriptionFeed(page, diagnostics, onCreated = null)"
        in helper_source
    )
    assert "page-origin feed fetch" in helper_source
    assert "const revokedStatus = await page.evaluate" in helper_source
    assert 'labelDialog.locator(".prompt-dialog-input").fill(label)' in helper_source
    assert 'labelDialog.locator(".confirm-yes").click()' in helper_source
    assert 'page.once("dialog"' not in helper_source
    assert (
        "exerciseCalendarSubscriptionFeed(page, diagnostics, onSubscriptionCreated);"
        in lifecycle_source
    )
    assert "navigator.clipboard.readText" not in helper_source

    browser_source = (ROOT / "scripts/e2e/completeJourneyBrowser.cjs").read_text(encoding="utf-8")
    assert '"calendar-feed-revoked"' in browser_source
    assert "classifiedConsoleDiagnostics" in browser_source
    assert "expectedHttpDiagnosticContext" in browser_source

    result = subprocess.run(
        ["node", "--check", str(journey_path)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_profile_runner_receives_merged_profile_options() -> None:
    script = r"""
const { runDailyAttentionWork } = require('./scripts/e2e/journeys/dailyAttentionWork.cjs');
const observed = [];
runDailyAttentionWork({
  fixture: { roles: { editor: 'editor', viewer: 'viewer' } },
  password: 'admin-password',
  username: 'admin',
}, async (options) => {
  if (!options || !options.profile || !options.role || !options.username || !options.password) {
    throw new Error('profile options were not merged');
  }
  observed.push(`${options.role}:${options.profile}`);
  return { error: null, result: { profile: options.profile, role: options.role } };
}).then(() => {
  const expected = [
    'admin:desktop', 'admin:mobile',
    'editor:desktop', 'editor:mobile',
    'viewer:desktop', 'viewer:mobile',
  ];
  if (JSON.stringify(observed) !== JSON.stringify(expected)) process.exitCode = 2;
}).catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
"""
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_phase_selection_distinguishes_focused_and_cumulative_runs() -> None:
    script = r"""
const { phaseSelected } = require('./scripts/check_complete_journeys_e2e.cjs');
if (phaseSelected(0) || phaseSelected(1) || !phaseSelected(2) || phaseSelected(3)) {
  process.exitCode = 1;
}
"""
    env = {
        **os.environ,
        "GARDENOPS_COMPLETE_JOURNEYS_E2E_PHASE": "2",
        "GARDENOPS_COMPLETE_JOURNEYS_E2E_THROUGH_PHASE": "2",
    }
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_focused_phase_session_expectation_preserves_zero_count_users() -> None:
    script = r"""
const { expectedSessionUserCounts } = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = { roles: {
  admin: 'admin', editor: 'editor', onboarding: 'onboarding',
  onboarding_mobile: 'onboarding-mobile', viewer: 'viewer',
} };
const profiles = [
  { role: 'admin' }, { role: 'admin' },
  { role: 'editor' }, { role: 'editor' },
  { role: 'viewer' }, { role: 'viewer' },
];
const observed = expectedSessionUserCounts(fixture, profiles, false);
const expected = {
  admin: 2, editor: 2, onboarding: 0, 'onboarding-mobile': 0, viewer: 2,
};
if (JSON.stringify(observed) !== JSON.stringify(expected)) process.exitCode = 1;
"""
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_seeder_refuses_direct_execution() -> None:
    env = os.environ.copy()
    for name in (
        "GARDENOPS_COMPLETE_JOURNEYS_E2E_CHILD",
        "GARDENOPS_DISPOSABLE_POSTGRES_URL",
        "GARDENOPS_DISPOSABLE_POSTGRES_MARKER",
        "GARDENOPS_DISPOSABLE_POSTGRES_SYSTEM_IDENTIFIER",
    ):
        env.pop(name, None)
    result = subprocess.run(
        [str(ROOT / ".venv" / "bin" / "python"), str(SEEDER)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode != 0
    assert "complete journey" in (result.stderr + result.stdout).lower()


def test_browser_harness_has_no_response_mocking() -> None:
    script = "require('./scripts/check_complete_journeys_e2e.cjs').assertNoResponseMocks()"
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_console_diagnostics_require_specific_request_status_and_context() -> None:
    script = """
const {
  assertDiagnosticsClean,
  expectedHttpDiagnosticContext,
  isExpectedSilentHttpContext,
} = require('./scripts/e2e/completeJourneyBrowser.cjs');
const classify = (authenticated, method, path, status) => expectedHttpDiagnosticContext({
  authenticated, method, path, status,
});
const classifyState = (authState, method, path, status) => expectedHttpDiagnosticContext({
  authState, authenticated: authState === 'authenticated', method, path, status,
});
if (classify(false, 'GET', '/api/auth/me', 401) !== 'preauth-session-probe') process.exit(3);
if (classify(true, 'GET', '/api/auth/me', 401) !== 'unexpected-http-response') process.exit(4);
if (classifyState('signed-out', 'GET', '/api/auth/me', 401) !== 'postauth-signout') {
  process.exit(11);
}
if (classifyState('signed-out', 'POST', '/api/tasks/task-1/action', 401)
    !== 'unexpected-http-response') process.exit(12);
if (!isExpectedSilentHttpContext('postauth-signout')) process.exit(13);
if (isExpectedSilentHttpContext('unexpected-http-response')) process.exit(14);
if (classify(true, 'POST', '/api/tasks/task-1/action', 403) !== 'viewer-task-write-denied') {
  process.exit(5);
}
if (classify(true, 'POST', '/api/tasks/task-1/action', 500) !== 'unexpected-http-response') {
  process.exit(6);
}
if (classify(
  true, 'GET', '/calendar/subscriptions/feed-token.ics', 404,
) !== 'calendar-feed-revoked') process.exit(9);
if (classify(
  true, 'GET', '/api/calendar/subscriptions/feed-token.ics', 404,
) !== 'unexpected-http-response') process.exit(10);
const base = {
  blockedRequests: [], consoleErrors: [], expectedAuth401Responses: 1, httpErrors: [],
  pageErrors: [], requestFailures: [],
};
assertDiagnosticsClean({
  ...base,
  classifiedConsoleDiagnostics: [{
    context: 'preauth-session-probe', method: 'GET', path: '/api/auth/me', status: 401,
  }, {
    context: 'postauth-signout', method: 'GET', path: '/api/auth/sessions', status: 401,
  }],
}, 'valid');
try {
  assertDiagnosticsClean({
    ...base,
    classifiedConsoleDiagnostics: [
      { context: 'preauth-session-probe', method: 'GET', path: '/api/auth/me', status: 401 },
      {
        context: 'unexpected-http-response', method: 'POST',
        path: '/api/tasks/task-1/action', status: 500,
      },
    ],
  }, 'tampered');
  process.exit(7);
} catch (error) {
  if (!String(error.message).includes('unclassified console diagnostic')) process.exit(8);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_manifest_sanitizer_drops_unknown_root_fields_and_normalizes_requests() -> None:
    script = """
const { sanitizeManifestEvidence } = require('./scripts/check_complete_journeys_e2e.cjs');
const result = sanitizeManifestEvidence({
  browser: 'chromium', database: null, ended_at: '2026-07-12T00:00:00Z',
  failure: null, filesystem: null, git: { dirty: false, sha: 'abc' },
  journey_ids: ['M1'], phase: 1, profiles: [{
    assertions: {}, browser_profile: {}, checks: {}, diagnostics: {
      classifiedConsoleDiagnostics: [{
        context: 'viewer-task-write-denied', diagnostic: 'raw secret=hidden',
        id: 'console-1', method: 'POST', path: '/api/tasks/task-1/action', status: 403,
      }],
    }, profile: 'desktop',
    requests: [{ gardenId: '1', method: 'GET', path: '/api/saved-views' }],
    role: 'admin', trace: 'x',
  }], run_id: 'run', started_at: '2026-07-12T00:00:00Z', status: 'running',
  suite: 'complete-journeys-e2e', through_phase: 1, injected: 'must-not-survive',
});
if ('injected' in result) process.exit(3);
if (result.profiles[0].requests[0].path !== '/api/saved-views') process.exit(4);
if (result.started_at !== '2026-07-12T00:00:00Z') process.exit(5);
if (result.ended_at !== '2026-07-12T00:00:00Z') process.exit(6);
const diagnostic = result.profiles[0].diagnostics.classifiedConsoleDiagnostics[0];
if (diagnostic.context !== 'viewer-task-write-denied' || diagnostic.status !== 403) process.exit(7);
if (diagnostic.path !== '/api/tasks/task-1/action') process.exit(8);
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_manifest_sanitizer_preserves_safe_nonboolean_checks_and_final_provenance() -> None:
    script = """
const {
  sanitizeManifestEvidence,
  sourceProvenance,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const result = sanitizeManifestEvidence({
  backend_log: { backend_error_lines: 0, structured_error_entries: 0, unexpected_error_count: 0 },
  browser: 'chromium', database: null, ended_at: '2026-07-12T00:00:00Z',
  failure: null, filesystem: null,
  git: {
    clean: true, dirty: true, final_head: 'lying-head', sha: 'abc123',
    worktree_fingerprint: 'a'.repeat(64),
  },
  journey_ids: ['M1'], phase: 1, profiles: [{
    assertions: {}, browser_profile: {}, diagnostics: {}, profile: 'desktop',
    checks: {
      delayed_surfaces: ['plants', 'weather'],
      import_rejection_render_churn: {
        rejected_import_render_churn: {
          malformed_json: {
            render_churn: { added: 0, attributes: 0, child_lists: 0, removed: 0 },
          },
        },
      },
      phase_counts: { expected: 7, passed: 7 },
      retry_count: 2,
      boolean_check: true,
    },
    requests: [], role: 'admin', trace: 'x',
  }], run_id: 'run', started_at: '2026-07-12T00:00:00Z', status: 'running',
  suite: 'complete-journeys-e2e', through_phase: 1,
});
const checks = result.profiles[0].checks;
const expectedDelayedSurfaces = ['plants', 'weather'];
if (
  JSON.stringify(checks.delayed_surfaces) !== JSON.stringify(expectedDelayedSurfaces)
) process.exit(3);
if (checks.phase_counts.expected !== 7 || checks.phase_counts.passed !== 7) process.exit(4);
if (checks.retry_count !== 2 || checks.boolean_check !== true) process.exit(5);
if (checks.import_rejection_render_churn.rejected_import_render_churn
  .malformed_json.render_churn.child_lists !== 0) process.exit(9);
if (
  result.git.final_head !== 'abc123' || result.git.clean !== false || result.git.dirty !== true
) process.exit(6);
if (result.git.worktree_fingerprint !== 'a'.repeat(64)) process.exit(7);
const provenance = sourceProvenance({
  dirty: false,
  sha: 'final-head',
  worktree_fingerprint: 'b'.repeat(64),
});
if (provenance.clean !== true || provenance.final_head !== 'final-head') process.exit(8);
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_manifest_sanitizer_preserves_valid_utc_timestamps_without_accepting_invalid_values() -> (
    None
):
    script = """
const {
  safeUtcTimestamp,
  sanitizeManifestEvidence,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const started = '2026-07-12T09:08:07.654Z';
const ended = '2026-07-12T09:08:08Z';
const result = sanitizeManifestEvidence({ started_at: started, ended_at: ended });
if (result.started_at !== started || result.ended_at !== ended) process.exit(3);
if (safeUtcTimestamp('2026-02-30T09:08:07Z') !== (
  '[redacted diagnostic; inspect private runner logs]'
)) {
  process.exit(4);
}
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_checker_requires_stable_source_provenance() -> None:
    script = """
const { assertSourceRevisionStable } = require('./scripts/check_complete_journeys_e2e.cjs');
const initial = { sha: 'abc123', dirty: false, worktree_fingerprint: 'a'.repeat(64) };
assertSourceRevisionStable(initial, { ...initial });
try {
  assertSourceRevisionStable(initial, { ...initial, worktree_fingerprint: 'b'.repeat(64) });
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('worktree changed')) process.exit(4);
}
assertSourceRevisionStable({ ...initial, dirty: true }, { ...initial, dirty: true });
try {
  assertSourceRevisionStable({ ...initial, dirty: true }, { ...initial, dirty: false });
  process.exit(5);
} catch (error) {
  if (!String(error.message).includes('Source cleanliness changed')) process.exit(6);
}
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_phase_one_onboarding_contract_rejects_wrong_owner_or_membership() -> None:
    script = """
const {
  assertExactPhaseOneOnboardingOwnership,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const config = {
  address: 'Phase 1 onboarding address', grid_cols: 12, grid_rows: 12,
  latitude: 59.91, longitude: 10.75,
  layout: {
    col: 2, grid_cols: 12, grid_rows: 12, height: 3,
    north_degrees: 0, row: 2, width: 3,
  },
};
const expected = {
  'Desktop garden': { ...config, owner_username: 'desktop-user' },
  'Mobile garden': { ...config, owner_username: 'mobile-user' },
};
const target = (name, username) => ({
  ...config, name, onboarding_complete: true, owner_username: username,
  memberships: [{ role: 'admin', username }],
});
assertExactPhaseOneOnboardingOwnership([
  target('Desktop garden', 'desktop-user'),
  target('Mobile garden', 'mobile-user'),
], expected);
try {
  assertExactPhaseOneOnboardingOwnership([
    { ...target('Desktop garden', 'desktop-user'), owner_username: 'wrong-user' },
    target('Mobile garden', 'mobile-user'),
  ], expected);
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('owner mismatch')) process.exit(4);
}
try {
  assertExactPhaseOneOnboardingOwnership([
    {
      ...target('Desktop garden', 'desktop-user'),
      memberships: [{ role: 'viewer', username: 'desktop-user' }],
    },
    target('Mobile garden', 'mobile-user'),
  ], expected);
  process.exit(5);
} catch (error) {
  if (!String(error.message).includes('membership mismatch')) process.exit(6);
}
try {
  assertExactPhaseOneOnboardingOwnership([
    { ...target('Desktop garden', 'desktop-user'), grid_cols: 13 },
    target('Mobile garden', 'mobile-user'),
  ], expected);
  process.exit(7);
} catch (error) {
  if (!String(error.message).includes('grid_cols mismatch')) process.exit(8);
}
try {
  assertExactPhaseOneOnboardingOwnership([
    {
      ...target('Desktop garden', 'desktop-user'),
      layout: { ...config.layout, north_degrees: 90 },
    },
    target('Mobile garden', 'mobile-user'),
  ], expected);
  process.exit(9);
} catch (error) {
  if (!String(error.message).includes('layout configuration mismatch')) process.exit(10);
}
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_phase_one_profile_and_audit_contracts_require_complete_evidence() -> None:
    script = """
const {
  assertNoCrossGardenLinks,
  assertPhaseOneAuditContract,
  assertPhaseOneProfileEvidence,
  assertPhaseZeroProfileEvidence,
  phaseOneAuditExpectedEvents,
  sanitizeManifestEvidence,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const delayedEvidence = (surfaces, desktop = false) => ({
  alpha_started_surfaces: surfaces,
  beta_held_response_count: surfaces.length,
  beta_held_surfaces: surfaces,
  per_surface: Object.fromEntries(surfaces.map((surface) => [surface, {
    alpha_selection_mode: 'physical', alpha_target_started: true,
    alpha_trigger_mode: 'automatic', beta_content_never_landed: true,
    beta_response_arrived: true, beta_response_completion_count: 1,
    beta_target_held: true, beta_trigger_mode: 'automatic', network_guard_reached: true,
  }])),
  ...(desktop ? {
    admin_settings_draft_isolation: {
      alpha_draft_restored_after_background_load: true,
      baseline_restored_without_persisting: true,
      beta_never_received_alpha_draft: true,
    },
  } : {}),
});
const delayedDesktop = delayedEvidence([
  'admin-settings', 'indoor', 'layout', 'map-objects',
  'notifications', 'plants', 'plot-alerts', 'plots', 'saved-views', 'weather',
], true);
const delayedMobile = delayedEvidence([
  'admin-settings', 'indoor', 'layout', 'map-objects',
  'notifications', 'plants', 'plot-alerts', 'plots', 'saved-views', 'weather',
]);
const delayedPlots = delayedEvidence(['plots']);
const profile = (role, name, checks) => ({
  assertions: { failed: [], skipped: [] },
  browser_profile: {
    has_touch: name === 'mobile',
    is_mobile: name === 'mobile',
    max_touch_points: name === 'mobile' ? 1 : 0,
  },
  checks: { browser_diagnostics: true, ...checks },
  failure: null,
  profile: name,
  role,
});
const profiles = [
  profile('onboarding', 'desktop', { onboarding_validation_recovery_complete: true }),
  profile('onboarding', 'mobile', { onboarding_validation_recovery_complete: true }),
  profile('admin', 'desktop', {
    canonical_container_desktop: true,
    desktop_admin_mutation_workflows: true,
    indoor_reload_persistence: true,
    import_rejection_render_churn: {
      rejected_import_render_churn: {
        cross_garden: {},
        malformed_json: {
          client_error_visible: true,
          import_request_count: 0,
          input_cleared: true,
          render_churn: { added: 0, attributes: 0, child_lists: 0, removed: 0 },
        },
        oversized: {}, structurally_incomplete: {}, unsupported_schema: {},
      },
      successful_map_state_transitions: {
        divergent_import: {
          imported_cell: { col: 2, row: 2 },
          original_cell: { col: 1, row: 1 },
          target_plot_id: 'OPT-JOURNEY-A-PLOT',
        },
        snapshot_restore: {
          mutation_count: 1,
          replace_children_calls: 1,
          restored_render_counts: { children: 3, labels: 1, plots: 2 },
          snapshot_render_counts: { children: 3, labels: 1, plots: 2 },
        },
      },
    },
    delayed_surfaces: delayedDesktop,
    map_first_without_plants: true,
    role_cross_garden_response_isolation: true,
    saved_view_delete_confirmation: true,
  }),
  profile('admin', 'desktop-reflow-200', {
    canonical_container_keyboard_reflow: true,
    map_first_without_plants: true,
  }),
  profile('admin', 'mobile', {
    canonical_container_mobile: true,
    delayed_surfaces: delayedMobile,
    garden_settings_reload_persistence: true,
    indoor_reload_persistence: true,
    map_first_without_plants: true,
    mobile_supported_writes_and_focus_return: true,
    role_cross_garden_response_isolation: true,
    saved_view_delete_confirmation: true,
  }),
  profile('editor', 'desktop', {
    editor_a3_settings_and_m4_layout_write: true,
    editor_m1_m3_supported_writes: true,
    editor_profile_write_affordances_and_admin_denial: true,
    editor_settings_layout_reload_persistence: true,
    map_first_without_plants: true,
    role_cross_garden_response_isolation: true,
    role_delayed_surfaces: delayedPlots,
    saved_view_delete_confirmation: true,
  }),
  profile('editor', 'mobile', {
    editor_profile_write_affordances_and_admin_denial: true,
    map_first_without_plants: true,
    mobile_editor_plot_edit_workflow: true,
    role_cross_garden_response_isolation: true,
    role_delayed_surfaces: delayedPlots,
  }),
  profile('viewer', 'desktop', {
    map_first_without_plants: true,
    viewer_a3_m4_write_unavailable: true,
    viewer_m1_m3_read_only_behavior: true,
    viewer_role_affordances_and_denials: true,
    role_cross_garden_response_isolation: true,
    role_delayed_surfaces: delayedPlots,
  }),
  profile('viewer', 'mobile', {
    map_first_without_plants: true,
    viewer_m1_m3_read_only_behavior: true,
    viewer_role_affordances_and_denials: true,
    role_cross_garden_response_isolation: true,
    role_delayed_surfaces: delayedPlots,
  }),
];
assertPhaseOneProfileEvidence(profiles);
assertPhaseOneProfileEvidence(sanitizeManifestEvidence({ profiles }).profiles);
const phaseZeroProfiles = ['desktop', 'mobile'].map((name) => profile('admin', name, {
  auth_session: true,
  garden_a_b_a: true,
  garden_scoped_notifications: true,
  map_first_without_plants: true,
}));
assertPhaseZeroProfileEvidence(phaseZeroProfiles);
assertNoCrossGardenLinks({
  assignments_with_cross_garden_ownership: 0,
  map_unit_parent_garden_mismatch: 0,
}, 'fixture');
try {
  assertNoCrossGardenLinks({ assignments_with_cross_garden_ownership: 1 }, 'fixture');
  process.exit(2);
} catch (error) {
  if (!String(error.message).includes('assignments_with_cross_garden_ownership')) process.exit(3);
}
const expectedAudit = phaseOneAuditExpectedEvents(9);
const canonicalLifecycleMutations = [
  [4, 'DELETE', '/api/plants/{created_plant_id}', 200],
  [8, 'PATCH', '/api/plants/{created_plant_id}', 200],
  [5, 'PATCH', '/api/plots/COMPLETE-PHASE-ONE-INDOOR/plants/COMPLETE-PHASE-ONE-BASIL', 200],
  [4, 'POST', '/api/plants', 201],
];
for (const [count, method, path, statusCode] of canonicalLifecycleMutations) {
  const event = expectedAudit.find((candidate) => (
    candidate.method === method
      && candidate.path === path
      && candidate.status_code === statusCode
  ));
  if (event?.count !== count) process.exit(19);
}
const containerDelete = expectedAudit.find((event) => (
  event.method === 'DELETE'
    && event.path === '/api/gardens/{garden_id}/containers/{plot_id}'
    && event.status_code === 200
));
if (containerDelete?.count !== 3) process.exit(19);
const audit = { events: [
  ...expectedAudit.filter((event) => event !== containerDelete),
  ...['containe_first', 'containe_second', 'containe_third'].map((plotId) => ({
    count: 1,
    method: 'DELETE',
    path: `/api/gardens/1/containers/${plotId}`,
    status_code: 200,
  })),
  { count: 4, method: 'POST', path: '/api/media/summaries', status_code: 200 },
] };
const prohibitedDirectViewerDenials = [
  ['POST', '/api/gardens/{garden_id}/map-objects', 403],
  ['PATCH', '/api/gardens/{garden_id}/settings', 403],
  ['POST', '/api/snapshots', 403],
  ['POST', '/api/plots/import', 403],
];
for (const [method, path, statusCode] of prohibitedDirectViewerDenials) {
  if (phaseOneAuditExpectedEvents(9).some((event) => (
    event.count === 1
      && event.method === method
      && event.path === path
      && event.status_code === statusCode
  ))) process.exit(15);
}
const evidence = assertPhaseOneAuditContract(audit, 9);
if (evidence.unexpected_count !== 0 || evidence.flexible_read_event_types !== 1) process.exit(4);
for (const [, method, path, statusCode] of canonicalLifecycleMutations) {
  try {
    assertPhaseOneAuditContract({ events: [
      ...audit.events,
      { count: 1, method, path, status_code: statusCode },
    ] }, 9);
    process.exit(22);
  } catch (error) {
    if (!String(error.message).includes('count was unexpected')) process.exit(23);
  }
}
try {
  assertPhaseOneAuditContract({ events: [
    ...audit.events,
    {
      count: 1,
      method: 'DELETE',
      path: '/api/gardens/1/containers/containe_fourth',
      status_code: 200,
    },
  ] }, 9);
  process.exit(20);
} catch (error) {
  if (!String(error.message).includes('count was unexpected')) process.exit(21);
}
const incomplete = structuredClone(profiles);
incomplete[4].checks.mobile_supported_writes_and_focus_return = false;
try {
  assertPhaseOneProfileEvidence(incomplete);
  process.exit(5);
} catch (error) {
  if (!String(error.message).includes('browser check is missing')) process.exit(6);
}
const incompleteRoleIsolation = structuredClone(profiles);
incompleteRoleIsolation[5].checks.role_cross_garden_response_isolation = false;
try {
  assertPhaseOneProfileEvidence(incompleteRoleIsolation);
  process.exit(9);
} catch (error) {
  if (!String(error.message).includes('browser check is missing')) process.exit(10);
}
const incoherentSnapshot = structuredClone(profiles);
incoherentSnapshot[2].checks.import_rejection_render_churn
  .successful_map_state_transitions.snapshot_restore.replace_children_calls = 2;
try {
  assertPhaseOneProfileEvidence(incoherentSnapshot);
  process.exit(11);
} catch (error) {
  if (!/snapshot restore/i.test(String(error.message))) process.exit(12);
}
const incompleteRace = structuredClone(profiles);
incompleteRace[2].checks.delayed_surfaces.per_surface.plots.beta_response_completion_count = 0;
try {
  assertPhaseOneProfileEvidence(incompleteRace);
  process.exit(13);
} catch (error) {
  if (!/delayed A\\/B\\/A/i.test(String(error.message))) process.exit(14);
}
const incompleteRoleRace = structuredClone(profiles);
incompleteRoleRace[6].checks.role_delayed_surfaces
  .per_surface.plots.beta_response_completion_count = 0;
try {
  assertPhaseOneProfileEvidence(incompleteRoleRace);
  process.exit(15);
} catch (error) {
  if (!/delayed A\\/B\\/A/i.test(String(error.message))) process.exit(16);
}
audit.events.push({ count: 1, method: 'POST', path: '/api/issues', status_code: 200 });
try {
  assertPhaseOneAuditContract(audit, 9);
  process.exit(17);
} catch (error) {
  if (!String(error.message).includes('Unexpected Phase 1 audit event')) process.exit(18);
}
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_phase_two_read_only_probe_excludes_only_authentication_and_read_requests() -> None:
    script = """
const {
  isPhaseTwoReadOnlyProbeMutation,
} = require('./scripts/check_complete_journeys_e2e.cjs');
for (const request of [
  { method: 'GET', path: '/api/tasks' },
  { method: 'POST', path: '/api/auth/login' },
  { method: 'POST', path: '/api/auth/passkeys/login/options' },
  { method: 'POST', path: '/api/media/summaries' },
]) {
  if (isPhaseTwoReadOnlyProbeMutation(request)) process.exit(3);
}
for (const request of [
  { method: 'POST', path: '/api/tasks/batch-action' },
  { method: 'PATCH', path: '/api/attention/preferences' },
  { method: 'PUT', path: '/api/notifications/preferences' },
  { method: 'DELETE', path: '/api/plants/plant-id' },
]) {
  if (!isPhaseTwoReadOnlyProbeMutation(request)) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_one_snapshot_and_restore_import_graph_contracts_are_exact() -> None:
    script = """
const {
  assertExactPhaseOneMobileSnapshot,
  assertExactPhaseOneRestoreImportGraphs,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const payload = {
  house: { col: 2, grid_cols: 12, grid_rows: 12, height: 3, north_degrees: 0, row: 2, width: 3 },
  map_objects: [{
    geometry: { height: 1, width: 2, x: 1, y: 1 }, has_internal_layout: true,
    internal_layout: { cols: 2, rows: 1 }, name: 'Alpha greenhouse', object_type: 'greenhouse',
    public_id: 'mapobj_alpha', shape_type: 'rectangle', style: { color: '#7d9f7a' },
    units: [{
      geometry: { height: 1, width: 1, x: 1, y: 1 }, name: 'Bench', public_id: 'mapunit_alpha',
      shape_type: 'rectangle', sort_order: 1, style: { color: '#b7c98a' }, unit_type: 'planter',
    }], z_index: 2,
  }],
  plots: [{
    color: '#7d9f7a', grid_col: 1, grid_row: 1, notes: '', plot_id: 'OPT-JOURNEY-A-PLOT',
    plot_number: 1, sub_zone: '', zone_code: 'A', zone_name: 'Alpha',
  }],
  schema_version: 1,
};
const snapshot = {
  garden_id: 1, garden_owner_username: 'admin',
  name: 'Mobile action snapshot', public_id: 'snap_alpha',
  payload,
};
assertExactPhaseOneMobileSnapshot([snapshot], {
  garden_id: 1, garden_owner_username: 'admin', name: 'Mobile action snapshot', payload,
});
const graphs = {
  alpha: {
    assignments: [{ plant_id: 'PLT-A', plot_id: 'OPT-JOURNEY-A-PLOT', quantity: 1 }],
    garden: { id: 1, slug: 'alpha' }, layout: payload.house,
    map_objects: payload.map_objects, plants: [{ plant_id: 'PLT-A' }], plots: payload.plots,
  },
  beta: {
    assignments: [], garden: { id: 2, slug: 'beta' }, layout: payload.house,
    map_objects: [], plants: [], plots: [],
  },
};
const canonicalFixture = {
  phase_one: {
    canonical_container: {
      garden_id: 1,
      owner_username: 'admin',
      plot_id: 'CONT-SEEDED',
    },
    map_unit: { public_id: 'mapunit_alpha' },
  },
};
graphs.alpha.plots.push({
  garden_id: 1,
  owner_username: 'admin',
  plot_id: 'CONT-SEEDED',
  plot_kind: 'container',
});
const finalGraphs = structuredClone(graphs);
finalGraphs.alpha.map_objects[0].units = [];
for (const [index, [display_name, container_type]] of [
  ['Phase 1 Blue Planter', 'planter'],
  ['Phase 1 Keyboard Pot', 'pot'],
  ['Phase 1 Mobile Pot', 'pot'],
].entries()) {
  finalGraphs.alpha.plots.push({
    archived_at_ms: 1,
    container_type,
    display_name,
    environment: 'outdoor',
    garden_id: 1,
    owner_username: 'admin',
    parent_object_public_id: null,
    plot_id: `containe_${String(index + 1).repeat(20)}`,
    plot_kind: 'container',
  });
}
assertExactPhaseOneRestoreImportGraphs(graphs, finalGraphs, canonicalFixture);
try {
  const changed = structuredClone(finalGraphs);
  changed.alpha.assignments[0].quantity = 2;
  assertExactPhaseOneRestoreImportGraphs(graphs, changed, canonicalFixture);
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('assignment graph')) process.exit(4);
}
try {
  const changed = structuredClone(finalGraphs);
  changed.alpha.plots = changed.alpha.plots.filter((plot) => plot.plot_id !== 'CONT-SEEDED');
  assertExactPhaseOneRestoreImportGraphs(graphs, changed, canonicalFixture);
  process.exit(7);
} catch (error) {
  if (!String(error.message).includes('assignment graph')) process.exit(8);
}
try {
  const changedSnapshot = structuredClone(snapshot);
  changedSnapshot.payload.plots[0].grid_col = 3;
  assertExactPhaseOneMobileSnapshot([changedSnapshot], {
    garden_id: 1, garden_owner_username: 'admin', name: 'Mobile action snapshot', payload,
  });
  process.exit(5);
} catch (error) {
  if (!String(error.message).includes('payload did not match')) process.exit(6);
}
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_phase_one_persistent_delta_contracts_reject_same_table_mutations() -> None:
    script = """
const {
  assertExactPhaseOneOnboardingDefaultContext,
  assertExactPhaseOneOnboardingGraphs,
  assertExactPhaseOneQuickActionRecords,
  assertPhaseOneStableDomainProjection,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = {
  clock: { attention_date: '2026-07-12' },
  gardens: { alpha: { id: 7, plot_id: 'OPT-JOURNEY-A-PLOT' } },
  phase_one: { indoor: { plant_id: 'COMPLETE-PHASE-ONE-BASIL' } },
  roles: {
    admin: 'admin', onboarding: 'onboarding-user', onboarding_mobile: 'mobile-user',
  },
};
const house = {
  col: 2, grid_cols: 12, grid_rows: 12, height: 3,
  north_degrees: 0, row: 2, width: 3,
};
const graph = (name, slug, owner, id) => ({
  assignments: [],
  garden: {
    address: 'Phase 1 onboarding address', grid_cols: 12, grid_rows: 12, id,
    latitude: 59.91, longitude: 10.75, name, onboarding_complete: true,
    owner_username: owner, slug,
  },
  layout: house,
  map_objects: [],
  plants: [],
  plots: [{
    archived_at_ms: null, color: null, container_type: null, display_name: null,
    container_position_x: null, container_position_y: null,
    environment: 'indoor', garden_id: id, grid_col: null, grid_row: null, notes: '',
    owner_username: owner, parent_object_public_id: null, plot_id: `INDOOR-${id}`,
    plot_kind: 'indoor', plot_number: 0, sub_zone: '', zone_code: 'I',
    zone_name: 'Innendors',
  }],
});
const expectedGraphs = {
  'Desktop garden': {
    address: 'Phase 1 onboarding address', grid_cols: 12, grid_rows: 12,
    latitude: 59.91, layout: house, longitude: 10.75, onboarding_complete: true,
    owner_username: 'onboarding-user', slug: 'desktop-garden',
  },
  'Mobile garden': {
    address: 'Phase 1 onboarding address', grid_cols: 12, grid_rows: 12,
    latitude: 59.91, layout: house, longitude: 10.75, onboarding_complete: true,
    owner_username: 'mobile-user', slug: 'mobile-garden',
  },
};
const graphs = {
  'Desktop garden': graph('Desktop garden', 'desktop-garden', 'onboarding-user', 11),
  'Mobile garden': graph('Mobile garden', 'mobile-garden', 'mobile-user', 12),
};
assertExactPhaseOneOnboardingGraphs(graphs, expectedGraphs);
const defaultContext = {
  gardens: [{
    address: '', grid_cols: 22, grid_rows: 30, id: 10, latitude: null, layout_count: 0,
    longitude: null, map_object_count: 0, name: 'Default Garden', onboarding_complete: false,
    owner_username: null, plot_count: 0, slug: 'default',
  }],
  memberships: [
    { garden_id: 10, role: 'editor', username: 'mobile-user' },
    { garden_id: 10, role: 'editor', username: 'onboarding-user' },
  ],
};
assertExactPhaseOneOnboardingDefaultContext(defaultContext, fixture);
const quickAction = {
  harvest_rollups: [{
    key: 'harvest_rollup:7:2026',
    value: { by_unit: [{ entries: 1, total_qty: 1, unit: 'kg' }], garden_id: 7, year: 2026 },
  }],
  harvests: [{
    actor_username: 'admin', garden_id: 7, metadata: { journal_entry_id: 'jrn_action' },
    notes: 'Phase 1 mobile quick action', occurred_on: '2026-07-12',
    plant_ids: ['COMPLETE-PHASE-ONE-BASIL'], plot_ids: ['OPT-JOURNEY-A-PLOT'],
    public_id: 'hrv_action', quality: 'good', quantity: 1, unit: 'kg',
  }],
  journals: [{
    actor_username: 'admin', event_type: 'harvested', garden_id: 7,
    metadata: {
      linked_harvest_entry_id: 'hrv_action', quantity: 1, source: 'auto:harvest', unit: 'kg',
    },
    notes: 'Phase 1 mobile quick action', occurred_on: '2026-07-12',
    plant_ids: ['COMPLETE-PHASE-ONE-BASIL'], plot_ids: ['OPT-JOURNEY-A-PLOT'],
    public_id: 'jrn_action', title: 'Harvested 1 kg from COMPLETE-PHASE-ONE-BASIL',
  }],
};
assertExactPhaseOneQuickActionRecords(quickAction, fixture);
const baseline = { app_settings: [], gardens: [{ id: 99, name: 'Unaffected' }] };
assertPhaseOneStableDomainProjection(baseline, structuredClone(baseline));
try {
  const changed = structuredClone(baseline);
  changed.gardens[0].name = 'Mutated in same table';
  assertPhaseOneStableDomainProjection(baseline, changed);
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('non-retained semantic row')) process.exit(4);
}
try {
  const changed = structuredClone(quickAction);
  changed.harvest_rollups[0].value.by_unit[0].total_qty = 2;
  assertExactPhaseOneQuickActionRecords(changed, fixture);
  process.exit(5);
} catch (error) {
  if (!String(error.message).includes('rollup key or value')) process.exit(6);
}
try {
  const changed = structuredClone(graphs);
  changed['Desktop garden'].plots[0].owner_username = 'wrong-owner';
  assertExactPhaseOneOnboardingGraphs(changed, expectedGraphs);
  process.exit(7);
} catch (error) {
  if (!String(error.message).includes('generated plot and ownership graph')) process.exit(8);
}
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_backend_error_evidence_counts_error_critical_and_fatal_without_log_contents(
    tmp_path: Path,
) -> None:
    (tmp_path / "backend.log").write_text("INFO: backend ready\n", encoding="utf-8")
    (tmp_path / "errors.jsonl").write_text('{"level":"WARNING"}\n', encoding="utf-8")
    script = f"""
const fs = require('node:fs');
const {{
  assertNoUnexpectedBackendErrors,
  backendErrorEvidence,
}} = require('./scripts/check_complete_journeys_e2e.cjs');
const directory = {json.dumps(str(tmp_path))};
assertNoUnexpectedBackendErrors(directory);
fs.appendFileSync(`${{directory}}/backend.log`, 'ERROR: synthetic backend failure\\n');
fs.appendFileSync(`${{directory}}/backend.log`, 'CRITICAL: synthetic backend failure\\n');
fs.appendFileSync(`${{directory}}/backend.log`, 'FATAL: synthetic backend failure\\n');
fs.appendFileSync(`${{directory}}/errors.jsonl`, '{{"level":"ERROR"}}\\n');
fs.appendFileSync(`${{directory}}/errors.jsonl`, '{{"level":"CRITICAL"}}\\n');
fs.appendFileSync(`${{directory}}/errors.jsonl`, '{{"level":"FATAL"}}\\n');
const evidence = backendErrorEvidence(directory);
if (evidence.backend_error_lines !== 1 || evidence.backend_critical_lines !== 1
  || evidence.backend_fatal_lines !== 1 || evidence.structured_error_entries !== 1
  || evidence.structured_critical_entries !== 1 || evidence.structured_fatal_entries !== 1
  || evidence.unexpected_error_count !== 6) process.exit(3);
try {{
  assertNoUnexpectedBackendErrors(directory);
  process.exit(4);
}} catch (error) {{
  if (String(error.message) !== (
    'Unexpected backend ERROR, CRITICAL, or FATAL log entries; inspect private runner logs'
  )) process.exit(5);
}}
fs.writeFileSync(`${{directory}}/backend.log`, 'INFO: backend ready\\n');
fs.writeFileSync(`${{directory}}/errors.jsonl`, JSON.stringify({{
  level: 'ERROR',
  method: 'POST',
  path: '/api/journal',
  request_id: '0123456789abcdef0123456789abcdef',
  status_code: 503,
}}) + '\\n');
const expected = backendErrorEvidence(directory, [{{
  method: 'POST',
  path: '/api/journal',
  request_id: '0123456789abcdef0123456789abcdef',
  status_code: 503,
}}]);
if (expected.expected_structured_error_entries !== 1
  || expected.missing_expected_error_entries !== 0
  || expected.unexpected_error_count !== 0) process.exit(6);
const missing = backendErrorEvidence(directory, [{{
  method: 'POST',
  path: '/api/journal',
  request_id: 'fedcba9876543210fedcba9876543210',
  status_code: 503,
}}]);
if (missing.expected_structured_error_entries !== 0
  || missing.missing_expected_error_entries !== 1
  || missing.unexpected_error_count !== 2) process.exit(7);
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_read_only_browser_api_helper_rejects_mutation_and_body() -> None:
    script = """
const { browserJson } = require('./scripts/e2e/completeJourneyApi.cjs');
const page = { evaluate: () => { throw new Error('evaluate must not run'); } };
Promise.allSettled([
  browserJson(page, '/api/plants/1', { method: 'DELETE' }),
  browserJson(page, '/api/plants', { body: { name: 'unsafe' } }),
]).then((results) => {
  if (!results.every((result) => result.status === 'rejected')) process.exit(3);
});
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_diagnostics_redact_bearer_tokens_and_secret_parameters() -> None:
    script = """
const { sanitizeDiagnostic } = require('./scripts/e2e/completeJourneyBrowser.cjs');
const stripeCanary = ['sk', 'live', 'abcdefghijklmnopqrstuvwxyz012345'].join('_');
const githubCanary = ['gh', 'p_abcdefghijklmnopqrstuvwxyz0123456789'].join('');
const value = sanitizeDiagnostic(
  [
    'Authorization: Bearer canary-value',
    'https://x/?api_key=key-value&refresh_token=refresh-value',
    ['OPENAI', 'API', 'KEY=provider-value'].join('_') + ' AUTH_PASSWORD:password-value',
    'AWS_SECRET_ACCESS_KEY=cloud-value CLIENT_SECRET=client-value',
    `${stripeCanary} ${githubCanary}`,
    'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJqd3QtY2FuYXJ5In0.signature-canary',
  ].join(' '),
);
const leaked = [
  'canary-value', 'key-value', 'refresh-value', 'provider-value',
  'password-value', 'cloud-value', 'client-value', stripeCanary,
  githubCanary, 'signature-canary',
].some((item) => value.includes(item));
if (leaked) process.exit(3);
if (value !== '[redacted diagnostic; inspect private runner logs]') process.exit(4);
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_top_level_failure_serializer_redacts_prefixed_secrets_behaviorally() -> None:
    script = """
const { safeFailure } = require('./scripts/check_complete_journeys_e2e.cjs');
const output = safeFailure(new Error(
  'COHERE_API_KEY=provider-value refresh_token=refresh-value CLIENT_SECRET:client-value',
));
if (['provider-value', 'refresh-value', 'client-value'].some((item) => output.includes(item))) {
  process.exit(3);
}
if (output !== '[redacted diagnostic; inspect private runner logs]') process.exit(4);
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_manifest_sanitizer_redacts_token_shaped_identifier_and_database_values() -> None:
    script = """
const { sanitizeManifestEvidence } = require('./scripts/check_complete_journeys_e2e.cjs');
const specimen = ['sk', 'live', 'abcdefghijklmnopqrstuvwxyz012345'].join('_');
const jwt = 'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJqd3QtY2FuYXJ5In0.signature-canary';
const result = sanitizeManifestEvidence({
  database: { nested: { token: specimen, jwt } },
  profiles: [{
    assertions: { passed: [specimen] }, browser_profile: {},
    checks: { token: specimen }, diagnostics: {},
    requests: [{ actorUsername: specimen, gardenId: 1, method: 'POST', operationId: specimen,
      path: '/api/tasks/tsk_example/action', statusCode: 200 }], structure: {},
  }],
});
const serialized = JSON.stringify(result);
if (serialized.includes(specimen) || serialized.includes(jwt)) process.exit(3);
if (!serialized.includes('[redacted diagnostic; inspect private runner logs]')) process.exit(4);
"""
    result = subprocess.run(["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_checker_cli_never_prints_untrusted_failure_text(tmp_path: Path) -> None:
    secret = '"cookie":"session=quoted secret value" postgresql+psycopg://user:pass@host/db'
    env = os.environ.copy()
    env.update(
        {
            "APP_ENV": "test",
            "AUTH_MODE": "session",
            "AUTH_REQUIRED": "true",
            "BASE_URL": f"http://{secret}@127.0.0.1:1",
            "DATABASE_URL": "postgresql://127.0.0.1:1/test",
            "GARDENOPS_COMPLETE_JOURNEYS_E2E_ARTIFACT_DIR": str(tmp_path),
            "GARDENOPS_COMPLETE_JOURNEYS_E2E_FIXTURE_PATH": str(tmp_path / "missing.json"),
            "GARDENOPS_COMPLETE_JOURNEYS_E2E_PHASE": "0",
            "GARDENOPS_COMPLETE_JOURNEYS_E2E_THROUGH_PHASE": "0",
            "GARDENOPS_DISPOSABLE_POSTGRES_URL": "postgresql://127.0.0.1:1/test",
        }
    )
    result = subprocess.run(
        ["node", str(CHECKER)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode != 0
    assert secret not in result.stderr
    assert "quoted secret value" not in result.stderr
    assert "[redacted diagnostic" in result.stderr


def test_trace_writer_rejects_preexisting_symlink(tmp_path: Path) -> None:
    script = """
const fs = require('node:fs');
const { createGuardedContext } = require('./scripts/e2e/completeJourneyBrowser.cjs');
const artifact = process.argv[1];
const victim = process.argv[2];
fs.writeFileSync(victim, 'unchanged');
fs.symlinkSync(victim, `${artifact}/desktop-passed.zip`);
const context = {
  route: async () => {}, on: () => {},
  tracing: { start: async () => {}, stop: async ({ path }) => fs.writeFileSync(path, 'trace') },
  close: async () => {},
};
const browser = { newContext: async () => context };
createGuardedContext(browser, {}, 'desktop', artifact)
  .then((guarded) => guarded.close('passed'))
  .then(() => process.exit(3))
  .catch(() => {
    if (fs.readFileSync(victim, 'utf8') !== 'unchanged') process.exit(4);
  });
"""
    victim = tmp_path / "victim"
    result = subprocess.run(
        ["node", "-e", script, str(tmp_path), str(victim)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert victim.read_text(encoding="utf-8") == "unchanged"


def test_foundation_failure_is_reported_before_error_propagates() -> None:
    script = """
const { runFoundation } = require('./scripts/e2e/journeys/foundation.cjs');
const recorded = [];
const failure = new Error('synthetic profile failure');
const runner = async ({ profile }) => ({
  error: failure,
  result: {
    assertions: { failed: ['profile journey failed'], passed: [], skipped: [] },
    diagnostics: { pageErrors: ['synthetic'] },
    failure: 'profile journey failed; see top-level sanitized failure',
    profile,
    trace: `${profile}-failed.zip`,
  },
});
runFoundation({ onProfile: (profile) => recorded.push(profile) }, runner)
  .then(() => process.exit(3))
  .catch((error) => {
    if (error !== failure || recorded.length !== 1 || recorded[0].profile !== 'desktop') {
      process.exit(4);
    }
  });
"""
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_manifest_writer_is_atomic_and_private(tmp_path: Path) -> None:
    env = os.environ.copy()
    env["GARDENOPS_COMPLETE_JOURNEYS_E2E_ARTIFACT_DIR"] = str(tmp_path)
    payload = {"status": "test", "run_id": "phase-zero-test", "profiles": []}
    script = (
        "const m=require('./scripts/check_complete_journeys_e2e.cjs');"
        f"m.writeManifestAtomic({json.dumps(payload)});"
    )
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        env=env,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    manifest = tmp_path / "complete-journeys-manifest.json"
    written = json.loads(manifest.read_text(encoding="utf-8"))
    assert written["status"] == payload["status"]
    assert written["run_id"] == payload["run_id"]
    assert written["profiles"] == payload["profiles"]
    assert manifest.stat().st_mode & 0o777 == 0o600
    assert not list(tmp_path.glob("*.tmp-*"))


def test_manifest_writer_sanitizes_all_browser_derived_structures(tmp_path: Path) -> None:
    secret = '"cookie":"session=quoted secret value" postgresql+psycopg://u:p@host/db'
    payload = {
        "profiles": [
            {
                "diagnostics": {"blockedRequests": [secret]},
                "requests": [{"gardenId": secret, "method": secret, "path": f"/api/{secret}"}],
                "structure": {"duplicateIds": [secret], "unnamedControls": [secret]},
            }
        ],
        "filesystem": {
            "artifacts": [secret],
            "downloads": {"entries": [secret]},
            "media": {"entries": [secret]},
            "terrain": {"entries": [secret]},
        },
    }
    env = os.environ.copy()
    env["GARDENOPS_COMPLETE_JOURNEYS_E2E_ARTIFACT_DIR"] = str(tmp_path)
    script = (
        "const m=require('./scripts/check_complete_journeys_e2e.cjs');"
        f"m.writeManifestAtomic({json.dumps(payload)});"
    )
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, env=env, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    serialized = (tmp_path / "complete-journeys-manifest.json").read_text(encoding="utf-8")
    assert secret not in serialized
    assert "quoted secret value" not in serialized
    assert serialized.count("[redacted diagnostic") >= 8


def test_phase_two_manifest_request_paths_are_bounded_and_readable() -> None:
    script = """
const { isSafeManifestRequestPath } = require('./scripts/check_complete_journeys_e2e.cjs');
const expected = [
  '/api/calendar/events',
  '/api/calendar/manual-events/calevt_example',
  '/api/calendar/subscriptions/calsub_example',
  '/api/auth/passkeys/login/options',
  '/api/auth/passkeys/prompt/dismiss',
  '/api/media/summaries',
  '/api/notifications/note_example',
  '/api/plots/PLOT-1/plant-alerts',
  '/api/plots/PLOT-1/plants',
  '/api/security/csp-report',
  '/api/tasks/tsk_example/action',
  '/api/weather/alerts/7/dismiss',
];
if (!expected.every(isSafeManifestRequestPath)) process.exit(3);
for (const unsafe of [
  '/api/auth/sessions',
  '/api/calendar/subscriptions/token/secret',
  '/api/not-a-real-phase-two-route',
  '/outside-api',
]) {
  if (isSafeManifestRequestPath(unsafe)) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_subscription_feed_url_is_redacted_from_manifest_evidence() -> None:
    script = r"""
const { sanitizeManifestEvidence } = require('./scripts/check_complete_journeys_e2e.cjs');
const token = 'calendar-feed-token-must-not-escape';
const url = `/calendar/subscriptions/${token}.ics`;
const manifest = sanitizeManifestEvidence({
  profiles: [{
    assertions: { failed: [], passed: [], skipped: [] },
    browser_profile: {},
    diagnostics: { httpErrors: [`404 ${url}`] },
    requests: [{ gardenId: 1, method: 'GET', path: url }],
    structure: {},
  }],
});
const serialized = JSON.stringify(manifest);
if (serialized.includes(token) || serialized.includes(url)) process.exit(2);
if (!serialized.includes('[redacted diagnostic')) process.exit(3);
"""
    result = subprocess.run(
        ["node", "-e", script],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr


def test_complete_journey_browser_guard_uses_exact_contract_origins_and_pixel_7_runtime() -> None:
    script = """
const {
  allowedBrowserOrigins,
  assertBrowserProfileContract,
  isAllowedUrl,
} = require('./scripts/e2e/completeJourneyBrowser.cjs');
const origins = allowedBrowserOrigins({
  backendUrl: 'http://127.0.0.1:43102',
  baseUrl: 'http://localhost:43101',
  providerUrl: 'http://127.0.0.1:43103',
});
if (!isAllowedUrl('http://localhost:43101/api/tasks', origins)) process.exit(3);
if (!isAllowedUrl('ws://localhost:43101/vite', origins)) process.exit(4);
for (const url of [
  'http://127.0.0.1:43104/api/tasks',
  'http://127.0.0.2:43101/api/tasks',
  'http://127.0.0.1:43101/api/tasks',
  'http://localhost:43102/api/tasks',
]) {
  if (isAllowedUrl(url, origins)) process.exit(5);
}
assertBrowserProfileContract('mobile', {
  has_touch: true,
  is_mobile: true,
  max_touch_points: 5,
  user_agent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36',
  viewport: { width: 412, height: 839 },
});
try {
  assertBrowserProfileContract('mobile', {
    has_touch: true,
    is_mobile: true,
    max_touch_points: 1,
    user_agent: 'Mozilla/5.0 (Android)',
    viewport: { width: 390, height: 844 },
  });
  process.exit(6);
} catch (error) {
  if (!/Pixel 7/i.test(String(error.message))) process.exit(7);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_pixel_7_user_agent_contract_is_persisted_with_profile_evidence() -> None:
    checker_source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")
    assert "user_agent_contract === expectedUserAgentContract" in checker_source
    script = """
const {
  assertBrowserProfileContract,
} = require('./scripts/e2e/completeJourneyBrowser.cjs');
const { sanitizeManifestEvidence } = require('./scripts/check_complete_journeys_e2e.cjs');
const runtime = {
  has_touch: true,
  is_mobile: true,
  max_touch_points: 5,
  user_agent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36',
  viewport: { width: 412, height: 839 },
};
const userAgentContract = assertBrowserProfileContract('mobile', runtime);
if (userAgentContract !== 'pixel-7') process.exit(3);
const manifest = sanitizeManifestEvidence({
  profiles: [{
    assertions: { failed: [], passed: [], skipped: [] },
    browser_profile: { ...runtime, user_agent_contract: userAgentContract },
    diagnostics: {}, requests: [], structure: {},
  }],
});
if (manifest.profiles[0].browser_profile.user_agent_contract !== 'pixel-7') process.exit(4);
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_journey_forbids_node_request_clients_and_unscoped_notification_mutation() -> (
    None
):
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    assert "context().request" not in source
    assert ".context().request" not in source
    assert "page.context().request" not in source
    assert "dismissProactivePasskeyPrompt" in source
    assert "await dismissProactivePasskeyPrompt(page);" in source
    assert '"#weather-dashboard .weather-check-btn:visible"' in source
    assert "const [response] = await Promise.all([" in source
    assert 'const remaining = panel.locator(".notification-item").first()' not in source
    assert "Phase 2 explicit notification fixture" in source
    assert "page-origin feed fetch" in source


def test_phase_two_delayed_races_do_not_wait_for_the_intentionally_held_beta_surface() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")

    assert "{ waitForSettle = true } = {}" in source
    assert (
        source.count(
            'selectGarden(page, "desktop", fixture.gardens.beta.id, { waitForSettle: false })'
        )
        == 3
    )
    assert "waitForSettle: false });\n      await openTasks" not in source
    assert "waitForSettle: false });\n      await startCalendar" not in source


def test_phase_two_evidence_contract_preserves_phase_one_and_sanitizes_trace_database_evidence(
    tmp_path: Path,
) -> None:
    checker_source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")
    for marker in (
        '"alpha_snapshot_payload"',
        '"lifecycle_audit"',
        '"onboarding_target_graphs"',
        '"temp_saved_view_count"',
    ):
        assert marker in checker_source
    seed_source = (ROOT / "scripts/seed_complete_journeys_e2e.py").read_text(encoding="utf-8")
    stable_projection = seed_source.split("def _phase_one_stable_domain_projection", 1)[1].split(
        "def _entry_link_ids", 1
    )[0]
    assert "phase_two_task_ids" in stable_projection
    assert "source_task_id" in stable_projection
    script = """
const {
  assertPhaseOneStatePreservedAfterPhaseTwo,
  expectedPhaseOneRestoreGraphsAfterPhaseTwo,
  expectedPhaseOneStableDomainProjectionAfterPhaseTwo,
  sanitizeManifestEvidence,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const state = {
  alpha_address: 'restored address',
  alpha_map_object: { public_id: 'mapobj_alpha' },
  alpha_map_unit: { public_id: 'mapunit_alpha' },
  indoor_assignment: { plot_id: 'COMPLETE-PHASE-ONE-INDOOR' },
  restore_import_graphs: { alpha: { plots: [] } },
  saved_view: { label: 'Complete Phase One Basil View' },
  stable_domain_projection: { gardens: [{ id: 1 }] },
};
assertPhaseOneStatePreservedAfterPhaseTwo(state, structuredClone(state));
const fixture = {
  phase_two: { date: '2026-07-12', plant_ids: { bloom_desktop: 'P2-BLOOM' } },
};
const bloomBoundary = {
  restore_import_graphs: {
    alpha: {
      assignments: [{ plant_id: 'P2-BLOOM', seen_growing: true, seen_growing_date: '2026-07-01' }],
      plants: [{ plant_id: 'P2-BLOOM', seen_growing: true, seen_growing_date: '2026-07-01' }],
    },
  },
};
const bloomFinal = structuredClone(bloomBoundary);
for (const collection of ['assignments', 'plants']) {
  bloomFinal.restore_import_graphs.alpha[collection][0].seen_growing_date = '2026-07-12';
}
assertPhaseOneStatePreservedAfterPhaseTwo(bloomBoundary, bloomFinal, fixture);
const expectedBloom = expectedPhaseOneRestoreGraphsAfterPhaseTwo(
  bloomBoundary.restore_import_graphs,
  fixture,
);
if (expectedBloom.alpha.plants[0].seen_growing_date !== '2026-07-12') process.exit(7);
const maintenanceBoundary = {
  alpha_id: 17,
  stable_domain_projection: {
    app_settings: [{ key: 'unrelated', value: 'preserved' }],
    gardens: [{ id: 23 }],
  },
};
const maintenanceFixture = {
  clock: { attention_now_ms: 1783857600000 },
  phase_two: { date: '2026-07-12' },
};
const maintenanceFinal = structuredClone(maintenanceBoundary);
maintenanceFinal.stable_domain_projection.app_settings.push(
  { key: 'last_task_gen_month:17', value: '2026-07' },
  { key: 'last_weather_check_ms:17', value: '1783857600000' },
);
maintenanceFinal.stable_domain_projection.app_settings.sort((left, right) =>
  JSON.stringify(left).localeCompare(JSON.stringify(right)),
);
assertPhaseOneStatePreservedAfterPhaseTwo(
  maintenanceBoundary,
  maintenanceFinal,
  maintenanceFixture,
);
const expectedMaintenance = expectedPhaseOneStableDomainProjectionAfterPhaseTwo(
  maintenanceBoundary.stable_domain_projection,
  maintenanceFixture,
  maintenanceBoundary.alpha_id,
);
if (expectedMaintenance.app_settings.length !== 3) process.exit(10);
try {
  const unrelatedSetting = structuredClone(maintenanceFinal);
  unrelatedSetting.stable_domain_projection.app_settings.push({ key: 'unexpected', value: '1' });
  assertPhaseOneStatePreservedAfterPhaseTwo(
    maintenanceBoundary,
    unrelatedSetting,
    maintenanceFixture,
  );
  process.exit(11);
} catch (error) {
  if (!/stable_domain_projection/.test(String(error.message))) process.exit(12);
}
try {
  const unrelatedBloomMutation = structuredClone(bloomFinal);
  unrelatedBloomMutation.restore_import_graphs.alpha.plants[0].name = 'changed';
  assertPhaseOneStatePreservedAfterPhaseTwo(bloomBoundary, unrelatedBloomMutation, fixture);
  process.exit(8);
} catch (error) {
  if (!/restore_import_graphs/.test(String(error.message))) process.exit(9);
}
try {
  const mutated = structuredClone(state);
  mutated.alpha_address = 'Phase 2 changed Phase 1';
  assertPhaseOneStatePreservedAfterPhaseTwo(state, mutated);
  process.exit(3);
} catch (error) {
  if (!/Phase 1.*Phase 2/i.test(String(error.message))) process.exit(4);
}
const secret = ['postgresql://u:p', '@dummy.example/db'].join('');
const result = sanitizeManifestEvidence({
  database: {
    phase_two_maintenance: {
      nested: { detail: secret },
      deliveries: [{ recipient: secret }],
    },
  },
  profiles: [{
    assertions: { failed: [], passed: [], skipped: [] },
    browser_profile: {}, diagnostics: {}, requests: [], structure: {},
    trace: { name: 'mobile-admin-passed.zip', sha256: 'a'.repeat(64) },
  }],
});
const serialized = JSON.stringify(result);
if (serialized.includes(secret)) process.exit(5);
const trace = result.profiles[0].trace;
if (trace.name !== 'mobile-admin-passed.zip' || trace.sha256 !== 'a'.repeat(64)) process.exit(6);
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_audit_paths_include_visible_reads_and_preference_writes_only() -> None:
    script = """
const { isPhaseTwoAuditPath } = require('./scripts/check_complete_journeys_e2e.cjs');
for (const expected of [
  '/api/attention/preferences',
  '/api/attention/items/attn:task:task-1/snooze',
  '/api/attention/outcomes/outcome-1/restore',
  '/api/calendar/preferences',
  '/api/media/summaries',
  '/api/notifications/preferences',
  '/api/tasks/tsk_example/action',
]) {
  if (!isPhaseTwoAuditPath(expected)) process.exit(3);
}
for (const unexpected of [
  '/api/media',
  '/api/media/summaries/private',
  '/api/attention/items/attn:task:task-1/delete',
  '/api/not-a-phase-two-route',
]) {
  if (isPhaseTwoAuditPath(unexpected)) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_audit_snapshot_preserves_literal_media_routes_before_asset_normalization() -> None:
    source = (ROOT / "scripts/seed_complete_journeys_e2e.py").read_text(encoding="utf-8")
    audit_normalizer = source.split("    def normalized_path(path: str) -> str:", maxsplit=1)[
        1
    ].split("    record_rows = conn.execute(", maxsplit=1)[0]

    assert '{"/api/media/summaries", "/api/media/upload"}' in audit_normalizer
    assert audit_normalizer.index("/api/media/summaries") < audit_normalizer.index(
        'r"^/api/media/[^/]+$"'
    )


def test_phase_three_browser_audit_normalizer_preserves_literal_media_routes() -> None:
    script = """
const { normalizePhaseThreeMutationPath } = require('./scripts/check_complete_journeys_e2e.cjs');
if (
  normalizePhaseThreeMutationPath('/api/media/summaries') !== '/api/media/summaries'
) process.exit(3);
if (normalizePhaseThreeMutationPath('/api/media/upload') !== '/api/media/upload') process.exit(4);
if (
  normalizePhaseThreeMutationPath('/api/media/asset-1') !== '/api/media/{asset_id}'
) process.exit(5);
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_three_audit_uses_its_boundary_not_later_phase_mutations() -> None:
    source = CHECKER.read_text(encoding="utf-8")
    phase_three_run = source.split("if (phaseSelected(3)) {", maxsplit=1)[1].split(
        "if (phaseSelected(4)) {", maxsplit=1
    )[0]
    phase_three_assertions = source.split("if (phaseThreeRan) {", maxsplit=1)[1].split(
        "if (phaseFourRan) {", maxsplit=1
    )[0]

    assert 'currentStage = "phase-three-database-boundary";' in phase_three_run
    assert "phaseThreeDatabase = await settledDatabaseSnapshot(" in phase_three_run
    assert "phaseThreeDatabase.phase_three_state" in phase_three_assertions
    assert "phaseThreeDatabase.audit_state" in phase_three_assertions
    assert "finalDatabase.audit_state" not in phase_three_assertions


def test_database_boundaries_wait_for_required_audit_requests_and_stable_reads() -> None:
    script = """
const { settledDatabaseSnapshot } = require('./scripts/check_complete_journeys_e2e.cjs');
const snapshots = [
  { audit_state: { records: [{ id: 1, request_id: 'earlier' }] } },
  { audit_state: { records: [
    { id: 1, request_id: 'earlier' },
    { id: 2, request_id: 'required' },
  ] } },
  { audit_state: { records: [
    { id: 1, request_id: 'earlier' },
    { id: 2, request_id: 'required' },
  ] } },
  { audit_state: { records: [
    { id: 1, request_id: 'earlier' },
    { id: 2, request_id: 'required' },
  ] } },
];
let reads = 0;
settledDatabaseSnapshot('test boundary', ['required'], {
  readSnapshot: () => snapshots[Math.min(reads++, snapshots.length - 1)],
  wait: async () => {},
}).then((snapshot) => {
  if (reads !== 4) process.exit(3);
  if (snapshot.audit_state.records.length !== 2) process.exit(4);
}).catch((error) => {
  console.error(error);
  process.exit(5);
});
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_and_three_boundaries_require_recorded_audit_request_ids() -> None:
    source = CHECKER.read_text(encoding="utf-8")
    assert "const phaseTwoAuditRequestIds = phaseTwoBrowserMutationRecords(" in source
    assert '"Phase 2 database boundary",\n        phaseTwoAuditRequestIds' in source
    assert "const phaseThreeAuditRequestIds = phaseThreeBrowserMutationRecords(" in source
    assert '"Phase 3 database boundary",\n        phaseThreeAuditRequestIds' in source


def test_cumulative_assertions_preserve_private_replay_state_before_validation() -> None:
    source = CHECKER.read_text(encoding="utf-8")
    checkpoint = source.split("function writePrivateAssertionCheckpoint", 1)[1].split(
        "function preparePhaseTwoFixtures", 1
    )[0]
    main = source.split('currentStage = "final-database-snapshot";', 1)[1].split(
        "manifest.database = {", 1
    )[0]

    assert "process.env.GARDENOPS_LOGS_DIR" in checkpoint
    assert '"complete-journeys-assertion-state.json"' in checkpoint
    assert 'flag: "wx"' in checkpoint
    assert "mode: 0o600" in checkpoint
    assert "writePrivateAssertionCheckpoint({" in main
    for snapshot in (
        "finalDatabase",
        "phaseFourDatabaseBaseline",
        "phaseOneDatabase",
        "phaseThreeDatabase",
        "phaseThreeDatabaseBaseline",
        "phaseTwoDatabase",
    ):
        assert snapshot in main


def test_later_phase_exact_checks_stop_at_their_own_database_boundary() -> None:
    source = CHECKER.read_text(encoding="utf-8")
    for name, number in (("Four", 4), ("Five", 5), ("Six", 6), ("Seven", 7)):
        variable = f"phase{name}Database"
        baseline = (
            f"phase{name}AuditBaseline"
            if name in ("Four", "Five")
            else f"phase{name}DatabaseBaseline.audit_state"
        )
        escaped_baseline = re.escape(baseline)
        assert (
            f'{variable} = await settledDatabaseSnapshot("Phase {number} database boundary")'
            in source
        )
        assert re.search(
            rf"assertPhase{name}AuditEvents\(\s*{escaped_baseline},"
            rf"\s*{variable}\.audit_state,",
            source,
            re.DOTALL,
        )
    for name in ("Four", "Five", "Seven"):
        state = f"phase_{name.lower()}_state"
        assert re.search(
            rf"assertPhase{name}DatabaseState\(\s*phase{name}DatabaseBaseline\.{state},"
            rf"\s*phase{name}Database\.{state},",
            source,
            re.DOTALL,
        )


def test_phase_two_audit_correlation_requires_exact_actor_auth_garden_and_request_pairing() -> None:
    script = """
const { assertPhaseTwoAuditEvents } = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = {
  clock: { attention_now_ms: 1783857600000 },
  roles: { admin: 'admin', viewer: 'viewer' },
};
const request = {
  actorAuthType: 'session', actorRole: 'viewer', actorUsername: 'viewer',
  gardenId: '7', method: 'POST', path: '/api/tasks/tsk_example/action',
  requestId: 'viewer-task-denial-1', statusCode: 403,
};
const event = {
  actor_auth_type: 'session', actor_role: 'viewer', actor_username: 'viewer',
  garden_id: 7, id: 41, method: 'POST', occurred_at_ms: 1783857600001,
  path: '/api/tasks/tsk_example/action', request_id: 'viewer-task-denial-1', status_code: 403,
};
const profiles = [{ profile: 'mobile', role: 'viewer', requests: [request] }];
const evidence = assertPhaseTwoAuditEvents(
  { records: [] }, { records: [event] }, profiles, fixture,
);
if (evidence.phase_two_audit_mutations_one_to_one !== true
  || evidence.phase_two_audit_wall_clock_uncontrolled !== true) process.exit(3);
try {
  assertPhaseTwoAuditEvents(
    { records: [] },
    { records: [{ ...event, actor_username: 'wrong-user' }] },
    profiles,
    fixture,
  );
  process.exit(4);
} catch (error) {
  if (!/exact browser mutation/.test(String(error.message))) process.exit(5);
}
try {
  assertPhaseTwoAuditEvents(
    { records: [] },
    { records: [{ ...event, id: 42 }, event] },
    profiles,
    fixture,
  );
  process.exit(6);
} catch (error) {
  if (!/exact browser mutation/.test(String(error.message))) process.exit(7);
}
const putRequest = {
  actorAuthType: 'session', actorRole: 'admin', actorUsername: 'admin',
  gardenId: '7', method: 'PUT', path: '/api/notifications/preferences',
  requestId: 'admin-preferences-put-1', statusCode: 200,
};
const putEvent = {
  actor_auth_type: 'session', actor_role: 'admin', actor_username: 'admin',
  garden_id: 7, id: 43, method: 'PUT', occurred_at_ms: 1783857600002,
  path: '/api/notifications/preferences', request_id: 'admin-preferences-put-1', status_code: 200,
};
assertPhaseTwoAuditEvents(
  { records: [] },
  { records: [event, putEvent] },
  [
    { profile: 'mobile', role: 'viewer', requests: [request] },
    { profile: 'desktop', role: 'admin', requests: [putRequest] },
  ],
  fixture,
);
try {
  assertPhaseTwoAuditEvents(
    { records: [] },
    { records: [event] },
    [
      { profile: 'mobile', role: 'viewer', requests: [request] },
      { profile: 'desktop', role: 'admin', requests: [putRequest] },
    ],
    fixture,
  );
  process.exit(8);
} catch (error) {
  if (!/PUT browser mutations/.test(String(error.message))) process.exit(9);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_scoped_mutable_projection_rejects_extra_allowed_table_rows_additional() -> None:
    script = """
const { assertPhaseTwoScopedMutableRows } = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = {
  clock: { attention_now_ms: 1783857600000 },
  gardens: { alpha: { id: 1 } },
  phase_two: {
    preference_delivery: {
      eligible: { public_id: 'note_delivery_eligible' },
      ineligible: { public_id: 'note_delivery_ineligible' },
    },
    task_ids: { fertilize_grouped: 'task-fertilize' },
  },
  roles: { admin: 'admin', editor: 'editor', viewer: 'viewer' },
};
const semantic = {
  rows_before: {
    tasks: [{ public_id: 'tsk_before', row_id: 1 }],
    notifications: [{ public_id: 'note_before', row_id: 2 }],
    weather_alerts: [{ row_id: 3 }],
  },
  rows_after: {
    tasks: [{ public_id: 'tsk_before', row_id: 1 }, { public_id: 'tsk_created', row_id: 4 }],
    notifications: [{ public_id: 'note_before', row_id: 2 }],
    weather_alerts: [{ row_id: 3 }, { row_id: 5 }],
  },
};
const finalRows = {
  tasks: structuredClone(semantic.rows_after.tasks),
  notifications: [
    ...structuredClone(semantic.rows_after.notifications),
    { public_id: 'note_delivery_eligible', row_id: 6 },
    { public_id: 'note_delivery_ineligible', row_id: 7 },
    {
      cleared_at_ms: 1783857600000, clear_reason: 'rescheduled', created_at_ms: 1783857600000,
      garden_id: 1, notification_type: 'task_due', public_id: 'note_admin', row_id: 8,
      target_id: 'task-fertilize', target_type: 'task', username: 'admin',
    },
    {
      cleared_at_ms: 1783857600000, clear_reason: 'rescheduled', created_at_ms: 1783857600000,
      garden_id: 1, notification_type: 'task_due', public_id: 'note_editor', row_id: 9,
      target_id: 'task-fertilize', target_type: 'task', username: 'editor',
    },
    {
      cleared_at_ms: 1783857600000, clear_reason: 'rescheduled', created_at_ms: 1783857600000,
      garden_id: 1, notification_type: 'task_due', public_id: 'note_viewer', row_id: 10,
      target_id: 'task-fertilize', target_type: 'task', username: 'viewer',
    },
  ],
  weather_alerts: structuredClone(semantic.rows_after.weather_alerts),
};
assertPhaseTwoScopedMutableRows(semantic, finalRows, fixture, true);
try {
  const changed = structuredClone(finalRows);
  changed.weather_alerts.push({ row_id: 8 });
  assertPhaseTwoScopedMutableRows(semantic, changed, fixture, true);
  process.exit(3);
} catch (error) {
  if (!/extra or missing mutable row/.test(String(error.message))) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_maintenance_reference_spec_rejects_observed_histogram_drift() -> None:
    script = """
const { assertPhaseTwoMaintenanceSpec } = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = {
  roles: { admin: 'admin-user', editor: 'editor-user', viewer: 'viewer-user' },
  phase_two: { maintenance_expectations: {
    created: {
      tasks: { total: 2, by_type: { protect: 1, water: 1 }, by_rule_family: { auto: 1, water: 1 } },
      notifications: {
        total: 3, by_role: { admin: 1, editor: 1, viewer: 1 },
        by_type: { 'task_due:': 3 },
      },
      weather_alerts: { total: 1, by_type: { heat_wave: 1 } },
    },
    mutated_existing: { notifications: 0, tasks: 1, weather_alerts: 0 },
    summary: {
      configured: true, gardens_processed: 1, notifications_created: 3,
      tasks_auto_created: 1, tasks_expired: 1, weather_alerts_created: 1,
      weather_tasks_created: 1,
    },
  } },
};
const oracle = { phase_two: { maintenance: fixture.phase_two.maintenance_expectations } };
const created = {
  tasks: {
    created: [
      { rule_source: 'water:plant:date', task_type: 'water' },
      { rule_source: 'auto:heat:plant', task_type: 'protect' },
    ],
    mutated_existing: [{}],
  },
  notifications: {
    created: ['admin-user', 'editor-user', 'viewer-user'].map((username) => ({
      notification_subtype: '', notification_type: 'task_due', username,
    })),
    mutated_existing: [],
  },
  weather_alerts: { created: [{ alert_type: 'heat_wave' }], mutated_existing: [] },
};
assertPhaseTwoMaintenanceSpec(
  created, fixture.phase_two.maintenance_expectations.summary, fixture, oracle,
);
try {
  const drifted = structuredClone(created);
  drifted.tasks.created.push({ rule_source: 'auto:unexpected:plant', task_type: 'protect' });
  assertPhaseTwoMaintenanceSpec(
    drifted, fixture.phase_two.maintenance_expectations.summary, fixture, oracle,
  );
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('task count')) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_whole_table_projection_contract_rejects_unprojected_allowed_table() -> None:
    script = """
const {
  assertWholeTableProjectionCoverage,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const row = (digests, digest) => ({
  count: digests.length,
  digest: digest.repeat(32),
  identity_columns: ['id'],
  row_digests: [...digests].sort(),
  row_projections: digests.map((rowDigest, index) => ({
    identity_digest: (index + 1).toString(16).padStart(64, '0'),
    row_digest: rowDigest.repeat(2),
  })),
});
const initial = {
  garden_tasks: row(['a'.repeat(32), 'b'.repeat(32)], 'a'),
  notification_events: row(['c'.repeat(32), 'd'.repeat(32), 'e'.repeat(32)], 'b'),
};
const final = {
  garden_tasks: row(['1'.repeat(32), '2'.repeat(32), '3'.repeat(32), '4'.repeat(32)], 'c'),
  notification_events: row(
    ['5'.repeat(32), '6'.repeat(32), '7'.repeat(32), '8'.repeat(32), '9'.repeat(32)],
    'd',
  ),
};
assertWholeTableProjectionCoverage(
  initial, final, new Set(['garden_tasks', 'notification_events']),
);
try {
  assertWholeTableProjectionCoverage(
    initial,
    { garden_tasks: final.garden_tasks },
    new Set(['garden_tasks', 'notification_events']),
  );
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('coverage changed')) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_whole_table_mutation_accounting_rejects_injected_row_change() -> None:
    script = """
const { assertWholeTableMutationAccounting } = require('./scripts/check_complete_journeys_e2e.cjs');
const row = (entries) => ({
  count: entries.length,
  digest: 'a'.repeat(32),
  identity_columns: ['id'],
  row_digests: entries.map((entry) => entry.row.repeat(32)).sort(),
  row_projections: entries.map((entry) => ({
    identity_digest: entry.id.repeat(64),
    row_digest: entry.row.repeat(64),
  })).sort((left, right) => left.identity_digest.localeCompare(right.identity_digest)),
});
const initial = { garden_tasks: row([{ id: '1', row: '1' }, { id: '2', row: '3' }]) };
const final = { garden_tasks: row([{ id: '1', row: '2' }, { id: '2', row: '3' }]) };
const accounting = {
  garden_tasks: {
    allow_row_delta: true,
    evidence: 'independent-oracle',
    expected_added: 1,
    expected_identity_added: 0,
    expected_identity_removed: 0,
    expected_identity_updated: 1,
    expected_removed: 1,
    expected_updated_identity_digests: ['1'.repeat(64)],
  },
};
assertWholeTableMutationAccounting(initial, final, new Set(['garden_tasks']), accounting);
try {
  assertWholeTableMutationAccounting(initial, initial, new Set(['garden_tasks']), accounting);
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('expected_added')) process.exit(4);
}
try {
  assertWholeTableMutationAccounting(
    initial,
    { garden_tasks: row([
      { id: '1', row: '2' }, { id: '2', row: '3' }, { id: '3', row: '4' },
    ]) },
    new Set(['garden_tasks']),
    accounting,
  );
  process.exit(5);
} catch (error) {
  if (!String(error.message).includes('expected_added')) process.exit(6);
}
try {
  assertWholeTableMutationAccounting(
    initial,
    { garden_tasks: row([{ id: '1', row: '1' }, { id: '2', row: '2' }]) },
    new Set(['garden_tasks']),
    accounting,
  );
  process.exit(7);
} catch (error) {
  if (!String(error.message).includes('wrong stable row identity')) process.exit(8);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_task_identity_allowlist_is_bound_to_declared_targets() -> None:
    script = """
const {
  expectedPhaseTwoUpdatedTaskIdentityDigests,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const keys = [
  'batch_a', 'batch_b', 'bloom_desktop', 'bloom_mobile', 'editor_offline',
  'editor_prune', 'fertilize_grouped', 'fertilize_mobile', 'plot_drawer',
  'prune_desktop', 'rain_outdoor', 'snooze_correction', 'stale_generated_water',
  'stale_manual_water',
];
const fixture = { phase_two: { task_ids: Object.fromEntries(
  keys.map((key) => [key, `task-${key}`]),
) } };
const digests = expectedPhaseTwoUpdatedTaskIdentityDigests(
  fixture, { garden_tasks: { identity_columns: ['public_id'] } },
);
if (digests.length !== 14 || new Set(digests).size !== 14) process.exit(3);
if (!digests.every((digest) => /^[a-f0-9]{64}$/.test(digest))) process.exit(4);
fixture.phase_two.task_ids.batch_b = fixture.phase_two.task_ids.batch_a;
try {
  expectedPhaseTwoUpdatedTaskIdentityDigests(
    fixture, { garden_tasks: { identity_columns: ['public_id'] } },
  );
  process.exit(5);
} catch (error) {
  if (!String(error.message).includes('identities are invalid')) process.exit(6);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_browser_mutation_oracle_rejects_duplicate_idempotent_write() -> None:
    script = """
const {
  assertPhaseTwoBrowserMutationMultiset,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = { roles: { viewer: 'viewer' } };
const request = {
  actorAuthType: 'session', actorRole: 'viewer', actorUsername: 'viewer', gardenId: '1',
  method: 'PUT', path: '/api/notifications/preferences', requestId: 'request-one', statusCode: 200,
};
const profile = { profile: 'desktop', requests: [request], role: 'viewer' };
const oracle = { phase_two: { browser_mutations: { 'viewer:desktop': [
  { method: 'PUT', path: '/api/notifications/preferences', status_code: 200, count: 1 },
] } } };
assertPhaseTwoBrowserMutationMultiset([profile], fixture, oracle);
try {
  assertPhaseTwoBrowserMutationMultiset([
    { ...profile, requests: [request, { ...request, requestId: 'request-two' }] },
  ], fixture, oracle);
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('mutation multiset')) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_task_action_revision_sequence_closes_each_request() -> None:
    script = """
const {
  assertPhaseTwoTaskActionRevisionSequence,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = { phase_two: { seeded_state: { tasks: [
  { public_id: 'task-a', updated_at_ms: 10 },
  { public_id: 'task-b', updated_at_ms: 20 },
  { public_id: 'task-c', updated_at_ms: 30 },
] } } };
const action = (taskId, expected, response, statusCode = 200) => ({
  method: 'POST',
  path: `/api/tasks/${taskId}/action`,
  statusCode,
  taskAction: {
    action: 'snooze', expectedUpdatedAtMs: expected, responseUpdatedAtMs: response,
  },
});
const profiles = [{
  profile: 'desktop', role: 'admin', requests: [
    action('task-a', 10, 11),
    action('task-a', 11, 12),
    {
      method: 'POST', path: '/api/tasks/batch-action', statusCode: 200,
      taskAction: {
        action: 'complete',
        expectedRevisions: [{ taskId: 'task-b', expectedUpdatedAtMs: 20 }],
        responseUpdatedCount: 1,
      },
    },
  ],
}, {
  profile: 'desktop', role: 'viewer', requests: [action('task-c', null, null, 403)],
}];
const finalTasks = [
  { public_id: 'task-a', updated_at_ms: 12 },
  { public_id: 'task-b', updated_at_ms: 21 },
  { public_id: 'task-c', updated_at_ms: 30 },
];
const evidence = assertPhaseTwoTaskActionRevisionSequence(profiles, finalTasks, fixture);
if (!evidence.task_action_revision_sequence_exact) process.exit(3);
if (evidence.successful_task_revision_request_count !== 2) process.exit(4);
const stale = structuredClone(profiles);
stale[0].requests[1].taskAction.expectedUpdatedAtMs = 10;
try {
  assertPhaseTwoTaskActionRevisionSequence(stale, finalTasks, fixture);
  process.exit(5);
} catch (error) {
  if (!String(error.message).includes('current sequence value')) process.exit(6);
}
const mutatedAfterDenial = structuredClone(finalTasks);
mutatedAfterDenial[2].updated_at_ms = 31;
try {
  assertPhaseTwoTaskActionRevisionSequence(profiles, mutatedAfterDenial, fixture);
  process.exit(7);
} catch (error) {
  if (!String(error.message).includes('Denied Phase 2 task action changed')) process.exit(8);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_profile_order_declares_and_rejects_choreography_permutation() -> None:
    script = """
const { assertPhaseTwoProfileOrder } = require('./scripts/check_complete_journeys_e2e.cjs');
const profiles = [
  ['admin', 'desktop'], ['admin', 'mobile'], ['editor', 'desktop'],
  ['editor', 'mobile'], ['viewer', 'desktop'], ['viewer', 'mobile'],
].map(([role, profile]) => ({ role, profile }));
assertPhaseTwoProfileOrder(profiles);
try {
  assertPhaseTwoProfileOrder([profiles[1], profiles[0], ...profiles.slice(2)]);
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('shared-state choreography')) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_calendar_lifecycle_requires_exact_response_and_independent_request_multisets() -> None:
    script = """
const {
  assertPhaseTwoCalendarLifecycleEvidence,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const eventId = 'calevt_calendarproof';
const mutations = [
  {
    method: 'POST', path: '/api/calendar/manual-events',
    request_id: 'calendar-post-1', status_code: 201,
  },
  {
    method: 'PATCH', path: `/api/calendar/manual-events/${eventId}`,
    request_id: 'calendar-patch-1', status_code: 200,
  },
  {
    method: 'DELETE', path: `/api/calendar/manual-events/${eventId}`,
    request_id: 'calendar-delete-1', status_code: 200,
  },
];
const profile = (profile) => ({
  role: 'admin', profile,
  checks: {
    calendar_lifecycle_mutations: {
      event_id: eventId,
      mutations: structuredClone(mutations),
    },
  },
  requests: mutations.map((mutation) => ({
    method: mutation.method, path: mutation.path, requestId: mutation.request_id,
    statusCode: mutation.status_code,
  })),
});
const oracle = { phase_two: { calendar_lifecycle: {
  profiles: ['admin:desktop', 'admin:mobile'],
  mutations: [
    { method: 'POST', path: '/api/calendar/manual-events', status_code: 201 },
    { method: 'PATCH', path: '/api/calendar/manual-events/{event_id}', status_code: 200 },
    { method: 'DELETE', path: '/api/calendar/manual-events/{event_id}', status_code: 200 },
  ],
} } };
const profiles = [profile('desktop'), profile('mobile')];
assertPhaseTwoCalendarLifecycleEvidence(profiles, oracle);
const injected = structuredClone(profiles);
injected[0].requests[1].requestId = 'calendar-injected-request-id';
try {
  assertPhaseTwoCalendarLifecycleEvidence(injected, oracle);
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('independent mutation multiset')) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_notification_preference_matrix_rejects_undersized_mobile_touch_target() -> None:
    script = """
const {
  assertPhaseTwoPersonalNotificationPreferencePersistence,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const matrix = {
  'admin:desktop': { initial_severity: 'low', saved_severity: 'normal' },
  'admin:mobile': {
    initial_severity: 'normal', saved_severity: 'low', restored_severity: 'normal',
  },
};
const profile = (role, profileName, expected) => ({
  role, profile: profileName,
  checks: { personal_notification_preference_persistence: {
    initial_severity: expected.initial_severity,
    reloaded_saved_severity: expected.saved_severity,
    restored_severity: expected.restored_severity || null,
    save_responses: Array.from({ length: expected.restored_severity ? 2 : 1 }, (_, index) => ({
      request_id: `${role}-${profileName}-save-${index + 1}`, status_code: 200,
    })),
    touch_targets: profileName === 'mobile'
      ? Array.from({ length: 4 }, () => ({ height: 44, width: 44 })) : [],
  } },
});
const oracle = { phase_two: { fixture: { notification_persistence: matrix } } };
const profiles = Object.entries(matrix).map(([key, expected]) => {
  const [role, profileName] = key.split(':');
  return profile(role, profileName, expected);
});
assertPhaseTwoPersonalNotificationPreferencePersistence(profiles, oracle);
const injected = structuredClone(profiles);
injected[1].checks.personal_notification_preference_persistence.touch_targets[0].height = 43;
try {
  assertPhaseTwoPersonalNotificationPreferencePersistence(injected, oracle);
  process.exit(3);
} catch (error) {
  if (!String(error.message).includes('smaller than 44px')) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_profile_evidence_accepts_structured_preference_evidence() -> None:
    source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")
    profile_checker = source.split("function assertPhaseTwoProfileEvidence", 1)[1].split(
        "function isPhaseTwoAuditPath", 1
    )[0]

    assert 'check === "personal_notification_preference_persistence"' in profile_checker
    assert 'typeof evidence === "object"' in profile_checker
    assert "profile.checks?.[check] === true" not in profile_checker


def test_phase_two_read_only_profiles_prove_a_distinct_fresh_context_permutation() -> None:
    script = """
const {
  assertPhaseTwoReadOnlyPermutationEvidence,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const order = [
  ['viewer', 'mobile'], ['admin', 'desktop'], ['editor', 'mobile'],
  ['viewer', 'desktop'], ['admin', 'mobile'], ['editor', 'desktop'],
];
const profiles = order.map(([role, profile], index) => ({
  checks: {
    browser_diagnostics: true,
    domain_mutation_requests_absent: true,
    execution_model: 'fresh-context-read-only-permutation',
    phase_two_read_only_scope_probe: true,
    probe_sequence: index + 1,
    shared_state_mutation_claimed: false,
  },
  failure: null,
  profile,
  role,
}));
const evidence = assertPhaseTwoReadOnlyPermutationEvidence(profiles);
if (evidence.shared_state_mutation_claimed !== false || evidence.expected_profile_count !== 6) {
  process.exit(3);
}
try {
  assertPhaseTwoReadOnlyPermutationEvidence([...profiles].reverse());
  process.exit(4);
} catch (error) {
  if (!String(error.message).includes('declared permutation')) process.exit(5);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr

    checker_source = CHECKER.read_text(encoding="utf-8")
    assert "runPhaseTwoReadOnlyPermutation" in checker_source
    assert 'currentStage = "phase-two-read-only-permutation"' in checker_source
    assert "unexpectedMutationRequests.length === 0" in checker_source


def test_phase_two_profile_contract_requires_role_actions_and_mobile_lifecycle_checks() -> None:
    source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")
    journey_source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(
        encoding="utf-8"
    )
    for marker in (
        "mobile_partial_grouped_task_work",
        "mobile_snooze_manual_date",
        "mobile_calendar_lifecycle",
        "mobile_notification_preference_mutation",
        "mobile_history_reload",
        "editor_calendar_action_and_weather_scope",
        "viewer_direct_forbidden_task_write",
        "viewer_today_weather_affordances",
        "tasks_calendar_subscriptions_aba_race",
        "stale_dom_assertions",
    ):
        assert marker in source
    assert "recorder.attachPage(peer);" in journey_source


def test_phase_two_viewer_denial_consumes_response_before_reload() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    viewer_denial = source.split("async function assertForbiddenViewerMutation", 1)[1].split(
        "async function attemptForbiddenViewerTaskWrite", 1
    )[0]

    assert "const text = await result.text();" in viewer_denial
    assert viewer_denial.index("const text = await result.text();") < viewer_denial.index(
        "return { body: responseBody, status: result.status };"
    )


def test_phase_two_completion_journals_reflect_selected_plot_scope() -> None:
    source = CHECKER.read_text(encoding="utf-8")
    journal_expectations = source.split("const journalExpectations = {", 1)[1].split(
        "assert(\n    state.journal.length", 1
    )[0]

    for task_key, expected_plot_ids in (
        ("bloom_desktop", "[phase.plot_ids.alpha]"),
        ("bloom_mobile", "[]"),
    ):
        task_expectation = journal_expectations.split(f"[phase.task_ids.{task_key}]: {{", 1)[
            1
        ].split("    },", 1)[0]
        assert f"plot_ids: {expected_plot_ids}," in task_expectation

    metadata_expectation = source.split("exact(entry.metadata, {", 1)[1].split(
        "}, `Phase 2 completion journal metadata", 1
    )[0]
    assert 'observation_scope: "explicit",' in metadata_expectation
    assert "selected_plot_ids: expected.plot_ids," in metadata_expectation


def test_phase_two_task_notification_lifecycle_is_action_specific() -> None:
    script = """
const {
  expectedPhaseTwoMaintenanceNotification,
  phaseTwoTaskNotificationClearReasons,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = {
  clock: { attention_now_ms: 1783857600000 },
  gardens: { alpha: { id: 7 } },
  phase_two: {
    seeded_state: { weather_alerts: [] },
    task_ids: { fertilize_grouped: 'task-grouped' },
  },
  roles: { viewer: 'viewer' },
};
const active = {
  cleared_at_ms: null,
  clear_reason: null,
  emailed_at_ms: null,
  garden_id: 7,
  notification_type: 'task_due',
  public_id: 'notification-one',
  target_id: 'task-one',
  username: 'admin',
};
const untouched = expectedPhaseTwoMaintenanceNotification(
  active, fixture, new Set(), null, new Map(),
);
if (untouched.cleared_at_ms !== null || untouched.clear_reason !== null) process.exit(3);
const completed = expectedPhaseTwoMaintenanceNotification(
  active, fixture, new Set(), null, new Map([['task-one', 'completed']]),
);
if (completed.cleared_at_ms !== 1783857600000) process.exit(4);
if (completed.clear_reason !== 'completed') process.exit(5);
const overdueSnoozed = expectedPhaseTwoMaintenanceNotification(
  { ...active, notification_type: 'task_overdue' },
  fixture,
  new Set(),
  null,
  new Map([['task-one', 'snoozed']]),
);
if (overdueSnoozed.cleared_at_ms !== 1783857600000) process.exit(10);
if (overdueSnoozed.clear_reason !== 'snoozed') process.exit(11);
const actionRequest = (taskId, action) => ({
  method: 'POST',
  path: `/api/tasks/${taskId}/action`,
  statusCode: 200,
  taskAction: { action, expectedUpdatedAtMs: 10, responseUpdatedAtMs: 11 },
});
const reasons = phaseTwoTaskNotificationClearReasons([{
  profile: 'desktop', role: 'admin', requests: [
    actionRequest('task-one', 'complete'),
    actionRequest('task-two', 'snooze'),
    actionRequest('task-grouped', 'complete'),
    actionRequest('task-grouped', 'reschedule'),
  ],
}], fixture);
if (reasons.get('task-one') !== 'completed') process.exit(6);
if (reasons.get('task-two') !== 'snoozed') process.exit(7);
if (reasons.get('task-grouped') !== 'superseded') process.exit(8);
if (reasons.has('untouched-task')) process.exit(9);
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr

    source = CHECKER.read_text(encoding="utf-8")
    lifecycle = source.split("function expectedPhaseTwoMaintenanceNotification", 1)[1].split(
        "function assertPhaseTwoDatabaseState", 1
    )[0]
    assert "if (notification.cleared_at_ms !== null) return expected;" in lifecycle
    assert "const clearReason = taskClearReasons.get(notification.target_id);" in lifecycle
    assert "if (!clearReason) return expected;" in lifecycle
    assert "expected.clear_reason = clearReason;" in lifecycle
    assert 'new Set(["rescheduled", "snoozed"])' not in lifecycle


def test_phase_two_mobile_quick_action_keeps_manual_date_completion_actionable() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    quick_actions = source.split("async function completeMobileQuickActions", 1)[1].split(
        "async function exerciseEditorCalendar", 1
    )[0]

    assert ".fill(fixture.phase_two.date);" in quick_actions
    assert ".fill(fixture.phase_two.manual_date);" not in quick_actions


def test_phase_two_snooze_correction_opens_mobile_day_overflow() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    correction = source.split("async function exerciseImmediateSnoozeCorrection", 1)[1].split(
        "async function snoozePruneWithManualDate", 1
    )[0]

    assert 'page.locator(".garden-calendar-day-cell details").filter({' in correction
    assert 'has: page.locator(".calendar-event").filter({ hasText: task.title })' in correction
    assert 'overflow.locator("summary").click()' in correction
    assert 'overflow.locator(".calendar-event:visible")' in correction


def test_phase_two_manual_prune_snooze_confirms_window_override() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    snooze = source.split("async function snoozePruneWithManualDate", 1)[1].split(
        "async function completeBatch", 1
    )[0]

    assert "name: /^Snooze anyway$/i" in snooze
    assert "visible(outsideWindowConfirmation" in snooze


def test_phase_two_viewer_denials_assert_the_global_authorization_boundary() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    denial = source.split("async function assertForbiddenViewerMutation", 1)[1].split(
        "async function attemptForbiddenViewerTaskWrite", 1
    )[0]

    assert 'response.body?.detail === "Forbidden: write access required"' in denial


def test_phase_two_viewer_weather_keeps_personal_dismissal_controls() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    viewer = source.split("async function exerciseViewer", 1)[1].split(
        "async function runProfile", 1
    )[0]

    assert 'page.locator("#weather-dashboard .weather-check-btn:visible").count() === 0' in viewer
    assert 'page.locator("#weather-dashboard .weather-alert-dismiss:visible").count() > 0' in viewer
    dismissal = source.split("async function dismissPersonalViewerWeatherAlert", 1)[1].split(
        "async function exerciseViewer", 1
    )[0]
    assert "await dismiss.click();" in dismissal
    assert "page.waitForResponse" in dismissal
    assert "page.evaluate" not in dismissal
    checker = CHECKER.read_text(encoding="utf-8")
    assert "Phase 2 weather dismissals were not scoped to their users and gardens" in checker
    assert "viewerHeatWaveAlert.id" in checker
    assert (
        "alert.valid_from === "
        "oracle.phase_two.maintenance.logical_rows.weather_alerts.heat_wave.valid_from"
    ) in checker
    assert "alert.valid_from === phase.date" in checker
    assert "username: fixture.roles.viewer" in checker


def test_phase_two_mobile_calendar_exercises_export_and_subscription_controls() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    lifecycle = source.split("async function exerciseCalendarLifecycle", 1)[1].split(
        "async function openNotifications", 1
    )[0]
    mobile = source.split('run.role === "admin" && run.profile === "mobile"', 1)[1].split(
        'run.role === "editor" && run.profile === "desktop"', 1
    )[0]

    assert "includeExport = true" in lifecycle
    assert 'includeSubscription = profile === "desktop"' in lifecycle
    assert 'page.locator("#calendar-new-feed-btn").click()' in lifecycle
    assert "includeExportAndSubscription: false" not in mobile
    assert "mobile_calendar_export_subscription_controls" in mobile


def test_phase_two_viewer_denial_console_diagnostics_are_classified() -> None:
    source = (ROOT / "scripts/e2e/completeJourneyBrowser.cjs").read_text(encoding="utf-8")

    for context in (
        "viewer-calendar-event-write-denied",
        "viewer-calendar-subscription-write-denied",
        "viewer-task-write-denied",
        "viewer-weather-refresh-denied",
    ):
        assert source.count(f'"{context}"') >= 2


def test_complete_journey_classifies_only_known_get_request_aborts() -> None:
    source = (ROOT / "scripts/e2e/completeJourneyBrowser.cjs").read_text(encoding="utf-8")

    assert '"/api/calendar/export.ics"' in source
    assert '"/api/dashboard/badge-counts"' in source
    assert 'request.method() === "GET"' in source
    assert 'failure === "net::ERR_ABORTED"' in source
    assert "diagnostics.expectedRequestAborts.push" in source


def test_phase_two_offline_calendar_is_loaded_before_connectivity_is_lost() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    offline = source.split("async function exerciseOfflineTask", 1)[1].split(
        "async function exerciseViewer", 1
    )[0]

    warmup = offline.index('"calendar skip task before going offline"')
    cold_disconnect = offline.index("page.context().setOffline(true)")
    warm_disconnect = offline.index("page.context().setOffline(true)", warmup)
    assert cold_disconnect < warmup < warm_disconnect
    assert (
        'openSubMode(page, "mobile", "activity", "tasks", "#tasks-tab-content")'
        in offline[cold_disconnect:warmup]
    )
    assert 'await openTasks(page, "mobile");' in offline[warmup:warm_disconnect]


def test_phase_two_offline_failure_recovery_expands_the_compact_global_control() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    offline = source.split("async function exerciseOfflineTask", 1)[1].split(
        "async function exerciseViewer", 1
    )[0]

    assert "global failed offline work recovery toggle" in offline
    assert 'getAttribute("aria-expanded") === "false"' in offline
    assert "global failed offline work recovery expansion" in offline
    assert "expanded failed offline work recovery" in offline


def test_attention_preferences_strip_legacy_quiet_hours_before_save() -> None:
    source = (ROOT / "frontend/src/components/attentionTodayPanel.ts").read_text(encoding="utf-8")
    collector = source.split("function collectQuietHours", 1)[1].split(
        "function collectMetadata", 1
    )[0]

    for field in ("active", "end", "end_hour", "from", "start", "start_hour", "to"):
        assert f'"{field}"' in collector
    assert "delete quietHours[field]" in collector


def test_phase_two_seed_uses_canonical_attention_quiet_hours() -> None:
    source = (ROOT / "scripts/seed_complete_journeys_e2e.py").read_text(encoding="utf-8")
    attention_insert = source.split("INSERT INTO user_attention_preferences", 1)[1].split(
        "for public_id, garden_id", 1
    )[0]

    assert '"digest": {' in attention_insert
    assert '"enabled": True' in attention_insert
    assert '"start": "22:15"' in attention_insert
    assert '"end": "07:45"' in attention_insert


def test_phase_two_preference_save_waits_for_rendered_list_before_close() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    close_after_save = source.split("async function closeSavedNotificationPreferencePanel", 1)[
        1
    ].split("async function closeNotificationPreferencePanel", 1)[0]
    close_without_save = source.split("async function closeNotificationPreferencePanel", 1)[
        1
    ].split("async function exercisePersonalNotificationPreferencePersistence", 1)[0]

    assert 'panel.locator(".notification-settings-btn")' in close_after_save
    assert "notification settings save focus return" in close_after_save
    assert 'page.keyboard.press("Escape")' in close_after_save
    assert "closeNotificationSettingsWithKeyboard" not in close_after_save
    assert "closeNotificationSettingsWithKeyboard" in close_without_save
    assert source.count("closeSavedNotificationPreferencePanel(") == 3


def test_phase_two_checker_requires_exact_role_preference_normalization() -> None:
    source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")

    assert "Phase 2 editor notification preferences were not normalized exactly" in source
    assert "Phase 2 viewer personal preference normalization was unexpected" in source
    assert "attention_metadata: { weather_aware_watering_suppression: true }" in source
    assert "const viewerAttentionRules = Object.fromEntries" in source
    assert "const viewerNotificationRules = Object.fromEntries" in source
    assert 'key === "system" ? { ...rule } : { ...rule, email_enabled: false }' in source
    assert 'digest: { enabled: false, end: "07:45", start: "22:15" }' in source
    assert "legacy_quiet_hours: {}" in source
    assert "notification_rules: viewerNotificationRules" in source


def test_phase_two_viewer_calendar_preference_matches_patch_request() -> None:
    source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(encoding="utf-8")
    viewer = source.split("async function exerciseViewer", 1)[1].split(
        "async function runProfile", 1
    )[0]

    assert 'response.request().method() !== "PATCH"' in viewer
    assert 'response.request().method() !== "PUT"' not in viewer


def test_phase_two_notification_projection_uses_exact_identities_not_magic_count() -> None:
    source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")
    grouped_projection = source.split(
        "Phase 2 grouped-task notification users were unexpected", maxsplit=1
    )[1].split(
        "Phase 2 task and seeded notification projection identities were unexpected",
        maxsplit=1,
    )[0]

    assert "state.notifications.length === 43" not in source
    assert "Phase 2 task and seeded notification projection identities were unexpected" in source
    assert "expectedNotificationIds" in source
    assert "groupedTaskNotificationUsers" in source
    assert "!afterMaintenanceNotificationIds.has(notification.public_id)" in source
    assert "Phase 2 grouped-task notification clear reasons were unexpected" in source
    assert grouped_projection.count('clear_reason: "rescheduled"') == 3
    assert 'clear_reason: "expired"' not in grouped_projection


def test_phase_two_weather_projection_uses_exact_identities_not_magic_count() -> None:
    source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")

    assert "phase.seeded_state.weather_alerts.length + 4" not in source
    assert "Phase 2 generated weather alert identities were unexpected" in source
    assert "expectedWeatherIds" in source


def test_phase_two_rain_reassessment_expectation_is_horticulturally_explicit() -> None:
    source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")

    assert 'const expectedRainValidUntil = "2026-07-14";' in source
    assert 'const expectedRainReassessmentOn = "2026-07-16";' in source
    assert 'const expectedRainRecurrenceDeadline = "2026-07-18";' in source
    assert "rain_reassessment_delay_days: 2" in source
    assert 'rain_reassessment_policy: "check_root_zone_moisture_before_watering"' in source
    assert "rain_recurrence_deadline: expectedRainRecurrenceDeadline" in source
    assert 'rainOutdoor.due_on === "2026-07-15"' not in source
    assert "Phase 2 truncated forecast incorrectly resolved the seeded Beta frost alert" in source


def test_phase_two_maintenance_summary_is_derived_from_tracked_independent_oracle() -> None:
    source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")

    seed_source = (ROOT / "scripts/seed_complete_journeys_e2e.py").read_text(encoding="utf-8")
    oracle = json.loads(ORACLE.read_text(encoding="utf-8"))
    assert "assertPhaseTwoMaintenanceSpec" in source
    assert "phaseTwoOracle" in source
    assert "maintenance_expectations.summary" not in source
    assert "maintenanceCreated.notifications.created.length" not in source
    assert "PHASE_TWO_MAINTENANCE_EXPECTATIONS" in seed_source
    assert "complete_journeys_phase_two_oracle.json" in seed_source
    assert oracle["phase_two"]["maintenance"]["summary"]["notifications_created"] == 54
    assert oracle["phase_two"]["maintenance"]["summary"]["media_cleanup_attempted"] == 0
    assert oracle["phase_two"]["maintenance"]["summary"]["media_cleanup_failed"] == 0
    assert oracle["phase_two"]["maintenance"]["logical_rows"]["weekly_water"]["due_on"] == [
        "2026-07-15",
        "2026-07-22",
    ]
    weather_tasks = oracle["phase_two"]["maintenance"]["logical_rows"]["weather_generated_tasks"]
    assert weather_tasks["dry_water"]["severity"] == "normal"
    assert weather_tasks["frost_protect"]["severity"] == "high"
    assert weather_tasks["heat_protect"]["severity"] == "high"
    assert "severity: specification.severity" in source
    assert oracle["phase_two"]["maintenance"]["created"]["notifications"]["by_role"] == {
        "admin": 18,
        "editor": 18,
        "viewer": 18,
    }
    assert oracle["phase_two"]["maintenance"]["mutated_existing"] == {
        "notifications": 0,
        "tasks": 1,
        "weather_alerts": 0,
    }
    assert oracle["phase_two"]["maintenance"]["created"]["weather_alerts"] == {
        "by_type": {"dry_spell": 1, "frost_warning": 1, "heat_wave": 1},
        "total": 3,
    }
    exact_counts = oracle["phase_two"]["whole_table_mutation_accounting"]["exact_counts"]
    # The mobile not-seen bloom journal has no observed plot. The other four
    # Phase 2 journals each link one plot; Phase 1 adds one more in cumulative runs.
    assert exact_counts["phase_two_only"]["garden_journal_entry_plots"] == {
        "added": 4,
        "removed": 0,
    }
    assert exact_counts["cumulative_through_phase_two"]["garden_journal_entry_plots"] == {
        "added": 5,
        "removed": 0,
    }
    # Maintenance fans out one due notice per role for the later Phase 8 task.
    for scope in ("phase_two_only", "cumulative_through_phase_two"):
        assert exact_counts[scope]["notification_events"] == {"added": 64, "removed": 2}
    # Phase 1 imported five plots and replaced one existing plot row.
    assert exact_counts["cumulative_through_phase_two"]["plot_ownership"] == {
        "added": 5,
        "removed": 0,
    }
    assert exact_counts["cumulative_through_phase_two"]["plots"] == {
        "added": 6,
        "removed": 1,
    }
    assert exact_counts["phase_two_only"]["garden_tasks"] == {
        "added": 76,
        "removed": 14,
    }
    assert exact_counts["cumulative_through_phase_two"]["gardens"] == {
        "added": 3,
        "removed": 0,
    }
    assert exact_counts["phase_two_only"]["user_attention_item_state"] == {
        "added": 3,
        "removed": 0,
    }
    assert exact_counts["cumulative_through_phase_two"]["user_attention_item_state"] == {
        "added": 3,
        "removed": 0,
    }
    assert exact_counts["phase_two_only"]["weather_alerts"] == {
        "added": 4,
        "removed": 0,
    }
    assert exact_counts["cumulative_through_phase_two"]["weather_alerts"] == {
        "added": 4,
        "removed": 0,
    }
    exact_identity_counts = oracle["phase_two"]["whole_table_mutation_accounting"][
        "exact_identity_counts"
    ]
    assert exact_identity_counts["phase_two_only"]["garden_journal_entry_plots"] == {
        "added": 4,
        "removed": 0,
        "updated": 0,
    }
    assert exact_identity_counts["cumulative_through_phase_two"]["garden_journal_entry_plots"] == {
        "added": 5,
        "removed": 0,
        "updated": 0,
    }
    for scope in ("phase_two_only", "cumulative_through_phase_two"):
        assert exact_identity_counts[scope]["notification_events"] == {
            "added": 62,
            "removed": 0,
            "updated": 2,
        }
    assert exact_identity_counts["cumulative_through_phase_two"]["plot_ownership"] == {
        "added": 5,
        "removed": 0,
        "updated": 0,
    }
    assert exact_identity_counts["cumulative_through_phase_two"]["plots"] == {
        "added": 5,
        "removed": 0,
        "updated": 1,
    }
    assert exact_identity_counts["phase_two_only"]["garden_tasks"] == {
        "added": 62,
        "removed": 0,
        "updated": 14,
    }
    assert exact_identity_counts["cumulative_through_phase_two"]["weather_cache"] == {
        "added": 1,
        "removed": 1,
        "updated": 0,
    }
    assert "expectedPhaseTwoUpdatedTaskIdentityDigests" in source
    assert '"rain_outdoor"' in source
    assert "expected_added: exact.added" in source
    assert "expected_identity_updated: identity.updated" in source
    assert "expected_updated_identity_digests: expectedUpdatedIdentityDigests" in source
    assert "expected_removed: exact.removed" in source


def test_phase_two_maintenance_notifications_have_exact_post_journey_lifecycle() -> None:
    source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")

    assert "expectedPhaseTwoMaintenanceNotification" in source
    assert "phaseTwoTaskNotificationClearReasons" in source
    lifecycle = source.split("function expectedPhaseTwoMaintenanceNotification", 1)[1].split(
        "function assertPhaseTwoDatabaseState", 1
    )[0]
    assert "if (notification.cleared_at_ms !== null) return expected;" in lifecycle
    assert "expected.clear_reason = clearReason;" in lifecycle
    assert 'new Set(["rescheduled", "snoozed"])' not in lifecycle
    assert 'expected.clear_reason = "weather_dismissed";' in lifecycle
    assert "notification.username === fixture.roles.viewer" in lifecycle
    assert "viewerDismissedWeatherTargets.has(notification.target_id)" in lifecycle
    assert "viewerDismissedWeatherTargets" in lifecycle
    assert "taskClearReasons.get(notification.target_id)" in lifecycle
    action_causes = source.split("function phaseTwoTaskNotificationClearReasons", 1)[1].split(
        "function phaseTwoBrowserMutationRecords", 1
    )[0]
    for cause in ("completed", "rescheduled", "skipped", "snoozed", "superseded"):
        assert cause in action_causes
    assert "preferenceDelivery?.delivery_notifications" in source
    assert 'new Set(["cleared_at_ms", "clear_reason"]).has(field)' in source


def test_phase_two_post_save_delivery_uses_explicit_fixture_events_and_exact_evidence() -> None:
    journey_source = (ROOT / "scripts/e2e/journeys/dailyAttentionWork.cjs").read_text(
        encoding="utf-8"
    )
    checker_source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")
    seed_source = (ROOT / "scripts/seed_complete_journeys_e2e.py").read_text(encoding="utf-8")
    oracle_source = ORACLE.read_text(encoding="utf-8")
    for marker in (
        "PHASE_TWO_DELIVERY_ELIGIBLE_NOTIFICATION_PUBLIC_ID",
        "PHASE_TWO_DELIVERY_INELIGIBLE_NOTIFICATION_PUBLIC_ID",
        "PHASE_TWO_DELIVERY_ELIGIBLE_ISSUE_PUBLIC_ID",
        "PHASE_TWO_DELIVERY_INELIGIBLE_ISSUE_PUBLIC_ID",
        "--phase-two-preference-delivery",
        "deliver_pending_email_digests",
        "preference_delivery_issues",
        "_run_phase_two_preference_delivery",
    ):
        assert marker in seed_source
    for marker in (
        "onPreferencesSaved",
        "eligible delivery notification in Today",
        "ineligible delivery notification leaked into inbox",
        "post-save preference delivery badge",
    ):
        assert marker in journey_source
    for marker in (
        "preference_delivery: phaseTwoPreferenceDelivery",
        "preference_delivery_exact",
        "expectedPreferenceDeliveryIssues",
        "preference_delivery_rows",
        "delivery_badge_count",
    ):
        assert marker in checker_source
    assert '"garden_issues"' in oracle_source


def test_phase_two_harness_forbids_direct_mutation_probes_and_verifies_trace_artifacts() -> None:
    garden_map_source = (ROOT / "scripts/e2e/journeys/gardenMapPlants.cjs").read_text(
        encoding="utf-8"
    )
    checker_source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")
    assert "issueBrowserRequest" not in garden_map_source
    assert "assertExpectedBrowserFailure" not in garden_map_source
    assert "assertTraceArtifacts" in checker_source
    assert "trace_artifacts" in checker_source
    assert "sha256" in checker_source
    assert "if (!manifest.trace_artifacts && manifest.profiles.length > 0)" in checker_source
    assert "validate_playwright_trace.py" in checker_source


def test_playwright_trace_validator_rejects_non_zip_and_missing_records(tmp_path: Path) -> None:
    validator = ROOT / "scripts" / "validate_playwright_trace.py"
    invalid = tmp_path / "invalid.zip"
    invalid.write_text("trace", encoding="utf-8")
    missing = tmp_path / "missing.zip"
    with zipfile.ZipFile(missing, "w") as archive:
        archive.writestr("trace.trace", "trace")
    valid = tmp_path / "valid.zip"
    with zipfile.ZipFile(valid, "w") as archive:
        archive.writestr("trace.trace", "trace")
        archive.writestr("trace.network", "network")
    rejected_destination = tmp_path / "rejected-sanitized.zip"

    assert subprocess.run([sys.executable, validator, invalid], check=False).returncode == 1
    assert subprocess.run([sys.executable, validator, missing], check=False).returncode == 1
    assert subprocess.run([sys.executable, validator, valid], check=False).returncode == 0
    assert (
        subprocess.run(
            [sys.executable, validator, "--sanitize", missing, rejected_destination],
            check=False,
        ).returncode
        == 1
    )
    assert not rejected_destination.exists()


def test_playwright_trace_validator_rejects_and_sanitizes_secret_material(tmp_path: Path) -> None:
    validator = ROOT / "scripts" / "validate_playwright_trace.py"
    source = tmp_path / "source.zip"
    sanitized = tmp_path / "sanitized.zip"
    canaries = (
        "password-canary-value",
        "session-canary-value",
        "csrf-canary-value",
        "subscription-canary-value",
        "bearer-canary-value",
        "named-csrf-canary-value",
    )
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr(
            "trace.trace",
            json.dumps(
                {
                    "headers": [
                        {"name": "Cookie", "value": f"gardenops_session={canaries[1]}"},
                        {"name": "x-csrf-token", "value": canaries[2]},
                    ],
                    "password": canaries[0],
                    "token_field": {"name": "csrf_token", "value": canaries[5]},
                }
            ),
        )
        archive.writestr(
            "trace.network",
            json.dumps(
                {
                    "authorization": f"Bearer {canaries[4]}",
                    "url": f"/calendar/subscriptions/{canaries[3]}.ics",
                }
            ),
        )

    rejected = subprocess.run(
        [sys.executable, validator, source], capture_output=True, check=False, text=True
    )
    assert rejected.returncode == 1
    assert "secret material" in rejected.stderr
    assert "trace.trace[" in rejected.stderr
    assert "trace.network[" in rejected.stderr
    assert "structured:" in rejected.stderr
    assert all(canary not in rejected.stderr for canary in canaries)

    scrubbed = subprocess.run(
        [sys.executable, validator, "--sanitize", source, sanitized],
        capture_output=True,
        check=False,
        text=True,
    )
    assert scrubbed.returncode == 0, scrubbed.stderr
    assert sanitized.stat().st_mode & 0o777 == 0o600
    with zipfile.ZipFile(sanitized) as archive:
        retained = b"\n".join(archive.read(name) for name in archive.namelist())
    assert all(canary.encode() not in retained for canary in canaries)
    assert b"[redacted]" in retained
    assert subprocess.run([sys.executable, validator, sanitized], check=False).returncode == 0


def test_playwright_trace_validator_drops_opaque_binary_resources(
    tmp_path: Path,
) -> None:
    validator = ROOT / "scripts" / "validate_playwright_trace.py"
    source = tmp_path / "source.zip"
    sanitized = tmp_path / "sanitized.zip"
    resource_name_canary = "unsafe-resource-name-canary"
    binary_resource = b"\x89PNG\r\n\x1a\n\x00opaque-visible-secret-image-bytes\xff"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("trace.trace", "trace")
        archive.writestr("trace.network", "network")
        archive.writestr(f"resources/{resource_name_canary}", binary_resource)

    rejected = subprocess.run(
        [sys.executable, validator, source], capture_output=True, check=False, text=True
    )
    assert rejected.returncode == 1
    assert "unsafe resource or unknown members" in rejected.stderr
    assert resource_name_canary not in rejected.stderr

    scrubbed = subprocess.run(
        [sys.executable, validator, "--sanitize", source, sanitized],
        capture_output=True,
        check=False,
        text=True,
    )
    assert scrubbed.returncode == 0, scrubbed.stderr
    with zipfile.ZipFile(sanitized) as archive:
        assert f"resources/{resource_name_canary}" not in archive.namelist()
        retained = b"\n".join(archive.read(name) for name in archive.namelist())
    assert binary_resource not in retained
    assert subprocess.run([sys.executable, validator, sanitized], check=False).returncode == 0


def test_playwright_trace_archive_sanitizer_removes_phase_five_canaries(
    tmp_path: Path,
) -> None:
    validator = ROOT / "scripts" / "validate_playwright_trace.py"
    source = tmp_path / "phase-five-source.zip"
    sanitized = tmp_path / "phase-five-sanitized.zip"
    canaries = {
        "invite": "invite-canary-7F4A",
        "challenge": "challenge-canary-8B5C",
        "totp": "JBSWY3DPEHPK3PXP",
        "recovery_one": "RECOVERY-CANARY-91D6",
        "recovery_two": "RECOVERY-CANARY-A2E7",
        "dom_input": "DOM-INPUT-CANARY-B3F8",
        "image": "OPAQUE-IMAGE-CANARY-C409",
    }
    trace_events = [
        {
            "type": "context-options",
            "browserName": "chromium",
            "viewport": {"width": 1440, "height": 900},
        },
        {
            "type": "before",
            "method": "Page.goto",
            "params": {
                "challengeToken": canaries["challenge"],
                "challenge_token": canaries["challenge"],
                "inviteToken": canaries["invite"],
                "invite_token": canaries["invite"],
                "recoveryCodes": [canaries["recovery_one"]],
                "recovery_codes": [canaries["recovery_two"]],
                "totpSecret": canaries["totp"],
                "totp_secret": canaries["totp"],
                "url": f"http://127.0.0.1:4173/#invite={canaries['invite']}",
            },
        },
        {
            "type": "frame-snapshot",
            "snapshot": {
                "html": [
                    "HTML",
                    {},
                    ["BODY", {}, f"Recovery code {canaries['recovery_one']}"],
                    ["INPUT", {"value": canaries["dom_input"]}],
                ]
            },
        },
        {"type": "screencast-frame", "sha1": "opaque-image-resource"},
        {"type": "after", "method": "Page.goto", "result": {"status": 200}},
    ]
    network_events = [
        {
            "type": "resource-snapshot",
            "snapshot": {
                "request": {
                    "url": f"http://127.0.0.1:8000/api/auth/invitations/peek?inviteToken={canaries['invite']}",
                    "postData": {
                        "mimeType": "application/json",
                        "text": json.dumps(
                            {
                                "challengeToken": canaries["challenge"],
                                "invite_token": canaries["invite"],
                            }
                        ),
                    },
                },
                "response": {
                    "status": 200,
                    "content": {
                        "mimeType": "application/json",
                        "text": json.dumps(
                            {
                                "otpauthUrl": (
                                    "otpauth://totp/GardenOps:user?"
                                    f"secret={canaries['totp']}&issuer=GardenOps"  # noqa: E501  # push-sanitizer: allow SECRET_ASSIGNMENT - synthetic trace canary
                                ),
                                "recoveryCodes": [
                                    canaries["recovery_one"],
                                    canaries["recovery_two"],
                                ],
                            }
                        ),
                    },
                },
            },
        }
    ]
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("trace.trace", "\n".join(map(json.dumps, trace_events)) + "\n")
        archive.writestr("trace.network", "\n".join(map(json.dumps, network_events)) + "\n")
        archive.writestr(
            "resources/opaque-image-resource",
            b"\x89PNG\r\n\x1a\n" + canaries["image"].encode() + b"\x00\xff",
        )

    result = subprocess.run(
        [sys.executable, validator, "--sanitize", source, sanitized],
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    with zipfile.ZipFile(sanitized) as archive:
        assert set(archive.namelist()) == {"trace.trace", "trace.network"}
        trace_text = archive.read("trace.trace").decode()
        network_text = archive.read("trace.network").decode()
        retained = (trace_text + network_text).encode()
    assert all(canary.encode() not in retained for canary in canaries.values())
    assert "frame-snapshot" not in trace_text
    assert "screencast-frame" not in trace_text
    assert "context-options" in trace_text
    assert '"browserName":"chromium"' in trace_text
    assert '"status":200' in trace_text
    for field in (
        "challengeToken",
        "challenge_token",
        "inviteToken",
        "invite_token",
        "recoveryCodes",
        "recovery_codes",
        "totpSecret",
        "totp_secret",
    ):
        assert f'"{field}":"[redacted]"' in trace_text
    assert '"type":"resource-snapshot"' in network_text
    assert "[redacted]" in network_text
    assert subprocess.run([sys.executable, validator, sanitized], check=False).returncode == 0


def test_playwright_trace_validator_ignores_cookie_name_in_evaluate_source(
    tmp_path: Path,
) -> None:
    validator = ROOT / "scripts" / "validate_playwright_trace.py"
    trace = tmp_path / "trace.zip"
    expression = """() => {
      const csrf = document.cookie
        .split('; ')
        .find((part) => part.startsWith("gardenops_csrf="));
      return csrf?.slice("gardenops_csrf=".length) || "";
    }"""
    with zipfile.ZipFile(trace, "w") as archive:
        archive.writestr(
            "trace.trace",
            json.dumps(
                {
                    "type": "before",
                    "method": "Frame.evaluateExpression",
                    "params": {"expression": expression},
                }
            ),
        )
        archive.writestr("trace.network", "network")

    validated = subprocess.run(
        [sys.executable, validator, trace], capture_output=True, check=False, text=True
    )
    assert validated.returncode == 0, validated.stderr


def test_guarded_context_defers_trace_until_after_authentication() -> None:
    script = """
const {
  authenticate,
  createGuardedContext,
} = require('./scripts/e2e/completeJourneyBrowser.cjs');
let starts = 0;
const context = {
  addInitScript: async () => {},
  close: async () => {},
  on: () => {},
  pages: () => [],
  route: async () => {},
  setOffline: async () => {},
  tracing: { start: async () => { starts += 1; }, stop: async () => {} },
};
const browser = { newContext: async () => context };
createGuardedContext(browser, {}, 'desktop', process.cwd())
  .then(async (guarded) => {
    if (starts !== 0) process.exit(3);
    await guarded.startTracing();
    await guarded.startTracing();
    if (starts !== 1) process.exit(4);
    if (!String(authenticate).includes('await traceControl.startTracing()')) process.exit(5);
  })
  .catch(() => process.exit(6));
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_database_contract_covers_maintenance_and_audit_semantics() -> None:
    checker_source = (ROOT / "scripts/check_complete_journeys_e2e.cjs").read_text(encoding="utf-8")
    seed_source = (ROOT / "scripts/seed_complete_journeys_e2e.py").read_text(encoding="utf-8")
    for marker in (
        "assertExpectedMaintenanceMutations",
        "maintenance_semantic_state",
        "maintenance_created",
        "maintenance_rows",
        "phase_two_audit_events",
        "assertPhaseOneStatePreservedAfterPhaseTwo",
        "phase_one_scoped_state_preserved_after_phase_two",
        "Offline reschedule did not recompute the grouped fertilize recommendation window",
        "viewerDismissedWeatherTargets",
    ):
        assert marker in checker_source or marker in seed_source
    assert '"before": before_by_id[row_id]' in seed_source
    assert '"after": after_by_id[row_id]' in seed_source
    assert "summary counts alone" in checker_source


def test_phase_two_maintenance_mutation_contract_rejects_unexpected_fields() -> None:
    script = """
const { assertExpectedMaintenanceMutations } = require('./scripts/check_complete_journeys_e2e.cjs');
if (typeof assertExpectedMaintenanceMutations !== 'function') process.exit(2);
const before = {
  created_at_ms: 1783857600000,
  garden_id: 1,
  metadata: { fixture: 'complete_journeys_phase_2' },
  public_id: 'tsk_complete_p2_stale_generated_water',
  row_id: 10,
  status: 'pending',
  title: 'Water Phase 2 stale generated mint',
  updated_at_ms: 1783857600000,
};
const after = {
  ...before,
  metadata: {
    fixture: 'complete_journeys_phase_2',
    lifecycle: { expired_at_ms: 1783857600000, status: 'expired' },
  },
  status: 'expired',
  updated_at_ms: before.updated_at_ms + 1,
};
const weatherBefore = {
  alert_type: 'frost_warning', created_at_ms: 1783983645512,
  description: 'Earlier frost forecast', dismissed: false, garden_id: 1,
  metadata: { coldest: -1, coldest_date: '2026-07-12', frost_days: [['2026-07-12', -1]] },
  plant_ids: ['OPT-JOURNEY-A-PLANT'], row_id: 1, severity: 'normal',
  title: 'Frost warning: -1\u00b0C expected', valid_from: '2026-07-12', valid_until: '2026-07-21',
};
const weatherAfter = {
  ...weatherBefore,
  description: 'Frost expected on 1 day(s). Coldest: -3.0\u00b0C on 2026-07-12. '
    + 'Protect tender plants.',
  metadata: {
    coldest: -3, coldest_date: '2026-07-12', forecast_plant_links_authoritative: true,
    frost_days: [['2026-07-12', -3]],
    plant_advice: [{
      hardiness: 'H1', min_safe_temp: 15, name: 'Phase 2 Mobile Tomato',
      plt_id: 'COMPLETE-P2-FERT-MOBILE',
    }],
  },
  plant_ids: ['COMPLETE-P2-FERT-MOBILE'],
  title: 'Frost warning: -3\u00b0C expected',
  valid_until: '2026-07-12',
};
const evidence = {
  notifications: { mutated_existing: [] },
  tasks: { mutated_existing: [{ before, after }] },
  weather_alerts: { mutated_existing: [] },
};
const fixture = {
  clock: { attention_now_ms: 1783857600000 },
  gardens: { alpha: { id: 1 } },
  phase_two: {
    plant_ids: { fertilize_mobile: 'COMPLETE-P2-FERT-MOBILE' },
    plant_names: { fertilize_mobile: 'Phase 2 Mobile Tomato' },
    seeded_state: { weather_alerts: [{
      alert_type: weatherBefore.alert_type, created_at_ms: weatherBefore.created_at_ms,
      dismissed: false, garden_id: 1, id: 1, metadata: weatherBefore.metadata,
      plant_ids: weatherBefore.plant_ids, severity: weatherBefore.severity,
      title: weatherBefore.title, valid_from: weatherBefore.valid_from,
      valid_until: weatherBefore.valid_until,
    }] },
    task_ids: { stale_generated_water: before.public_id },
  },
};
assertExpectedMaintenanceMutations(evidence, fixture);
try {
  assertExpectedMaintenanceMutations({
    ...evidence,
    tasks: { mutated_existing: [{ before, after: { ...after, title: 'unexpected' } }] },
  }, fixture);
  process.exit(3);
} catch (error) {
  if (!/unexpected stale generated task fields/i.test(String(error.message))) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_mutation_audit_requires_exact_actor_auth_garden_and_count() -> None:
    script = """
const { assertPhaseTwoAuditEvents } = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = {
  clock: { attention_now_ms: 1783857600000 },
  roles: { admin: 'admin-user', editor: 'editor-user', viewer: 'viewer-user' },
};
const profile = {
  profile: 'desktop', role: 'admin', requests: [
    {
      actorAuthType: 'none', actorRole: 'anonymous', actorUsername: 'anonymous',
      gardenId: null, method: 'POST', path: '/api/auth/login',
      requestId: 'admin-login-request-1', statusCode: 200,
    },
    {
      actorAuthType: 'session', actorRole: 'admin', actorUsername: 'admin-user',
      gardenId: 7, method: 'POST', path: '/api/tasks/task-1/action',
      requestId: 'admin-task-action-1', statusCode: 200,
    },
  ],
};
const records = [
  {
    actor_auth_type: 'session', actor_role: 'admin', actor_username: 'admin-user',
    garden_id: null, id: 1, method: 'POST', occurred_at_ms: 1783857600001,
    path: '/api/auth/login', request_id: 'admin-login-request-1', status_code: 200,
  },
  {
    actor_auth_type: 'session', actor_role: 'admin', actor_username: 'admin-user',
    garden_id: 7, id: 2, method: 'POST', occurred_at_ms: 1783857600002,
    path: '/api/tasks/task-1/action', request_id: 'admin-task-action-1', status_code: 200,
  },
];
assertPhaseTwoAuditEvents({ records: [] }, { records }, [profile], fixture);
for (const changed of [
  [...records, { ...records[1], id: 3 }],
  [{ ...records[0] }, { ...records[1], actor_username: 'viewer-user' }],
  [{ ...records[0] }, { ...records[1], garden_id: null }],
  [{ ...records[0] }, { ...records[1], garden_id: 8 }],
]) {
  try {
    assertPhaseTwoAuditEvents({ records: [] }, { records: changed }, [profile], fixture);
    process.exit(3);
  } catch (error) {
    if (!/exact browser mutation/i.test(String(error.message))) process.exit(4);
  }
}
try {
  assertPhaseTwoAuditEvents({ records: [] }, { records: [records[0]] }, [profile], fixture);
  process.exit(5);
} catch (error) {
  if (!/lacked exactly one audit event/i.test(String(error.message))) process.exit(6);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_offline_operation_ids_match_queue_replay_and_database() -> None:
    script = """
const {
  assertPhaseTwoOfflineOperationReplay,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = {
  phase_two: {
    preference_delivery: { eligible: { public_id: 'n1' }, ineligible: { public_id: 'n2' } },
    task_ids: {
      editor_offline: 'task-complete', fertilize_grouped: 'task-reschedule',
      prune_desktop: 'task-skip', stale_manual_water: 'task-snooze',
    },
  },
};
const ids = {
  'task-complete': '11111111-1111-4111-8111-111111111111',
  'task-reschedule': '22222222-2222-4222-8222-222222222222',
  'task-skip': '33333333-3333-4333-8333-333333333333',
  'task-snooze': '44444444-4444-4444-8444-444444444444',
};
const queued_operations = [
  ['task-complete', 'task_complete'], ['task-reschedule', 'task_reschedule'],
  ['task-skip', 'task_skip'], ['task-snooze', 'task_snooze'],
].map(([task_id, type]) => ({ operation_id: ids[task_id], task_id, type }));
const replayed_operations = [
  ['task-complete', 'complete'], ['task-reschedule', 'reschedule'],
  ['task-skip', 'skip'], ['task-snooze', 'snooze'],
].map(([task_id, action]) => ({ action, operation_id: ids[task_id], task_id }));
const profiles = [{
  profile: 'mobile', role: 'editor', checks: {
    offline_task_operation_ids: {
      queued_operations, remaining_operations: [], replayed_operations,
    },
  },
}];
const state = {
  offline_operations: queued_operations.map((item) => ({
    operation_id: item.operation_id, target_id: item.task_id,
  })),
};
assertPhaseTwoOfflineOperationReplay(profiles, state, fixture);
try {
  const changed = structuredClone(state);
  changed.offline_operations[0].operation_id = ids['task-skip'];
  assertPhaseTwoOfflineOperationReplay(profiles, changed, fixture);
  process.exit(3);
} catch (error) {
  if (!/durable offline operation ID/i.test(String(error.message))) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_token_shaped_private_diagnostics_are_redacted_before_write() -> None:
    script = """
const { redactTokenShapedSecrets } = require('./scripts/e2e/completeJourneyBrowser.cjs');
const sampleA = ['Authorization:', 'Bearer', 'opaque-token-value-0123456789'].join(' ');
const sampleB = ['access', ['to', 'ken=access-token-value-0123456789'].join('')].join('_');
const sampleC = ['sk', 'proj', ['to', 'ken-value-0123456789'].join('')].join('-');
const sampleD = ['postgresql:', '', 'user:db-password-value@host', 'database'].join('/');
const value = redactTokenShapedSecrets([
  sampleA,
  sampleB,
  sampleC,
  sampleD,
  'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1c2VyIn0.signature-value-0123456789',
].join(' '));
for (const secret of [
  'opaque-token-value-0123456789',
  'access-token-value-0123456789',
  sampleC,
  'db-password-value', 'eyJhbGciOiJIUzI1NiJ9', 'signature-value-0123456789',
]) {
  if (value.includes(secret)) process.exit(3);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_scoped_mutable_projection_rejects_extra_allowed_table_rows() -> None:
    script = """
const { assertPhaseTwoScopedMutableRows } = require('./scripts/check_complete_journeys_e2e.cjs');
const row = (row_id, public_id) => ({ row_id, public_id });
const semantic = {
  rows_before: {
    tasks: [row(1, 'task-seeded')],
    notifications: [row(2, 'note-seeded')],
    weather_alerts: [row(3, 'weather-seeded')],
  },
  rows_after: {
    tasks: [row(1, 'task-seeded'), row(4, 'task-generated')],
    notifications: [row(2, 'note-seeded')],
    weather_alerts: [row(3, 'weather-seeded')],
  },
};
const finalRows = {
  tasks: structuredClone(semantic.rows_after.tasks),
  notifications: [
    row(2, 'note-seeded'),
    row(5, 'note-delivery-eligible'),
    row(6, 'note-delivery-ineligible'),
  ],
  weather_alerts: structuredClone(semantic.rows_after.weather_alerts),
};
const fixture = { phase_two: { preference_delivery: {
  eligible: { public_id: 'note-delivery-eligible' },
  ineligible: { public_id: 'note-delivery-ineligible' },
} } };
assertPhaseTwoScopedMutableRows(semantic, finalRows, fixture, true);
try {
  const changed = structuredClone(finalRows);
  changed.tasks.push(row(7, 'task-extra'));
  assertPhaseTwoScopedMutableRows(semantic, changed, fixture, true);
  process.exit(3);
} catch (error) {
  if (!/extra or missing mutable row/i.test(String(error.message))) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_rejects_unknown_successful_browser_mutations_before_audit_filtering() -> None:
    script = r"""
const { phaseTwoBrowserMutationRecords } = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = { roles: { admin: 'admin' } };
const profiles = [{
  profile: 'desktop', role: 'admin', requests: [{
    actorAuthType: 'session', actorRole: 'admin', actorUsername: 'admin', gardenId: 7,
    method: 'POST', path: '/api/journal', requestId: 'unexpected-journal-post-1', statusCode: 201,
  }],
}];
try {
  phaseTwoBrowserMutationRecords(profiles, fixture);
  process.exit(3);
} catch (error) {
  const expected = /Unknown successful Phase 2 browser mutation path.*POST \/api\/journal/;
  if (!expected.test(String(error.message))) {
    process.exit(4);
  }
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_correlates_passkey_options_as_public_authentication() -> None:
    script = """
const { phaseTwoBrowserMutationRecords } = require('./scripts/check_complete_journeys_e2e.cjs');
const records = phaseTwoBrowserMutationRecords([{
  profile: 'mobile', role: 'viewer', requests: [{
    actorAuthType: 'none', actorRole: 'anonymous', actorUsername: 'anonymous', gardenId: null,
    method: 'POST', path: '/api/auth/passkeys/login/options',
    requestId: 'passkey-options-request-1', statusCode: 200,
  }],
}], { roles: { viewer: 'viewer' } });
if (records.length !== 1) process.exit(3);
if (records[0].actor_auth_type !== 'none') process.exit(4);
if (records[0].actor_role !== 'anonymous') process.exit(5);
if (records[0].actor_username !== 'anonymous') process.exit(6);
if (records[0].garden_id !== null) process.exit(7);
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_correlates_passkey_prompt_dismissal_as_a_session_mutation() -> None:
    script = """
const { phaseTwoBrowserMutationRecords } = require('./scripts/check_complete_journeys_e2e.cjs');
const records = phaseTwoBrowserMutationRecords([{
  profile: 'desktop', role: 'admin', requests: [{
    actorAuthType: 'session', actorRole: 'admin', actorUsername: 'admin', gardenId: '7',
    method: 'POST', path: '/api/auth/passkeys/prompt/dismiss',
    requestId: 'passkey-prompt-dismiss-1', statusCode: 200,
  }],
}], { roles: { admin: 'admin' } });
if (records.length !== 1) process.exit(3);
if (records[0].actor_auth_type !== 'session') process.exit(4);
if (records[0].garden_id !== 7) process.exit(5);
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_phase_two_audit_correlation_rejects_request_id_tampering_from_peer_pages() -> None:
    script = """
const { assertPhaseTwoAuditEvents } = require('./scripts/check_complete_journeys_e2e.cjs');
const fixture = { clock: { attention_now_ms: 1783857600000 }, roles: { admin: 'admin' } };
const request = (requestId) => ({
  actorAuthType: 'session', actorRole: 'admin', actorUsername: 'admin', gardenId: 7,
  method: 'POST', path: '/api/weather/check', requestId, statusCode: 200,
});
const event = (id, request_id) => ({
  actor_auth_type: 'session', actor_role: 'admin', actor_username: 'admin', garden_id: 7,
  id, method: 'POST', occurred_at_ms: 1783857600000, path: '/api/weather/check',
  request_id, status_code: 200,
});
const profiles = [
  { profile: 'desktop', role: 'admin', requests: [request('desktop-weather-request-1')] },
  { profile: 'desktop-peer', role: 'admin', requests: [request('peer-weather-request-1')] },
];
assertPhaseTwoAuditEvents(
  { records: [] },
  { records: [event(1, 'desktop-weather-request-1'), event(2, 'peer-weather-request-1')] },
  profiles,
  fixture,
);
try {
  assertPhaseTwoAuditEvents(
    { records: [] },
    { records: [event(1, 'desktop-weather-request-1'), event(2, 'desktop-weather-request-1')] },
    profiles,
    fixture,
  );
  process.exit(3);
} catch (error) {
  if (!/exact browser mutation/.test(String(error.message))) process.exit(4);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_browser_api_recorder_persists_response_request_ids_for_primary_and_peer_pages() -> None:
    script = """
const { createApiRecorder } = require('./scripts/e2e/completeJourneyBrowser.cjs');
const page = () => {
  const handlers = new Map();
  return {
    emit(event, value) { for (const handler of handlers.get(event) || []) handler(value); },
    on(event, handler) { handlers.set(event, [...(handlers.get(event) || []), handler]); },
  };
};
const request = (path) => ({
  headers: () => ({ 'x-garden-id': '7' }), method: () => 'POST', url: () => `http://127.0.0.1${path}`,
});
const response = (value, requestId) => ({
  headers: () => ({ 'x-request-id': requestId }), request: () => value, status: () => 200,
});
const primary = page();
const peer = page();
const recorder = createApiRecorder(primary, {
  authType: 'session', role: 'admin', username: 'admin',
});
recorder.attachPage(peer);
const primaryRequest = request('/api/weather/check');
const peerRequest = request('/api/weather/check');
primary.emit('request', primaryRequest);
peer.emit('request', peerRequest);
primary.emit('response', response(primaryRequest, 'primary-request-id-1'));
peer.emit('response', response(peerRequest, 'peer-request-id-1'));
if (recorder.records.length !== 2) process.exit(3);
if (recorder.records[0].requestId !== 'primary-request-id-1') process.exit(4);
if (recorder.records[1].requestId !== 'peer-request-id-1') process.exit(5);
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_browser_api_recorder_binds_session_and_invitation_garden_context() -> None:
    script = """
const { createApiRecorder } = require('./scripts/e2e/completeJourneyBrowser.cjs');
const handlers = new Map();
const page = {
  emit(event, value) { for (const handler of handlers.get(event) || []) handler(value); },
  on(event, handler) { handlers.set(event, [...(handlers.get(event) || []), handler]); },
};
const request = (path) => ({
  headers: () => ({}), method: () => 'POST', url: () => `http://127.0.0.1${path}`,
});
const response = (value, body) => ({
  headers: () => ({ 'x-request-id': 'request-id-1' }),
  json: async () => body,
  request: () => value,
  status: () => 201,
});
const recorder = createApiRecorder(page, {
  authType: 'session', role: 'admin', username: 'admin',
});
recorder.setGardenId(7);
const authenticated = request('/api/auth/passkeys/42');
page.emit('request', authenticated);
page.emit('response', response(authenticated, {}));
if (recorder.records[0].gardenId !== '7') process.exit(3);
recorder.setGardenId(null);
const invitation = request('/api/auth/invitations/passkey/register/verify');
page.emit('request', invitation);
page.emit('response', response(invitation, { garden_id: 9, token: 'response-secret' }));
recorder.settle().then(() => {
  if (recorder.records[1].gardenId !== '9') process.exit(4);
  const following = request('/api/auth/me/settings');
  page.emit('request', following);
  if (recorder.records[2].gardenId !== '9') process.exit(5);
  if (JSON.stringify(recorder.records).includes('response-secret')) process.exit(6);
}).catch(() => process.exit(7));
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_browser_api_recorder_retains_only_task_revision_evidence() -> None:
    script = """
const { createApiRecorder } = require('./scripts/e2e/completeJourneyBrowser.cjs');
const handlers = new Map();
const page = {
  emit(event, value) { for (const handler of handlers.get(event) || []) handler(value); },
  on(event, handler) { handlers.set(event, [...(handlers.get(event) || []), handler]); },
};
const request = {
  headers: () => ({ authorization: 'Bearer request-secret', 'x-garden-id': '7' }),
  method: () => 'POST',
  postDataJSON: () => ({
    action: 'snooze', expected_updated_at_ms: 10,
    notes: 'request-body-secret', password: 'password-secret',
  }),
  url: () => 'http://127.0.0.1/api/tasks/task-one/action',
};
const response = {
  headers: () => ({ 'set-cookie': 'response-secret', 'x-request-id': 'request-id-1' }),
  json: async () => ({ token: 'response-body-secret', updated_at_ms: 11 }),
  request: () => request,
  status: () => 200,
};
const batchRequest = {
  headers: () => ({ cookie: 'batch-request-secret', 'x-garden-id': '7' }),
  method: () => 'POST',
  postDataJSON: () => ({
    action: 'complete',
    expected_updated_at_ms_by_task_id: { 'task-a': 20, 'task-b': 21 },
    notes: 'batch-body-secret',
    task_ids: ['task-b', 'task-a'],
  }),
  url: () => 'http://127.0.0.1/api/tasks/batch-action',
};
const batchResponse = {
  headers: () => ({ 'x-request-id': 'request-id-2' }),
  json: async () => ({ secret: 'batch-response-secret', updated: 2 }),
  request: () => batchRequest,
  status: () => 200,
};
const recorder = createApiRecorder(page, {
  authType: 'session', role: 'admin', username: 'admin',
});
page.emit('request', request);
page.emit('response', response);
page.emit('request', batchRequest);
page.emit('response', batchResponse);
recorder.settle().then(() => {
  if (recorder.records.length !== 2) process.exit(3);
  const evidence = recorder.records[0].taskAction;
  if (JSON.stringify(evidence) !== JSON.stringify({
    action: 'snooze', expectedUpdatedAtMs: 10, responseUpdatedAtMs: 11,
  })) process.exit(4);
  const batchEvidence = recorder.records[1].taskAction;
  if (JSON.stringify(batchEvidence) !== JSON.stringify({
    action: 'complete',
    expectedRevisions: [
      { expectedUpdatedAtMs: 20, taskId: 'task-a' },
      { expectedUpdatedAtMs: 21, taskId: 'task-b' },
    ],
    responseUpdatedCount: 2,
  })) process.exit(5);
  const retained = JSON.stringify(recorder.records);
  for (const secret of [
    'request-secret', 'request-body-secret', 'password-secret',
    'response-secret', 'response-body-secret', 'batch-request-secret',
    'batch-body-secret', 'batch-response-secret',
  ]) {
    if (retained.includes(secret)) process.exit(6);
  }
}).catch(() => process.exit(7));
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_maintenance_notification_reconciliation_rejects_lifecycle_field_tampering() -> None:
    script = """
const { exactMaintenanceNotification } = require('./scripts/check_complete_journeys_e2e.cjs');
const expected = {
  body: 'body', cleared_at_ms: 4, clear_reason: 'expired', created_at_ms: 1, dismissed: true,
  emailed_at_ms: 3, expires_at_ms: null, garden_id: 7, metadata: {}, notification_subtype: '',
  notification_type: 'task_due', public_id: 'note-1', read_at_ms: 2, row_id: 1, severity: 'normal',
  target_id: 'task-1', target_type: 'task', title: 'title', username: 'admin',
};
exactMaintenanceNotification({ ...expected }, expected);
for (const field of ['dismissed', 'read_at_ms', 'emailed_at_ms', 'cleared_at_ms', 'clear_reason']) {
  const actual = { ...expected, [field]: field === 'dismissed' ? false : 'tampered' };
  try {
    exactMaintenanceNotification(actual, expected);
    process.exit(3);
  } catch (error) {
    if (!String(error.message).includes(field)) process.exit(4);
  }
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_public_manifest_binds_fixture_runtime_lockfiles_and_recomputable_digests() -> None:
    script = """
const {
  auditManifestProjection,
  canonicalProjectionDigests,
  sanitizeManifestEvidence,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const binding = {
  fixture: { sha256: 'a'.repeat(64), size_bytes: 11 },
  lockfiles: {
    frontend_package_lock: { format_version: 3, sha256: 'b'.repeat(64), size_bytes: 12 },
    uv_lock: { format_version: '1', sha256: 'c'.repeat(64), size_bytes: 13 },
  },
  runtime: {
    chromium_launcher: { sha256: 'e'.repeat(64), size_bytes: 15 },
    architecture: 'x64', chromium_executable: {
      resolved_regular_file: true, sha256: 'd'.repeat(64), size_bytes: 14,
    },
    chromium_version: '140.0.0.0', frontend_package_version: '0.1.1', node_version: 'v24.0.0',
    platform: 'linux', playwright_core_version: '1.61.0',
  },
};
const auditState = {
  events: [{ count: 1, method: 'POST', path: '/api/auth/login', status_code: 200 }],
  expected_login_count: 1, expected_phase_one_snapshot_count: 0, total_count: 1,
};
const manifest = sanitizeManifestEvidence({
  evidence_binding: binding, profiles: [], database: {
    audit_projection: auditManifestProjection(auditState),
    safe: true,
  },
});
if (!manifest.evidence_binding
    || manifest.evidence_binding.fixture.sha256 !== binding.fixture.sha256) process.exit(3);
if (JSON.stringify(manifest.canonical_projection_digests)
    !== JSON.stringify(canonicalProjectionDigests(manifest))) process.exit(4);
if (!manifest.evidence_binding.runtime.chromium_executable.resolved_regular_file) process.exit(6);
if (manifest.evidence_binding.runtime.chromium_launcher.sha256 !== 'e'.repeat(64)) process.exit(9);
if (!/^[a-f0-9]{64}$/.test(manifest.canonical_projection_digests.audit_snapshot)) process.exit(7);
const tampered = structuredClone(manifest);
tampered.database.safe = false;
if (tampered.canonical_projection_digests.final_database
    === canonicalProjectionDigests(tampered).final_database) process.exit(5);
const auditTampered = structuredClone(manifest);
auditTampered.database.audit_projection.total_count = 2;
if (auditTampered.canonical_projection_digests.audit_snapshot
    === canonicalProjectionDigests(auditTampered).audit_snapshot) process.exit(8);
try {
  auditManifestProjection({ ...auditState, total_count: 2 });
  process.exit(12);
} catch (error) {
  if (!String(error.message).includes('event histogram')) process.exit(13);
}
try {
  sanitizeManifestEvidence({ database: null, profiles: [], status: 'passed' });
  process.exit(10);
} catch (error) {
  if (!String(error.message).includes('sanitized audit projection')) process.exit(11);
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_sanitized_audit_projection_retains_normalized_route_identity_without_secrets() -> None:
    script = r"""
const {
  auditManifestProjection,
  sanitizeManifestEvidence,
} = require('./scripts/check_complete_journeys_e2e.cjs');
const opaqueRouteId = 'opaque-route-id-0123456789';
const auditState = (path) => ({
  events: [{ count: 1, method: 'POST', path, status_code: 200 }],
  expected_login_count: 0,
  expected_phase_one_snapshot_count: 0,
  total_count: 1,
});
const taskAudit = auditManifestProjection(auditState(`/api/tasks/${opaqueRouteId}/action`));
const task = sanitizeManifestEvidence({
  database: { audit_projection: taskAudit },
  profiles: [],
});
const attentionAudit = auditManifestProjection(
  auditState(`/api/attention/items/${opaqueRouteId}/snooze`),
);
const attention = sanitizeManifestEvidence({
  database: { audit_projection: attentionAudit },
  profiles: [],
});
const assignmentAudit = auditManifestProjection(
  auditState(`/api/plots/${opaqueRouteId}/plants/${opaqueRouteId}`),
);
const assignment = sanitizeManifestEvidence({
  database: { audit_projection: assignmentAudit },
  profiles: [],
});
const telemetryAudit = auditManifestProjection(auditState('/api/client-errors'));
const telemetry = sanitizeManifestEvidence({
  database: { audit_projection: telemetryAudit },
  profiles: [],
});
const inventoryAudit = auditManifestProjection(
  auditState(`/api/inventory/${opaqueRouteId}/transactions`),
);
const procurementAudit = auditManifestProjection(
  auditState(`/api/procurement/${opaqueRouteId}/transition`),
);
const passkeyAudit = auditManifestProjection(auditState('/api/auth/passkeys/42'));
const sessionAudit = auditManifestProjection(
  auditState(`/api/auth/sessions/${opaqueRouteId}`),
);
const userInvitationAudit = auditManifestProjection(
  auditState('/api/auth/user-invitations/42'),
);
const userAudit = auditManifestProjection(auditState('/api/auth/users/42'));
const gardenMemberAudit = auditManifestProjection(
  auditState('/api/gardens/7/members/42'),
);
const containerCollectionAudit = auditManifestProjection(
  auditState('/api/gardens/7/containers'),
);
const containerItemAudit = auditManifestProjection(
  auditState(`/api/gardens/7/containers/${opaqueRouteId}`),
);
const placeholderContainerCollectionAudit = auditManifestProjection(
  auditState('/api/gardens/{garden_id}/containers'),
);
const placeholderContainerItemAudit = auditManifestProjection(
  auditState(`/api/gardens/{garden_id}/containers/${opaqueRouteId}`),
);
const invitationPasskeyOptionsAudit = auditManifestProjection(
  auditState('/api/auth/invitations/passkey/register/options'),
);
const invitationPasskeyVerifyAudit = auditManifestProjection(
  auditState('/api/auth/invitations/passkey/register/verify'),
);
const taskPath = task.database.audit_projection.events[0].path;
if (taskPath !== '/api/tasks/{task_id}/action') process.exit(3);
if (attention.database.audit_projection.events[0].path
    !== '/api/attention/items/{item_id}/snooze') process.exit(4);
if (assignment.database.audit_projection.events[0].path
    !== '/api/plots/{plot_id}/plants/{created_plant_id}') process.exit(8);
if (telemetry.database.audit_projection.events[0].path !== '/api/client-errors') process.exit(9);
if (inventoryAudit.events[0].path !== '/api/inventory/{item_id}/transactions') process.exit(10);
if (procurementAudit.events[0].path !== '/api/procurement/{item_id}/transition') process.exit(11);
if (passkeyAudit.events[0].path !== '/api/auth/passkeys/{passkey_id}') process.exit(12);
if (sessionAudit.events[0].path !== '/api/auth/sessions/{session_id}') process.exit(13);
if (userInvitationAudit.events[0].path
    !== '/api/auth/user-invitations/{invitation_id}') process.exit(14);
if (userAudit.events[0].path !== '/api/auth/users/{user_id}') process.exit(15);
if (gardenMemberAudit.events[0].path
    !== '/api/gardens/{garden_id}/members/{user_id}') process.exit(16);
if (containerCollectionAudit.events[0].path
    !== '/api/gardens/{garden_id}/containers') process.exit(19);
if (containerItemAudit.events[0].path
    !== '/api/gardens/{garden_id}/containers/{plot_id}') process.exit(20);
if (placeholderContainerCollectionAudit.events[0].path
    !== '/api/gardens/{garden_id}/containers') process.exit(23);
if (placeholderContainerItemAudit.events[0].path
    !== '/api/gardens/{garden_id}/containers/{plot_id}') process.exit(24);
if (invitationPasskeyOptionsAudit.events[0].path
    !== '/api/auth/invitations/passkey/register/options') process.exit(17);
if (invitationPasskeyVerifyAudit.events[0].path
    !== '/api/auth/invitations/passkey/register/verify') process.exit(18);
if (task.canonical_projection_digests.audit_snapshot
    === attention.canonical_projection_digests.audit_snapshot) process.exit(5);
if (task.canonical_projection_digests.final_database
    === attention.canonical_projection_digests.final_database) process.exit(6);
const serialized = JSON.stringify([
  task, attention, assignment, telemetry, passkeyAudit, sessionAudit,
  userInvitationAudit, userAudit, gardenMemberAudit,
  containerCollectionAudit, containerItemAudit,
  placeholderContainerCollectionAudit, placeholderContainerItemAudit,
  invitationPasskeyOptionsAudit, invitationPasskeyVerifyAudit,
]);
if (serialized.includes(opaqueRouteId)) process.exit(7);
for (const path of [
  '/api/gardens/not-a-number/containers',
  `/api/gardens/7/containers/${opaqueRouteId}/extra`,
  `/api/gardens/{garden_id}/containers/${opaqueRouteId}/extra`,
]) {
  try {
    auditManifestProjection(auditState(path));
    process.exit(21);
  } catch (error) {
    if (!String(error.message).includes('event path is invalid')) process.exit(22);
  }
}
"""
    result = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, check=False, text=True
    )
    assert result.returncode == 0, result.stderr


def test_chromium_evidence_resolves_and_hashes_the_elf_payload(tmp_path: Path) -> None:
    launcher = tmp_path / "chromium"
    launcher.symlink_to(Path("/proc/self/exe"))
    script = """
const fs = require('node:fs');
const {
  isElfExecutable,
  resolveChromiumExecutable,
} = require('./scripts/check_complete_journeys_e2e.cjs');
// Resolve a known ELF symlink without depending on a system browser installation.
const launcher = process.argv[1];
const resolved = resolveChromiumExecutable(launcher);
if (resolved !== fs.realpathSync.native(process.execPath)) process.exit(3);
if (!isElfExecutable(resolved)) process.exit(4);
const source = require('node:fs').readFileSync('./scripts/check_complete_journeys_e2e.cjs', 'utf8');
if (!source.includes('executablePath: CHROMIUM_EXECUTABLE')) process.exit(5);
if (!source.includes('chromium_launcher: fileBinding')) process.exit(6);
if (!source.includes('chromium_executable: resolvedExecutableBinding')) process.exit(7);
"""
    result = subprocess.run(
        ["node", "-e", script, str(launcher)],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
    )
    assert result.returncode == 0, result.stderr
