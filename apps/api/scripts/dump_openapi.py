"""Write the OpenAPI document to a file, without running a server.

The frontend's types are generated from this. Before, `npm run api:types`
read an openapi.json that nothing in a fresh checkout produced, so the one
command that keeps the client in step with the API only worked on a machine
that happened to have a stale copy lying around.

    python scripts/dump_openapi.py ../../openapi.json
"""

import json
import sys
from pathlib import Path

from app.main import create_app


def main() -> int:
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "openapi.json")
    spec = create_app().openapi()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{target}: {len(spec['paths'])} paths")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
