import assert from "node:assert/strict";
import { mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { spawnSync } from "node:child_process";
import path from "node:path";
import test from "node:test";

test("frontend boundary rejects control-plane imports", async () => {
  const testRoot = path.resolve(".runtime/test");
  await mkdir(testRoot, { recursive: true });
  const fixtureRoot = await mkdtemp(path.join(testRoot, "frontend-boundary-"));

  try {
    await writeFile(
      path.join(fixtureRoot, "page.ts"),
      'import { config } from "@uveriq/control-plane/server-config";\nvoid config;\n',
      "utf8",
    );
    const result = spawnSync(
      process.execPath,
      [path.resolve("scripts/check-workspace-boundaries.mjs"), fixtureRoot],
      { encoding: "utf8" },
    );

    assert.equal(result.status, 1);
    assert.match(result.stderr, /Frontend server-boundary violations/);
  } finally {
    await rm(fixtureRoot, { recursive: true, force: true });
  }
});

test("live-model gate is never referenced by default verification", async () => {
  const repoRoot = path.resolve(".");
  const verify = await readFile(path.join(repoRoot, "scripts/verify-project.ps1"), "utf8");
  const packageJson = JSON.parse(
    await readFile(path.join(repoRoot, "package.json"), "utf8"),
  );
  const testScript = String(packageJson.scripts.test ?? "");
  assert.doesNotMatch(verify, /test-live-providers/);
  assert.doesNotMatch(testScript, /test-live-providers/);
  assert.match(verify, /uv run --frozen pytest/);
  assert.match(verify, /pnpm\.ps1/);
});

test("supply-chain gate scripts exist and the license gate is wired", async () => {
  const repoRoot = path.resolve(".");
  const generateSbom = await readFile(path.join(repoRoot, "scripts/generate-sbom.ps1"), "utf8");
  const checkLicenses = await readFile(path.join(repoRoot, "scripts/check-licenses.ps1"), "utf8");
  assert.match(generateSbom, /uveriq\.supply_chain_check/);
  assert.match(checkLicenses, /generate-sbom\.ps1/);
});
