with open("/home/jelly/projects/01_active/zim-knowledge-router/pipelines/01_index_zims.py") as f:
    code = f.read()

old_clean = """    text = re.sub(r"^.*?Viewed\\s+[\\d,\\.kKmM]+\\s+times\\s+\\d+\\s*", "", text)
    return text[:300]"""
new_clean = """    text = re.sub(r"^.*?Viewed\\s+[\\d,\\.kKmM]+\\s+times\\s+\\d+\\s*", "", text)
    return text[:300], len(text)"""
assert old_clean in code
code = code.replace(old_clean, new_clean)

old_loop = """for zim_path in all_zims:
    zim_file = os.path.basename(zim_path)"""
new_loop = """for zim_path in all_zims:
    zim_file = os.path.basename(zim_path)
    if zim_file.startswith("stackoverflow.com_"):
        print(f"[SKIP] {zim_file} (already sampled ~1.95M nodes)", flush=True)
        continue"""
assert old_loop in code
code = code.replace(old_loop, new_loop)

old_title = """            title = (entry.title or path).strip()
            if title.startswith(("User ", "Highest Voted '", "Tag:")):
                continue"""
new_title = """            title = (entry.title or path).strip()
            if title.startswith(("User ", "Highest Voted '", "Tag:", "List of ", "Index of ", "Outline of ")):
                continue"""
assert old_title in code
code = code.replace(old_title, new_title)

old_short = """            shorthand = clean_shorthand(bytes(item.content), title=title)
            if len(shorthand) < 40:
                continue"""
new_short = """            shorthand, full_len = clean_shorthand(bytes(item.content), title=title)
            min_len = 800 if zim_file.startswith("wikipedia_") else 40
            if len(shorthand) < 40 or full_len < min_len:
                continue"""
assert old_short in code
code = code.replace(old_short, new_short)

with open("/home/jelly/projects/01_active/zim-knowledge-router/pipelines/01_index_zims.py", "w") as f:
    f.write(code)
print("Patched 01_index_zims.py with Wikipedia core-article filter!")
