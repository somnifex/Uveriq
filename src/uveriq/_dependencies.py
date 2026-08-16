"""Declared direct dependency versions and licenses.

These are the direct dependencies recorded in ``pyproject.toml`` (Python) and
the workspace ``package.json`` files (Node) with their declared licenses, used
for the supply-chain SBOM and license gate. This avoids network lookups during
default verification. License metadata must be kept in sync with the manifests;
the supply-chain test asserts the gate classifies them correctly without
asserting exact upstream license strings.
"""

from __future__ import annotations

DIRECT_DEPENDENCIES: dict[str, str] = {
    "alembic": "MIT",
    "boto3": "Apache-2.0",
    "docling-slim": "MIT",
    "fastapi": "MIT",
    "psycopg": "LGPL-3.0-only",
    "sqlalchemy": "MIT",
    "uvicorn": "BSD-3-Clause",
}

NODE_DIRECT_DEPENDENCIES: dict[str, str] = {
    "@earendil-works/pi-agent-core": "MIT",
    "@earendil-works/pi-ai": "MIT",
    "@fastify/multipart": "MIT",
    "dotenv": "BSD-2-Clause",
    "fastify": "MIT",
    "pg": "MIT",
    "sharp": "Apache-2.0 AND LGPL-3.0-or-later",
    "typebox": "MIT",
    "zod": "MIT",
    "next": "MIT",
    "react": "MIT",
    "react-dom": "MIT",
    "caniuse-lite": "CC-BY-4.0",
    "eslint": "MIT",
    "typescript": "Apache-2.0",
    "tsx": "MIT",
}

