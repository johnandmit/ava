import pathlib

p = pathlib.Path(r'C:\Users\john\Documents\ClaudeUSEpc\ava\src\ui\static\index.html')
src = p.read_text(encoding='utf-8')

OLD = "const names = ['chat','research','events','publish','vision','hands'];"
NEW = "const names = ['chat','research','events','publish','vision','hands','memory'];"

if NEW in src:
    print("SKIP: already updated")
elif OLD in src:
    src = src.replace(OLD, NEW, 1)
    p.write_text(src, encoding='utf-8')
    print("OK: names array updated")
else:
    # Show what's actually there
    idx = src.find('const names')
    print("FOUND:", repr(src[idx:idx+120]))
