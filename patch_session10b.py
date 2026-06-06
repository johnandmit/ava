f = open('src/ui/static/index.html', encoding='utf-8')
content = f.read()
f.close()

orig = len(content)
changes = []

# ── Fix 2: call updateKeyCountDisplay in connected handler
OLD2 = "      sysMsg(`Session started · LLM: ${llmMode}`);\n      send({action:'get_state'});\n      break;\n\n    case 'event':"
NEW2 = "      sysMsg(`Session started · LLM: ${llmMode}`);\n      if (msg.key_count !== undefined) updateKeyCountDisplay(msg.key_count);\n      send({action:'get_state'});\n      break;\n\n    case 'event':"
if OLD2 in content:
    content = content.replace(OLD2, NEW2, 1)
    changes.append('2. updateKeyCountDisplay called in connected handler')
else:
    print('FAIL 2 — anchor not found')
    print(repr(content[content.find("sysMsg(`Session"):content.find("sysMsg(`Session")+200]))

# ── Fix 4: markdown rendering in appendMsg
OLD4 = 'div.innerHTML = `\n    <div class="msg-meta">${label}${badge} · ${now}</div>\n    <div class="msg-bubble">${esc(text)}</div>`;\n  container.appendChild(div);'
NEW4 = """const rendered = (role==='assistant' && typeof marked !== 'undefined')
    ? marked.parse(text, {breaks:true, gfm:true})
    : esc(text).replace(/\\n/g,'<br>');
  div.innerHTML = `
    <div class="msg-meta">${label}${badge} · ${now}</div>
    <div class="msg-bubble msg-md">${rendered}</div>`;
  div.querySelectorAll('pre code').forEach(b => {
    if (typeof hljs !== 'undefined') hljs.highlightElement(b);
  });
  container.appendChild(div);"""
if OLD4 in content:
    content = content.replace(OLD4, NEW4, 1)
    changes.append('4. appendMsg renders markdown + code highlighting')
else:
    print('FAIL 4 — anchor not found')

f = open('src/ui/static/index.html', 'w', encoding='utf-8')
f.write(content)
f.close()

print(f"Done. {orig} → {len(content)} bytes")
for c in changes:
    print(f"  ✓ {c}")
