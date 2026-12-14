# ZIM Knowledge Router

Offline semantic index, hybrid FTS5 + dense vector search engine, and cross-archive pointer graph across **40 ZIM archives** (`/mnt/hdd2/kiwix/data`), built on Ubuntu + RTX 4060 (`JELLY-DOCKER`).

## Current Index & Graph Metrics
- **Database File:** `/mnt/hdd2/kiwix/router_db/zim_intel.db` (**24.68 GB** SQLite WAL + FTS5 + `float32` BLOB embeddings)
- **Completed ZIMs:** **40 archives** (~2.83M total nodes: **1,827,306** core technical/reference/Q&A nodes + **1,002,980** `wikipedia_en_all_maxi_2026-08` nodes, plus custom-compiled Ubuntu 26.04 Desktop Help and KDE Plasma 6 Docs)
- **Cross-ZIM Semantic Graph (`cross_bridges`):** **3,509,941** pre-computed semantic links (`>= 0.79` cosine similarity) linking related articles across separate ZIM archives

## Storage & Logs
- **Original ZIMs (Strictly Read-Only):** `/mnt/hdd2/kiwix/data/*.zim`
- **Single-File SQLite DB:** `/mnt/hdd2/kiwix/router_db/zim_intel.db` (symlinked at `data/db/zim_intel.db`)
- **Service & Pipeline Logs:** `~/projects/logs/zim-router.log` and `~/projects/logs/zim-bridges.log`

## Pipelines
1. `pipelines/00_status.py` — Read-only progress & disk usage inspector.
2. `pipelines/01_index_zims.py` — Low-priority RTX 4060 background indexer (`BAAI/bge-small-en-v1.5`, `fp16` inference).
3. `pipelines/02_mine_bridges.py` — Streaming `float16` GPU cross-ZIM semantic linker (`BATCH = 128`, ~2.38 GiB VRAM footprint).
4. `pipelines/03_query_router.py` — Two-stage hybrid query router (query-order pairwise BM25 FTS5 retrieval -> dense cosine re-ranking -> `cross_bridges` graph expansion).

## Sample Query Output
```bash
/home/jelly/face-gpu-venv/bin/python pipelines/03_query_router.py "kde plasma wayland window rules"
```

```json
[
  {
    "score": 0.826,
    "zim": "askubuntu.com",
    "title": "Screen Sharing in Plasma 6 & Wayland on 22.04",
    "url": "http://192.168.1.214:8086/content/askubuntu.com_en_all_2026-10/questions/1525732/screen-sharing-in-plasma-6-wayland-on-22-04",
    "bridges": [
      {
        "zim": "superuser.com",
        "title": "How can I enable Wayland's autorotation in Plasma 6?",
        "url": "http://192.168.1.214:8086/content/superuser.com_en_all_2026-10/questions/1836313/how-can-i-enable-wayland-s-autorotation-in-plasma-6"
      },
      {
        "zim": "https://stackexchange.com",
        "title": "What Linux distributions use KDE Plasma on an Ubuntu base beside Kubuntu and Neon?",
        "url": "http://192.168.1.214:8086/content/https://stackexchange.com_en_all_2026-10/questions/78487/what-linux-distributions-use-kde-plasma-on-an-ubuntu-base-beside-kubuntu-and-n"
      }
    ]
  }
]
```

## Engineering Notes & Tuning Lessons
- **VRAM-Safe Bridge Mining (`02_mine_bridges.py`):** Streaming SQLite rows into a pre-allocated `np.float16` array before moving to CUDA (`torch.float16`) with `BATCH = 128` keeps peak system RAM at ~740 MB RSS and GPU VRAM at ~2.38 GiB, allowing bridge mining across 1.83M core nodes (~3.3 trillion dot products) to finish in ~19 minutes alongside active `llama-server` and `uvicorn` workloads.
- **HDD2 FTS5 & Index Performance (`03_query_router.py`):** On a 24.68 GB SQLite database stored on spinning disk, running `ORDER BY bm25(nodes_fts)` on broad single-word `OR` queries stalls on large posting lists. Preserving query token order and running strict multi-term `AND` + pairwise `AND` intersections with `ORDER BY bm25(nodes_fts)` before falling back to an unranked `OR` keeps warm query latency around **0.2s–3.6s**.
- **Custom ZIM Generation:** See `docs/custom-zims.md` for compiling local Ubuntu Mallard (`yelp-build`) and KDE DocBook (`meinproc6`) manuals into `.zim` archives with `zimwriterfs`.
- **Next Milestone (`src/`):** Wrap `route_query()` in a persistent FastAPI / MCP server that keeps `BAAI/bge-small-en-v1.5` warm in memory and fetches stripped HTML article content from `http://192.168.1.214:8086` and `http://192.168.1.214:8087` for local LLM tool calls.

## Service Management
- **Check indexer service:** `systemctl --user status zim-indexer.service`
- **Inspect DB progress:** `/home/jelly/face-gpu-venv/bin/python pipelines/00_status.py`
- **Run a router query:** `/home/jelly/face-gpu-venv/bin/python pipelines/03_query_router.py "<query>"`
