#!/usr/bin/env bash
# Live-run entry point (capstone page, section 2): runs 2 or 3 cases from
# live/cases.json in under 2.5 minutes, at most 20 model calls, prints the run ID and writes traces/<run_id>.jsonl.
set -euo pipefail

# Derive the project root from the script's location
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

# Change to the project root
cd "$PROJECT_ROOT"

# Prepend the project root and its data/ directory to PYTHONPATH only when it is set and non-empty
export PYTHONPATH="$PROJECT_ROOT:$PROJECT_ROOT/data${PYTHONPATH:+:$PYTHONPATH}"

# Ensure Python is installed
if ! command -v python3 &> /dev/null; then
    echo "Error: Python 3 is not installed." >&2
    exit 1
fi

# Run the live run script
python3 live/run_live.py
