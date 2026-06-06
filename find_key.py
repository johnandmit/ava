f=open('src/ui/static/index.html',encoding='utf-8')
lines=f.readlines()
f.close()
for i,l in enumerate(lines,1):
    if 'updateKey' in l or 'key-count' in l or 'key_count' in l:
        print(i, l.rstrip()[:120])
