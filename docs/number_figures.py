"""Figure numbers for BALANCE_METHODOLOGY.md: images are numbered in order of appearance; an image may carry a label
({#fig:name ...}) and the text refers to it as @fig:name, which is replaced by its number. Writes the numbered copy
to the path given. Why: figure numbers were typed by hand and every figure added or removed shifted the rest."""
import re
import sys

src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()
num, n = {}, 0
for m in re.finditer(r"^!\[.*?\]\([^)]*\)(\{[^}]*\})?", s, flags=re.M):
    n += 1
    lab = re.search(r"#fig:([A-Za-z0-9_]+)", m.group(1) or "")
    if lab:
        num[lab.group(1)] = n
missing = sorted(set(re.findall(r"@fig:([A-Za-z0-9_]+)", s)) - set(num))
if missing:
    sys.exit(f"figure labels referred to but not defined: {missing}")
s = re.sub(r"@fig:([A-Za-z0-9_]+)", lambda m: str(num[m.group(1)]), s)
s = re.sub(r"\{#fig:[A-Za-z0-9_]+ ?", "{", s)
open(dst, "w", encoding="utf-8").write(s)
print(f"{n} figures, {len(num)} labelled")
