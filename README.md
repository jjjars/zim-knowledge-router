# ZIM Knowledge Router

Offline semantic index and cross-archive pointer map across 39 ZIM files (`/mnt/hdd2/kiwix/data`), built on Ubuntu + RTX 4060.

## Storage & Logs
- **Original ZIMs (Strictly Read-Only):** `/mnt/hdd2/kiwix/data/*.zim`
- **Single-File SQLite DB:** `/mnt/hdd2/kiwix/router_db/zim_intel.db` (symlinked at `data/db/zim_intel.db`)
- **Service Log:** `~/projects/logs/zim-router.log`

## Pipelines
1. `pipelines/00_status.py` — Read-only progress & disk usage inspector.
2. `pipelines/01_index_zims.py` — Low-priority RTX 4060 background indexer (`BAAI/bge-small-en-v1.5`).
3. `pipelines/02_mine_bridges.py` — Tiled GPU cross-ZIM semantic linker (`cross_bridges` table).
4. `pipelines/03_query_router.py` — Fast JSON pointer & bridge lookup CLI.

## Service Management
- **Check status:** `systemctl --user status zim-indexer.service`
- **Inspect DB progress:** `/home/jelly/face-gpu-venv/bin/python pipelines/00_status.py`
- **Watch live log:** `tail -f ~/projects/logs/zim-router.log`
