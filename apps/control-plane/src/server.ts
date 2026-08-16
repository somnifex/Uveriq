import { buildControlPlane } from "./app.js";
import { loadConfig } from "./config.js";
import { ConsoleLoggerSink, DefaultLogger } from "./logging.js";

const config = loadConfig();
const port = Number(process.env.CONTROL_PLANE_PORT ?? 3001);
if (!Number.isInteger(port) || port < 1 || port > 65_535) {
  throw new Error("CONTROL_PLANE_PORT must be a valid TCP port.");
}
const host = process.env.CONTROL_PLANE_HOST?.trim() || "127.0.0.1";
const logger = new DefaultLogger(new ConsoleLoggerSink(), { service: "control-plane" });
const app = buildControlPlane({ config, logger });

const close = async () => {
  await app.close();
  process.exit(0);
};
process.once("SIGINT", close);
process.once("SIGTERM", close);

await app.listen({ host, port });
