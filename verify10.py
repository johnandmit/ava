f = open('src/ui/static/index.html', encoding='utf-8')
c = f.read()
f.close()

checks = {
    'marked CDN':            'marked.min.js' in c,
    'highlight.js CDN':      'highlight.min.js' in c,
    'hljs CSS':              'atom-one-dark.min.css' in c,
    'updateKeyCountDisplay defined':  'function updateKeyCountDisplay' in c,
    'updateKeyCountDisplay in connected': 'updateKeyCountDisplay(msg.key_count)' in c and c.count('updateKeyCountDisplay') >= 3,
    'updateKeyCountDisplay in system_state': c.count('updateKeyCountDisplay') >= 2,
    'appendMsg uses marked.parse': 'marked.parse(text' in c,
    'appendMsg uses hljs':    'hljs.highlightElement' in c,
    '.msg-md CSS':            '.msg-md p' in c,
    'key-status-ok CSS':      '.key-status-ok' in c,
    'key-status-err CSS':     '.key-status-err' in c,
}

all_ok = True
for name, result in checks.items():
    status = '✓' if result else '✗'
    if not result: all_ok = False
    print(f'  {status} {name}')

print()
print('ALL GOOD' if all_ok else 'FAILURES ABOVE')
print(f'File size: {len(c)} bytes')
