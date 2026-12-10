import os, glob, sqlite3

ZIM_DIR = "/mnt/hdd2/kiwix/data"
DB_PATH = "/mnt/hdd2/kiwix/router_db/zim_intel.db"

size_gb = os.path.getsize(DB_PATH) / (1024**3)
conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
c = conn.cursor()

indexed = dict(c.execute("SELECT zim_file, COUNT(*) FROM nodes GROUP BY zim_file").fetchall())
total_nodes = sum(indexed.values())
total_bridges = c.execute("SELECT COUNT(*) FROM cross_bridges").fetchone()[0]

all_zims = sorted(os.path.basename(p) for p in glob.glob(os.path.join(ZIM_DIR, "*.zim")))
print(f"DB Size: {size_gb:.2f} GB | Total Nodes: {total_nodes:,} | Cross-Bridges: {total_bridges:,}")
print(f"ZIM Progress: {len(indexed)} / {len(all_zims)} files started\n")

for z in all_zims:
    cnt = indexed.get(z, 0)
    mark = "DONE/ACTIVE" if cnt > 0 else "PENDING"
    print(f"[{mark:11}] {cnt:9,d} | {z}")
