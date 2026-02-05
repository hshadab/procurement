#!/usr/bin/env bash
# Initialize (or reset) the procurement SQLite database with seed data.
# Run from the project root: ./scripts/init_db.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_ROOT"

echo "Initializing procurement database..."
python3 -c "
from python.db import init_db
from python.config import DB_PATH
import os
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
init_db(DB_PATH)
print(f'Database path: {DB_PATH}')
"
echo "Done."
