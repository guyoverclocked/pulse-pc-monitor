#!/bin/bash
set -eu
python agent.py --local &
server=$!
trap 'kill "$server" 2>/dev/null || true' EXIT
sleep 2
python test_mobile.py
python test_dashboard.py
python test_load.py
python test_recovery.py
