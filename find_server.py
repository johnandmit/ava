f=open('src/ui/server.py',encoding='utf-8')
lines=f.readlines()
f.close()
for i,l in enumerate(lines,1):
    if 'key_count' in l or 'connected' in l.lower() and ('type' in l or 'send' in l.lower()):
        print(i, l.rstrip()[:120])
