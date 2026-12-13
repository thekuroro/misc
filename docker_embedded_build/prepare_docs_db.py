#!/usr/bin/env python3
"""Pre-download the STM32 docs ChromaDB during the Docker image build.

Run with the image's MCP venv python. Exits non-zero if the database could
not be prepared, failing the build loudly instead of shipping a broken MCP.
"""

import sys

from mcp_server.config import settings
from mcp_server.database_manager import DatabaseManager


def main() -> int:
    dm = DatabaseManager(
        db_path=settings.CHROMA_DB_PATH,
        markdowns_path=settings.RAW_DOCS_DIR,
    )
    info = dm.ensure_database()
    print(
        f"STM32 docs DB: chunks={info.chunk_count} "
        f"source={info.source} version={info.version} path={info.path}"
    )
    if not (info.exists and info.chunk_count > 0):
        print("ERROR: failed to prepare the STM32 docs database", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
