import sys, os, json, re, time, sqlite3
from datetime import datetime
import numpy as np
from sentence_transformers import SentenceTransformer

_t_boot = time.perf_counter()
os.environ["HF_HUB_OFFLINE"] = "1"
DB_PATH = "/mnt/hdd2/kiwix/router_db/zim_intel.db"

STOPWORDS = {
    "how", "what", "why", "when", "where", "who", "which", "the", "and",
    "for", "with", "from", "into", "that", "this", "can", "does", "use", "using",
    "are", "you", "causing", "caused", "cause", "getting", "making", "having", "about", "without", "within", "all", "find", "list", "get", "show", "need", "want"
}

model = SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu", local_files_only=True)
_t_model = time.perf_counter() - _t_boot

def format_zim_name(slug):
    clean = re.sub(r"_\d{4}-\d{2}$", "", slug)
    clean = clean.replace("_en_all_maxi", "").replace("_en_all", "").replace("_en_", ":")
    return clean

GENERAL_PREFIXES = ("gardenology", "foss.cooking", "gutenberg_", "dandwiki", "blender.stackexchange", "anime.stackexchange")

KIWIX_HOST = os.getenv("KIWIX_HOST", "192.168.1.214")

def build_url(slug, path):
    port = 8087 if slug.startswith(GENERAL_PREFIXES) else 8086
    return f"http://{KIWIX_HOST}:{port}/content/{slug}/{path}"

def route_query(query, top_k=5, pool_size=250):
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.execute("PRAGMA journal_mode=WAL;")
    c = conn.cursor()

    tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9_]+", query) if len(t) >= 2 and t.lower() not in STOPWORDS]
    # Prioritize rarer/longer terms while keeping short technical acronyms like wifi/gpu/ssh
    specific = list(dict.fromkeys(tokens))[:6]

    rows = []
    seen = set()

    def fetch_fts(fts_expr, rank=True, limit=pool_size):
        order_clause = "ORDER BY bm25(nodes_fts)" if rank else ""
        res = c.execute(f"""
            SELECT n.id, n.zim_slug, n.path, n.title, n.shorthand, n.embedding
            FROM nodes_fts f JOIN nodes n ON f.rowid = n.id
            WHERE nodes_fts MATCH ?
            {order_clause}
            LIMIT ?
        """, (fts_expr, limit)).fetchall()
        for r in res:
            if r[0] not in seen:
                seen.add(r[0])
                rows.append(r)

    if len(specific) >= 4:
        fetch_fts(" AND ".join(f'"{t}"' for t in specific[:4]), rank=True)
    if len(rows) < 15 and len(specific) >= 3:
        fetch_fts(" AND ".join(f'"{t}"' for t in specific[:3]), rank=True)

    # Try pairwise ANDs across top 4 terms (fast on HDD, catches multi-concept overlap)
    if len(rows) < 40 and len(specific) >= 2:
        for i in range(min(3, len(specific))):
            for j in range(i + 1, min(4, len(specific))):
                if len(rows) >= pool_size:
                    break
                fetch_fts(f'"{specific[i]}" AND "{specific[j]}"', rank=True, limit=80)

    # Fast fallback on top 3 rarest terms without full-table BM25 sort
    if len(rows) < 25 and specific:
        fetch_fts(" OR ".join(f'"{t}"' for t in specific[:3]), rank=False, limit=pool_size)

    if not rows:
        return []

    q_vec = model.encode([query], normalize_embeddings=True)[0].astype(np.float32)
    mat = np.vstack([np.frombuffer(r[5], dtype=np.float32) for r in rows])
    scores = mat @ q_vec
    top_idx = np.argsort(scores)[::-1][:top_k * 3]

    results = []
    for idx in top_idx:
        if len(results) >= top_k:
            break
        nid, slug, path, title, shorthand, _ = rows[idx]
        if "questions_page=" in path:
            continue
        if title.strip().lower() == "index" and "/" in path:
            title = path.rsplit("/", 2)[-2].replace("-", " ").title()
        if "questions_page=" in path:
            continue
        if title.strip().lower() == "index" and "/" in path:
            title = path.rsplit("/", 2)[-2].replace("-", " ").title()
        bridges = c.execute("""
            SELECT n.zim_slug, n.title, n.path, b.score
            FROM cross_bridges b JOIN nodes n ON b.dst_id = n.id
            WHERE b.src_id = ? ORDER BY b.score DESC LIMIT 3
        """, (nid,)).fetchall()

        results.append({
            "score": round(float(scores[idx]), 3),
            "zim": format_zim_name(slug),
            "title": title,
            "url": build_url(slug, path),
            "shorthand": shorthand[:160],
            "bridges": [
                {"zim": format_zim_name(b[0]), "title": b[1], "url": build_url(b[0], b[2])}
                for b in bridges
            ]
        })
    return results

if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "how to optimize pytorch cuda memory on linux"
    t0 = time.perf_counter()
    res = route_query(q)
    dt = time.perf_counter() - t0
    print(json.dumps(res, indent=2))
    bridge_cnt = sum(len(r["bridges"]) for r in res)
    zims_hit = len({r["zim"] for r in res} | {b["zim"] for r in res for b in r["bridges"]})
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(
        f"\n[{ts}] Query: {dt:.2f}s | Model init: {_t_model:.2f}s | Hits: {len(res)} | Bridges: {bridge_cnt} | ZIMs touched: {zims_hit}",
        file=sys.stderr,
    )
