import os, glob, time, sqlite3, re, html
os.environ["OMP_NUM_THREADS"] = "2"
os.environ["MKL_NUM_THREADS"] = "2"
import numpy as np
import torch
from libzim.reader import Archive
from sentence_transformers import SentenceTransformer

ZIM_DIR = "/mnt/hdd2/kiwix/data"
DB_PATH = "/mnt/hdd2/kiwix/router_db/zim_intel.db"
HEAVY_PREFIXES = ("wikipedia_", "stackoverflow.com_", "gutenberg_")
SKIP_PATH_PREFIXES = ("users/", "tags/", "badges/", "search", "questions/tagged/")

TAG_BLOCK_RE = re.compile(r"<(script|style|nav|header|footer)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
SE_PREFIX_RE = re.compile(r"^.*?\s-\s[A-Za-z\s]+Stack (Exchange|Overflow)\s*")
VIEWED_RE = re.compile(r"^.*?Viewed\s+[\d,\.kKmM]+\s+times\s+\d+\s*")

device = "cuda" if torch.cuda.is_available() else "cpu"
print(f"[INIT] Device: {torch.cuda.get_device_name(0) if device == 'cuda' else 'CPU'}", flush=True)
model = SentenceTransformer("BAAI/bge-small-en-v1.5", device=device)
if device == "cuda":
    model.half()

os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

c.execute("PRAGMA journal_mode=WAL;")
c.execute("PRAGMA synchronous=NORMAL;")
c.execute("PRAGMA temp_store=MEMORY;")
c.execute("""CREATE TABLE IF NOT EXISTS nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    zim_slug TEXT,
    zim_file TEXT,
    path TEXT,
    title TEXT,
    shorthand TEXT,
    embedding BLOB,
    UNIQUE(zim_file, path)
)""")
c.execute("CREATE INDEX IF NOT EXISTS idx_nodes_slug ON nodes(zim_slug);")
c.execute("CREATE INDEX IF NOT EXISTS idx_nodes_title ON nodes(title);")
c.execute("CREATE TABLE IF NOT EXISTS completed_zims (zim_file TEXT PRIMARY KEY, completed_at TEXT);")
c.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS nodes_fts USING fts5(
    title, shorthand, content='nodes', content_rowid='id'
);""")
c.execute("""CREATE TRIGGER IF NOT EXISTS nodes_ai AFTER INSERT ON nodes BEGIN
    INSERT INTO nodes_fts(rowid, title, shorthand) VALUES (new.id, new.title, new.shorthand);
END;""")
conn.commit()

def clean_shorthand(html_bytes, title=""):
    raw = html_bytes.decode("utf-8", errors="ignore")
    raw = TAG_BLOCK_RE.sub(" ", raw)
    text = html.unescape(TAG_RE.sub(" ", raw))
    text = WS_RE.sub(" ", text).strip()
    text = SE_PREFIX_RE.sub("", text)
    if title:
        t_low = title.lower()
        t_len = len(title)
        for _ in range(3):
            if text.lower().startswith(t_low):
                text = text[t_len:].lstrip(" -|:")
            else:
                break
    text = VIEWED_RE.sub("", text)
    return text[:300], len(text)

all_zims = glob.glob(os.path.join(ZIM_DIR, "*.zim"))
all_zims.sort(key=lambda p: (os.path.basename(p).startswith(HEAVY_PREFIXES), os.path.getsize(p)))

for zim_path in all_zims:
    zim_file = os.path.basename(zim_path)
    if zim_file.startswith("stackoverflow.com_"):
        print(f"[SKIP] {zim_file} (already sampled ~1.95M nodes)", flush=True)
        continue
    c.execute("SELECT 1 FROM completed_zims WHERE zim_file=?", (zim_file,))
    if c.fetchone():
        print(f"[SKIP] {zim_file} (already completed)", flush=True)
        continue
    zim_slug = zim_file[:-4] if zim_file.endswith(".zim") else zim_file
    archive = Archive(zim_path)

    last_row = c.execute("SELECT path FROM nodes WHERE zim_file=? ORDER BY id DESC LIMIT 1", (zim_file,)).fetchone()
    resume_after = last_row[0] if last_row else ""
    print(f"[SCAN] {zim_file} ({archive.article_count:,} articles) | Resuming after: {resume_after!r}", flush=True)

    batch_rows, batch_texts = [], []
    added = 0
    for entry in archive.iter_by_path():
        try:
            path = entry.path
            if resume_after and path <= resume_after:
                continue
            if entry.is_redirect:
                continue
            if ":" in path or path.startswith(("-", "_")) or path.startswith(SKIP_PATH_PREFIXES):
                continue

            title = (entry.title or path).strip()
            if title.startswith(("User ", "Highest Voted '", "Tag:", "List of ", "Index of ", "Outline of ")):
                continue

            item = entry.get_item()
            if "text/html" not in item.mimetype:
                continue

            shorthand, full_len = clean_shorthand(bytes(item.content), title=title)
            min_len = 800 if zim_file.startswith("wikipedia_") else 40
            if len(shorthand) < 40 or full_len < min_len:
                continue

            batch_rows.append((zim_slug, zim_file, path, title, shorthand))
            batch_texts.append(f"{title} | {shorthand}")
        except Exception:
            continue

        if len(batch_texts) >= 2048:
            with torch.inference_mode():
                embs = model.encode(batch_texts, batch_size=256, normalize_embeddings=True, show_progress_bar=False)
            c.executemany(
                "INSERT OR IGNORE INTO nodes (zim_slug, zim_file, path, title, shorthand, embedding) VALUES (?,?,?,?,?,?)",
                [(*row, emb.astype(np.float32).tobytes()) for row, emb in zip(batch_rows, embs)]
            )
            conn.commit()
            added += len(batch_texts)
            print(f"  -> +{added:,} new nodes committed...", flush=True)
            batch_rows, batch_texts = [], []

    if batch_texts:
        with torch.inference_mode():
            embs = model.encode(batch_texts, batch_size=256, normalize_embeddings=True, show_progress_bar=False)
        c.executemany(
            "INSERT OR IGNORE INTO nodes (zim_slug, zim_file, path, title, shorthand, embedding) VALUES (?,?,?,?,?,?)",
            [(*row, emb.astype(np.float32).tobytes()) for row, emb in zip(batch_rows, embs)]
        )
        conn.commit()
        added += len(batch_texts)

    c.execute("INSERT OR REPLACE INTO completed_zims (zim_file, completed_at) VALUES (?, datetime('now'))", (zim_file,))
    conn.commit()
    print(f"  -> Committed {added:,} new nodes from {zim_slug}", flush=True)

print("[DONE] All ZIM files indexed.", flush=True)
