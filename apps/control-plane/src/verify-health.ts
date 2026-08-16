import { loadConfig } from "./config.js";
import {
  checkPlatformHealth,
  createInfrastructureProbes,
  invalidConfigurationHealth,
} from "./health.js";

async function main(): Promise<void> {
  let config;
  try {
    config = loadConfig();
  } catch {
    const health = invalidConfigurationHealth();
    process.stdout.write(`${JSON.stringify(health, null, 2)}\n`);
    process.exitCode = 1;
    return;
  }

  const health = await checkPlatformHealth(createInfrastructureProbes(config));
  process.stdout.write(`${JSON.stringify(health, null, 2)}\n`);
  if (health.status !== "ready") {
    process.exitCode = 1;
  }
}

await main();
