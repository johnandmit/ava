f=open('src/core/event_bus.py',encoding='utf-8')
lines=f.readlines()
f.close()
for i,l in enumerate(lines,1):
    if 'def get_history' in l or 'def get_pending' in l or 'archived' in l.lower() and 'def' not in l:
        print(i, l.rstrip()[:100])
