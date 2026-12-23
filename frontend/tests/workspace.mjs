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
    .fill("Who verifies the meter serial number?");
  page.once("dialog", (d) => d.accept());
  await button("Lock test questions").click();
  await button("Generate drafts").waitFor();
  await screenshot("studio");
  await button("Generate drafts").click();
  await button("Approve").click();
  await button("Configure run").click();
  await page.getByRole("checkbox").check();
  await button("Queue handoff").click();
  await button("Download snapshot").waitFor();
  await page.waitForTimeout(300);
  await screenshot("studio-runs");
  for (const target of ["Download notebook", "Download snapshot"]) {
    const download = page.waitForEvent("download");
    await button(target).click();
    const file = await download;
    const data = JSON.parse(readFileSync(await file.path(), "utf8"));
    if (target === "Download snapshot") {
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
  page.once("dialog", (d) => d.accept());
  await button("Cancel handoff").click();
  await page.getByText("cancelled", { exact: true }).waitFor();
  await page.setViewportSize({ width: 1340, height: 840 });
  await link("Copilot").click();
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
  await page.getByText("Energy monitoring").waitFor();
  await page.waitForTimeout(350);
  await page.getByText("1 / 1", { exact: true }).waitFor();
  await screenshot("dashboard");
  await page.getByText("Energy monitoring").click();
  await page.locator("article").nth(1).waitFor();
  page.once("dialog", (d) => d.accept());
  await button("Delete Energy monitoring").click();
  await page.getByText("No saved chats yet.").waitFor();

  await link("Documents").first().click();
  await page
    .getByLabel("Choose file")
    .setInputFiles({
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
  await button("Close details").click();
  await button("Sign out").click();
  await ready("Welcome back");
  await login("contoso.analyst");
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
