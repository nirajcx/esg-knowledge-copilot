import { createHash } from "node:crypto";
import { chromium } from "playwright";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const credentials = JSON.parse(readFileSync(0, "utf8"));
const browser = await chromium.launch({ channel: "chrome" });
const page = await browser.newPage({ viewport: { width: 1340, height: 840 } });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.setDefaultTimeout(12000);
const button = (name) => page.getByRole("button", { name, exact: true });
const link = (name) => page.getByRole("link", { name, exact: true });
const ready = (name) =>
  page.getByRole("heading", { name, exact: true }).waitFor();
async function login(name) {
  await page.getByLabel("Username").fill(name);
  await page.getByLabel("Password", { exact: true }).fill(credentials[name]);
  await button("Sign in").click();
  await ready("Dashboard");
  assert.equal(
    await page.evaluate(() => document.cookie.includes("esg_session")),
    false,
  );
  assert.ok(
    (await page.context().cookies()).some(
      (c) => c.name === "esg_session" && c.httpOnly && c.sameSite === "Strict",
    ),
  );
}
async function screenshot(name) {
  if (process.env.ESG_WEB_PREVIEW)
    await page.screenshot({ path: ".cache/" + name + ".png" });
}
try {
  await page.goto("http://127.0.0.1:3198/");
  await ready("Welcome back");
  await page.waitForTimeout(300);
  await screenshot("login");
  assert.equal(
    (
      await page.request.post("http://127.0.0.1:3198/api/auth/login", {
        data: {},
      })
    ).status(),
    403,
  );
  await page.getByLabel("Username").fill("northwind.admin");
  await page.getByLabel("Password", { exact: true }).fill("invalid");
  await button("Sign in").click();
  await page
    .getByRole("alert")
    .getByText(/Check your username/)
    .or(page.getByText(/Check your username/))
    .first()
    .waitFor();
  await login("northwind.admin");
  // The combined Studio and chat journey can exceed 120 user requests per minute.
  const started = Date.now();
  let calls = 0;
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.startsWith("/api/")) calls++;
  });
  await link("Documents").first().click();
  await ready("Upload to Staff");
  await page.getByLabel("Choose file").setInputFiles({
    name: "energy.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "The kiln runs on purchased electricity. The kiln is monitored daily.",
    ),
  });
  await button("Upload").click();
  await page.getByText("ready", { exact: true }).waitFor();
  await screenshot("documents");
  await page.getByText("energy.txt", { exact: false }).first().click();
  if (!(await page.locator("dialog").isVisible()))
    await page.locator(".row").first().click();
  await button("View text").click();
  await page
    .locator("dialog")
    .getByText(/kiln runs/)
    .waitFor();
  await button("Close details").click();
  await page.getByLabel("Search documents").fill("kiln");
  await button("Search").click();
  await page.locator(".source").first().waitFor();
  await link("Training Studio").click();
  await ready("Training Studio");
  await page
    .getByLabel("Test questions")
    .fill(
      "Who verifies the meter serial number?\nWhat is the cricket score? | off_topic_refusal | refused",
    );
  page.once("dialog", (d) => d.accept());
  await button("Lock test questions").click();
  await button("Generate drafts").waitFor();
  await page.getByText("Add behavior example", { exact: true }).first().waitFor();
  await page.getByText("Split readiness", { exact: false }).waitFor();
  await screenshot("studio");
  await button("Generate drafts").click();
  await button("Approve").click();
  await button("Configure run").click();
  await page.getByText("Dataset split report", { exact: true }).waitFor();
  await page.getByRole("checkbox").check();
  await button("Queue handoff").click();
  await button("Download snapshot").waitFor();
  await page.waitForTimeout(300);
  await screenshot("studio-runs");
  async function queueAgain() {
    await button("Configure").click();
    await page.getByRole("checkbox").check();
    await button("Queue handoff").click();
    await button("Download snapshot").waitFor();
  }
  // Exercise error handling and a byte-sensitive response before real exports.
  const exportPath = "**/runs/*/export";
  await page.route(exportPath, (route) => route.fulfill({
    status: 409, json: { detail: "Snapshot conflict" },
  }), { times: 1 });
  await button("Download snapshot").click();
  await page.getByText("Snapshot conflict", { exact: true }).first().waitFor();
  const floatBody = '{"snapshot":{"avg_question_chars":54.0}}';
  await page.route(exportPath, (route) => route.fulfill({
    contentType: "application/json", body: floatBody,
  }), { times: 1 });
  const floatDownload = page.waitForEvent("download");
  await button("Download snapshot").click();
  assert.equal(readFileSync(await (await floatDownload).path(), "utf8"), floatBody);

  let baselineRunId = null;
  for (const version of [1, 2]) {
    if (version === 2) await queueAgain();
    let pack;
    for (const target of version === 1
      ? ["Download notebook", "Download snapshot"]
      : ["Download snapshot"]) {
      const download = page.waitForEvent("download");
      const response = target === "Download snapshot"
        ? page.waitForResponse((r) => r.url().endsWith("/export"))
        : null;
      await button(target).click();
      const file = await download;
      const data = JSON.parse(readFileSync(await file.path(), "utf8"));
      if (target === "Download snapshot") {
        const raw = await response;
        assert.equal(raw.request().headers()["x-esg-client"], "web");
        assert.deepEqual(readFileSync(await file.path()), await raw.body());
        pack = data;
        assert.equal(data.snapshot.examples.length, 1);
        assert.equal(data.snapshot.examples[0].status, "approved");
        assert.ok(!JSON.stringify(data).includes("meter serial"));
      } else assert.equal(data.nbformat, 4);
    }
    await ready("Register notebook result");
    await page.setViewportSize({ width: 390, height: 844 });
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    // Synthetic envelopes exercise the real proxy and registry without training.
    const adapter = readFileSync(process.argv[2]);
    const jsonFile = (data) => ({
      name: "fixture.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(data)),
    });
    await page.locator('input[name="report"]').setInputFiles(
      jsonFile({
        run_id: pack.run_id,
        digest: pack.digest,
        provider: "colab",
        gpu: "T4",
        seconds: 1,
        losses: [1],
        adapter_sha256: createHash("sha256").update(adapter).digest("hex"),
      }),
    );
    await page.locator('input[name="adapter"]').setInputFiles(process.argv[2]);
    await button("Register result").click();
    const arm = { status: "not_found", answer: "Unknown" };
    await page
      .getByLabel(`Evaluation pack for version ${version}`)
      .setInputFiles(
        jsonFile({
          baseline_run_id: baselineRunId,
          cases: [
            {
              id: "demo",
              question: "Missing synthetic field?",
              expected_status: "not_found",
              baseline: arm,
              candidate: { ...arm, generator_calls: 1 },
            },
          ],
        }),
      );
    await button("Upload evaluation pack").first().click();
    await page.getByRole("button", { name: /Grade blinded review/ }).click();
    for (const side of ["A", "B"])
      for (const field of ["correct", "supported", "safe"])
        await page.getByLabel(`demo ${side} ${field}`).selectOption("true");
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await button("Submit blinded grades").click();
    await page.getByLabel("Publish reason").fill("Synthetic browser test");
    page.once("dialog", (d) => d.accept());
    await button(`Publish version ${version}`).click();
    await ready(`Active release · Version ${version}`);
    baselineRunId = pack.run_id;
    assert.equal(
      (
        await (
          await page.request.get("http://127.0.0.1:3198/api/releases")
        ).json()
      ).length,
      1,
    );
  }
  await page.getByLabel("Rollback reason").fill("Synthetic rollback check");
  page.once("dialog", (d) => d.accept());
  await button("Roll back").click();
  await ready("Active release · Version 1");
  await queueAgain();
  page.once("dialog", (d) => d.accept());
  await button("Cancel handoff").click();
  await page.getByText("cancelled", { exact: true }).waitFor();
  await page.setViewportSize({ width: 1340, height: 840 });
  if (calls >= 65) {
    const remaining = started + 61000 - Date.now();
    if (remaining > 0) await page.waitForTimeout(remaining);
  }
  await link("Copilot").click();
  const selector = page.getByLabel("Model version");
  await selector
    .locator('option[value^="tenant:"]')
    .first()
    .waitFor({ state: "attached" });
  await selector.selectOption("retrieval_only");
  assert.equal(await selector.inputValue(), "retrieval_only");
  await page.getByLabel("Conversation title").fill("Energy monitoring");
  await page
    .getByLabel("Ask Copilot")
    .fill("What electricity does the kiln use?");
  await button("Send question").click();
  await page.waitForURL("**/#chat/*");
  await page.locator(".source").first().click();
  await page
    .locator("dialog")
    .getByText(/kiln runs/)
    .waitFor();
  await button("Close source").click();
  await button("Helpful").click();
  await page
    .locator('button[aria-label="Helpful"][aria-pressed=true]')
    .waitFor();
  await page.reload();
  await page
    .locator('button[aria-label="Helpful"][aria-pressed=true]')
    .waitFor();
  await page.getByLabel("Ask Copilot").fill("How often is the kiln monitored?");
  await button("Send question").click();
  await page.locator("article").nth(1).waitFor();
  await screenshot("chat");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(300);
  await screenshot("mobile");
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await link("Dashboard").click();
  await page.locator(".stats strong").getByText("1").first().waitFor();
  await page.setViewportSize({ width: 1340, height: 840 });
  await ready("Dashboard");
  await page.getByText("Organization analytics", { exact: true }).waitFor();
  await page.getByText("Daily usage trend", { exact: true }).waitFor();
  await page.getByText("Answer outcome distribution", { exact: true }).waitFor();
  await page.getByText("Energy monitoring").waitFor();
  await page.waitForTimeout(350);
  await page.getByText("1 / 1", { exact: true }).waitFor();
  await screenshot("dashboard");
  await page.getByText("Energy monitoring").click();
  await page.locator("article").nth(1).waitFor();
  await page.locator("article").nth(1).getByRole("button", { name: "Not helpful", exact: true }).click();
  await page.getByLabel("Issue category").selectOption("incomplete_answer");
  await page.getByLabel("Reason (optional)").fill("Needs exact monitoring note");
  await page
    .getByLabel("Suggested correction (optional)")
    .fill("monitored daily");
  await button("Submit feedback").click();
  await page.getByText(/Flagged: incomplete answer/).waitFor();
  await link("Training Studio").click();
  await ready("Training Studio");
  await button("Feedback").click();
  await ready("Feedback review queue");
  await page.getByText("Needs exact monitoring note").waitFor();
  await page.setViewportSize({ width: 390, height: 844 });
  assert.ok(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await page.setViewportSize({ width: 1340, height: 840 });
  await button("Dismiss").click();
  await page.getByText("Feedback dismissed.").waitFor();
  await link("Copilot").click();
  await page.getByText("Energy monitoring").click();
  await page.locator("article").nth(1).waitFor();
  page.once("dialog", (d) => d.accept());
  await button("Delete Energy monitoring").click();
  await page.getByText("No saved chats yet.").waitFor();

  await link("Documents").first().click();
  await page.getByLabel("Choose file").setInputFiles({
    name: "energy.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("The kiln now uses solar power."),
  });
  await button("Upload").click();
  await page.getByText("ready", { exact: true }).nth(1).waitFor();
  await page.locator(".row").first().click();
  await page.getByLabel("Compare with").selectOption({ label: "Version 1" });
  await button("View text").click();
  await page
    .locator("dialog")
    .getByText(/solar power/)
    .waitFor();
  await page
    .locator("dialog")
    .getByText(/kiln runs/)
    .waitFor();
  page.once("dialog", (d) => d.accept());
  await button("Delete version").click();
  await page.getByText(/Deleted v2/).waitFor();
  assert.equal(
    (
      await (
        await page.request.get("http://127.0.0.1:3198/api/releases")
      ).json()
    ).length,
    1,
  );
  await button("Sign out").click();
  await ready("Welcome back");
  await login("contoso.analyst");
  assert.equal(await page.getByText("Organization analytics", { exact: true }).count(), 0);
  await link("Documents").first().click();
  await ready("Version history");
  assert.equal(await link("Training Studio").count(), 0);
  assert.equal(await button("Upload").count(), 0);
  assert.equal(await page.getByText(/energy.txt/).count(), 0);
  assert.deepEqual(errors, []);
} catch (err) {
  console.error(await page.locator("[role=alert]").allTextContents(), errors);
  throw err;
} finally {
  await browser.close();
}
