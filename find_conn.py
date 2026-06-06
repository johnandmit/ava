f=open('src/ui/server.py',encoding='utf-8')
lines=f.readlines()
f.close()
for i,l in enumerate(lines,1):
    if 'connected' in l.lower() or 'type.*conn' in l:
        print(i, l.rstrip()[:120])
