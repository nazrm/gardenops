#!/usr/bin/env node
"use strict";

const { execFileSync } = require("node:child_process");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { createStageTimings } = require("./e2e/stageTimings.cjs");

const { assert, assertPageStructure } = require("./e2e/completeJourneyAssertions.cjs");
const {
  assertLoopbackBaseUrl,
  assertBrowserProfileContract,
  assertDiagnosticsClean,
  allowedBrowserOrigins,
  authenticate,
  createApiRecorder,
  createGuardedContext,
  isAllowedUrl,
  redactTokenShapedSecrets,
  sanitizeDiagnostic,
} = require("./e2e/completeJourneyBrowser.cjs");
const { runFoundation } = require("./e2e/journeys/foundation.cjs");
const { runGardenMapPlants } = require("./e2e/journeys/gardenMapPlants.cjs");
const { runDailyAttentionWork } = require("./e2e/journeys/dailyAttentionWork.cjs");
const { runObservationToAction } = require("./e2e/journeys/observationToAction.cjs");
const { runPlanningAndReporting } = require("./e2e/journeys/planningAndReporting.cjs");
const { runIdentityAndRoles } = require("./e2e/journeys/identityAndRoles.cjs");
const { runOfflineAndFailureRecovery } = require("./e2e/journeys/offlineAndFailureRecovery.cjs");
const { runProvidersAndWeather } = require("./e2e/journeys/providersAndWeather.cjs");
const { runAccessibilityAndResponsive } = require("./e2e/journeys/accessibilityAndResponsive.cjs");

const ROOT = path.resolve(__dirname, "..");
const BASE_URL = process.env.BASE_URL || "";
const ARTIFACT_DIR = process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_ARTIFACT_DIR || "";
const FIXTURE_PATH = process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_FIXTURE_PATH || "";
const PHASE = Number(process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_PHASE || "-1");
const THROUGH_PHASE = Number(process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_THROUGH_PHASE || "-1");
const EXPECTED_HEAD = process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_EXPECTED_HEAD || "";
const USERNAME = process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_USERNAME || "";
const PASSWORD = process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_PASSWORD || ""; // push-sanitizer: allow SECRET_ASSIGNMENT - environment lookup only
const PHASE_TWO_ORACLE_PATH = path.join(
  ROOT,
  "scripts",
  "e2e",
  "fixtures",
  "complete_journeys_phase_two_oracle.json",
);
const PHASE_THREE_ORACLE_PATH = path.join(
  ROOT,
  "scripts",
  "e2e",
  "fixtures",
  "complete_journeys_phase_three_oracle.json",
);
const PHASE_FOUR_ORACLE_PATH = path.join(
  ROOT,
  "scripts",
  "e2e",
  "fixtures",
  "complete_journeys_phase_four_oracle.json",
);
const PHASE_FIVE_ORACLE_PATH = path.join(
  ROOT,
  "scripts",
  "e2e",
  "fixtures",
  "complete_journeys_phase_five_oracle.json",
);
const PHASE_SIX_ORACLE_PATH = path.join(
  ROOT,
  "scripts",
  "e2e",
  "fixtures",
  "complete_journeys_phase_six_oracle.json",
);
const PHASE_SEVEN_ORACLE_PATH = path.join(
  ROOT,
  "scripts",
  "e2e",
  "fixtures",
  "complete_journeys_phase_seven_oracle.json",
);
const CHROMIUM_LAUNCHER = fs.existsSync("/usr/bin/chromium-browser")
  ? "/usr/bin/chromium-browser"
  : "/usr/bin/chromium";
const CHROMIUM_EXECUTABLE = resolveChromiumExecutable(CHROMIUM_LAUNCHER);
const PHASE_TWO_PROFILE_ORDER = [
  "admin:desktop",
  "admin:mobile",
  "editor:desktop",
  "editor:mobile",
  "viewer:desktop",
  "viewer:mobile",
];
const PHASE_TWO_READ_ONLY_PERMUTATION_ORDER = [
  "viewer:mobile",
  "admin:desktop",
  "editor:mobile",
  "viewer:desktop",
  "admin:mobile",
  "editor:desktop",
];

function isPhaseTwoReadOnlyProbeMutation(request) {
  return ["DELETE", "PATCH", "POST", "PUT"].includes(request.method)
    && ![
      "/api/auth/login",
      "/api/auth/passkeys/login/options",
      "/api/media/summaries",
    ].includes(request.path);
}
const PHASE_TWO_EDITOR_PASSWORD = "CompleteJourneysEditorE2E!Passphrase2026"; // push-sanitizer: allow SECRET_ASSIGNMENT - fixed disposable fixture
const PHASE_TWO_VIEWER_PASSWORD = "CompleteJourneysViewerE2E!Passphrase2026"; // push-sanitizer: allow SECRET_ASSIGNMENT - fixed disposable fixture
const PHASE_ONE_EXACT_SIDE_EFFECT_TABLES = [
  "garden_map_object_units",
  "provider_daily_usage",
  "shademap_cache",
];
const PHASE_ONE_EXACT_FIXED_SIDE_EFFECT_ACCOUNTING = {
  garden_map_object_units: {
    allow_row_delta: true,
    evidence: "phase_one_snapshot_restore_retires_legacy_unit",
    expected_added: 0,
    expected_identity_added: 0,
    expected_identity_removed: 1,
    expected_identity_updated: 0,
    expected_removed: 1,
  },
  shademap_cache: {
    allow_row_delta: true,
    evidence: "phase_one_no_retired_shade_cache_writes",
    expected_added: 0,
    expected_identity_added: 0,
    expected_identity_removed: 0,
    expected_identity_updated: 0,
    expected_removed: 0,
  },
};
const PHASE_EIGHT_ALLOWED_TABLES = [
  "auth_passkey_challenges",
  "garden_journal_entries",
  "garden_journal_entry_plants",
  "garden_journal_entry_plots",
  "garden_tasks",
  "notification_events",
  "provider_daily_usage",
  "shademap_cache",
];
const PHASE_NINE_LARGE_GARDEN_NAME = "Complete Journeys Scale Large";
const PHASE_NINE_DEVICE_PROFILES = ["desktop", "pixel-7"];
const PHASE_NINE_FOCUS_MATRIX_IDS = [
  "M3", "D1", "D2", "D4", "D5", "P1", "P2", "P4", "R2", "CROSS-01",
];
const PHASE_NINE_MEASURED_RUNS = 7;
const PHASE_NINE_TIMEOUT_MS = 120_000;
const PHASE_NINE_WARMUP_RUNS = 1;
const PHASE_NINE_AUTH_BOOTSTRAP_COUNT = PHASE_NINE_DEVICE_PROFILES.length * 2 + 1;

function phaseSelected(phase) {
  return phase >= PHASE && phase <= THROUGH_PHASE;
}

function expectedSessionUserCounts(fixture, profiles, phaseOneRan) {
  return Object.fromEntries([
    [fixture.roles.admin, profiles.filter((profile) => profile.role === "admin").length],
    [fixture.roles.editor, profiles.filter((profile) => profile.role === "editor").length],
    [fixture.roles.onboarding, phaseOneRan ? 1 : 0],
    [fixture.roles.onboarding_mobile, phaseOneRan ? 1 : 0],
    [fixture.roles.viewer, profiles.filter((profile) => profile.role === "viewer").length],
  ]);
}

function assertRunnerEnvironment() {
  assert(process.env.APP_ENV === "test", "Complete journey E2E requires APP_ENV=test");
  assert(process.env.AUTH_REQUIRED === "true", "Complete journey E2E requires session auth");
  assert(process.env.AUTH_MODE === "session", "Complete journey E2E requires AUTH_MODE=session");
  assert(
    process.env.DATABASE_URL === process.env.GARDENOPS_DISPOSABLE_POSTGRES_URL,
    "Complete journey DATABASE_URL must match the disposable runner URL",
  );
  assertExpectedHead();
  assert(process.env.PYTHON_DOTENV_DISABLED === "1",
    "Complete journey E2E must disable dotenv loading");
  assert(process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_LOCK_VERIFIED === "true",
    "Complete journey E2E requires locked dependency verification");
  assert(process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_FRONTEND_MODE === "production-preview",
    "Complete journey E2E must serve a production frontend preview");
  assert(Object.keys(process.env).every((name) => !name.startsWith("VITE_")),
    "Complete journey E2E forbids inherited Vite environment variables");
  assert(Number.isInteger(PHASE) && PHASE >= 0 && PHASE <= 9, "Invalid phase selection");
  assert(
    Number.isInteger(THROUGH_PHASE) && THROUGH_PHASE >= PHASE && THROUGH_PHASE <= 9,
    "Invalid through-phase selection",
  );
  assertLoopbackBaseUrl(BASE_URL);
  assert(
    process.env.GARDENOPS_VITE_PROXY_TARGET,
    "Complete journey browser contract requires a disposable backend origin",
  );
  const browserOrigins = allowedBrowserOrigins({
    backendUrl: process.env.GARDENOPS_VITE_PROXY_TARGET || "",
    baseUrl: BASE_URL,
    providerUrl: process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_PROVIDER_URL || "",
  });
  assert(browserOrigins.size >= 2,
    "Complete journey browser contract must include distinct frontend and backend origins");
  assert(isAllowedUrl(BASE_URL, browserOrigins), "Complete journey BASE_URL is not in its browser contract");
  assert(fs.existsSync(CHROMIUM_EXECUTABLE), "System Chromium is required");
  assert(process.env.GARDENOPS_LOGS_DIR, "Complete journey backend log directory is required");
  assert(PHASE <= 9 && THROUGH_PHASE <= 9, "Requested phase is not implemented");
}

function assertExpectedHead() {
  assert(/^[0-9a-f]{40}$/.test(EXPECTED_HEAD),
    "Complete journey E2E requires a review-gated expected HEAD");
  const observed = execFileSync("git", ["rev-parse", "--verify", "HEAD"], {
    cwd: ROOT,
    encoding: "utf8",
  }).trim();
  assert(observed === EXPECTED_HEAD,
    `Complete journey review-gated HEAD mismatch: expected ${EXPECTED_HEAD}, found ${observed}`);
  return observed;
}

function assertPrivateFiles() {
  const artifactReal = fs.realpathSync.native(ARTIFACT_DIR);
  const researchReal = fs.realpathSync.native(path.join(ROOT, "research"));
  const relative = path.relative(researchReal, artifactReal);
  assert(relative && !relative.startsWith("..") && !path.isAbsolute(relative), "Unsafe artifact directory");
  const fixtureReal = fs.realpathSync.native(FIXTURE_PATH);
  assert(path.dirname(fixtureReal) === artifactReal, "Fixture JSON must be inside artifact directory");
}

function readJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, "utf8"));
}

function phaseTwoOracle() {
  const oracle = readJson(PHASE_TWO_ORACLE_PATH);
  assert(oracle && typeof oracle === "object" && oracle.schema_version === 1,
    "Phase 2 oracle schema is unsupported");
  assert(oracle.phase_two && typeof oracle.phase_two === "object"
    && oracle.phase_two.fixture && typeof oracle.phase_two.fixture === "object"
    && oracle.phase_two.maintenance && typeof oracle.phase_two.maintenance === "object",
  "Phase 2 oracle contract is incomplete");
  return oracle;
}

function phaseThreeOracle() {
  const oracle = readJson(PHASE_THREE_ORACLE_PATH);
  assert(oracle && typeof oracle === "object" && oracle.schema_version === 2,
    "Phase 3 oracle schema is unsupported");
  assert(oracle.phase_three && typeof oracle.phase_three === "object"
    && oracle.phase_three.fixture && typeof oracle.phase_three.fixture === "object"
    && oracle.phase_three.profile_boundaries
      && typeof oracle.phase_three.profile_boundaries === "object"
    && oracle.phase_three.whole_table_mutation_accounting
      && typeof oracle.phase_three.whole_table_mutation_accounting === "object",
  "Phase 3 oracle contract is incomplete");
  return oracle;
}

function phaseFourOracle() {
  const oracle = readJson(PHASE_FOUR_ORACLE_PATH);
  assert(oracle && typeof oracle === "object" && oracle.schema_version === 1,
    "Phase 4 oracle schema is unsupported");
  assert(oracle.phase_four && typeof oracle.phase_four === "object"
    && oracle.phase_four.fixture && typeof oracle.phase_four.fixture === "object"
    && oracle.phase_four.database_boundaries
      && typeof oracle.phase_four.database_boundaries === "object"
    && oracle.phase_four.support && typeof oracle.phase_four.support === "object",
  "Phase 4 oracle contract is incomplete");
  return oracle;
}

function phaseFiveOracle() {
  const oracle = readJson(PHASE_FIVE_ORACLE_PATH);
  assert(oracle && typeof oracle === "object" && oracle.schema_version === 2,
    "Phase 5 oracle schema is unsupported");
  assert(oracle.phase_five && typeof oracle.phase_five === "object"
    && oracle.phase_five.fixture && typeof oracle.phase_five.fixture === "object"
    && oracle.phase_five.database_boundaries
      && typeof oracle.phase_five.database_boundaries === "object"
    && oracle.phase_five.auth_state && typeof oracle.phase_five.auth_state === "object"
    && oracle.phase_five.challenge_projection
      && typeof oracle.phase_five.challenge_projection === "object"
    && oracle.phase_five.audit_scope && typeof oracle.phase_five.audit_scope === "object"
    && oracle.phase_five.support && typeof oracle.phase_five.support === "object",
  "Phase 5 oracle contract is incomplete");
  return oracle;
}

function phaseSixOracle() {
  const oracle = readJson(PHASE_SIX_ORACLE_PATH);
  assert(oracle && typeof oracle === "object" && oracle.schema_version === 1,
    "Phase 6 oracle schema is unsupported");
  assert(oracle.phase_six && typeof oracle.phase_six === "object"
    && Array.isArray(oracle.phase_six.profile_order) && oracle.phase_six.profile_order.length > 0
    && oracle.phase_six.fixture && typeof oracle.phase_six.fixture === "object"
    && oracle.phase_six.audit_contract
      && typeof oracle.phase_six.audit_contract === "object"
    && oracle.phase_six.browser_contract
      && typeof oracle.phase_six.browser_contract === "object"
    && oracle.phase_six.read_side_effects
      && typeof oracle.phase_six.read_side_effects === "object"
    && oracle.phase_six.database_boundaries
      && typeof oracle.phase_six.database_boundaries === "object"
    && oracle.phase_six.support && typeof oracle.phase_six.support === "object",
  "Phase 6 oracle contract is incomplete");
  return oracle;
}

function phaseSevenOracle() {
  const oracle = readJson(PHASE_SEVEN_ORACLE_PATH);
  assert(oracle && typeof oracle === "object" && oracle.schema_version === 1,
    "Phase 7 oracle schema is unsupported");
  assert(oracle.phase_seven && typeof oracle.phase_seven === "object"
    && oracle.phase_seven.fixture && typeof oracle.phase_seven.fixture === "object"
    && oracle.phase_seven.browser_contract && typeof oracle.phase_seven.browser_contract === "object"
    && oracle.phase_seven.database_boundaries
      && typeof oracle.phase_seven.database_boundaries === "object"
    && oracle.phase_seven.support && typeof oracle.phase_seven.support === "object",
  "Phase 7 oracle contract is incomplete");
  return oracle;
}

function assertPhaseFiveFixtureOracleBinding(fixture, oracle) {
  const binding = fixture?.phase_five?.oracle;
  assert(binding && typeof binding === "object", "Phase 5 fixture oracle binding is missing");
  assert(binding.path === "scripts/e2e/fixtures/complete_journeys_phase_five_oracle.json",
    "Phase 5 fixture oracle path is invalid");
  assert(binding.schema_version === oracle.schema_version,
    "Phase 5 fixture oracle schema binding drifted");
  assert(binding.sha256 === sha256File(PHASE_FIVE_ORACLE_PATH),
    "Phase 5 fixture oracle digest drifted");
  assert(canonicalJson({
    invitee_username: fixture.phase_five.invitee_username,
    viewer_invitee_username: fixture.phase_five.viewer_invitee_username,
    passkey_nickname: fixture.phase_five.passkey_nickname,
    passkey_renamed_nickname: fixture.phase_five.passkey_renamed_nickname,
    settings_pattern: fixture.phase_five.settings_pattern,
    settings_label: fixture.phase_five.settings_label,
    settings_description: fixture.phase_five.settings_description,
  }) === canonicalJson(oracle.phase_five.fixture),
  "Phase 5 fixture diverged from the independent oracle");
  assert(canonicalJson(fixture.phase_five.support) === canonicalJson(oracle.phase_five.support),
    "Phase 5 support matrix diverged from the independent oracle");
  return { oracle_binding_exact: true, oracle_sha256: binding.sha256 };
}

function assertPhaseSixFixtureOracleBinding(fixture, oracle) {
  const binding = fixture?.phase_six?.oracle;
  assert(binding && typeof binding === "object", "Phase 6 fixture oracle binding is missing");
  assert(binding.path === "scripts/e2e/fixtures/complete_journeys_phase_six_oracle.json",
    "Phase 6 fixture oracle path is invalid");
  assert(binding.schema_version === oracle.schema_version,
    "Phase 6 fixture oracle schema binding drifted");
  assert(binding.sha256 === sha256File(PHASE_SIX_ORACLE_PATH),
    "Phase 6 fixture oracle digest drifted");
  assert(canonicalJson(fixture.phase_six.fixture) === canonicalJson(oracle.phase_six.fixture),
    "Phase 6 fixture diverged from the independent oracle");
  assert(canonicalJson(fixture.phase_six.support) === canonicalJson(oracle.phase_six.support),
    "Phase 6 support matrix diverged from the independent oracle");
  return { oracle_binding_exact: true, oracle_sha256: binding.sha256 };
}

function assertPhaseSevenFixtureOracleBinding(fixture, oracle) {
  const binding = fixture?.phase_seven?.oracle;
  assert(binding && typeof binding === "object", "Phase 7 fixture oracle binding is missing");
  assert(binding.path === "scripts/e2e/fixtures/complete_journeys_phase_seven_oracle.json",
    "Phase 7 fixture oracle path is invalid");
  assert(binding.schema_version === oracle.schema_version,
    "Phase 7 fixture oracle schema binding drifted");
  assert(binding.sha256 === sha256File(PHASE_SEVEN_ORACLE_PATH),
    "Phase 7 fixture oracle digest drifted");
  assert(canonicalJson(fixture.phase_seven.fixture) === canonicalJson(oracle.phase_seven.fixture),
    "Phase 7 fixture diverged from the independent oracle");
  assert(canonicalJson(fixture.phase_seven.support) === canonicalJson(oracle.phase_seven.support),
    "Phase 7 support matrix diverged from the independent oracle");
  return { oracle_binding_exact: true, oracle_sha256: binding.sha256 };
}

function assertPhaseSixProfileEvidence(profiles, oracle = phaseSixOracle()) {
  const expectedProfiles = oracle.phase_six.profile_order;
  assert(Array.isArray(profiles) && profiles.length === expectedProfiles.length,
    "Phase 6 browser profile count drifted");
  assert(Array.isArray(expectedProfiles) && expectedProfiles.length > 0,
    "Phase 6 browser profile order is missing");
  assert(canonicalJson(profiles.map((profile) => `${profile.role}:${profile.profile}`))
    === canonicalJson(expectedProfiles),
    "Phase 6 browser profile order drifted");
  for (const profile of profiles) {
    const checks = profile.checks || {};
    assert(checks.lost_ack_route_fetch === true && checks.independent_postcondition === true,
      "Phase 6 lost-ack evidence is incomplete");
    assert(checks.reconnect_count >= oracle.phase_six.browser_contract.minimum_reconnect_count,
      "Phase 6 repeated reconnect evidence is incomplete");
    assert(canonicalJson(checks.failed_families_visible)
      === canonicalJson(oracle.phase_six.browser_contract.failed_families),
    "Phase 6 failed-family evidence drifted");
    assert(canonicalJson(checks.injected_terminal_fixture_statuses)
      === canonicalJson(oracle.phase_six.browser_contract.terminal_statuses),
    "Phase 6 terminal recovery evidence drifted");
    assert(checks.garden_isolation === true && checks.account_queue_cleared_on_logout === true,
      "Phase 6 garden/account isolation evidence is incomplete");
    assert(checks.retry_as_new_identity_renewed === true,
      "Phase 6 terminal retry did not renew its operation identity");
    assert(checks.retry_as_new_replacement_count
      === oracle.phase_six.browser_contract.retry_as_new_replacement_count,
      "Phase 6 explicit retry-as-new replacement count drifted");
    assert(checks.failed_recovery_collapsed_by_default === true,
      "Phase 6 failed-work recovery did not preserve access to the surrounding app");
    assert(/^[0-9a-f-]{36}$/.test(checks.operation_id || ""),
      "Phase 6 manifest operation ID is invalid");
  }
  return {
    account_isolation: true,
    profile_count: profiles.length,
    failed_family_count: oracle.phase_six.browser_contract.failed_families.length,
    garden_isolation: true,
    lost_ack_real_backend_delivery: true,
    reconnect_count: Math.min(...profiles.map((profile) => profile.checks.reconnect_count)),
    replay_delivery_count: Math.min(...profiles.map((profile) => profile.checks.replay_delivery_count)),
    terminal_recovery: true,
  };
}

function assertPhaseSevenProfileEvidence(profiles, oracle = phaseSevenOracle()) {
  const expected = oracle.phase_seven.profile_order;
  const observed = profiles.map((profile) => `${profile.role}:${profile.profile}`);
  assert(canonicalJson(observed) === canonicalJson(expected),
    `Phase 7 browser profile order drifted: ${observed.join(", ")}`);
  const adminDesktop = profiles.find((profile) => profile.role === "admin" && profile.profile === "desktop");
  const adminMobile = profiles.find((profile) => profile.role === "admin" && profile.profile === "mobile");
  const editor = profiles.find((profile) => profile.role === "editor" && profile.profile === "desktop");
  const viewer = profiles.find((profile) => profile.role === "viewer" && profile.profile === "desktop");
  assert(adminDesktop?.checks?.chat_success?.success === true
    && adminDesktop?.checks?.chat_quota?.recoverable === true
    && adminDesktop?.checks?.weather?.stale_forecast_visible === true
    && adminDesktop?.checks?.weather?.stale_refresh_non_authoritative === true,
  "Phase 7 administrator desktop provider matrix is incomplete");
  assert(adminDesktop?.checks?.provider_settings?.managed_secret_metadata_redacted === true
    && adminDesktop?.checks?.provider_settings?.reauthentication_enforced === true
    && adminDesktop?.checks?.provider_settings?.cleanup_persisted === true,
  "Phase 7 administrator desktop provider-settings proof is incomplete");
  assert(adminMobile?.checks?.chat_success?.success === true
    && adminMobile?.checks?.provider_settings?.mobile_surface_reachable === true
    && adminMobile?.checks?.provider_settings?.refresh_preserved_redacted_summary === true,
  "Phase 7 administrator mobile proof is incomplete");
  assert(editor?.checks?.chat_success?.success === true
    && editor?.checks?.provider_settings?.ui_hidden === true
    && editor?.checks?.provider_settings?.api_read_denied === true
    && editor?.checks?.provider_settings?.api_write_denied === true,
  "Phase 7 editor chat or provider-settings boundary is incomplete");
  assert(viewer?.checks?.chat_success?.success === true
    && viewer?.checks?.provider_settings?.ui_hidden === true
    && viewer?.checks?.provider_settings?.api_read_denied === true
    && viewer?.checks?.provider_settings?.api_write_denied === true,
  "Phase 7 viewer chat or provider-settings boundary is incomplete");
  assert(profiles.every((profile) => profile.checks?.provider_fixture_redacted === true
    && profile.checks?.browser_diagnostics === true),
  "Phase 7 fixture redaction or browser diagnostics proof is incomplete");
  return { profile_matrix_enforced: true, profile_order: observed };
}

function assertPhaseEightProfileEvidence(profiles) {
  const expected = [
    "admin:tablet",
    "admin:desktop",
    "admin:mobile",
    "admin:desktop-reduced-motion",
    "admin:mobile-reduced-motion",
    "admin:desktop-reflow-200",
    "viewer:desktop",
    "viewer:mobile",
  ];
  const observed = profiles.map((profile) => `${profile.role}:${profile.profile}`);
  assert(canonicalJson(observed) === canonicalJson(expected),
    `Phase 8 browser profile order drifted: ${observed.join(", ")}`);
  const byProfile = new Map(profiles.map((profile) => [`${profile.role}:${profile.profile}`, profile]));
  const adminDesktop = byProfile.get("admin:desktop");
  const adminMobile = byProfile.get("admin:mobile");
  const adminTablet = byProfile.get("admin:tablet");
  const reducedDesktop = byProfile.get("admin:desktop-reduced-motion");
  const reducedMobile = byProfile.get("admin:mobile-reduced-motion");
  const reflow = byProfile.get("admin:desktop-reflow-200");
  const viewerDesktop = byProfile.get("viewer:desktop");
  const viewerMobile = byProfile.get("viewer:mobile");
  assert(adminDesktop?.checks?.map_populated === true
    && adminDesktop?.checks?.today_disclosure === true
    && adminDesktop?.checks?.task_completion_validation === true
    && adminDesktop?.checks?.notifications_keyboard === true
    && adminDesktop?.checks?.notifications_focus_return === true,
  "Phase 8 desktop keyboard and dialog proof is incomplete");
  assert(adminMobile?.checks?.map_populated === true
    && adminMobile?.checks?.today_focus_return === true
    && Array.isArray(adminMobile?.touch_targets) && adminMobile.touch_targets.length >= 2,
  "Phase 8 mobile responsive and touch proof is incomplete");
  assert(adminTablet?.checks?.map_populated === true
    && adminTablet?.checks?.task_completion_validation === true
    && adminTablet?.browser_profile?.user_agent_contract === "ipad-gen-7",
  "Phase 8 tablet proof is incomplete");
  assert(reducedDesktop?.checks?.today_disclosure === true
    && reducedDesktop?.browser_profile?.prefers_reduced_motion === true,
  "Phase 8 desktop reduced-motion proof is incomplete");
  assert(reducedMobile?.checks?.today_disclosure === true
    && reducedMobile?.browser_profile?.prefers_reduced_motion === true,
  "Phase 8 mobile reduced-motion proof is incomplete");
  assert(reflow?.checks?.map_populated === true
    && reflow?.browser_profile?.user_agent_contract === "desktop-reflow-equivalent-200",
  "Phase 8 200% reflow-equivalent proof is incomplete");
  assert([viewerDesktop, viewerMobile].every((viewer) => (
    viewer?.checks?.viewer_read_only === true
    && viewer?.checks?.viewer_direct_task_write_denied === true
    && viewer?.checks?.viewer_readable_tasks === true
  )), "Phase 8 viewer read-only proof is incomplete");
  assert(profiles.every((profile) => (
    profile.checks?.browser_diagnostics === true
    && Array.isArray(profile.axe)
    && profile.axe.length > 0
    && profile.axe.every((scan) => scan.violations.every((violation) => (
      violation.impact !== "critical" && violation.impact !== "serious"
    )))
  )), "Phase 8 axe or browser-diagnostic proof is incomplete");
  return { profile_matrix_enforced: true, profile_order: observed };
}

function assertPhaseEightAuditState(initial, final, profiles) {
  const initialRecords = initial?.audit_state?.records;
  const finalRecords = final?.audit_state?.records;
  assert(Array.isArray(initialRecords) && Array.isArray(finalRecords),
    "Phase 8 audit state is missing");
  assert(canonicalJson(finalRecords.slice(0, initialRecords.length)) === canonicalJson(initialRecords),
    "Phase 8 changed an existing audit event");
  const auditablePaths = new Set([
    "/api/auth/login",
    "/api/auth/passkeys/login/options",
    "/api/auth/passkeys/prompt/dismiss",
  ]);
  const expected = profiles.flatMap((profile) => (profile.requests || []).filter((request) => (
    request.method === "POST"
    && (auditablePaths.has(request.path) || /^\/api\/tasks\/[^/]+\/action$/.test(request.path))
  ))).map((request) => ({
    method: request.method,
    path: request.path,
    request_id: request.requestId,
    status_code: request.statusCode,
  }));
  const unmatched = [...expected];
  for (const record of finalRecords.slice(initialRecords.length)) {
    const index = unmatched.findIndex((request) => (
      request.method === record.method
      && request.path === record.path
      && request.request_id === record.request_id
      && request.status_code === record.status_code
    ));
    assert(index >= 0,
      `Phase 8 audit event is not bound to a recorded browser request: ${canonicalJson(record)}`);
    unmatched.splice(index, 1);
  }
  assert(unmatched.length === 0,
    `Phase 8 recorded mutation lacks an audit event: ${canonicalJson(unmatched)}`);
  return { audit_events_bound_to_requests: true, audit_event_count: expected.length };
}

function assertPhaseEightAuthState(initial, final, profiles) {
  const before = initial?.phase_five_state;
  const after = final?.phase_five_state;
  assert(before && after, "Phase 8 auth state is missing");
  const logins = profiles.flatMap((profile) => (profile.requests || []).filter((request) => (
    request.method === "POST" && request.path === "/api/auth/login" && request.statusCode === 200
  )));
  const expectedCategories = logins.map((request) => {
    const profile = profiles.find((candidate) => (candidate.requests || []).includes(request));
    assert(profile && ["admin", "viewer"].includes(profile.role),
      "Phase 8 login request has an unsupported role");
    return `fixture_${profile.role}`;
  }).sort();
  const userDelta = exactProjectionDelta(
    before.auth_users_projection,
    after.auth_users_projection,
    "Phase 8 auth user",
  );
  assert(userDelta.added.length === 0 && userDelta.removed.length === 0,
    "Phase 8 added or removed an auth user");
  const updatedCategories = userDelta.updated.map(({ after: row }) => row.category).sort();
  assert(canonicalJson(updatedCategories) === canonicalJson([...new Set(expectedCategories)].sort()),
    "Phase 8 changed an unexpected auth user");
  for (const { before: previous, after: current } of userDelta.updated) {
    const stablePrevious = { ...previous };
    const stableCurrent = { ...current };
    delete stablePrevious.last_login_at;
    delete stablePrevious.passkey_prompt_dismissed_until_ms;
    delete stableCurrent.last_login_at;
    delete stableCurrent.passkey_prompt_dismissed_until_ms;
    assert(canonicalJson(stablePrevious) === canonicalJson(stableCurrent)
      && current.last_login_at !== null
      && current.passkey_prompt_dismissed_until_ms > 0,
    "Phase 8 changed auth user state beyond login and passkey prompt dismissal");
  }
  const sessionDelta = exactProjectionDelta(
    before.auth_sessions_projection,
    after.auth_sessions_projection,
    "Phase 8 auth session",
  );
  assert(sessionDelta.removed.length === 0 && sessionDelta.updated.length === 0
    && canonicalJson(sessionDelta.added.map((row) => row.category).sort())
      === canonicalJson(expectedCategories),
  "Phase 8 sessions diverged from successful browser logins");
  const challenge = assertPhaseOneChallengeProjection(
    before, after, profiles, "Phase 8", { allowExpiredRemovals: true },
  );
  assert(challenge.retained_count === challenge.browser_challenge_start_count,
    "Phase 8 passkey challenges were not retained exactly for browser starts");
  return {
    auth_sessions_exact: true,
    auth_users_exact: true,
    passkey_challenge_projection: challenge,
  };
}

function assertPhaseEightTaskCompletion(initial, final, fixture) {
  const taskId = fixture?.phase_eight?.completion_validation_task?.public_id;
  assert(typeof taskId === "string" && taskId, "Phase 8 grouped task fixture is missing");
  const beforeTask = initial?.phase_eight_state?.completion_validation_task;
  const afterTask = final?.phase_eight_state?.completion_validation_task;
  assert(beforeTask?.public_id === taskId && afterTask?.public_id === taskId,
    "Phase 8 task projection is missing the grouped fixture");
  assert(beforeTask.status === "pending"
    && beforeTask.completed_at_ms === null
    && beforeTask.completed_by_username === null
    && beforeTask.plant_ids.length === 2
    && beforeTask.plot_ids.length === 1,
  "Phase 8 grouped completion did not start with two plants in one plot");
  assert(afterTask.status === "completed"
    && afterTask.completed_by_username === fixture.roles.admin
    && Number.isSafeInteger(afterTask.completed_at_ms)
    && afterTask.completed_at_ms > 0
    && afterTask.updated_at_ms > beforeTask.updated_at_ms
    && canonicalJson(afterTask.plant_ids) === canonicalJson(beforeTask.plant_ids)
    && canonicalJson(afterTask.plot_ids) === canonicalJson(beforeTask.plot_ids),
  "Phase 8 grouped completion did not persist the expected task state");
  const beforeJournals = initial?.phase_eight_state?.journal || [];
  const afterJournals = final?.phase_eight_state?.journal || [];
  const beforeJournalIds = new Set(beforeJournals.map((entry) => entry.public_id));
  const addedJournals = afterJournals.filter((entry) => !beforeJournalIds.has(entry.public_id));
  assert(addedJournals.length === 1, "Phase 8 completion did not add exactly one journal entry");
  const journal = addedJournals[0];
  assert(journal.actor_username === fixture.roles.admin
    && journal.event_type === "fertilized"
    && journal.garden_id === fixture.gardens.alpha.id
    && journal.occurred_on === fixture.clock.attention_date
    && journal.metadata?.source === "task_completion"
    && journal.metadata?.source_task_id === taskId
    && journal.metadata?.source_task_type === "fertilize"
    && canonicalJson(journal.plant_ids) === canonicalJson(beforeTask.plant_ids)
    && canonicalJson(journal.plot_ids) === canonicalJson(beforeTask.plot_ids),
  "Phase 8 completion journal did not match the selected task");
  return { grouped_task_completion_exact: true, completion_journal_exact: true };
}

function assertPhaseEightNotificationClear(initial, final, fixture, phaseTwoRan) {
  const before = initial?.phase_eight_state?.task_notifications;
  const after = final?.phase_eight_state?.task_notifications;
  assert(Array.isArray(before) && Array.isArray(after),
    "Phase 8 task notification projection is missing");
  const expectedRecipients = phaseTwoRan
    ? [fixture.roles.admin, fixture.roles.editor, fixture.roles.viewer].sort()
    : [];
  assert(before.length === expectedRecipients.length && after.length === before.length
    && canonicalJson(before.map((row) => row.recipient_username).sort())
      === canonicalJson(expectedRecipients),
  "Phase 8 task notification fixture has unexpected recipients");
  const afterById = new Map(after.map((row) => [row.public_id, row]));
  assert(afterById.size === after.length, "Phase 8 task notification identities are duplicated");
  for (const row of before) {
    const current = afterById.get(row.public_id);
    assert(typeof row.public_id === "string" && row.public_id
      && typeof row.stable_digest === "string" && /^[a-f0-9]{64}$/.test(row.stable_digest)
      && row.garden_id === fixture.gardens.alpha.id
      && row.notification_type === "task_due"
      && row.target_type === "task"
      && row.target_id === fixture.phase_eight.completion_validation_task.public_id
      && row.dismissed === 0
      && row.cleared_at_ms === null && row.clear_reason === null
      && current?.stable_digest === row.stable_digest
      && current.recipient_username === row.recipient_username
      && current.garden_id === row.garden_id
      && current.notification_type === row.notification_type
      && current.target_type === row.target_type
      && current.target_id === row.target_id
      && current.dismissed === row.dismissed
      && Number.isSafeInteger(current.cleared_at_ms)
      && current.cleared_at_ms > 0
      && current.clear_reason === "completed",
    "Phase 8 changed a task notification beyond the expected completion clear");
  }
  return {
    cleared_count: before.length,
    updated_identity_digests: before.map((row) => sha256(canonicalJson({
      public_id: row.public_id,
    }))).sort(),
  };
}

function assertPhaseEightDatabaseState(initial, final, profiles, fixture, phaseTwoRan = false) {
  assert(initial && final, "Phase 8 database state is missing");
  const initialDomainTables = { ...initial.domain_tables };
  const finalDomainTables = { ...final.domain_tables };
  const allowedTables = new Set(PHASE_EIGHT_ALLOWED_TABLES);
  assertWholeTableProjectionCoverage(initialDomainTables, finalDomainTables, allowedTables);
  for (const table of allowedTables) {
    delete initialDomainTables[table];
    delete finalDomainTables[table];
  }
  assert(canonicalJson(initialDomainTables) === canonicalJson(finalDomainTables),
    "Phase 8 accessibility journey changed durable domain data");
  const tableDelta = (table) => stableRowIdentityDelta(
    initial.domain_tables[table].row_projections,
    final.domain_tables[table].row_projections,
  );
  const taskDelta = tableDelta("garden_tasks");
  const notificationClear = assertPhaseEightNotificationClear(
    initial, final, fixture, phaseTwoRan,
  );
  const notificationDelta = tableDelta("notification_events");
  assert(notificationDelta.added.length === 0 && notificationDelta.removed.length === 0
    && canonicalJson(notificationDelta.updated.map((row) => row.identity_digest).sort())
      === canonicalJson(notificationClear.updated_identity_digests),
  "Phase 8 cleared notifications outside the completed task");
  const expectedTaskIdentity = sha256(canonicalJson({
    public_id: fixture.phase_eight.completion_validation_task.public_id,
  }));
  assert(taskDelta.added.length === 0 && taskDelta.removed.length === 0
    && canonicalJson(taskDelta.updated.map((row) => row.identity_digest))
      === canonicalJson([expectedTaskIdentity]),
  "Phase 8 changed the wrong garden task row");
  for (const [table, added] of [
    ["garden_journal_entries", 1],
    ["garden_journal_entry_plants", 2],
    ["garden_journal_entry_plots", 1],
    ["provider_daily_usage", 0],
    ["shademap_cache", 0],
  ]) {
    const delta = tableDelta(table);
    assert(delta.added.length === added && delta.removed.length === 0 && delta.updated.length === 0,
      `Phase 8 ${table} read or completion delta was unexpected`);
  }
  return {
    domain_state_unchanged: true,
    task_notification_clear: notificationClear,
    ...assertPhaseEightAuthState(initial, final, profiles),
    ...assertPhaseEightAuditState(initial, final, profiles),
    ...assertPhaseEightTaskCompletion(initial, final, fixture),
  };
}

function assertPhaseNineAuthState(before, after, fixture) {
  assert(before?.auth_state && after?.auth_state,
    "Phase 9 auth state boundaries are missing");
  const beforeAuth = before.auth_state;
  const afterAuth = after.auth_state;
  const expectedSessionUserCounts = { ...beforeAuth.session_user_counts };
  expectedSessionUserCounts[fixture.roles.admin] = (
    expectedSessionUserCounts[fixture.roles.admin] ?? 0
  ) + PHASE_NINE_AUTH_BOOTSTRAP_COUNT;
  assert(
    canonicalJson(afterAuth.session_user_counts) === canonicalJson(expectedSessionUserCounts),
    "Phase 9 performance bootstrap created unexpected user sessions",
  );
  assert(afterAuth.admin_session_count
    === beforeAuth.admin_session_count + PHASE_NINE_AUTH_BOOTSTRAP_COUNT,
  "Phase 9 performance bootstrap did not create one administrator session per probe");
  assert(afterAuth.invalid_session_count === 0,
    "Phase 9 performance bootstrap created an invalid session");
  assert(afterAuth.admin_last_login_at !== null,
    "Phase 9 performance bootstrap did not persist an administrator login timestamp");
  assert(after.audit_state.expected_login_count
    === before.audit_state.expected_login_count + PHASE_NINE_AUTH_BOOTSTRAP_COUNT,
  "Phase 9 performance bootstrap audit did not record one successful login per probe");
  const expectedPromptDismissals = [...new Set([
    ...beforeAuth.passkey_prompt_dismissed_usernames,
    fixture.roles.admin,
  ])].sort();
  assert(
    canonicalJson(afterAuth.passkey_prompt_dismissed_usernames) === canonicalJson(expectedPromptDismissals),
    "Phase 9 performance bootstrap did not record the expected passkey prompt dismissal",
  );
  return {
    administrator_sessions_added: PHASE_NINE_AUTH_BOOTSTRAP_COUNT,
    successful_logins_added: PHASE_NINE_AUTH_BOOTSTRAP_COUNT,
  };
}

function assertPhaseEightWholeTableMutationAccounting(initial, final, fixture, evidence) {
  const taskId = fixture?.phase_eight?.completion_validation_task?.public_id;
  assert(typeof taskId === "string" && taskId, "Phase 8 grouped task fixture is missing");
  const passkeyStarts = evidence?.passkey_challenge_projection?.retained_count;
  assert(Number.isSafeInteger(passkeyStarts) && passkeyStarts >= 0,
    "Phase 8 passkey challenge accounting is missing");
  const expiredChallenges = evidence.passkey_challenge_projection.expired_removed_identity_digests;
  assert(Array.isArray(expiredChallenges)
    && expiredChallenges.every((digest) => /^[a-f0-9]{64}$/.test(digest)),
  "Phase 8 expired passkey challenge identities are missing");
  const taskIdentity = sha256(canonicalJson({ public_id: taskId }));
  const notificationClear = evidence?.task_notification_clear;
  assert(Number.isSafeInteger(notificationClear?.cleared_count)
    && Array.isArray(notificationClear.updated_identity_digests)
    && notificationClear.updated_identity_digests.length === notificationClear.cleared_count,
  "Phase 8 task notification accounting is missing");
  const accounting = {
    auth_passkey_challenges: {
      allow_row_delta: true,
      evidence: "phase_eight_browser_passkey_option_starts",
      expected_added: passkeyStarts,
      expected_identity_added: passkeyStarts,
      expected_identity_removed: expiredChallenges.length,
      expected_identity_updated: 0,
      expected_removed: expiredChallenges.length,
      expected_removed_identity_digests: expiredChallenges,
    },
    garden_journal_entries: {
      allow_row_delta: true,
      evidence: "phase_eight_grouped_fertilize_completion",
      expected_added: 1,
      expected_identity_added: 1,
      expected_identity_removed: 0,
      expected_identity_updated: 0,
      expected_removed: 0,
    },
    garden_journal_entry_plants: {
      allow_row_delta: true,
      evidence: "phase_eight_grouped_fertilize_completion",
      expected_added: 2,
      expected_identity_added: 2,
      expected_identity_removed: 0,
      expected_identity_updated: 0,
      expected_removed: 0,
    },
    garden_journal_entry_plots: {
      allow_row_delta: true,
      evidence: "phase_eight_grouped_fertilize_completion",
      expected_added: 1,
      expected_identity_added: 1,
      expected_identity_removed: 0,
      expected_identity_updated: 0,
      expected_removed: 0,
    },
    garden_tasks: {
      allow_row_delta: true,
      evidence: "phase_eight_grouped_fertilize_completion",
      expected_added: 1,
      expected_identity_added: 0,
      expected_identity_removed: 0,
      expected_identity_updated: 1,
      expected_removed: 1,
      expected_updated_identity_digests: [taskIdentity],
    },
    notification_events: {
      allow_row_delta: true,
      evidence: "phase_eight_completed_task_notification_clear",
      expected_added: notificationClear.cleared_count,
      expected_identity_added: 0,
      expected_identity_removed: 0,
      expected_identity_updated: notificationClear.cleared_count,
      expected_removed: notificationClear.cleared_count,
      expected_updated_identity_digests: notificationClear.updated_identity_digests,
    },
    provider_daily_usage: {
      allow_row_delta: true,
      evidence: "phase_eight_no_provider_calls",
      expected_added: 0,
      expected_identity_added: 0,
      expected_identity_removed: 0,
      expected_identity_updated: 0,
      expected_removed: 0,
    },
    shademap_cache: {
      allow_row_delta: true,
      evidence: "phase_eight_no_retired_shade_cache_writes",
      expected_added: 0,
      expected_identity_added: 0,
      expected_identity_removed: 0,
      expected_identity_updated: 0,
      expected_removed: 0,
    },
  };
  return assertWholeTableMutationAccounting(
    initial.domain_tables,
    final.domain_tables,
    new Set(PHASE_EIGHT_ALLOWED_TABLES),
    accounting,
  );
}

function assertPhaseSevenDatabaseState(initial, final, fixture) {
  assert(initial && final, "Phase 7 database state is missing");
  assert(initial.alpha?.weather && final.alpha?.weather,
    "Phase 7 stale-weather fixture was not prepared");
  assert(canonicalJson(initial.beta) === canonicalJson(final.beta),
    "Phase 7 changed the non-selected garden state");

  assert(canonicalJson(initial.alpha?.weather) === canonicalJson(final.alpha?.weather),
    "Phase 7 stale weather refresh changed the degraded forecast cache");
  const usage = final.provider_usage || [];
  assert(Array.isArray(initial.provider_usage) && initial.provider_usage.length === 0,
    "Phase 7 provider budget fixture did not start empty");
  const usageByScope = new Map(usage.map((row) => [
    `${row.scope_type}:${row.scope_type === "garden" ? row.scope_id : row.scope_username}`,
    row,
  ]));
  const expectedUsage = new Map([
    [`garden:${fixture.gardens.alpha.id}`, 5],
    [`user:${fixture.roles.admin}`, 3],
    [`user:${fixture.roles.editor}`, 1],
    [`user:${fixture.roles.viewer}`, 1],
  ]);
  assert(usageByScope.size === expectedUsage.size
    && [...expectedUsage].every(([scope, requestCount]) => {
      const row = usageByScope.get(scope);
      return row?.feature === "ai-garden-chat" && row.request_count === requestCount;
    }), "Phase 7 provider budget usage did not match the authenticated role journeys");
  const providerSettings = final.provider_settings;
  const expectedProviderSettings = phaseSevenOracle().phase_seven.database_boundaries.provider_settings;
  assert(providerSettings && expectedProviderSettings,
    "Phase 7 provider settings database boundary is missing");
  assert(canonicalJson(initial.provider_settings) === canonicalJson({
    database_secrets: [],
    database_settings: [],
  }), "Phase 7 provider settings baseline was not empty");
  assert(canonicalJson(providerSettings) === canonicalJson(expectedProviderSettings),
    "Phase 7 provider settings final database state drifted");
  return {
    provider_settings_secret_cleanup: true,
    provider_budget_scoped: true,
    provider_budgets_exact: true,
    stale_weather_preserved: true,
  };
}

function assertPhaseSevenAuditEvents(
  baseline, final, fixture, oracle = phaseSevenOracle(), phaseOneRan = false,
) {
  assert(Array.isArray(baseline?.records) && Array.isArray(final?.records),
    "Phase 7 audit records are missing");
  const contract = oracle.phase_seven.audit_contract;
  assert(contract && Array.isArray(contract.events), "Phase 7 audit oracle is invalid");
  const actorByKind = {
    admin: {
      actor_auth_type: "session",
      actor_role: "admin",
      actor_username: fixture.roles.admin,
    },
    anonymous: {
      actor_auth_type: "none",
      actor_role: "anonymous",
      actor_username: "anonymous",
    },
    editor: {
      actor_auth_type: "session",
      actor_role: "editor",
      actor_username: fixture.roles.editor,
    },
    viewer: {
      actor_auth_type: "session",
      actor_role: "viewer",
      actor_username: fixture.roles.viewer,
    },
  };
  const baselineIds = new Set(baseline.records.map((record) => record.id));
  const actual = final.records.filter((record) => !baselineIds.has(record.id)).map((record) => ({
    actor_auth_type: record.actor_auth_type,
    actor_role: record.actor_role,
    actor_username: record.actor_username,
    garden_id: record.garden_id,
    method: record.method,
    path: normalizeAuditProjectionPath(record.path),
    status_code: record.status_code,
  }));
  const expected = contract.events.flatMap((event) => {
    assert(Number.isSafeInteger(event.count) && event.count > 0,
      "Phase 7 audit oracle count is invalid");
    assert(Object.hasOwn(actorByKind, event.actor), "Phase 7 audit oracle actor is invalid");
    assert(event.garden === null || event.garden === "alpha",
      "Phase 7 audit oracle garden is invalid");
    // Phase 1 persisted these dismissals in cumulative runs. A fresh Phase 7
    // fixture still expects each user's first dismissal here.
    if (phaseOneRan && event.method === "POST"
      && event.path === "/api/auth/passkeys/prompt/dismiss") return [];
    return Array.from({ length: event.count }, () => ({
      ...actorByKind[event.actor],
      garden_id: event.garden === null ? null : fixture.gardens.alpha.id,
      method: event.method,
      path: event.path,
      status_code: event.status_code,
    }));
  });
  const sortProjection = (records) => records
    .map((record) => canonicalJson(record))
    .sort((left, right) => left.localeCompare(right));
  assert(canonicalJson(sortProjection(actual)) === canonicalJson(sortProjection(expected)),
    "Phase 7 audit delta diverged from its independent oracle");
  return { audit_event_count: actual.length, audit_events_exact: true };
}

function assertPhaseSixAuditEvents(
  baseline, final, fixture, oracle = phaseSixOracle(), phaseOneRan = false,
) {
  assert(Array.isArray(baseline?.records) && Array.isArray(final?.records),
    "Phase 6 audit records are missing");
  const baselineIds = new Set(baseline.records.map((record) => record.id));
  const actual = final.records.filter((record) => !baselineIds.has(record.id)).map((record) => ({
    actor_auth_type: record.actor_auth_type,
    actor_role: record.actor_role,
    actor_username: record.actor_username,
    garden_id: record.garden_id,
    method: record.method,
    path: record.path,
    status_code: record.status_code,
  }));
  const contract = oracle.phase_six.audit_contract;
  assert(Number.isSafeInteger(contract.additional_login_count)
    && contract.additional_login_count >= 0
    && Array.isArray(contract.events),
  "Phase 6 audit oracle is invalid");
  const expected = contract.events.flatMap((event) => {
    assert(Number.isSafeInteger(event.count) && event.count > 0,
      "Phase 6 audit oracle count is invalid");
    assert(["admin", "anonymous"].includes(event.actor),
      "Phase 6 audit oracle actor is invalid");
    assert(event.garden === null || ["alpha", "beta"].includes(event.garden),
      "Phase 6 audit oracle garden is invalid");
    // Phase 1 has already dismissed the administrator's prompt in cumulative
    // runs; a fresh Phase 6 fixture still expects its first dismissal here.
    if (phaseOneRan && event.method === "POST"
      && event.path === "/api/auth/passkeys/prompt/dismiss") return [];
    const actor = event.actor === "admin" ? {
      actor_auth_type: "session",
      actor_role: "admin",
      actor_username: fixture.roles.admin,
    } : {
      actor_auth_type: "none",
      actor_role: "anonymous",
      actor_username: "anonymous",
    };
    const gardenId = event.garden === null ? null : fixture.gardens[event.garden].id;
    return Array.from({ length: event.count }, () => ({
      ...actor,
      garden_id: gardenId,
      method: event.method,
      path: event.path,
      status_code: event.status_code,
    }));
  });
  const sortProjection = (records) => records
    .map((record) => canonicalJson(record))
    .sort((left, right) => left.localeCompare(right));
  assert(canonicalJson(sortProjection(actual)) === canonicalJson(sortProjection(expected)),
    "Phase 6 audit delta diverged from its independent oracle");
  const loginCount = contract.events.find((event) => (
    event.method === "POST" && event.path === "/api/auth/login" && event.status_code === 200
  ))?.count;
  assert(loginCount === oracle.phase_six.profile_order.length + contract.additional_login_count,
    "Phase 6 audit oracle login ceremony count is inconsistent");
  return {
    additional_login_count: contract.additional_login_count,
    audit_event_count: actual.length,
    audit_events_exact: true,
    client_error_count: contract.events.find((event) => (
      event.method === "POST" && event.path === "/api/client-errors"
    ))?.count ?? 0,
  };
}

function assertPhaseFourFixtureOracleBinding(fixture, oracle) {
  const binding = fixture?.phase_four?.oracle;
  assert(binding && typeof binding === "object", "Phase 4 fixture oracle binding is missing");
  assert(binding.path === "scripts/e2e/fixtures/complete_journeys_phase_four_oracle.json",
    "Phase 4 fixture oracle path is invalid");
  assert(binding.schema_version === oracle.schema_version,
    "Phase 4 fixture oracle schema binding drifted");
  assert(binding.sha256 === sha256File(PHASE_FOUR_ORACLE_PATH),
    "Phase 4 fixture oracle digest drifted");
  assert(canonicalJson({
    date: fixture.phase_four.date,
    forbidden_export_fragments: fixture.phase_four.forbidden_export_fragments,
    inventory: fixture.phase_four.inventory,
    planner_goal: fixture.phase_four.planner_goal,
    procurement: fixture.phase_four.procurement,
  }) === canonicalJson(oracle.phase_four.fixture),
  "Phase 4 fixture diverged from the independent oracle");
  assert(canonicalJson(fixture.phase_four.support) === canonicalJson(oracle.phase_four.support),
    "Phase 4 support matrix diverged from the independent oracle");
  return { oracle_binding_exact: true, oracle_sha256: binding.sha256 };
}

function assertPhaseThreeFixtureOracleBinding(fixture, oracle) {
  const binding = fixture?.phase_three?.oracle;
  assert(binding && typeof binding === "object", "Phase 3 fixture oracle binding is missing");
  assert(binding.path === "scripts/e2e/fixtures/complete_journeys_phase_three_oracle.json",
    "Phase 3 fixture oracle path is invalid");
  assert(binding.schema_version === oracle.schema_version,
    "Phase 3 fixture oracle schema binding drifted");
  assert(binding.sha256 === sha256File(PHASE_THREE_ORACLE_PATH),
    "Phase 3 fixture oracle digest drifted");
  assert(canonicalJson(fixture.phase_three.labels)
    === canonicalJson(oracle.phase_three.fixture.labels),
  "Phase 3 fixture labels diverged from the independent oracle");
  assert(canonicalJson(fixture.phase_three.media)
    === canonicalJson(oracle.phase_three.fixture.media),
  "Phase 3 fixture media contract diverged from the independent oracle");
  assert(fixture.phase_three.date === oracle.phase_three.fixture.date
    && fixture.phase_three.bloom_edit_date === oracle.phase_three.fixture.bloom_edit_date,
  "Phase 3 fixture dates diverged from the independent oracle");
  assert(canonicalJson(fixture.phase_three.operation_slots)
    === canonicalJson(oracle.phase_three.fixture.operation_slots),
  "Phase 3 fixture operation slots diverged from the independent oracle");
  for (const media of Object.values(fixture.phase_three.media)) {
    assert(typeof media.path === "string"
      && media.path.startsWith("scripts/e2e/fixtures/media/")
      && media.path.endsWith(".base64")
      && !media.path.split("/").includes(".."),
    "Phase 3 fixture media path is invalid");
    const fixturePath = path.join(ROOT, media.path);
    assert(fs.lstatSync(fixturePath).isFile()
      && sha256File(fixturePath) === media.source_sha256,
    `Phase 3 fixture media digest drifted: ${media.path}`);
  }
  return { oracle_binding_exact: true, oracle_sha256: binding.sha256 };
}

function materializePhaseThreeMedia(fixture) {
  const materialized = {};
  for (const [key, media] of Object.entries(fixture.phase_three.media)) {
    assert(/^[a-z_]+$/.test(key)
      && typeof media.filename === "string"
      && /^[a-z0-9][a-z0-9.-]{1,80}$/.test(media.filename),
    `Phase 3 media output name is invalid: ${key}`);
    const source = fs.readFileSync(path.join(ROOT, media.path), "utf8");
    assert(!/[^A-Za-z0-9+/=\r\n]/.test(source),
      `Phase 3 media base64 source contains unsupported characters: ${key}`);
    const encoded = source.replace(/\s/g, "");
    assert(encoded.length > 0
      && encoded.length % 4 === 0
      && /^[A-Za-z0-9+/]+={0,2}$/.test(encoded),
    `Phase 3 media base64 is invalid: ${key}`);
    const decoded = Buffer.from(encoded, "base64");
    assert(decoded.toString("base64") === encoded && sha256(decoded) === media.sha256,
      `Phase 3 decoded media digest drifted: ${key}`);
    const outputPath = path.join(ARTIFACT_DIR, `input-${key}-${media.filename}`);
    fs.writeFileSync(outputPath, decoded, { flag: "wx", mode: 0o600 });
    materialized[key] = outputPath;
  }
  return {
    orientedJpeg: materialized.oriented_jpeg,
    referencePng: materialized.reference_png,
  };
}

function assertFixtureOracleBinding(fixture, oracle) {
  const binding = fixture?.phase_two?.oracle;
  assert(binding && typeof binding === "object", "Phase 2 fixture oracle binding is missing");
  assert(binding.path === "scripts/e2e/fixtures/complete_journeys_phase_two_oracle.json",
    "Phase 2 fixture oracle path is invalid");
  assert(binding.schema_version === oracle.schema_version,
    "Phase 2 fixture oracle schema binding drifted");
  assert(binding.sha256 === sha256File(PHASE_TWO_ORACLE_PATH),
    "Phase 2 fixture oracle digest drifted");
  assert(canonicalJson(fixture.phase_two.calendar) === canonicalJson(oracle.phase_two.fixture.calendar),
    "Phase 2 fixture calendar diverged from the independent oracle");
  assert(
    canonicalJson(fixture.phase_two.preference_delivery.eligible)
      === canonicalJson(oracle.phase_two.fixture.preference_delivery.eligible)
      && canonicalJson(fixture.phase_two.preference_delivery.ineligible)
        === canonicalJson(oracle.phase_two.fixture.preference_delivery.ineligible),
    "Phase 2 preference delivery fixture diverged from the independent oracle",
  );
  assert(!Object.hasOwn(fixture.phase_two, "maintenance_expectations"),
    "Phase 2 fixture must not carry observed maintenance expectations");
  return {
    oracle_binding_exact: true,
    oracle_sha256: binding.sha256,
  };
}

function databaseSnapshot() {
  const output = execFileSync(
    path.join(ROOT, ".venv", "bin", "python"),
    [path.join(ROOT, "scripts", "seed_complete_journeys_e2e.py"), "--snapshot"],
    {
      cwd: ROOT,
      encoding: "utf8",
      env: process.env,
      maxBuffer: 64 * 1024 * 1024,
    },
  );
  return JSON.parse(output.trim()).database_snapshot;
}

async function settledDatabaseSnapshot(label, requiredRequestIds = [], options = {}) {
  const readSnapshot = options.readSnapshot || databaseSnapshot;
  const wait = options.wait || ((milliseconds) => new Promise(
    (resolve) => setTimeout(resolve, milliseconds),
  ));
  const maxAttempts = options.maxAttempts || 30;
  const pollMs = options.pollMs || 100;
  const requiredIds = new Set(requiredRequestIds);
  let previousSignature = null;
  let stableReads = 0;
  let missingIds = [...requiredIds];

  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    const snapshot = readSnapshot();
    const records = snapshot?.audit_state?.records;
    assert(Array.isArray(records), `${label} audit records are missing while settling`);
    const observedIds = new Set(records.map((record) => record.request_id));
    missingIds = [...requiredIds].filter((requestId) => !observedIds.has(requestId));
    const signature = canonicalJson(records);
    stableReads = missingIds.length === 0 && signature === previousSignature
      ? stableReads + 1
      : 0;
    if (stableReads >= 2) return snapshot;
    previousSignature = signature;
    await wait(pollMs);
  }
  assert(false,
    `${label} audit state did not settle; ${missingIds.length} browser request IDs remain unpersisted`);
}

function writePrivateAssertionCheckpoint(state) {
  const logDirectory = path.resolve(process.env.GARDENOPS_LOGS_DIR || "");
  assert(logDirectory !== path.parse(logDirectory).root,
    "Complete journey private log directory is missing");
  const checkpointPath = path.join(logDirectory, "complete-journeys-assertion-state.json");
  fs.writeFileSync(checkpointPath, `${JSON.stringify(state)}\n`, {
    encoding: "utf8",
    flag: "wx",
    mode: 0o600,
  });
}

function preparePhaseTwoFixtures() {
  const output = execFileSync(
    path.join(ROOT, ".venv", "bin", "python"),
    [path.join(ROOT, "scripts", "seed_complete_journeys_e2e.py"), "--prepare-phase-two"],
    { cwd: ROOT, encoding: "utf8", env: process.env },
  );
  return JSON.parse(output.trim());
}

function preparePhaseSevenFixtures() {
  const output = execFileSync(
    path.join(ROOT, ".venv", "bin", "python"),
    [path.join(ROOT, "scripts", "seed_complete_journeys_e2e.py"), "--prepare-phase-seven"],
    { cwd: ROOT, encoding: "utf8", env: process.env },
  );
  return JSON.parse(output.trim());
}

function preparePhaseNineFixtures() {
  const output = execFileSync(
    path.join(ROOT, ".venv", "bin", "python"),
    [path.join(ROOT, "scripts", "seed_complete_journeys_e2e.py"), "--apply-scale-profiles"],
    { cwd: ROOT, encoding: "utf8", env: process.env },
  );
  return JSON.parse(output.trim());
}

function phaseNinePerformanceResultPath(deviceProfile) {
  assert(PHASE_NINE_DEVICE_PROFILES.includes(deviceProfile),
    `Unsupported Phase 9 device profile: ${deviceProfile}`);
  const filename = `phase-nine-large-${deviceProfile}.json`;
  const target = path.resolve(ARTIFACT_DIR, filename);
  assert(path.dirname(target) === path.resolve(ARTIFACT_DIR),
    "Phase 9 performance evidence must remain directly inside the artifact directory");
  assert(!fs.existsSync(target), "Phase 9 performance evidence must not overwrite a prior result");
  return target;
}

function phaseNineFocusMatrixResultPath(deviceProfile) {
  assert(PHASE_NINE_DEVICE_PROFILES.includes(deviceProfile),
    `Unsupported Phase 9 focus-matrix device profile: ${deviceProfile}`);
  const target = path.resolve(ARTIFACT_DIR, `phase-nine-focus-matrix-${deviceProfile}.json`);
  assert(path.dirname(target) === path.resolve(ARTIFACT_DIR),
    "Phase 9 focus-matrix evidence must remain directly inside the artifact directory");
  assert(!fs.existsSync(target),
    "Phase 9 focus-matrix evidence must not overwrite a prior result");
  return target;
}

function phaseNineQueryEvidencePath() {
  const target = path.resolve(ARTIFACT_DIR, "phase-nine-query-evidence.jsonl");
  assert(path.dirname(target) === path.resolve(ARTIFACT_DIR),
    "Phase 9 query evidence must remain directly inside the artifact directory");
  assert(!fs.existsSync(target), "Phase 9 query evidence must not overwrite a prior result");
  return target;
}

function phaseNineQueryPlansPath() {
  const target = path.resolve(ARTIFACT_DIR, "phase-nine-query-plans.json");
  assert(path.dirname(target) === path.resolve(ARTIFACT_DIR),
    "Phase 9 query-plan evidence must remain directly inside the artifact directory");
  assert(!fs.existsSync(target), "Phase 9 query-plan evidence must not overwrite a prior result");
  return target;
}

function phaseNineQueryScaleResultPath(profile) {
  assert(profile === "small", "Unsupported Phase 9 query-scale profile");
  const target = path.resolve(ARTIFACT_DIR, `phase-nine-query-scale-${profile}.json`);
  assert(path.dirname(target) === path.resolve(ARTIFACT_DIR),
    "Phase 9 query-scale evidence must remain directly inside the artifact directory");
  assert(!fs.existsSync(target), "Phase 9 query-scale evidence must not overwrite a prior result");
  return target;
}

function normalizedPhaseNineQueryPath(value) {
  if (/^\/api\/gardens\/\d+\/map-objects$/.test(value)) {
    return "/api/gardens/:id/map-objects";
  }
  return value;
}

function isPhaseNineReadOnlyQueryRequest(method, pathValue) {
  return method === "GET"
    || (method === "POST" && pathValue === "/api/media/summaries");
}

function assertPhaseNineQueryEvidence(evidencePath) {
  assert(fs.existsSync(evidencePath), "Phase 9 query evidence is missing");
  const contents = fs.readFileSync(evidencePath, "utf8").trim();
  assert(contents, "Phase 9 query evidence is empty");
  const byPath = new Map();
  const baselineByPath = new Map();
  const byLabelPath = new Map();
  let requestCount = 0;
  let totalQueryCount = 0;
  for (const line of contents.split(/\r?\n/)) {
    const record = JSON.parse(line);
    assert(record && typeof record === "object"
      && typeof record.path === "string"
      && isPhaseNineReadOnlyQueryRequest(record.method, record.path)
      && Number.isInteger(record.status) && record.status >= 200 && record.status < 300
      && Number.isInteger(record.query_count) && record.query_count >= 0
      && Number.isInteger(record.batch_rows) && record.batch_rows >= 0
      && typeof record.probe_label === "string" && /^[a-z0-9-]{1,80}$/.test(record.probe_label)
      && record.statement_fingerprints && typeof record.statement_fingerprints === "object",
    "Phase 9 query evidence has an invalid record");
    const endpoint = normalizedPhaseNineQueryPath(record.path);
    const values = byPath.get(endpoint) ?? [];
    values.push(record.query_count);
    byPath.set(endpoint, values);
    if (/^phase-nine-large-(?:desktop|pixel-7)$/.test(record.probe_label)) {
      const baselineValues = baselineByPath.get(endpoint) ?? [];
      baselineValues.push(record.query_count);
      baselineByPath.set(endpoint, baselineValues);
    }
    const labelKey = `${record.probe_label}\u0000${endpoint}`;
    const labelValues = byLabelPath.get(labelKey) ?? [];
    labelValues.push(record.query_count);
    byLabelPath.set(labelKey, labelValues);
    requestCount += 1;
    totalQueryCount += record.query_count;
  }
  for (const endpoint of [
    "/api/plots",
    "/api/gardens/:id/map-objects",
    "/api/plants",
    "/api/tasks",
  ]) {
    const values = baselineByPath.get(endpoint) ?? [];
    assert(values.length >= PHASE_NINE_DEVICE_PROFILES.length,
      `Phase 9 query evidence did not cover ${endpoint} on both device profiles`);
    assert(new Set(values).size === 1,
      `Phase 9 query count changed between equivalent ${endpoint} requests`);
  }
  const scaleComparison = [];
  for (const endpoint of [
    "/api/plots",
    "/api/gardens/:id/map-objects",
    "/api/plants",
    "/api/tasks",
  ]) {
    const large = byLabelPath.get(`phase-nine-large-desktop\u0000${endpoint}`) ?? [];
    const small = byLabelPath.get(`phase-nine-small-desktop\u0000${endpoint}`) ?? [];
    assert(large.length >= PHASE_NINE_MEASURED_RUNS,
      `Phase 9 large query-scale evidence is incomplete for ${endpoint}`);
    assert(small.length >= 2,
      `Phase 9 small query-scale evidence is incomplete for ${endpoint}`);
    assert(new Set(large).size === 1 && new Set(small).size === 1
      && large[0] === small[0],
    `Phase 9 query count grew with fixture scale for ${endpoint}`);
    scaleComparison.push({
      endpoint,
      large_query_count: large[0],
      small_query_count: small[0],
    });
  }
  return {
    endpoints: [...byPath.entries()]
      .map(([path, values]) => ({
        path,
        query_count: values[0],
        request_count: values.length,
      }))
      .sort((left, right) => left.path.localeCompare(right.path)),
    request_count: requestCount,
    scale_comparison: scaleComparison,
    total_query_count: totalQueryCount,
  };
}

function assertPhaseNineQueryPlans(evidencePath) {
  assert(fs.existsSync(evidencePath), "Phase 9 query-plan evidence is missing");
  const evidence = readJson(evidencePath);
  assert(evidence?.schema_version === 1 && evidence.mode === "read-only-explain-analyze"
    && Array.isArray(evidence.plans), "Phase 9 query-plan evidence has an unsupported schema");
  const expectedNames = [
    "map_objects",
    "plant_assignments",
    "plants",
    "plots",
    "tasks_count",
    "tasks_page",
  ];
  assert(canonicalJson(evidence.plans.map((plan) => plan?.name).sort())
    === canonicalJson(expectedNames), "Phase 9 query-plan allowlist is incomplete");
  for (const plan of evidence.plans) {
    assert(plan && typeof plan === "object" && expectedNames.includes(plan.name)
      && Number.isFinite(plan.actual_rows) && plan.actual_rows >= 0
      && Number.isFinite(plan.execution_ms) && plan.execution_ms >= 0
      && Number.isFinite(plan.plan_rows) && plan.plan_rows >= 0
      && Number.isFinite(plan.planning_ms) && plan.planning_ms >= 0
      && typeof plan.root_node_type === "string" && /^[A-Za-z -]{1,80}$/.test(plan.root_node_type)
      && Array.isArray(plan.node_types)
      && plan.node_types.every((node) => typeof node === "string" && /^[A-Za-z -]{1,80}$/.test(node))
      && !("params" in plan) && !("sql" in plan),
    "Phase 9 query-plan evidence contains invalid or unsafe data");
  }
  return {
    mode: evidence.mode,
    plans: evidence.plans
      .map((plan) => ({
        actual_rows: plan.actual_rows,
        execution_ms: plan.execution_ms,
        name: plan.name,
        node_types: [...plan.node_types].sort(),
        plan_rows: plan.plan_rows,
        planning_ms: plan.planning_ms,
        root_node_type: plan.root_node_type,
      }))
      .sort((left, right) => left.name.localeCompare(right.name)),
  };
}

function readPhaseNinePerformanceResult(resultPath, deviceProfile) {
  const result = readJson(resultPath);
  assert(result?.measurement?.schemaVersion === 6,
    "Phase 9 page-performance schema version is unsupported");
  assert(result.stubApi === false && result.scenario === "app-auth-large-tabs",
    "Phase 9 must measure the real authenticated large-garden flow");
  assert(result?.provenance?.comparison?.apiMode === "live"
    && result?.provenance?.comparison?.scenario === "app-auth-large-tabs"
    && result?.provenance?.comparison?.options?.deviceProfile === deviceProfile
    && result?.provenance?.comparison?.options?.minimumMapPlots === 600
    && result?.provenance?.comparison?.options?.minimumPlantRows === 80
    && result?.provenance?.comparison?.options?.timeoutMs === PHASE_NINE_TIMEOUT_MS
    && result?.provenance?.comparison?.options?.skipGrowthProbe === false,
  "Phase 9 page-performance provenance does not match the requested profile");
  assert(Array.isArray(result.warmupRuns) && result.warmupRuns.length === PHASE_NINE_WARMUP_RUNS,
    "Phase 9 warmup run count is unexpected");
  assert(Array.isArray(result.runs) && result.runs.length === PHASE_NINE_MEASURED_RUNS,
    "Phase 9 measured run count is unexpected");
  for (const run of [...result.warmupRuns, ...result.runs]) {
    assert(run?.browserProfile?.deviceProfile === deviceProfile,
      "Phase 9 browser profile did not match its requested device");
    assert(Array.isArray(run.consoleErrors) && run.consoleErrors.length === 0
      && Array.isArray(run.pageErrors) && run.pageErrors.length === 0,
    "Phase 9 browser run emitted console or page errors");
    assert(run?.flow?.initial?.gardenName?.startsWith(`${PHASE_NINE_LARGE_GARDEN_NAME} (`),
      "Phase 9 browser run did not select the seeded large garden");
    assert(run?.flow?.initial?.plotCount >= 600,
      "Phase 9 browser run did not render the seeded large garden");
  }
  const metrics = result?.summary?.metrics ?? {};
  const requiredSummaryMetrics = [
    "apiAppServerDurationMs",
    "apiDecodedResponseBytes",
    "apiEncodedResponseBytes",
    "apiResponseCount",
    "appReadyMs",
    "maxTabSwitchBrowserPostFrameMs",
    "repeatedNavigationJsHeapUsedDeltaBytes",
    "repeatedNavigationNodesDelta",
  ];
  for (const metricName of requiredSummaryMetrics) {
    assert(Number.isFinite(metrics?.[metricName]?.p75),
      `Phase 9 ${metricName} p75 is missing`);
  }
  assert(metrics.apiResponseCount.p75 > 0
    && metrics.apiDecodedResponseBytes.p75 > 0
    && metrics.apiEncodedResponseBytes.p75 > 0,
  "Phase 9 API response metrics must contain live payload evidence");
  const growthProbe = result?.growthProbe;
  assert(growthProbe?.cycles === 5
    && growthProbe?.configuredNavigations === 20
    && growthProbe?.completedNavigations === 20
    && growthProbe?.forcedGarbageCollection?.before === true
    && growthProbe?.forcedGarbageCollection?.after === true
    && Number.isFinite(growthProbe?.cdp?.jsHeapUsedDeltaBytes)
    && Number.isFinite(growthProbe?.dom?.totalNodesDelta),
  "Phase 9 forced-GC 20-navigation growth probe is incomplete");
  return {
    device_profile: deviceProfile,
    measured_runs: result.runs.length,
    metrics: {
      app_ready_p75_ms: result?.summary?.metrics?.appReadyMs?.p75 ?? null,
      api_app_server_duration_p75_ms:
        result?.summary?.metrics?.apiAppServerDurationMs?.p75 ?? null,
      api_decoded_response_bytes_p75:
        result?.summary?.metrics?.apiDecodedResponseBytes?.p75 ?? null,
      api_encoded_response_bytes_p75:
        result?.summary?.metrics?.apiEncodedResponseBytes?.p75 ?? null,
      max_tab_switch_post_frame_p75_ms:
        result?.summary?.metrics?.maxTabSwitchBrowserPostFrameMs?.p75 ?? null,
      repeated_navigation_heap_delta_p75_bytes:
        result?.summary?.metrics?.repeatedNavigationJsHeapUsedDeltaBytes?.p75 ?? null,
      repeated_navigation_nodes_delta_p75:
        result?.summary?.metrics?.repeatedNavigationNodesDelta?.p75 ?? null,
    },
    growth_probe: {
      heap_delta_bytes: growthProbe.cdp.jsHeapUsedDeltaBytes,
      navigation_count: growthProbe.completedNavigations,
      nodes_delta: growthProbe.dom.totalNodesDelta,
    },
    warmup_runs: result.warmupRuns.length,
  };
}

function phaseNineFocusMetricName(focusId) {
  return `focus${focusId.replace(/[^A-Z0-9]/g, "")}BrowserPostFrameMs`;
}

function readPhaseNineFocusMatrixResult(resultPath, deviceProfile) {
  const result = readJson(resultPath);
  assert(result?.measurement?.schemaVersion === 6,
    "Phase 9 focus-matrix schema version is unsupported");
  assert(result.stubApi === false && result.scenario === "app-auth-focus-matrix",
    "Phase 9 focus-matrix must measure the real authenticated flow");
  assert(result?.provenance?.comparison?.apiMode === "live"
    && result?.provenance?.comparison?.scenario === "app-auth-focus-matrix"
    && result?.provenance?.comparison?.options?.deviceProfile === deviceProfile
    && result?.provenance?.comparison?.options?.timeoutMs === PHASE_NINE_TIMEOUT_MS,
  "Phase 9 focus-matrix provenance does not match the requested profile");
  assert(Array.isArray(result.warmupRuns) && result.warmupRuns.length === PHASE_NINE_WARMUP_RUNS,
    "Phase 9 focus-matrix warmup run count is unexpected");
  assert(Array.isArray(result.runs) && result.runs.length === PHASE_NINE_MEASURED_RUNS,
    "Phase 9 focus-matrix measured run count is unexpected");
  for (const run of [...result.warmupRuns, ...result.runs]) {
    assert(run?.browserProfile?.deviceProfile === deviceProfile,
      "Phase 9 focus-matrix browser profile did not match its requested device");
    assert(Array.isArray(run.consoleErrors) && run.consoleErrors.length === 0
      && Array.isArray(run.pageErrors) && run.pageErrors.length === 0,
    "Phase 9 focus-matrix browser run emitted console or page errors");
    assert(run?.flow?.initialGarden?.name?.startsWith(`${PHASE_NINE_LARGE_GARDEN_NAME} (`),
      "Phase 9 focus-matrix run did not begin in the seeded large garden");
    assert(Array.isArray(run.focusMatrix)
      && canonicalJson(run.focusMatrix.map((proof) => proof?.focusId))
        === canonicalJson(PHASE_NINE_FOCUS_MATRIX_IDS),
    "Phase 9 focus-matrix run did not prove every planned focus in order");
    for (const proof of run.focusMatrix) {
      assert(proof && typeof proof === "object"
        && PHASE_NINE_FOCUS_MATRIX_IDS.includes(proof.focusId)
        && Number.isSafeInteger(proof.activeGarden?.id) && proof.activeGarden.id > 0
        && typeof proof.activeGarden?.name === "string" && proof.activeGarden.name.length > 0
        && typeof proof.surface === "string" && proof.surface.length > 0
        && typeof proof.expectedVisibleSeededContent?.text === "string"
        && proof.expectedVisibleSeededContent.text.length > 0
        && Array.isArray(proof.scopedRequests?.expectedPaths)
        && Array.isArray(proof.scopedRequests?.observed)
        && proof.browserErrors?.console?.length === 0 && proof.browserErrors?.page?.length === 0
        && Number.isFinite(proof.timing?.browserReadyMs) && proof.timing.browserReadyMs >= 0
        && Number.isFinite(proof.timing?.browserPostFrameMs)
        && proof.timing.browserPostFrameMs >= proof.timing.browserReadyMs,
      "Phase 9 focus-matrix proof has an invalid user-facing interaction boundary");
    }
  }
  const metrics = result?.summary?.metrics ?? {};
  const focus_metrics_p75_ms = Object.fromEntries(PHASE_NINE_FOCUS_MATRIX_IDS.map((focusId) => {
    const p75 = metrics?.[phaseNineFocusMetricName(focusId)]?.p75;
    assert(Number.isFinite(p75) && p75 >= 0,
      `Phase 9 focus-matrix ${focusId} browser post-frame p75 is missing`);
    return [focusId, p75];
  }));
  return {
    device_profile: deviceProfile,
    focus_ids: PHASE_NINE_FOCUS_MATRIX_IDS,
    focus_metrics_p75_ms,
    measured_runs: result.runs.length,
    warmup_runs: result.warmupRuns.length,
  };
}

function timedPerformanceProbe(label, ...args) {
  const timing = createStageTimings("performance");
  timing.start(label);
  let finished = false;
  try {
    const result = execFileSync(...args);
    finished = true;
    return result;
  } finally {
    timing.finish(finished ? "finished" : "interrupted");
  }
}

function runPhaseNinePerformanceProbes() {
  const results = [];
  const focusMatrixResults = [];
  const queryEvidencePath = phaseNineQueryEvidencePath();
  const queryPlansPath = phaseNineQueryPlansPath();
  for (const deviceProfile of PHASE_NINE_DEVICE_PROFILES) {
    const resultPath = phaseNinePerformanceResultPath(deviceProfile);
    timedPerformanceProbe(`large-${deviceProfile}`, process.execPath, [
      path.join(ROOT, "scripts", "check_page_performance.cjs"),
      "--url", BASE_URL,
      "--browser", CHROMIUM_EXECUTABLE,
      "--no-api-stubs",
      "--scenario", "app-auth-large-tabs",
      "--device-profile", deviceProfile,
      "--evidence-label", `phase-nine-large-${deviceProfile}`,
      "--warmup-runs", String(PHASE_NINE_WARMUP_RUNS),
      "--runs", String(PHASE_NINE_MEASURED_RUNS),
      "--timeout-ms", String(PHASE_NINE_TIMEOUT_MS),
      "--output", resultPath,
      "--json",
    ], {
      cwd: ROOT,
      encoding: "utf8",
      env: {
        ...process.env,
        GARDENOPS_PAGE_PERF_GARDEN_NAME: PHASE_NINE_LARGE_GARDEN_NAME,
        GARDENOPS_PAGE_PERF_PASSWORD: PASSWORD,
        GARDENOPS_PAGE_PERF_USERNAME: USERNAME,
        GARDENOPS_PERFORMANCE_QUERY_EVIDENCE_PATH: queryEvidencePath,
      },
      maxBuffer: 32 * 1024 * 1024,
      stdio: ["ignore", "pipe", "pipe"],
    });
    results.push(readPhaseNinePerformanceResult(resultPath, deviceProfile));
    const focusMatrixResultPath = phaseNineFocusMatrixResultPath(deviceProfile);
    timedPerformanceProbe(`focus-${deviceProfile}`, process.execPath, [
      path.join(ROOT, "scripts", "check_page_performance.cjs"),
      "--url", BASE_URL,
      "--browser", CHROMIUM_EXECUTABLE,
      "--no-api-stubs",
      "--scenario", "app-auth-focus-matrix",
      "--device-profile", deviceProfile,
      "--evidence-label", `phase-nine-focus-${deviceProfile}`,
      "--warmup-runs", String(PHASE_NINE_WARMUP_RUNS),
      "--runs", String(PHASE_NINE_MEASURED_RUNS),
      "--timeout-ms", String(PHASE_NINE_TIMEOUT_MS),
      "--output", focusMatrixResultPath,
      "--json",
    ], {
      cwd: ROOT,
      encoding: "utf8",
      env: {
        ...process.env,
        GARDENOPS_PAGE_PERF_GARDEN_NAME: PHASE_NINE_LARGE_GARDEN_NAME,
        GARDENOPS_PAGE_PERF_PASSWORD: PASSWORD,
        GARDENOPS_PAGE_PERF_USERNAME: USERNAME,
        GARDENOPS_PERFORMANCE_QUERY_EVIDENCE_PATH: queryEvidencePath,
      },
      maxBuffer: 32 * 1024 * 1024,
      stdio: ["ignore", "pipe", "pipe"],
    });
    focusMatrixResults.push(readPhaseNineFocusMatrixResult(focusMatrixResultPath, deviceProfile));
  }
  const smallResultPath = phaseNineQueryScaleResultPath("small");
  timedPerformanceProbe("small-desktop", process.execPath, [
    path.join(ROOT, "scripts", "check_page_performance.cjs"),
    "--url", BASE_URL,
    "--browser", CHROMIUM_EXECUTABLE,
    "--no-api-stubs",
    "--scenario", "app-auth-large-tabs",
    "--device-profile", "desktop",
    "--evidence-label", "phase-nine-small-desktop",
    "--warmup-runs", "1",
    "--runs", "1",
    "--skip-growth-probe",
    "--minimum-map-plots", "12",
    "--minimum-plant-rows", "24",
    "--timeout-ms", String(PHASE_NINE_TIMEOUT_MS),
    "--output", smallResultPath,
    "--json",
  ], {
    cwd: ROOT,
    encoding: "utf8",
    env: {
      ...process.env,
      GARDENOPS_PAGE_PERF_GARDEN_NAME: "Complete Journeys Scale Small",
      GARDENOPS_PAGE_PERF_PASSWORD: PASSWORD,
      GARDENOPS_PAGE_PERF_USERNAME: USERNAME,
      GARDENOPS_PERFORMANCE_QUERY_EVIDENCE_PATH: queryEvidencePath,
    },
    maxBuffer: 32 * 1024 * 1024,
    stdio: ["ignore", "pipe", "pipe"],
  });
  const smallResult = readJson(smallResultPath);
  assert(smallResult?.measurement?.schemaVersion === 6
    && smallResult.stubApi === false && smallResult.scenario === "app-auth-large-tabs"
    && smallResult?.provenance?.comparison?.options?.minimumMapPlots === 12
    && smallResult?.provenance?.comparison?.options?.minimumPlantRows === 24
    && smallResult?.provenance?.comparison?.options?.timeoutMs === PHASE_NINE_TIMEOUT_MS
    && smallResult?.provenance?.comparison?.options?.skipGrowthProbe === true
    && Array.isArray(smallResult.warmupRuns) && smallResult.warmupRuns.length === 1
    && Array.isArray(smallResult.runs) && smallResult.runs.length === 1
    && [...smallResult.warmupRuns, ...smallResult.runs].every((run) => (
      run?.flow?.initial?.gardenName?.startsWith("Complete Journeys Scale Small (")
      && run?.browserProfile?.deviceProfile === "desktop"
    )), "Phase 9 small query-scale browser proof is incomplete");
  execFileSync(path.join(ROOT, ".venv", "bin", "python"), [
    path.join(ROOT, "scripts", "check_phase_nine_query_plans.py"),
    "--output", queryPlansPath,
  ], {
    cwd: ROOT,
    encoding: "utf8",
    env: process.env,
    maxBuffer: 2 * 1024 * 1024,
    stdio: ["ignore", "pipe", "pipe"],
  });
  return {
    browser_profiles: results,
    focus_matrix_profiles: focusMatrixResults,
    query_evidence: assertPhaseNineQueryEvidence(queryEvidencePath),
    query_plans: assertPhaseNineQueryPlans(queryPlansPath),
  };
}

function assertPhaseNineScaleFixtures(preparation) {
  assert(preparation?.schema_version === 1 && preparation.profiles
    && typeof preparation.profiles === "object",
  "Phase 9 scale fixture preparation has an unsupported schema");
  assert(canonicalJson(Object.keys(preparation.profiles).sort()) === canonicalJson([
    "history-heavy", "large", "multi-garden", "small",
  ]), "Phase 9 scale fixture profiles are incomplete");
  const large = preparation.profiles.large;
  assert(large?.counts?.plants === 900 && large?.counts?.plots === 600
    && large?.counts?.garden_tasks === 900 && large?.counts?.indoor_assignments === 1
    && large?.counts?.inventory_items === 300
    && large?.counts?.inventory_transactions === 1800
    && large?.counts?.user_saved_views === 1 && Array.isArray(large?.slugs)
    && large.slugs.length === 1,
  "Phase 9 large scale fixture does not match its contract");
  const historyHeavy = preparation.profiles["history-heavy"];
  assert(historyHeavy?.counts?.garden_tasks === 2000
    && historyHeavy?.counts?.garden_journal_entries === 1000
    && historyHeavy?.counts?.garden_issues === 300
    && historyHeavy?.counts?.notification_events === 240
    && historyHeavy?.counts?.weather_cache === 300
    && historyHeavy?.counts?.inventory_items === 240
    && historyHeavy?.counts?.inventory_transactions === 2400
    && Array.isArray(historyHeavy?.slugs) && historyHeavy.slugs.length === 1,
  "Phase 9 history-heavy fixture does not match its contract");
  const multiGarden = preparation.profiles["multi-garden"];
  assert(multiGarden?.counts?.gardens === 4 && multiGarden?.counts?.plots === 160
    && multiGarden?.counts?.plants === 240 && multiGarden?.counts?.indoor_assignments === 4
    && multiGarden?.counts?.inventory_items === 120
    && multiGarden?.counts?.inventory_transactions === 480
    && Array.isArray(multiGarden?.slugs) && multiGarden.slugs.length === 4,
  "Phase 9 multi-garden fixture does not match its contract");
  return {
    large: {
      garden_tasks: large.counts.garden_tasks,
      indoor_assignments: large.counts.indoor_assignments,
      inventory_items: large.counts.inventory_items,
      inventory_transactions: large.counts.inventory_transactions,
      plants: large.counts.plants,
      plots: large.counts.plots,
    },
    history_heavy: {
      garden_journal_entries: historyHeavy.counts.garden_journal_entries,
      garden_issues: historyHeavy.counts.garden_issues,
      garden_tasks: historyHeavy.counts.garden_tasks,
      notification_events: historyHeavy.counts.notification_events,
      weather_cache: historyHeavy.counts.weather_cache,
    },
    multi_garden: {
      gardens: multiGarden.counts.gardens,
      plants: multiGarden.counts.plants,
      plots: multiGarden.counts.plots,
    },
    profile_names: Object.keys(preparation.profiles).sort(),
  };
}

function runPhaseTwoMaintenance() {
  const output = execFileSync(
    path.join(ROOT, ".venv", "bin", "python"),
    [path.join(ROOT, "scripts", "seed_complete_journeys_e2e.py"), "--phase-two-maintenance"],
    { cwd: ROOT, encoding: "utf8", env: process.env },
  );
  return JSON.parse(output.trim());
}

function runPhaseTwoPreferenceDelivery() {
  const output = execFileSync(
    path.join(ROOT, ".venv", "bin", "python"),
    [path.join(ROOT, "scripts", "seed_complete_journeys_e2e.py"), "--phase-two-preference-delivery"],
    { cwd: ROOT, encoding: "utf8", env: process.env },
  );
  return JSON.parse(output.trim());
}

function phaseOneAuditExpectedEvents(loginCount) {
  return [
    [2, "DELETE", "/api/gardens/{garden_id}/map-objects/{public_id}", 200],
    [3, "DELETE", "/api/gardens/{garden_id}/containers/{plot_id}", 200],
    [4, "DELETE", "/api/plants/{created_plant_id}", 200],
    [3, "DELETE", "/api/plots/OPT-JOURNEY-A-PLOT/plants/{created_plant_id}", 204],
    [1, "DELETE", "/api/plots/P1EDITORASSIGN/plants/{created_plant_id}", 204],
    [1, "DELETE", "/api/plots/{plot_id}/plants/{created_plant_id}", 204],
    [1, "DELETE", "/api/plots/P1MOBILEPLOTEDITED", 204],
    [3, "DELETE", "/api/saved-views/{saved_view_id}", 200],
    [1, "DELETE", "/api/snapshots/{public_id}", 200],
    [1, "PATCH", "/api/gardens/{garden_id}/map-objects/obj_optimization_journeys_a", 200],
    [4, "PATCH", "/api/gardens/{garden_id}/settings", 200],
    [6, "PATCH", "/api/layout-state", 200],
    [8, "PATCH", "/api/plants/{created_plant_id}", 200],
    [1, "PATCH", "/api/plots/P1MOBILEPLOT", 200],
    [5, "PATCH", "/api/plots/COMPLETE-PHASE-ONE-INDOOR/plants/COMPLETE-PHASE-ONE-BASIL", 200],
    [loginCount, "POST", "/api/auth/login", 200],
    [loginCount, "POST", "/api/auth/passkeys/login/options", 200],
    [3, "POST", "/api/auth/passkeys/prompt/dismiss", 200],
    [9, "POST", "/api/auth/reauthenticate", 200],
    [2, "POST", "/api/gardens/{garden_id}/complete-onboarding", 200],
    [2, "POST", "/api/gardens/{garden_id}/map-objects", 201],
    [3, "POST", "/api/gardens/{garden_id}/containers", 201],
    [2, "POST", "/api/gardens", 201],
    [1, "POST", "/api/harvest", 201],
    [4, "POST", "/api/plants", 201],
    [1, "POST", "/api/plots", 201],
    [2, "POST", "/api/plots/{plot_id}/plants/{created_plant_id}", 201],
    [4, "POST", "/api/plots/OPT-JOURNEY-A-PLOT/plants/{created_plant_id}", 201],
    [2, "POST", "/api/plots/P1EDITORASSIGN/plants/{created_plant_id}", 201],
    [6, "POST", "/api/plots/{from_plot_id}/plants/{created_plant_id}/move/{to_plot_id}", 200],
    [2, "POST", "/api/plots/import", 200],
    [1, "POST", "/api/plots/import", 409],
    [3, "POST", "/api/plots/import", 422],
    [3, "POST", "/api/saved-views", 201],
    [2, "POST", "/api/snapshots", 201],
    [2, "POST", "/api/snapshots/{public_id}/restore", 200],
  ].map(([count, method, path, status_code]) => ({ count, method, path, status_code }));
}

function auditEventKey({ method, path: eventPath, status_code: statusCode }) {
  return `${method} ${statusCode} ${eventPath}`;
}

function assertPhaseOneAuditContract(auditState, loginCount) {
  assert(Array.isArray(auditState?.events), "Phase 1 audit events are missing");
  const expectedEvents = phaseOneAuditExpectedEvents(loginCount);
  const expectedByKey = new Map(expectedEvents.map((event) => [auditEventKey(event), event.count]));
  const flexibleReadEventKeys = new Set([
    auditEventKey({ method: "POST", path: "/api/media/summaries", status_code: 200 }),
  ]);
  const observedByKey = new Map();
  for (const event of auditState.events) {
    assert(Number.isSafeInteger(event?.count) && event.count > 0,
      "Invalid Phase 1 audit count");
    assert(["DELETE", "GET", "HEAD", "PATCH", "POST", "PUT"].includes(event?.method),
      "Invalid Phase 1 audit method");
    assert(Number.isSafeInteger(event?.status_code)
      && event.status_code >= 100 && event.status_code <= 599,
    "Invalid Phase 1 audit status");
    const normalizedPath = normalizeAuditProjectionPath(event?.path);
    assert(normalizedPath !== null, "Invalid Phase 1 audit path");
    const key = auditEventKey({
      ...event,
      path: normalizedPath,
    });
    assert(
      expectedByKey.has(key) || flexibleReadEventKeys.has(key),
      `Unexpected Phase 1 audit event: ${key}`,
    );
    observedByKey.set(key, (observedByKey.get(key) || 0) + event.count);
  }
  for (const [key, expectedCount] of expectedByKey) {
    assert(
      observedByKey.get(key) === expectedCount,
      `Phase 1 audit event count was unexpected for ${key}`,
    );
  }
  return {
    expected_event_types: expectedByKey.size,
    flexible_read_event_types: flexibleReadEventKeys.size,
    unexpected_count: 0,
  };
}

function directoryState(directory) {
  const entries = fs.readdirSync(directory, { withFileTypes: true });
  return {
    empty: entries.length === 0,
    entries: entries.map((entry) => entry.name).sort(),
  };
}

function mediaDirectoryState(directory) {
  const root = fs.realpathSync.native(directory);
  const files = [];
  const directories = [];
  function walk(current) {
    for (const entry of fs.readdirSync(current, { withFileTypes: true })) {
      const candidate = path.join(current, entry.name);
      const stat = fs.lstatSync(candidate);
      assert(!stat.isSymbolicLink(), `Media storage contains a symlink: ${entry.name}`);
      const resolved = fs.realpathSync.native(candidate);
      const relative = path.relative(root, resolved).split(path.sep).join("/");
      assert(relative && !relative.startsWith("../") && !path.isAbsolute(relative),
        `Media storage entry escapes its private root: ${entry.name}`);
      const top = relative.split("/", 1)[0];
      assert(["lidar", "original", "preview", "tmp"].includes(top),
        `Media storage contains an unexpected top-level path: ${relative}`);
      if (stat.isDirectory()) {
        directories.push(relative);
        walk(candidate);
      } else {
        assert(stat.isFile(), `Media storage contains an unsupported entry: ${relative}`);
        files.push({
          bytes: stat.size,
          path: relative,
          sha256: sha256File(candidate),
        });
      }
    }
  }
  walk(root);
  files.sort((left, right) => left.path.localeCompare(right.path));
  directories.sort();
  assert(files.every((file) => !file.path.startsWith("tmp/")),
    "Media storage retained temporary files");
  return { directories, empty: files.length === 0, files };
}

function assertPhaseThreeProfileEvidence(profiles) {
  const expected = [
    "admin:desktop",
    "editor:desktop",
    "admin:mobile",
    "editor:mobile",
    "viewer:desktop",
    "viewer:mobile",
  ];
  const observed = profiles.map((profile) => `${profile.role}:${profile.profile}`);
  assert(canonicalJson(observed) === canonicalJson(expected),
    `Phase 3 profile order was unexpected: ${observed.join(", ")}`);
  for (const profile of profiles) {
    assert(profile?.checks?.browser_diagnostics === true,
      `Phase 3 browser diagnostics evidence is missing: ${profile.role}:${profile.profile}`);
    assert(Array.isArray(profile?.assertions?.failed) && profile.assertions.failed.length === 0,
      `Phase 3 profile has failed assertions: ${profile.role}:${profile.profile}`);
    assert(Array.isArray(profile?.assertions?.skipped) && profile.assertions.skipped.length === 0,
      `Phase 3 profile has skipped assertions: ${profile.role}:${profile.profile}`);
    assert(typeof profile?.checks?.last_completed_step === "string"
      && profile.checks.last_completed_step,
      `Phase 3 last-completed-step evidence is missing: ${profile.role}:${profile.profile}`);
  }
  const adminDesktop = profiles.find((profile) => (
    profile.role === "admin" && profile.profile === "desktop"
  ));
  const editorDesktop = profiles.find((profile) => (
    profile.role === "editor" && profile.profile === "desktop"
  ));
  const adminMobile = profiles.find((profile) => (
    profile.role === "admin" && profile.profile === "mobile"
  ));
  const viewers = profiles.filter((profile) => profile.role === "viewer");
  assert(adminDesktop?.checks?.identify_plant?.create_from_prefill === true
    && adminDesktop?.checks?.issue_lifecycle?.advisory_non_mutating_before_save === true,
  "Phase 3 administrator desktop photo-to-action proof is incomplete");
  assert(editorDesktop?.checks?.identify_advisory?.advisory_non_mutating === true
    && editorDesktop?.checks?.diagnosis_advisory?.advisory_non_mutating === true
    && editorDesktop?.checks?.diagnosis_advisory?.explicit_use_diagnosis_action_available === true,
  "Phase 3 editor photo advisory proof is incomplete");
  assert(adminMobile?.checks?.identify_advisory?.advisory_non_mutating === true
    && adminMobile?.checks?.issue_lifecycle?.advisory_non_mutating_before_save === true,
  "Phase 3 mobile photo-to-action proof is incomplete");
  assert(viewers.length === 2 && viewers.every((profile) => (
    profile.checks.viewer_read_only?.identification_write_entry_disabled === true
      && profile.checks.viewer_read_only?.diagnosis_write_entry_hidden === true
      && canonicalJson(profile.checks.viewer_read_only.direct_write_statuses)
        === canonicalJson([403, 403, 403, 403])
  )), "Phase 3 viewer photo-to-action denial proof is incomplete");
  return { profile_matrix_enforced: true, profile_order: observed };
}

function assertPhaseFourProfileEvidence(profiles, oracle) {
  const observed = profiles.map((profile) => `${profile.role}:${profile.profile}`);
  assert(canonicalJson(observed) === canonicalJson(oracle.phase_four.profile_order),
    `Phase 4 profile order was unexpected: ${observed.join(", ")}`);
  for (const profile of profiles) {
    assert(profile?.checks?.browser_diagnostics === true,
      `Phase 4 browser diagnostics evidence is missing: ${profile.role}:${profile.profile}`);
    assert(Array.isArray(profile?.assertions?.failed) && profile.assertions.failed.length === 0,
      `Phase 4 profile has failed assertions: ${profile.role}:${profile.profile}`);
    assert(Array.isArray(profile?.assertions?.skipped) && profile.assertions.skipped.length === 0,
      `Phase 4 profile has skipped assertions: ${profile.role}:${profile.profile}`);
    assert(typeof profile?.checks?.last_completed_step === "string",
      `Phase 4 last-completed-step evidence is missing: ${profile.role}:${profile.profile}`);
  }
  const adminDesktop = profiles.find((profile) => (
    profile.role === "admin" && profile.profile === "desktop"
  ));
  const adminMobile = profiles.find((profile) => (
    profile.role === "admin" && profile.profile === "mobile"
  ));
  const viewers = profiles.filter((profile) => profile.role === "viewer");
  const editorDesktop = profiles.find((profile) => (
    profile.role === "editor" && profile.profile === "desktop"
  ));
  const editorMobile = profiles.find((profile) => (
    profile.role === "editor" && profile.profile === "mobile"
  ));
  assert(adminDesktop?.checks?.admin_desktop === true
    && adminDesktop?.checks?.downloads?.csv_rows > 0,
  "Phase 4 administrator desktop proof is incomplete");
  assert(adminMobile?.checks?.mobile_dense_controls === true
    && adminMobile?.checks?.delayed_garden_responses === true,
  "Phase 4 administrator mobile proof is incomplete");
  assert(editorDesktop?.checks?.editor_write_boundary === true,
    "Phase 4 editor write boundary proof is incomplete");
  assert(editorMobile?.checks?.editor_write_boundary === true,
    "Phase 4 editor mobile write boundary proof is incomplete");
  assert(viewers.length === 2 && viewers.every((profile) => (
    profile.checks.viewer_ui_denial === true && profile.checks.viewer_direct_write_denial === true
  )), "Phase 4 viewer denial proof is incomplete");
  return { profile_matrix_enforced: true, profile_order: observed };
}

function rowsForGarden(rows, gardenId) {
  return (rows || []).filter((row) => row.garden_id === gardenId);
}

function scaledPhaseFourDecimal(value) {
  const match = /^([+-]?)(\d+)(?:\.(\d{1,6}))?$/.exec(String(value));
  assert(match, `Invalid Phase 4 decimal evidence: ${value}`);
  const scaled = BigInt(`${match[2]}${(match[3] || "").padEnd(6, "0")}`);
  return match[1] === "-" ? -scaled : scaled;
}

function addedRows(initial, final, key) {
  const before = new Set((initial || []).map((row) => String(row[key])));
  return (final || []).filter((row) => !before.has(String(row[key])));
}

function assertPhaseFourDatabaseState(initial, final, fixture, oracle, profiles) {
  assert(initial && final, "Phase 4 semantic database boundary is missing");
  const spec = oracle.phase_four.database_boundaries;
  const alphaId = fixture.gardens.alpha.id;
  const betaId = fixture.gardens.beta.id;
  for (const field of [
    "inventory_items",
    "inventory_transactions",
    "procurement_items",
    "workflow_tasks",
  ]) {
    assert(canonicalJson(rowsForGarden(initial[field], betaId))
      === canonicalJson(rowsForGarden(final[field], betaId)),
    `Phase 4 changed cross-garden ${field} rows`);
  }
  assert(canonicalJson(initial.report_source_rows.harvest)
    === canonicalJson(final.report_source_rows.harvest),
  "Phase 4 changed report harvest source rows");
  assert(canonicalJson(initial.report_source_rows.issues)
    === canonicalJson(final.report_source_rows.issues),
  "Phase 4 changed report issue source rows");
  assert(canonicalJson(initial.report_source_rows.plots)
    === canonicalJson(final.report_source_rows.plots),
  "Phase 4 changed report plot source rows");

  const inventoryItems = addedRows(initial.inventory_items, final.inventory_items, "row_id");
  const transactions = addedRows(initial.inventory_transactions, final.inventory_transactions, "row_id");
  const procurement = addedRows(initial.procurement_items, final.procurement_items, "row_id");
  const workflowTasks = addedRows(initial.workflow_tasks, final.workflow_tasks, "row_id");
  assert(inventoryItems.length === spec.inventory_items_added,
    `Phase 4 added ${inventoryItems.length} inventory items`);
  assert(transactions.length === spec.inventory_transactions_added,
    `Phase 4 added ${transactions.length} inventory transactions`);
  assert(procurement.length === spec.procurement_items_added,
    `Phase 4 added ${procurement.length} procurement rows`);

  const inventorySpec = fixture.phase_four.inventory;
  const ledgerItem = inventoryItems.find((row) => row.label === inventorySpec.label);
  assert(ledgerItem && ledgerItem.quantity === inventorySpec.expected_quantity,
    "Phase 4 inventory item projection did not retain the exact ledger quantity");
  const ledgerTransactions = transactions.filter((row) => row.item_public_id === ledgerItem.public_id);
  assert(ledgerTransactions.length === inventorySpec.transactions.length,
    "Phase 4 inventory ledger projection has the wrong transaction count");
  assert(ledgerTransactions.reduce((sum, row) => sum + scaledPhaseFourDecimal(row.delta), 0n)
    === scaledPhaseFourDecimal(inventorySpec.expected_quantity),
  "Phase 4 inventory ledger projection did not sum exactly");

  const procurementSpec = fixture.phase_four.procurement;
  const received = procurement.find((row) => row.label === procurementSpec.label);
  assert(received?.status === "received"
    && Number.isSafeInteger(received.receipt_inventory_item_id)
    && Number.isSafeInteger(received.receipt_inventory_transaction_id)
    && received.received_at_ms > 0
    && received.received_by === fixture.roles.admin,
  "Phase 4 procurement receipt provenance is incomplete");
  const receiptTransactions = transactions.filter((row) => (
    row.row_id === received.receipt_inventory_transaction_id
  ));
  assert(receiptTransactions.length === 1
    && scaledPhaseFourDecimal(receiptTransactions[0].delta)
      === scaledPhaseFourDecimal(procurementSpec.quantity),
  "Phase 4 procurement repeat created duplicate receipt transactions");

  assert(final.planner_goal_preferences.length === spec.planner_goal_rows_final
    && canonicalJson(final.planner_goal_preferences)
      === canonicalJson(initial.planner_goal_preferences),
  "Phase 4 planner goal save/clear did not restore the exact preference boundary");
  const adminDesktop = profiles.find((profile) => (
    profile.role === "admin" && profile.profile === "desktop"
  ));
  const selectedSteps = adminDesktop?.checks?.planner?.workflowSteps || [];
  assert(workflowTasks.length === selectedSteps.length
    && workflowTasks.length >= spec.workflow_tasks_minimum_added,
  "Phase 4 workflow did not create exactly one task per selected step");
  assert(new Set(workflowTasks.map((row) => row.rule_source)).size === workflowTasks.length,
    "Phase 4 workflow task projection contains duplicate rule provenance");
  const completedWorkflow = adminDesktop?.checks?.planner?.completedWorkflow;
  const completedWorkflowRow = workflowTasks.find((row) => row.public_id === completedWorkflow?.taskId);
  assert(completedWorkflow?.status === "completed"
    && completedWorkflowRow?.status === "completed"
    && completedWorkflowRow?.title === completedWorkflow.title,
  "Phase 4 workflow task did not complete through the Tasks UI and persist");

  const report = adminDesktop?.checks?.planner?.report;
  assert(report && Array.isArray(report.available_zones),
    "Phase 4 report response is incomplete");
  const alphaPlots = rowsForGarden(final.report_source_rows.plots, alphaId);
  const zoneCounts = new Map();
  for (const plot of alphaPlots.filter((row) => row.zone_code && row.plot_kind !== "container")) {
    zoneCounts.set(plot.zone_code, (zoneCounts.get(plot.zone_code) || 0) + 1);
  }
  const reportZones = report.available_zones.map((zone) => ({
    plot_count: zone.plot_count,
    zone_code: zone.zone_code,
  })).sort((left, right) => left.zone_code.localeCompare(right.zone_code));
  const sourceZones = [...zoneCounts].map(([zone_code, plot_count]) => ({
    plot_count,
    zone_code,
  })).sort((left, right) => left.zone_code.localeCompare(right.zone_code));
  assert(canonicalJson(reportZones) === canonicalJson(sourceZones),
    "Phase 4 report zone totals diverged from exact garden source rows");
  const reportTasks = rowsForGarden(final.report_source_rows.tasks, alphaId);
  const openIssues = rowsForGarden(final.report_source_rows.issues, alphaId)
    .filter((row) => ["open", "monitoring", "treating"].includes(row.status));
  assert(report.needs_attention.open_issues_count === openIssues.length,
    "Phase 4 report open-issue total diverged from source rows");
  assert(reportTasks.some((row) => row.rule_source.startsWith("workflow:")),
    "Phase 4 report source projection omitted workflow tasks");
  if (adminDesktop.checks.planner.scopedReport) {
    const scoped = adminDesktop.checks.planner.scopedReport;
    const zonePlots = rowsForGarden(final.report_source_rows.plots, alphaId)
      .filter((row) => row.zone_code === scoped.zone_code && row.plot_kind !== "container");
    assert(scoped.plot_use.total_plots === zonePlots.length,
      "Phase 4 zone report total diverged from exact plot source rows");
  }
  return {
    cross_garden_rows_unchanged: true,
    inventory_ledger_exact: true,
    procurement_receipt_exact: true,
    report_source_totals_exact: true,
    workflow_tasks_exact: true,
  };
}

function normalizePhaseFourMutationPath(pathname) {
  return pathname
    .replace(/^\/api\/inventory\/[^/]+$/, "/api/inventory/{item_id}")
    .replace(/^\/api\/inventory\/[^/]+\/transactions$/, "/api/inventory/{item_id}/transactions")
    .replace(/^\/api\/procurement\/[^/]+$/, "/api/procurement/{item_id}")
    .replace(/^\/api\/procurement\/[^/]+\/transition$/, "/api/procurement/{item_id}/transition")
    .replace(/^\/api\/tasks\/[^/]+\/action$/, "/api/tasks/{task_id}/action");
}

function assertPhaseFourAuditEvents(beforeAudit, finalAudit, profiles, fixture) {
  const beforeIds = new Set(beforeAudit.records.map((record) => record.id));
  const events = finalAudit.records.filter((record) => !beforeIds.has(record.id));
  const ownedPaths = new Set([
    "/api/inventory",
    "/api/inventory/{item_id}",
    "/api/inventory/{item_id}/transactions",
    "/api/planner/goal",
    "/api/procurement",
    "/api/procurement/{item_id}",
    "/api/procurement/{item_id}/transition",
    "/api/tasks/{task_id}/action",
    "/api/workflows/start",
  ]);
  const requests = profiles.flatMap((profile) => profile.requests.flatMap((request) => {
    if (!["DELETE", "PATCH", "POST", "PUT"].includes(request.method)) return [];
    const normalized = normalizePhaseFourMutationPath(request.path);
    if (!ownedPaths.has(normalized)) return [];
    assert(Number.isSafeInteger(request.statusCode) && isSafeRequestId(request.requestId),
      `Phase 4 mutation response evidence is incomplete: ${request.method} ${request.path}`);
    return [{
      actor_auth_type: request.actorAuthType,
      actor_role: request.actorRole,
      actor_username: request.actorUsername,
      garden_id: Number(request.gardenId),
      method: request.method,
      path: normalized,
      request_id: request.requestId,
      status_code: request.statusCode,
    }];
  }));
  const unmatched = [...requests];
  for (const event of events.filter((row) => ownedPaths.has(normalizePhaseFourMutationPath(row.path)))) {
    const normalizedEvent = { ...event, path: normalizePhaseFourMutationPath(event.path) };
    const index = unmatched.findIndex((request) => auditRecordMatchesBrowserMutation(
      normalizedEvent,
      request,
    ));
    assert(index >= 0, `Phase 4 audit event lacks an exact browser mutation: ${event.path}`);
    unmatched.splice(index, 1);
  }
  assert(unmatched.length === 0,
    `Phase 4 browser mutations lacked audit events: ${unmatched.map((row) => row.path).join(", ")}`);
  return { audit_mutations_one_to_one: true, audit_event_count: requests.length };
}

function assertPhaseFiveProfileEvidence(profiles, oracle) {
  const observed = profiles.map((profile) => `${profile.role}:${profile.profile}`);
  assert(canonicalJson(observed) === canonicalJson(oracle.phase_five.profile_order),
    `Phase 5 profile order was unexpected: ${observed.join(", ")}`);
  for (const profile of profiles) {
    assert(profile?.checks?.browser_diagnostics === true,
      `Phase 5 browser diagnostics evidence is missing: ${profile.role}:${profile.profile}`);
    assert(Array.isArray(profile?.assertions?.failed) && profile.assertions.failed.length === 0,
      `Phase 5 profile has failed assertions: ${profile.role}:${profile.profile}`);
    assert(Array.isArray(profile?.assertions?.skipped) && profile.assertions.skipped.length === 0,
      `Phase 5 profile has skipped assertions: ${profile.role}:${profile.profile}`);
    assert(typeof profile?.checks?.last_completed_step === "string"
      && profile.checks.last_completed_step,
    `Phase 5 last-completed-step evidence is missing: ${profile.role}:${profile.profile}`);
  }
  const adminDesktop = profiles.find((profile) => (
    profile.role === "admin" && profile.profile === "desktop"
  ));
  const adminMobile = profiles.find((profile) => (
    profile.role === "admin" && profile.profile === "mobile"
  ));
  const editors = profiles.filter((profile) => profile.role === "editor");
  const viewers = profiles.filter((profile) => profile.role === "viewer");
  for (const check of [
    "idle_and_absolute_session_expiry",
    "invitation_lifecycle",
    "live_role_refresh",
    "passkey_lifecycle",
    "revoked_passkey_denial",
    "totp_lifecycle",
    "settings_persistence",
    "incident_control",
  ]) {
    assert(adminDesktop?.checks?.[check] === true,
      `Phase 5 administrator desktop ${check} proof is incomplete`);
  }
  assert(adminMobile?.checks?.mobile_identity_settings === true,
    "Phase 5 administrator mobile identity settings proof is incomplete");
  for (const check of ["mobile_membership_invitation", "mobile_session_revocation"]) {
    assert(adminMobile?.checks?.[check] === true,
      `Phase 5 administrator mobile ${check} proof is incomplete`);
  }
  const editorDesktop = profiles.find((profile) => (
    profile.role === "editor" && profile.profile === "desktop"
  ));
  const editorMobile = profiles.find((profile) => (
    profile.role === "editor" && profile.profile === "mobile"
  ));
  for (const check of [
    "cross_garden_and_stale_csrf_denials",
    "passwordless_invitation",
    "passwordless_passkey_redundancy",
  ]) {
    assert(editorMobile?.checks?.[check] === true,
      `Phase 5 editor mobile ${check} proof is incomplete`);
  }
  assert(editors.length === 2 && editors.every((profile) => (
    profile.checks.editor_identity_surface === true
  )), "Phase 5 editor identity surface proof is incomplete");
  assert(viewers.length === 2 && viewers.every((profile) => (
    profile.checks.viewer_identity_surface === true
    && profile.checks.viewer_admin_controls_absent === true
  )), "Phase 5 viewer identity boundary proof is incomplete");
  return { profile_matrix_enforced: true, profile_order: observed };
}

function exactProjectionDelta(initialRows, finalRows, label) {
  assert(Array.isArray(initialRows) && Array.isArray(finalRows), `${label} projection is missing`);
  const index = (rows, boundary) => {
    const result = new Map();
    for (const row of rows) {
      assert(row && typeof row === "object" && /^[a-f0-9]{64}$/.test(row.identity_digest),
        `${label} ${boundary} row has an invalid opaque identity`);
      assert(!result.has(row.identity_digest),
        `${label} ${boundary} projection duplicated an opaque identity`);
      result.set(row.identity_digest, row);
    }
    return result;
  };
  const before = index(initialRows, "initial");
  const after = index(finalRows, "final");
  const added = [];
  const removed = [];
  const updated = [];
  for (const [identity, row] of after) {
    if (!before.has(identity)) added.push(row);
    else if (canonicalJson(before.get(identity)) !== canonicalJson(row)) {
      updated.push({ after: row, before: before.get(identity) });
    }
  }
  for (const [identity, row] of before) {
    if (!after.has(identity)) removed.push(row);
  }
  const byIdentity = (left, right) => left.identity_digest.localeCompare(right.identity_digest);
  added.sort(byIdentity);
  removed.sort(byIdentity);
  updated.sort((left, right) => byIdentity(left.after, right.after));
  return { added, removed, updated };
}

function assertPhaseFiveSessionCounts(state, label) {
  assert(Array.isArray(state.auth_users_projection)
    && Array.isArray(state.auth_sessions_projection)
    && Array.isArray(state.session_counts_by_user),
  `Phase 5 ${label} auth/session projections are missing`);
  const users = new Map(state.auth_users_projection.map((row) => [row.identity_digest, row]));
  const actual = new Map([...users].map(([identity, row]) => [identity, {
    category: row.category,
    count: 0,
    user_identity_digest: identity,
  }]));
  for (const session of state.auth_sessions_projection) {
    assert(actual.has(session.user_identity_digest),
      `Phase 5 ${label} session references an unknown opaque user identity`);
    const count = actual.get(session.user_identity_digest);
    assert(session.category === count.category,
      `Phase 5 ${label} session owner category disagrees with its user projection`);
    count.count += 1;
  }
  const expected = [...actual.values()].sort((left, right) => (
    left.user_identity_digest.localeCompare(right.user_identity_digest)
  ));
  assert(canonicalJson(state.session_counts_by_user) === canonicalJson(expected),
    `Phase 5 ${label} per-user session counts diverged from exact session rows`);
}

function phaseFiveChallengeStarts(profiles) {
  const starts = { login: 0, reauthentication: 0, registration: 0 };
  for (const request of profiles.flatMap((profile) => profile.requests || [])) {
    if (request.method !== "POST" || request.statusCode >= 400) continue;
    if (request.path === "/api/auth/passkeys/login/options") starts.login += 1;
    else if (request.path === "/api/auth/reauthenticate/passkey/options") {
      starts.reauthentication += 1;
    } else if (request.path === "/api/auth/passkeys/register/options"
      || request.path === "/api/auth/invitations/passkey/register/options") {
      starts.registration += 1;
    }
  }
  return starts;
}

function assertPhaseOneChallengeProjection(
  initialState, finalState, profiles, label = "Phase 1", { allowExpiredRemovals = false } = {},
) {
  const challengeDelta = exactProjectionDelta(
    initialState?.challenge_projection,
    finalState?.challenge_projection,
    `${label} passkey challenge`,
  );
  const expectedChallengeStarts = phaseFiveChallengeStarts(profiles).login;
  assert(Number.isSafeInteger(finalState?.snapshot_at_ms) && finalState.snapshot_at_ms > 0,
    `${label} passkey challenge boundary lacks a snapshot timestamp`);
  const removalsValid = allowExpiredRemovals
    ? challengeDelta.removed.every((row) => Number.isSafeInteger(row.expires_at_ms)
      && row.expires_at_ms <= finalState.snapshot_at_ms)
    : challengeDelta.removed.length === 0;
  assert(challengeDelta.added.length <= expectedChallengeStarts
    && removalsValid && challengeDelta.updated.length === 0,
  `${label} passkey challenge rows diverged from browser challenge starts: ${canonicalJson({
    retained: challengeDelta.added.length,
    starts: expectedChallengeStarts,
    removed: challengeDelta.removed.length,
    updated: challengeDelta.updated.length,
  })}`);
  assert(challengeDelta.added.every((row) => (
    row.flow === "authentication_denied"
    && row.owner_category === "unbound"
    && row.session_binding_present === false
    && row.invitation_binding_present === false
    && row.consumed_state === "unused"
    && row.lifetime_valid === true
    && Number.isSafeInteger(row.expires_at_ms)
  )), `${label} retained an invalid, bound, or consumed passkey challenge`);
  return {
    browser_challenge_start_count: expectedChallengeStarts,
    cleaned_before_boundary_count: expectedChallengeStarts - challengeDelta.added.length,
    retained_count: challengeDelta.added.length,
    expired_removed_identity_digests: challengeDelta.removed
      .map((row) => row.domain_identity_digest).sort(),
    retained_expired_count: challengeDelta.added.filter(
      (row) => row.expires_at_ms <= finalState.snapshot_at_ms,
    ).length,
    retained_rows_exact: true,
  };
}

function assertPhaseFiveChallengeProjection(initial, final, profiles, oracle) {
  const delta = exactProjectionDelta(
    initial.challenge_projection,
    final.challenge_projection,
    "Phase 5 passkey challenge",
  );
  assert(delta.updated.length === 0,
    "Phase 5 changed a pre-existing passkey challenge");
  if (delta.removed.length > 0) {
    assert(Number.isSafeInteger(final.snapshot_at_ms) && final.snapshot_at_ms > 0,
      "Phase 5 challenge cleanup lacks a final snapshot timestamp");
    assert(delta.removed.every((row) => (
      Number.isSafeInteger(row.expires_at_ms)
      && row.expires_at_ms <= final.snapshot_at_ms
    )), "Phase 5 removed a passkey challenge before its expiry");
  }
  const allowedFlows = new Set(oracle.phase_five.challenge_projection.allowed_flows);
  for (const row of delta.added) {
    assert(allowedFlows.has(row.flow), `Phase 5 challenge has an unexpected flow: ${row.flow}`);
    assert(row.lifetime_valid === true && row.consumed_state !== "consumed_invalid",
      "Phase 5 challenge has an invalid lifetime or consumed state");
    assert(row.owner_category !== "untracked_user",
      "Phase 5 challenge is attributed to an untracked user");
    if (row.flow === "registration" && row.invitation_binding_present) {
      assert(row.session_binding_present === false
        && ["garden", "personal_garden"].includes(row.invitation_scope)
        && row.owner_category.startsWith("phase_five_"),
      "Phase 5 invitation registration challenge attribution is invalid");
    } else if (row.flow === "registration" || row.flow === "reauthentication") {
      assert(row.session_binding_present === true
        && row.invitation_binding_present === false
        && row.owner_category !== "unbound",
      `Phase 5 ${row.flow} challenge attribution is invalid`);
    } else {
      assert(row.session_binding_present === false && row.invitation_binding_present === false,
        `Phase 5 ${row.flow} challenge unexpectedly retained a binding`);
      assert((row.flow === "authentication_denied") === (row.owner_category === "unbound"),
        `Phase 5 ${row.flow} challenge owner attribution is invalid`);
    }
  }
  const starts = phaseFiveChallengeStarts(profiles);
  const actual = {
    login: delta.added.filter((row) => (
      row.flow === "authentication" || row.flow === "authentication_denied"
    )).length,
    reauthentication: delta.added.filter((row) => row.flow === "reauthentication").length,
    registration: delta.added.filter((row) => row.flow === "registration").length,
  };
  assert(canonicalJson(actual) === canonicalJson(starts),
    `Phase 5 challenge rows diverged from browser challenge starts: ${canonicalJson({ actual, starts })}`);
  return {
    challenge_added_identity_digests: delta.added.map((row) => row.identity_digest),
    challenge_attribution_exact: true,
    challenge_count_derived_from_profiles: true,
    expired_baseline_challenge_cleanup_count: delta.removed.length,
  };
}

function assertPhaseFiveExactAuthState(initial, final, profiles, oracle) {
  assertPhaseFiveSessionCounts(initial, "initial");
  assertPhaseFiveSessionCounts(final, "final");
  const userDelta = exactProjectionDelta(
    initial.auth_users_projection,
    final.auth_users_projection,
    "Phase 5 auth user",
  );
  const expectedAdded = [...oracle.phase_five.auth_state.expected_added_user_categories].sort();
  assert(canonicalJson(userDelta.added.map((row) => row.category).sort())
    === canonicalJson(expectedAdded),
  "Phase 5 auth user additions diverged from the independent oracle");
  assert(userDelta.removed.length === 0, "Phase 5 unexpectedly removed an auth user");
  const profileCategories = new Set(oracle.phase_five.auth_state.profile_user_categories);
  assert(userDelta.updated.every(({ after }) => profileCategories.has(after.category)),
    "Phase 5 updated an auth user outside the six-profile identity set");

  const sessionDelta = exactProjectionDelta(
    initial.auth_sessions_projection,
    final.auth_sessions_projection,
    "Phase 5 auth session",
  );
  assert([...sessionDelta.added, ...sessionDelta.removed, ...sessionDelta.updated.map((row) => row.after)]
    .every((row) => profileCategories.has(row.category)),
  "Phase 5 changed a session outside the six-profile identity set");
  const initialCounts = new Map(initial.session_counts_by_user.map((row) => [
    row.user_identity_digest, row.count,
  ]));
  const finalCounts = new Map(final.session_counts_by_user.map((row) => [
    row.user_identity_digest, row.count,
  ]));
  for (const identity of new Set([...initialCounts.keys(), ...finalCounts.keys()])) {
    const added = sessionDelta.added.filter((row) => row.user_identity_digest === identity).length;
    const removed = sessionDelta.removed.filter((row) => row.user_identity_digest === identity).length;
    assert((finalCounts.get(identity) || 0) - (initialCounts.get(identity) || 0)
      === added - removed,
    "Phase 5 per-user session count delta disagreed with exact session identities");
  }
  const successfulSessionCreators = profiles.flatMap((profile) => profile.requests || []).filter(
    (request) => request.statusCode < 400 && request.method === "POST" && new Set([
      "/api/auth/login",
      "/api/auth/invitations/accept",
      "/api/auth/invitations/passkey/register/verify",
      "/api/auth/passkeys/login/verify",
    ]).has(request.path),
  ).length;
  assert(sessionDelta.added.length <= successfulSessionCreators,
    "Phase 5 added more sessions than successful browser authentication requests");
  return {
    auth_session_added_identity_digests: sessionDelta.added.map((row) => row.identity_digest),
    auth_session_removed_identity_digests: sessionDelta.removed.map((row) => row.identity_digest),
    auth_session_updated_identity_digests: sessionDelta.updated.map((row) => row.after.identity_digest),
    auth_sessions_exact: true,
    auth_user_added_identity_digests: userDelta.added.map((row) => row.identity_digest),
    auth_user_removed_identity_digests: userDelta.removed.map((row) => row.identity_digest),
    auth_user_updated_identity_digests: userDelta.updated.map((row) => row.after.identity_digest),
    auth_users_exact: true,
    per_user_session_counts_exact: true,
  };
}

function assertPhaseFiveDatabaseState(initial, final, fixture, profiles, oracle) {
  assert(initial && final, "Phase 5 semantic database boundary is missing");
  const invitee = fixture.phase_five.invitee_username;
  const viewerInvitee = fixture.phase_five.viewer_invitee_username;
  const invitation = final.invitations.find((row) => row.invitee_username === invitee);
  const invitedUser = final.users.find((row) => row.username === invitee);
  const viewerInvitation = final.invitations.find((row) => row.invitee_username === viewerInvitee);
  const invitedViewer = final.users.find((row) => row.username === viewerInvitee);
  assert(!initial.users.some((row) => row.username === invitee)
    && invitedUser?.is_active === true
    && invitedUser.role === "editor",
  "Phase 5 invitation did not create the expected active editor account");
  assert(invitation?.accepted_username === invitee
    && invitation.accepted_at_ms > 0
    && invitation.revoked_at_ms === null,
  "Phase 5 invitation acceptance state is incomplete");
  assert(!initial.users.some((row) => row.username === viewerInvitee)
    && invitedViewer?.is_active === true
    && invitedViewer.role === "viewer"
    && viewerInvitation?.accepted_username === viewerInvitee
    && viewerInvitation.accepted_at_ms > 0,
  "Phase 5 viewer invitation acceptance state is incomplete");
  assert(final.memberships.some((row) => (
    row.username === invitee && row.role === "editor"
  )), "Phase 5 invitee lacks its expected garden membership");
  assert(final.memberships.filter((row) => row.username === invitee).length === 2
    && final.memberships.some((row) => (
      row.username === invitee && row.role === "admin"
    )), "Phase 5 personal invite did not retain editor access and create one owned garden");
  assert(final.memberships.some((row) => (
    row.username === viewerInvitee
    && row.role === "viewer"
    && row.garden_slug === fixture.gardens.alpha.slug
  )), "Phase 5 viewer invitee lacks its expected garden membership");
  const admin = final.users.find((row) => row.username === fixture.roles.admin);
  assert(admin?.mfa_enabled === false
    && admin.pending_enrollment_count === 0
    && admin.unused_recovery_count === 0,
  "Phase 5 TOTP disable did not clear active and pending MFA state");
  assert(!final.passkeys.some((row) => row.username === fixture.roles.admin),
    "Phase 5 revoked administrator passkey still exists");
  assert(initial.passkeys.length === 0
    && final.passkeys.length === 1
    && final.passkeys[0].username === invitee,
  "Phase 5 passwordless invitation passkey state is not exact");
  const authEvidence = assertPhaseFiveExactAuthState(initial, final, profiles, oracle);
  const challengeEvidence = assertPhaseFiveChallengeProjection(initial, final, profiles, oracle);
  assert(canonicalJson(final.runtime_flags) === canonicalJson({
    emergency_read_only: "0",
    emergency_read_only_expires_at_ms: "0",
  }), "Phase 5 emergency read-only control was not restored to disabled state");
  assert(final.settings.some((row) => (
    row.username === fixture.roles.admin
    && row.pattern === fixture.phase_five.settings_pattern.toUpperCase()
    && row.label === fixture.phase_five.settings_label
    && row.description === fixture.phase_five.settings_description
  )), "Phase 5 user settings did not persist after reload");
  const adminDesktop = profiles.find((profile) => (
    profile.role === "admin" && profile.profile === "desktop"
  ));
  assert(adminDesktop?.checks?.invalid_invitation_side_effects === 0,
    "Phase 5 invalid invitation attempts created side effects");
  return {
    ...authEvidence,
    ...challengeEvidence,
    invitation_acceptance_exact: true,
    incident_control_restored_exact: true,
    mfa_cleanup_exact: true,
    passkey_challenge_retention_exact: true,
    passkey_added_count: final.passkeys.length - initial.passkeys.length,
    passkey_revocation_exact: true,
    settings_persistence_exact: true,
  };
}

function normalizePhaseFiveMutationPath(pathname) {
  return pathname
    .replace(/^\/api\/auth\/passkeys\/\d+$/, "/api/auth/passkeys/{passkey_id}")
    .replace(/^\/api\/auth\/sessions\/[^/]+$/, "/api/auth/sessions/{session_id}")
    .replace(/^\/api\/auth\/user-invitations\/\d+$/, "/api/auth/user-invitations/{invitation_id}")
    .replace(/^\/api\/auth\/users\/\d+$/, "/api/auth/users/{user_id}")
    .replace(/^\/api\/gardens\/\d+\/members\/\d+$/, "/api/gardens/{garden_id}/members/{user_id}");
}

function assertPhaseFiveAuditEvents(
  beforeAudit,
  finalAudit,
  profiles,
  oracle = phaseFiveOracle(),
  fixture = null,
) {
  assert(Array.isArray(beforeAudit?.records) && Array.isArray(finalAudit?.records),
    "Phase 5 audit boundary records are missing");
  const beforeById = new Map(beforeAudit.records.map((record) => [record.id, record]));
  const finalById = new Map(finalAudit.records.map((record) => [record.id, record]));
  assert(beforeById.size === beforeAudit.records.length
    && finalById.size === finalAudit.records.length,
  "Phase 5 audit boundary contains duplicate event identities");
  for (const [id, record] of beforeById) {
    assert(finalById.has(id), `Phase 5 unexpectedly removed audit event ${id}`);
    assert(canonicalJson(finalById.get(id)) === canonicalJson(record),
      `Phase 5 unexpectedly changed audit event ${id}`);
  }
  const events = finalAudit.records.filter((record) => !beforeById.has(record.id));
  const scope = oracle.phase_five.audit_scope;
  const inScope = (pathname) => scope.exact_paths.includes(pathname)
    || scope.prefixes.some((prefix) => pathname.startsWith(prefix));
  const normalize = (record) => ({
    actor_auth_type: record.actor_auth_type,
    actor_role: record.actor_role,
    actor_username: record.actor_username,
    garden_id: record.garden_id === null || record.garden_id === undefined
      ? null : Number(record.garden_id),
    method: record.method,
    path: normalizePhaseFiveMutationPath(record.path),
    request_id: record.request_id,
    status_code: record.status_code,
  });
  const requests = profiles.flatMap((profile) => (profile.requests || []).flatMap((request) => {
    const normalizedPath = normalizePhaseFiveMutationPath(request.path);
    const isIncident = request.method === scope.incident.method
      && normalizedPath === scope.incident.path
      && request.statusCode === scope.incident.status_code;
    if (!["DELETE", "PATCH", "POST", "PUT"].includes(request.method)
      || (!isIncident && (!inScope(normalizedPath) || request.statusCode >= 400))) return [];
    assert(isSafeRequestId(request.requestId),
      `Phase 5 mutation lacks a safe request ID: ${request.method} ${normalizedPath}`);
    const publicAuthRequest = new Set([
      "/api/auth/invitations/accept",
      "/api/auth/invitations/passkey/register/options",
      "/api/auth/invitations/passkey/register/verify",
      "/api/auth/login",
      "/api/auth/passkeys/login/options",
      "/api/auth/passkeys/login/verify",
    ]).has(normalizedPath);
    const invitationAcceptance = normalizedPath === "/api/auth/invitations/accept"
      || normalizedPath === "/api/auth/invitations/passkey/register/verify";
    const invitationGardenId = invitationAcceptance
      && request.gardenId !== null && request.gardenId !== undefined
      ? Number(request.gardenId) : null;
    if (publicAuthRequest) {
      assert(request.actorAuthType === "none" && request.actorRole === "anonymous"
        && request.actorUsername === "anonymous",
      `Phase 5 public auth request was not anonymous: ${normalizedPath}`);
    }
    const loginResultPath = request.statusCode === 200
      && ["/api/auth/login", "/api/auth/passkeys/login/verify"].includes(normalizedPath);
    let authActor = null;
    if (loginResultPath) {
      const result = request.authResult;
      assert(result && ["ok", "mfa_required", "mfa_setup_required", "password_change_required"]
        .includes(result.status)
        && ["admin", "editor", "viewer"].includes(result.role)
        && new Set([
          ...Object.values(fixture?.roles || {}),
          fixture?.phase_five?.invitee_username,
          fixture?.phase_five?.viewer_invitee_username,
        ]).has(result.username),
      `Phase 5 login response identity is incomplete: ${normalizedPath}`);
      if (normalizedPath === "/api/auth/login") {
        assert(request.loginUsername === result.username,
          "Phase 5 password login response username differs from submitted username");
      }
      const sessionStarted = result.status !== "mfa_required";
      assert(normalizedPath !== "/api/auth/passkeys/login/verify" || sessionStarted,
        "Phase 5 successful passkey verification did not create a session");
      authActor = sessionStarted ? {
        authType: "session", role: result.role, username: result.username,
      } : { authType: "none", role: "anonymous", username: "anonymous" };
    }
    return [{
      actor_auth_type: authActor?.authType || (publicAuthRequest ? "none" : request.actorAuthType),
      actor_role: authActor?.role || (publicAuthRequest ? "anonymous" : request.actorRole),
      actor_username: authActor?.username || (publicAuthRequest ? "anonymous" : request.actorUsername),
      garden_id: publicAuthRequest ? invitationGardenId : (
        request.gardenId === null || request.gardenId === undefined
          ? null : Number(request.gardenId)
      ),
      method: request.method,
      path: normalizedPath,
      request_id: request.requestId,
      status_code: request.statusCode,
    }];
  }));
  const expectedIncidentCount = requests.filter((request) => (
    request.method === scope.incident.method
    && request.path === scope.incident.path
    && request.status_code === scope.incident.status_code
  )).length;
  assert(expectedIncidentCount === 1,
    "Phase 5 incident control did not record exactly one expected 503 request");
  const relevantEvents = events.map(normalize).filter((event) => (
    (inScope(event.path) && event.status_code < 400)
    || (event.method === scope.incident.method
      && event.path === scope.incident.path
      && event.status_code === scope.incident.status_code)
  ));
  const unmatched = [...requests];
  for (const event of relevantEvents) {
    assert(isSafeRequestId(event.request_id),
      `Phase 5 audit event lacks a safe request ID: ${event.method} ${event.path}`);
    const index = unmatched.findIndex((request) => auditRecordMatchesBrowserMutation(
      event,
      request,
    ));
    assert(index >= 0,
      `Unexpected Phase 5 in-scope audit event: ${canonicalJson(event)}`);
    unmatched.splice(index, 1);
  }
  assert(unmatched.length === 0,
    `Phase 5 browser mutations lacked exact audit events: ${canonicalJson(unmatched)}`);
  return {
    audit_event_count: requests.length,
    audit_incident_503_correlated: true,
    audit_mutations_bound_to_requests: true,
    audit_mutations_one_to_one: true,
    audit_normalized_equality_exact: true,
  };
}

function assertUniquePhaseThreeRows(rows, key, label) {
  assert(Array.isArray(rows), `Phase 3 ${label} rows are missing`);
  const values = rows.map((row) => String(row?.[key] || ""));
  assert(values.every(Boolean) && new Set(values).size === values.length,
    `Phase 3 ${label} rows contain missing or duplicate ${key}`);
}

function assertPhaseThreeProviderUsage(rows, fixture, expectedCounts) {
  assert(Array.isArray(rows), "Phase 3 provider budget usage is missing");
  const users = expectedCounts?.users || { admin: expectedCounts };
  assert(users && typeof users === "object" && !Array.isArray(users),
    "Phase 3 provider budget user expectation is invalid");
  const usageDays = new Set(rows.map((row) => row.usage_day));
  assert((rows.length === 0 && usageDays.size === 0) || (usageDays.size === 1
    && [...usageDays].every((day) => /^\d{4}-\d{2}-\d{2}$/.test(day))),
  "Phase 3 provider budget usage day was invalid");
  const expected = [];
  for (const [feature, field] of [["ai-diagnose", "diagnose"], ["ai-identify", "identify"]]) {
    let gardenCount = 0;
    for (const [role, counts] of Object.entries(users)) {
      const requestCount = counts?.[field];
      assert(typeof fixture.roles?.[role] === "string"
        && Number.isSafeInteger(requestCount) && requestCount >= 0,
      "Phase 3 provider budget expectation is invalid");
      gardenCount += requestCount;
      if (requestCount > 0) {
        expected.push({
          feature,
          request_count: requestCount,
          scope_id: null,
          scope_type: "user",
          scope_username: fixture.roles[role],
        });
      }
    }
    if (gardenCount > 0) {
      expected.push({
        feature,
        request_count: gardenCount,
        scope_id: fixture.gardens.alpha.id,
        scope_type: "garden",
        scope_username: "",
      });
    }
  }
  const observed = rows.map((row) => ({
    feature: row.feature,
    request_count: row.request_count,
    scope_id: row.scope_type === "garden" ? row.scope_id : null,
    scope_type: row.scope_type,
    scope_username: row.scope_type === "user" ? row.scope_username : "",
  }));
  const sorted = (entries) => entries.sort((left, right) => (
    canonicalJson(left).localeCompare(canonicalJson(right))
  ));
  assert(canonicalJson(sorted(observed)) === canonicalJson(sorted(expected)),
    "Phase 3 provider budget usage did not match the AI user journeys");
  return true;
}

function assertPhaseThreeBoundaryEvidence(boundaries, initial, fixture, oracle) {
  const expected = oracle?.phase_three?.profile_boundaries;
  assert(expected && typeof expected === "object" && !Array.isArray(expected),
    "Phase 3 boundary oracle is missing");
  assert(canonicalJson(boundaries.map((boundary) => boundary.profile))
    === canonicalJson(Object.keys(expected)),
  "Phase 3 boundary order diverged from the independent oracle");
  const countFields = [
    "cleanup_jobs",
    "harvests",
    "issue_followups",
    "issue_journals",
    "issue_notifications",
    "issues",
    "journals",
    "media",
    "offline_operations",
  ];
  const profileChecks = {};
  for (const boundary of boundaries) {
    const contract = expected[boundary.profile];
    assert(contract && typeof contract === "object",
      `Phase 3 boundary oracle profile is missing: ${boundary.profile}`);
    const database = boundary.database;
    assert(database && typeof database === "object",
      `Phase 3 database boundary is missing: ${boundary.profile}`);
    for (const field of countFields) {
      assert(Array.isArray(database[field]),
        `Phase 3 ${boundary.profile} boundary is missing ${field}`);
      assert(database[field].length === contract[field],
        `Phase 3 ${boundary.profile} ${field} count diverged from the independent oracle`);
    }
    assert(database.identified_plant_count === contract.identified_plant_count,
      `Phase 3 ${boundary.profile} identified-plant lifecycle was incomplete`);
    assert(canonicalJson(database.seen_state) === canonicalJson(initial.seen_state),
      `Phase 3 ${boundary.profile} changed seeded plant observation state`);
    assertPhaseThreeProviderUsage(database.provider_usage, fixture, contract.provider_counts);
    assert(boundary.filesystem?.files?.length === contract.filesystem_files,
      `Phase 3 ${boundary.profile} media file count diverged from the independent oracle`);
    assertPhaseThreeMediaGraph(database, boundary.filesystem);
    assertUniquePhaseThreeRows(database.harvests, "public_id", `${boundary.profile} harvest`);
    assertUniquePhaseThreeRows(database.issues, "public_id", `${boundary.profile} issue`);
    assertUniquePhaseThreeRows(database.journals, "public_id", `${boundary.profile} journal`);
    assertUniquePhaseThreeRows(
      database.offline_operations,
      "operation_id",
      `${boundary.profile} offline operation`,
    );
    profileChecks[boundary.profile] = {
      database_counts_exact: true,
      media_graph_exact: true,
      provider_usage_exact: true,
      seeded_observation_state_preserved: true,
    };
  }
  return {
    boundaries_semantically_exact: true,
    boundary_media_graphs_exact: true,
    profiles: profileChecks,
  };
}

function assertPhaseThreeDatabaseState(initial, final, fixture) {
  assert(initial && final, "Phase 3 database state is missing");
  for (const key of [
    "harvests",
    "issues",
    "journals",
    "media",
    "offline_operations",
    "provider_usage",
  ]) {
    assert(Array.isArray(initial[key]) && initial[key].length === 0,
      `Phase 3 fixture unexpectedly starts with ${key}`);
  }
  assertUniquePhaseThreeRows(final.harvests, "public_id", "harvest");
  assertUniquePhaseThreeRows(final.issues, "public_id", "issue");
  assertUniquePhaseThreeRows(final.journals, "public_id", "journal");
  assertUniquePhaseThreeRows(final.offline_operations, "operation_id", "offline operation");
  const labels = new Set(Object.values(fixture.phase_three.labels));
  for (const [rows, field, label] of [
    [final.harvests, "notes", "harvest"],
    [final.issues, "title", "issue"],
    [final.journals, "title", "journal"],
  ]) {
    const counts = new Map();
    for (const row of rows) {
      const value = String(row[field] || "");
      if (labels.has(value)) counts.set(value, (counts.get(value) || 0) + 1);
    }
    assert([...counts.values()].every((count) => count === 1),
      `Phase 3 ${label} replay produced duplicate logical rows`);
  }
  assert(Array.isArray(final.cleanup_jobs) && final.cleanup_jobs.length === 0,
    "Phase 3 left unresolved media cleanup jobs");
  assert(initial.identified_plant_count === 0 && final.identified_plant_count === 0,
    "Phase 3 identified-plant lifecycle left a plant record behind");
  assert(canonicalJson(final.seen_state) === canonicalJson(initial.seen_state),
    "Phase 3 changed seeded plant observation state");

  assertPhaseThreeProviderUsage(final.provider_usage, fixture, {
    users: {
      admin: { diagnose: 2, identify: 2 },
      editor: { diagnose: 1, identify: 1 },
    },
  });

  const phaseThree = fixture.phase_three;
  assert(final.harvests.length === 1, `Phase 3 retained ${final.harvests.length} harvests`);
  const harvest = final.harvests[0];
  assert(harvest.notes === phaseThree.labels.harvest_offline
    && harvest.quantity === 0.75
    && harvest.unit === "kg"
    && harvest.occurred_on === phaseThree.date
    && canonicalJson(harvest.plant_ids) === canonicalJson([phaseThree.plant_ids.harvest])
    && canonicalJson(harvest.plot_ids) === canonicalJson([phaseThree.plot_ids.alpha]),
  "Phase 3 retained harvest did not match the offline user action");

  assert(final.issues.length === 1, `Phase 3 retained ${final.issues.length} issues`);
  const issue = final.issues[0];
  assert(issue.title === phaseThree.labels.issue_offline
    && issue.status === "open"
    && issue.follow_up_on === "2026-07-23"
    && canonicalJson(issue.plant_ids) === canonicalJson([phaseThree.plant_ids.issue])
    && canonicalJson(issue.plot_ids) === canonicalJson([phaseThree.plot_ids.alpha]),
  "Phase 3 retained issue did not match the offline user action");

  assert(final.journals.length === 1, `Phase 3 retained ${final.journals.length} scoped journals`);
  const linkedHarvestJournal = final.journals[0];
  assert(linkedHarvestJournal.event_type === "harvested"
    && linkedHarvestJournal.notes === phaseThree.labels.harvest_offline
    && linkedHarvestJournal.metadata?.source === "auto:harvest"
    && linkedHarvestJournal.metadata?.linked_harvest_entry_id === harvest.public_id
    && canonicalJson(linkedHarvestJournal.plant_ids) === canonicalJson(harvest.plant_ids)
    && canonicalJson(linkedHarvestJournal.plot_ids) === canonicalJson(harvest.plot_ids),
  "Phase 3 retained harvest journal graph was incomplete");

  const initialFollowupIds = new Set((initial.issue_followups || []).map((row) => row.public_id));
  const addedFollowups = final.issue_followups.filter((row) => !initialFollowupIds.has(row.public_id));
  assertUniquePhaseThreeRows(addedFollowups, "rule_source", "issue follow-up");
  assert(addedFollowups.length === 5,
    `Phase 3 created ${addedFollowups.length} issue follow-up tasks instead of five`);
  const followupTitleCounts = new Map();
  for (const task of addedFollowups) {
    followupTitleCounts.set(task.title, (followupTitleCounts.get(task.title) || 0) + 1);
  }
  assert(canonicalJson(Object.fromEntries([...followupTitleCounts].sort())) === canonicalJson({
    "Follow up: Dry soil": 2,
    [`Follow up: ${phaseThree.labels.issue_offline}`]: 1,
    [`Follow up: ${phaseThree.labels.issue_online}`]: 2,
  }), "Phase 3 issue follow-up task titles were unexpected");
  const pendingFollowups = addedFollowups.filter((row) => row.status === "pending");
  const expiredFollowups = addedFollowups.filter((row) => row.status === "expired");
  assert(pendingFollowups.length === 1
    && pendingFollowups[0].rule_source === `auto:issue_followup:${issue.public_id}`,
  "Phase 3 retained the wrong actionable issue follow-up");
  assert(expiredFollowups.length === 4 && expiredFollowups.every((task) => (
    task.metadata?.lifecycle?.reason === "issue_source_deleted"
      && task.metadata?.lifecycle?.source_deleted === true
      && task.metadata?.lifecycle?.source_issue_id
        === task.rule_source.replace("auto:issue_followup:", "")
  )), "Phase 3 did not retire every deleted issue follow-up with lifecycle provenance");
  for (const task of addedFollowups) {
    if (task.title === "Follow up: Dry soil") {
      assert(task.plant_ids.length === 0 && task.plot_ids.length === 0,
        "Diagnosis follow-up unexpectedly acquired plant or plot links");
    } else {
      assert(task.plant_ids.length === 1 && task.plot_ids.length === 1,
        "Tracked issue follow-up lost its plant or plot link");
    }
  }

  const initialIssueJournalIds = new Set((initial.issue_journals || []).map((row) => row.public_id));
  const addedIssueJournals = final.issue_journals.filter(
    (row) => !initialIssueJournalIds.has(row.public_id),
  );
  assertUniquePhaseThreeRows(addedIssueJournals, "public_id", "issue journal");
  const issueEventCounts = new Map();
  for (const entry of addedIssueJournals) {
    const event = entry.metadata?.issue_event;
    issueEventCounts.set(event, (issueEventCounts.get(event) || 0) + 1);
  }
  assert(canonicalJson(Object.fromEntries([...issueEventCounts].sort())) === canonicalJson({
    created: 5,
    reopened: 2,
    resolved: 2,
    updated: 2,
  }), "Phase 3 issue history journal lifecycle was not exact");

  const expiredSourceIds = new Set(expiredFollowups.map(
    (task) => task.rule_source.replace("auto:issue_followup:", ""),
  ));
  const expiredTaskIds = new Set(expiredFollowups.map((task) => task.public_id));
  const pendingSourceId = issue.public_id;
  const pendingTaskId = pendingFollowups[0].public_id;
  const scopedNotifications = final.issue_notifications.filter((notification) => (
    expiredSourceIds.has(notification.target_id)
      || expiredTaskIds.has(notification.target_id)
      || notification.target_id === pendingSourceId
      || notification.target_id === pendingTaskId
  ));
  assert(scopedNotifications.some((notification) => (
    notification.target_type === "issue"
      && notification.target_id === pendingSourceId
      && !notification.cleared
  )), "Phase 3 offline issue did not retain an actionable in-app notification");
  assert(scopedNotifications.filter((notification) => (
    expiredSourceIds.has(notification.target_id) || expiredTaskIds.has(notification.target_id)
  )).every((notification) => notification.cleared),
  "Phase 3 deleted issue or follow-up retained an actionable notification");

  const year = Number(phaseThree.date.slice(0, 4));
  const expectedRollupUnits = final.harvest_totals
    .filter((row) => row.year === year)
    .map((row) => ({ entries: row.entries, total_qty: row.total_qty, unit: row.unit }));
  const rollup = final.harvest_rollups.find((row) => row.key.endsWith(`:${year}`));
  assert(rollup && rollup.value?.year === year
    && rollup.value?.garden_id === fixture.gardens.alpha.id
    && canonicalJson(rollup.value?.by_unit) === canonicalJson(expectedRollupUnits),
  "Phase 3 harvest rollup diverged from persisted harvest totals");

  const operationSlots = phaseThree.operation_slots;
  const expectedOperationIds = [
    operationSlots.harvest,
    operationSlots.issue,
    operationSlots.journal,
    operationSlots.media,
    `${operationSlots.media}-harvest`,
    `${operationSlots.media}-issue`,
  ].sort();
  assert(canonicalJson(final.offline_operations.map((row) => row.operation_id).sort())
    === canonicalJson(expectedOperationIds),
  "Phase 3 offline operation ledger did not retain the exact create/media identities");
  const endpointCounts = new Map();
  for (const operation of final.offline_operations) {
    endpointCounts.set(operation.endpoint, (endpointCounts.get(operation.endpoint) || 0) + 1);
  }
  assert(canonicalJson(Object.fromEntries([...endpointCounts].sort())) === canonicalJson({
    harvest: 1,
    issues: 1,
    journal: 1,
    media_upload: 3,
  }), "Phase 3 offline operation endpoint accounting was unexpected");

  assert(new Set(final.media.map((row) => row.asset_id)).size === 2,
    "Phase 3 retained an unexpected number of media assets");
  assert(final.media.length === 2
    && final.media.some((row) => row.target_type === "issue" && row.target_id === issue.public_id)
    && final.media.some((row) => (
      row.target_type === "harvest_entry" && row.target_id === harvest.public_id
    )),
  "Phase 3 retained media links did not match the live offline records");
  return {
    cleanup_jobs_drained: true,
    harvest_rollup_matches_rows: true,
    issue_followup_lifecycle_exact: true,
    issue_history_lifecycle_exact: true,
    logical_rows_unique: true,
    offline_operation_count: final.offline_operations.length,
    offline_operation_ledger_exact: true,
    provider_budget_usage_exact: true,
    retained_records_exact: true,
  };
}

function assertPhaseThreeMediaGraph(databaseState, mediaState) {
  const expected = new Set();
  const expectedBytes = new Map();
  for (const asset of databaseState.media) {
    for (const [key, bytes] of [
      [asset.storage_key, asset.bytes],
      [asset.preview_storage_key, asset.preview_bytes],
    ]) {
      assert(typeof key === "string" && /^(?:original|preview)\//.test(key)
        && !key.split("/").includes(".."),
      `Phase 3 database contains an unsafe media storage key: ${String(key)}`);
      expected.add(key);
      assert(Number.isSafeInteger(bytes) && bytes > 0,
        `Phase 3 database contains an invalid media byte count: ${key}`);
      const previous = expectedBytes.get(key);
      assert(previous === undefined || previous === bytes,
        `Phase 3 linked media rows disagree on persisted bytes: ${key}`);
      expectedBytes.set(key, bytes);
    }
  }
  const actual = mediaState.files.map((file) => file.path);
  assert(canonicalJson([...expected].sort()) === canonicalJson(actual),
    `Phase 3 media database/filesystem graph diverged: expected ${[...expected].sort().join(", ")}; found ${actual.join(", ")}`);
  for (const file of mediaState.files) {
    assert(file.bytes === expectedBytes.get(file.path),
      `Phase 3 media byte count diverged for ${file.path}`);
  }
  return {
    database_storage_keys: expected.size,
    filesystem_files: actual.length,
    graph_exact: true,
    temporary_files_absent: true,
  };
}

function filesystemState() {
  return {
    artifacts: fs.readdirSync(ARTIFACT_DIR).sort(),
    downloads: directoryState(process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_DOWNLOAD_DIR),
    media: mediaDirectoryState(process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_MEDIA_DIR),
    terrain: directoryState(process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_TERRAIN_DIR),
  };
}

function safeFailure(error) {
  let message = error instanceof Error ? error.message : String(error);
  const redactions = [PASSWORD, process.env.DATABASE_URL || "", process.env.GARDENOPS_DISPOSABLE_POSTGRES_URL || ""];
  for (const value of redactions) {
    if (value) message = message.split(value).join("[redacted]");
  }
  return sanitizeDiagnostic(redactTokenShapedSecrets(message));
}

function writePrivateFailure(error) {
  const logDirectory = process.env.GARDENOPS_LOGS_DIR || "";
  if (!logDirectory) return;
  let detail = error instanceof Error
    ? (error.stack || `${error.name}: ${error.message}`)
    : String(error);
  const redactions = [
    PASSWORD,
    process.env.DATABASE_URL || "",
    process.env.GARDENOPS_DISPOSABLE_POSTGRES_URL || "",
  ];
  for (const value of redactions) {
    if (value) detail = detail.split(value).join("[redacted]");
  }
  detail = redactTokenShapedSecrets(detail);
  try {
    const failureLog = path.join(logDirectory, "complete-journeys-browser-error.log");
    fs.appendFileSync(
      failureLog,
      `${new Date().toISOString()} ${detail}\n`,
      { encoding: "utf8", mode: 0o600 },
    );
    fs.chmodSync(failureLog, 0o600);
  } catch {
    // Failure evidence is best effort and must never replace the original error.
  }
}

function safeIdentifier(value) {
  const text = String(value || "");
  return redactTokenShapedSecrets(text) === text && /^[A-Za-z0-9_.-]{1,100}$/.test(text)
    ? text
    : sanitizeDiagnostic(text);
}

function safeUtcTimestamp(value) {
  const text = String(value || "");
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{3}))?Z$/.exec(text);
  if (!match) return safeIdentifier(text);
  const timestamp = Date.parse(text);
  const canonical = `${match[1]}.${match[2] || "000"}Z`;
  return Number.isFinite(timestamp) && new Date(timestamp).toISOString() === canonical
    ? text
    : safeIdentifier(text);
}

function canonicalJson(value) {
  if (Array.isArray(value)) return `[${value.map((item) => canonicalJson(item)).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().map((key) => (
      `${JSON.stringify(key)}:${canonicalJson(value[key])}`
    )).join(",")}}`;
  }
  return JSON.stringify(value) ?? "null";
}

function sha256(value) {
  return crypto.createHash("sha256").update(value).digest("hex");
}

function isElfExecutable(filePath) {
  try {
    const descriptor = fs.openSync(filePath, "r");
    try {
      const magic = Buffer.alloc(4);
      return fs.readSync(descriptor, magic, 0, magic.length, 0) === magic.length
        && magic.equals(Buffer.from([0x7f, 0x45, 0x4c, 0x46]));
    } finally {
      fs.closeSync(descriptor);
    }
  } catch {
    return false;
  }
}

function resolveChromiumExecutable(launcherPath) {
  const candidates = [];
  if (fs.existsSync(launcherPath)) candidates.push(fs.realpathSync.native(launcherPath));
  candidates.push(
    "/usr/lib/chromium/chromium",
    "/usr/lib/chromium-browser/chromium-browser",
  );
  return candidates.find((candidate) => isElfExecutable(candidate)) || launcherPath;
}

function sha256File(filePath) {
  const digest = crypto.createHash("sha256");
  const descriptor = fs.openSync(filePath, "r");
  const buffer = Buffer.allocUnsafe(1024 * 1024);
  try {
    for (;;) {
      const count = fs.readSync(descriptor, buffer, 0, buffer.length, null);
      if (count === 0) break;
      digest.update(buffer.subarray(0, count));
    }
  } finally {
    fs.closeSync(descriptor);
  }
  return digest.digest("hex");
}

function fileBinding(filePath) {
  const stat = fs.statSync(filePath);
  assert(stat.isFile(), `Evidence binding is not a file: ${path.basename(filePath)}`);
  return {
    sha256: sha256File(filePath),
    size_bytes: stat.size,
  };
}

function resolvedExecutableBinding(filePath, label = "executable") {
  const resolvedPath = fs.realpathSync.native(filePath);
  assert(resolvedPath === filePath, `${label} binding must use its resolved path`);
  assert(isElfExecutable(resolvedPath), `${label} binding must identify an ELF binary`);
  return {
    ...fileBinding(resolvedPath),
    resolved_regular_file: true,
  };
}

function installedPythonDependencyMetadata() {
  const output = execFileSync(
    path.join(ROOT, ".venv", "bin", "python"),
    [
      "-I",
      "-c",
      [
        "import importlib.metadata as metadata, json, re",
        "items = sorted((re.sub(r'[-_.]+', '-', dist.metadata['Name']).lower(), dist.version) for dist in metadata.distributions() if dist.metadata.get('Name'))",
        "print(json.dumps(items, separators=(',', ':')))",
      ].join("; "),
    ],
    { cwd: ROOT, encoding: "utf8", env: { PATH: process.env.PATH || "/usr/bin:/bin" } },
  );
  const packages = JSON.parse(output);
  assert(Array.isArray(packages) && packages.every((entry) => Array.isArray(entry)
    && entry.length === 2 && typeof entry[0] === "string" && typeof entry[1] === "string"),
  "Installed Python dependency metadata is invalid");
  return {
    package_count: packages.length,
    packages_sha256: sha256(canonicalJson(packages)),
  };
}

function normalizedNodeDependencyTree(dependencies) {
  if (!dependencies || typeof dependencies !== "object") return {};
  return Object.fromEntries(Object.entries(dependencies).sort(([left], [right]) => (
    left.localeCompare(right)
  )).filter(([, value]) => (
    value && typeof value === "object" && typeof value.version === "string"
  )).map(([name, value]) => {
    assert(value && typeof value === "object" && typeof value.version === "string",
      `Installed Node dependency metadata is invalid for ${name}`);
    return [name, {
      dependencies: normalizedNodeDependencyTree(value.dependencies),
      version: value.version,
    }];
  }));
}

function countNodeDependencies(tree) {
  return Object.values(tree).reduce((count, value) => (
    count + 1 + countNodeDependencies(value.dependencies)
  ), 0);
}

function installedNodeDependencyMetadata() {
  const metadataHome = path.join(path.dirname(process.env.GARDENOPS_LOGS_DIR), "node-metadata-home");
  fs.mkdirSync(metadataHome, { mode: 0o700, recursive: true });
  const output = execFileSync("npm", ["ls", "--all", "--json", "--ignore-scripts", "--no-audit", "--no-fund"], {
    cwd: path.join(ROOT, "frontend"),
    encoding: "utf8",
    env: {
      HOME: metadataHome,
      LANG: process.env.LANG || "C.UTF-8",
      NPM_CONFIG_USERCONFIG: path.join(metadataHome, "npmrc"),
      PATH: process.env.PATH || "/usr/bin:/bin",
      TMPDIR: process.env.TMPDIR || "/tmp",
    },
  });
  const payload = JSON.parse(output);
  assert(!Array.isArray(payload.problems) || payload.problems.length === 0,
    "Installed Node dependency metadata reports dependency problems");
  const dependencies = normalizedNodeDependencyTree(payload.dependencies);
  return {
    package_count: countNodeDependencies(dependencies),
    tree_sha256: sha256(canonicalJson(dependencies)),
  };
}

function evidenceBinding() {
  const packageJson = readJson(path.join(ROOT, "frontend", "package.json"));
  const packageLockPath = path.join(ROOT, "frontend", "package-lock.json");
  const packageLock = readJson(packageLockPath);
  const uvLockPath = path.join(ROOT, "uv.lock");
  const uvLock = fs.readFileSync(uvLockPath, "utf8");
  const uvLockVersionMatch = /^version\s*=\s*(?:"([^"]+)"|([0-9]+))/m.exec(uvLock);
  const uvLockVersion = uvLockVersionMatch?.[1] || uvLockVersionMatch?.[2] || "";
  const pythonExecutable = fs.realpathSync.native(path.join(ROOT, ".venv", "bin", "python"));
  const nodeExecutable = fs.realpathSync.native(process.execPath);
  const oracle = phaseTwoOracle();
  return {
    fixture: fileBinding(FIXTURE_PATH),
    lockfiles: {
      frontend_package_lock: {
        ...fileBinding(packageLockPath),
        format_version: packageLock.lockfileVersion,
      },
      uv_lock: {
        ...fileBinding(uvLockPath),
        format_version: uvLockVersion,
      },
    },
    oracle: {
      ...fileBinding(PHASE_TWO_ORACLE_PATH),
      schema_version: oracle.schema_version,
    },
    runtime: {
      node_version: process.version,
      platform: process.platform,
      architecture: process.arch,
      frontend_package_version: String(packageJson.version || ""),
      playwright_core_version: String(packageJson.devDependencies?.["playwright-core"] || ""),
      chromium_launcher: fileBinding(fs.realpathSync.native(CHROMIUM_LAUNCHER)),
      chromium_executable: resolvedExecutableBinding(CHROMIUM_EXECUTABLE),
      chromium_version: null,
      dependency_lock_verified: process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_LOCK_VERIFIED === "true",
      node_executable: resolvedExecutableBinding(nodeExecutable, "Node executable"),
      node_dependencies: installedNodeDependencyMetadata(),
      python_dependencies: installedPythonDependencyMetadata(),
      python_executable: resolvedExecutableBinding(pythonExecutable, "Python executable"),
    },
  };
}

function isSafeRequestId(value) {
  return /^[A-Za-z0-9._-]{1,64}$/.test(String(value || ""));
}

function canonicalProjectionDigests(manifest) {
  const projection = {
    database: manifest.database,
    evidence_binding: manifest.evidence_binding,
    profiles: manifest.profiles,
    review_gate: manifest.review_gate,
    trace_artifacts: manifest.trace_artifacts,
  };
  const auditProjection = projection.database?.audit_projection;
  if (manifest.status === "passed") {
    assert(
      auditProjection && typeof auditProjection === "object"
        && Array.isArray(auditProjection.events),
      "Passed manifest is missing its sanitized audit projection",
    );
  }
  return {
    audit_snapshot: auditProjection && typeof auditProjection === "object"
      ? sha256(canonicalJson(auditProjection))
      : null,
    final_database: sha256(canonicalJson(projection.database)),
    final_projection: sha256(canonicalJson(projection)),
    profiles: sha256(canonicalJson(projection.profiles)),
  };
}

function auditManifestProjection(auditState) {
  assert(auditState && typeof auditState === "object", "Audit manifest projection is missing");
  assert(Array.isArray(auditState.events), "Audit manifest event histogram is missing");
  for (const [label, value] of [
    ["expected login count", auditState.expected_login_count],
    ["expected Phase 1 snapshot count", auditState.expected_phase_one_snapshot_count],
    ["total count", auditState.total_count],
  ]) {
    assert(Number.isSafeInteger(value) && value >= 0,
      `Audit manifest ${label} is invalid`);
  }
  const events = auditState.events.map((event) => {
    assert(Number.isSafeInteger(event?.count) && event.count > 0,
      "Audit manifest event count is invalid");
    assert(["DELETE", "GET", "HEAD", "PATCH", "POST", "PUT"].includes(event?.method),
      "Audit manifest event method is invalid");
    const eventPath = normalizeAuditProjectionPath(event?.path);
    assert(eventPath !== null, "Audit manifest event path is invalid");
    assert(Number.isSafeInteger(event?.status_code)
      && event.status_code >= 100 && event.status_code <= 599,
    "Audit manifest event status is invalid");
    return {
      count: event.count,
      method: event.method,
      path: eventPath,
      status_code: event.status_code,
    };
  }).sort((left, right) => auditEventKey(left).localeCompare(auditEventKey(right)));
  const projection = {
    events,
    expected_login_count: auditState.expected_login_count,
    expected_phase_one_snapshot_count: auditState.expected_phase_one_snapshot_count,
    total_count: auditState.total_count,
  };
  assert(
    projection.events.reduce((total, event) => total + event.count, 0)
      === projection.total_count,
    "Audit manifest projection total disagrees with its event histogram",
  );
  return projection;
}

function normalizeAuditProjectionPath(value) {
  const pathname = String(value || "");
  const normalizedPhaseFivePath = normalizePhaseFiveMutationPath(pathname);
  if (new Set([
    "/api/admin/provider-settings",
    "/api/auth/emergency-read-only",
    "/api/auth/invitations/accept",
    "/api/auth/invitations/passkey/register/options",
    "/api/auth/invitations/passkey/register/verify",
    "/api/auth/invitations/peek",
    "/api/auth/logout",
    "/api/auth/me/settings",
    "/api/auth/mfa/disable",
    "/api/auth/mfa/recovery-codes/regenerate",
    "/api/auth/mfa/totp/cancel",
    "/api/auth/mfa/totp/confirm",
    "/api/auth/mfa/totp/start",
    "/api/auth/passkeys/{passkey_id}",
    "/api/auth/passkeys/login/options",
    "/api/auth/passkeys/login/verify",
    "/api/auth/passkeys/prompt/dismiss",
    "/api/auth/passkeys/register/options",
    "/api/auth/passkeys/register/verify",
    "/api/auth/reauthenticate/passkey/options",
    "/api/auth/reauthenticate/passkey/verify",
    "/api/auth/sessions/{session_id}",
    "/api/auth/user-invitations",
    "/api/auth/user-invitations/{invitation_id}",
    "/api/auth/users/{user_id}",
    "/api/gardens/{garden_id}/members/{user_id}",
    "/api/gardens/{garden_id}/complete-onboarding",
    "/api/gardens/{garden_id}/invitations",
  ]).has(normalizedPhaseFivePath)) {
    return normalizedPhaseFivePath;
  }
  if (
    pathname === "/api/media/summaries"
    || phaseOneAuditExpectedEvents(0).some((event) => event.path === pathname)
  ) {
    return pathname;
  }
  if (new Set([
    "/api/ai/diagnose-plant",
    "/api/ai/garden-chat",
    "/api/ai/identify-plant",
    "/api/auth/login",
    "/api/attention/preferences",
    "/api/calendar/preferences",
    "/api/calendar/manual-events",
    "/api/calendar/subscriptions",
    "/api/client-errors",
    "/api/harvest",
    "/api/issues",
    "/api/journal",
    "/api/media/upload",
    "/api/notifications",
    "/api/notifications/preferences",
    "/api/inventory",
    "/api/planner/goal",
    "/api/plants",
    "/api/procurement",
    "/api/tasks",
    "/api/tasks/batch-action",
    "/api/weather/check",
    "/api/workflows/start",
  ]).has(pathname)) {
    return pathname;
  }
  const parameterizedRoutes = [
    [
      /^\/api\/gardens\/(?:\d+|\{garden_id\})\/containers$/,
      () => "/api/gardens/{garden_id}/containers",
    ],
    [
      /^\/api\/gardens\/(?:\d+|\{garden_id\})\/containers\/[^/?#]+$/,
      () => "/api/gardens/{garden_id}/containers/{plot_id}",
    ],
    [
      /^\/api\/plots\/[^/?#]+\/plants\/[^/?#]+\/move\/[^/?#]+$/,
      () => "/api/plots/{from_plot_id}/plants/{created_plant_id}/move/{to_plot_id}",
    ],
    [
      /^\/api\/attention\/items\/[^/?#]+\/(read|dismiss|snooze|restore)$/,
      (match) => `/api/attention/items/{item_id}/${match[1]}`,
    ],
    [
      /^\/api\/attention\/outcomes\/[^/?#]+\/restore$/,
      () => "/api/attention/outcomes/{outcome_id}/restore",
    ],
    [
      /^\/api\/calendar\/manual-events\/[^/?#]+$/,
      () => "/api/calendar/manual-events/{event_id}",
    ],
    [
      /^\/api\/calendar\/subscriptions\/[^/?#]+$/,
      () => "/api/calendar/subscriptions/{subscription_id}",
    ],
    [
      /^\/api\/notifications\/[^/?#]+(?:\/(dismiss|read))?$/,
      (match) => `/api/notifications/{notification_id}${match[1] ? `/${match[1]}` : ""}`,
    ],
    [
      /^\/api\/tasks\/[^/?#]+\/action$/,
      () => "/api/tasks/{task_id}/action",
    ],
    [
      /^\/api\/weather\/alerts\/[^/?#]+\/dismiss$/,
      () => "/api/weather/alerts/{alert_id}/dismiss",
    ],
    [
      /^\/api\/plots\/[^/?#]+\/plants\/[^/?#]+$/,
      () => "/api/plots/{plot_id}/plants/{created_plant_id}",
    ],
    [
      /^\/api\/plants\/[^/?#]+$/,
      () => "/api/plants/{created_plant_id}",
    ],
    [
      /^\/api\/journal\/[^/?#]+$/,
      () => "/api/journal/{entry_id}",
    ],
    [
      /^\/api\/issues\/[^/?#]+\/resolve$/,
      () => "/api/issues/{issue_id}/resolve",
    ],
    [
      /^\/api\/issues\/[^/?#]+$/,
      () => "/api/issues/{issue_id}",
    ],
    [
      /^\/api\/harvest\/[^/?#]+$/,
      () => "/api/harvest/{entry_id}",
    ],
    [
      /^\/api\/media\/plants\/[^/?#]+\/cover$/,
      () => "/api/media/plants/{plant_id}/cover",
    ],
    [
      /^\/api\/media\/[^/?#]+\/links$/,
      () => "/api/media/{asset_id}/links",
    ],
    [
      /^\/api\/media\/[^/?#]+$/,
      () => "/api/media/{asset_id}",
    ],
    [
      /^\/api\/inventory\/[^/?#]+\/transactions$/,
      () => "/api/inventory/{item_id}/transactions",
    ],
    [
      /^\/api\/inventory\/[^/?#]+$/,
      () => "/api/inventory/{item_id}",
    ],
    [
      /^\/api\/procurement\/[^/?#]+\/transition$/,
      () => "/api/procurement/{item_id}/transition",
    ],
    [
      /^\/api\/procurement\/[^/?#]+$/,
      () => "/api/procurement/{item_id}",
    ],
  ];
  for (const [pattern, projection] of parameterizedRoutes) {
    const match = pattern.exec(pathname);
    if (match) return projection(match);
  }
  return null;
}

function assertWholeTableProjectionCoverage(initial, final, allowedTables) {
  assert(initial && typeof initial === "object", "Initial whole-table projection is missing");
  assert(final && typeof final === "object", "Final whole-table projection is missing");
  const initialTables = Object.keys(initial).sort();
  const finalTables = Object.keys(final).sort();
  assert(canonicalJson(initialTables) === canonicalJson(finalTables),
    "Whole-table projection coverage changed during the run");
  for (const table of allowedTables) {
    assert(Object.hasOwn(initial, table) && Object.hasOwn(final, table),
      `Allowed table lacks a whole-table projection: ${table}`);
  }
  for (const [boundary, projection] of [["initial", initial], ["final", final]]) {
    for (const [table, evidence] of Object.entries(projection)) {
      assert(Number.isSafeInteger(evidence?.count) && evidence.count >= 0,
        `${boundary} whole-table count is invalid: ${table}`);
      assert(/^[a-f0-9]{32}$/.test(String(evidence?.digest || "")),
        `${boundary} whole-table digest is invalid: ${table}`);
      assert(Array.isArray(evidence?.row_digests)
        && evidence.row_digests.length === evidence.count
        && evidence.row_digests.every((digest) => /^[a-f0-9]{32}$/.test(String(digest)))
        && canonicalJson(evidence.row_digests) === canonicalJson([...evidence.row_digests].sort()),
      `${boundary} whole-table row digest projection is invalid: ${table}`);
      assert(Array.isArray(evidence?.identity_columns) && evidence.identity_columns.length > 0
        && evidence.identity_columns.every((column) => /^[a-z_][a-z0-9_]*$/.test(String(column)))
        && new Set(evidence.identity_columns).size === evidence.identity_columns.length,
      `${boundary} whole-table stable identity columns are invalid: ${table}`);
      assert(Array.isArray(evidence?.row_projections)
        && evidence.row_projections.length === evidence.count
        && evidence.row_projections.every((row) => (
          /^[a-f0-9]{64}$/.test(String(row?.identity_digest || ""))
          && /^[a-f0-9]{64}$/.test(String(row?.row_digest || ""))
        ))
        && canonicalJson(evidence.row_projections) === canonicalJson([...evidence.row_projections].sort(
          (left, right) => `${left.identity_digest}:${left.row_digest}`
            .localeCompare(`${right.identity_digest}:${right.row_digest}`),
        ))
        && new Set(evidence.row_projections.map((row) => row.identity_digest)).size
          === evidence.row_projections.length,
      `${boundary} whole-table stable row projection is invalid: ${table}`);
    }
  }
  for (const table of initialTables) {
    assert(canonicalJson(initial[table].identity_columns) === canonicalJson(final[table].identity_columns),
      `Whole-table stable identity columns changed during the run: ${table}`);
  }
  return {
    all_public_domain_tables_projected: true,
    projected_table_count: finalTables.length,
  };
}

function rowDigestMultisetDelta(before, after) {
  const counts = new Map();
  for (const digest of before) counts.set(digest, (counts.get(digest) || 0) - 1);
  for (const digest of after) counts.set(digest, (counts.get(digest) || 0) + 1);
  const added = [];
  const removed = [];
  for (const [digest, count] of counts) {
    for (let index = 0; index < Math.abs(count); index += 1) {
      (count > 0 ? added : removed).push(digest);
    }
  }
  return { added: added.sort(), removed: removed.sort() };
}

function stableRowIdentityDelta(before, after) {
  const beforeByIdentity = new Map(before.map((row) => [row.identity_digest, row.row_digest]));
  const afterByIdentity = new Map(after.map((row) => [row.identity_digest, row.row_digest]));
  assert(beforeByIdentity.size === before.length && afterByIdentity.size === after.length,
    "Whole-table stable row projection duplicated an identity");
  const added = [];
  const removed = [];
  const updated = [];
  for (const [identityDigest, beforeDigest] of beforeByIdentity) {
    if (!afterByIdentity.has(identityDigest)) {
      removed.push({ before_row_digest: beforeDigest, identity_digest: identityDigest });
      continue;
    }
    const afterDigest = afterByIdentity.get(identityDigest);
    if (afterDigest !== beforeDigest) {
      updated.push({
        after_row_digest: afterDigest,
        before_row_digest: beforeDigest,
        identity_digest: identityDigest,
      });
    }
  }
  for (const [identityDigest, afterDigest] of afterByIdentity) {
    if (!beforeByIdentity.has(identityDigest)) {
      added.push({ after_row_digest: afterDigest, identity_digest: identityDigest });
    }
  }
  const sortRows = (rows) => rows.sort((left, right) => (
    left.identity_digest.localeCompare(right.identity_digest)
  ));
  return { added: sortRows(added), removed: sortRows(removed), updated: sortRows(updated) };
}

function expectedPhaseTwoUpdatedTaskIdentityDigests(fixture, domainTables) {
  const identityColumns = domainTables?.garden_tasks?.identity_columns;
  assert(canonicalJson(identityColumns) === canonicalJson(["public_id"]),
    "Phase 2 task stable identity is not public_id");
  const taskKeys = [
    "batch_a",
    "batch_b",
    "bloom_desktop",
    "bloom_mobile",
    "editor_offline",
    "editor_prune",
    "fertilize_grouped",
    "fertilize_mobile",
    "plot_drawer",
    "prune_desktop",
    "rain_outdoor",
    "snooze_correction",
    "stale_generated_water",
    "stale_manual_water",
  ];
  const taskIds = taskKeys.map((key) => fixture?.phase_two?.task_ids?.[key]);
  assert(taskIds.every((taskId) => typeof taskId === "string" && taskId)
    && new Set(taskIds).size === taskIds.length,
  "Phase 2 expected task mutation identities are invalid");
  return taskIds.map((publicId) => sha256(canonicalJson({ public_id: publicId }))).sort();
}

function assertExpectedIdentityDigests(contract, field, rows, table) {
  if (!Array.isArray(contract[field])) return;
  const expected = [...contract[field]].map(String).sort();
  assert(expected.every((digest) => /^[a-f0-9]{64}$/.test(digest))
    && new Set(expected).size === expected.length,
  `Whole-table ${field} accounting is invalid: ${table}`);
  const actual = rows.map((row) => row.identity_digest).sort();
  assert(canonicalJson(actual) === canonicalJson(expected),
    `Whole-table mutation changed the wrong stable row identity: ${table}:${field}`);
}

function assertWholeTableMutationAccounting(initial, final, allowedTables, accounting) {
  assertWholeTableProjectionCoverage(initial, final, allowedTables);
  assert(accounting && typeof accounting === "object" && !Array.isArray(accounting),
    "Whole-table mutation accounting is missing");
  const allowed = new Set(allowedTables);
  const changedTables = {};
  for (const table of Object.keys(initial).sort()) {
    const delta = rowDigestMultisetDelta(initial[table].row_digests, final[table].row_digests);
    const identityDelta = stableRowIdentityDelta(
      initial[table].row_projections,
      final[table].row_projections,
    );
    if (delta.added.length === 0 && delta.removed.length === 0) {
      assert(identityDelta.added.length === 0 && identityDelta.removed.length === 0
        && identityDelta.updated.length === 0,
      `Whole-table digest and stable identity projections disagree: ${table}`);
      continue;
    }
    const contract = accounting[table];
    assert(allowed.has(table), `Whole-table mutation changed an unallowed table: ${table}`);
    assert(contract && typeof contract === "object" && contract.allow_row_delta === true,
      `Whole-table mutation lacks independent accounting: ${table}`);
    for (const [field, actual] of [["max_added", delta.added.length], ["max_removed", delta.removed.length]]) {
      if (Number.isSafeInteger(contract[field])) {
        assert(actual <= contract[field],
          `Whole-table mutation exceeded independent ${field} accounting: ${table}`);
      }
    }
    for (const [field, actual] of [
      ["expected_added", delta.added.length],
      ["expected_removed", delta.removed.length],
    ]) {
      if (Number.isSafeInteger(contract[field])) {
        assert(actual === contract[field],
          `Whole-table mutation diverged from independent ${field} accounting: ${table}`);
      }
    }
    for (const [field, actual] of [
      ["expected_identity_added", identityDelta.added.length],
      ["expected_identity_removed", identityDelta.removed.length],
      ["expected_identity_updated", identityDelta.updated.length],
    ]) {
      if (Number.isSafeInteger(contract[field])) {
        assert(actual === contract[field],
          `Whole-table mutation diverged from independent ${field} accounting: ${table}`);
      }
    }
    assertExpectedIdentityDigests(contract, "expected_added_identity_digests", identityDelta.added, table);
    assertExpectedIdentityDigests(contract, "expected_removed_identity_digests", identityDelta.removed, table);
    assertExpectedIdentityDigests(contract, "expected_updated_identity_digests", identityDelta.updated, table);
    changedTables[table] = {
      added: delta.added.length,
      identity_changes: identityDelta,
      identity_rows_added: identityDelta.added.length,
      identity_rows_removed: identityDelta.removed.length,
      identity_rows_updated: identityDelta.updated.length,
      removed: delta.removed.length,
      evidence: String(contract.evidence || ""),
    };
  }
  for (const [table, contract] of Object.entries(accounting)) {
    assert(allowed.has(table), `Whole-table accounting names an unallowed table: ${table}`);
    assert(contract && typeof contract === "object" && contract.allow_row_delta === true,
      `Whole-table accounting contract is invalid: ${table}`);
    const delta = rowDigestMultisetDelta(
      initial[table].row_digests,
      final[table].row_digests,
    );
    const identityDelta = stableRowIdentityDelta(
      initial[table].row_projections,
      final[table].row_projections,
    );
    for (const [field, actual] of [
      ["expected_added", delta.added.length],
      ["expected_removed", delta.removed.length],
    ]) {
      if (Number.isSafeInteger(contract[field])) {
        assert(actual === contract[field],
          `Whole-table mutation diverged from independent ${field} accounting: ${table}`);
      }
    }
    for (const [field, actual] of [
      ["expected_identity_added", identityDelta.added.length],
      ["expected_identity_removed", identityDelta.removed.length],
      ["expected_identity_updated", identityDelta.updated.length],
    ]) {
      if (Number.isSafeInteger(contract[field])) {
        assert(actual === contract[field],
          `Whole-table mutation diverged from independent ${field} accounting: ${table}`);
      }
    }
    assertExpectedIdentityDigests(contract, "expected_added_identity_digests", identityDelta.added, table);
    assertExpectedIdentityDigests(contract, "expected_removed_identity_digests", identityDelta.removed, table);
    assertExpectedIdentityDigests(contract, "expected_updated_identity_digests", identityDelta.updated, table);
  }
  return {
    changed_tables: changedTables,
    independent_accounting_enforced: true,
  };
}

function assertPhaseOneExactSideEffects(initial, final, initialState, finalState, fixture) {
  const tables = new Set(PHASE_ONE_EXACT_SIDE_EFFECT_TABLES);
  const projection = (domainTables) => Object.fromEntries(
    [...tables].map((table) => [table, domainTables[table]]),
  );
  const providerRowCount = 0;
  const accounting = {
    ...PHASE_ONE_EXACT_FIXED_SIDE_EFFECT_ACCOUNTING,
    provider_daily_usage: {
      allow_row_delta: true,
      evidence: "phase_one_no_provider_usage",
      expected_added: providerRowCount,
      expected_identity_added: providerRowCount,
      expected_identity_removed: 0,
      expected_identity_updated: 0,
      expected_removed: 0,
    },
  };
  return assertWholeTableMutationAccounting(
    projection(initial),
    projection(final),
    tables,
    accounting,
  );
}

function assertExpiredPasskeyChallengeCleanup(initial, final, label) {
  const beforeAuth = initial?.phase_five_state;
  const afterAuth = final?.phase_five_state;
  assert(Number.isSafeInteger(afterAuth?.snapshot_at_ms) && afterAuth.snapshot_at_ms > 0,
    `${label} cleanup boundary lacks a snapshot timestamp`);
  const challengeDelta = exactProjectionDelta(
    beforeAuth?.challenge_projection, afterAuth.challenge_projection,
    `${label} passkey challenge`,
  );
  assert(challengeDelta.updated.length === 0
    && challengeDelta.removed.every((row) => Number.isSafeInteger(row.expires_at_ms)
      && row.expires_at_ms <= afterAuth.snapshot_at_ms
      && /^[a-f0-9]{64}$/.test(row.domain_identity_digest)),
  `${label} removed a passkey challenge before expiry or changed an existing challenge`);
  const challengeRemoved = challengeDelta.removed.map((row) => row.domain_identity_digest).sort();
  const domainChallengeDelta = stableRowIdentityDelta(
    initial.domain_tables.auth_passkey_challenges.row_projections,
    final.domain_tables.auth_passkey_challenges.row_projections,
  );
  assert(canonicalJson(domainChallengeDelta.removed.map((row) => row.identity_digest).sort())
    === canonicalJson(challengeRemoved),
  `${label} passkey cleanup changed a different database row`);
  return challengeRemoved;
}

function assertPhaseThreeExpiryCleanup(initial, final, phaseTwoRan) {
  const afterAuth = final?.phase_five_state;
  const challengeRemoved = assertExpiredPasskeyChallengeCleanup(initial, final, "Phase 3");

  const beforeOperations = initial?.phase_three_state?.prior_offline_operations;
  const afterOperations = final?.phase_three_state?.prior_offline_operations;
  const phaseTwoOperations = initial?.phase_two_state?.offline_operations;
  assert(Array.isArray(beforeOperations) && Array.isArray(afterOperations)
    && Array.isArray(phaseTwoOperations),
  "Phase 3 prior offline operation projection is missing");
  const operationIdentity = (row) => sha256(canonicalJson({
    endpoint: row.endpoint,
    garden_id: row.garden_id,
    operation_id: row.operation_id,
  }));
  const expectedPrior = phaseTwoOperations.map(operationIdentity).sort();
  const priorIdentities = beforeOperations.map(operationIdentity).sort();
  assert(phaseTwoOperations.length === (phaseTwoRan ? 4 : 0)
    && afterOperations.length === 0
    && canonicalJson(priorIdentities) === canonicalJson(expectedPrior)
    && new Set(priorIdentities).size === priorIdentities.length
    && beforeOperations.every((row) => Number.isSafeInteger(row.created_at_ms)
      && Number.isSafeInteger(row.expires_at_ms)
      && row.created_at_ms < row.expires_at_ms
      && row.expires_at_ms <= afterAuth.snapshot_at_ms),
  "Phase 3 did not prune exactly the expired Phase 2 offline operations");
  const domainOperationDelta = stableRowIdentityDelta(
    initial.domain_tables.offline_create_operations.row_projections,
    final.domain_tables.offline_create_operations.row_projections,
  );
  assert(canonicalJson(domainOperationDelta.removed.map((row) => row.identity_digest).sort())
    === canonicalJson(priorIdentities),
  "Phase 3 offline cleanup changed a different database row");
  return {
    auth_passkey_challenges: challengeRemoved,
    offline_create_operations: priorIdentities,
  };
}

function phaseThreeExactMutationContract(initialState, fixture, oracle, cleanup = null) {
  const spec = oracle?.phase_three?.whole_table_mutation_accounting;
  const tableCounts = spec?.table_counts;
  const variants = spec?.app_settings_variants;
  assert(tableCounts && typeof tableCounts === "object" && !Array.isArray(tableCounts)
    && variants && typeof variants === "object" && !Array.isArray(variants),
  "Phase 3 whole-table mutation oracle is missing");
  const expectedTables = [
    "app_settings",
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
  ];
  assert(canonicalJson(spec.expiry_cleanup_tables)
    === canonicalJson(["auth_passkey_challenges", "offline_create_operations"]),
  "Phase 3 expiry cleanup oracle is invalid");
  assert(canonicalJson(["app_settings", ...Object.keys(tableCounts)].sort())
    === canonicalJson([...expectedTables].sort()),
  "Phase 3 whole-table mutation oracle does not enumerate the exact owned tables");
  const year = fixture.phase_three.date.slice(0, 4);
  const rollupPresent = initialState.harvest_rollups.some((row) => row.key.endsWith(`:${year}`));
  const rollupVariant = rollupPresent ? "rollup_present" : "rollup_missing";
  const exactCounts = { app_settings: variants[rollupVariant], ...tableCounts };
  const accounting = {};
  for (const table of expectedTables) {
    const baseCounts = exactCounts[table];
    assert(baseCounts && [
      "added", "identity_added", "identity_removed", "identity_updated", "removed",
    ].every((field) => Number.isSafeInteger(baseCounts[field]) && baseCounts[field] >= 0),
    `Phase 3 whole-table mutation oracle is invalid: ${table}`);
    const removedIdentities = cleanup && spec.expiry_cleanup_tables.includes(table)
      ? cleanup[table] : [];
    assert(Array.isArray(removedIdentities)
      && removedIdentities.every((digest) => /^[a-f0-9]{64}$/.test(digest)),
    `Phase 3 expiry cleanup identities are invalid: ${table}`);
    const counts = {
      ...baseCounts,
      identity_removed: baseCounts.identity_removed + removedIdentities.length,
      removed: baseCounts.removed + removedIdentities.length,
    };
    assert(counts && [
      "added",
      "identity_added",
      "identity_removed",
      "identity_updated",
      "removed",
    ].every((field) => Number.isSafeInteger(counts[field]) && counts[field] >= 0),
    `Phase 3 whole-table mutation oracle is invalid: ${table}`);
    assert(counts.identity_added + counts.identity_updated === counts.added
      && counts.identity_removed + counts.identity_updated === counts.removed,
    `Phase 3 row and stable-identity counts disagree: ${table}`);
    accounting[table] = {
      allow_row_delta: true,
      evidence: `phase_three_independent_oracle:${rollupVariant}`,
      expected_added: counts.added,
      expected_identity_added: counts.identity_added,
      expected_identity_removed: counts.identity_removed,
      expected_identity_updated: counts.identity_updated,
      expected_removed: counts.removed,
      ...(removedIdentities.length ? {
        expected_removed_identity_digests: removedIdentities,
      } : {}),
    };
  }
  return { accounting, allowedTables: new Set(expectedTables), rollupVariant };
}

function gitOutput(args) {
  try {
    return execFileSync("git", args, { cwd: ROOT, encoding: "buffer" });
  } catch (error) {
    if (error?.status === 0 && Buffer.isBuffer(error.stdout)) return error.stdout;
    throw error;
  }
}

function gitState() {
  const status = gitOutput(["status", "--porcelain=v1", "--untracked-files=all"]);
  const indexDiff = gitOutput(["diff", "--no-ext-diff", "--binary", "--cached", "HEAD"]);
  const worktreeDiff = gitOutput(["diff", "--no-ext-diff", "--binary", "HEAD"]);
  const untrackedPaths = gitOutput(["ls-files", "--others", "--exclude-standard", "-z"])
    .toString("utf8").split("\0").filter(Boolean).sort();
  const fingerprint = crypto.createHash("sha256");
  for (const value of [status, indexDiff, worktreeDiff]) {
    fingerprint.update(value);
    fingerprint.update("\0");
  }
  for (const relativePath of untrackedPaths) {
    const candidate = path.join(ROOT, relativePath);
    fingerprint.update(relativePath);
    fingerprint.update("\0");
    let kind = "missing";
    let content = Buffer.alloc(0);
    try {
      const candidateStat = fs.lstatSync(candidate);
      if (candidateStat.isFile()) {
        kind = "file";
        content = fs.readFileSync(candidate);
      } else if (candidateStat.isSymbolicLink()) {
        kind = "symlink";
        content = Buffer.from(fs.readlinkSync(candidate));
      } else {
        kind = "other";
      }
    } catch {
      // A concurrent create/remove remains evidence of a changed source tree.
    }
    fingerprint.update(kind);
    fingerprint.update("\0");
    fingerprint.update(content);
    fingerprint.update("\0");
  }
  const sha = gitOutput(["rev-parse", "HEAD"]).toString("utf8").trim();
  return {
    dirty: Boolean(status.toString("utf8").trim()),
    sha,
    worktree_fingerprint: fingerprint.digest("hex"),
  };
}

function sourceProvenance(state) {
  const dirty = Boolean(state?.dirty);
  const sha = String(state?.sha || "");
  return {
    ...state,
    clean: !dirty,
    dirty,
    final_head: sha,
    sha,
  };
}

function assertSourceRevisionStable(initial, final) {
  assert(initial && typeof initial === "object", "Fixture has no initial source provenance");
  assert(final && typeof final === "object", "Run has no final source provenance");
  assert(initial.sha === final.sha, "Source revision changed during journey run");
  assert(Boolean(initial.dirty) === Boolean(final.dirty), "Source cleanliness changed during journey run");
  assert(
    typeof initial.worktree_fingerprint === "string"
      && initial.worktree_fingerprint === final.worktree_fingerprint,
    "Source worktree changed during journey run",
  );
}

function safeNonnegativeInteger(value) {
  return Number.isSafeInteger(value) && value >= 0 ? value : 0;
}

function sanitizeTaskActionEvidence(value) {
  if (!value || typeof value !== "object") return null;
  const action = new Set(["complete", "reschedule", "skip", "snooze"]).has(value.action)
    ? value.action : null;
  const revision = (candidate) => Number.isSafeInteger(candidate) && candidate >= 0
    ? candidate : null;
  if (Array.isArray(value.expectedRevisions)) {
    return {
      action,
      expectedRevisions: value.expectedRevisions.slice(0, 200).map((entry) => ({
        expectedUpdatedAtMs: revision(entry?.expectedUpdatedAtMs),
        taskId: safeIdentifier(entry?.taskId),
      })),
      responseUpdatedCount: revision(value.responseUpdatedCount),
    };
  }
  return {
    action,
    expectedUpdatedAtMs: revision(value.expectedUpdatedAtMs),
    responseUpdatedAtMs: revision(value.responseUpdatedAtMs),
  };
}

function sanitizeCheckValue(value, depth = 0) {
  if (typeof value === "boolean") return value;
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string") return safeIdentifier(value);
  if (depth >= 4 || value === null || typeof value !== "object") return undefined;
  if (Array.isArray(value)) {
    return value.slice(0, 100).flatMap((item) => {
      const sanitized = sanitizeCheckValue(item, depth + 1);
      return sanitized === undefined ? [] : [sanitized];
    });
  }
  return Object.fromEntries(Object.entries(value)
    .filter(([key]) => /^[a-z0-9_-]{1,80}$/.test(key))
    .flatMap(([key, item]) => {
      const sanitized = sanitizeCheckValue(item, depth + 1);
      return sanitized === undefined ? [] : [[key, sanitized]];
    }));
}

function sanitizeDatabaseEvidence(value, depth = 0) {
  if (value === null || typeof value === "boolean") return value;
  if (typeof value === "number") return Number.isFinite(value) ? value : sanitizeDiagnostic(value);
  if (typeof value === "string") {
    return redactTokenShapedSecrets(value) === value && /^[A-Za-z0-9_.:-]{1,160}$/.test(value)
      ? value
      : sanitizeDiagnostic(value);
  }
  if (depth >= 8 || !value || typeof value !== "object") return sanitizeDiagnostic("invalid database evidence");
  if (Array.isArray(value)) {
    return value.slice(0, 500).map((item) => sanitizeDatabaseEvidence(item, depth + 1));
  }
  return Object.fromEntries(Object.entries(value)
    .filter(([key]) => /^[a-z0-9_-]{1,100}$/i.test(key))
    .map(([key, item]) => [key, sanitizeDatabaseEvidence(item, depth + 1)]));
}

function sanitizeAuditProjection(value) {
  try {
    return auditManifestProjection(value);
  } catch {
    return null;
  }
}

function sanitizeDatabaseManifestEvidence(value) {
  const sanitized = sanitizeDatabaseEvidence(value);
  if (
    value && typeof value === "object" && !Array.isArray(value)
    && sanitized && typeof sanitized === "object" && !Array.isArray(sanitized)
    && Object.hasOwn(value, "audit_projection")
  ) {
    sanitized.audit_projection = sanitizeAuditProjection(value.audit_projection);
  }
  return sanitized;
}

function sanitizeTraceEvidence(value) {
  if (typeof value === "string") {
    return { name: safeIdentifier(value), sha256: null };
  }
  const name = safeIdentifier(value?.name);
  const sha256 = String(value?.sha256 || "");
  return {
    name,
    sha256: /^[a-f0-9]{64}$/.test(sha256) ? sha256 : null,
  };
}

function assertTraceArtifacts(profiles, artifactDirectory = ARTIFACT_DIR) {
  assert(Array.isArray(profiles), "Trace evidence profiles are missing");
  const artifactRoot = fs.realpathSync.native(artifactDirectory);
  return profiles.map((profile) => {
    const trace = profile?.trace;
    assert(trace && typeof trace === "object", "Browser profile has no hashed trace evidence");
    const name = String(trace.name || "");
    const sha256 = String(trace.sha256 || "");
    assert(
      /^[a-z0-9-]{1,160}-(?:passed|failed)\.zip$/.test(name),
      "Trace artifact name is invalid",
    );
    assert(/^[a-f0-9]{64}$/.test(sha256), "Trace artifact SHA-256 is invalid");
    const tracePath = path.join(artifactRoot, name);
    const relative = path.relative(artifactRoot, tracePath);
    assert(relative && !relative.startsWith("..") && !path.isAbsolute(relative), "Trace artifact escaped run directory");
    const stat = fs.lstatSync(tracePath);
    assert(stat.isFile() && !stat.isSymbolicLink() && stat.nlink === 1,
      "Trace artifact must be a regular, single-link file");
    const observed = crypto.createHash("sha256").update(fs.readFileSync(tracePath)).digest("hex");
    assert(observed === sha256, `Trace artifact hash mismatch: ${name}`);
    execFileSync(path.join(ROOT, ".venv", "bin", "python"), [
      path.join(ROOT, "scripts", "validate_playwright_trace.py"),
      tracePath,
    ], { stdio: "pipe" });
    return { name, sha256 };
  });
}

function backendErrorEvidence(
  logDirectory = process.env.GARDENOPS_LOGS_DIR || "",
  expectedStructuredErrors = [],
) {
  assert(logDirectory, "Complete journey backend log directory is required");
  assert(Array.isArray(expectedStructuredErrors), "Expected backend error contract is invalid");
  const expected = expectedStructuredErrors.map((entry) => {
    assert(entry && typeof entry === "object"
      && ["DELETE", "PATCH", "POST", "PUT"].includes(entry.method)
      && isSafeManifestRequestPath(entry.path)
      && Number.isSafeInteger(entry.status_code)
      && entry.status_code >= 400 && entry.status_code <= 599
      && isSafeRequestId(entry.request_id),
    "Expected backend error entry is invalid");
    return { ...entry, matched: false };
  });
  const backendLogPath = path.join(logDirectory, "backend.log");
  const structuredLogPath = path.join(logDirectory, "errors.jsonl");
  assert(fs.existsSync(backendLogPath), "Complete journey backend log is missing");
  assert(fs.existsSync(structuredLogPath), "Complete journey structured error log is missing");
  const backendLevels = fs.readFileSync(backendLogPath, "utf8")
    .split(/\r?\n/)
    .reduce((counts, line) => {
      for (const level of ["ERROR", "CRITICAL", "FATAL"]) {
        if (new RegExp(`\\b${level}\\b`).test(line)) counts[level] += 1;
      }
      return counts;
    }, { CRITICAL: 0, ERROR: 0, FATAL: 0 });
  let expectedStructuredEntries = 0;
  const structuredLevels = fs.readFileSync(structuredLogPath, "utf8")
    .split(/\r?\n/)
    .filter(Boolean)
    .reduce((counts, line) => {
      try {
        const record = JSON.parse(line);
        const level = String(record.level || "").toUpperCase();
        if (["ERROR", "CRITICAL", "FATAL"].includes(level)) {
          const expectedEntry = expected.find((entry) => (
            !entry.matched
            && entry.method === record.method
            && entry.path === record.path
            && entry.status_code === record.status_code
            && entry.request_id === record.request_id
          ));
          if (expectedEntry) {
            expectedEntry.matched = true;
            expectedStructuredEntries += 1;
          } else {
            counts[level] += 1;
          }
        }
      } catch {
        counts.ERROR += 1;
      }
      return counts;
    }, { CRITICAL: 0, ERROR: 0, FATAL: 0 });
  return {
    backend_critical_lines: backendLevels.CRITICAL,
    backend_error_lines: backendLevels.ERROR,
    backend_fatal_lines: backendLevels.FATAL,
    expected_structured_error_entries: expectedStructuredEntries,
    missing_expected_error_entries: expected.filter((entry) => !entry.matched).length,
    structured_critical_entries: structuredLevels.CRITICAL,
    structured_error_entries: structuredLevels.ERROR,
    structured_fatal_entries: structuredLevels.FATAL,
    unexpected_error_count: Object.values(backendLevels).reduce((sum, count) => sum + count, 0)
      + Object.values(structuredLevels).reduce((sum, count) => sum + count, 0)
      + expected.filter((entry) => !entry.matched).length,
  };
}

function phaseFiveExpectedBackendErrors(profiles) {
  const errors = profiles.flatMap((profile) => profile.requests.filter((request) => (
    profile.role === "admin"
    && profile.profile === "desktop"
    && request.method === "POST"
    && request.path === "/api/journal"
    && request.statusCode === 503
  )).map((request) => ({
    method: request.method,
    path: request.path,
    request_id: request.requestId,
    status_code: request.statusCode,
  })));
  assert(errors.length === 1,
    "Phase 5 incident control did not produce one exact blocked-write response");
  return errors;
}

function assertNoUnexpectedBackendErrors(logDirectory, evidence = backendErrorEvidence(logDirectory)) {
  assert(
    evidence.unexpected_error_count === 0,
    "Unexpected backend ERROR, CRITICAL, or FATAL log entries; inspect private runner logs",
  );
  return evidence;
}

function assertExactPhaseOneOnboardingOwnership(targets, expectedByGarden) {
  assert(Array.isArray(targets), "Phase 1 onboarding target gardens are missing");
  const expectedNames = Object.keys(expectedByGarden).sort();
  assert(targets.length === expectedNames.length, "Onboarding did not create the expected target gardens");
  const observedByName = new Map();
  for (const target of targets) {
    assert(!observedByName.has(target.name), `Onboarding created duplicate garden ${target.name}`);
    observedByName.set(target.name, target);
  }
  assert(
    JSON.stringify([...observedByName.keys()].sort()) === JSON.stringify(expectedNames),
    "Onboarding created an unexpected target garden",
  );
  for (const [name, expected] of Object.entries(expectedByGarden)) {
    assert(expected && typeof expected === "object", `Onboarding expectation is invalid for ${name}`);
    const target = observedByName.get(name);
    assert(target?.onboarding_complete === true, `Onboarding did not complete ${name}`);
    assert(target.owner_username === expected.owner_username, `Onboarding owner mismatch for ${name}`);
    assert(
      canonicalJson(target.memberships) === canonicalJson([
        { role: "admin", username: expected.owner_username },
      ]),
      `Onboarding membership mismatch for ${name}`,
    );
    for (const field of ["address", "grid_cols", "grid_rows", "latitude", "longitude"]) {
      assert(target[field] === expected[field], `Onboarding ${field} mismatch for ${name}`);
    }
    assert(
      canonicalJson(target.layout) === canonicalJson(expected.layout),
      `Onboarding layout configuration mismatch for ${name}`,
    );
  }
}

function assertNoCrossGardenLinks(links, label) {
  assert(links && typeof links === "object", `${label} cross-garden evidence is missing`);
  for (const [key, count] of Object.entries(links)) {
    assert(count === 0, `${label} retained cross-garden link: ${key}`);
  }
}

function assertNoLifecycleResidue(lifecycle, label) {
  assert(lifecycle && typeof lifecycle === "object", `${label} lifecycle evidence is missing`);
  for (const [key, count] of Object.entries(lifecycle)) {
    assert(count === 0, `${label} retained lifecycle record: ${key}`);
  }
}

function assertPhaseZeroProfileEvidence(profiles) {
  assert(Array.isArray(profiles), "Phase 0 browser profile evidence is missing");
  const expectedProfiles = ["desktop", "mobile"];
  assert(profiles.length === expectedProfiles.length, "Phase 0 browser profile count was unexpected");
  const byProfile = new Map();
  for (const profile of profiles) {
    assert(!byProfile.has(profile?.profile), `Phase 0 browser profile was duplicated: ${profile?.profile}`);
    byProfile.set(profile?.profile, profile);
  }
  for (const profileName of expectedProfiles) {
    const profile = byProfile.get(profileName);
    assert(profile, `Phase 0 browser profile is missing: ${profileName}`);
    assert(profile.role === "admin", `Phase 0 role was unexpected: ${profileName}`);
    assert(profile.failure === null, `Phase 0 browser profile failed: ${profileName}`);
    assert((profile.assertions?.failed || []).length === 0, `Phase 0 assertions failed: ${profileName}`);
    assert(profile.checks?.auth_session === true, `Phase 0 session check is missing: ${profileName}`);
    assert(
      profile.checks?.garden_a_b_a === true,
      `Phase 0 A/B/A check is missing: ${profileName}`,
    );
    assert(
      profile.checks?.garden_scoped_notifications === true,
      `Phase 0 notification scope check is missing: ${profileName}`,
    );
    assert(
      profile.checks?.map_first_without_plants === true,
      `Phase 0 map-first check is missing: ${profileName}`,
    );
    assert(
      profile.checks?.browser_diagnostics === true,
      `Phase 0 browser diagnostics missing: ${profileName}`,
    );
    assert(
      profile.browser_profile?.is_mobile === (profileName === "mobile"),
      `Phase 0 browser device evidence was unexpected: ${profileName}`,
    );
  }
  return {
    expected_profile_count: expectedProfiles.length,
    profile_matrix_enforced: true,
  };
}

function assertPhaseOneProfileEvidence(profiles) {
  assert(Array.isArray(profiles), "Phase 1 browser profile evidence is missing");
  const expectedProfiles = [
    { profile: "desktop", role: "onboarding", checks: ["onboarding_validation_recovery_complete"] },
    { profile: "mobile", role: "onboarding", checks: ["onboarding_validation_recovery_complete"] },
    {
      profile: "desktop",
      role: "admin",
      checks: [
        "desktop_admin_mutation_workflows",
        "canonical_container_desktop",
        "indoor_reload_persistence",
        "saved_view_delete_confirmation",
        "role_cross_garden_response_isolation",
      ],
    },
    {
      profile: "desktop-reflow-200",
      role: "admin",
      checks: ["canonical_container_keyboard_reflow"],
    },
    {
      profile: "mobile",
      role: "admin",
      checks: [
        "canonical_container_mobile",
        "garden_settings_reload_persistence",
        "indoor_reload_persistence",
        "mobile_supported_writes_and_focus_return",
        "saved_view_delete_confirmation",
        "role_cross_garden_response_isolation",
      ],
    },
    {
      profile: "desktop",
      role: "editor",
      checks: [
        "editor_profile_write_affordances_and_admin_denial",
        "editor_m1_m3_supported_writes",
        "editor_a3_settings_and_m4_layout_write",
        "editor_settings_layout_reload_persistence",
        "saved_view_delete_confirmation",
        "role_cross_garden_response_isolation",
      ],
    },
    {
      profile: "mobile",
      role: "editor",
      checks: [
        "editor_profile_write_affordances_and_admin_denial",
        "mobile_editor_plot_edit_workflow",
        "role_cross_garden_response_isolation",
      ],
    },
    {
      profile: "desktop",
      role: "viewer",
      checks: [
        "viewer_role_affordances_and_denials",
        "viewer_m1_m3_read_only_behavior",
        "viewer_a3_m4_write_unavailable",
        "role_cross_garden_response_isolation",
      ],
    },
    {
      profile: "mobile",
      role: "viewer",
      checks: [
        "viewer_role_affordances_and_denials",
        "viewer_m1_m3_read_only_behavior",
        "role_cross_garden_response_isolation",
      ],
    },
  ];
  assert(profiles.length === expectedProfiles.length, "Phase 1 browser profile count was unexpected");
  const byKey = new Map();
  for (const profile of profiles) {
    const key = `${profile?.role}:${profile?.profile}`;
    assert(!byKey.has(key), `Phase 1 browser profile was duplicated: ${key}`);
    byKey.set(key, profile);
  }
  for (const expected of expectedProfiles) {
    const key = `${expected.role}:${expected.profile}`;
    const profile = byKey.get(key);
    assert(profile, `Phase 1 browser profile is missing: ${key}`);
    assert(profile.failure === null, `Phase 1 browser profile failed: ${key}`);
    assert((profile.assertions?.failed || []).length === 0, `Phase 1 assertions failed: ${key}`);
    assert((profile.assertions?.skipped || []).length === 0, `Phase 1 assertions were skipped: ${key}`);
    assert(profile.checks?.browser_diagnostics === true, `Phase 1 browser diagnostics missing: ${key}`);
    const expectedMobile = expected.profile === "mobile";
    assert(
      profile.browser_profile?.is_mobile === expectedMobile,
      `Phase 1 browser device evidence was unexpected: ${key}`,
    );
    assert(
      profile.browser_profile?.has_touch === expectedMobile
        && (expectedMobile
          ? profile.browser_profile?.max_touch_points > 0
          : profile.browser_profile?.max_touch_points === 0),
      `Phase 1 runtime touch evidence was unexpected: ${key}`,
    );
    for (const check of expected.checks) {
      assert(profile.checks?.[check] === true, `Phase 1 browser check is missing: ${key}:${check}`);
    }
    if (expected.role !== "onboarding") {
      assert(profile.checks?.map_first_without_plants === true, `Phase 1 map-first check is missing: ${key}`);
    }
  }
  const desktopAdmin = byKey.get("admin:desktop");
  const importEvidence = desktopAdmin.checks?.import_rejection_render_churn;
  const rejectedImports = importEvidence?.rejected_import_render_churn;
  assert(
    rejectedImports && typeof rejectedImports === "object"
      && ["cross_garden", "malformed_json", "oversized", "structurally_incomplete", "unsupported_schema"]
        .every((key) => rejectedImports[key] && typeof rejectedImports[key] === "object"),
    "Phase 1 rejected-import render evidence is missing",
  );
  const malformedImport = rejectedImports.malformed_json;
  assert(
    malformedImport.client_error_visible === true
      && malformedImport.import_request_count === 0
      && malformedImport.input_cleared === true
      && malformedImport.render_churn?.attributes === 0
      && malformedImport.render_churn?.child_lists === 0
      && malformedImport.render_churn?.added === 0
      && malformedImport.render_churn?.removed === 0,
    "Phase 1 malformed JSON import was not rejected cleanly before the network boundary",
  );
  const transitions = importEvidence?.successful_map_state_transitions;
  const divergentImport = transitions?.divergent_import;
  const snapshotRestore = transitions?.snapshot_restore;
  assert(
    divergentImport && typeof divergentImport === "object"
      && typeof divergentImport.target_plot_id === "string"
      && divergentImport.target_plot_id.length > 0
      && [divergentImport.imported_cell, divergentImport.original_cell]
        .every((cell) => cell && Number.isSafeInteger(cell.row) && Number.isSafeInteger(cell.col)),
    "Phase 1 successful divergent-import evidence is missing",
  );
  assert(
    divergentImport.imported_cell.row !== divergentImport.original_cell.row
      || divergentImport.imported_cell.col !== divergentImport.original_cell.col,
    "Phase 1 successful import did not change the target plot cell",
  );
  assert(
    snapshotRestore && typeof snapshotRestore === "object"
      && Number.isSafeInteger(snapshotRestore.mutation_count)
      && snapshotRestore.mutation_count > 0
      && snapshotRestore.replace_children_calls === 1
      && canonicalJson(snapshotRestore.restored_render_counts)
        === canonicalJson(snapshotRestore.snapshot_render_counts),
    "Phase 1 snapshot restore render evidence is incomplete",
  );
  for (const key of ["admin:desktop", "admin:mobile"]) {
    const profile = byKey.get(key);
    const delayed = profile.checks?.delayed_surfaces;
    const alphaRequired = [
      "admin-settings",
      "indoor",
      "layout",
      "map-objects",
      "notifications",
      "plants",
      "plot-alerts",
      "plots",
      "saved-views",
      "weather",
    ];
    const betaRequired = alphaRequired;
    const raceEvidence = delayed?.per_surface;
    assert(
      delayed && typeof delayed === "object"
        && Array.isArray(delayed.alpha_started_surfaces)
        && Array.isArray(delayed.beta_held_surfaces)
        && Number.isSafeInteger(delayed.beta_held_response_count)
        && delayed.beta_held_response_count >= betaRequired.length
        && alphaRequired.every((surface) => delayed.alpha_started_surfaces.includes(surface))
        && betaRequired.every((surface) => delayed.beta_held_surfaces.includes(surface))
        && raceEvidence && typeof raceEvidence === "object"
        && canonicalJson(Object.keys(raceEvidence).sort()) === canonicalJson(betaRequired.slice().sort())
        && betaRequired.every((surface) => {
          const evidence = raceEvidence[surface];
          return evidence && typeof evidence === "object"
            && evidence.alpha_target_started === true
            && evidence.beta_content_never_landed === true
            && evidence.beta_response_arrived === true
            && Number.isSafeInteger(evidence.beta_response_completion_count)
            && evidence.beta_response_completion_count >= 1
            && evidence.beta_target_held === true
            && evidence.network_guard_reached === true
            && ["controlled", "physical"].includes(evidence.alpha_selection_mode)
            && ["automatic", "controlled", "physical"].includes(evidence.alpha_trigger_mode)
            && ["automatic", "controlled", "physical"].includes(evidence.beta_trigger_mode);
        }),
      `Phase 1 delayed A/B/A evidence is incomplete: ${key}`,
    );
    if (profile.profile === "desktop") {
      assert(
        canonicalJson(delayed.admin_settings_draft_isolation) === canonicalJson({
          alpha_draft_restored_after_background_load: true,
          baseline_restored_without_persisting: true,
          beta_never_received_alpha_draft: true,
        }),
        "Phase 1 desktop delayed settings-draft isolation evidence is incomplete",
      );
    } else {
      assert(
        delayed.admin_settings_draft_isolation === undefined,
        "Phase 1 mobile race unexpectedly claimed desktop settings-draft evidence",
      );
    }
  }
  for (const key of ["editor:desktop", "editor:mobile", "viewer:desktop", "viewer:mobile"]) {
    const profile = byKey.get(key);
    const delayed = profile.checks?.role_delayed_surfaces;
    const evidence = delayed?.per_surface?.plots;
    assert(
      profile.checks?.role_cross_garden_response_isolation === true
        && canonicalJson(delayed?.alpha_started_surfaces) === canonicalJson(["plots"])
        && canonicalJson(delayed?.beta_held_surfaces) === canonicalJson(["plots"])
        && Number.isSafeInteger(delayed?.beta_held_response_count)
        && delayed.beta_held_response_count >= 1
        && evidence?.alpha_target_started === true
        && evidence?.beta_content_never_landed === true
        && evidence?.beta_response_arrived === true
        && Number.isSafeInteger(evidence?.beta_response_completion_count)
        && evidence.beta_response_completion_count >= 1
        && evidence?.beta_target_held === true
        && evidence?.network_guard_reached === true,
      `Phase 1 role delayed A/B/A evidence is incomplete: ${key}`,
    );
  }
  return {
    expected_profile_count: expectedProfiles.length,
    profile_matrix_enforced: true,
  };
}

async function freezeReadOnlyProbeClock(context, nowMs) {
  await context.addInitScript((frozenNowMs) => {
    const RealDate = Date;
    function FrozenDate(...args) {
      if (new.target) {
        return args.length === 0 ? new RealDate(frozenNowMs) : new RealDate(...args);
      }
      return new RealDate(frozenNowMs).toString();
    }
    Object.setPrototypeOf(FrozenDate, RealDate);
    FrozenDate.prototype = RealDate.prototype;
    FrozenDate.now = () => frozenNowMs;
    FrozenDate.parse = RealDate.parse;
    FrozenDate.UTC = RealDate.UTC;
    globalThis.Date = FrozenDate;
  }, nowMs);
}

async function runPhaseTwoReadOnlyPermutation({
  artifactDir,
  baseUrl,
  browser,
  devices,
  fixture,
  onProfile,
  password,
  username,
}) {
  const credentials = {
    admin: { password, username },
    editor: { password: PHASE_TWO_EDITOR_PASSWORD, username: fixture.roles.editor },
    viewer: { password: PHASE_TWO_VIEWER_PASSWORD, username: fixture.roles.viewer },
  };
  for (const [index, key] of PHASE_TWO_READ_ONLY_PERMUTATION_ORDER.entries()) {
    const [role, profileName] = key.split(":");
    const guarded = await createGuardedContext(
      browser,
      devices,
      profileName,
      artifactDir,
      `phase-two-read-only-${String(index + 1).padStart(2, "0")}-${role}-${profileName}`,
      { baseUrl },
    );
    await freezeReadOnlyProbeClock(guarded.context, fixture.clock.attention_now_ms);
    const page = await guarded.context.newPage();
    const recorder = createApiRecorder(page, {
      authType: "session",
      role,
      username: credentials[role].username,
    });
    const result = {
      assertions: { failed: [], passed: [], skipped: [] },
      browser_profile: guarded.profile,
      checks: {
        execution_model: "fresh-context-read-only-permutation",
        probe_sequence: index + 1,
      },
      diagnostics: null,
      failure: null,
      profile: profileName,
      requests: [],
      role,
      trace: null,
    };
    let caughtError = null;
    let status = "failed";
    try {
      await page.goto(baseUrl, { waitUntil: "domcontentloaded" });
      const authenticatedUser = await authenticate(
        page,
        credentials[role].username,
        credentials[role].password,
      );
      guarded.markAuthenticated();
      assert(authenticatedUser.role === role,
        `Phase 2 read-only probe role was unexpected: ${key}`);
      result.browser_profile.user_agent = await page.evaluate(() => navigator.userAgent);
      result.browser_profile.max_touch_points = await page.evaluate(() => navigator.maxTouchPoints);
      result.browser_profile.has_touch = result.browser_profile.max_touch_points > 0;
      result.browser_profile.viewport = page.viewportSize();
      result.browser_profile.user_agent_contract = assertBrowserProfileContract(
        profileName,
        result.browser_profile,
      );
      await page.locator("#map-grid").waitFor({ state: "visible", timeout: 15000 });
      const scopedReads = await page.evaluate(async (gardenId) => {
        const responses = await Promise.all([
          fetch("/api/attention/today", {
            credentials: "include",
            headers: { "x-garden-id": String(gardenId) },
          }),
          fetch("/api/tasks", {
            credentials: "include",
            headers: { "x-garden-id": String(gardenId) },
          }),
        ]);
        return responses.map((response) => response.status);
      }, fixture.gardens.alpha.id);
      assert(canonicalJson(scopedReads) === canonicalJson([200, 200]),
        `Phase 2 read-only scoped probes failed: ${key}`);
      const unexpectedMutationRequests = recorder.records.filter(
        isPhaseTwoReadOnlyProbeMutation,
      );
      assert(unexpectedMutationRequests.length === 0,
        `Phase 2 read-surface probe issued a domain mutation request: ${key}`);
      assertDiagnosticsClean(guarded.diagnostics, `${key} Phase 2 read-only permutation`);
      result.checks.browser_diagnostics = true;
      result.checks.domain_mutation_requests_absent = true;
      result.checks.phase_two_read_only_scope_probe = true;
      result.checks.shared_state_mutation_claimed = false;
      result.assertions.passed.push(`phase-two-read-only-${role}-${profileName}`);
      status = "passed";
    } catch (error) {
      caughtError = error;
      result.failure = "Phase 2 read-only permutation probe failed; inspect private evidence";
      result.assertions.failed.push(result.failure);
    } finally {
      await recorder.settle();
      result.diagnostics = guarded.diagnostics;
      result.requests = recorder.records;
      try {
        result.trace = await guarded.close(status);
      } catch (error) {
        if (!caughtError) caughtError = error;
      }
      onProfile(result);
    }
    if (caughtError) throw caughtError;
  }
}

function assertPhaseTwoReadOnlyPermutationEvidence(profiles) {
  assert(Array.isArray(profiles), "Phase 2 read-only permutation evidence is missing");
  const observedOrder = profiles.map(({ role, profile }) => `${role}:${profile}`);
  assert(canonicalJson(observedOrder) === canonicalJson(PHASE_TWO_READ_ONLY_PERMUTATION_ORDER),
    "Phase 2 read-only probes did not follow the declared permutation");
  for (const [index, profile] of profiles.entries()) {
    assert(profile.failure === null, `Phase 2 read-only probe failed: ${observedOrder[index]}`);
    assert(profile.checks?.execution_model === "fresh-context-read-only-permutation"
      && profile.checks?.domain_mutation_requests_absent === true
      && profile.checks?.probe_sequence === index + 1
      && profile.checks?.phase_two_read_only_scope_probe === true
      && profile.checks?.shared_state_mutation_claimed === false,
    `Phase 2 read-only probe evidence was incomplete: ${observedOrder[index]}`);
    assert(profile.checks?.browser_diagnostics === true,
      `Phase 2 read-only probe diagnostics were missing: ${observedOrder[index]}`);
  }
  return {
    execution_model: "fresh-context-read-only-permutation",
    expected_profile_count: PHASE_TWO_READ_ONLY_PERMUTATION_ORDER.length,
    profile_order: [...PHASE_TWO_READ_ONLY_PERMUTATION_ORDER],
    shared_state_mutation_claimed: false,
  };
}

function assertPhaseTwoProfileOrder(profiles) {
  assert(Array.isArray(profiles), "Phase 2 browser profile evidence is missing");
  const observedOrder = profiles.map(({ role, profile }) => `${role}:${profile}`);
  assert(canonicalJson(observedOrder) === canonicalJson(PHASE_TWO_PROFILE_ORDER),
    "Phase 2 profiles did not follow the declared shared-state choreography");
  return [...PHASE_TWO_PROFILE_ORDER];
}

function assertPhaseTwoCalendarLifecycleEvidence(profiles, oracle = phaseTwoOracle()) {
  const expected = oracle.phase_two.calendar_lifecycle;
  assert(Array.isArray(expected?.profiles) && Array.isArray(expected?.mutations),
    "Phase 2 calendar lifecycle oracle is invalid");
  const expectedByMethod = expected.mutations.map((mutation) => ({
    method: mutation.method,
    path: mutation.path,
    status_code: mutation.status_code,
  }));
  for (const key of expected.profiles) {
    const [role, profileName] = String(key).split(":");
    const profile = profiles.find((entry) => entry.role === role && entry.profile === profileName);
    assert(profile, `Phase 2 calendar lifecycle profile is missing: ${key}`);
    const lifecycle = profile.checks?.calendar_lifecycle_mutations;
    assert(lifecycle && typeof lifecycle === "object" && typeof lifecycle.event_id === "string"
      && /^calevt_[a-z0-9]+$/.test(lifecycle.event_id)
      && Array.isArray(lifecycle.mutations),
    `Phase 2 calendar lifecycle response evidence is missing: ${key}`);
    const expectedMutations = expectedByMethod.map((mutation) => ({
      ...mutation,
      path: mutation.path.replace("{event_id}", lifecycle.event_id),
    }));
    const observedMutations = lifecycle.mutations.map((mutation) => ({
      method: mutation?.method,
      path: mutation?.path,
      request_id: mutation?.request_id,
      status_code: mutation?.status_code,
    }));
    assert(observedMutations.length === expectedMutations.length,
      `Phase 2 calendar lifecycle response count was unexpected: ${key}`);
    assert(new Set(observedMutations.map((mutation) => mutation.request_id)).size === observedMutations.length
      && observedMutations.every((mutation) => isSafeRequestId(mutation.request_id)),
    `Phase 2 calendar lifecycle request IDs were incomplete: ${key}`);
    const responseMutationMultiset = observedMutations
      .map(({ request_id: _requestId, ...mutation }) => mutation)
      .sort((left, right) => `${left.method}:${left.path}`.localeCompare(`${right.method}:${right.path}`));
    const expectedMutationMultiset = expectedMutations
      .sort((left, right) => `${left.method}:${left.path}`.localeCompare(`${right.method}:${right.path}`));
    assert(canonicalJson(responseMutationMultiset) === canonicalJson(expectedMutationMultiset),
      `Phase 2 calendar lifecycle response/status evidence diverged: ${key}`);
    const requestMutations = (profile.requests || []).filter((request) => (
      ["POST", "PATCH", "DELETE"].includes(request.method)
      && /^\/api\/calendar\/manual-events(?:\/[^/]+)?$/.test(request.path)
    )).map((request) => ({
      method: request.method,
      path: request.path,
      request_id: request.requestId,
      status_code: request.statusCode,
    }));
    assert(canonicalJson(requestMutations.sort((left, right) => (
      `${left.method}:${left.path}:${left.request_id}`.localeCompare(
        `${right.method}:${right.path}:${right.request_id}`,
      )
    ))) === canonicalJson(observedMutations.map((mutation) => ({
      method: mutation.method,
      path: mutation.path,
      request_id: mutation.request_id,
      status_code: mutation.status_code,
    })).sort((left, right) => (
      `${left.method}:${left.path}:${left.request_id}`.localeCompare(
        `${right.method}:${right.path}:${right.request_id}`,
      )
    ))), `Phase 2 calendar lifecycle independent mutation multiset diverged: ${key}`);
  }
  return { calendar_lifecycle_response_and_request_multisets_exact: true };
}

function assertPhaseTwoPersonalNotificationPreferencePersistence(profiles, oracle = phaseTwoOracle()) {
  const matrix = oracle.phase_two.fixture.notification_persistence;
  assert(matrix && typeof matrix === "object", "Phase 2 notification preference oracle is invalid");
  for (const [key, expected] of Object.entries(matrix)) {
    const [role, profileName] = key.split(":");
    const profile = profiles.find((entry) => entry.role === role && entry.profile === profileName);
    const evidence = profile?.checks?.personal_notification_preference_persistence;
    assert(evidence && typeof evidence === "object", `Phase 2 notification preference evidence is missing: ${key}`);
    assert(evidence.initial_severity === expected.initial_severity
      && evidence.reloaded_saved_severity === expected.saved_severity
      && evidence.restored_severity === (expected.restored_severity || null),
    `Phase 2 notification preference persistence diverged from oracle: ${key}`);
    assert(Array.isArray(evidence.save_responses)
      && evidence.save_responses.length === (expected.restored_severity ? 2 : 1)
      && evidence.save_responses.every((response) => response.status_code === 200
        && isSafeRequestId(response.request_id)),
    `Phase 2 notification preference save evidence is incomplete: ${key}`);
    assert(Array.isArray(evidence.touch_targets),
      `Phase 2 notification preference touch evidence is invalid: ${key}`);
    if (profileName === "mobile") {
      assert(evidence.touch_targets.length >= 4 && evidence.touch_targets.every((target) => (
        Number.isFinite(target.height) && target.height >= 44
        && Number.isFinite(target.width) && target.width >= 44
      )), `Phase 2 mobile notification preference controls are smaller than 44px: ${key}`);
    } else {
      assert(evidence.touch_targets.length === 0,
        `Phase 2 desktop notification preference emitted mobile touch evidence: ${key}`);
    }
  }
  return { personal_notification_preferences_persisted_across_role_device_matrix: true };
}

function assertPhaseTwoMapFirstGeometry(profiles) {
  for (const profile of profiles) {
    const geometry = profile?.checks?.map_first_geometry;
    assert(profile?.checks?.map_first_geometry_and_inert_surfaces === true
      && geometry && typeof geometry === "object"
      && geometry.center_owned_by_map === true
      && geometry.overlay_count === 0
      && Number.isFinite(geometry.map_width) && Number.isFinite(geometry.map_height)
      && Number.isFinite(geometry.viewport_width) && Number.isFinite(geometry.viewport_height),
    `Phase 2 map-first geometry evidence is incomplete: ${profile?.role}:${profile?.profile}`);
    const mobile = profile.profile === "mobile";
    assert(geometry.map_width >= geometry.viewport_width * (mobile ? 0.8 : 0.45)
      && geometry.map_height >= geometry.viewport_height * (mobile ? 0.42 : 0.35),
    `Phase 2 map-first geometry was too small: ${profile.role}:${profile.profile}`);
    assert(!mobile || geometry.closed_mobile_sheets === 3,
      `Phase 2 closed mobile sheets were not inert: ${profile.role}:${profile.profile}`);
  }
  return { map_first_geometry_overlap_and_inertness_exact: true };
}

function assertPhaseTwoProfileEvidence(profiles, oracle = phaseTwoOracle()) {
  assert(Array.isArray(profiles), "Phase 2 browser profile evidence is missing");
  const expectedProfiles = [
    {
      profile: "desktop",
      role: "admin",
      checks: [
        "admin_daily_attention_workflow",
        "grouped_completion_restrictions_across_surfaces",
        "task_surface_parity",
        "calendar_lifecycle_export_subscription",
        "calendar_export_selected_garden_scope",
        "calendar_feed_token_revocation",
        "ics_export_integrity_scope_redaction",
        "notification_preferences_and_accessibility",
        "notification_attention_projection_after_refresh",
        "notification_settings_aba_race",
        "tasks_calendar_subscriptions_aba_race",
        "stale_dom_assertions",
        "post_mutation_reload_surfaces",
        "post_mutation_reload_journal_records",
        "map_first_geometry_and_inert_surfaces",
        "personal_notification_preference_persistence",
      ],
    },
    {
      profile: "mobile",
      role: "admin",
      checks: [
        "mobile_today_quick_actions_weather",
        "mobile_quick_actions_accessibility",
        "weather_idempotency_cross_surface_refresh",
        "weather_concurrent_identity_deduplication",
        "mobile_calendar_notification_focus_inert",
        "mobile_calendar_month_week_list_navigation",
        "mobile_partial_grouped_task_work",
        "mobile_snooze_manual_date",
        "immediate_snooze_correction_action",
        "mobile_calendar_lifecycle",
        "mobile_notification_preference_mutation",
        "mobile_history_reload",
        "map_first_geometry_and_inert_surfaces",
        "personal_notification_preference_persistence",
      ],
    },
    {
      profile: "desktop",
      role: "editor",
      checks: [
        "editor_calendar_action_and_weather_scope",
        "editor_weather_deduplicated_surfaces",
        "map_first_geometry_and_inert_surfaces",
        "personal_notification_preference_persistence",
      ],
    },
    {
      profile: "mobile",
      role: "editor",
      checks: [
        "editor_offline_task_replay",
        "editor_offline_task_actions_replay",
        "map_first_geometry_and_inert_surfaces",
        "personal_notification_preference_persistence",
      ],
    },
    {
      profile: "desktop",
      role: "viewer",
      checks: [
        "viewer_read_only_and_denial",
        "viewer_direct_forbidden_task_write",
        "viewer_today_weather_affordances",
        "map_first_geometry_and_inert_surfaces",
        "personal_notification_preference_persistence",
      ],
    },
    {
      profile: "mobile",
      role: "viewer",
      checks: [
        "viewer_read_only_and_denial",
        "viewer_direct_forbidden_task_write",
        "viewer_today_weather_affordances",
        "map_first_geometry_and_inert_surfaces",
        "personal_notification_preference_persistence",
      ],
    },
  ];
  assert(profiles.length === expectedProfiles.length, "Phase 2 browser profile count was unexpected");
  const expectedOrder = assertPhaseTwoProfileOrder(profiles);
  const byKey = new Map();
  for (const profile of profiles) {
    const key = `${profile?.role}:${profile?.profile}`;
    assert(!byKey.has(key), `Phase 2 browser profile was duplicated: ${key}`);
    byKey.set(key, profile);
  }
  for (const expected of expectedProfiles) {
    const key = `${expected.role}:${expected.profile}`;
    const profile = byKey.get(key);
    assert(profile, `Phase 2 browser profile is missing: ${key}`);
    assert(profile.failure === null, `Phase 2 browser profile failed: ${key}`);
    assert((profile.assertions?.failed || []).length === 0, `Phase 2 assertions failed: ${key}`);
    assert((profile.assertions?.skipped || []).length === 0, `Phase 2 assertions were skipped: ${key}`);
    assert(profile.checks?.browser_diagnostics === true, `Phase 2 browser diagnostics missing: ${key}`);
    const expectedMobile = expected.profile === "mobile";
    assert(
      profile.browser_profile?.is_mobile === expectedMobile,
      `Phase 2 browser device evidence was unexpected: ${key}`,
    );
    assert(
      profile.browser_profile?.has_touch === expectedMobile
        && (expectedMobile
          ? profile.browser_profile?.max_touch_points > 0
          : profile.browser_profile?.max_touch_points === 0),
      `Phase 2 runtime touch evidence was unexpected: ${key}`,
    );
    const expectedUserAgentContract = assertBrowserProfileContract(
      expected.profile,
      profile.browser_profile,
    );
    assert(profile.browser_profile?.user_agent_contract === expectedUserAgentContract,
      `Phase 2 user-agent contract evidence was unexpected: ${key}`);
    for (const check of expected.checks) {
      const evidence = profile.checks?.[check];
      const present = evidence === true || (
        check === "personal_notification_preference_persistence"
        && evidence
        && typeof evidence === "object"
      );
      assert(present, `Phase 2 browser check is missing: ${key}:${check}`);
    }
  }
  return {
    ...assertPhaseTwoCalendarLifecycleEvidence(profiles, oracle),
    ...assertPhaseTwoMapFirstGeometry(profiles),
    ...assertPhaseTwoPersonalNotificationPreferencePersistence(profiles, oracle),
    execution_model: "ordered-shared-state-choreography",
    expected_profile_count: expectedProfiles.length,
    isolated_profile_execution_claimed: false,
    profile_order: expectedOrder,
    profile_order_enforced: true,
    profile_matrix_enforced: true,
  };
}

function isPhaseTwoAuditPath(pathname) {
  return [
    /^\/api\/auth\/login$/,
    /^\/api\/auth\/passkeys\/login\/options$/,
    /^\/api\/auth\/passkeys\/prompt\/dismiss$/,
    /^\/api\/attention\/(?:preferences|items\/[^/]+\/(?:read|dismiss|snooze|restore)|outcomes\/[^/]+\/restore)$/,
    /^\/api\/calendar\/(?:preferences|manual-events(?:\/[^/]+)?|subscriptions(?:\/[^/]+)?)$/,
    /^\/api\/media\/summaries$/,
    /^\/api\/notifications(?:\/(?:preferences|[^/]+(?:\/(?:dismiss|read))?))?$/,
    /^\/api\/tasks(?:\/(?:batch-action|[^/]+\/action))?$/,
    /^\/api\/weather\/(?:check|alerts\/\d+\/dismiss)$/,
  ].some((pattern) => pattern.test(pathname));
}

function orderedPhaseTwoTaskActionRequests(profiles) {
  return (profiles || []).flatMap((profile) => (profile?.requests || []).flatMap((request) => {
    const individual = /^\/api\/tasks\/([^/]+)\/action$/.exec(String(request?.path || ""));
    const batch = request?.path === "/api/tasks/batch-action";
    if (request?.method !== "POST" || (!individual && !batch)) return [];
    return [{
      batch,
      browser_profile: `${profile.role}:${profile.profile}`,
      request,
      task_id: individual?.[1] || null,
    }];
  }));
}

function assertPhaseTwoTaskActionRevisionSequence(profiles, finalTasks, fixture) {
  assert(Array.isArray(finalTasks), "Phase 2 final task revision projection is missing");
  const initialTasks = fixture?.phase_two?.seeded_state?.tasks;
  assert(Array.isArray(initialTasks), "Phase 2 seeded task revision projection is missing");
  const currentRevision = new Map(initialTasks.map((task) => [task.public_id, task.updated_at_ms]));
  const finalById = new Map(finalTasks.map((task) => [task.public_id, task]));
  const deniedOnly = new Set();
  const touched = new Set();
  let batchRequestCount = 0;
  let deniedRequestCount = 0;
  let successfulRequestCount = 0;
  for (const entry of orderedPhaseTwoTaskActionRequests(profiles)) {
    const { request } = entry;
    const evidence = request.taskAction;
    assert(evidence && typeof evidence === "object",
      `Phase 2 task action omitted revision evidence: ${entry.browser_profile}:${request.path}`);
    assert(new Set(["complete", "reschedule", "skip", "snooze"]).has(evidence.action),
      `Phase 2 task action name is invalid: ${entry.browser_profile}:${request.path}`);
    if (entry.batch) {
      batchRequestCount += 1;
      assert(request.statusCode >= 200 && request.statusCode < 300,
        "Phase 2 batch task action did not succeed");
      const revisions = evidence.expectedRevisions;
      assert(Array.isArray(revisions) && revisions.length > 0,
        "Phase 2 batch task action omitted expected revisions");
      assert(new Set(revisions.map((item) => item.taskId)).size === revisions.length,
        "Phase 2 batch task action duplicated a revision target");
      for (const item of revisions) {
        assert(currentRevision.has(item.taskId),
          `Phase 2 batch task action targeted an unknown task: ${item.taskId}`);
        assert(item.expectedUpdatedAtMs === currentRevision.get(item.taskId),
          `Phase 2 batch task action used a stale revision: ${item.taskId}`);
        const finalTask = finalById.get(item.taskId);
        assert(finalTask && finalTask.updated_at_ms >= item.expectedUpdatedAtMs,
          `Phase 2 batch task action has no closing task revision: ${item.taskId}`);
        currentRevision.set(item.taskId, finalTask.updated_at_ms);
        touched.add(item.taskId);
      }
      assert(evidence.responseUpdatedCount === revisions.length,
        "Phase 2 batch task action response count did not close its revision set");
      continue;
    }

    const taskId = entry.task_id;
    assert(currentRevision.has(taskId), `Phase 2 task action targeted an unknown task: ${taskId}`);
    if (request.statusCode === 403) {
      deniedRequestCount += 1;
      assert(evidence.responseUpdatedAtMs === null,
        `Denied Phase 2 task action exposed a response revision: ${taskId}`);
      deniedOnly.add(taskId);
      continue;
    }
    assert(evidence.expectedUpdatedAtMs === currentRevision.get(taskId),
      `Phase 2 task action request revision was not the current sequence value: ${taskId}`);
    assert(request.statusCode >= 200 && request.statusCode < 300,
      `Phase 2 task action did not succeed: ${taskId}`);
    assert(Number.isSafeInteger(evidence.responseUpdatedAtMs)
      && evidence.responseUpdatedAtMs >= evidence.expectedUpdatedAtMs,
    `Phase 2 task action response omitted its next revision: ${taskId}`);
    currentRevision.set(taskId, evidence.responseUpdatedAtMs);
    touched.add(taskId);
    successfulRequestCount += 1;
  }
  assert(successfulRequestCount > 0 && deniedRequestCount > 0 && batchRequestCount > 0,
    "Phase 2 task revision sequence did not cover success, denial, and batch actions");
  for (const taskId of touched) {
    assert(finalById.get(taskId)?.updated_at_ms === currentRevision.get(taskId),
      `Phase 2 final task revision did not close the browser sequence: ${taskId}`);
  }
  for (const taskId of deniedOnly) {
    if (touched.has(taskId)) continue;
    assert(finalById.get(taskId)?.updated_at_ms === currentRevision.get(taskId),
      `Denied Phase 2 task action changed the final task revision: ${taskId}`);
  }
  return {
    batch_task_revision_request_count: batchRequestCount,
    denied_task_revision_request_count: deniedRequestCount,
    successful_task_revision_request_count: successfulRequestCount,
    task_action_revision_sequence_exact: true,
  };
}

function phaseTwoTaskNotificationClearReasons(profiles, fixture) {
  const reasons = new Map();
  const reasonByAction = {
    complete: "completed",
    reschedule: "rescheduled",
    skip: "skipped",
    snooze: "snoozed",
  };
  for (const entry of orderedPhaseTwoTaskActionRequests(profiles)) {
    const { request } = entry;
    if (!(request.statusCode >= 200 && request.statusCode < 300)) continue;
    const evidence = request.taskAction;
    assert(evidence && reasonByAction[evidence.action],
      `Phase 2 successful task action lacks lifecycle evidence: ${request.path}`);
    const taskIds = entry.batch
      ? evidence.expectedRevisions.map((revision) => revision.taskId)
      : [entry.task_id];
    for (const taskId of taskIds) {
      if (reasons.has(taskId)) continue;
      const partialGroupedCompletion = (
        taskId === fixture.phase_two.task_ids.fertilize_grouped
        && evidence.action === "complete"
      );
      reasons.set(taskId, partialGroupedCompletion ? "superseded" : reasonByAction[evidence.action]);
    }
  }
  return reasons;
}

function phaseTwoBrowserMutationRecords(profiles, fixture) {
  const auditMutationMethods = new Set(["DELETE", "PATCH", "POST", "PUT"]);
  const mutations = (profiles || []).flatMap((profile) => (
    (profile?.requests || []).flatMap((request) => {
      if (!auditMutationMethods.has(request?.method)) return [];
      assert(Number.isSafeInteger(request.statusCode),
        `Phase 2 mutation response status is missing: ${request.method} ${request.path}`);
      const isViewerDenial = request.statusCode === 403 && profile.role === "viewer";
      assert(
        isViewerDenial || (request.statusCode >= 200 && request.statusCode < 300),
        `Phase 2 browser mutation did not have an expected response: ${request.method} ${request.path}`,
      );
      if (request.statusCode >= 200 && request.statusCode < 300) {
        assert(isPhaseTwoAuditPath(request.path),
          `Unknown successful Phase 2 browser mutation path: ${request.method} ${request.path}`);
      }
      assert(isPhaseTwoAuditPath(request.path),
        `Unknown Phase 2 browser mutation path: ${request.method} ${request.path}`);
      const isPublicAuth = new Set([
        "/api/auth/login",
        "/api/auth/passkeys/login/options",
      ]).has(request.path);
      const gardenId = isPublicAuth
        ? null : (request.gardenId === null ? null : Number(request.gardenId));
      assert(gardenId === null || (Number.isSafeInteger(gardenId) && gardenId > 0),
        `Phase 2 mutation garden ID is invalid: ${request.method} ${request.path}`);
      const expectedActor = isPublicAuth ? {
        authType: "none", role: "anonymous", username: "anonymous",
      } : {
        authType: "session", role: profile.role, username: fixture.roles[profile.role],
      };
      assert(
        request.actorAuthType === expectedActor.authType
          && request.actorRole === expectedActor.role
          && request.actorUsername === expectedActor.username,
        `Phase 2 browser mutation actor was incomplete: ${request.method} ${request.path}`,
      );
      assert(isSafeRequestId(request.requestId),
        `Phase 2 browser mutation lacks a request ID: ${request.method} ${request.path}`);
      // A successful login is audited after its session is created. The request
      // is anonymous, while the persisted audit actor is the logged-in user.
      const auditActor = request.path === "/api/auth/login" && request.statusCode === 200
        ? { authType: "session", role: profile.role, username: fixture.roles[profile.role] }
        : expectedActor;
      return [{
        actor_auth_type: auditActor.authType,
        actor_role: auditActor.role,
        actor_username: auditActor.username,
        browser_profile: `${profile.role}:${profile.profile}`,
        garden_id: gardenId,
        method: request.method,
        path: request.path,
        request_id: request.requestId,
        status_code: request.statusCode,
      }];
    })
  ));
  return mutations;
}

function normalizePhaseTwoMutationPath(pathname) {
  return pathname
    .replace(/^\/api\/calendar\/manual-events\/[^/]+$/, "/api/calendar/manual-events/{event_id}")
    .replace(/^\/api\/calendar\/subscriptions\/[^/]+$/, "/api/calendar/subscriptions/{subscription_id}")
    .replace(/^\/api\/weather\/alerts\/\d+\/dismiss$/, "/api/weather/alerts/{alert_id}/dismiss");
}

function assertPhaseTwoBrowserMutationMultiset(
  profiles, fixture, oracle = phaseTwoOracle(), phaseOneRan = false,
) {
  const expectedByProfile = oracle.phase_two?.browser_mutations;
  assert(expectedByProfile && typeof expectedByProfile === "object" && !Array.isArray(expectedByProfile),
    "Phase 2 browser mutation oracle is missing");
  const expected = Object.entries(expectedByProfile).flatMap(([browserProfile, rows]) => {
    assert(Array.isArray(rows), `Phase 2 browser mutation oracle profile is invalid: ${browserProfile}`);
    // Phase 1 has already dismissed each user's prompt in cumulative runs.
    // A fresh Phase 2 fixture still expects those three browser mutations.
    return rows.filter((row) => !(
      phaseOneRan && row.method === "POST"
        && row.path === "/api/auth/passkeys/prompt/dismiss"
    )).map((row) => ({
      browser_profile: browserProfile,
      count: row.count,
      method: row.method,
      path: row.path,
      status_code: row.status_code,
    }));
  });
  const histogram = new Map();
  for (const mutation of phaseTwoBrowserMutationRecords(profiles, fixture)) {
    const logical = {
      browser_profile: mutation.browser_profile,
      method: mutation.method,
      path: normalizePhaseTwoMutationPath(mutation.path),
      status_code: mutation.status_code,
    };
    const key = canonicalJson(logical);
    histogram.set(key, (histogram.get(key) || 0) + 1);
  }
  const actual = [...histogram.entries()].map(([key, count]) => ({ ...JSON.parse(key), count }));
  const sorted = (rows) => rows.map(canonicalJson).sort();
  assert(canonicalJson(sorted(actual)) === canonicalJson(sorted(expected)),
    "Phase 2 browser mutation multiset diverged from the independent oracle");
  return { browser_mutation_multiset_exact: true };
}

function auditRecordMatchesBrowserMutation(event, request) {
  return event.method === request.method
    && event.path === request.path
    && event.status_code === request.status_code
    && event.actor_username === request.actor_username
    && event.actor_role === request.actor_role
    && event.actor_auth_type === request.actor_auth_type
    && event.garden_id === request.garden_id
    && event.request_id === request.request_id;
}

function normalizePhaseThreeMutationPath(pathname) {
  return pathname
    .replace(
      /^\/api\/plots\/([^/]+)\/plants\/[^/]+$/,
      "/api/plots/$1/plants/{created_plant_id}",
    )
    .replace(/^\/api\/plants\/[^/]+$/, "/api/plants/{created_plant_id}")
    .replace(/^\/api\/journal\/[^/]+$/, "/api/journal/{entry_id}")
    .replace(/^\/api\/issues\/[^/]+\/resolve$/, "/api/issues/{issue_id}/resolve")
    .replace(/^\/api\/issues\/[^/]+$/, "/api/issues/{issue_id}")
    .replace(/^\/api\/harvest\/[^/]+$/, "/api/harvest/{entry_id}")
    .replace(/^\/api\/media\/plants\/[^/]+\/cover$/, "/api/media/plants/{plant_id}/cover")
    .replace(/^\/api\/media\/[^/]+\/links$/, "/api/media/{asset_id}/links")
    .replace(/^\/api\/media\/(?!(?:summaries|upload)$)[^/]+$/, "/api/media/{asset_id}");
}

function isPhaseThreeAuditPath(pathname) {
  if (/^\/api\/plots\/[^/]+\/plants\/\{created_plant_id\}$/.test(pathname)) return true;
  return new Set([
    "/api/ai/diagnose-plant",
    "/api/ai/identify-plant",
    "/api/auth/login",
    "/api/auth/passkeys/login/options",
    "/api/auth/passkeys/prompt/dismiss",
    "/api/client-errors",
    "/api/harvest",
    "/api/harvest/{entry_id}",
    "/api/issues",
    "/api/issues/{issue_id}",
    "/api/issues/{issue_id}/resolve",
    "/api/journal",
    "/api/journal/{entry_id}",
    "/api/media/{asset_id}",
    "/api/media/{asset_id}/links",
    "/api/media/plants/{plant_id}/cover",
    "/api/media/summaries",
    "/api/media/upload",
    "/api/plants",
    "/api/plants/{created_plant_id}",
  ]).has(pathname);
}

function phaseThreeBrowserMutationRecords(profiles, fixture) {
  const mutationMethods = new Set(["DELETE", "PATCH", "POST", "PUT"]);
  return (profiles || []).flatMap((profile) => (
    (profile?.requests || []).flatMap((request) => {
      if (!mutationMethods.has(request?.method)) return [];
      assert(Number.isSafeInteger(request.statusCode),
        `Phase 3 mutation response status is missing: ${request.method} ${request.path}`);
      assert(
        (request.statusCode >= 200 && request.statusCode < 300)
          || [403, 409, 410].includes(request.statusCode),
        `Phase 3 browser mutation had an unexpected response: ${request.method} ${request.path}`,
      );
      const normalizedPath = normalizePhaseThreeMutationPath(request.path);
      assert(isPhaseThreeAuditPath(normalizedPath),
        `Unknown Phase 3 browser mutation path: ${request.method} ${request.path}`);
      const isAnonymousAuditPath = new Set([
        "/api/auth/login",
        "/api/auth/passkeys/login/options",
        "/api/client-errors",
      ]).has(request.path);
      const requestGardenId = request.gardenId === null ? null : Number(request.gardenId);
      assert(requestGardenId === null
        || (Number.isSafeInteger(requestGardenId) && requestGardenId > 0),
        `Phase 3 mutation garden ID is invalid: ${request.method} ${request.path}`);
      const gardenId = isAnonymousAuditPath ? null : requestGardenId;
      const expectedActor = isAnonymousAuditPath ? {
        authType: "none", role: "anonymous", username: "anonymous",
      } : {
        authType: "session", role: profile.role, username: fixture.roles[profile.role],
      };
      assert(
        request.actorAuthType === expectedActor.authType
          && request.actorRole === expectedActor.role
          && request.actorUsername === expectedActor.username,
        `Phase 3 browser mutation actor was incomplete: ${request.method} ${request.path}`,
      );
      assert(isSafeRequestId(request.requestId),
        `Phase 3 browser mutation lacks a request ID: ${request.method} ${request.path}`);
      const auditActor = request.path === "/api/auth/login" && request.statusCode === 200
        ? { authType: "session", role: profile.role, username: fixture.roles[profile.role] }
        : expectedActor;
      return [{
        actor_auth_type: auditActor.authType,
        actor_role: auditActor.role,
        actor_username: auditActor.username,
        browser_profile: `${profile.role}:${profile.profile}`,
        garden_id: gardenId,
        method: request.method,
        path: normalizedPath,
        request_id: request.requestId,
        status_code: request.statusCode,
      }];
    })
  ));
}

function assertPhaseThreeAuditEvents(beforeAudit, finalAudit, profiles, fixture) {
  assert(Array.isArray(beforeAudit?.records), "Phase 3 audit boundary records are missing");
  assert(Array.isArray(finalAudit?.records), "Final Phase 3 audit records are missing");
  const beforeById = new Map(beforeAudit.records.map((record) => [record.id, record]));
  const finalById = new Map(finalAudit.records.map((record) => [record.id, record]));
  assert(beforeById.size === beforeAudit.records.length,
    "Phase 3 audit boundary contains duplicate IDs");
  assert(finalById.size === finalAudit.records.length,
    "Final Phase 3 audit state contains duplicate IDs");
  for (const [id, record] of beforeById) {
    assert(finalById.has(id), `Phase 3 unexpectedly deleted audit record: ${id}`);
    assert(canonicalJson(finalById.get(id)) === canonicalJson(record),
      `Phase 3 unexpectedly mutated audit record: ${id}`);
  }
  const events = [...finalById.values()]
    .filter((record) => !beforeById.has(record.id))
    .sort((left, right) => left.id - right.id);
  const unmatched = phaseThreeBrowserMutationRecords(profiles, fixture);
  assert(events.length > 0, "Phase 3 did not persist any audit events");
  for (const event of events) {
    assert(Number.isSafeInteger(event?.id) && event.id > 0,
      "Phase 3 audit event has an invalid ID");
    assert(Number.isSafeInteger(event.occurred_at_ms) && event.occurred_at_ms > 0,
      `Phase 3 audit event timestamp was invalid: ${event.id}`);
    assert(isPhaseThreeAuditPath(event.path),
      `Unexpected Phase 3 audit event path: ${event.method} ${event.path}`);
    assert(isSafeRequestId(event.request_id),
      `Phase 3 audit event lacks a request ID: ${event.id}`);
    const requestIndex = unmatched.findIndex((request) => (
      auditRecordMatchesBrowserMutation(event, request)
    ));
    const sameRequestId = unmatched.find((request) => request.request_id === event.request_id);
    assert(requestIndex >= 0,
      `Phase 3 audit event lacks an exact browser mutation: ${event.method} ${event.path}; ${canonicalJson({
        event,
        request: sameRequestId || null,
      })}`);
    unmatched.splice(requestIndex, 1);
  }
  assert(unmatched.length === 0,
    `Phase 3 browser mutations lacked exactly one audit event: ${unmatched.map((row) => `${row.method} ${row.path}`).join(", ")}`);
  return {
    phase_three_audit_event_count: events.length,
    phase_three_audit_correlation_exact: true,
    phase_three_audit_events_exact: true,
    phase_three_audit_mutations_one_to_one: true,
    phase_three_audit_server_ids_one_to_one: true,
    phase_three_audit_wall_clock_uncontrolled: true,
  };
}

function assertPhaseTwoAuditEvents(beforeAudit, finalAudit, profiles, fixture) {
  assert(Array.isArray(beforeAudit?.records), "Phase 2 audit boundary records are missing");
  assert(Array.isArray(finalAudit?.records), "Final Phase 2 audit records are missing");
  const beforeById = new Map();
  for (const record of beforeAudit.records) {
    assert(Number.isSafeInteger(record?.id) && record.id > 0, "Phase 2 audit boundary has an invalid ID");
    assert(!beforeById.has(record.id), `Phase 2 audit boundary duplicated ID: ${record.id}`);
    beforeById.set(record.id, record);
  }
  const finalById = new Map();
  for (const record of finalAudit.records) {
    assert(Number.isSafeInteger(record?.id) && record.id > 0, "Final Phase 2 audit record has an invalid ID");
    assert(!finalById.has(record.id), `Final Phase 2 audit record was duplicated: ${record.id}`);
    finalById.set(record.id, record);
  }
  for (const [id, record] of beforeById) {
    assert(finalById.has(id), `Phase 2 unexpectedly deleted audit record: ${id}`);
    assert(canonicalJson(finalById.get(id)) === canonicalJson(record),
      `Phase 2 unexpectedly mutated audit record: ${id}`);
  }
  const phaseTwoAuditEvents = [...finalById.values()]
    .filter((record) => !beforeById.has(record.id))
    .sort((left, right) => left.id - right.id);
  assert(phaseTwoAuditEvents.length > 0, "Phase 2 did not persist any audit events");
  const unmatchedBrowserMutations = phaseTwoBrowserMutationRecords(profiles, fixture);
  for (const event of phaseTwoAuditEvents) {
    assert(
      Number.isSafeInteger(event.occurred_at_ms) && event.occurred_at_ms > 0,
      `Phase 2 audit event timestamp was invalid: ${event.id}`,
    );
    assert(
      typeof event.path === "string" && isPhaseTwoAuditPath(event.path),
      `Unexpected Phase 2 audit event path: ${event.method} ${event.path}`,
    );
    assert(["DELETE", "PATCH", "POST", "PUT"].includes(event.method),
      `Phase 2 audit event used a non-mutation method: ${event.method} ${event.path}`);
    assert(Number.isSafeInteger(event.status_code) && (
      (event.status_code >= 200 && event.status_code < 300) || event.status_code === 403
    ), `Phase 2 audit event had an unexpected response: ${event.method} ${event.path}`);
    assert(isSafeRequestId(event.request_id),
      `Phase 2 audit event lacks a request ID: ${event.id}`);
    const requestIndex = unmatchedBrowserMutations.findIndex((request) => (
      auditRecordMatchesBrowserMutation(event, request)
    ));
    assert(requestIndex >= 0,
      `Phase 2 audit event lacks an exact browser mutation: ${event.method} ${event.path}`);
    unmatchedBrowserMutations.splice(requestIndex, 1);
  }
  const unloggedPutMutations = unmatchedBrowserMutations.filter(
    (request) => request.method === "PUT",
  ).length;
  assert(unloggedPutMutations === 0,
    "Phase 2 PUT browser mutations must have exactly one matching audit event");
  assert(unmatchedBrowserMutations.length === 0,
    "Phase 2 audited browser mutations lacked exactly one audit event");
  const auditTimestampsFrozen = phaseTwoAuditEvents.every(
    (event) => event.occurred_at_ms === fixture.clock.attention_now_ms,
  );
  return {
    phase_two_audit_event_count: phaseTwoAuditEvents.length,
    phase_two_audit_correlation_exact: true,
    phase_two_audit_events_exact: true,
    phase_two_audit_mutations_one_to_one: true,
    phase_two_audit_server_ids_one_to_one: true,
    phase_two_audit_timestamps_frozen: auditTimestampsFrozen,
    phase_two_audit_wall_clock_uncontrolled: true,
    phase_two_unlogged_put_mutation_count: unloggedPutMutations,
  };
}

function assertPhaseTwoOfflineOperationReplay(profiles, state, fixture) {
  const profile = (profiles || []).find(
    (entry) => entry?.role === "editor" && entry?.profile === "mobile",
  );
  const replay = profile?.checks?.offline_task_operation_ids;
  assert(replay && typeof replay === "object", "Phase 2 offline operation-ID evidence is missing");
  const queued = replay.queued_operations;
  const remaining = replay.remaining_operations;
  const replayed = replay.replayed_operations;
  assert(Array.isArray(queued) && Array.isArray(remaining) && Array.isArray(replayed),
    "Phase 2 offline operation-ID evidence is incomplete");
  assert(remaining.length === 0, "Phase 2 offline queue retained operation IDs after replay");
  const expected = [
    { action: "complete", key: "editor_offline", type: "task_complete" },
    { action: "skip", key: "prune_desktop", type: "task_skip" },
    { action: "snooze", key: "stale_manual_water", type: "task_snooze" },
    { action: "reschedule", key: "fertilize_grouped", type: "task_reschedule" },
  ].sort((left, right) => `${left.type}:${left.key}`.localeCompare(`${right.type}:${right.key}`));
  assert(queued.length === expected.length && replayed.length === expected.length,
    "Phase 2 offline operation-ID count was unexpected");
  const queuedByTask = new Map();
  for (const item of queued) {
    assert(typeof item?.task_id === "string" && typeof item?.type === "string",
      "Phase 2 queued offline operation identity was invalid");
    assert(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(
      String(item.operation_id),
    ), "Phase 2 queued offline operation ID was not UUIDv4");
    assert(!queuedByTask.has(item.task_id), "Phase 2 queued offline operation target was duplicated");
    queuedByTask.set(item.task_id, item);
  }
  assert(new Set([...queuedByTask.values()].map((item) => item.operation_id)).size === queuedByTask.size,
    "Phase 2 queued offline operation ID was reused");
  assert(
    canonicalJson([...queuedByTask.values()].map((item) => ({ task_id: item.task_id, type: item.type }))
      .sort((left, right) => `${left.type}:${left.task_id}`.localeCompare(`${right.type}:${right.task_id}`)))
      === canonicalJson(expected.map((item) => ({
        task_id: fixture.phase_two.task_ids[item.key], type: item.type,
      }))),
    "Phase 2 queued offline operation targets were unexpected",
  );
  const replayedByTask = new Map();
  for (const item of replayed) {
    assert(typeof item?.task_id === "string" && typeof item?.action === "string",
      "Phase 2 replayed offline operation identity was invalid");
    assert(item.operation_id === queuedByTask.get(item.task_id)?.operation_id,
      "Phase 2 replayed offline operation ID changed");
    assert(!replayedByTask.has(item.task_id), "Phase 2 replayed offline operation target was duplicated");
    replayedByTask.set(item.task_id, item);
  }
  assert(
    canonicalJson([...replayedByTask.values()].map((item) => ({ action: item.action, task_id: item.task_id }))
      .sort((left, right) => `${left.action}:${left.task_id}`.localeCompare(`${right.action}:${right.task_id}`)))
      === canonicalJson(expected.map((item) => ({
        action: item.action, task_id: fixture.phase_two.task_ids[item.key],
      })).sort((left, right) => `${left.action}:${left.task_id}`.localeCompare(`${right.action}:${right.task_id}`))),
    "Phase 2 replayed offline operations were unexpected",
  );
  const durableByTask = new Map((state.offline_operations || []).map((item) => [item.target_id, item]));
  for (const [taskId, queuedItem] of queuedByTask) {
    assert(durableByTask.get(taskId)?.operation_id === queuedItem.operation_id,
      "Phase 2 durable offline operation ID did not match the queued replay ID");
  }
  return { offline_operation_ids_preserved_before_after_replay: true };
}

function expectedPhaseTwoCanonicalAttentionRules({
  issueDigest = true,
  issueInbox = false,
  issueSeverity = "normal",
} = {}) {
  const panelFirst = { digest: false, inbox: false, min_severity: "low", panel: true };
  const needsAction = { digest: false, inbox: true, min_severity: "low", panel: true };
  const warning = { digest: true, inbox: true, min_severity: "normal", panel: true };
  const upcoming = { digest: false, inbox: false, min_severity: "high", panel: true };
  const issueRule = {
    digest: issueDigest,
    inbox: issueInbox,
    min_severity: issueSeverity,
    panel: true,
  };
  return {
    calendar_event_due: { ...upcoming },
    dry_spell: { ...warning },
    frost_warning: { ...warning },
    heat_wave: { ...warning },
    issue_follow_up_due: { ...issueRule },
    issue_follow_up_overdue: { ...issueRule },
    needs_action: { ...needsAction },
    no_action_needed: { digest: false, inbox: false, panel: true },
    rain_alert: { ...warning },
    system: { digest: false, inbox: true, min_severity: "low", panel: true },
    task_completed: { ...panelFirst },
    task_due: { ...needsAction },
    task_expired: { ...panelFirst },
    task_generated: { ...panelFirst },
    task_overdue: { ...needsAction },
    task_skipped: { ...panelFirst },
    task_snoozed_active: { ...panelFirst },
    task_upcoming: { ...upcoming },
    upcoming: { ...upcoming },
    warning: { ...warning },
    watering_covered_by_rain: { ...panelFirst },
    watering_rescheduled_by_rain: { ...panelFirst },
    weather_alert: { ...warning },
  };
}

function expectedPhaseTwoNotificationRules({
  issueEmail = true,
  issueInApp = false,
  issueSeverity = "normal",
} = {}) {
  return {
    issue_created: {
      email_enabled: issueEmail,
      in_app_enabled: issueInApp,
      min_severity: issueSeverity,
    },
    system: { email_enabled: true, in_app_enabled: true, min_severity: "low" },
    task_due: { email_enabled: false, in_app_enabled: true, min_severity: "low" },
    task_generated: { email_enabled: false, in_app_enabled: false, min_severity: "low" },
    task_overdue: { email_enabled: false, in_app_enabled: true, min_severity: "low" },
    task_upcoming: { email_enabled: false, in_app_enabled: false, min_severity: "high" },
    "weather_alert:dry_spell": {
      email_enabled: true, in_app_enabled: true, min_severity: "normal",
    },
    "weather_alert:frost_warning": {
      email_enabled: true, in_app_enabled: true, min_severity: "normal",
    },
    "weather_alert:heat_wave": {
      email_enabled: true, in_app_enabled: true, min_severity: "normal",
    },
    "weather_alert:rain_surplus": {
      email_enabled: true, in_app_enabled: true, min_severity: "normal",
    },
  };
}

function assertPhaseTwoScopedMutableRows(
  semantic,
  finalRows,
  fixture,
  validatedMaintenanceEvidence = false,
) {
  assert(validatedMaintenanceEvidence === true,
    "Phase 2 scoped row identities require independent logical maintenance validation");
  assert(semantic && typeof semantic === "object", "Phase 2 scoped mutable-row evidence is missing");
  const before = semantic.rows_before;
  const after = semantic.rows_after;
  assert(before && after && typeof before === "object" && typeof after === "object",
    "Phase 2 scoped mutable-row boundaries are missing");
  const expectedDeliveryNotifications = new Set([
    fixture.phase_two.preference_delivery.eligible.public_id,
    fixture.phase_two.preference_delivery.ineligible.public_id,
  ]);
  for (const table of ["tasks", "notifications", "weather_alerts"]) {
    assert(Array.isArray(before[table]) && Array.isArray(after[table]) && Array.isArray(finalRows[table]),
      `Phase 2 scoped ${table} projection is missing`);
    const projection = (rows, label) => {
      const values = rows.map((row) => ({
        identity: table === "weather_alerts" ? `row:${row.row_id}` : `public:${row.public_id}`,
        row_id: row.row_id,
      }))
        .sort((left, right) => left.row_id - right.row_id);
      assert(values.every((row) => Number.isSafeInteger(row.row_id) && row.row_id > 0
        && typeof row.identity === "string" && row.identity.length > 0),
      `Phase 2 scoped ${table} ${label} projection has an invalid identity`);
      assert(new Set(values.map((row) => row.row_id)).size === values.length,
        `Phase 2 scoped ${table} ${label} projection duplicated a row ID`);
      assert(new Set(values.map((row) => row.identity)).size === values.length,
        `Phase 2 scoped ${table} ${label} projection duplicated an identity`);
      return values;
    };
    const beforeProjection = projection(before[table], "before-maintenance");
    const afterProjection = projection(after[table], "after-maintenance");
    const finalProjection = projection(finalRows[table], "final");
    // Row IDs are allocation-dependent. They are only retained as lifecycle identities after the
    // independent oracle comparison has validated every maintenance row's logical content.
    const afterIdentities = new Set(afterProjection.map((row) => row.identity));
    for (const row of beforeProjection) {
      assert(afterIdentities.has(row.identity),
        `Phase 2 maintenance deleted scoped ${table} row: ${row.identity}`);
    }
    const expectedIdentities = new Set(afterIdentities);
    if (table === "notifications") {
      for (const publicId of expectedDeliveryNotifications) {
        expectedIdentities.add(`public:${publicId}`);
      }
      if (
        fixture.gardens?.alpha?.id
        && fixture.phase_two.task_ids?.fertilize_grouped
        && fixture.roles?.admin
        && fixture.roles?.editor
        && fixture.roles?.viewer
        && fixture.clock?.attention_now_ms
      ) {
        const browserCreated = finalRows.notifications.filter((row) => (
          !expectedIdentities.has(`public:${row.public_id}`)
          && row.garden_id === fixture.gardens.alpha.id
          && row.target_id === fixture.phase_two.task_ids.fertilize_grouped
          && row.target_type === "task"
          && row.notification_type === "task_due"
          && row.created_at_ms === fixture.clock.attention_now_ms
          && row.cleared_at_ms === fixture.clock.attention_now_ms
        ));
        const browserCreatedByUser = new Map(browserCreated.map((row) => [row.username, row]));
        assert(browserCreated.length === 3 && browserCreatedByUser.size === 3,
          "Phase 2 browser created an unexpected grouped-task notification set");
        assert(browserCreatedByUser.get(fixture.roles.admin)?.clear_reason === "rescheduled",
          "Phase 2 admin grouped-task notification did not retain its expected clear reason");
        assert(browserCreatedByUser.get(fixture.roles.editor)?.clear_reason === "rescheduled",
          "Phase 2 editor grouped-task notification did not retain its expected clear reason");
        assert(browserCreatedByUser.get(fixture.roles.viewer)?.clear_reason === "rescheduled",
          "Phase 2 viewer grouped-task notification did not retain its expected clear reason");
        for (const row of browserCreated) {
          expectedIdentities.add(`public:${row.public_id}`);
        }
      }
    }
    assert(
      canonicalJson(finalProjection.map((row) => row.identity).sort())
        === canonicalJson([...expectedIdentities].sort()),
      `Phase 2 scoped ${table} projection contained an extra or missing mutable row`,
    );
    assert(finalProjection.length === expectedIdentities.size,
      `Phase 2 scoped ${table} count did not match its exact projection`);
  }
  return { scoped_mutable_row_projections_exact: true };
}

function semanticHistogram(rows, keyForRow) {
  const counts = {};
  for (const row of rows) {
    const key = String(keyForRow(row) || "");
    assert(key, "Phase 2 maintenance semantic histogram has an empty key");
    counts[key] = (counts[key] || 0) + 1;
  }
  return Object.fromEntries(Object.entries(counts).sort(([left], [right]) => (
    left.localeCompare(right)
  )));
}

function assertPhaseTwoMaintenanceSpec(createdByTable, summary, fixture, oracle = phaseTwoOracle()) {
  const spec = oracle?.phase_two?.maintenance;
  assert(spec && typeof spec === "object", "Phase 2 maintenance oracle specification is missing");
  const exact = (actual, expected, label) => assert(
    canonicalJson(actual) === canonicalJson(expected),
    `Phase 2 maintenance ${label} diverged from the independent oracle`,
  );
  const taskRows = createdByTable.tasks.created;
  const notificationRows = createdByTable.notifications.created;
  const weatherRows = createdByTable.weather_alerts.created;
  exact(taskRows.length, spec.created?.tasks?.total, "task count");
  exact(
    semanticHistogram(taskRows, (row) => row.task_type),
    spec.created?.tasks?.by_type,
    "task-type histogram",
  );
  exact(
    semanticHistogram(taskRows, (row) => String(row.rule_source || "").split(":")[0]),
    spec.created?.tasks?.by_rule_family,
    "task rule-family histogram",
  );
  exact(notificationRows.length, spec.created?.notifications?.total, "notification count");
  exact(
    semanticHistogram(
      notificationRows,
      (row) => `${row.notification_type}:${row.notification_subtype || ""}`,
    ),
    spec.created?.notifications?.by_type,
    "notification type/subtype histogram",
  );
  const roleByUsername = new Map(Object.entries(fixture.roles || {}).map(
    ([role, username]) => [username, role],
  ));
  exact(
    semanticHistogram(notificationRows, (row) => roleByUsername.get(row.username)),
    spec.created?.notifications?.by_role,
    "notification role histogram",
  );
  exact(weatherRows.length, spec.created?.weather_alerts?.total, "weather-alert count");
  exact(
    semanticHistogram(weatherRows, (row) => row.alert_type),
    spec.created?.weather_alerts?.by_type,
    "weather-alert type histogram",
  );
  exact(
    Object.fromEntries(["notifications", "tasks", "weather_alerts"].map((table) => (
      [table, createdByTable[table].mutated_existing.length]
    ))),
    spec.mutated_existing,
    "existing-row mutation histogram",
  );
  exact(summary, spec.summary, "summary");
  return { maintenance_oracle_spec_exact: true };
}

function replaceOracleTemplate(template, values) {
  assert(typeof template === "string" && template.length > 0,
    "Phase 2 oracle template is invalid");
  return template.replace(/\{([a-z_]+)\}/g, (_match, key) => {
    assert(Object.hasOwn(values, key), `Phase 2 oracle template value is missing: ${key}`);
    return String(values[key]);
  });
}

function sortedLogicalRows(rows) {
  return rows.map((row) => canonicalJson(row)).sort();
}

function assertLogicalRowsEqual(actualRows, expectedRows, label) {
  const actual = sortedLogicalRows(actualRows);
  const expected = sortedLogicalRows(expectedRows);
  if (canonicalJson(actual) === canonicalJson(expected)) return;
  const firstMismatch = Array.from(
    { length: Math.max(actual.length, expected.length) },
    (_value, index) => index,
  ).find((index) => actual[index] !== expected[index]);
  throw new Error(
    `Phase 2 maintenance ${label} diverged from the independent oracle; `
      + `first mismatch at ${firstMismatch}: actual=${actual[firstMismatch] ?? "<missing>"} `
      + `expected=${expected[firstMismatch] ?? "<missing>"}`,
  );
}

function endOfUtcDayMs(value) {
  const timestamp = Date.parse(`${value}T23:59:59.999Z`);
  assert(Number.isSafeInteger(timestamp), `Phase 2 oracle date is invalid: ${value}`);
  return timestamp;
}

function maintenanceAlertTypesById(createdByTable) {
  const mapping = new Map();
  for (const row of [
    ...(createdByTable.weather_alerts?.created || []),
    ...(createdByTable.weather_alerts?.mutated_existing || []).map((pair) => pair.after),
  ]) {
    assert(Number.isSafeInteger(row?.row_id) && typeof row.alert_type === "string",
      "Phase 2 maintenance weather alert identity is invalid");
    assert(!mapping.has(row.row_id), `Phase 2 maintenance weather alert ID was duplicated: ${row.row_id}`);
    mapping.set(row.row_id, row.alert_type);
  }
  return mapping;
}

function normalizeMaintenanceTaskLogicalRow(row, alertTypesById) {
  const weatherAlertId = row?.metadata?.weather_alert_id;
  const weatherAlertType = weatherAlertId === undefined ? null : alertTypesById.get(weatherAlertId);
  if (weatherAlertId !== undefined) {
    assert(weatherAlertType, "Phase 2 maintenance task references an unknown weather alert");
  }
  const ruleSource = String(row.rule_source || "").replace(
    /^auto:([^:]+):\d+:([^:]+)$/,
    (_match, rule, plantId) => `auto:${rule}:${weatherAlertType}:${plantId}`,
  );
  const { weather_alert_id: _weatherAlertId, ...taskMetadata } = row.metadata || {};
  return {
    completed_at_ms: row.completed_at_ms,
    created_at_ms: row.created_at_ms,
    due_on: row.due_on,
    garden_id: row.garden_id,
    metadata: weatherAlertType ? { ...taskMetadata, weather_alert_type: weatherAlertType } : row.metadata,
    plant_ids: [...row.plant_ids].sort(),
    plot_ids: [...row.plot_ids].sort(),
    rule_source: ruleSource,
    severity: row.severity,
    snoozed_until: row.snoozed_until,
    status: row.status,
    task_type: row.task_type,
    title: row.title,
    updated_at_ms: row.updated_at_ms,
  };
}

function expectedPhaseTwoMaintenanceTaskRows(fixture, oracle) {
  const fixtureContract = oracle.phase_two.fixture;
  const logical = oracle.phase_two.maintenance.logical_rows;
  const alphaPlants = fixtureContract.maintenance_alpha_plants;
  const weekly = logical.weekly_water;
  const taskRows = [];
  const base = {
    completed_at_ms: null,
    created_at_ms: fixture.clock.attention_now_ms,
    garden_id: fixture.gardens.alpha.id,
    severity: "normal",
    snoozed_until: null,
    status: "pending",
    updated_at_ms: fixture.clock.attention_now_ms,
  };
  for (const plant of alphaPlants) {
    for (const dueOn of weekly.due_on) {
      taskRows.push({
        ...base,
        due_on: dueOn,
        metadata: {
          description_generated: true,
          description_no: replaceOracleTemplate(weekly.description_template, { plant_name: plant.name }),
          description_source: "care_instructions",
        },
        plant_ids: [plant.id],
        plot_ids: [weekly.plot_id],
        rule_source: `water:${plant.id}:${dueOn}`,
        task_type: "water",
        title: replaceOracleTemplate(weekly.title_template, { plant_name: plant.name }),
      });
    }
  }
  for (const [rule, specification] of Object.entries(logical.weather_generated_tasks)) {
    const targetPlants = specification.plant_ids
      ? alphaPlants.filter((plant) => specification.plant_ids.includes(plant.id))
      : alphaPlants;
    for (const plant of targetPlants) {
      taskRows.push({
        ...base,
        due_on: specification.due_on,
        metadata: {
          description_no: replaceOracleTemplate(specification.description_template, {
            plant_name: plant.name,
          }),
          weather_alert_type: rule === "dry_water" ? "dry_spell"
            : rule === "frost_protect" ? "frost_warning" : "heat_wave",
          weather_valid_from: oracle.phase_two.maintenance.logical_rows.weather_alerts[
            rule === "dry_water" ? "dry_spell" : rule === "frost_protect" ? "frost_warning" : "heat_wave"
          ].valid_from,
          weather_valid_until: specification.valid_until,
        },
        plant_ids: [plant.id],
        plot_ids: [weekly.plot_id],
        rule_source: `auto:${rule}:${rule === "dry_water" ? "dry_spell"
          : rule === "frost_protect" ? "frost_warning" : "heat_wave"}:${plant.id}`,
        severity: specification.severity,
        task_type: specification.task_type,
        title: replaceOracleTemplate(specification.title_template, {
          plant_name: plant.name,
          plot_id: weekly.plot_id,
        }),
      });
    }
  }
  return taskRows;
}

function expectedPhaseTwoWeatherLogicalRows(fixture, oracle) {
  const alphaPlants = oracle.phase_two.fixture.maintenance_alpha_plants;
  const specifications = oracle.phase_two.maintenance.logical_rows.weather_alerts;
  const advice = alphaPlants.map((plant) => ({
    care_watering: "water regularly",
    name: plant.name,
    plt_id: plant.id,
  }));
  const wateringAlerts = ["dry_spell", "heat_wave"].map((alertType) => {
    const specification = specifications[alertType];
    const metadata = {
      days: specification.days,
      forecast_plant_links_authoritative: true,
      plant_advice: advice,
    };
    if (alertType === "heat_wave") metadata.peak = specification.peak;
    return {
      alert_type: alertType,
      created_at_ms: fixture.clock.attention_now_ms,
      description: specification.description,
      dismissed: false,
      garden_id: fixture.gardens.alpha.id,
      metadata,
      plant_ids: alphaPlants.map((plant) => plant.id).sort(),
      severity: specification.severity,
      title: specification.title,
      valid_from: specification.valid_from,
      valid_until: specification.valid_until,
    };
  });
  const frost = specifications.frost_warning;
  return [
    ...wateringAlerts,
    {
      alert_type: "frost_warning",
      created_at_ms: fixture.clock.attention_now_ms,
      description: frost.description,
      dismissed: false,
      garden_id: fixture.gardens.alpha.id,
      metadata: {
        coldest: -3,
        coldest_date: frost.valid_from,
        forecast_plant_links_authoritative: true,
        frost_days: [[frost.valid_from, -3]],
        plant_advice: [{
          hardiness: "H1",
          min_safe_temp: 15,
          name: fixture.phase_two.plant_names.fertilize_mobile,
          plt_id: fixture.phase_two.plant_ids.fertilize_mobile,
        }],
      },
      plant_ids: [...oracle.phase_two.maintenance.logical_rows.weather_generated_tasks
        .frost_protect.plant_ids].sort(),
      severity: frost.severity,
      title: frost.title,
      valid_from: frost.valid_from,
      valid_until: frost.valid_until,
    },
  ];
}

function normalizeMaintenanceWeatherLogicalRow(row) {
  return {
    alert_type: row.alert_type,
    created_at_ms: row.created_at_ms,
    description: row.description,
    dismissed: row.dismissed,
    garden_id: row.garden_id,
    metadata: row.metadata,
    plant_ids: [...row.plant_ids].sort(),
    severity: row.severity,
    title: row.title,
    valid_from: row.valid_from,
    valid_until: row.valid_until,
  };
}

function normalizeMaintenanceNotificationLogicalRow(row, alertTypesById) {
  const { alert_id: alertId, ...notificationMetadata } = row.metadata || {};
  const metadata = row.notification_type === "weather_alert" ? {
    ...notificationMetadata,
    alert_type: alertTypesById.get(alertId),
  } : row.metadata;
  if (row.notification_type === "weather_alert") {
    assert(metadata.alert_type, "Phase 2 weather notification references an unknown alert");
  }
  return {
    body: row.body,
    clear_reason: row.clear_reason,
    cleared_at_ms: row.cleared_at_ms,
    created_at_ms: row.created_at_ms,
    dismissed: row.dismissed,
    emailed_at_ms: row.emailed_at_ms,
    expires_at_ms: row.expires_at_ms,
    garden_id: row.garden_id,
    metadata,
    notification_subtype: row.notification_subtype,
    notification_type: row.notification_type,
    read_at_ms: row.read_at_ms,
    severity: row.severity,
    target_id: row.target_id,
    target_type: row.target_type,
    title: row.title,
    username: row.username,
  };
}

function expectedPhaseTwoMaintenanceNotificationRows(fixture, oracle) {
  const fixtureContract = oracle.phase_two.fixture;
  const weatherSpecifications = oracle.phase_two.maintenance.logical_rows.weather_alerts;
  const users = [fixture.roles.admin, fixture.roles.editor, fixture.roles.viewer];
  const rows = [];
  const standard = {
    clear_reason: "",
    cleared_at_ms: null,
    created_at_ms: fixture.clock.attention_now_ms,
    dismissed: false,
    emailed_at_ms: null,
    garden_id: fixture.gardens.alpha.id,
    notification_subtype: "",
    read_at_ms: null,
    severity: "normal",
    target_type: "task",
  };
  const taskRows = [
    ...fixtureContract.due_task_notifications.map((task) => ({ ...task, notification_type: "task_due" })),
    ...fixtureContract.overdue_task_notifications.map((task) => ({ ...task, notification_type: "task_overdue" })),
  ];
  for (const task of taskRows) {
    const dueOn = task.due_on || fixtureContract.date;
    const due = task.notification_type === "task_due";
    for (const username of users) {
      rows.push({
        ...standard,
        body: due ? "Due today" : `Due on ${dueOn}`,
        expires_at_ms: endOfUtcDayMs(fixtureContract.date),
        metadata: {
          due_on: dueOn,
          plant_count: task.plants.length,
          plants: task.plants,
          task_title: task.task_title,
        },
        notification_type: task.notification_type,
        target_id: task.task_id,
        title: `${due ? "Due today" : "Overdue"}: ${task.task_title} (${task.plants.join(", ")})`,
        username,
      });
    }
  }
  for (const [alertType, specification] of Object.entries(weatherSpecifications)) {
    for (const username of users) {
      rows.push({
        ...standard,
        body: specification.description,
        expires_at_ms: endOfUtcDayMs(specification.valid_until),
        metadata: {
          alert_type: alertType,
          severity: specification.severity,
          valid_from: specification.valid_from,
          valid_until: specification.valid_until,
        },
        notification_subtype: alertType,
        notification_type: "weather_alert",
        severity: specification.severity,
        target_id: `${alertType}:${specification.valid_from}`,
        target_type: "weather_alert",
        title: specification.title,
        username,
      });
    }
  }
  return rows;
}

function assertPhaseTwoMaintenanceLogicalRows(createdByTable, fixture, oracle = phaseTwoOracle()) {
  const alertTypesById = maintenanceAlertTypesById(createdByTable);
  const actualTasks = createdByTable.tasks.created.map((row) => (
    normalizeMaintenanceTaskLogicalRow(row, alertTypesById)
  ));
  const actualNotifications = createdByTable.notifications.created.map((row) => (
    normalizeMaintenanceNotificationLogicalRow(row, alertTypesById)
  ));
  const actualWeather = createdByTable.weather_alerts.created.map(normalizeMaintenanceWeatherLogicalRow);
  assertLogicalRowsEqual(
    actualTasks,
    expectedPhaseTwoMaintenanceTaskRows(fixture, oracle),
    "task logical rows",
  );
  assertLogicalRowsEqual(
    actualNotifications,
    expectedPhaseTwoMaintenanceNotificationRows(fixture, oracle),
    "notification logical rows",
  );
  assertLogicalRowsEqual(
    actualWeather,
    expectedPhaseTwoWeatherLogicalRows(fixture, oracle),
    "weather logical rows",
  );
  return { maintenance_logical_rows_exact: true };
}

function assertPhaseTwoMaintenanceSemanticState(
  maintenance,
  state,
  fixture,
  preferenceDelivery,
  oracle = phaseTwoOracle(),
  profiles = [],
) {
  const semantic = maintenance?.maintenance_semantic_state;
  assert(semantic && typeof semantic === "object", "Phase 2 maintenance semantic state is missing");
  assert(semantic.frozen_now_ms === fixture.clock.attention_now_ms,
    "Phase 2 maintenance semantic state did not use the frozen timestamp");
  const createdByTable = semantic.maintenance_created;
  assert(createdByTable && typeof createdByTable === "object",
    "Phase 2 maintenance created-row evidence is missing");
  const expectedTables = ["tasks", "notifications", "weather_alerts"];
  const fixtureSpecEvidence = assertPhaseTwoMaintenanceSpec(
    createdByTable,
    maintenance.summary,
    fixture,
    oracle,
  );
  const createdCounts = {};
  for (const table of expectedTables) {
    const evidence = createdByTable[table];
    assert(evidence && typeof evidence === "object", `Phase 2 maintenance ${table} evidence is missing`);
    assert(Array.isArray(evidence.created) && Array.isArray(evidence.mutated_existing),
      `Phase 2 maintenance ${table} semantic rows are missing`);
    const rowIds = new Set();
    for (const section of ["created", "mutated_existing"]) {
      for (const entry of evidence[section]) {
        const row = section === "mutated_existing"
          ? assertMaintenanceMutationPair(entry, table)
          : entry;
        assert(Number.isSafeInteger(row?.row_id) && row.row_id > 0,
          `Phase 2 maintenance ${table} row has an invalid identity`);
        assert(!rowIds.has(row.row_id),
          `Phase 2 maintenance ${table} row was duplicated across semantic evidence`);
        rowIds.add(row.row_id);
        assert(row.garden_id === fixture.gardens.alpha.id,
          `Phase 2 maintenance ${table} changed the wrong garden`);
      }
    }
    createdCounts[table] = evidence.created.length;
  }
  assertExpectedMaintenanceMutations(createdByTable, fixture, oracle);
  const logicalRowsEvidence = assertPhaseTwoMaintenanceLogicalRows(createdByTable, fixture, oracle);

  const tasks = createdByTable.tasks.created;
  const taskPublicIds = new Set();
  for (const task of tasks) {
    assert(typeof task.public_id === "string" && task.public_id.length > 0,
      "Phase 2 maintenance task has no public ID");
    assert(!taskPublicIds.has(task.public_id),
      `Phase 2 maintenance created duplicate task: ${task.public_id}`);
    taskPublicIds.add(task.public_id);
    assert(task.created_at_ms === fixture.clock.attention_now_ms
      && task.updated_at_ms === fixture.clock.attention_now_ms,
    `Phase 2 maintenance task timestamp was not frozen: ${task.public_id}`);
    assert(typeof task.task_type === "string" && task.task_type.length > 0
      && typeof task.rule_source === "string" && task.rule_source.length > 0
      && typeof task.status === "string" && task.status.length > 0,
    `Phase 2 maintenance task semantics were incomplete: ${task.public_id}`);
    assert(Array.isArray(task.plant_ids) && Array.isArray(task.plot_ids),
      `Phase 2 maintenance task links were missing: ${task.public_id}`);
  }

  const notifications = createdByTable.notifications.created;
  const notificationPublicIds = new Set();
  for (const notification of notifications) {
    assert(typeof notification.public_id === "string" && notification.public_id.length > 0,
      "Phase 2 maintenance notification has no public ID");
    assert(!notificationPublicIds.has(notification.public_id),
      `Phase 2 maintenance created duplicate notification: ${notification.public_id}`);
    notificationPublicIds.add(notification.public_id);
    assert(notification.created_at_ms === fixture.clock.attention_now_ms,
      `Phase 2 maintenance notification timestamp was not frozen: ${notification.public_id}`);
    assert(typeof notification.notification_type === "string" && notification.notification_type.length > 0
      && typeof notification.target_type === "string" && notification.target_type.length > 0
      && typeof notification.target_id === "string" && notification.target_id.length > 0,
    `Phase 2 maintenance notification semantics were incomplete: ${notification.public_id}`);
  }

  const weatherAlerts = createdByTable.weather_alerts.created;
  const weatherKeys = new Set();
  for (const alert of weatherAlerts) {
    const key = `${alert.alert_type}:${alert.valid_from}:${alert.valid_until}:${alert.row_id}`;
    assert(!weatherKeys.has(key), `Phase 2 maintenance created duplicate weather alert: ${key}`);
    weatherKeys.add(key);
    assert(alert.created_at_ms === fixture.clock.attention_now_ms,
      `Phase 2 maintenance weather alert timestamp was not frozen: ${alert.row_id}`);
    assert(typeof alert.alert_type === "string" && alert.alert_type.length > 0
      && typeof alert.severity === "string" && alert.severity.length > 0
      && Array.isArray(alert.plant_ids),
    `Phase 2 maintenance weather alert semantics were incomplete: ${alert.row_id}`);
  }

  // summary counts alone are never accepted as Phase 2 maintenance evidence.
  assert(
    maintenance.summary?.tasks_auto_created + maintenance.summary?.weather_tasks_created
      === createdCounts.tasks,
    "Phase 2 maintenance task summary disagreed with semantic rows");
  assert(maintenance.summary?.notifications_created === createdCounts.notifications,
    "Phase 2 maintenance notification summary disagreed with semantic rows");
  assert(maintenance.summary?.weather_alerts_created === createdCounts.weather_alerts,
    "Phase 2 maintenance weather summary disagreed with semantic rows");
  const finalRows = state?.maintenance_rows;
  assert(finalRows && typeof finalRows === "object",
    "Final Phase 2 maintenance-row projection is missing");
  assert(Array.isArray(preferenceDelivery?.delivery_notifications),
    "Phase 2 maintenance notification delivery boundary is missing");
  const deliveredIds = new Set(
    preferenceDelivery.delivery_notifications.map((notification) => notification.public_id),
  );
  const taskClearReasons = phaseTwoTaskNotificationClearReasons(profiles, fixture);
  const viewerDismissedWeatherIds = new Set((state.item_states || [])
    .filter((item) => (
      item.username === fixture.roles.viewer
      && item.garden_id === fixture.gardens.alpha.id
      && item.user_state === "dismissed"
      && /^attn:weather:alert:\d+$/.test(item.item_id)
    ))
    .map((item) => Number(item.item_id.split(":").at(-1))));
  const viewerDismissedWeatherTargets = new Set(finalRows.weather_alerts
    .filter((alert) => viewerDismissedWeatherIds.has(alert.row_id))
    .map((alert) => `${alert.alert_type}:${alert.valid_from}`));
  assert(viewerDismissedWeatherTargets.size === 2,
    "Phase 2 viewer maintenance weather notification targets were missing");
  for (const table of expectedTables) {
    assert(Array.isArray(finalRows[table]),
      `Final Phase 2 maintenance ${table} projection is missing`);
    const expectedRows = createdByTable[table].created;
    const finalByRowId = new Map(finalRows[table].map((row) => [row.row_id, row]));
    assert(finalByRowId.size === finalRows[table].length,
      `Final Phase 2 maintenance ${table} projection duplicated a row`);
    for (const expected of expectedRows) {
      const finalRow = finalByRowId.get(expected.row_id);
      assert(finalRow, `Phase 2 maintenance ${table} row disappeared: ${expected.row_id}`);
      if (table === "notifications") {
        exactMaintenanceNotification(
          finalRow,
          expectedPhaseTwoMaintenanceNotification(
            expected,
            fixture,
            deliveredIds,
            viewerDismissedWeatherTargets,
            taskClearReasons,
          ),
        );
      } else {
        assert(canonicalJson(finalRow) === canonicalJson(expected),
          `Phase 2 unexpectedly mutated maintenance ${table} row: ${expected.row_id}`);
      }
    }
  }
  return {
    ...fixtureSpecEvidence,
    ...logicalRowsEvidence,
    ...assertPhaseTwoScopedMutableRows(semantic, finalRows, fixture, true),
  };
}

function assertMaintenanceMutationPair(pair, table) {
  assert(pair && typeof pair === "object", `Phase 2 maintenance ${table} mutation is missing`);
  const before = pair.before;
  const after = pair.after;
  assert(before && typeof before === "object" && after && typeof after === "object",
    `Phase 2 maintenance ${table} mutation lacks before/after evidence`);
  assert(Number.isSafeInteger(before.row_id) && before.row_id > 0 && before.row_id === after.row_id,
    `Phase 2 maintenance ${table} mutation changed row identity`);
  assert(before.garden_id === after.garden_id,
    `Phase 2 maintenance ${table} mutation changed garden ownership`);
  assert(canonicalJson(before) !== canonicalJson(after),
    `Phase 2 maintenance ${table} mutation did not contain a change`);
  return after;
}

function assertExpectedMaintenanceMutations(createdByTable, fixture, oracle = phaseTwoOracle()) {
  const expectedMutations = oracle.phase_two.maintenance.mutated_existing;
  const taskMutations = createdByTable.tasks.mutated_existing;
  assert(taskMutations.length === expectedMutations.tasks,
    "Phase 2 maintenance mutated an unexpected number of existing tasks");
  const taskMutation = taskMutations[0];
  const beforeTask = taskMutation.before;
  const afterTask = taskMutation.after;
  assert(
    beforeTask.public_id === fixture.phase_two.task_ids.stale_generated_water
      && afterTask.public_id === fixture.phase_two.task_ids.stale_generated_water,
    "Phase 2 maintenance mutated an unexpected existing task",
  );
  assert(beforeTask.status === "pending" && afterTask.status === "expired",
    "Phase 2 maintenance stale generated task expiration was unexpected");
  assert(afterTask.updated_at_ms === beforeTask.updated_at_ms + 1,
    "Phase 2 maintenance stale generated task revision did not advance monotonically");
  const changedTaskFields = Object.keys(afterTask).filter(
    (field) => canonicalJson(beforeTask[field]) !== canonicalJson(afterTask[field]),
  ).sort();
  assert(canonicalJson(changedTaskFields) === canonicalJson([
    "metadata",
    "status",
    "updated_at_ms",
  ]),
    "Phase 2 maintenance changed unexpected stale generated task fields");
  assert(afterTask.metadata?.lifecycle?.status === "expired"
    && afterTask.metadata?.lifecycle?.expired_at_ms === fixture.clock.attention_now_ms,
  "Phase 2 maintenance stale generated task lifecycle was unexpected");

  assert(createdByTable.notifications.mutated_existing.length === expectedMutations.notifications,
    "Phase 2 maintenance unexpectedly mutated an existing notification row");
  const weatherMutations = createdByTable.weather_alerts.mutated_existing;
  assert(weatherMutations.length === expectedMutations.weather_alerts,
    "Phase 2 maintenance mutated an unexpected number of existing weather alerts");
  assert(weatherMutations.length === 0,
    "Phase 2 maintenance overwrote an existing weather forecast");
  return true;
}

function exactMaintenanceNotification(actual, expected) {
  const fields = [
    "body",
    "created_at_ms",
    "dismissed",
    "emailed_at_ms",
    "expires_at_ms",
    "garden_id",
    "metadata",
    "notification_subtype",
    "notification_type",
    "public_id",
    "read_at_ms",
    "row_id",
    "severity",
    "target_id",
    "target_type",
    "title",
    "username",
    "cleared_at_ms",
    "clear_reason",
  ];
  for (const field of fields) {
    const context = new Set(["cleared_at_ms", "clear_reason"]).has(field)
      ? ` actual=${canonicalJson(actual[field])} expected=${canonicalJson(expected[field])}`
        + ` user=${canonicalJson(expected.username)} type=${canonicalJson(expected.notification_type)}`
        + ` target=${canonicalJson(expected.target_id)}`
        + ` created_at_ms=${canonicalJson(expected.created_at_ms)}`
        + ` expires_at_ms=${canonicalJson(expected.expires_at_ms)}`
      : "";
    assert(canonicalJson(actual[field]) === canonicalJson(expected[field]),
      `Phase 2 unexpectedly mutated maintenance notification ${field}: ${expected.public_id}${context}`);
  }
}

function expectedPhaseTwoMaintenanceNotification(
  notification,
  fixture,
  deliveredIds,
  viewerDismissedWeatherTargets,
  taskClearReasons = new Map(),
) {
  const expected = { ...notification };
  if (deliveredIds.has(notification.public_id)) {
    expected.emailed_at_ms = fixture.clock.attention_now_ms;
  }
  if (
    notification.username === fixture.roles.viewer
    && notification.garden_id === fixture.gardens.alpha.id
    && notification.notification_type === "weather_alert"
    && viewerDismissedWeatherTargets.has(notification.target_id)
  ) {
    expected.cleared_at_ms = fixture.clock.attention_now_ms;
    expected.clear_reason = "weather_dismissed";
    return expected;
  }
  if (!["task_due", "task_overdue", "task_upcoming"].includes(notification.notification_type)) {
    return expected;
  }
  if (notification.cleared_at_ms !== null) return expected;
  const clearReason = taskClearReasons.get(notification.target_id);
  if (!clearReason) return expected;
  expected.cleared_at_ms = fixture.clock.attention_now_ms;
  expected.clear_reason = clearReason;
  return expected;
}

function assertPhaseTwoDatabaseState(
  state,
  fixture,
  maintenance,
  preferenceDelivery,
  oracle = phaseTwoOracle(),
  profiles = [],
) {
  assert(state && typeof state === "object", "Phase 2 database state is missing");
  const phase = fixture?.phase_two;
  assert(phase && typeof phase === "object", "Phase 2 fixture state is missing");
  const exact = (actual, expected, message) => {
    if (canonicalJson(actual) === canonicalJson(expected)) return;
    const actualRecord = actual && typeof actual === "object" && !Array.isArray(actual) ? actual : {};
    const expectedRecord = expected && typeof expected === "object" && !Array.isArray(expected)
      ? expected
      : {};
    const differingFields = [...new Set([
      ...Object.keys(actualRecord),
      ...Object.keys(expectedRecord),
    ])]
      .filter((field) => canonicalJson(actualRecord[field]) !== canonicalJson(expectedRecord[field]))
      .sort();
    assert(false, `${message}; differing fields: ${differingFields.join(", ") || "root"}`);
  };
  for (const field of [
    "calendar_events",
    "calendar_subscriptions",
    "item_states",
    "journal",
    "notifications",
    "offline_operations",
    "outcomes",
    "preferences",
    "tasks",
    "weather_alerts",
  ]) {
    assert(Array.isArray(state[field]), `Phase 2 ${field} projection is missing`);
  }

  const expectedTaskIds = Object.values(phase.task_ids).sort();
  assert(state.tasks.length === expectedTaskIds.length, "Phase 2 fixture task count changed");
  const taskById = new Map(state.tasks.map((task) => [task.public_id, task]));
  assert(taskById.size === state.tasks.length, "Phase 2 fixture task IDs were duplicated");
  exact([...taskById.keys()].sort(), expectedTaskIds, "Phase 2 fixture task IDs changed");
  const initialTaskById = new Map(
    phase.seeded_state.tasks.map((task) => [task.public_id, task]),
  );
  const task = (key) => {
    const value = taskById.get(phase.task_ids[key]);
    assert(value, `Phase 2 task is missing: ${key}`);
    return value;
  };
  for (const finalTask of state.tasks) {
    const initialTask = initialTaskById.get(finalTask.public_id);
    assert(initialTask, `Phase 2 task was not seeded: ${finalTask.public_id}`);
    for (const field of [
      "garden_id",
      "plot_ids",
      "public_id",
      "rule_source",
      "task_type",
    ]) {
      exact(
        finalTask[field],
        initialTask[field],
        `Phase 2 task ${field} changed unexpectedly: ${finalTask.public_id}`,
      );
    }
    assert(finalTask.created_at_ms === fixture.clock.attention_now_ms,
      `Phase 2 task creation timestamp was not frozen: ${finalTask.public_id}`);
    const revisionFields = [
      "completed_at_ms",
      "due_on",
      "metadata",
      "plant_ids",
      "plot_ids",
      "snoozed_until",
      "status",
      "window_end_on",
      "window_kind",
      "window_start_on",
    ];
    const taskChanged = revisionFields.some(
      (field) => canonicalJson(finalTask[field]) !== canonicalJson(initialTask[field]),
    );
    assert(
      taskChanged
        ? finalTask.updated_at_ms > initialTask.updated_at_ms
        : finalTask.updated_at_ms === initialTask.updated_at_ms,
      `Phase 2 task revision did not match its mutation state: ${finalTask.public_id}`,
    );
  }

  const completedByKey = {
    batch_a: fixture.roles.admin,
    batch_b: fixture.roles.admin,
    bloom_desktop: fixture.roles.admin,
    bloom_mobile: fixture.roles.admin,
    editor_offline: fixture.roles.editor,
    editor_prune: fixture.roles.editor,
    fertilize_mobile: fixture.roles.admin,
    plot_drawer: fixture.roles.admin,
  };
  for (const [key, username] of Object.entries(completedByKey)) {
    const completed = task(key);
    assert(completed.status === "completed", `Phase 2 task was not completed: ${key}`);
    assert(
      completed.completed_by_username === username,
      `Phase 2 task completion actor was unexpected: ${key}`,
    );
    assert(
      completed.completed_at_ms === fixture.clock.attention_now_ms,
      `Phase 2 task completion clock was not deterministic: ${key}`,
    );
    assert(completed.snoozed_until === null, `Completed Phase 2 task remained snoozed: ${key}`);
  }

  const grouped = task("fertilize_grouped");
  assert(grouped.status === "pending", "Partial grouped fertilizing did not remain pending");
  assert(grouped.completed_at_ms === null && grouped.completed_by_username === null,
    "Partial grouped fertilizing was marked complete");
  assert(grouped.due_on === phase.offline.reschedule_date,
    "Offline reschedule did not retain the requested grouped fertilize date");
  assert(grouped.snoozed_until === null,
    "Offline reschedule left the grouped fertilize task snoozed");
  assert(
    grouped.window_start_on === "2026-07-13"
      && grouped.window_end_on === "2026-07-27"
      && grouped.window_kind === "recommended",
    "Offline reschedule did not recompute the grouped fertilize recommendation window",
  );
  exact(grouped.plant_ids, [phase.plant_ids.fertilize_b],
    "Partial grouped fertilizing retained the wrong plants");
  assert(grouped.title === `Fertilize: ${phase.plant_names.fertilize_b}`,
    "Partial grouped fertilizing title did not describe the remaining plant");

  for (const finalTask of state.tasks) {
    if (finalTask.public_id === phase.task_ids.fertilize_grouped) continue;
    const initialTask = initialTaskById.get(finalTask.public_id);
    for (const field of ["window_start_on", "window_end_on", "window_kind"]) {
      exact(
        finalTask[field],
        initialTask[field],
        `Phase 2 task ${field} changed unexpectedly: ${finalTask.public_id}`,
      );
    }
  }

  const correction = task("snooze_correction");
  assert(correction.status === "snoozed",
    "Immediate snooze correction task did not remain snoozed after manual correction");
  assert(correction.due_on === phase.snooze_correction.due_date,
    "Immediate snooze correction changed the dedicated task due date");
  assert(correction.snoozed_until === phase.manual_date,
    "Immediate snooze correction did not retain the manually corrected date");
  assert(correction.completed_at_ms === null && correction.completed_by_username === null,
    "Immediate snooze correction task was unexpectedly completed");
  exact(correction.metadata, { fixture: "complete_journeys_phase_2" },
    "Immediate snooze correction task metadata changed");

  const skippedPrune = task("prune_desktop");
  assert(skippedPrune.status === "skipped", "Offline skip did not supersede the manual prune snooze");
  assert(skippedPrune.snoozed_until === null,
    "Offline skipped prune task retained the manual snooze date");
  assert(skippedPrune.completed_at_ms === null && skippedPrune.completed_by_username === null,
    "Offline skipped prune task was marked complete");

  const staleGenerated = task("stale_generated_water");
  assert(staleGenerated.status === "expired", "Stale generated watering task did not expire");
  exact(staleGenerated.metadata, {
    fixture: "complete_journeys_phase_2",
    lifecycle: {
      action_on: "2026-06-20",
      expired_at_ms: fixture.clock.attention_now_ms,
      expired_on: phase.date,
      reason: "stale_generated_watering",
      source: "generated_task_lifecycle",
      status: "expired",
    },
  }, "Stale generated watering lifecycle evidence was unexpected");
  const staleManual = task("stale_manual_water");
  assert(staleManual.status === "snoozed", "Offline snooze did not update the manual overdue watering task");
  assert(staleManual.snoozed_until === phase.offline.snooze_date,
    "Offline manual watering snooze date was unexpected");
  assert(staleManual.completed_at_ms === null && staleManual.completed_by_username === null,
    "Offline snoozed manual watering task was marked complete");
  exact(staleManual.metadata, { fixture: "complete_journeys_phase_2" },
    "Manual overdue watering task metadata changed");

  const rainAlerts = state.weather_alerts.filter(
    (alert) => alert.garden_id === fixture.gardens.beta.id && alert.alert_type === "rain_surplus",
  );
  assert(rainAlerts.length === 1, "Phase 2 rain alert count was unexpected");
  const rainAlert = rainAlerts[0];
  const expectedRainValidUntil = "2026-07-14";
  const expectedRainReassessmentOn = "2026-07-16";
  const expectedRainRecurrenceDeadline = "2026-07-18";
  const rainOutdoor = task("rain_outdoor");
  assert(rainAlert.valid_until === expectedRainValidUntil,
    "Phase 2 rain alert validity window was unexpected");
  assert(rainOutdoor.status === "pending" && rainOutdoor.due_on === expectedRainReassessmentOn,
    "Outdoor watering task was not rescheduled after rain");
  assert(rainOutdoor.title === "Reassess after rain: Water Phase 2 Rain Outdoor Basil",
    "Outdoor watering task did not become a moisture reassessment");
  exact(rainOutdoor.metadata, {
    fixture: "complete_journeys_phase_2",
    rain_original_description: (
      "Deterministic Phase 2 task fixture for Water Phase 2 Rain Outdoor Basil."
    ),
    rain_original_title: "Water Phase 2 Rain Outdoor Basil",
    rain_reassessment_delay_days: 2,
    rain_reassessment_policy: "check_root_zone_moisture_before_watering",
    rain_recurrence_deadline: expectedRainRecurrenceDeadline,
    rescheduled_alert_valid_until: expectedRainValidUntil,
    rescheduled_from: phase.date,
    rescheduled_reason: "rain_alert",
    rescheduled_weather_alert_id: rainAlert.id,
  }, "Outdoor watering reschedule metadata was unexpected");
  for (const key of ["rain_indoor", "rain_unplaced"]) {
    const unaffected = task(key);
    assert(unaffected.status === "pending" && unaffected.due_on === phase.date,
      `Rain rescheduled an ineligible watering task: ${key}`);
    exact(unaffected.metadata, { fixture: "complete_journeys_phase_2" },
      `Rain changed metadata for an ineligible watering task: ${key}`);
  }
  const viewerTask = task("viewer_read_only");
  assert(viewerTask.status === "pending" && viewerTask.completed_at_ms === null,
    "Viewer changed a read-only Phase 2 task");
  exact(viewerTask, initialTaskById.get(phase.task_ids.viewer_read_only),
    "Viewer direct forbidden write changed the read-only Phase 2 task projection");

  const journalExpectations = {
    [phase.task_ids.bloom_desktop]: {
      actor_username: fixture.roles.admin,
      event_type: "bloomed",
      outcome: "done",
      plant_id: phase.plant_ids.bloom_desktop,
      plot_ids: [phase.plot_ids.alpha],
      task_type: "observe_bloom",
      title: "",
    },
    [phase.task_ids.bloom_mobile]: {
      actor_username: fixture.roles.admin,
      event_type: "observed",
      outcome: "not_seen_blooming_this_season",
      plant_id: phase.plant_ids.bloom_mobile,
      plot_ids: [],
      task_type: "observe_bloom",
      title: `Not seen blooming in ${phase.date.slice(0, 4)}`,
    },
    [phase.task_ids.editor_prune]: {
      actor_username: fixture.roles.editor,
      event_type: "pruned",
      outcome: "done",
      plant_id: phase.plant_ids.editor_prune,
      plot_ids: [phase.plot_ids.alpha],
      task_type: "prune",
      title: "",
    },
    [phase.task_ids.fertilize_grouped]: {
      actor_username: fixture.roles.admin,
      event_type: "fertilized",
      outcome: "done",
      plant_id: phase.plant_ids.fertilize_a,
      plot_ids: [phase.plot_ids.alpha],
      task_type: "fertilize",
      title: "",
    },
    [phase.task_ids.fertilize_mobile]: {
      actor_username: fixture.roles.admin,
      event_type: "fertilized",
      outcome: "done",
      plant_id: phase.plant_ids.fertilize_mobile,
      plot_ids: [phase.plot_ids.alpha],
      task_type: "fertilize",
      title: "",
    },
  };
  assert(
    state.journal.length === Object.keys(journalExpectations).length,
    "Phase 2 completion journal count was unexpected",
  );
  const journalByTask = new Map();
  for (const entry of state.journal) {
    const sourceTaskId = entry.metadata?.source_task_id;
    assert(typeof sourceTaskId === "string" && sourceTaskId,
      "Phase 2 journal entry has no source task");
    assert(!journalByTask.has(sourceTaskId),
      `Phase 2 task produced duplicate journal entries: ${sourceTaskId}`);
    journalByTask.set(sourceTaskId, entry);
  }
  const journalPublicIds = new Set();
  for (const [taskId, expected] of Object.entries(journalExpectations)) {
    const entry = journalByTask.get(taskId);
    assert(entry, `Phase 2 completion journal is missing: ${taskId}`);
    assert(/^jrn_[a-z0-9]+$/.test(entry.public_id),
      `Phase 2 completion journal ID is invalid: ${taskId}`);
    journalPublicIds.add(entry.public_id);
    exact({
      actor_username: entry.actor_username,
      event_type: entry.event_type,
      garden_id: entry.garden_id,
      occurred_on: entry.occurred_on,
      plant_ids: entry.plant_ids,
      plot_ids: entry.plot_ids,
      title: entry.title,
    }, {
      actor_username: expected.actor_username,
      event_type: expected.event_type,
      garden_id: fixture.gardens.alpha.id,
      occurred_on: phase.date,
      plant_ids: [expected.plant_id],
      plot_ids: expected.plot_ids,
      title: expected.title,
    }, `Phase 2 completion journal fields were unexpected: ${taskId}`);
    exact(entry.metadata, {
      observation_scope: "explicit",
      outcome: expected.outcome,
      selected_plant_ids: [expected.plant_id],
      selected_plot_ids: expected.plot_ids,
      source: "task_completion",
      source_task_id: taskId,
      source_task_type: expected.task_type,
    }, `Phase 2 completion journal metadata was unexpected: ${taskId}`);
    const captureTask = taskById.get(taskId);
    const captureKey = `${taskId}:${expected.event_type}:${expected.outcome}:${expected.plant_id}`;
    exact(captureTask.metadata?.completion_journal_entries, {
      [captureKey]: entry.public_id,
    }, `Phase 2 task journal capture was not idempotent: ${taskId}`);
    if (taskId === phase.task_ids.bloom_desktop) {
      assert(captureTask.metadata?.completion_journal_entry_id === entry.public_id,
        "Bloom completion did not retain its journal link");
    }
  }
  assert(journalPublicIds.size === state.journal.length,
    "Phase 2 completion journal public IDs were duplicated");

  const seededObservations = phase.seeded_state.plant_observations;
  const finalObservations = state.plant_observations;
  assert(seededObservations && finalObservations,
    "Phase 2 plant observation projection is missing");
  const expectedObservations = structuredClone(seededObservations);
  const desktopPlantId = phase.plant_ids.bloom_desktop;
  const desktopPlant = expectedObservations.plants.find((row) => row.plant_id === desktopPlantId);
  const desktopAssignment = expectedObservations.assignments.find(
    (row) => row.plant_id === desktopPlantId && row.plot_id === phase.plot_ids.alpha,
  );
  assert(desktopPlant && desktopAssignment,
    "Phase 2 desktop bloom observation fixture is incomplete");
  desktopPlant.seen_growing = true;
  desktopPlant.seen_growing_date = phase.date;
  desktopAssignment.seen_growing = true;
  desktopAssignment.seen_growing_date = phase.date;
  exact(finalObservations, expectedObservations,
    "Phase 2 bloom completion changed the wrong plant observation state");

  exact(state.calendar_events, phase.seeded_state.calendar_events,
    "Phase 2 calendar CRUD did not restore the seeded event graph exactly");
  assert(state.calendar_subscriptions.length === 1,
    "Phase 2 calendar subscription lifecycle count was unexpected");
  const subscription = state.calendar_subscriptions[0];
  exact({
    creator_username: subscription.creator_username,
    garden_id: subscription.garden_id,
    label: subscription.label,
    owner_username: subscription.owner_username,
    preset_key: subscription.preset_key,
    revoked: subscription.revoked,
    scope: subscription.scope,
    token_hash_length: subscription.token_hash_length,
  }, {
    creator_username: fixture.roles.admin,
    garden_id: fixture.gardens.alpha.id,
    label: "Phase 2 Admin Feed",
    owner_username: fixture.roles.admin,
    preset_key: "essential",
    revoked: true,
    scope: {
      visible_sources: [
        "garden_event",
        "protect",
        "prune",
        "fertilize",
        "sow",
        "plant_out",
        "observe_bloom",
        "harvest",
        "inspect_issue",
        "weather_alert",
      ],
    },
    token_hash_length: 64,
  }, "Phase 2 revoked calendar subscription fields were unexpected");
  assert(/^calsub_[a-z0-9]+$/.test(subscription.public_id),
    "Phase 2 calendar subscription ID is invalid");
  assert(/^\.\.\.[A-Za-z0-9_-]{6}$/.test(subscription.token_hint),
    "Phase 2 calendar subscription token hint is invalid");
  assert(!Object.hasOwn(subscription, "token_hash"),
    "Phase 2 database evidence exposed a calendar subscription token hash");

  const initialPreferenceByUser = new Map(
    phase.seeded_state.preferences.map((preference) => [preference.username, preference]),
  );
  const finalPreferenceByUser = new Map(
    state.preferences.map((preference) => [preference.username, preference]),
  );
  assert(finalPreferenceByUser.size === 3, "Phase 2 preference user count was unexpected");
  const normalizedPersonalAttentionRules = expectedPhaseTwoCanonicalAttentionRules({
    issueDigest: false,
    issueInbox: true,
    issueSeverity: "low",
  });
  const normalizedPersonalNotificationRules = expectedPhaseTwoNotificationRules({
    issueEmail: false,
    issueInApp: true,
    issueSeverity: "low",
  });
  const initialEditorPreference = initialPreferenceByUser.get(fixture.roles.editor);
  const finalEditorPreference = finalPreferenceByUser.get(fixture.roles.editor);
  assert(initialEditorPreference && finalEditorPreference, "Phase 2 editor preferences are missing");
  exact(finalEditorPreference, {
    ...initialEditorPreference,
    attention_rules: normalizedPersonalAttentionRules,
    notification_rules: normalizedPersonalNotificationRules,
    preset: "custom",
  }, "Phase 2 editor notification preferences were not normalized exactly");
  const viewerAttentionRules = Object.fromEntries(Object.entries(
    normalizedPersonalAttentionRules,
  ).map(([key, rule]) => [key, { ...rule, digest: false }]));
  const viewerNotificationRules = Object.fromEntries(Object.entries(
    normalizedPersonalNotificationRules,
  ).map(([key, rule]) => [
    key,
    key === "system" ? { ...rule } : { ...rule, email_enabled: false },
  ]));
  const initialViewerPreference = initialPreferenceByUser.get(fixture.roles.viewer);
  const finalViewerPreference = finalPreferenceByUser.get(fixture.roles.viewer);
  assert(initialViewerPreference && finalViewerPreference, "Phase 2 viewer preferences are missing");
  exact(finalViewerPreference, {
    ...initialViewerPreference,
    attention_metadata: { weather_aware_watering_suppression: true },
    attention_quiet_hours: {
      digest: { enabled: false, end: "07:45", start: "22:15" },
      timezone: "UTC",
    },
    attention_rules: viewerAttentionRules,
    legacy_quiet_hours: {},
    notification_rules: viewerNotificationRules,
    preset: "custom",
  }, "Phase 2 viewer personal preference normalization was unexpected");
  const initialAdminPreference = initialPreferenceByUser.get(fixture.roles.admin);
  const finalAdminPreference = finalPreferenceByUser.get(fixture.roles.admin);
  assert(initialAdminPreference && finalAdminPreference, "Phase 2 admin preferences are missing");
  exact(finalAdminPreference, {
    ...initialAdminPreference,
    attention_quiet_hours: {
      digest: { enabled: true, end: "07:15", start: "22:30" },
      timezone: "UTC",
    },
    attention_rules: expectedPhaseTwoCanonicalAttentionRules(),
    digest_frequency: "weekly",
    email_enabled: true,
    legacy_quiet_hours: { end: "07:15", start: "22:30", timezone: "UTC" },
    notification_rules: expectedPhaseTwoNotificationRules(),
    preset: "custom",
  }, "Phase 2 admin notification preferences were not normalized exactly");
  for (const key of ["issue_follow_up_due", "issue_follow_up_overdue"]) {
    exact(finalAdminPreference.attention_rules?.[key], {
      digest: true,
      inbox: false,
      min_severity: "normal",
      panel: true,
    }, `Phase 2 muted issue-created attention rule was not projected exactly: ${key}`);
  }
  exact(finalAdminPreference.notification_rules?.issue_created, {
    email_enabled: true,
    in_app_enabled: false,
    min_severity: "normal",
  }, "Phase 2 muted issue-created legacy projection was not exact");
  exact(finalAdminPreference.attention_quiet_hours, {
    digest: { enabled: true, end: "07:15", start: "22:30" },
    timezone: "UTC",
  }, "Phase 2 canonical quiet hours retained legacy top-level keys");

  const notificationIds = state.notifications.map((notification) => notification.public_id);
  assert(new Set(notificationIds).size === notificationIds.length,
    "Phase 2 notification public IDs were duplicated");
  const finalNotificationById = new Map(
    state.notifications.map((notification) => [notification.public_id, notification]),
  );
  assert(state.maintenance_rows && Array.isArray(state.maintenance_rows.notifications),
    "Phase 2 maintenance notification projection is missing");
  const taskIds = new Set(Object.values(phase.task_ids));
  const expectedNotificationIds = new Set(
    state.maintenance_rows.notifications
      .filter((notification) => (
        notification.public_id.startsWith("note_complete_p2")
        || taskIds.has(notification.target_id)
      ))
      .map((notification) => notification.public_id),
  );
  for (const notification of phase.seeded_state.notifications) {
    expectedNotificationIds.add(notification.public_id);
  }
  expectedNotificationIds.add(phase.preference_delivery.eligible.public_id);
  expectedNotificationIds.add(phase.preference_delivery.ineligible.public_id);
  const afterMaintenanceNotifications = maintenance?.maintenance_semantic_state?.rows_after?.notifications;
  assert(Array.isArray(afterMaintenanceNotifications),
    "Phase 2 after-maintenance notification boundary is missing");
  const afterMaintenanceNotificationIds = new Set(
    afterMaintenanceNotifications.map((notification) => notification.public_id),
  );
  const groupedTaskNotificationRows = [];
  const groupedTaskNotificationUsers = new Set();
  for (const notification of state.notifications) {
    if (
      !afterMaintenanceNotificationIds.has(notification.public_id)
      && notification.target_id === phase.task_ids.fertilize_grouped
    ) {
      groupedTaskNotificationRows.push({
        clear_reason: notification.clear_reason,
        cleared: notification.cleared,
        notification_type: notification.notification_type,
        username: notification.username,
      });
      groupedTaskNotificationUsers.add(notification.username);
    }
    if (
      !afterMaintenanceNotificationIds.has(notification.public_id)
      && notification.target_id === phase.task_ids.fertilize_grouped
      && notification.notification_type === "task_due"
      && notification.clear_reason === "rescheduled"
    ) {
      expectedNotificationIds.add(notification.public_id);
    }
  }
  const actualGroupedTaskNotificationUsers = [...groupedTaskNotificationUsers].sort();
  const expectedGroupedTaskNotificationUsers = [
    fixture.roles.admin,
    fixture.roles.editor,
    fixture.roles.viewer,
  ].sort();
  exact(
    actualGroupedTaskNotificationUsers,
    expectedGroupedTaskNotificationUsers,
    `Phase 2 grouped-task notification users were unexpected: actual=${canonicalJson(
      actualGroupedTaskNotificationUsers,
    )}; expected=${canonicalJson(expectedGroupedTaskNotificationUsers)}; rows=${canonicalJson(
      groupedTaskNotificationRows,
    )}`,
  );
  exact(
    groupedTaskNotificationRows.sort((left, right) => left.username.localeCompare(right.username)),
    [
      {
        clear_reason: "rescheduled",
        cleared: true,
        notification_type: "task_due",
        username: fixture.roles.admin,
      },
      {
        clear_reason: "rescheduled",
        cleared: true,
        notification_type: "task_due",
        username: fixture.roles.editor,
      },
      {
        clear_reason: "rescheduled",
        cleared: true,
        notification_type: "task_due",
        username: fixture.roles.viewer,
      },
    ].sort((left, right) => left.username.localeCompare(right.username)),
    "Phase 2 grouped-task notification clear reasons were unexpected",
  );
  exact(notificationIds.slice().sort(), [...expectedNotificationIds].sort(),
    "Phase 2 task and seeded notification projection identities were unexpected");
  for (const initialNotification of phase.seeded_state.notifications) {
    const expectedNotification = initialNotification.public_id === phase.notification_public_id
      ? { ...initialNotification, emailed: true }
      : initialNotification;
    exact(finalNotificationById.get(initialNotification.public_id), expectedNotification,
      `Phase 2 durable notification changed: ${initialNotification.public_id}`);
  }
  const preferenceDeliveryFixture = phase.preference_delivery;
  assert(preferenceDeliveryFixture && typeof preferenceDeliveryFixture === "object",
    "Phase 2 preference delivery fixture is missing");
  assert(preferenceDelivery && typeof preferenceDelivery === "object",
    "Phase 2 preference delivery evidence is missing");
  assert(preferenceDelivery.triggered_at_ms === preferenceDeliveryFixture.occurred_at_ms,
    "Phase 2 preference delivery did not use the frozen timestamp");
  assert(preferenceDelivery.garden_id === fixture.gardens.alpha.id,
    "Phase 2 preference delivery ran for the wrong garden");
  assert(Number.isSafeInteger(preferenceDelivery.delivery_badge_count)
    && preferenceDelivery.delivery_badge_count > 0,
  "Phase 2 preference delivery did not retain an eligible unread badge");
  const expectedPreferenceDeliveryIssues = [
    {
      created_at_ms: preferenceDeliveryFixture.occurred_at_ms,
      creator_username: fixture.roles.admin,
      description: preferenceDeliveryFixture.eligible.body,
      follow_up_on: phase.date,
      garden_id: fixture.gardens.alpha.id,
      issue_type: "other",
      metadata: { fixture: "complete_journeys_phase_2", preference_delivery: true },
      public_id: preferenceDeliveryFixture.eligible.issue_public_id,
      severity: preferenceDeliveryFixture.eligible.severity,
      status: "open",
      title: preferenceDeliveryFixture.eligible.title,
      updated_at_ms: preferenceDeliveryFixture.occurred_at_ms,
    },
    {
      created_at_ms: preferenceDeliveryFixture.occurred_at_ms,
      creator_username: fixture.roles.admin,
      description: preferenceDeliveryFixture.ineligible.body,
      follow_up_on: phase.date,
      garden_id: fixture.gardens.alpha.id,
      issue_type: "other",
      metadata: { fixture: "complete_journeys_phase_2", preference_delivery: true },
      public_id: preferenceDeliveryFixture.ineligible.issue_public_id,
      severity: preferenceDeliveryFixture.ineligible.severity,
      status: "open",
      title: preferenceDeliveryFixture.ineligible.title,
      updated_at_ms: preferenceDeliveryFixture.occurred_at_ms,
    },
  ];
  exact(state.preference_delivery_issues, expectedPreferenceDeliveryIssues,
    "Phase 2 post-save preference delivery issue rows were not exact");
  exact(preferenceDelivery.preference_delivery_issues, expectedPreferenceDeliveryIssues,
    "Phase 2 delivery trigger did not retain exact issue evidence");
  const expectedPreferenceDeliveryRows = [
    {
      body: preferenceDeliveryFixture.eligible.body,
      clear_reason: null,
      cleared: false,
      created_at_ms: preferenceDeliveryFixture.occurred_at_ms,
      dismissed: false,
      emailed: true,
      expires_at_ms: preferenceDeliveryFixture.occurred_at_ms + 7 * 86_400_000,
      garden_id: fixture.gardens.alpha.id,
      metadata: { fixture: "complete_journeys_phase_2", preference_delivery: true },
      notification_subtype: "",
      notification_type: "issue_created",
      public_id: preferenceDeliveryFixture.eligible.public_id,
      read: false,
      severity: preferenceDeliveryFixture.eligible.severity,
      target_id: preferenceDeliveryFixture.eligible.issue_public_id,
      target_type: "issue",
      title: preferenceDeliveryFixture.eligible.title,
      username: fixture.roles.admin,
    },
    {
      body: preferenceDeliveryFixture.ineligible.body,
      clear_reason: null,
      cleared: false,
      created_at_ms: preferenceDeliveryFixture.occurred_at_ms,
      dismissed: false,
      emailed: false,
      expires_at_ms: preferenceDeliveryFixture.occurred_at_ms + 7 * 86_400_000,
      garden_id: fixture.gardens.alpha.id,
      metadata: { fixture: "complete_journeys_phase_2", preference_delivery: true },
      notification_subtype: "",
      notification_type: "issue_created",
      public_id: preferenceDeliveryFixture.ineligible.public_id,
      read: false,
      severity: preferenceDeliveryFixture.ineligible.severity,
      target_id: preferenceDeliveryFixture.ineligible.issue_public_id,
      target_type: "issue",
      title: preferenceDeliveryFixture.ineligible.title,
      username: fixture.roles.admin,
    },
  ];
  const actualPreferenceDeliveryRows = expectedPreferenceDeliveryRows.map((expected) => (
    finalNotificationById.get(expected.public_id)
  ));
  exact(actualPreferenceDeliveryRows, expectedPreferenceDeliveryRows,
    "Phase 2 post-save preference delivery rows were not exact");
  const persistedDeliveryRows = preferenceDelivery.preference_delivery_rows || [];
  assert(persistedDeliveryRows.length === 2,
    "Phase 2 preference delivery evidence did not retain both explicit rows");
  const persistedById = new Map(persistedDeliveryRows.map((row) => [row.public_id, row]));
  assert(
    persistedById.get(preferenceDeliveryFixture.eligible.public_id)?.emailed_at_ms
      === preferenceDeliveryFixture.occurred_at_ms
      && persistedById.get(preferenceDeliveryFixture.ineligible.public_id)?.emailed_at_ms === null,
    "Phase 2 preference delivery evidence did not distinguish eligible and ineligible rows",
  );
  const deliveredNotificationIds = (preferenceDelivery.delivery_notifications || []).map(
    (notification) => notification.public_id,
  );
  assert(deliveredNotificationIds.includes(phase.notification_public_id)
    && deliveredNotificationIds.includes(preferenceDeliveryFixture.eligible.public_id)
    && !deliveredNotificationIds.includes(preferenceDeliveryFixture.ineligible.public_id),
  "Phase 2 post-save delivery did not apply the saved issue-created eligibility rule");

  const weatherIds = state.weather_alerts.map((alert) => alert.id);
  assert(new Set(weatherIds).size === weatherIds.length,
    "Phase 2 weather alert IDs were duplicated");
  const finalWeatherById = new Map(state.weather_alerts.map((alert) => [alert.id, alert]));
  const weatherMutations = maintenance.maintenance_semantic_state.maintenance_created
    .weather_alerts.mutated_existing;
  const mutatedWeatherById = new Map(weatherMutations.map((mutation) => (
    [mutation.after.row_id, mutation.after]
  )));
  for (const initialAlert of phase.seeded_state.weather_alerts) {
    const mutated = mutatedWeatherById.get(initialAlert.id);
    let expectedAlert = initialAlert;
    if (mutated) {
      expectedAlert = {
        alert_type: mutated.alert_type,
        created_at_ms: mutated.created_at_ms,
        dismissed: mutated.dismissed,
        garden_id: mutated.garden_id,
        id: mutated.row_id,
        metadata: mutated.metadata,
        plant_ids: mutated.plant_ids,
        severity: mutated.severity,
        title: mutated.title,
        valid_from: mutated.valid_from,
        valid_until: mutated.valid_until,
      };
    }
    if (
      initialAlert.garden_id === fixture.gardens.beta.id
      && initialAlert.alert_type === "frost_warning"
    ) {
      exact(finalWeatherById.get(initialAlert.id), initialAlert,
        "Phase 2 truncated forecast incorrectly resolved the seeded Beta frost alert");
      continue;
    }
    exact(finalWeatherById.get(initialAlert.id), expectedAlert,
      `Phase 2 seeded weather alert changed: ${initialAlert.id}`);
  }
  const expectedWeatherIds = new Set(
    state.maintenance_rows.weather_alerts.map((alert) => alert.row_id),
  );
  for (const alert of phase.seeded_state.weather_alerts) expectedWeatherIds.add(alert.id);
  expectedWeatherIds.add(rainAlert.id);
  exact(weatherIds.slice().sort((left, right) => left - right), [...expectedWeatherIds].sort(
    (left, right) => left - right,
  ), "Phase 2 generated weather alert identities were unexpected");
  assert(rainAlert.created_at_ms === fixture.clock.attention_now_ms,
    "Phase 2 rain alert timestamp was not frozen");
  exact({
    dismissed: rainAlert.dismissed,
    plant_ids: rainAlert.plant_ids,
    severity: rainAlert.severity,
    valid_from: rainAlert.valid_from,
    valid_until: rainAlert.valid_until,
  }, {
    dismissed: false,
    plant_ids: [
      phase.plant_ids.rain_indoor,
      phase.plant_ids.rain_outdoor,
      phase.plant_ids.rain_unplaced,
    ].sort(),
    severity: "normal",
    valid_from: phase.date,
    valid_until: "2026-07-14",
  }, "Phase 2 rain alert fields were unexpected");
  assert(rainAlert.metadata?.rain_days === 3 && rainAlert.metadata?.total_mm === 16,
    "Phase 2 rain alert metadata was unexpected");

  const viewerDrySpellAlert = state.weather_alerts.find((alert) => (
    alert.garden_id === fixture.gardens.alpha.id
    && alert.alert_type === "dry_spell"
    && alert.created_at_ms === fixture.clock.attention_now_ms
    && alert.valid_from === phase.date
  ));
  assert(viewerDrySpellAlert,
    "Phase 2 viewer dry-spell alert identity was missing");
  const viewerHeatWaveAlert = state.weather_alerts.find((alert) => (
    alert.garden_id === fixture.gardens.alpha.id
    && alert.alert_type === "heat_wave"
    && alert.created_at_ms === fixture.clock.attention_now_ms
    && alert.valid_from === oracle.phase_two.maintenance.logical_rows.weather_alerts.heat_wave.valid_from
  ));
  assert(viewerHeatWaveAlert,
    "Phase 2 viewer heat-wave alert identity was missing");
  assert(state.item_states.length === 3,
    "Phase 2 user-scoped weather dismissal count was unexpected");
  exact(state.item_states.slice().sort((left, right) => (
    `${left.username}:${left.item_id}`.localeCompare(`${right.username}:${right.item_id}`)
  )), [
    {
      garden_id: fixture.gardens.beta.id,
      item_id: `attn:weather:alert:${rainAlert.id}`,
      metadata: {},
      reason: "",
      snoozed_until_ms: null,
      user_state: "dismissed",
      username: fixture.roles.admin,
    },
    {
      garden_id: fixture.gardens.alpha.id,
      item_id: `attn:weather:alert:${viewerDrySpellAlert.id}`,
      metadata: {},
      reason: "",
      snoozed_until_ms: null,
      user_state: "dismissed",
      username: fixture.roles.viewer,
    },
    {
      garden_id: fixture.gardens.alpha.id,
      item_id: `attn:weather:alert:${viewerHeatWaveAlert.id}`,
      metadata: {},
      reason: "",
      snoozed_until_ms: null,
      user_state: "dismissed",
      username: fixture.roles.viewer,
    },
  ].sort((left, right) => (
    `${left.username}:${left.item_id}`.localeCompare(`${right.username}:${right.item_id}`)
  )), "Phase 2 weather dismissals were not scoped to their users and gardens");

  assert(state.outcomes.length === 1, "Phase 2 rain outcome count was unexpected");
  const outcome = state.outcomes[0];
  assert(/^attnout_[a-z0-9]+$/.test(outcome.public_id),
    "Phase 2 rain outcome ID is invalid");
  assert(outcome.expires_at_ms - outcome.occurred_at_ms === 30 * 86_400_000,
    "Phase 2 rain outcome retention was unexpected");
  exact({
    garden_id: outcome.garden_id,
    outcome_type: outcome.outcome_type,
    plant_ids: outcome.plant_ids,
    plot_ids: outcome.plot_ids,
    provider: outcome.provider,
    recovery_action: outcome.recovery_action,
    source_id: outcome.source_id,
    source_public_id: outcome.source_public_id,
    source_type: outcome.source_type,
    target_id: outcome.target_id,
    target_type: outcome.target_type,
  }, {
    garden_id: fixture.gardens.beta.id,
    outcome_type: "watering_rescheduled_by_rain",
    plant_ids: [phase.plant_ids.rain_outdoor],
    plot_ids: [phase.plot_ids.beta],
    provider: "weather",
    recovery_action: {
      due_on: phase.date,
      kind: "restore_generated_watering_task",
      label: "Restore watering",
      plant_ids: [phase.plant_ids.rain_outdoor],
      plot_ids: [phase.plot_ids.beta],
      source_public_id: task("rain_outdoor").rule_source,
      target_id: phase.plant_ids.rain_outdoor,
      target_type: "plant",
    },
    source_id: String(rainAlert.id),
    source_public_id: task("rain_outdoor").rule_source,
    source_type: "task_generator",
    target_id: phase.plant_ids.rain_outdoor,
    target_type: "plant",
  }, "Phase 2 rain outcome linkage was unexpected");
  assert(
    outcome.metadata?.weather_alert_id === String(rainAlert.id)
      && outcome.metadata?.task_public_id === phase.task_ids.rain_outdoor
      && outcome.metadata?.due_on === phase.date
      && outcome.metadata?.new_due_on === rainOutdoor.due_on
      && outcome.metadata?.rain_mm === 16,
    "Phase 2 rain outcome metadata was unexpected",
  );

  const offlineTaskKeys = [
    "editor_offline",
    "prune_desktop",
    "stale_manual_water",
    "fertilize_grouped",
  ];
  assert(state.offline_operations.length === offlineTaskKeys.length,
    "Phase 2 offline task replay operation count was unexpected");
  const offlineOperationByTarget = new Map(
    state.offline_operations.map((operation) => [operation.target_id, operation]),
  );
  assert(offlineOperationByTarget.size === offlineTaskKeys.length,
    "Phase 2 offline task replay targets were duplicated");
  exact([...offlineOperationByTarget.keys()].sort(), offlineTaskKeys.map(
    (key) => phase.task_ids[key],
  ).sort(), "Phase 2 offline task replay targets were unexpected");
  for (const key of offlineTaskKeys) {
    const taskId = phase.task_ids[key];
    const operation = offlineOperationByTarget.get(taskId);
    assert(operation, `Phase 2 offline task replay operation is missing: ${key}`);
    assert(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(
      operation.operation_id,
    ), `Phase 2 offline task operation ID is not a UUIDv4: ${key}`);
    assert(/^[0-9a-f]{64}$/.test(operation.request_fingerprint),
      `Phase 2 offline task request fingerprint is invalid: ${key}`);
    exact({
      endpoint: operation.endpoint,
      garden_id: operation.garden_id,
      result_id: operation.result_id,
      target_id: operation.target_id,
      target_type: operation.target_type,
    }, {
      endpoint: "task_action",
      garden_id: fixture.gardens.alpha.id,
      result_id: taskId,
      target_id: taskId,
      target_type: "task",
    }, `Phase 2 offline task replay linkage was unexpected: ${key}`);
  }

  assert(maintenance && typeof maintenance === "object",
    "Phase 2 maintenance evidence is missing");
  const maintenanceSemanticEvidence = assertPhaseTwoMaintenanceSemanticState(
    maintenance,
    state,
    fixture,
    preferenceDelivery,
    oracle,
    profiles,
  );
  assert(maintenance.delivery_count === 0 && maintenance.deliveries?.length === 0,
    "Phase 2 pre-save maintenance unexpectedly delivered email");
  assert(maintenance.garden_id === fixture.gardens.alpha.id,
    "Phase 2 maintenance ran for the wrong garden");
  exact(maintenance.summary, oracle.phase_two.maintenance.summary,
  "Phase 2 maintenance summary was unexpected");
  assert(
    maintenance.deliveries.every((delivery) => (
      Number.isSafeInteger(delivery.body_length) && delivery.body_length > 0
      && Number.isSafeInteger(delivery.recipient_length) && delivery.recipient_length > 0
      && Number.isSafeInteger(delivery.subject_length) && delivery.subject_length > 0
    )),
    "Phase 2 digest delivery evidence was invalid",
  );
  assert(preferenceDelivery.delivery_count === preferenceDelivery.deliveries?.length
    && preferenceDelivery.delivery_count >= 1,
  "Phase 2 post-save preference delivery did not produce deterministic delivery evidence");
  assert(
    preferenceDelivery.deliveries.every((delivery) => (
      Number.isSafeInteger(delivery.body_length) && delivery.body_length > 0
      && Number.isSafeInteger(delivery.recipient_length) && delivery.recipient_length > 0
      && Number.isSafeInteger(delivery.subject_length) && delivery.subject_length > 0
    )),
  "Phase 2 post-save preference delivery evidence was invalid");

  return {
    calendar_lifecycle_exact: true,
    completion_history_exact: true,
    maintenance_exact: true,
    maintenance_semantic_state_exact: true,
    ...maintenanceSemanticEvidence,
    notification_preferences_exact: true,
    preference_delivery_exact: true,
    offline_replay_exact: true,
    rain_automation_exact: true,
    task_lifecycle_exact: true,
    user_scoped_weather_dismissal_exact: true,
  };
}

function assertExactPhaseOneMobileSnapshot(snapshots, expected) {
  assert(Array.isArray(snapshots), "Phase 1 mobile snapshot evidence is missing");
  assert(snapshots.length === 1, "Phase 1 did not retain exactly one mobile snapshot");
  const snapshot = snapshots[0];
  assert(snapshot?.garden_id === expected.garden_id, "Mobile snapshot was not owned by Alpha");
  assert(
    snapshot?.garden_owner_username === expected.garden_owner_username,
    "Mobile snapshot garden owner was unexpected",
  );
  assert(snapshot?.name === expected.name, "Mobile snapshot name was unexpected");
  assert(
    typeof snapshot?.public_id === "string" && snapshot.public_id.startsWith("snap_"),
    "Mobile snapshot has no public identifier",
  );
  const payload = snapshot?.payload;
  assert(payload && typeof payload === "object" && !Array.isArray(payload), "Mobile snapshot payload is missing");
  assert(
    canonicalJson(Object.keys(payload).sort()) === canonicalJson([
      "house",
      "map_objects",
      "plots",
      "schema_version",
    ]),
    "Mobile snapshot payload fields were unexpected",
  );
  const differingPaths = [];
  const compare = (actual, wanted, path = "payload") => {
    if (differingPaths.length >= 12) return;
    if (Array.isArray(actual) || Array.isArray(wanted)) {
      if (!Array.isArray(actual) || !Array.isArray(wanted)
        || actual.length !== wanted.length) {
        differingPaths.push(`${path}.length`);
      }
      if (Array.isArray(actual) && Array.isArray(wanted)) {
        for (let index = 0; index < Math.min(actual.length, wanted.length); index += 1) {
          compare(actual[index], wanted[index], `${path}[${index}]`);
        }
      }
    } else if (actual && wanted && typeof actual === "object" && typeof wanted === "object") {
      for (const key of new Set([...Object.keys(actual), ...Object.keys(wanted)])) {
        compare(actual[key], wanted[key], `${path}.${key}`);
      }
    } else if (actual !== wanted) {
      differingPaths.push(path);
    }
  };
  const exactlyEqual = canonicalJson(payload) === canonicalJson(expected.payload);
  if (!exactlyEqual) compare(payload, expected.payload);
  assert(exactlyEqual,
    `Mobile snapshot payload did not match the Alpha projection at its save boundary (${differingPaths.join(", ")})`);
}

function assertExactPhaseOneRestoreImportGraphs(initialGraphs, finalGraphs, fixture) {
  const expectedGardens = ["alpha", "beta"];
  assert(initialGraphs && typeof initialGraphs === "object", "Fixture restore/import graph is missing");
  assert(finalGraphs && typeof finalGraphs === "object", "Final restore/import graph is missing");
  assert(
    canonicalJson(Object.keys(initialGraphs).sort()) === canonicalJson(expectedGardens),
    "Fixture restore/import graph has unexpected gardens",
  );
  assert(
    canonicalJson(Object.keys(finalGraphs).sort()) === canonicalJson(expectedGardens),
    "Final restore/import graph has unexpected gardens",
  );
  const legacyUnitId = fixture?.phase_one?.map_unit?.public_id;
  const seededContainerId = fixture?.phase_one?.canonical_container?.plot_id;
  assert(typeof legacyUnitId === "string" && legacyUnitId, "Legacy unit fixture ID is missing");
  assert(typeof seededContainerId === "string" && seededContainerId,
    "Canonical container fixture ID is missing");
  const expectedInitial = structuredClone(initialGraphs);
  const expectedFinal = structuredClone(finalGraphs);
  let retiredLegacyUnits = 0;
  for (const object of expectedInitial.alpha.map_objects) {
    object.units = object.units.filter((unit) => {
      if (unit.public_id !== legacyUnitId) return true;
      retiredLegacyUnits += 1;
      return false;
    });
  }
  assert(retiredLegacyUnits === 1, "Fixture did not contain exactly one retired legacy map unit");
  const expectedHistory = new Map([
    ["Phase 1 Blue Planter", "planter"],
    ["Phase 1 Keyboard Pot", "pot"],
    ["Phase 1 Mobile Pot", "pot"],
  ]);
  const retainedHistory = expectedFinal.alpha.plots.filter((plot) => (
    plot.plot_kind === "container" && plot.plot_id !== seededContainerId
  ));
  assert(retainedHistory.length === expectedHistory.size,
    "Phase 1 did not retain exactly the expected canonical container history");
  const historyIds = new Set();
  const historyNames = new Set();
  for (const plot of retainedHistory) {
    assert(expectedHistory.get(plot.display_name) === plot.container_type
      && /^containe_[a-f0-9]{20}$/.test(plot.plot_id)
      && Number.isSafeInteger(plot.archived_at_ms) && plot.archived_at_ms > 0
      && plot.environment === "outdoor"
      && plot.garden_id === fixture.phase_one.canonical_container.garden_id
      && plot.owner_username === fixture.phase_one.canonical_container.owner_username
      && plot.parent_object_public_id === null,
    `Phase 1 retained invalid canonical container history: ${plot.display_name}`);
    historyIds.add(plot.plot_id);
    historyNames.add(plot.display_name);
  }
  assert(historyIds.size === expectedHistory.size,
    "Phase 1 canonical container history IDs were not unique");
  assert(historyNames.size === expectedHistory.size,
    "Phase 1 canonical container history names were not unique");
  assert(!expectedFinal.alpha.assignments.some((assignment) => historyIds.has(assignment.plot_id)),
    "Archived canonical container history retained a plant assignment");
  expectedFinal.alpha.plots = expectedFinal.alpha.plots.filter((plot) => !historyIds.has(plot.plot_id));
  for (const garden of expectedGardens) {
    assert(
      canonicalJson(expectedFinal[garden]) === canonicalJson(expectedInitial[garden]),
      `Restore/import changed the final ${garden} plot, layout, map-object, or assignment graph`,
    );
  }
}

function assertExactPhaseOneOnboardingGraphs(graphs, expectedByName) {
  assert(graphs && typeof graphs === "object", "Phase 1 onboarding graphs are missing");
  const expectedNames = Object.keys(expectedByName).sort();
  assert(
    canonicalJson(Object.keys(graphs).sort()) === canonicalJson(expectedNames),
    "Onboarding graph names were unexpected",
  );
  for (const [name, expected] of Object.entries(expectedByName)) {
    const graph = graphs[name];
    assert(graph && typeof graph === "object", `Onboarding graph is missing: ${name}`);
    const garden = graph.garden;
    assert(garden && typeof garden === "object", `Onboarding garden is missing: ${name}`);
    assert(Number.isSafeInteger(garden.id) && garden.id > 0, `Onboarding garden ID is invalid: ${name}`);
    for (const field of [
      "address",
      "grid_cols",
      "grid_rows",
      "latitude",
      "longitude",
      "onboarding_complete",
      "owner_username",
      "slug",
    ]) {
      assert(garden[field] === expected[field], `Onboarding graph ${field} mismatch: ${name}`);
    }
    assert(garden.name === name, `Onboarding graph name mismatch: ${name}`);
    assert(
      canonicalJson(graph.layout) === canonicalJson(expected.layout),
      `Onboarding layout graph mismatch: ${name}`,
    );
    const expectedPlot = [{
      archived_at_ms: null,
      color: null,
      container_type: null,
      container_position_x: null,
      container_position_y: null,
      display_name: null,
      environment: "indoor",
      garden_id: garden.id,
      grid_col: null,
      grid_row: null,
      notes: "",
      owner_username: expected.owner_username,
      parent_object_public_id: null,
      plot_id: `INDOOR-${garden.id}`,
      plot_kind: "indoor",
      plot_number: 0,
      sub_zone: "",
      zone_code: "I",
      zone_name: "Innendors",
    }];
    assert(
      canonicalJson(graph.plots) === canonicalJson(expectedPlot),
      `Onboarding generated plot and ownership graph mismatch: ${name}`,
    );
    for (const field of ["assignments", "map_objects", "plants"]) {
      assert(
        Array.isArray(graph[field]) && graph[field].length === 0,
        `Onboarding graph retained unexpected ${field}: ${name}`,
      );
    }
  }
}

function assertExactPhaseOneOnboardingDefaultContext(context, fixture) {
  assert(context && typeof context === "object", "Onboarding default context is missing");
  assert(Array.isArray(context.gardens), "Onboarding default gardens are missing");
  assert(Array.isArray(context.memberships), "Onboarding default memberships are missing");
  assert(context.gardens.length === 1, "Onboarding did not create exactly one default garden");
  const garden = context.gardens[0];
  assert(Number.isSafeInteger(garden?.id) && garden.id > 0, "Onboarding default garden ID is invalid");
  const expectedGarden = {
    address: "",
    grid_cols: 22,
    grid_rows: 30,
    latitude: null,
    layout_count: 0,
    longitude: null,
    map_object_count: 0,
    name: "Default Garden",
    onboarding_complete: false,
    owner_username: null,
    plot_count: 0,
    slug: "default",
  };
  for (const [field, value] of Object.entries(expectedGarden)) {
    assert(garden[field] === value, `Onboarding default garden ${field} was unexpected`);
  }
  const expectedMemberships = [
    { garden_id: garden.id, role: "editor", username: fixture.roles.onboarding },
    { garden_id: garden.id, role: "editor", username: fixture.roles.onboarding_mobile },
  ].sort((left, right) => left.username.localeCompare(right.username));
  assert(
    canonicalJson(context.memberships) === canonicalJson(expectedMemberships),
    "Onboarding default memberships were unexpected",
  );
}

function assertExactPhaseOneQuickActionRecords(records, fixture) {
  assert(records && typeof records === "object", "Phase 1 quick-action records are missing");
  for (const field of ["harvest_rollups", "harvests", "journals"]) {
    assert(Array.isArray(records[field]), `Phase 1 quick-action ${field} are missing`);
  }
  assert(records.harvests.length === 1, "Phase 1 did not retain exactly one quick-action harvest");
  assert(records.journals.length === 1, "Phase 1 did not retain exactly one quick-action journal");
  assert(records.harvest_rollups.length === 1, "Phase 1 did not retain exactly one harvest rollup");
  const harvest = records.harvests[0];
  const journal = records.journals[0];
  const alphaId = fixture.gardens.alpha.id;
  const date = fixture.clock.attention_date;
  assert(
    typeof harvest.public_id === "string" && harvest.public_id.startsWith("hrv_"),
    "Quick-action harvest public ID is invalid",
  );
  assert(
    typeof journal.public_id === "string" && journal.public_id.startsWith("jrn_"),
    "Quick-action journal public ID is invalid",
  );
  const expectedLinks = {
    plant_ids: [fixture.phase_one.indoor.plant_id],
    plot_ids: [fixture.gardens.alpha.plot_id],
  };
  assert(
    canonicalJson({
      actor_username: harvest.actor_username,
      garden_id: harvest.garden_id,
      notes: harvest.notes,
      occurred_on: harvest.occurred_on,
      plant_ids: harvest.plant_ids,
      plot_ids: harvest.plot_ids,
      quality: harvest.quality,
      quantity: harvest.quantity,
      unit: harvest.unit,
    }) === canonicalJson({
      actor_username: fixture.roles.admin,
      garden_id: alphaId,
      notes: "Phase 1 mobile quick action",
      occurred_on: date,
      ...expectedLinks,
      quality: "good",
      quantity: 1,
      unit: "kg",
    }),
    "Quick-action harvest fields or links were unexpected",
  );
  assert(
    canonicalJson(harvest.metadata) === canonicalJson({ journal_entry_id: journal.public_id }),
    "Quick-action harvest did not link to its journal",
  );
  assert(
    canonicalJson({
      actor_username: journal.actor_username,
      event_type: journal.event_type,
      garden_id: journal.garden_id,
      notes: journal.notes,
      occurred_on: journal.occurred_on,
      plant_ids: journal.plant_ids,
      plot_ids: journal.plot_ids,
      title: journal.title,
    }) === canonicalJson({
      actor_username: fixture.roles.admin,
      event_type: "harvested",
      garden_id: alphaId,
      notes: "Phase 1 mobile quick action",
      occurred_on: date,
      ...expectedLinks,
      title: `Harvested 1 kg from ${fixture.phase_one.indoor.plant_id}`,
    }),
    "Quick-action journal fields or links were unexpected",
  );
  assert(
    canonicalJson(journal.metadata) === canonicalJson({
      linked_harvest_entry_id: harvest.public_id,
      quantity: 1,
      source: "auto:harvest",
      unit: "kg",
    }),
    "Quick-action journal did not link to its harvest",
  );
  const expectedYear = Number(date.slice(0, 4));
  const rollup = records.harvest_rollups[0];
  assert(
    canonicalJson(rollup) === canonicalJson({
      key: `harvest_rollup:${alphaId}:${expectedYear}`,
      value: {
        by_unit: [{ entries: 1, total_qty: 1, unit: "kg" }],
        garden_id: alphaId,
        year: expectedYear,
      },
    }),
    "Quick-action harvest rollup key or value was unexpected",
  );
}

function assertPhaseOneStableDomainProjection(initialProjection, finalProjection) {
  assert(
    initialProjection && typeof initialProjection === "object",
    "Phase 1 initial stable-domain projection is missing",
  );
  assert(
    finalProjection && typeof finalProjection === "object",
    "Phase 1 final stable-domain projection is missing",
  );
  assert(
    canonicalJson(finalProjection) === canonicalJson(initialProjection),
    "Phase 1 changed a non-retained semantic row in a mutable domain table",
  );
}

function expectedPhaseOneRestoreGraphsAfterPhaseTwo(phaseOneGraphs, fixture) {
  const expected = structuredClone(phaseOneGraphs);
  const plantId = fixture?.phase_two?.plant_ids?.bloom_desktop;
  const observedOn = fixture?.phase_two?.date;
  if (!plantId || !observedOn) return expected;
  const alpha = expected?.alpha;
  assert(alpha && typeof alpha === "object", "Phase 1 Alpha restore graph is missing");
  for (const collection of ["plants", "assignments"]) {
    const matches = (alpha[collection] || []).filter((row) => row.plant_id === plantId);
    assert(matches.length === 1,
      `Phase 2 bloom observation has unexpected Phase 1 ${collection} linkage`);
    matches[0].seen_growing = true;
    matches[0].seen_growing_date = observedOn;
  }
  return expected;
}

function expectedPhaseOneStableDomainProjectionAfterPhaseTwo(
  phaseOneProjection,
  fixture,
  gardenId,
) {
  const expected = structuredClone(phaseOneProjection);
  if (!fixture || gardenId == null) return expected;
  const attentionDate = fixture?.phase_two?.date;
  const attentionNowMs = fixture?.clock?.attention_now_ms;
  assert(/^\d{4}-\d{2}-\d{2}$/.test(attentionDate || ""),
    "Phase 2 fixture date is missing for scheduler checkpoints");
  assert(Number.isSafeInteger(attentionNowMs),
    "Phase 2 fixture timestamp is missing for scheduler checkpoints");
  assert(Array.isArray(expected.app_settings),
    "Phase 1 stable-domain app settings projection is missing");
  const checkpointRows = [
    { key: `last_task_gen_month:${gardenId}`, value: attentionDate.slice(0, 7) },
    { key: `last_weather_check_ms:${gardenId}`, value: String(attentionNowMs) },
  ];
  const checkpointKeys = new Set(checkpointRows.map((row) => row.key));
  expected.app_settings = expected.app_settings
    .filter((row) => !checkpointKeys.has(row.key))
    .concat(checkpointRows)
    .sort((left, right) => canonicalJson(left).localeCompare(canonicalJson(right)));
  return expected;
}

function assertPhaseOneStatePreservedAfterPhaseTwo(phaseOneBoundary, finalState, fixture = null) {
  assert(
    phaseOneBoundary && typeof phaseOneBoundary === "object",
    "Phase 1 boundary state is missing before Phase 2",
  );
  assert(
    finalState && typeof finalState === "object",
    "Phase 1 final state is missing after Phase 2",
  );
  const scopedFields = [
    "alpha_address",
    "alpha_id",
    "alpha_map_object",
    "alpha_map_unit",
    "alpha_map_unit_count",
    "alpha_snapshot_payload",
    "beta_id",
    "browser_lifecycle",
    "cross_garden_links",
    "harvest_count",
    "indoor_assignment",
    "indoor_room_label",
    "journal_count",
    "lifecycle_audit",
    "mobile_harvests",
    "mobile_journals",
    "mobile_snapshot_count",
    "mobile_snapshots",
    "onboarding_default_context",
    "onboarding_gardens",
    "onboarding_target_gardens",
    "onboarding_target_graphs",
    "quick_action_records",
    "restore_import_graphs",
    "saved_view",
    "seeded_saved_views",
    "stable_domain_projection",
    "temp_map_object_count",
    "temp_plant_count",
    "temp_saved_view_count",
    "viewer",
  ];
  let compared = 0;
  for (const field of scopedFields) {
    if (!Object.hasOwn(phaseOneBoundary, field)) continue;
    assert(Object.hasOwn(finalState, field), `Phase 1 ${field} disappeared during Phase 2`);
    let expected = phaseOneBoundary[field];
    if (field === "restore_import_graphs") {
      expected = expectedPhaseOneRestoreGraphsAfterPhaseTwo(expected, fixture);
    } else if (field === "stable_domain_projection") {
      expected = expectedPhaseOneStableDomainProjectionAfterPhaseTwo(
        expected,
        fixture,
        phaseOneBoundary.alpha_id,
      );
    }
    assert(
      canonicalJson(finalState[field]) === canonicalJson(expected),
      `Phase 1 scoped ${field} changed during Phase 2`,
    );
    compared += 1;
  }
  assert(compared > 0, "Phase 1 boundary contained no scoped state to preserve through Phase 2");
}

function assertFixtureAttentionClock(fixture) {
  const clock = fixture?.clock;
  assert(clock && typeof clock === "object", "Fixture has no frozen attention clock");
  assert(
    process.env.GARDENOPS_ATTENTION_FROZEN_DATE === clock.attention_date,
    "Runner attention date does not match fixture provenance",
  );
  assert(
    process.env.GARDENOPS_ATTENTION_FROZEN_NOW_MS === String(clock.attention_now_ms),
    "Runner attention timestamp does not match fixture provenance",
  );
}

function isSafeManifestRequestPath(value) {
  const requestPath = String(value || "");
  return [
    /^\/api\/auth\/(?:login|me|status|passkeys\/(?:login\/options|prompt\/dismiss))$/,
    /^\/api\/attention\/(?:preferences|today)$/,
    /^\/api\/calendar\/(?:events|export\.ics|preferences|manual-events(?:\/[^/?]+)?|subscriptions(?:\/[^/?]+)?)$/,
    /^\/api\/dashboard\/badge-counts$/,
    /^\/api\/gardens(?:\/\d+\/(?:map-objects(?:\/[^/?]+)?|containers(?:\/[^/?]+)?))?$/,
    /^\/api\/journal(?:\/[^/?]+)?$/,
    /^\/api\/inventory(?:\/[^/?]+(?:\/transactions)?)?$/,
    /^\/api\/layout-state$/,
    /^\/api\/media(?:\/summaries)?$/,
    /^\/api\/notifications(?:\/(?:generate|preferences|read-all|[^/?]+(?:\/(?:dismiss|read))?))?$/,
    /^\/api\/plants(?:\/[^/?]+)?$/,
    /^\/api\/planner\/(?:goal|garden-profile|suggestions)$/,
    /^\/api\/plots(?:\/(?:alerts|elevations|[^/?]+(?:\/(?:plant-alerts|plants(?:\/[^/?]+(?:\/move\/[^/?]+)?)?|tasks))?))?$/,
    /^\/api\/security\/csp-report$/,
    /^\/api\/statistics\/reports$/,
    /^\/api\/external-plants$/,
    /^\/api\/exports\/(?:inventory|procurement)$/,
    /^\/api\/procurement(?:\/[^/?]+(?:\/transition)?)?$/,
    /^\/api\/snapshots$/,
    /^\/api\/saved-views(?:\/presets)?$/,
    /^\/api\/tasks(?:\/(?:batch-action|[^/?]+(?:\/action)?))?$/,
    /^\/api\/version$/,
    /^\/api\/weather\/(?:check|summary|alerts(?:\/\d+\/dismiss)?)$/,
    /^\/api\/workflows\/(?:available|start)$/,
  ].some((pattern) => pattern.test(requestPath));
}

function isSafeDiagnosticPath(value) {
  return isSafeManifestRequestPath(value)
    || String(value || "") === "/api/complete-journey-route-guard";
}

function sanitizeFileBinding(value) {
  return {
    format_version: (
      (typeof value?.format_version === "string" && /^[A-Za-z0-9_.-]{1,40}$/.test(value.format_version))
      || Number.isSafeInteger(value?.format_version)
    ) ? value.format_version : null,
    sha256: /^[a-f0-9]{64}$/.test(String(value?.sha256 || "")) ? value.sha256 : null,
    size_bytes: Number.isSafeInteger(value?.size_bytes) && value.size_bytes >= 0
      ? value.size_bytes
      : null,
    resolved_regular_file: value?.resolved_regular_file === true,
  };
}

function sanitizeClassifiedConsoleDiagnostic(value) {
  return {
    context: safeIdentifier(value?.context),
    diagnostic: sanitizeDiagnostic(value?.diagnostic),
    id: safeIdentifier(value?.id),
    method: new Set(["DELETE", "GET", "HEAD", "PATCH", "POST", "PUT"])
      .has(String(value?.method)) ? String(value.method) : "UNKNOWN",
    path: isSafeDiagnosticPath(value?.path)
      ? String(value.path)
      : sanitizeDiagnostic(value?.path),
    status: Number.isSafeInteger(value?.status) && value.status >= 0 && value.status <= 599
      ? value.status
      : null,
  };
}

function sanitizePhaseNineEvidence(value) {
  if (!value || typeof value !== "object") return null;
  const browserProfiles = Array.isArray(value.browser_profiles)
    ? value.browser_profiles
      .filter((profile) => profile && typeof profile === "object")
      .map((profile) => ({
        device_profile: PHASE_NINE_DEVICE_PROFILES.includes(profile.device_profile)
          ? profile.device_profile : null,
        measured_runs: safeNonnegativeInteger(profile.measured_runs),
        metrics: {
          app_ready_p75_ms: Number.isFinite(profile.metrics?.app_ready_p75_ms)
            && profile.metrics.app_ready_p75_ms >= 0
            ? profile.metrics.app_ready_p75_ms : null,
          api_app_server_duration_p75_ms:
            Number.isFinite(profile.metrics?.api_app_server_duration_p75_ms)
              && profile.metrics.api_app_server_duration_p75_ms >= 0
              ? profile.metrics.api_app_server_duration_p75_ms : null,
          api_decoded_response_bytes_p75:
            Number.isFinite(profile.metrics?.api_decoded_response_bytes_p75)
              && profile.metrics.api_decoded_response_bytes_p75 >= 0
              ? profile.metrics.api_decoded_response_bytes_p75 : null,
          api_encoded_response_bytes_p75:
            Number.isFinite(profile.metrics?.api_encoded_response_bytes_p75)
              && profile.metrics.api_encoded_response_bytes_p75 >= 0
              ? profile.metrics.api_encoded_response_bytes_p75 : null,
          max_tab_switch_post_frame_p75_ms:
            Number.isFinite(profile.metrics?.max_tab_switch_post_frame_p75_ms)
            && profile.metrics.max_tab_switch_post_frame_p75_ms >= 0
              ? profile.metrics.max_tab_switch_post_frame_p75_ms : null,
          repeated_navigation_heap_delta_p75_bytes:
            Number.isFinite(profile.metrics?.repeated_navigation_heap_delta_p75_bytes)
              ? profile.metrics.repeated_navigation_heap_delta_p75_bytes : null,
          repeated_navigation_nodes_delta_p75:
            Number.isFinite(profile.metrics?.repeated_navigation_nodes_delta_p75)
              ? profile.metrics.repeated_navigation_nodes_delta_p75 : null,
        },
        growth_probe: {
          heap_delta_bytes: Number.isFinite(profile.growth_probe?.heap_delta_bytes)
            ? profile.growth_probe.heap_delta_bytes : null,
          navigation_count: safeNonnegativeInteger(profile.growth_probe?.navigation_count),
          nodes_delta: Number.isFinite(profile.growth_probe?.nodes_delta)
            ? profile.growth_probe.nodes_delta : null,
        },
        warmup_runs: safeNonnegativeInteger(profile.warmup_runs),
      }))
    : [];
  const focusMatrixProfiles = Array.isArray(value.focus_matrix_profiles)
    ? value.focus_matrix_profiles
      .filter((profile) => profile && typeof profile === "object")
      .map((profile) => ({
        device_profile: PHASE_NINE_DEVICE_PROFILES.includes(profile.device_profile)
          ? profile.device_profile : null,
        focus_ids: Array.isArray(profile.focus_ids)
          ? profile.focus_ids.filter((focusId) => PHASE_NINE_FOCUS_MATRIX_IDS.includes(focusId))
          : [],
        focus_metrics_p75_ms: Object.fromEntries(PHASE_NINE_FOCUS_MATRIX_IDS.map((focusId) => {
          const valueForFocus = profile.focus_metrics_p75_ms?.[focusId];
          return [focusId, Number.isFinite(valueForFocus) && valueForFocus >= 0
            ? valueForFocus : null];
        })),
        measured_runs: safeNonnegativeInteger(profile.measured_runs),
        warmup_runs: safeNonnegativeInteger(profile.warmup_runs),
      }))
    : [];
  return {
    browser_profiles: browserProfiles,
    focus_matrix_profiles: focusMatrixProfiles,
    auth: {
      administrator_sessions_added: safeNonnegativeInteger(
        value.auth?.administrator_sessions_added,
      ),
      successful_logins_added: safeNonnegativeInteger(value.auth?.successful_logins_added),
    },
    fixture: {
      large: {
        garden_tasks: safeNonnegativeInteger(value.fixture?.large?.garden_tasks),
        indoor_assignments: safeNonnegativeInteger(value.fixture?.large?.indoor_assignments),
        inventory_items: safeNonnegativeInteger(value.fixture?.large?.inventory_items),
        inventory_transactions: safeNonnegativeInteger(
          value.fixture?.large?.inventory_transactions,
        ),
        plants: safeNonnegativeInteger(value.fixture?.large?.plants),
        plots: safeNonnegativeInteger(value.fixture?.large?.plots),
      },
      history_heavy: {
        garden_journal_entries: safeNonnegativeInteger(
          value.fixture?.history_heavy?.garden_journal_entries,
        ),
        garden_issues: safeNonnegativeInteger(value.fixture?.history_heavy?.garden_issues),
        garden_tasks: safeNonnegativeInteger(value.fixture?.history_heavy?.garden_tasks),
        notification_events: safeNonnegativeInteger(
          value.fixture?.history_heavy?.notification_events,
        ),
        weather_cache: safeNonnegativeInteger(value.fixture?.history_heavy?.weather_cache),
      },
      multi_garden: {
        gardens: safeNonnegativeInteger(value.fixture?.multi_garden?.gardens),
        plants: safeNonnegativeInteger(value.fixture?.multi_garden?.plants),
        plots: safeNonnegativeInteger(value.fixture?.multi_garden?.plots),
      },
      profile_names: Array.isArray(value.fixture?.profile_names)
        ? value.fixture.profile_names
          .filter((name) => ["history-heavy", "large", "multi-garden", "small"].includes(name))
        : [],
    },
    query_evidence: {
      endpoints: Array.isArray(value.query_evidence?.endpoints)
        ? value.query_evidence.endpoints
          .filter((endpoint) => endpoint && typeof endpoint === "object")
          .map((endpoint) => ({
            path: [
              "/api/plots",
              "/api/plants",
              "/api/tasks",
              "/api/gardens/:id/map-objects",
            ].includes(endpoint.path) ? endpoint.path : null,
            query_count: safeNonnegativeInteger(endpoint.query_count),
            request_count: safeNonnegativeInteger(endpoint.request_count),
          }))
        : [],
      request_count: safeNonnegativeInteger(value.query_evidence?.request_count),
      scale_comparison: Array.isArray(value.query_evidence?.scale_comparison)
        ? value.query_evidence.scale_comparison
          .filter((comparison) => comparison && typeof comparison === "object")
          .map((comparison) => ({
            endpoint: [
              "/api/plots",
              "/api/plants",
              "/api/tasks",
              "/api/gardens/:id/map-objects",
            ].includes(comparison.endpoint) ? comparison.endpoint : null,
            large_query_count: safeNonnegativeInteger(comparison.large_query_count),
            small_query_count: safeNonnegativeInteger(comparison.small_query_count),
          }))
          .sort((left, right) => String(left.endpoint).localeCompare(String(right.endpoint)))
        : [],
      total_query_count: safeNonnegativeInteger(value.query_evidence?.total_query_count),
    },
    query_plans: {
      mode: value.query_plans?.mode === "read-only-explain-analyze"
        ? value.query_plans.mode : null,
      plans: Array.isArray(value.query_plans?.plans)
        ? value.query_plans.plans
          .filter((plan) => plan && typeof plan === "object")
          .map((plan) => ({
            actual_rows: safeNonnegativeInteger(plan.actual_rows),
            execution_ms: Number.isFinite(plan.execution_ms) && plan.execution_ms >= 0
              ? plan.execution_ms : null,
            name: [
              "map_objects",
              "plant_assignments",
              "plants",
              "plots",
              "tasks_count",
              "tasks_page",
            ].includes(plan.name) ? plan.name : null,
            node_types: Array.isArray(plan.node_types)
              ? plan.node_types.filter((node) => typeof node === "string"
                && /^[A-Za-z -]{1,80}$/.test(node)).sort()
              : [],
            plan_rows: safeNonnegativeInteger(plan.plan_rows),
            planning_ms: Number.isFinite(plan.planning_ms) && plan.planning_ms >= 0
              ? plan.planning_ms : null,
            root_node_type: typeof plan.root_node_type === "string"
              && /^[A-Za-z -]{1,80}$/.test(plan.root_node_type)
              ? plan.root_node_type : null,
          }))
          .sort((left, right) => String(left.name).localeCompare(String(right.name)))
        : [],
    },
    real_backend: value.real_backend === true,
  };
}

function sanitizeManifestEvidence(manifest) {
  const dirty = Boolean(manifest.git?.dirty);
  const output = {
    backend_log: {
      backend_critical_lines: safeNonnegativeInteger(manifest.backend_log?.backend_critical_lines),
      backend_error_lines: safeNonnegativeInteger(manifest.backend_log?.backend_error_lines),
      backend_fatal_lines: safeNonnegativeInteger(manifest.backend_log?.backend_fatal_lines),
      expected_structured_error_entries: safeNonnegativeInteger(
        manifest.backend_log?.expected_structured_error_entries,
      ),
      missing_expected_error_entries: safeNonnegativeInteger(
        manifest.backend_log?.missing_expected_error_entries,
      ),
      structured_critical_entries: safeNonnegativeInteger(
        manifest.backend_log?.structured_critical_entries,
      ),
      structured_error_entries: safeNonnegativeInteger(manifest.backend_log?.structured_error_entries),
      structured_fatal_entries: safeNonnegativeInteger(manifest.backend_log?.structured_fatal_entries),
      unexpected_error_count: safeNonnegativeInteger(manifest.backend_log?.unexpected_error_count),
    },
    browser: safeIdentifier(manifest.browser),
    database: manifest.database && typeof manifest.database === "object"
      ? sanitizeDatabaseManifestEvidence(manifest.database)
      : null,
    evidence_binding: manifest.evidence_binding && typeof manifest.evidence_binding === "object"
      ? {
        fixture: sanitizeFileBinding(manifest.evidence_binding.fixture),
        lockfiles: {
          frontend_package_lock: sanitizeFileBinding(
            manifest.evidence_binding.lockfiles?.frontend_package_lock,
          ),
          uv_lock: sanitizeFileBinding(manifest.evidence_binding.lockfiles?.uv_lock),
        },
        oracle: {
          ...sanitizeFileBinding(manifest.evidence_binding.oracle),
          schema_version: Number.isSafeInteger(manifest.evidence_binding.oracle?.schema_version)
            ? manifest.evidence_binding.oracle.schema_version : null,
        },
        runtime: {
          architecture: safeIdentifier(manifest.evidence_binding.runtime?.architecture),
          chromium_executable: sanitizeFileBinding(
            manifest.evidence_binding.runtime?.chromium_executable,
          ),
          chromium_launcher: sanitizeFileBinding(
            manifest.evidence_binding.runtime?.chromium_launcher,
          ),
          chromium_version: safeIdentifier(manifest.evidence_binding.runtime?.chromium_version),
          frontend_package_version: safeIdentifier(
            manifest.evidence_binding.runtime?.frontend_package_version,
          ),
          node_version: safeIdentifier(manifest.evidence_binding.runtime?.node_version),
          node_executable: sanitizeFileBinding(manifest.evidence_binding.runtime?.node_executable),
          node_dependencies: {
            package_count: safeNonnegativeInteger(
              manifest.evidence_binding.runtime?.node_dependencies?.package_count,
            ),
            tree_sha256: /^[a-f0-9]{64}$/.test(String(
              manifest.evidence_binding.runtime?.node_dependencies?.tree_sha256 || "",
            )) ? manifest.evidence_binding.runtime.node_dependencies.tree_sha256 : null,
          },
          platform: safeIdentifier(manifest.evidence_binding.runtime?.platform),
          playwright_core_version: safeIdentifier(
            manifest.evidence_binding.runtime?.playwright_core_version,
          ),
          python_dependencies: {
            package_count: safeNonnegativeInteger(
              manifest.evidence_binding.runtime?.python_dependencies?.package_count,
            ),
            packages_sha256: /^[a-f0-9]{64}$/.test(String(
              manifest.evidence_binding.runtime?.python_dependencies?.packages_sha256 || "",
            )) ? manifest.evidence_binding.runtime.python_dependencies.packages_sha256 : null,
          },
          python_executable: sanitizeFileBinding(
            manifest.evidence_binding.runtime?.python_executable,
          ),
          dependency_lock_verified:
            manifest.evidence_binding.runtime?.dependency_lock_verified === true,
        },
      }
      : null,
    ended_at: safeUtcTimestamp(manifest.ended_at),
    failure: manifest.failure ? sanitizeDiagnostic(manifest.failure) : null,
    failure_stage: manifest.failure_stage ? safeIdentifier(manifest.failure_stage) : null,
    filesystem: manifest.filesystem && typeof manifest.filesystem === "object"
      ? structuredClone(manifest.filesystem)
      : null,
    git: {
      clean: !dirty,
      dirty,
      final_head: safeIdentifier(manifest.git?.sha),
      sha: safeIdentifier(manifest.git?.sha),
      worktree_fingerprint: safeIdentifier(manifest.git?.worktree_fingerprint),
    },
    journey_ids: (manifest.journey_ids || []).map(safeIdentifier),
    phase: Number(manifest.phase || 0),
    phase_nine: sanitizePhaseNineEvidence(manifest.phase_nine),
    profiles: [],
    run_id: safeIdentifier(manifest.run_id),
    review_gate: {
      expected_head: /^[0-9a-f]{40}$/.test(String(manifest.review_gate?.expected_head || ""))
        ? manifest.review_gate.expected_head : null,
      final_head: /^[0-9a-f]{40}$/.test(String(manifest.review_gate?.final_head || ""))
        ? manifest.review_gate.final_head : null,
      verified: manifest.review_gate?.verified === true,
    },
    started_at: safeUtcTimestamp(manifest.started_at),
    status: safeIdentifier(manifest.status),
    suite: safeIdentifier(manifest.suite),
    trace_artifacts: (manifest.trace_artifacts || []).map(sanitizeTraceEvidence),
    through_phase: Number(manifest.through_phase || 0),
  };
  output.profiles = (manifest.profiles || []).map((rawProfile) => {
    const profile = {
      assertions: {
        failed: (rawProfile.assertions?.failed || []).map(safeIdentifier),
        passed: (rawProfile.assertions?.passed || []).map(safeIdentifier),
        skipped: (rawProfile.assertions?.skipped || []).map(safeIdentifier),
      },
      browser_profile: {
        has_touch: Boolean(rawProfile.browser_profile?.has_touch),
        is_mobile: Boolean(rawProfile.browser_profile?.is_mobile),
        max_touch_points: Number(rawProfile.browser_profile?.max_touch_points || 0),
        name: safeIdentifier(rawProfile.browser_profile?.name),
        user_agent_contract: new Set(["desktop-chromium", "pixel-7"])
          .has(rawProfile.browser_profile?.user_agent_contract)
          ? rawProfile.browser_profile.user_agent_contract
          : null,
        viewport: {
          height: Number(rawProfile.browser_profile?.viewport?.height || 0),
          width: Number(rawProfile.browser_profile?.viewport?.width || 0),
        },
      },
      checks: Object.fromEntries(Object.entries(rawProfile.checks || {})
        .filter(([key]) => /^[a-z0-9_]{1,80}$/.test(key))
        .flatMap(([key, value]) => {
          const sanitized = sanitizeCheckValue(value);
          return sanitized === undefined ? [] : [[key, sanitized]];
        })),
      diagnostics: {
        blockedRequests: (rawProfile.diagnostics?.blockedRequests || []).map(sanitizeDiagnostic),
        classifiedConsoleDiagnostics: (
          rawProfile.diagnostics?.classifiedConsoleDiagnostics || []
        ).map(sanitizeClassifiedConsoleDiagnostic),
        consoleErrors: (rawProfile.diagnostics?.consoleErrors || []).map(sanitizeDiagnostic),
        expectedAuth401Responses: Number(rawProfile.diagnostics?.expectedAuth401Responses || 0),
        httpErrors: (rawProfile.diagnostics?.httpErrors || []).map(sanitizeDiagnostic),
        ignoredAuth401ConsoleErrors: Number(rawProfile.diagnostics?.ignoredAuth401ConsoleErrors || 0),
        pageErrors: (rawProfile.diagnostics?.pageErrors || []).map(sanitizeDiagnostic),
        requestFailures: (rawProfile.diagnostics?.requestFailures || []).map(sanitizeDiagnostic),
      },
      failure: rawProfile.failure ? sanitizeDiagnostic(rawProfile.failure) : null,
      profile: safeIdentifier(rawProfile.profile),
      requests: structuredClone(rawProfile.requests || []),
      role: safeIdentifier(rawProfile.role),
      structure: {
        duplicateIds: structuredClone(rawProfile.structure?.duplicateIds || []),
        overflow: Number(rawProfile.structure?.overflow || 0),
        unnamedControls: structuredClone(rawProfile.structure?.unnamedControls || []),
      },
      trace: sanitizeTraceEvidence(rawProfile.trace),
    };
    for (const [key, values] of Object.entries(profile.diagnostics || {})) {
      if (key !== "classifiedConsoleDiagnostics" && Array.isArray(values)) {
        profile.diagnostics[key] = values.map(sanitizeDiagnostic);
      }
    }
    if (profile.structure) {
      for (const key of ["duplicateIds", "unnamedControls"]) {
        if (Array.isArray(profile.structure[key])) {
          profile.structure[key] = profile.structure[key].map(safeIdentifier);
        }
      }
    }
    if (Array.isArray(profile.requests)) {
      profile.requests = profile.requests.map((request) => ({
        actorAuthType: new Set(["none", "session"]).has(String(request.actorAuthType))
          ? String(request.actorAuthType) : null,
        actorRole: safeIdentifier(request.actorRole),
        actorUsername: safeIdentifier(request.actorUsername),
        gardenId: request.gardenId === null || /^\d+$/.test(String(request.gardenId))
          ? request.gardenId
          : sanitizeDiagnostic(request.gardenId),
        method: new Set(["DELETE", "GET", "HEAD", "PATCH", "POST", "PUT"])
          .has(String(request.method)) ? String(request.method) : "UNKNOWN",
        operationId: /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i
          .test(String(request.operationId || ""))
          ? String(request.operationId) : null,
        path: isSafeManifestRequestPath(request.path)
          ? String(request.path)
          : sanitizeDiagnostic(request.path),
        requestId: isSafeRequestId(request.requestId) ? String(request.requestId) : null,
        statusCode: Number.isSafeInteger(request.statusCode) && request.statusCode >= 100
          && request.statusCode <= 599 ? request.statusCode : null,
        taskAction: sanitizeTaskActionEvidence(request.taskAction),
      }));
    }
    return profile;
  });
  if (output.filesystem?.artifacts) {
    output.filesystem.artifacts = output.filesystem.artifacts.map(safeIdentifier);
  }
  for (const key of ["downloads", "media", "terrain"]) {
    if (output.filesystem?.[key]?.entries) {
      output.filesystem[key].entries = output.filesystem[key].entries.map(safeIdentifier);
    }
  }
  output.canonical_projection_digests = canonicalProjectionDigests(output);
  return output;
}

function writeManifestAtomic(manifest) {
  const target = path.join(ARTIFACT_DIR, "complete-journeys-manifest.json");
  const temporary = `${target}.tmp-${process.pid}`;
  const descriptor = fs.openSync(temporary, "wx", 0o600);
  const safeManifest = sanitizeManifestEvidence(manifest);
  try {
    fs.writeFileSync(descriptor, `${JSON.stringify(safeManifest, null, 2)}\n`, "utf8");
    fs.fsyncSync(descriptor);
  } finally {
    fs.closeSync(descriptor);
  }
  fs.renameSync(temporary, target);
  fs.chmodSync(target, 0o600);
  return safeManifest;
}

function assertNoResponseMocks() {
  const sources = [
    fs.readFileSync(__filename, "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/foundation.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/gardenMapPlants.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/dailyAttentionWork.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/observationToAction.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/planningAndReporting.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/identityAndRoles.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/offlineAndFailureRecovery.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/providersAndWeather.cjs"), "utf8"),
  ].join("\n");
  const forbiddenCalls = [
    `route.${"fulfill"}(`,
    `context.${"addCookies"}(`,
    `page.${"setContent"}(`,
  ];
  for (const forbidden of forbiddenCalls) {
    assert(!sources.includes(forbidden), `Complete journey harness must not use ${forbidden}`);
  }
}

function assertNoNodeRequestClients() {
  const sources = [
    fs.readFileSync(path.join(ROOT, "scripts/e2e/completeJourneyBrowser.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/gardenMapPlants.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/dailyAttentionWork.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/observationToAction.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/planningAndReporting.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/identityAndRoles.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/offlineAndFailureRecovery.cjs"), "utf8"),
    fs.readFileSync(path.join(ROOT, "scripts/e2e/journeys/providersAndWeather.cjs"), "utf8"),
  ].join("\n");
  for (const forbidden of [
    "context.request",
    "page.context().request",
    "request.newContext",
  ]) {
    assert(!sources.includes(forbidden), `Complete journey browser proof must not use ${forbidden}`);
  }
}

async function main() {
  assertRunnerEnvironment();
  assertPrivateFiles();
  assertNoResponseMocks();
  assertNoNodeRequestClients();
  const fixture = readJson(FIXTURE_PATH);
  const oracle = phaseTwoOracle();
  const fixtureOracleEvidence = assertFixtureOracleBinding(fixture, oracle);
  const phaseThreeOracleSpec = phaseThreeOracle();
  const phaseThreeFixtureOracleEvidence = assertPhaseThreeFixtureOracleBinding(
    fixture,
    phaseThreeOracleSpec,
  );
  const phaseFourOracleSpec = phaseFourOracle();
  const phaseFourFixtureOracleEvidence = assertPhaseFourFixtureOracleBinding(
    fixture,
    phaseFourOracleSpec,
  );
  const phaseFiveOracleSpec = phaseFiveOracle();
  const phaseFiveFixtureOracleEvidence = assertPhaseFiveFixtureOracleBinding(
    fixture,
    phaseFiveOracleSpec,
  );
  const phaseSixOracleSpec = phaseSixOracle();
  const phaseSixFixtureOracleEvidence = assertPhaseSixFixtureOracleBinding(
    fixture,
    phaseSixOracleSpec,
  );
  const phaseSevenOracleSpec = phaseSevenOracle();
  const phaseSevenFixtureOracleEvidence = assertPhaseSevenFixtureOracleBinding(
    fixture,
    phaseSevenOracleSpec,
  );
  const phaseThreeMediaInputs = phaseSelected(3) ? materializePhaseThreeMedia(fixture) : null;
  assertFixtureAttentionClock(fixture);
  let manifest = {
    backend_log: null,
    browser: "chromium",
    database: {
      audit_projection: auditManifestProjection(fixture.database_snapshot.audit_state),
    },
    evidence_binding: evidenceBinding(),
    ended_at: null,
    failure: null,
    failure_stage: null,
    git: sourceProvenance(fixture.git),
    journey_ids: [
      ...(phaseSelected(0) ? ["A1"] : []),
      ...(phaseSelected(1) ? ["A3", "M1", "M2", "M3", "M4", "CROSS-01"] : []),
      ...(phaseSelected(2) ? ["D1", "D2", "D3", "D4", "D5", "R1"] : []),
      ...(phaseSelected(3) ? ["I2", "I3", "P1", "P2", "P3", "P5"] : []),
      ...(phaseSelected(4) ? ["P4", "P6", "I1", "L1", "L2", "R2", "R3"] : []),
      ...(phaseSelected(5) ? ["A1", "A2", "A4", "C1", "C3", "C5", "CROSS-02"] : []),
      ...(phaseSelected(6) ? ["OFF-01"] : []),
      ...(phaseSelected(7) ? ["I2", "I3", "I4", "C4"] : []),
      ...(phaseSelected(8) ? ["A1", "A3", "M1", "D1", "D2", "P1", "P2", "C3", "CROSS-01"] : []),
      ...(phaseSelected(9) ? [
        "M1", "M3", "D1", "D2", "D4", "D5", "P1", "P2", "P4", "R2", "CROSS-01",
      ] : []),
    ],
    phase: PHASE,
    phase_nine: null,
    profiles: [],
    run_id: crypto.randomUUID(),
    review_gate: {
      expected_head: EXPECTED_HEAD,
      final_head: null,
      verified: false,
    },
    started_at: new Date().toISOString(),
    status: "running",
    suite: "complete-journeys-e2e",
    through_phase: THROUGH_PHASE,
  };
  let browser;
  let phaseZeroProfileEvidence = null;
  let phaseZeroChallengeEvidence = null;
  let phaseZeroProfiles = [];
  let phaseOneAuditEvidence = null;
  let phaseOneChallengeEvidence = null;
  let phaseOneDatabase = null;
  let phaseOneStatePreservedAfterPhaseTwo = false;
  let phaseOneProfileEvidence = null;
  let phaseOneProfiles = [];
  let phaseTwoDatabaseEvidence = null;
  let phaseTwoChallengeEvidence = null;
  let phaseTwoDatabase = null;
  let phaseTwoAuditEvidence = null;
  let phaseTwoAuditBaseline = null;
  let phaseTwoPreparation = null;
  let phaseTwoMaintenance = null;
  let phaseTwoPreferenceDelivery = null;
  let phaseTwoProfileEvidence = null;
  let phaseTwoProfiles = [];
  let phaseTwoReadOnlyPermutationEvidence = null;
  let phaseTwoReadOnlyProfiles = [];
  let phaseThreeBoundaries = [];
  let phaseThreeAuditBaseline = null;
  let phaseThreeAuditEvidence = null;
  let phaseThreeBoundaryEvidence = null;
  let phaseThreeDatabase = null;
  let phaseThreeDatabaseBaseline = null;
  let phaseThreeDatabaseEvidence = null;
  let phaseThreeFilesystemEvidence = null;
  let phaseThreeProfileEvidence = null;
  let phaseThreeProfiles = [];
  let phaseFourAuditBaseline = null;
  let phaseFourAuditEvidence = null;
  let phaseFourDatabase = null;
  let phaseFourDatabaseBaseline = null;
  let phaseFourDatabaseEvidence = null;
  let phaseFourProfileEvidence = null;
  let phaseFourProfiles = [];
  let phaseFiveAuditBaseline = null;
  let phaseFiveAuditEvidence = null;
  let phaseFiveDatabase = null;
  let phaseFiveDatabaseBaseline = null;
  let phaseFiveDatabaseEvidence = null;
  let phaseFiveProfileEvidence = null;
  let phaseFiveProfiles = [];
  let phaseSixDatabaseBaseline = null;
  let phaseSixDatabase = null;
  let phaseSixAuditEvidence = null;
  let phaseSixProfileSummary = null;
  let phaseSixProfiles = [];
  let phaseSevenDatabaseBaseline = null;
  let phaseSevenDatabase = null;
  let phaseSevenAuditEvidence = null;
  let phaseSevenDatabaseEvidence = null;
  let phaseSevenPreparation = null;
  let phaseSevenProfileEvidence = null;
  let phaseSevenProfiles = [];
  let phaseEightDatabaseBaseline = null;
  let phaseEightDatabaseEvidence = null;
  let phaseEightProfileEvidence = null;
  let phaseEightProfiles = [];
  let phaseNinePerformanceEvidence = [];
  let phaseNineFocusMatrixEvidence = [];
  let phaseNineAuthEvidence = null;
  let phaseNineDatabase = null;
  let phaseNineQueryEvidence = null;
  let phaseNineQueryPlanEvidence = null;
  let phaseNineScaleFixtureEvidence = null;
  let thrownError = null;
  const stageTimings = createStageTimings("journey");
  let currentStage = "runner-startup";
  stageTimings.start(currentStage);
  try {
    const { chromium, devices } = require("../frontend/node_modules/playwright-core");
    browser = await chromium.launch({
      downloadsPath: process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_DOWNLOAD_DIR,
      env: {
        HOME: process.env.HOME || "/tmp",
        LANG: process.env.LANG || "C.UTF-8",
        PATH: process.env.PATH || "/usr/bin:/bin",
        TMPDIR: process.env.TMPDIR || "/tmp",
      },
      executablePath: CHROMIUM_EXECUTABLE,
      headless: true,
    });
    manifest.evidence_binding.runtime.chromium_version = await browser.version();
    if (phaseSelected(0)) {
      currentStage = "phase-zero-browser";
      stageTimings.start(currentStage);
      const phaseZeroProfileStart = manifest.profiles.length;
      await runFoundation({
        artifactDir: ARTIFACT_DIR,
        baseUrl: BASE_URL,
        browser,
        devices,
        fixture,
        onProfile: (profile) => manifest.profiles.push(profile),
        password: PASSWORD,
        username: USERNAME,
      });
      phaseZeroProfiles = manifest.profiles.slice(phaseZeroProfileStart);
      phaseZeroProfileEvidence = assertPhaseZeroProfileEvidence(phaseZeroProfiles);
    }
    if (phaseSelected(1)) {
      currentStage = "phase-one-browser";
      stageTimings.start(currentStage);
      const phaseOneProfileStart = manifest.profiles.length;
      await runGardenMapPlants({
        artifactDir: ARTIFACT_DIR,
        baseUrl: BASE_URL,
        browser,
        devices,
        fixture,
        onProfile: (profile) => manifest.profiles.push(profile),
        password: PASSWORD,
        username: USERNAME,
      });
      phaseOneProfiles = manifest.profiles.slice(phaseOneProfileStart);
      currentStage = "phase-one-database-boundary";
      stageTimings.start(currentStage);
      phaseOneDatabase = await settledDatabaseSnapshot("Phase 1 database boundary");
    }
    if (phaseSelected(2)) {
      currentStage = "phase-two-prerequisites";
      stageTimings.start(currentStage);
      phaseTwoPreparation = preparePhaseTwoFixtures();
      assert(
        canonicalJson(phaseTwoPreparation) === canonicalJson({
          fetched_at_ms: fixture.clock.attention_now_ms,
          garden_ids: [fixture.gardens.alpha.id, fixture.gardens.beta.id].sort((a, b) => a - b),
          weather_cache_rows: 2,
        }),
        "Phase 2 deterministic weather preparation was unexpected",
      );
      currentStage = "phase-two-maintenance";
      stageTimings.start(currentStage);
      phaseTwoMaintenance = runPhaseTwoMaintenance();
      phaseTwoAuditBaseline = databaseSnapshot().audit_state;
      currentStage = "phase-two-read-only-permutation";
      stageTimings.start(currentStage);
      const phaseTwoReadOnlyStart = manifest.profiles.length;
      await runPhaseTwoReadOnlyPermutation({
        artifactDir: ARTIFACT_DIR,
        baseUrl: BASE_URL,
        browser,
        devices,
        fixture,
        onProfile: (profile) => manifest.profiles.push(profile),
        password: PASSWORD,
        username: USERNAME,
      });
      phaseTwoReadOnlyProfiles = manifest.profiles.slice(phaseTwoReadOnlyStart);
      phaseTwoReadOnlyPermutationEvidence = assertPhaseTwoReadOnlyPermutationEvidence(
        phaseTwoReadOnlyProfiles,
      );
      currentStage = "phase-two-browser";
      stageTimings.start(currentStage);
      const phaseTwoProfileStart = manifest.profiles.length;
      await runDailyAttentionWork({
        artifactDir: ARTIFACT_DIR,
        baseUrl: BASE_URL,
        browser,
        devices,
        fixture,
        oracle,
        onProfile: (profile) => manifest.profiles.push(profile),
        onPreferencesSaved: () => {
          assert(!phaseTwoPreferenceDelivery,
            "Phase 2 preference delivery fixture ran more than once");
          phaseTwoPreferenceDelivery = runPhaseTwoPreferenceDelivery();
          return phaseTwoPreferenceDelivery;
        },
        password: PASSWORD,
        username: USERNAME,
      });
      assert(phaseTwoPreferenceDelivery,
        "Phase 2 browser did not run the post-save preference delivery boundary");
      phaseTwoProfiles = manifest.profiles.slice(phaseTwoProfileStart);
      currentStage = "phase-two-database-boundary";
      stageTimings.start(currentStage);
      const phaseTwoAuditRequestIds = phaseTwoBrowserMutationRecords(
        [...phaseTwoReadOnlyProfiles, ...phaseTwoProfiles],
        fixture,
      ).map((request) => request.request_id);
      phaseTwoDatabase = await settledDatabaseSnapshot(
        "Phase 2 database boundary",
        phaseTwoAuditRequestIds,
      );
    }
    if (phaseSelected(3)) {
      currentStage = "phase-three-browser";
      stageTimings.start(currentStage);
      phaseThreeDatabaseBaseline = await settledDatabaseSnapshot("Phase 3 database baseline");
      phaseThreeAuditBaseline = phaseThreeDatabaseBaseline.audit_state;
      const phaseThreeProfileStart = manifest.profiles.length;
      await runObservationToAction({
        artifactDir: ARTIFACT_DIR,
        baseUrl: BASE_URL,
        browser,
        devices,
        fixture,
        mediaInputs: phaseThreeMediaInputs,
        onProfile: (profile) => {
          manifest.profiles.push(profile);
          phaseThreeBoundaries.push({
            database: databaseSnapshot().phase_three_state,
            filesystem: mediaDirectoryState(
              process.env.GARDENOPS_COMPLETE_JOURNEYS_E2E_MEDIA_DIR,
            ),
            profile: `${profile.role}:${profile.profile}`,
          });
        },
        oracle: phaseThreeOracleSpec,
        password: PASSWORD,
        username: USERNAME,
      });
      phaseThreeProfiles = manifest.profiles.slice(phaseThreeProfileStart);
      currentStage = "phase-three-database-boundary";
      stageTimings.start(currentStage);
      const phaseThreeAuditRequestIds = phaseThreeBrowserMutationRecords(
        phaseThreeProfiles,
        fixture,
      ).map((request) => request.request_id);
      phaseThreeDatabase = await settledDatabaseSnapshot(
        "Phase 3 database boundary",
        phaseThreeAuditRequestIds,
      );
    }
    if (phaseSelected(4)) {
      currentStage = "phase-four-browser";
      stageTimings.start(currentStage);
      phaseFourDatabaseBaseline = await settledDatabaseSnapshot("Phase 4 database baseline");
      phaseFourAuditBaseline = phaseFourDatabaseBaseline.audit_state;
      const phaseFourProfileStart = manifest.profiles.length;
      await runPlanningAndReporting({
        artifactDir: ARTIFACT_DIR,
        baseUrl: BASE_URL,
        browser,
        devices,
        fixture,
        onProfile: (profile) => manifest.profiles.push(profile),
        oracle: phaseFourOracleSpec,
        password: PASSWORD,
        username: USERNAME,
      });
      phaseFourProfiles = manifest.profiles.slice(phaseFourProfileStart);
      currentStage = "phase-four-database-boundary";
      stageTimings.start(currentStage);
      phaseFourDatabase = await settledDatabaseSnapshot("Phase 4 database boundary");
    }
    if (phaseSelected(5)) {
      currentStage = "phase-five-browser";
      stageTimings.start(currentStage);
      phaseFiveDatabaseBaseline = await settledDatabaseSnapshot("Phase 5 database baseline");
      phaseFiveAuditBaseline = phaseFiveDatabaseBaseline.audit_state;
      const phaseFiveProfileStart = manifest.profiles.length;
      await runIdentityAndRoles({
        artifactDir: ARTIFACT_DIR,
        baseUrl: BASE_URL,
        browser,
        devices,
        fixture,
        onProfile: (profile) => manifest.profiles.push(profile),
        oracle: phaseFiveOracleSpec,
        password: PASSWORD,
        username: USERNAME,
      });
      phaseFiveProfiles = manifest.profiles.slice(phaseFiveProfileStart);
      currentStage = "phase-five-database-boundary";
      stageTimings.start(currentStage);
      phaseFiveDatabase = await settledDatabaseSnapshot("Phase 5 database boundary");
    }
    if (phaseSelected(6)) {
      currentStage = "phase-six-browser";
      stageTimings.start(currentStage);
      phaseSixDatabaseBaseline = await settledDatabaseSnapshot("Phase 6 database baseline");
      const phaseSixProfileStart = manifest.profiles.length;
      await runOfflineAndFailureRecovery({
        artifactDir: ARTIFACT_DIR,
        baseUrl: BASE_URL,
        browser,
        devices,
        fixture,
        onProfile: (profile) => manifest.profiles.push(profile),
        oracle: phaseSixOracleSpec,
        password: PASSWORD,
        username: USERNAME,
      });
      phaseSixProfiles = manifest.profiles.slice(phaseSixProfileStart);
      currentStage = "phase-six-database-boundary";
      stageTimings.start(currentStage);
      phaseSixDatabase = await settledDatabaseSnapshot("Phase 6 database boundary");
    }
    if (phaseSelected(7)) {
      currentStage = "phase-seven-prerequisites";
      stageTimings.start(currentStage);
      phaseSevenPreparation = preparePhaseSevenFixtures();
      const staleAgeMs = phaseSevenOracleSpec.phase_seven.fixture.weather.stale_age_ms;
      assert(
        canonicalJson(phaseSevenPreparation) === canonicalJson({
          fetched_at_ms: fixture.clock.attention_now_ms - staleAgeMs,
          garden_id: fixture.gardens.alpha.id,
          stale_age_ms: staleAgeMs,
        }),
        "Phase 7 deterministic stale-weather preparation was unexpected",
      );
      currentStage = "phase-seven-browser";
      stageTimings.start(currentStage);
      phaseSevenDatabaseBaseline = await settledDatabaseSnapshot("Phase 7 database baseline");

      const phaseSevenProfileStart = manifest.profiles.length;
      await runProvidersAndWeather({
        artifactDir: ARTIFACT_DIR,
        baseUrl: BASE_URL,
        browser,
        devices,
        fixture,
        onProfile: (profile) => manifest.profiles.push(profile),
        password: PASSWORD,
        username: USERNAME,
      });
      phaseSevenProfiles = manifest.profiles.slice(phaseSevenProfileStart);
      currentStage = "phase-seven-database-boundary";
      stageTimings.start(currentStage);
      phaseSevenDatabase = await settledDatabaseSnapshot("Phase 7 database boundary");
    }
    if (phaseSelected(8)) {
      currentStage = "phase-eight-browser";
      stageTimings.start(currentStage);
      phaseEightDatabaseBaseline = await settledDatabaseSnapshot("Phase 8 database baseline");
      const phaseEightProfileStart = manifest.profiles.length;
      await runAccessibilityAndResponsive({
        artifactDir: ARTIFACT_DIR,
        baseUrl: BASE_URL,
        browser,
        devices,
        fixture,
        onProfile: (profile) => manifest.profiles.push(profile),
        password: PASSWORD,
        username: USERNAME,
      });
      phaseEightProfiles = manifest.profiles.slice(phaseEightProfileStart);
    }
    currentStage = "final-database-snapshot";
    stageTimings.start(currentStage);
    const finalDatabase = await settledDatabaseSnapshot("Final database boundary");
    const phaseNineRan = phaseSelected(9);
    if (phaseSelected(9)) {
      currentStage = "phase-nine-scale-fixtures";
      stageTimings.start(currentStage);
      phaseNineScaleFixtureEvidence = assertPhaseNineScaleFixtures(preparePhaseNineFixtures());
      currentStage = "phase-nine-real-backend-performance";
      stageTimings.start(currentStage);
      const phaseNineProbes = runPhaseNinePerformanceProbes();
      phaseNinePerformanceEvidence = phaseNineProbes.browser_profiles;
      phaseNineFocusMatrixEvidence = phaseNineProbes.focus_matrix_profiles;
      phaseNineQueryEvidence = phaseNineProbes.query_evidence;
      phaseNineQueryPlanEvidence = phaseNineProbes.query_plans;
      currentStage = "phase-nine-auth-boundary";
      stageTimings.start(currentStage);
      phaseNineDatabase = await settledDatabaseSnapshot("Phase 9 auth boundary");
      phaseNineAuthEvidence = assertPhaseNineAuthState(finalDatabase, phaseNineDatabase, fixture);
    }
    currentStage = "cumulative-assertions";
    stageTimings.start(currentStage);
    writePrivateAssertionCheckpoint({
      finalDatabase,
      phaseFourDatabaseBaseline,
      phaseFiveDatabaseBaseline,
      phaseSixDatabaseBaseline,
      phaseSevenDatabaseBaseline,
      phaseEightDatabaseBaseline,
      phaseOneDatabase,
      phaseThreeDatabase,
      phaseThreeDatabaseBaseline,
      phaseTwoDatabase,
    });
    manifest.database = {
      audit_projection: auditManifestProjection(finalDatabase.audit_state),
      whole_table_projections: {
        final: finalDatabase.domain_tables,
        initial: fixture.database_snapshot.domain_tables,
        phase_one_boundary: phaseOneDatabase?.domain_tables ?? null,
        phase_three_baseline: phaseThreeDatabaseBaseline?.domain_tables ?? null,
        phase_three_boundary: phaseThreeDatabase?.domain_tables ?? null,
        phase_four_baseline: phaseFourDatabaseBaseline?.domain_tables ?? null,
        phase_five_baseline: phaseFiveDatabaseBaseline?.domain_tables ?? null,
        phase_six_baseline: phaseSixDatabaseBaseline?.domain_tables ?? null,
        phase_seven_baseline: phaseSevenDatabaseBaseline?.domain_tables ?? null,
      },
    };
    const domainTableNames = new Set([
      ...Object.keys(fixture.database_snapshot.domain_tables),
      ...Object.keys(finalDatabase.domain_tables),
    ]);
    const changedDomainTables = [...domainTableNames].filter(
      (table) => JSON.stringify(finalDatabase.domain_tables[table])
        !== JSON.stringify(fixture.database_snapshot.domain_tables[table]),
    );
    const phaseOneRan = phaseSelected(1);
    const phaseTwoRan = phaseSelected(2);
    const phaseThreeRan = phaseSelected(3);
    const phaseFourRan = phaseSelected(4);
    const phaseFiveRan = phaseSelected(5);
    const phaseSixRan = phaseSelected(6);
    const phaseSevenRan = phaseSelected(7);
    const phaseEightRan = phaseSelected(8);
    if (phaseOneRan) phaseOneProfileEvidence = assertPhaseOneProfileEvidence(phaseOneProfiles);
    if (phaseTwoRan) {
      assert(phaseTwoDatabase, "Phase 2 database boundary snapshot is missing");
      phaseTwoProfileEvidence = {
        ...assertPhaseTwoProfileEvidence(phaseTwoProfiles, oracle),
        ...assertPhaseTwoTaskActionRevisionSequence(
          phaseTwoProfiles,
          phaseTwoDatabase.phase_two_state.tasks,
          fixture,
        ),
        ...assertPhaseTwoBrowserMutationMultiset(
          [...phaseTwoReadOnlyProfiles, ...phaseTwoProfiles],
          fixture,
          oracle,
          phaseOneRan,
        ),
      };
      phaseTwoDatabaseEvidence = {
        ...assertPhaseTwoDatabaseState(
          phaseTwoDatabase.phase_two_state,
          fixture,
          phaseTwoMaintenance,
          phaseTwoPreferenceDelivery,
          oracle,
          phaseTwoProfiles,
        ),
        ...assertPhaseTwoOfflineOperationReplay(
          phaseTwoProfiles,
          phaseTwoDatabase.phase_two_state,
          fixture,
        ),
      };
      phaseTwoAuditEvidence = assertPhaseTwoAuditEvents(
        phaseTwoAuditBaseline,
        phaseTwoDatabase.audit_state,
        [...phaseTwoReadOnlyProfiles, ...phaseTwoProfiles],
        fixture,
      );
      phaseTwoChallengeEvidence = assertPhaseOneChallengeProjection(
        fixture.database_snapshot.phase_five_state,
        phaseTwoDatabase.phase_five_state,
        [
          ...phaseZeroProfiles,
          ...phaseOneProfiles,
          ...phaseTwoReadOnlyProfiles,
          ...phaseTwoProfiles,
        ],
        "Phase 2 cumulative",
      );
      if (phaseOneRan) {
        assert(phaseOneDatabase, "Phase 1 database boundary snapshot is missing before Phase 2");
        assertPhaseOneStatePreservedAfterPhaseTwo(
          phaseOneDatabase.phase_one_state,
          phaseTwoDatabase.phase_one_state,
          fixture,
        );
        phaseOneStatePreservedAfterPhaseTwo = true;
      }
    }
    if (phaseThreeRan) {
      assert(phaseThreeDatabaseBaseline, "Phase 3 database baseline snapshot is missing");
      assert(phaseThreeDatabase, "Phase 3 database boundary snapshot is missing");
      phaseThreeProfileEvidence = assertPhaseThreeProfileEvidence(phaseThreeProfiles);
      phaseThreeDatabaseEvidence = assertPhaseThreeDatabaseState(
        phaseThreeDatabaseBaseline.phase_three_state,
        phaseThreeDatabase.phase_three_state,
        fixture,
      );
      assert(phaseThreeBoundaries.length === phaseThreeProfiles.length,
        "Phase 3 did not capture one database/filesystem boundary per browser profile");
      assert(canonicalJson(phaseThreeBoundaries.map((boundary) => boundary.profile))
        === canonicalJson(phaseThreeProfileEvidence.profile_order),
      "Phase 3 database/filesystem boundary order diverged from browser execution");
      phaseThreeBoundaryEvidence = assertPhaseThreeBoundaryEvidence(
        phaseThreeBoundaries,
        phaseThreeDatabaseBaseline.phase_three_state,
        fixture,
        phaseThreeOracleSpec,
      );
      phaseThreeAuditEvidence = assertPhaseThreeAuditEvents(
        phaseThreeAuditBaseline,
        phaseThreeDatabase.audit_state,
        phaseThreeProfiles,
        fixture,
      );
    }
    if (phaseFourRan) {
      assert(phaseFourDatabaseBaseline && phaseFourDatabase,
        "Phase 4 database boundary snapshots are missing");
      phaseFourProfileEvidence = assertPhaseFourProfileEvidence(
        phaseFourProfiles,
        phaseFourOracleSpec,
      );
      phaseFourDatabaseEvidence = assertPhaseFourDatabaseState(
        phaseFourDatabaseBaseline.phase_four_state,
        phaseFourDatabase.phase_four_state,
        fixture,
        phaseFourOracleSpec,
        phaseFourProfiles,
      );
      phaseFourAuditEvidence = assertPhaseFourAuditEvents(
        phaseFourAuditBaseline,
        phaseFourDatabase.audit_state,
        phaseFourProfiles,
        fixture,
      );
    }
    if (phaseFiveRan) {
      assert(phaseFiveDatabaseBaseline && phaseFiveDatabase,
        "Phase 5 database boundary snapshots are missing");
      phaseFiveProfileEvidence = assertPhaseFiveProfileEvidence(
        phaseFiveProfiles,
        phaseFiveOracleSpec,
      );
      phaseFiveDatabaseEvidence = assertPhaseFiveDatabaseState(
        phaseFiveDatabaseBaseline.phase_five_state,
        phaseFiveDatabase.phase_five_state,
        fixture,
        phaseFiveProfiles,
        phaseFiveOracleSpec,
      );
      phaseFiveAuditEvidence = assertPhaseFiveAuditEvents(
        phaseFiveAuditBaseline,
        phaseFiveDatabase.audit_state,
        phaseFiveProfiles,
        phaseFiveOracleSpec,
        fixture,
      );
    }
    if (phaseSixRan) {
      assert(phaseSixDatabaseBaseline && phaseSixDatabase,
        "Phase 6 database boundary snapshots are missing");
      phaseSixProfileSummary = assertPhaseSixProfileEvidence(
        phaseSixProfiles,
        phaseSixOracleSpec,
      );
      phaseSixAuditEvidence = assertPhaseSixAuditEvents(
        phaseSixDatabaseBaseline.audit_state,
        phaseSixDatabase.audit_state,
        fixture,
        phaseSixOracleSpec,
        phaseOneRan,
      );
    }
    if (phaseSevenRan) {
      assert(phaseSevenDatabaseBaseline && phaseSevenDatabase,
        "Phase 7 database boundary snapshots are missing");
      phaseSevenProfileEvidence = assertPhaseSevenProfileEvidence(
        phaseSevenProfiles,
        phaseSevenOracleSpec,
      );
      phaseSevenDatabaseEvidence = assertPhaseSevenDatabaseState(
        phaseSevenDatabaseBaseline.phase_seven_state,
        phaseSevenDatabase.phase_seven_state,
        fixture,
      );
      phaseSevenAuditEvidence = assertPhaseSevenAuditEvents(
        phaseSevenDatabaseBaseline.audit_state,
        phaseSevenDatabase.audit_state,
        fixture,
        phaseSevenOracleSpec,
        phaseOneRan,
      );
    }
    if (phaseEightRan) {
      assert(phaseEightDatabaseBaseline, "Phase 8 database baseline snapshot is missing");
      phaseEightProfileEvidence = assertPhaseEightProfileEvidence(phaseEightProfiles);
      phaseEightDatabaseEvidence = assertPhaseEightDatabaseState(
        phaseEightDatabaseBaseline,
        finalDatabase,
        phaseEightProfiles,
        fixture,
        phaseTwoRan,
      );
    }
    if (!phaseOneRan && phaseZeroProfiles.length > 0) {
      // Password sign-in now starts a passkey challenge before the browser
      // cancels the native prompt. Account for that exact read side effect.
      phaseZeroChallengeEvidence = assertPhaseOneChallengeProjection(
        fixture.database_snapshot.phase_five_state,
        finalDatabase.phase_five_state,
        phaseZeroProfiles,
        "Phase 0",
      );
    }
    const phaseOneSemanticDeltaTables = phaseOneRan ? new Set([
      "app_settings",
      "garden_journal_entries",
      "garden_journal_entry_plants",
      "garden_journal_entry_plots",
      "garden_map_object_units",
      "garden_map_objects",
      "garden_memberships",
      "gardens",
      "harvest_entries",
      "harvest_entry_plants",
      "harvest_entry_plots",
      "layout_snapshots",
      "layout_state",
      "plot_ownership",
      "plots",
      "weather_cache",
    ]) : new Set();
    const phaseOneBoundaryDeltaTables = phaseOneRan ? new Set([
      ...phaseOneSemanticDeltaTables,
      ...PHASE_ONE_EXACT_SIDE_EFFECT_TABLES,
      "auth_passkey_challenges",
    ]) : (phaseZeroChallengeEvidence ? new Set(["auth_passkey_challenges"]) : phaseOneSemanticDeltaTables);
    if (phaseOneRan) {
      assertPhaseOneExactSideEffects(
        fixture.database_snapshot.domain_tables,
        phaseOneDatabase.domain_tables,
        fixture.database_snapshot.phase_one_state,
        phaseOneDatabase.phase_one_state,
        fixture,
      );
    }
    const phaseOneChangedDomainTables = phaseOneRan ? [...new Set([
      ...Object.keys(fixture.database_snapshot.domain_tables),
      ...Object.keys(phaseOneDatabase?.domain_tables || {}),
    ])].filter(
      (table) => JSON.stringify(phaseOneDatabase?.domain_tables?.[table])
        !== JSON.stringify(fixture.database_snapshot.domain_tables[table]),
    ) : [];
    const phaseOneForbiddenDomainTables = phaseOneChangedDomainTables.filter(
      (table) => !phaseOneBoundaryDeltaTables.has(table),
    );
    assert(
      phaseOneForbiddenDomainTables.length === 0,
      `Phase 1 changed forbidden domain tables: ${phaseOneForbiddenDomainTables.join(", ")}`,
    );
    if (phaseOneRan) {
      phaseOneChallengeEvidence = assertPhaseOneChallengeProjection(
        fixture.database_snapshot.phase_five_state,
        phaseOneDatabase.phase_five_state,
        [...phaseZeroProfiles, ...phaseOneProfiles],
      );
    }
    const phaseTwoOracleTables = oracle.phase_two?.whole_table_mutation_accounting?.phase_two_tables;
    assert(Array.isArray(phaseTwoOracleTables) && phaseTwoOracleTables.length > 0
      && phaseTwoOracleTables.every((table) => /^[a-z_]+$/.test(String(table))),
    "Phase 2 whole-table oracle accounting is invalid");
    assert(new Set(phaseTwoOracleTables).size === phaseTwoOracleTables.length,
      "Phase 2 whole-table oracle accounting has duplicate tables");
    const phaseTwoMutationScope = PHASE === 2 && THROUGH_PHASE === 2
      ? "phase_two_only"
      : "cumulative_through_phase_two";
    const phaseTwoExactMutationCounts = phaseTwoRan
      ? oracle.phase_two?.whole_table_mutation_accounting?.exact_counts?.[phaseTwoMutationScope]
      : null;
    const phaseTwoExactIdentityCounts = phaseTwoRan
      ? oracle.phase_two?.whole_table_mutation_accounting?.exact_identity_counts?.[
        phaseTwoMutationScope
      ]
      : null;
    if (phaseTwoRan) {
      assert(phaseTwoExactMutationCounts && typeof phaseTwoExactMutationCounts === "object"
        && !Array.isArray(phaseTwoExactMutationCounts),
      `Phase 2 ${phaseTwoMutationScope} mutation counts are missing`);
      for (const [table, counts] of Object.entries(phaseTwoExactMutationCounts)) {
        assert(/^[a-z_]+$/.test(table)
          && Number.isSafeInteger(counts?.added) && counts.added >= 0
          && Number.isSafeInteger(counts?.removed) && counts.removed >= 0,
        `Phase 2 ${phaseTwoMutationScope} mutation count is invalid: ${table}`);
        const identityCounts = phaseTwoExactIdentityCounts?.[table];
        assert(Number.isSafeInteger(identityCounts?.added) && identityCounts.added >= 0
          && Number.isSafeInteger(identityCounts?.removed) && identityCounts.removed >= 0
          && Number.isSafeInteger(identityCounts?.updated) && identityCounts.updated >= 0
          && identityCounts.added + identityCounts.updated === counts.added
          && identityCounts.removed + identityCounts.updated === counts.removed,
        `Phase 2 ${phaseTwoMutationScope} stable identity count is invalid: ${table}`);
      }
      assert(phaseTwoExactIdentityCounts && Object.keys(phaseTwoExactIdentityCounts).every(
        (table) => Object.hasOwn(phaseTwoExactMutationCounts, table)
      ), `Phase 2 ${phaseTwoMutationScope} stable identity accounting names an unknown table`);
    }
    const phaseTwoExpectedUpdatedIdentityDigests = phaseTwoRan
      ? {
        garden_tasks: expectedPhaseTwoUpdatedTaskIdentityDigests(
          fixture,
          fixture.database_snapshot.domain_tables,
        ),
      }
      : {};
    if (phaseTwoRan) {
      assert(
        phaseTwoExpectedUpdatedIdentityDigests.garden_tasks.length
          === phaseTwoExactIdentityCounts.garden_tasks.updated,
        "Phase 2 expected task mutation identities do not match the independent count oracle",
      );
    }
    const phaseTwoReadSideEffectTables = phaseTwoRan ? new Set([
      // Passkey option starts are browser-visible authentication side effects,
      // accounted for by the exact challenge projection below.
      "auth_passkey_challenges",
    ]) : new Set();
    const phaseTwoSemanticDeltaTables = phaseTwoRan ? new Set([
      ...phaseOneBoundaryDeltaTables,
      ...phaseTwoOracleTables,
      ...phaseTwoReadSideEffectTables,
    ]) : phaseOneBoundaryDeltaTables;
    if (phaseTwoRan) {
      assert(Object.keys(phaseTwoExactMutationCounts).every(
        (table) => phaseTwoSemanticDeltaTables.has(table),
      ), `Phase 2 ${phaseTwoMutationScope} mutation counts name an unallowed table`);
    }
    const phaseThreeMutationContract = phaseThreeRan
      ? phaseThreeExactMutationContract(
        phaseThreeDatabaseBaseline.phase_three_state,
        fixture,
        phaseThreeOracleSpec,
        assertPhaseThreeExpiryCleanup(
          phaseThreeDatabaseBaseline, phaseThreeDatabase, phaseTwoRan,
        ),
      )
      : null;
    const phaseThreeSemanticDeltaTables = phaseThreeRan ? new Set([
      ...phaseTwoSemanticDeltaTables,
      ...phaseThreeMutationContract.allowedTables,
    ]) : phaseTwoSemanticDeltaTables;
    const phaseFourAllowedTables = new Set([
      ...phaseFourOracleSpec.phase_four.database_boundaries.owned_tables,
      "auth_passkey_challenges",
      "garden_task_plants",
      "garden_task_plots",
      "layout_state",
    ]);
    const throughPhaseFourSemanticDeltaTables = phaseFourRan ? new Set([
      ...phaseThreeSemanticDeltaTables,
      ...phaseFourAllowedTables,
    ]) : phaseThreeSemanticDeltaTables;
    const phaseFiveAllowedTables = new Set([
      ...phaseFiveOracleSpec.phase_five.database_boundaries.owned_tables.filter((table) => (
        Object.hasOwn(finalDatabase.domain_tables, table)
      )),
    ]);
    const throughPhaseFiveSemanticDeltaTables = phaseFiveRan ? new Set([
      ...throughPhaseFourSemanticDeltaTables,
      ...phaseFiveAllowedTables,
    ]) : throughPhaseFourSemanticDeltaTables;
    const phaseSixAllowedTables = new Set(
      phaseSixOracleSpec.phase_six.database_boundaries.owned_tables.filter((table) => (
        Object.hasOwn(finalDatabase.domain_tables, table)
      )),
    );
    const throughPhaseSixSemanticDeltaTables = phaseSixRan ? new Set([
      ...throughPhaseFiveSemanticDeltaTables,
      ...phaseSixAllowedTables,
    ]) : throughPhaseFiveSemanticDeltaTables;
    const phaseSevenAllowedTables = new Set(
      phaseSevenOracleSpec.phase_seven.database_boundaries.owned_tables.filter((table) => (
        Object.hasOwn(finalDatabase.domain_tables, table)
      )),
    );
    const throughPhaseSevenSemanticDeltaTables = phaseSevenRan ? new Set([
      ...throughPhaseSixSemanticDeltaTables,
      ...phaseSevenAllowedTables,
    ]) : throughPhaseSixSemanticDeltaTables;
    const phaseEightAllowedTables = new Set(PHASE_EIGHT_ALLOWED_TABLES);
    const cumulativeSemanticDeltaTables = phaseEightRan ? new Set([
      ...throughPhaseSevenSemanticDeltaTables,
      ...phaseEightAllowedTables,
    ]) : throughPhaseSevenSemanticDeltaTables;
    const forbiddenDomainTables = changedDomainTables.filter(
      (table) => !cumulativeSemanticDeltaTables.has(table),
    );
    assert(
      forbiddenDomainTables.length === 0,
      `Cumulative journey changed forbidden domain tables: ${forbiddenDomainTables.join(", ")}`,
    );
    const wholeTableProjectionEvidence = assertWholeTableProjectionCoverage(
      fixture.database_snapshot.domain_tables,
      finalDatabase.domain_tables,
      cumulativeSemanticDeltaTables,
    );
    const prePhaseThreeAccounting = Object.fromEntries(
      [...phaseTwoSemanticDeltaTables].map((table) => {
        if (table === "auth_passkey_challenges") {
          const evidence = phaseTwoRan ? phaseTwoChallengeEvidence
            : phaseOneRan ? phaseOneChallengeEvidence : phaseZeroChallengeEvidence;
          assert(evidence, "Cumulative passkey challenge accounting evidence is missing");
          return [table, {
            allow_row_delta: true,
            evidence: phaseTwoRan
              ? "phase_two_cumulative_browser_challenge_projection"
              : phaseOneRan ? "phase_one_browser_challenge_projection"
                : "phase_zero_browser_challenge_projection",
            expected_added: evidence.retained_count,
            expected_identity_added: evidence.retained_count,
            expected_identity_removed: 0,
            expected_identity_updated: 0,
            expected_removed: 0,
          }];
        }
        const exact = phaseTwoExactMutationCounts?.[table] || { added: 0, removed: 0 };
        const identity = phaseTwoExactIdentityCounts?.[table]
          || { added: 0, removed: 0, updated: 0 };
        const expectedUpdatedIdentityDigests = phaseTwoExpectedUpdatedIdentityDigests[table];
        return [table, {
          allow_row_delta: true,
          evidence: phaseTwoRan ? `phase_two_${phaseTwoMutationScope}_independent_oracle`
            : "phase_one_boundary_assertions",
          ...(phaseTwoRan ? {
            expected_added: exact.added,
            expected_identity_added: identity.added,
            expected_identity_removed: identity.removed,
            expected_identity_updated: identity.updated,
            expected_removed: exact.removed,
            ...(expectedUpdatedIdentityDigests ? {
              expected_updated_identity_digests: expectedUpdatedIdentityDigests,
            } : {}),
          } : {}),
        }];
      }),
    );
    const phaseTwoWholeTableMutationAccounting = phaseTwoRan
      ? assertWholeTableMutationAccounting(
        fixture.database_snapshot.domain_tables,
        phaseTwoDatabase.domain_tables,
        phaseTwoSemanticDeltaTables,
        prePhaseThreeAccounting,
      )
      : null;
    const phaseFourSelectedSteps = phaseFourProfiles.find((profile) => (
      profile.role === "admin" && profile.profile === "desktop"
    ))?.checks?.planner?.workflowSteps || [];
    const phaseFourExpiredChallenges = phaseFourRan
      ? assertExpiredPasskeyChallengeCleanup(phaseFourDatabaseBaseline, phaseFourDatabase, "Phase 4")
      : [];
    const phaseFourAccounting = {
      auth_passkey_challenges: {
        allow_row_delta: true,
        evidence: "phase_four_public_authentication_options",
        expected_added: phaseFourProfiles.length,
        expected_identity_added: phaseFourProfiles.length,
        expected_identity_removed: phaseFourExpiredChallenges.length,
        expected_identity_updated: 0,
        expected_removed: phaseFourExpiredChallenges.length,
        expected_removed_identity_digests: phaseFourExpiredChallenges,
      },
      garden_task_plants: {
        allow_row_delta: true,
        evidence: "phase_four_exact_workflow_task_projection",
        expected_identity_removed: 0,
        expected_removed: 0,
      },
      garden_task_plots: {
        allow_row_delta: true,
        evidence: "phase_four_exact_workflow_task_projection",
        expected_identity_removed: 0,
        expected_removed: 0,
      },
      garden_tasks: {
        allow_row_delta: true,
        evidence: "phase_four_independent_oracle",
        expected_added: phaseFourSelectedSteps.length,
        expected_identity_added: phaseFourSelectedSteps.length,
        expected_identity_removed: 0,
        expected_identity_updated: 0,
        expected_removed: 0,
      },
      inventory_items: {
        allow_row_delta: true,
        evidence: "phase_four_independent_oracle",
        expected_added: 2,
        expected_identity_added: 2,
        expected_identity_removed: 0,
        expected_identity_updated: 0,
        expected_removed: 0,
      },
      inventory_transactions: {
        allow_row_delta: true,
        evidence: "phase_four_independent_oracle",
        expected_added: 4,
        expected_identity_added: 4,
        expected_identity_removed: 0,
        expected_identity_updated: 0,
        expected_removed: 0,
      },
      layout_state: {
        allow_row_delta: true,
        evidence: "phase_four_profile_navigation",
        expected_identity_added: 0,
        expected_identity_removed: 0,
        max_added: phaseFourProfiles.length,
        max_removed: phaseFourProfiles.length,
      },
      procurement_items: {
        allow_row_delta: true,
        evidence: "phase_four_independent_oracle",
        expected_added: 1,
        expected_identity_added: 1,
        expected_identity_removed: 0,
        expected_identity_updated: 0,
        expected_removed: 0,
      },
      user_calendar_preferences: {
        allow_row_delta: true,
        evidence: "phase_four_admin_calendar_preference_requests",
        // Phase 2 already saved the admin preference. The phase-four PATCH
        // replaces that row; a standalone phase four inserts it instead.
        expected_added: 1,
        expected_identity_added: phaseTwoRan ? 0 : 1,
        expected_identity_removed: 0,
        expected_identity_updated: phaseTwoRan ? 1 : 0,
        expected_removed: phaseTwoRan ? 1 : 0,
      },
    };
    // Cumulative onboarding already created the legacy default garden reused by the viewer invite.
    const phaseFiveExpectedGardenAdditions = phaseOneRan ? 1 : 2;
    const phaseFiveReadSideEffects = phaseFiveOracleSpec.phase_five.read_side_effects;
    assert(phaseFiveReadSideEffects
      && typeof phaseFiveReadSideEffects === "object"
      && phaseFiveReadSideEffects.exact_counts
      && typeof phaseFiveReadSideEffects.exact_counts === "object"
      && phaseFiveReadSideEffects.exact_identity_counts
      && typeof phaseFiveReadSideEffects.exact_identity_counts === "object",
    "Phase 5 read-side-effect oracle is invalid");
    for (const table of ["provider_daily_usage", "shademap_cache"]) {
      const counts = phaseFiveReadSideEffects.exact_counts[table];
      const identities = phaseFiveReadSideEffects.exact_identity_counts[table];
      assert(Number.isSafeInteger(counts?.added) && counts.added >= 0
        && Number.isSafeInteger(counts?.removed) && counts.removed >= 0
        && Number.isSafeInteger(identities?.added) && identities.added >= 0
        && Number.isSafeInteger(identities?.removed) && identities.removed >= 0
        && Number.isSafeInteger(identities?.updated) && identities.updated >= 0
        && identities.added + identities.updated === counts.added
        && identities.removed + identities.updated === counts.removed,
      `Phase 5 ${table} read-side-effect oracle is invalid`);
    }
    const phaseFiveExpectedAdded = {
      auth_passkey_challenges:
        phaseFiveDatabaseEvidence?.challenge_added_identity_digests?.length ?? 0,
      auth_passkeys: phaseFiveDatabaseEvidence?.passkey_added_count ?? 0,
      auth_user_invitations: 1,
      auth_user_plot_assignment_meanings: 1,
      garden_invitations: 1,
      garden_memberships: 4,
      gardens: phaseFiveExpectedGardenAdditions,
      layout_state: 1,
      plot_ownership: 1,
      plots: 1,
      provider_daily_usage: phaseFiveReadSideEffects.exact_counts.provider_daily_usage.added,
      security_runtime_flags: 2,
      shademap_cache: phaseFiveReadSideEffects.exact_counts.shademap_cache.added,
    };
    const phaseFiveExpectedRemoved = {
      auth_passkey_challenges:
        phaseFiveDatabaseEvidence?.expired_baseline_challenge_cleanup_count ?? 0,
    };
    const phaseFiveAccounting = Object.fromEntries([...phaseFiveAllowedTables].map((table) => {
      const expectedAdded = phaseFiveExpectedAdded[table] ?? 0;
      const expectedRemoved = phaseFiveExpectedRemoved[table] ?? 0;
      return [table, {
        allow_row_delta: true,
        evidence: "phase_five_exact_identity_projection",
        expected_added: expectedAdded,
        expected_identity_added: expectedAdded,
        expected_identity_removed: expectedRemoved,
        expected_identity_updated: 0,
        expected_removed: expectedRemoved,
      }];
    }));
    const phaseSixReadSideEffects = phaseSixOracleSpec.phase_six.read_side_effects;
    assert(phaseSixReadSideEffects
      && typeof phaseSixReadSideEffects === "object"
      && phaseSixReadSideEffects.exact_counts
      && typeof phaseSixReadSideEffects.exact_counts === "object"
      && phaseSixReadSideEffects.exact_identity_counts
      && typeof phaseSixReadSideEffects.exact_identity_counts === "object",
    "Phase 6 read-side-effect oracle is invalid");
    const phaseSixAccounting = Object.fromEntries([...phaseSixAllowedTables].map((table) => {
      const exact = phaseSixReadSideEffects.exact_counts[table];
      const identities = phaseSixReadSideEffects.exact_identity_counts[table];
      return [table, {
        allow_row_delta: true,
        evidence: exact && identities
          ? "phase_six_map_bootstrap_read_side_effect_oracle"
          : "phase_six_browser_and_backend_boundary",
        ...(exact && identities ? {
          expected_added: exact.added,
          expected_identity_added: identities.added,
          expected_identity_removed: identities.removed,
          expected_identity_updated: identities.updated,
          expected_removed: exact.removed,
        } : {}),
      }];
    }));
    const phaseSevenAccounting = Object.fromEntries([...phaseSevenAllowedTables].map((table) => [
      table,
      {
        allow_row_delta: true,
        evidence: "phase_seven_browser_provider_weather_boundary",
      },
    ]));
    const wholeTableMutationAccounting = phaseEightRan
      ? assertPhaseEightWholeTableMutationAccounting(
        phaseEightDatabaseBaseline,
        finalDatabase,
        fixture,
        phaseEightDatabaseEvidence,
      )
      : phaseSevenRan
      ? assertWholeTableMutationAccounting(
        phaseSevenDatabaseBaseline.domain_tables,
        finalDatabase.domain_tables,
        phaseSevenAllowedTables,
        phaseSevenAccounting,
      )
      : phaseSixRan
      ? assertWholeTableMutationAccounting(
        phaseSixDatabaseBaseline.domain_tables,
        finalDatabase.domain_tables,
        phaseSixAllowedTables,
        phaseSixAccounting,
      )
      : phaseFiveRan
      ? assertWholeTableMutationAccounting(
        phaseFiveDatabaseBaseline.domain_tables,
        finalDatabase.domain_tables,
        phaseFiveAllowedTables,
        phaseFiveAccounting,
      )
      : phaseFourRan
      ? assertWholeTableMutationAccounting(
        phaseFourDatabaseBaseline.domain_tables,
        finalDatabase.domain_tables,
        phaseFourAllowedTables,
        phaseFourAccounting,
      )
      : phaseThreeRan ? assertWholeTableMutationAccounting(
        phaseThreeDatabaseBaseline.domain_tables,
        finalDatabase.domain_tables,
        phaseThreeMutationContract.allowedTables,
        phaseThreeMutationContract.accounting,
      )
      : phaseTwoWholeTableMutationAccounting || assertWholeTableMutationAccounting(
        fixture.database_snapshot.domain_tables,
        finalDatabase.domain_tables,
        cumulativeSemanticDeltaTables,
        prePhaseThreeAccounting,
      );
    for (const [table, count] of Object.entries(finalDatabase.domain_counts)) {
      if (Object.hasOwn(finalDatabase.domain_tables, table)) {
        assert(finalDatabase.domain_tables[table].count === count,
          `Final whole-table projection count disagreed for ${table}`);
      }
    }
    assert(
      fixture.database_snapshot.auth_state.admin_session_count === 0,
      "Foundation fixture unexpectedly started with an administrator session",
    );
    if (!phaseFiveRan) {
      assert(
        finalDatabase.auth_state.admin_session_count
          === manifest.profiles.filter((profile) => profile.role === "admin").length,
        "Administrator session count did not match browser profiles",
      );
    } else {
      assert(finalDatabase.auth_state.admin_session_count >= 1,
        "Phase 5 removed every administrator session");
    }
    assert(
      finalDatabase.auth_state.invalid_session_count === 0,
      "Foundation login created an invalid session row",
    );
    if (!phaseFiveRan) {
      assert(
        finalDatabase.auth_state.users_expected_digest
          === fixture.database_snapshot.auth_state.users_expected_digest,
        "Browser login changed auth user state beyond expected login and prompt fields",
      );
      assert(
        canonicalJson(fixture.database_snapshot.auth_state.passkey_prompt_dismissed_usernames)
          === canonicalJson([]),
        "Complete journey fixture unexpectedly starts with dismissed passkey prompts",
      );
      const expectedPromptDismissals = [...new Set(manifest.profiles.flatMap((profile) => (
        ["admin", "editor", "viewer"].includes(profile.role)
          ? [fixture.roles[profile.role]] : []
      )))].sort();
      assert(
        canonicalJson(finalDatabase.auth_state.passkey_prompt_dismissed_usernames)
          === canonicalJson(expectedPromptDismissals),
        "Browser journeys did not persist the exact expected passkey prompt dismissals",
      );
    }
    const expectedSessionCounts = expectedSessionUserCounts(
      fixture,
      manifest.profiles,
      phaseOneRan,
    );
    if (!phaseFiveRan) {
      assert(
        JSON.stringify(finalDatabase.auth_state.session_user_counts)
          === JSON.stringify(expectedSessionCounts),
        `Browser login created unexpected user sessions: ${JSON.stringify(finalDatabase.auth_state.session_user_counts)}`,
      );
    }
    if (!phaseNineRan) {
      assert(
        fixture.database_snapshot.auth_state.admin_last_login_at === null
          && finalDatabase.auth_state.admin_last_login_at !== null,
        "Browser login did not persist the expected administrator last-login timestamp",
      );
    }
    assert(
      fixture.database_snapshot.audit_state.total_count === 0,
      "Foundation fixture unexpectedly started with audit events",
    );
    const phaseSixAdditionalLoginCount = phaseSixRan
      ? phaseSixOracleSpec.phase_six.audit_contract.additional_login_count
      : 0;
    assert(
      phaseFiveRan
        ? finalDatabase.audit_state.expected_login_count
          >= manifest.profiles.length + phaseSixAdditionalLoginCount
        : finalDatabase.audit_state.expected_login_count
          === manifest.profiles.length + phaseSixAdditionalLoginCount,
      `Browser journey login audit count was unexpected: ${JSON.stringify(finalDatabase.audit_state)}`,
    );
    if (phaseOneRan) {
      assert(phaseOneDatabase, "Phase 1 database boundary snapshot is missing");
      const phaseOneProfileCount = phaseZeroProfiles.length + phaseOneProfiles.length;
      const initialPhaseOne = fixture.database_snapshot.phase_one_state;
      const finalPhaseOne = phaseOneDatabase.phase_one_state;
      const expectedCountDeltas = {
        app_settings: 1,
        garden_journal_entries: 1,
        garden_journal_entry_plants: 1,
        garden_journal_entry_plots: 1,
        garden_map_object_units: -1,
        garden_map_objects: 0,
        garden_memberships: 4,
        gardens: 3,
        harvest_entries: 1,
        harvest_entry_plants: 1,
        harvest_entry_plots: 1,
        layout_snapshots: 1,
        layout_state: 2,
        plot_ownership: 5,
        plots: 5,
      };
      for (const [table, delta] of Object.entries(expectedCountDeltas)) {
        assert(
          phaseOneDatabase.domain_tables[table].count
            === fixture.database_snapshot.domain_tables[table].count + delta,
          `Phase 1 ${table} count delta was not ${delta}`,
        );
      }
      assertPhaseOneStableDomainProjection(
        initialPhaseOne.stable_domain_projection,
        finalPhaseOne.stable_domain_projection,
      );
      assert(finalPhaseOne.alpha_address === initialPhaseOne.alpha_address, "Garden settings were not restored");
      assert(
        JSON.stringify(finalPhaseOne.alpha_map_object) === JSON.stringify(initialPhaseOne.alpha_map_object),
        "Alpha map object geometry/style was not restored",
      );
      assert(initialPhaseOne.alpha_map_unit?.public_id === fixture.phase_one.map_unit.public_id
        && finalPhaseOne.alpha_map_unit === null,
        "Snapshot/import did not retire exactly the historical Alpha map unit");
      assert(initialPhaseOne.alpha_map_unit_count === 1 && finalPhaseOne.alpha_map_unit_count === 0,
        "Snapshot/import legacy map-unit count was unexpected");
      const expectedCanonicalContainer = fixture.phase_one.canonical_container;
      for (const [boundary, graph] of [
        ["fixture", initialPhaseOne.restore_import_graphs],
        ["final", finalPhaseOne.restore_import_graphs],
      ]) {
        const container = graph.alpha.plots.find(
          (plot) => plot.plot_id === expectedCanonicalContainer.plot_id,
        );
        assert(canonicalJson(container) === canonicalJson(expectedCanonicalContainer),
          `Phase 1 ${boundary} canonical container projection was not preserved`);
      }
      assertExactPhaseOneRestoreImportGraphs(
        initialPhaseOne.restore_import_graphs,
        finalPhaseOne.restore_import_graphs,
        fixture,
      );
      assert(finalPhaseOne.indoor_room_label === initialPhaseOne.indoor_room_label, "Indoor room was not restored");
      const expectedIndoorAssignment = {
        plant_garden_id: fixture.phase_one.indoor.garden_id,
        plant_id: fixture.phase_one.indoor.plant_id,
        plant_owner_username: fixture.phase_one.indoor.owner_username,
        plot_garden_id: fixture.phase_one.indoor.garden_id,
        plot_id: fixture.phase_one.indoor.plot_id,
        plot_owner_username: fixture.phase_one.indoor.owner_username,
        quantity: fixture.phase_one.indoor.quantity,
        room_label: fixture.phase_one.indoor.room_label,
        seen_growing: fixture.phase_one.indoor.seen_growing,
        seen_growing_date: fixture.phase_one.indoor.seen_growing_date,
      };
      assert(
        JSON.stringify(initialPhaseOne.indoor_assignment) === JSON.stringify(expectedIndoorAssignment),
        "Phase 1 fixture indoor assignment ownership is incorrect",
      );
      assert(
        JSON.stringify(finalPhaseOne.indoor_assignment) === JSON.stringify(expectedIndoorAssignment),
        "Phase 1 indoor assignment semantics were not preserved",
      );
      const expectedSeededSavedView = [{
        garden_id: fixture.phase_one.saved_view.garden_id,
        is_preset: false,
        label: fixture.phase_one.saved_view.label,
        owner_username: fixture.phase_one.saved_view.owner_username,
        view_type: fixture.phase_one.saved_view.view_type,
      }];
      assert(
        JSON.stringify(initialPhaseOne.seeded_saved_views) === JSON.stringify(expectedSeededSavedView),
        "Phase 1 fixture saved-view ownership is incorrect",
      );
      assert(
        JSON.stringify(finalPhaseOne.seeded_saved_views) === JSON.stringify(expectedSeededSavedView),
        "Seeded saved-view ownership changed during Phase 1",
      );
      assertNoLifecycleResidue(initialPhaseOne.browser_lifecycle, "Phase 1 fixture");
      assertNoLifecycleResidue(finalPhaseOne.browser_lifecycle, "Phase 1");
      assertNoCrossGardenLinks(initialPhaseOne.cross_garden_links, "Phase 1 fixture");
      assertNoCrossGardenLinks(finalPhaseOne.cross_garden_links, "Phase 1");
      assert(finalPhaseOne.temp_map_object_count === 0, "Temporary map objects remain");
      assert(finalPhaseOne.temp_plant_count === 0, "Temporary plant remains");
      assert(finalPhaseOne.temp_saved_view_count === 0, "Temporary saved view remains");
      assert(finalPhaseOne.harvest_count === initialPhaseOne.harvest_count + 1, "Mobile harvest was not persisted");
      assert(finalPhaseOne.journal_count === initialPhaseOne.journal_count + 1, "Harvest journal was not persisted");
      assert(
        finalPhaseOne.mobile_snapshot_count === initialPhaseOne.mobile_snapshot_count + 1,
        "Mobile snapshot was not persisted",
      );
      assert(initialPhaseOne.mobile_snapshots.length === 0, "Fixture unexpectedly has a mobile snapshot");
      const expectedMobileSnapshotPayload = structuredClone(finalPhaseOne.alpha_snapshot_payload);
      const finalMobileContainerCount = expectedMobileSnapshotPayload.plots.length;
      expectedMobileSnapshotPayload.plots = expectedMobileSnapshotPayload.plots.filter(
        (plot) => plot.display_name !== "Phase 1 Mobile Pot",
      );
      assert(expectedMobileSnapshotPayload.plots.length === finalMobileContainerCount - 1,
        "Final Alpha projection did not contain exactly one post-snapshot mobile container");
      assertExactPhaseOneMobileSnapshot(finalPhaseOne.mobile_snapshots, {
        garden_id: fixture.phase_one.mobile_snapshot.garden_id,
        garden_owner_username: fixture.phase_one.mobile_snapshot.owner_username,
        name: fixture.phase_one.mobile_snapshot.name,
        payload: expectedMobileSnapshotPayload,
      });
      assert(
        canonicalJson(initialPhaseOne.quick_action_records) === canonicalJson({
          harvest_rollups: [], harvests: [], journals: [],
        }),
        "Fixture unexpectedly has retained quick-action records",
      );
      assertExactPhaseOneQuickActionRecords(finalPhaseOne.quick_action_records, fixture);
      const expectedLifecycleAudit = {
        assignment_create_count: 6,
        assignment_delete_count: 4,
        ...Object.fromEntries(
          Object.keys(finalPhaseOne.lifecycle_audit)
            .filter((key) => key.startsWith("nested_unit_"))
            .map((key) => [key, 0]),
        ),
        plant_create_count: 3,
        plant_delete_count: 3,
        plant_update_count: 6,
        saved_view_create_count: 2,
        saved_view_delete_count: 2,
      };
      assert(
        JSON.stringify(finalPhaseOne.lifecycle_audit) === JSON.stringify(expectedLifecycleAudit),
        `Phase 1 plant, saved-view, or canonical-container lifecycle was unexpected: ${JSON.stringify(finalPhaseOne.lifecycle_audit)}`,
      );
      const onboardingGardens = finalPhaseOne.onboarding_gardens.filter(
        (garden) => [
          fixture.phase_one.onboarding.desktop_garden_name,
          fixture.phase_one.onboarding.mobile_garden_name,
        ].includes(garden.name)
          && garden.onboarding_complete,
      );
      assert(onboardingGardens.length === 2, "Desktop/mobile onboarding gardens were not persisted exactly once");
      assert(initialPhaseOne.onboarding_target_gardens.length === 0, "Fixture unexpectedly has onboarding targets");
      assert(
        canonicalJson(initialPhaseOne.onboarding_target_graphs) === canonicalJson({}),
        "Fixture unexpectedly has onboarding target graphs",
      );
      assert(
        canonicalJson(initialPhaseOne.onboarding_default_context) === canonicalJson({
          gardens: [], memberships: [],
        }),
        "Fixture unexpectedly has an onboarding default context",
      );
      assertExactPhaseOneOnboardingOwnership(finalPhaseOne.onboarding_target_gardens, {
        [fixture.phase_one.onboarding.desktop_garden_name]: {
          address: fixture.phase_one.onboarding.address,
          grid_cols: fixture.phase_one.onboarding.grid_cols,
          grid_rows: fixture.phase_one.onboarding.grid_rows,
          latitude: fixture.phase_one.onboarding.latitude,
          layout: fixture.phase_one.onboarding.house,
          longitude: fixture.phase_one.onboarding.longitude,
          owner_username: fixture.phase_one.onboarding.desktop_username,
        },
        [fixture.phase_one.onboarding.mobile_garden_name]: {
          address: fixture.phase_one.onboarding.address,
          grid_cols: fixture.phase_one.onboarding.grid_cols,
          grid_rows: fixture.phase_one.onboarding.grid_rows,
          latitude: fixture.phase_one.onboarding.latitude,
          layout: fixture.phase_one.onboarding.house,
          longitude: fixture.phase_one.onboarding.longitude,
          owner_username: fixture.phase_one.onboarding.mobile_username,
        },
      });
      assertExactPhaseOneOnboardingGraphs(finalPhaseOne.onboarding_target_graphs, {
        [fixture.phase_one.onboarding.desktop_garden_name]: {
          address: fixture.phase_one.onboarding.address,
          grid_cols: fixture.phase_one.onboarding.grid_cols,
          grid_rows: fixture.phase_one.onboarding.grid_rows,
          latitude: fixture.phase_one.onboarding.latitude,
          layout: fixture.phase_one.onboarding.house,
          longitude: fixture.phase_one.onboarding.longitude,
          onboarding_complete: true,
          owner_username: fixture.phase_one.onboarding.desktop_username,
          slug: fixture.phase_one.onboarding.desktop_garden_slug,
        },
        [fixture.phase_one.onboarding.mobile_garden_name]: {
          address: fixture.phase_one.onboarding.address,
          grid_cols: fixture.phase_one.onboarding.grid_cols,
          grid_rows: fixture.phase_one.onboarding.grid_rows,
          latitude: fixture.phase_one.onboarding.latitude,
          layout: fixture.phase_one.onboarding.house,
          longitude: fixture.phase_one.onboarding.longitude,
          onboarding_complete: true,
          owner_username: fixture.phase_one.onboarding.mobile_username,
          slug: fixture.phase_one.onboarding.mobile_garden_slug,
        },
      });
      assertExactPhaseOneOnboardingDefaultContext(
        finalPhaseOne.onboarding_default_context,
        fixture,
      );
      assert(
        finalPhaseOne.onboarding_gardens.length === initialPhaseOne.onboarding_gardens.length + 4,
        "Onboarding did not create the expected visible gardens and legacy default contexts",
      );
      phaseOneAuditEvidence = assertPhaseOneAuditContract(
        phaseOneDatabase.audit_state,
        phaseOneProfileCount,
      );
      assert(
        phaseOneDatabase.phase_one_state.mobile_snapshot_count
          === fixture.database_snapshot.phase_one_state.mobile_snapshot_count + 1,
        "Phase 1 mobile action did not create exactly one snapshot",
      );
      assert(
        phaseOneDatabase.audit_state.expected_phase_one_snapshot_count === 2,
        "Phase 1 desktop and mobile snapshots did not create exactly two expected audit events",
      );
    }
    manifest.database = {
      audit_projection: auditManifestProjection(finalDatabase.audit_state),
      auth_expected_writes: {
        admin_last_login_updated: true,
        auth_users_other_fields_unchanged: true,
        passkey_prompt_dismissed_usernames:
          finalDatabase.auth_state.passkey_prompt_dismissed_usernames,
        session_rows_valid: true,
        session_count_after: finalDatabase.auth_state.admin_session_count,
        session_count_before: fixture.database_snapshot.auth_state.admin_session_count,
      },
      audit_expected_writes: {
        flexible_read_event_types: phaseOneAuditEvidence?.flexible_read_event_types ?? 0,
        expected_event_types: phaseOneAuditEvidence?.expected_event_types ?? 0,
        phase_one_contract_enforced: Boolean(phaseOneAuditEvidence),
        login_success_count: finalDatabase.audit_state.expected_login_count,
        phase_one_snapshot_count: finalDatabase.audit_state.expected_phase_one_snapshot_count,
        phase_two_audit_event_count: phaseTwoAuditEvidence?.phase_two_audit_event_count ?? 0,
        phase_two_audit_events_exact: phaseTwoAuditEvidence?.phase_two_audit_events_exact ?? null,
        phase_two_audit_timestamps_frozen:
          phaseTwoAuditEvidence?.phase_two_audit_timestamps_frozen ?? null,
        phase_three_audit_event_count: phaseThreeAuditEvidence?.phase_three_audit_event_count ?? 0,
        phase_three_audit_events_exact: phaseThreeAuditEvidence?.phase_three_audit_events_exact
          ?? null,
        unexpected_count: phaseOneAuditEvidence?.unexpected_count ?? null,
      },
      cluster_fingerprint: crypto
        .createHash("sha256")
        .update(
          `${process.env.GARDENOPS_DISPOSABLE_POSTGRES_SYSTEM_IDENTIFIER}:`
          + process.env.GARDENOPS_DISPOSABLE_POSTGRES_MARKER,
        )
        .digest("hex"),
      semantic_delta_tables: [...cumulativeSemanticDeltaTables].sort(),
      whole_table_mutation_accounting: wholeTableMutationAccounting,
      whole_table_projection_coverage: wholeTableProjectionEvidence,
      whole_table_projections: {
        final: finalDatabase.domain_tables,
        initial: fixture.database_snapshot.domain_tables,
        phase_one_boundary: phaseOneDatabase?.domain_tables ?? null,
        phase_seven_baseline: phaseSevenDatabaseBaseline?.domain_tables ?? null,
        phase_eight_baseline: phaseEightDatabaseBaseline?.domain_tables ?? null,
      },
      domain_counts_unchanged: !phaseOneRan && !phaseTwoRan && !phaseThreeRan
        && !phaseFourRan && !phaseFiveRan && !phaseSixRan && !phaseSevenRan && !phaseEightRan,
      domain_digests_unchanged: !phaseOneRan && !phaseTwoRan && !phaseThreeRan
        && !phaseFourRan && !phaseFiveRan && !phaseSixRan && !phaseSevenRan && !phaseEightRan,
      phase_zero_enforcement: phaseZeroProfileEvidence ? {
        browser_profile_matrix: phaseZeroProfileEvidence.profile_matrix_enforced === true,
        cumulative_before_phase_one: true,
      } : null,
      phase_one_enforcement: phaseOneRan ? {
        assignments_and_lifecycle: true,
        browser_profile_matrix: phaseOneProfileEvidence?.profile_matrix_enforced === true,
        passkey_challenge_projection: phaseOneChallengeEvidence,
        cross_garden_links_absent: true,
        mobile_snapshot_garden_owned: true,
        canonical_container_browser_proof: true,
        onboarding_default_context_exact: true,
        onboarding_generated_plot_ownership_and_layout_graph: true,
        onboarding_grid_location_and_ownership: true,
        quick_action_harvest_journal_links_and_rollup_exact: true,
        restore_import_graph_unchanged: true,
        seeded_plant_and_saved_view_ownership: true,
        snapshot_payload_and_ownership_exact: true,
        phase_one_scoped_state_preserved_after_phase_two: phaseTwoRan
          ? phaseOneStatePreservedAfterPhaseTwo
          : null,
        stable_mutable_domain_rows_unchanged: true,
        targeted_audit_contract: Boolean(phaseOneAuditEvidence),
      } : null,
      phase_one_mobile_snapshot_count: phaseOneDatabase?.phase_one_state.mobile_snapshot_count
        ?? finalDatabase.phase_one_state.mobile_snapshot_count,
      phase_two_enforcement: phaseTwoRan ? {
        ...phaseTwoDatabaseEvidence,
        passkey_challenge_projection: phaseTwoChallengeEvidence,
        ...phaseTwoAuditEvidence,
        browser_profile_matrix: phaseTwoProfileEvidence?.profile_matrix_enforced === true,
        fixture_oracle_binding: fixtureOracleEvidence,
        profile_execution: phaseTwoProfileEvidence,
        read_only_permutation_execution: phaseTwoReadOnlyPermutationEvidence,
        phase_fixture_scope: PHASE === 2 && THROUGH_PHASE === 2
          ? "fresh-fixture-phase-two-only"
          : "fresh-fixture-cumulative-through-phase-two",
        maintenance: phaseTwoMaintenance,
        preference_delivery: phaseTwoPreferenceDelivery,
        preparation: phaseTwoPreparation,
        whole_table_projection_coverage: wholeTableProjectionEvidence,
        whole_table_mutation_accounting: phaseTwoWholeTableMutationAccounting,
      } : null,
      phase_three_enforcement: phaseThreeRan ? {
        ...phaseThreeDatabaseEvidence,
        ...phaseThreeAuditEvidence,
        boundary_validation: phaseThreeBoundaryEvidence,
        browser_profile_matrix: phaseThreeProfileEvidence?.profile_matrix_enforced === true,
        boundaries: phaseThreeBoundaries,
        exact_mutation_rollup_variant: phaseThreeMutationContract.rollupVariant,
        fixture_oracle_binding: phaseThreeFixtureOracleEvidence,
        filesystem: phaseThreeFilesystemEvidence,
        phase_fixture_scope: PHASE === 3 && THROUGH_PHASE === 3
          ? "fresh-fixture-phase-three-only"
          : "fresh-fixture-cumulative-through-phase-three",
        profile_execution: phaseThreeProfileEvidence,
        whole_table_mutation_accounting: wholeTableMutationAccounting,
      } : null,
      phase_four_enforcement: phaseFourRan ? {
        ...phaseFourDatabaseEvidence,
        ...phaseFourAuditEvidence,
        browser_profile_matrix: phaseFourProfileEvidence?.profile_matrix_enforced === true,
        fixture_oracle_binding: phaseFourFixtureOracleEvidence,
        phase_fixture_scope: PHASE === 4 && THROUGH_PHASE === 4
          ? "fresh-fixture-phase-four-only"
          : "fresh-fixture-cumulative-through-phase-four",
        profile_execution: phaseFourProfileEvidence,
        support: phaseFourOracleSpec.phase_four.support,
        whole_table_mutation_accounting: wholeTableMutationAccounting,
      } : null,
      phase_five_enforcement: phaseFiveRan ? {
        ...phaseFiveDatabaseEvidence,
        ...phaseFiveAuditEvidence,
        browser_profile_matrix: phaseFiveProfileEvidence?.profile_matrix_enforced === true,
        fixture_oracle_binding: phaseFiveFixtureOracleEvidence,
        phase_fixture_scope: PHASE === 5 && THROUGH_PHASE === 5
          ? "fresh-fixture-phase-five-only"
          : "fresh-fixture-cumulative-through-phase-five",
        profile_execution: phaseFiveProfileEvidence,
        support: phaseFiveOracleSpec.phase_five.support,
        whole_table_mutation_accounting: wholeTableMutationAccounting,
      } : null,
      phase_six_enforcement: phaseSixRan ? {
        ...phaseSixAuditEvidence,
        ...phaseSixProfileSummary,
        browser_profile_matrix: true,
        fixture_oracle_binding: phaseSixFixtureOracleEvidence,
        phase_fixture_scope: PHASE === 6 && THROUGH_PHASE === 6
          ? "fresh-fixture-phase-six-only"
          : "fresh-fixture-cumulative-through-phase-six",
        support: phaseSixOracleSpec.phase_six.support,
        whole_table_mutation_accounting: wholeTableMutationAccounting,
      } : null,
      phase_seven_enforcement: phaseSevenRan ? {
        ...phaseSevenAuditEvidence,
        ...phaseSevenDatabaseEvidence,
        browser_profile_matrix: phaseSevenProfileEvidence?.profile_matrix_enforced === true,
        fixture_oracle_binding: phaseSevenFixtureOracleEvidence,
        phase_fixture_scope: PHASE === 7 && THROUGH_PHASE === 7
          ? "fresh-fixture-phase-seven-only"
          : "fresh-fixture-cumulative-through-phase-seven",
        profile_execution: phaseSevenProfileEvidence,
        preparation: phaseSevenPreparation,
        support: phaseSevenOracleSpec.phase_seven.support,
        whole_table_mutation_accounting: wholeTableMutationAccounting,
      } : null,
      phase_eight_enforcement: phaseEightRan ? {
        ...phaseEightDatabaseEvidence,
        browser_profile_matrix: phaseEightProfileEvidence?.profile_matrix_enforced === true,
        phase_fixture_scope: PHASE === 8 && THROUGH_PHASE === 8
          ? "fresh-fixture-phase-eight-only"
          : "fresh-fixture-cumulative-through-phase-eight",
        profile_execution: phaseEightProfileEvidence,
        screen_reader_boundary: "operator-assisted smoke required before phase closure",
        whole_table_mutation_accounting: wholeTableMutationAccounting,
      } : null,
      phase_boundaries: {
        phase_one_audit_total: phaseOneDatabase?.audit_state.total_count ?? null,
        phase_one_profile_count: phaseOneRan
          ? phaseZeroProfiles.length + phaseOneProfiles.length
          : null,
        phase_two_profile_count: phaseTwoRan ? phaseTwoProfiles.length : null,
        phase_two_read_only_permutation_profile_count: phaseTwoRan
          ? phaseTwoReadOnlyProfiles.length
          : null,
        phase_three_profile_count: phaseThreeRan ? phaseThreeProfiles.length : null,
        phase_four_profile_count: phaseFourRan ? phaseFourProfiles.length : null,
        phase_five_profile_count: phaseFiveRan ? phaseFiveProfiles.length : null,
        phase_six_profile_count: phaseSixRan ? phaseSixProfiles.length : null,
        phase_seven_profile_count: phaseSevenRan ? phaseSevenProfiles.length : null,
        phase_eight_profile_count: phaseEightRan ? phaseEightProfiles.length : null,
      },
      final: finalDatabase.domain_counts,
      initial: fixture.database_snapshot.domain_counts,
    };
    manifest.phase_nine = phaseNineRan ? {
      auth: phaseNineAuthEvidence,
      browser_profiles: phaseNinePerformanceEvidence,
      focus_matrix_profiles: phaseNineFocusMatrixEvidence,
      fixture: phaseNineScaleFixtureEvidence,
      query_evidence: phaseNineQueryEvidence,
      query_plans: phaseNineQueryPlanEvidence,
      real_backend: true,
    } : null;
    manifest.filesystem = filesystemState();
    assert(manifest.filesystem.downloads.empty, "Browser journey wrote download files");
    if (phaseThreeRan) {
      phaseThreeFilesystemEvidence = assertPhaseThreeMediaGraph(
        finalDatabase.phase_three_state,
        manifest.filesystem.media,
      );
      manifest.database.phase_three_enforcement.filesystem = phaseThreeFilesystemEvidence;
    } else {
      assert(manifest.filesystem.media.empty, "Browser journey wrote media files");
    }
    assert(manifest.filesystem.terrain.empty, "Browser journey wrote terrain files");
    manifest.trace_artifacts = assertTraceArtifacts(manifest.profiles);
    manifest.backend_log = backendErrorEvidence(
      undefined,
      phaseFiveRan ? phaseFiveExpectedBackendErrors(phaseFiveProfiles) : [],
    );
    assertNoUnexpectedBackendErrors(undefined, manifest.backend_log);
    await browser.close();
    browser = null;
    manifest.status = "passed";
    currentStage = "complete";
    stageTimings.start(currentStage);
  } catch (error) {
    thrownError = error;
    stageTimings.finish("interrupted");
    writePrivateFailure(error);
    manifest.status = "failed";
    manifest.failure = safeFailure(error);
    manifest.failure_stage = currentStage;
  } finally {
    stageTimings.start("cleanup-and-evidence");
    if (browser) {
      try {
        await browser.close();
        browser = null;
      } catch (error) {
        manifest.status = "failed";
        manifest.failure = safeFailure(error);
        if (!thrownError) thrownError = error;
      }
    }
    try {
      const finalGit = gitState();
      manifest.git = sourceProvenance(finalGit);
      if (!thrownError) assertSourceRevisionStable(fixture.git, finalGit);
    } catch (error) {
      if (!thrownError) {
        thrownError = error;
        manifest.status = "failed";
        manifest.failure = safeFailure(error);
      }
    }
    try {
      const finalHead = assertExpectedHead();
      manifest.review_gate = {
        expected_head: EXPECTED_HEAD,
        final_head: finalHead,
        verified: true,
      };
    } catch (error) {
      manifest.review_gate = {
        expected_head: EXPECTED_HEAD,
        final_head: null,
        verified: false,
      };
      if (!thrownError) {
        thrownError = error;
        manifest.status = "failed";
        manifest.failure = safeFailure(error);
      }
    }
    manifest.ended_at = new Date().toISOString();
    if (!manifest.filesystem) {
      try {
        manifest.filesystem = filesystemState();
      } catch (error) {
        manifest.filesystem = { error: safeFailure(error) };
      }
    }
    if (!manifest.trace_artifacts && manifest.profiles.length > 0) {
      try {
        manifest.trace_artifacts = assertTraceArtifacts(manifest.profiles);
      } catch (error) {
        manifest.trace_artifacts = [];
        if (!thrownError) {
          thrownError = error;
          manifest.status = "failed";
          manifest.failure = safeFailure(error);
        }
      }
    }
    try {
      manifest = writeManifestAtomic(manifest);
      stageTimings.finish(thrownError ? "interrupted" : "finished");
    } catch (error) {
      stageTimings.finish("interrupted");
      throw error;
    }
  }
  if (thrownError) throw thrownError;
  process.stdout.write(`${JSON.stringify(manifest)}\n`);
}

if (require.main === module) {
  main().catch((error) => {
    process.stderr.write(`Complete journey E2E failed: ${safeFailure(error)}\n`);
    process.exitCode = 1;
  });
}

module.exports = {
  assertExactPhaseOneOnboardingOwnership,
  assertExactPhaseOneOnboardingGraphs,
  assertExactPhaseOneOnboardingDefaultContext,
  assertExactPhaseOneQuickActionRecords,
  assertExactPhaseOneMobileSnapshot,
  assertExactPhaseOneRestoreImportGraphs,
  assertPhaseOneStatePreservedAfterPhaseTwo,
  assertPhaseOneStableDomainProjection,
  assertNoCrossGardenLinks,
  assertNoLifecycleResidue,
  assertNoUnexpectedBackendErrors,
  assertPhaseZeroProfileEvidence,
  assertPhaseOneAuditContract,
  assertPhaseOneChallengeProjection,
  assertPhaseOneProfileEvidence,
  assertPhaseOneExactSideEffects,
  assertPhaseThreeBoundaryEvidence,
  assertPhaseThreeProviderUsage,
  assertPhaseFourAuditEvents,
  assertPhaseFourDatabaseState,
  assertPhaseFourFixtureOracleBinding,
  assertPhaseFourProfileEvidence,
  assertPhaseFiveAuditEvents,
  assertPhaseFiveChallengeProjection,
  assertPhaseFiveDatabaseState,
  assertPhaseFiveExactAuthState,
  assertPhaseFiveFixtureOracleBinding,
  assertPhaseFiveProfileEvidence,
  assertPhaseSixFixtureOracleBinding,
  assertPhaseSixAuditEvents,
  assertPhaseSevenAuditEvents,
  assertPhaseSixProfileEvidence,
  assertPhaseSevenDatabaseState,
  assertPhaseSevenFixtureOracleBinding,
  assertPhaseSevenProfileEvidence,
  assertPhaseTwoAuditEvents,
  assertPhaseTwoBrowserMutationMultiset,
  assertPhaseTwoCalendarLifecycleEvidence,
  assertPhaseTwoDatabaseState,
  assertPhaseTwoMaintenanceLogicalRows,
  assertPhaseTwoMapFirstGeometry,
  assertPhaseTwoOfflineOperationReplay,
  assertPhaseTwoPersonalNotificationPreferencePersistence,
  assertPhaseTwoMaintenanceSpec,
  assertPhaseTwoScopedMutableRows,
  assertPhaseTwoTaskActionRevisionSequence,
  assertExpectedMaintenanceMutations,
  exactMaintenanceNotification,
  assertPhaseTwoProfileEvidence,
  assertPhaseTwoProfileOrder,
  assertPhaseTwoReadOnlyPermutationEvidence,
  assertNoResponseMocks,
  assertNoNodeRequestClients,
  assertTraceArtifacts,
  assertPageStructure,
  assertSourceRevisionStable,
  assertExpectedHead,
  assertFixtureOracleBinding,
  backendErrorEvidence,
  expectedPhaseOneRestoreGraphsAfterPhaseTwo,
  expectedPhaseOneStableDomainProjectionAfterPhaseTwo,
  expectedPhaseTwoMaintenanceNotification,
  expectedPhaseTwoUpdatedTaskIdentityDigests,
  expectedSessionUserCounts,
  gitState,
  isSafeManifestRequestPath,
  isSafeRequestId,
  isPhaseTwoAuditPath,
  isPhaseTwoReadOnlyProbeMutation,
  isPhaseNineReadOnlyQueryRequest,
  phaseTwoBrowserMutationRecords,
  phaseTwoTaskNotificationClearReasons,
  phaseOneAuditExpectedEvents,
  phaseSelected,
  safeUtcTimestamp,
  safeFailure,
  sanitizeManifestEvidence,
  sanitizeDatabaseEvidence,
  canonicalProjectionDigests,
  auditManifestProjection,
  assertWholeTableProjectionCoverage,
  assertWholeTableMutationAccounting,
  stableRowIdentityDelta,
  evidenceBinding,
  isElfExecutable,
  normalizedNodeDependencyTree,
  normalizePhaseThreeMutationPath,
  resolveChromiumExecutable,
  settledDatabaseSnapshot,
  sourceProvenance,
  phaseTwoOracle,
  assertExpiredPasskeyChallengeCleanup,
  assertPhaseThreeExpiryCleanup,
  phaseThreeExactMutationContract,
  phaseThreeOracle,
  phaseFourOracle,
  phaseFiveOracle,
  phaseSixOracle,
  phaseSevenOracle,
  assertPhaseEightDatabaseState,
  assertPhaseEightNotificationClear,
  assertPhaseEightWholeTableMutationAccounting,
  assertPhaseEightProfileEvidence,
  writeManifestAtomic,
  runPhaseTwoReadOnlyPermutation,
};
