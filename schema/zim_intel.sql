CREATE TABLE nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    zim_slug TEXT,
    zim_file TEXT,
    path TEXT,
    title TEXT,
    shorthand TEXT,
    embedding BLOB,
    UNIQUE(zim_file, path)
);
CREATE TABLE sqlite_sequence(name,seq);
CREATE INDEX idx_nodes_slug ON nodes(zim_slug);
CREATE INDEX idx_nodes_title ON nodes(title);
CREATE TABLE cross_bridges (
    src_id INTEGER,
    dst_id INTEGER,
    src_slug TEXT,
    dst_slug TEXT,
    score REAL,
    PRIMARY KEY (src_id, dst_id)
);
CREATE VIRTUAL TABLE nodes_fts USING fts5(title, shorthand, content='nodes', content_rowid='id')
/* nodes_fts(title,shorthand) */;
CREATE TABLE IF NOT EXISTS 'nodes_fts_data'(id INTEGER PRIMARY KEY, block BLOB);
CREATE TABLE IF NOT EXISTS 'nodes_fts_idx'(segid, term, pgno, PRIMARY KEY(segid, term)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS 'nodes_fts_docsize'(id INTEGER PRIMARY KEY, sz BLOB);
CREATE TABLE IF NOT EXISTS 'nodes_fts_config'(k PRIMARY KEY, v) WITHOUT ROWID;
CREATE TABLE completed_zims (zim_file TEXT PRIMARY KEY, completed_at TEXT);

CREATE TRIGGER IF NOT EXISTS nodes_ai AFTER INSERT ON nodes BEGIN
    INSERT INTO nodes_fts(rowid, title, shorthand) VALUES (new.id, new.title, new.shorthand);
END;
