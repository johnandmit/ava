import pathlib, sys, re

p = pathlib.Path(r'C:\Users\john\Documents\ClaudeUSEpc\ava\src\ui\static\index.html')
src = p.read_text(encoding='utf-8')

# Find ALL occurrences of showTab
for m in re.finditer(r"showTab\(['\"](\w+)['\"]\)", src):
    start = max(0, m.start()-30)
    end   = min(len(src), m.end()+60)
    print(f"  pos {m.start():5d}: {repr(src[start:end])}")
