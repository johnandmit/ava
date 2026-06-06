import sys

f = open('src/ui/static/index.html', encoding='utf-8')
content = f.read()
f.close()

orig_len = len(content)
changes = []

# ── 1. Add marked.js + highlight.js CDN after <title>Ava</title>
OLD1 = '<title>Ava</title>\n<style>'
NEW1 = '''<title>Ava</title>
<script src="https://cdn.jsdelivr.net/npm/marked/marked.min.js"></script>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/styles/atom-one-dark.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/highlight.js/11.9.0/highlight.min.js"></script>
<style>'''
if OLD1 in content:
    content = content.replace(OLD1, NEW1, 1)
    changes.append('1. CDN scripts added')
else:
    print('SKIP 1: CDN anchor not found')

# ── 2. Add updateKeyCountDisplay to connected handler
OLD2 = "        send({action:'get_state'});\n        break;\n\n      case 'event':"
NEW2 = """        if (msg.key_count !== undefined) updateKeyCountDisplay(msg.key_count);
        send({action:'get_state'});
        break;

      case 'event':"""
if OLD2 in content:
    content = content.replace(OLD2, NEW2, 1)
    changes.append('2. updateKeyCountDisplay called in connected handler')
else:
    print('SKIP 2: connected handler anchor not found')
    # show what surrounds the get_state line
    idx = content.find("send({action:'get_state'});")
    print(f'  get_state at idx {idx}:', repr(content[idx-100:idx+100]))

# ── 3. Define updateKeyCountDisplay function (after updateSV)
OLD3 = "// ═══════════════════════════════════════════════════════ TABS"
NEW3 = """function updateKeyCountDisplay(count) {
  const el = document.getElementById('key-count-display');
  if (!el) return;
  if (count === 0) {
    el.textContent = '0 keys';
    el.className = 'key-status-err';
  } else {
    el.textContent = `${count} key${count!==1?'s':''}`;
    el.className = 'key-status-ok';
  }
}

// ═══════════════════════════════════════════════════════ TABS"""
if OLD3 in content:
    content = content.replace(OLD3, NEW3, 1)
    changes.append('3. updateKeyCountDisplay defined')
else:
    print('SKIP 3: TABS anchor not found')

# ── 4. Fix appendMsg to render markdown for assistant messages
OLD4 = """    div.innerHTML = `
      <div class="msg-meta">${label}${badge} · ${now}</div>
      <div class="msg-bubble">${esc(text)}</div>`;"""
NEW4 = """    const rendered = (role==='assistant' && typeof marked !== 'undefined')
      ? marked.parse(text, {breaks:true, gfm:true})
      : esc(text).replace(/\\n/g,'<br>');
    div.innerHTML = `
      <div class="msg-meta">${label}${badge} · ${now}</div>
      <div class="msg-bubble msg-md">${rendered}</div>`;
    div.querySelectorAll('pre code').forEach(b => {
      if (typeof hljs !== 'undefined') hljs.highlightElement(b);
    });"""
if OLD4 in content:
    content = content.replace(OLD4, NEW4, 1)
    changes.append('4. appendMsg renders markdown')
else:
    print('SKIP 4: appendMsg innerHTML anchor not found')
    idx = content.find('msg-bubble')
    print(f'  msg-bubble context:', repr(content[max(0,idx-100):idx+200]))

# ── 5. Add .msg-md CSS for markdown content
OLD5 = "/* ── Header ── */"
NEW5 = """/* ── Markdown rendering ── */
.msg-md p { margin: 0 0 8px 0; }
.msg-md p:last-child { margin-bottom: 0; }
.msg-md ul, .msg-md ol { margin: 4px 0 8px 1em; padding: 0; }
.msg-md li { margin: 2px 0; }
.msg-md code { background:var(--bg3); padding:1px 5px; border-radius:3px; font-size:12px; }
.msg-md pre { background:var(--bg3); border:1px solid var(--border); border-radius:5px; padding:10px; overflow-x:auto; margin:8px 0; }
.msg-md pre code { background:transparent; padding:0; }
.msg-md h1,.msg-md h2,.msg-md h3 { font-family:'Syne',sans-serif; font-weight:700; margin:10px 0 5px; }
.msg-md strong { color:var(--accent2); font-weight:600; }
.msg-md em { color:var(--text2); }
.msg-md a { color:var(--cyan); text-decoration:none; }
.msg-md a:hover { text-decoration:underline; }
.msg-md blockquote { border-left:3px solid var(--border2); margin:4px 0; padding:2px 10px; color:var(--text2); }
.msg-md table { border-collapse:collapse; width:100%; margin:8px 0; font-size:12px; }
.msg-md th,.msg-md td { border:1px solid var(--border); padding:4px 8px; }
.msg-md th { background:var(--bg3); color:var(--accent2); }
.key-status-ok  { color:var(--green); }
.key-status-err { color:var(--red); }

/* ── Header ── */"""
if OLD5 in content:
    content = content.replace(OLD5, NEW5, 1)
    changes.append('5. .msg-md CSS + key-status classes added')
else:
    print('SKIP 5: Header CSS anchor not found')

# Write
f = open('src/ui/static/index.html', 'w', encoding='utf-8')
f.write(content)
f.close()

print(f"Done. {orig_len} → {len(content)} bytes")
print("Changes applied:")
for c in changes:
    print(f"  ✓ {c}")
