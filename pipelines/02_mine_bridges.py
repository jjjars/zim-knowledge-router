import sqlite3
import numpy as np
import torch

DB_PATH = "/mnt/hdd2/kiwix/router_db/zim_intel.db"
device = "cuda" if torch.cuda.is_available() else "cpu"
dtype = torch.float16 if device == "cuda" else torch.float32
np_dtype = np.float16 if device == "cuda" else np.float32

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

WHERE_CLAUSE = """
    WHERE zim_slug NOT LIKE 'wikipedia_%'
      AND zim_slug NOT LIKE 'stackoverflow%'
      AND zim_slug NOT LIKE 'gutenberg_%'
"""

total_rows = c.execute(f"SELECT COUNT(*) FROM nodes {WHERE_CLAUSE}").fetchone()[0]
if total_rows < 2:
    print("[WAIT] Not enough core nodes yet.")
    exit(0)

print(f"[LOAD] Streaming {total_rows:,} core nodes into pre-allocated {np_dtype.__name__} buffer...", flush=True)
ids = np.empty(total_rows, dtype=np.int64)
slugs = [None] * total_rows
mat_cpu = np.empty((total_rows, 384), dtype=np_dtype)

cursor = conn.cursor()
cursor.execute(f"SELECT id, zim_slug, embedding FROM nodes {WHERE_CLAUSE}")
for idx, (row_id, slug, emb_blob) in enumerate(cursor):
    ids[idx] = row_id
    slugs[idx] = slug
    mat_cpu[idx] = np.frombuffer(emb_blob, dtype=np.float32).astype(np_dtype)

mat = torch.from_numpy(mat_cpu).to(device)
del mat_cpu

print(f"[BRIDGE] Mining cross-ZIM links across {total_rows:,} core nodes on {device.upper()} ({dtype})...", flush=True)
BATCH = 128
added = 0
for start in range(0, total_rows, BATCH):
    end = min(start + BATCH, total_rows)
    sims = torch.matmul(mat[start:end], mat.T)
    top_vals, top_idxs = torch.topk(sims, k=min(15, total_rows), dim=1)
    top_vals = top_vals.float().cpu().numpy()
    top_idxs = top_idxs.cpu().numpy()

    batch_inserts = []
    for i_local in range(end - start):
        i_global = start + i_local
        src_slug = slugs[i_global]
        src_id = int(ids[i_global])
        for val, j in zip(top_vals[i_local], top_idxs[i_local]):
            if val >= 0.79 and slugs[j] != src_slug:
                batch_inserts.append((src_id, int(ids[j]), src_slug, slugs[j], round(float(val), 4)))

    if batch_inserts:
        c.executemany("INSERT OR IGNORE INTO cross_bridges VALUES (?,?,?,?,?)", batch_inserts)
        added += c.rowcount
    conn.commit()

    if (start // BATCH) % 100 == 0:
        print(f"  -> Processed {end:,} / {total_rows:,} nodes | +{added:,} new bridges", flush=True)

total_links = c.execute("SELECT COUNT(*) FROM cross_bridges").fetchone()[0]
print(f"[DONE] Added {added:,} new bridges (Total: {total_links:,})", flush=True)
