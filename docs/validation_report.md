# Sprint Upgrade: Autonomous Scientific Breakthrough Mode

## What changed
- Added dedicated **breakthrough ledger** (`breakthrough-ledger.jsonl`) for automatically captured validated discoveries.
- Discovery events now include:
  - `discovery_id` (UUID),
  - `status` (`candidate`, `under_validation`, `validated`, `rejected`),
  - `scores` and `breakthrough_candidate` flag.
- When a discovery reaches `validated` status, it is automatically appended to the breakthrough ledger.
- UI now includes a **Breakthroughs** tab with validated discoveries table and JSON export.
- Added test coverage for validated-breakthrough auto-append behavior.

## Why this matters
This upgrades the system from hypothesis generation into an explicit autonomous pipeline that tracks and extracts validated breakthrough candidates as first-class artifacts.

## Run
```bash
python tests_autonomy.py
streamlit run ui.py

# one-off cycle
python autonomy_control.py once

# 24/7 loop
python autonomy_control.py start --fast
python autonomy_control.py status
python autonomy_control.py stop
```


## Mobile day workflow (утром -> вечером)
```bash
# morning (from phone terminal/ssh)
python autonomy_control.py start --fast --workday-hours 10

# evening
python autonomy_control.py report --hours 12
python autonomy_control.py status
```
