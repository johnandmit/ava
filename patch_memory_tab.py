import pathlib, re

p = pathlib.Path(r'C:\Users\john\Documents\ClaudeUSEpc\ava\src\ui\static\index.html')
src = p.read_text(encoding='utf-8')
orig = src

# ── 1. Add Memory tab button after Hands button ──────────────────────────────
OLD_TAB = " <button class=\"tab\" onclick=\"showTab('hands')\">🤖 Hands</button>\n    </div>"
NEW_TAB = (
    " <button class=\"tab\" onclick=\"showTab('hands')\">🤖 Hands</button>\n"
    "      <button class=\"tab\" onclick=\"showTab('memory')\">🧠 Memory</button>\n"
    "    </div>"
)
if "showTab('memory')" in src:
    print("SKIP: Memory tab button already present")
elif OLD_TAB in src:
    src = src.replace(OLD_TAB, NEW_TAB, 1)
    print("OK: Memory tab button added")
else:
    print("FAIL: hands tab anchor not found")
    print(repr(src[16330:16420]))

# ── 2. Add 'memory' to showTab() names array ────────────────────────────────
OLD_NAMES = "const names = ['chat','research','events','publish','vision','hands'];"
NEW_NAMES = "const names = ['chat','research','events','publish','vision','hands','memory'];"
if "'memory'" in src and "names" in src:
    print("SKIP: memory already in names array")
elif OLD_NAMES in src:
    src = src.replace(OLD_NAMES, NEW_NAMES, 1)
    print("OK: 'memory' added to showTab names array")
else:
    # Try with double quotes
    old2 = 'const names = ["chat","research","events","publish","vision","hands"];'
    new2 = 'const names = ["chat","research","events","publish","vision","hands","memory"];'
    if old2 in src:
        src = src.replace(old2, new2, 1)
        print("OK: 'memory' added to names array (double-quote variant)")
    else:
        print("FAIL: names array not found")

# ── Write ────────────────────────────────────────────────────────────────────
if src != orig:
    p.write_text(src, encoding='utf-8')
    print(f"Written: {p.stat().st_size:,} bytes")
else:
    print("No changes written")
