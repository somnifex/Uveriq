import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import process from "node:process";

const webRoot = path.resolve(process.argv[2] ?? "apps/web");
const sourceExtensions = new Set([".js", ".jsx", ".mjs", ".ts", ".tsx"]);
const serverOnlyImport = /(?:@pi-rag\/control-plane|(?:^|\/)control-plane(?:\/|$)|server-config)/;
const importSpecifier = /(?:from\s+|import\s*\()\s*["']([^"']+)["']/g;

async function sourceFiles(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const entryPath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await sourceFiles(entryPath)));
    } else if (sourceExtensions.has(path.extname(entry.name))) {
      files.push(entryPath);
    }
  }
  return files;
}

const violations = [];
for (const file of await sourceFiles(webRoot)) {
  const source = await readFile(file, "utf8");
  for (const match of source.matchAll(importSpecifier)) {
    if (serverOnlyImport.test(match[1])) {
      violations.push(`${path.relative(process.cwd(), file)} imports ${match[1]}`);
    }
  }
}

if (violations.length > 0) {
  process.stderr.write(`Frontend server-boundary violations:\n${violations.join("\n")}\n`);
  process.exitCode = 1;
}
