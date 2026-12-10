import os, sqlite3, time
import numpy as np
import torch

DB_PATH = "/mnt/hdd2/kiwix/router_db/zim_intel.db"
device = "cuda" if torch.cuda.is_available() else "cpu"

conn = sqlite3.connect(DB_PATH, timeout=60)
c = conn.cursor()
c.execute("PRAGMA journal_mode=WAL;")
c.execute("""CREATE TABLE IF NOT EXISTS cross_bridges (
    src_id INTEGER,
    dst_id INTEGER,
    src_slug TEXT,
    dst_slug TEXT,
    score REAL,
    PRIMARY KEY (src_id, dst_id)
)""")
conn.commit()

rows = c.execute("""
    SELECT id, zim_slug, embedding FROM nodes
    WHERE zim_slug NOT LIKE 'wikipedia_%'
      AND zim_slug NOT LIKE 'stackoverflow%'
      AND zim_slug NOT LIKE 'gutenberg_%'
""").fetchall()

if len(rows) < 2:
    print("[WAIT] Not enough core nodes yet.")
    exit(0)

ids = [r[0] for r in rows]
slugs = [r[1] for r in rows]
mat = torch.tensor(
    np.vstack([np.frombuffer(r[2], dtype=np.float32) for r in rows]),
    device=device
)

print(f"[BRIDGE] Mining cross-ZIM links across {len(rows):,} core nodes on {device.upper()}...", flush=True)
BATCH = 1024
added = 0
for start in range(0, len(rows), BATCH):
    end = min(start + BATCH, len(rows))
    sims = torch.matmul(mat[start:end], mat.T)
    top_vals, top_idxs = torch.topk(sims, k=min(15, len(rows)), dim=1)
    top_vals = top_vals.cpu().numpy()
    top_idxs = top_idxs.cpu().numpy()

    for i_local in range(end - start):
        i_global = start + i_local
        src_slug = slugs[i_global]
        for val, j in zip(top_vals[i_local], top_idxs[i_local]):
            if slugs[j] != src_slug and val >= 0.79:
                c.execute(
                    "INSERT OR IGNORE INTO cross_bridges VALUES (?,?,?,?,?)",
                    (ids[i_global], ids[j], src_slug, slugs[j], float(round(float(val), 4)))
                )
                added += c.rowcount
    conn.commit()

total_links = c.execute("SELECT COUNT(*) FROM cross_bridges").fetchone()[0]
print(f"[DONE] Added {added:,} new bridges (Total: {total_links:,})", flush=True)
