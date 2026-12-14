# Building & Importing Custom ZIM Files

## 1. Prerequisites
```bash
sudo apt install ubuntu-docs yelp-tools zim-tools
```

## 2. Build Ubuntu Desktop Help ZIM (Mallard `.page` XML)
```bash
mkdir -p ~/ubuntu-26.04-html
yelp-build html -o ~/ubuntu-26.04-html /usr/share/help/C/gnome-help/*.page /usr/share/help/C/system-admin-guide/*.page
cp -rn /usr/share/help/C/gnome-help/figures ~/ubuntu-26.04-html/ 2>/dev/null || true

# Generate required 48x48 illustration PNG
python3 -c '
import zlib, struct
w = h = 48
raw = b"".join(b"\x00" + b"\xe9\x54\x20" * w for _ in range(h))
chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
png = b"\x89PNG\(\r\\)n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
open("/home/jelly/ubuntu-26.04-html/ubuntu-logo.png", "wb").write(png)
'

zimwriterfs \
  --welcome=index.html \
  --illustration=ubuntu-logo.png \
  --language=eng \
  --name="ubuntu-26.04-desktop-help" \
  --title="Ubuntu 26.04 Desktop Help" \
  --description="Official offline Ubuntu 26.04 LTS documentation" \
  --creator="Canonical" \
  --publisher="JELLY-DOCKER" \
  ~/ubuntu-26.04-html /mnt/hdd2/kiwix/data/ubuntu_en_desktop-help_2026-12.zim

rm -rf ~/ubuntu-26.04-html
```

## 3. Build KDE Plasma 6 Documentation ZIM (DocBook XML)
```bash
mkdir -p ~/kde-plasma-html
find /usr/share/doc/HTML/en/ -name 'index.docbook' | while read -r doc; do
  rel="\${doc#/usr/share/doc/HTML/en/}"
  dir=(dirname "rel")
  mkdir -p ~/kde-plasma-html/"\$dir"
  meinproc6 --output ~/kde-plasma-html/"dir"/index.html "doc" 2>/dev/null || yelp-build html -o ~/kde-plasma-html/"dir" "doc"
  cp -rn "\$(dirname "doc")"/*.png ~/kde-plasma-html/"dir"/ 2>/dev/null || true
done

python3 -c '
import os, zlib, struct
base = os.path.expanduser("~/kde-plasma-html")
links = []
for root, _, files in sorted(os.walk(base)):
    if "index.html" in files and root != base:
        rel = os.path.relpath(os.path.join(root, "index.html"), base)
        title = os.path.dirname(rel).replace("/", " / ")
        links.append(f"<li><a href=\"{rel}\">{title}</a></li>")

with open(os.path.join(base, "index.html"), "w") as f:
    f.write("<!DOCTYPE html><html><head><meta charset=\"UTF-8\"><title>KDE Plasma 6 Documentation</title></head><body><h1>KDE Plasma 6 Documentation (Ubuntu 26.04)</h1><ul>\n" + "\n".join(links) + "\n</ul></body></html>")

w = h = 48
raw = b"".join(b"\x00" + b"\x1d\x99\xf3" * w for _ in range(h))
chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
png = b"\x89PNG\(\r\\)n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
with open(os.path.join(base, "kde-logo.png"), "wb") as f:
    f.write(png)
'

zimwriterfs \
  --welcome=index.html \
  --illustration=kde-logo.png \
  --language=eng \
  --name="kde-plasma-6-docs" \
  --title="KDE Plasma 6 Documentation" \
  --description="Official offline KDE Plasma 6 and KDE Applications documentation" \
  --creator="KDE Community" \
  --publisher="JELLY-DOCKER" \
  ~/kde-plasma-html /mnt/hdd2/kiwix/data/kde-plasma_en_docs_2026-12.zim

rm -rf ~/kde-plasma-html
```

## 4. Register ZIMs in `kiwix-serve` (`library-tech.xml`)
Because the main `kiwix` container mounts `/data` read-only (`:ro`), use a one-shot read-write container to update `library-tech.xml`:
```bash
docker run --rm -u (id -u):(id -g) -v /mnt/hdd2/kiwix/data:/data -w /data --entrypoint sh ghcr.io/kiwix/kiwix-serve:latest -c '
  kiwix-manage library-tech.xml add ubuntu_en_desktop-help_2026-12.zim
  kiwix-manage library-tech.xml add kde-plasma_en_docs_2026-12.zim
'
docker restart kiwix
```

## 5. Automatic FTS5 Sync
`01_index_zims.py` defines an `AFTER INSERT ON nodes` trigger (`nodes_ai`) so any new `.zim` files dropped into `/mnt/hdd2/kiwix/data/` are automatically added to `nodes_fts` as soon as they are embedded.
