import sys, os, json, re, sqlite3
import numpy as np
from sentence_transformers import SentenceTransformer

os.environ["HF_HUB_OFFLINE"] = "1"
DB_PATH = "/mnt/hdd2/kiwix/router_db/zim_intel.db"

STOPWORDS = {
    "how", "what", "why", "when", "where", "who", "which", "the", "and",
    "for", "with", "from", "into", "that", "this", "can", "does", "use", "using", "are", "you"
}

model = SentenceTransformer("BAAI/bge-small-en-v1.5", device="cpu", local_files_only=True)

def format_zim_name(slug):
    clean = re.sub(r"_\d{4}-\d{2}$", "", slug)
    clean = clean.replace("_en_all_maxi", "").replace("_en_all", "").replace("_en_", ":")
    return clean

GENERAL_PREFIXES = ("gardenology", "foss.cooking", "gutenberg_", "dandwiki", "blender.stackexchange", "anime.stackexchange")

def build_url(slug, path):
    port = 8087 if slug.startswith(GENERAL_PREFIXES) else 8086
    return f"http://localhost:{port}/content/{slug}/{path}"

def route_query(query, top_k=5, pool_size=250):
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    conn.execute("PRAGMA journal_mode=WAL;")
    c = conn.cursor()

    tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9_]+", query) if len(t) > 2 and t.lower() not in STOPWORDS]
    specific = sorted(dict.fromkeys(tokens), key=len, reverse=True)[:5]

    rows = []
    if len(specific) >= 2:
        and_q = " AND ".join(f'"{t}"' for t in specific[:3])
        rows = c.execute("""
            SELECT n.id, n.zim_slug, n.path, n.title, n.shorthand, n.embedding
            FROM nodes_fts f JOIN nodes n ON f.rowid = n.id
            WHERE nodes_fts MATCH ? LIMIT ?
        """, (and_q, pool_size)).fetchall()

    if len(rows) < 25 and specific:
        or_q = " OR ".join(f'"{t}"' for t in specific[:4])
        extra = c.execute("""
            SELECT n.id, n.zim_slug, n.path, n.title, n.shorthand, n.embedding
            FROM nodes_fts f JOIN nodes n ON f.rowid = n.id
            WHERE nodes_fts MATCH ? LIMIT ?
        """, (or_q, pool_size)).fetchall()
        seen = {r[0] for r in rows}
        rows.extend(r for r in extra if r[0] not in seen)

    if not rows:
        return []

    q_vec = model.encode([query], normalize_embeddings=True)[0].astype(np.float32)
    mat = np.vstack([np.frombuffer(r[5], dtype=np.float32) for r in rows])
    scores = mat @ q_vec
    top_idx = np.argsort(scores)[::-1][:top_k]

    results = []
    for idx in top_idx:
        nid, slug, path, title, shorthand, _ = rows[idx]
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
    print(json.dumps(route_query(q), indent=2))
