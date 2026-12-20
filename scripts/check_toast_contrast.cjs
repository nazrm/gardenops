// Run with Node 24 after installing the locked frontend dependencies.
// CHROMIUM_PATH may specify a local Chromium installation.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { createRequire, stripTypeScriptTypes } = require("node:module");

const frontend = path.resolve(__dirname, "../frontend");
const dependency = createRequire(path.join(frontend, "package.json"));
const { chromium } = dependency("playwright-core");
const source = fs.readFileSync(path.join(frontend, "src/components/toast.ts"), "utf8");
const css = fs.readFileSync(path.join(frontend, "src/style.css"), "utf8");
const toast = stripTypeScriptTypes(source);

async function main() {
  const browser = await chromium.launch({
    executablePath: process.env.CHROMIUM_PATH,
    chromiumSandbox: true,
    headless: true,
  });
  const failures = [];
  try {
    for (const theme of ["light", "dark"]) {
      const page = await browser.newPage();
      await page.route("**/*", (request) => request.abort());
      await page.setContent(`<!doctype html><html lang="en" data-theme="${theme}">
        <title>Toast contrast</title><body><main id="app">Test</main></body></html>`);
      await page.addStyleTag({ content: css });
      await page.addScriptTag({ path: dependency.resolve("axe-core/axe.min.js") });
      await page.evaluate(async (source) => {
        const url = URL.createObjectURL(new Blob([source], { type: "text/javascript" }));
        const { showToast } = await import(url);
        URL.revokeObjectURL(url);
        showToast("Notice", "success", { durationMs: 60000 });
        for (const type of ["success", "error"]) {
          showToast(type, type, {
            durationMs: 60000,
            actions: [{ label: "Undo", onClick() {} }],
          });
        }
      }, toast);
      await page.waitForFunction(() => document.querySelectorAll(".toast-visible").length === 3);
      const notices = page.locator(".toast-visible[role=status]");
      assert.equal(await notices.count(), 3);
      const fades = await notices.evaluateAll((items) =>
        items.some((item) => /\b(opacity|all)\b/.test(getComputedStyle(item).transitionProperty)),
      );
      if (fades) failures.push(`${theme} text fades through low-contrast frames`);
      await page.evaluate(() => Promise.all(document.getAnimations().map((a) => a.finished)));
      async function audit(state) {
        const results = await page.evaluate(async () => {
          const report = await window.axe.run(document, {
            runOnly: { type: "rule", values: ["color-contrast"] },
          });
          const all = [...report.passes, ...report.violations, ...report.incomplete];
          const targets = all.flatMap((rule) => rule.nodes.flatMap((node) => node.target));
          const checked = new Set(targets.map((selector) => document.querySelector(selector)));
          const visible = [...document.querySelectorAll(".toast > span, .toast-action")];
          if (visible.length !== 5 || !visible.every((item) => checked.has(item))) {
            return ["missing axe coverage"];
          }
          return [...report.violations, ...report.incomplete].flatMap((rule) =>
            rule.nodes.map((node) => node.target.join(" ")),
          );
        });
        if (results.length) failures.push(`${theme} ${state} ${results.join(", ")}`);
      }
      await audit("default");
      for (const type of ["success", "error"]) {
        const action = page.locator(`.toast-${type} .toast-action`);
        await action.hover();
        await audit(`${type} hover`);
        await page.mouse.move(0, 0);
        await page.keyboard.press("Tab");
        assert.equal(await action.evaluate((item) => item.matches(":focus-visible")), true);
        await audit(`${type} keyboard`);
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
  assert.deepEqual(failures, [], "Toast accessibility failures: " + failures.join("; "));
  console.log("Toast contrast passed in two themes across ten interaction states.");
}

main().catch((error) => {
  console.error(error.message);
  process.exitCode = 1;
});
