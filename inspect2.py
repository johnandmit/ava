import sys, re

f = open('src/ui/static/index.html', encoding='utf-8')
lines = f.readlines()
f.close()
content = ''.join(lines)

print(f"Total lines: {len(lines)}")
print(f"File size: {len(content)}")
print()

# Search for key terms
terms = ['updateKey', 'marked', 'highlight.js', 'system_state', 'case "connected"', 
         "case 'connected'", 'ws.onmessage', 'key-count', 'keyCount', 'key_pool']
for t in terms:
    count = content.count(t)
    if count:
        idx = content.find(t)
        line_no = content[:idx].count('\n') + 1
        print(f"  '{t}' x{count} — first at line {line_no}: {lines[line_no-1][:80].strip()}")
    else:
        print(f"  '{t}' — NOT FOUND")

print()
print("=== JS section (lines 1700-1761) ===")
for i, l in enumerate(lines[1699:], 1700):
    print(f"{i}: {l.rstrip()[:120]}")
