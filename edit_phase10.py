"""
Phase 10 continuation edits:
  1. Add <div class="orb"> DOM element to AVA panel
  2. Fix initNotifFilters scoping bug
  3. Add memory context chip (session start indicator)
  4. Add tool-use chips support (orchestrator_step dispatch)
  5. Remove dead allTasks variable
  6. Remove empty second DOMContentLoaded handler
"""
import sys, re

PATH = 'src/ui/static/index.html'
with open(PATH, 'r', encoding='utf-8') as f:
    c = f.read()

original_len = len(c)
changes = []

# ─────────────────────────────────────────────────────────────────────
# FIX 1 — Insert orb DOM element before .chat-input-area
# ─────────────────────────────────────────────────────────────────────
OLD1 = '          <div class="chat-input-area">\n          <div class="chat-row">'
NEW1 = (
    '          <div class="orb-container">\n'
    '            <div class="orb" id="ava-orb"></div>\n'
    '          </div>\n'
    '          <div class="chat-input-area">\n'
    '          <div class="chat-row">'
)
if OLD1 in c:
    c = c.replace(OLD1, NEW1, 1)
    changes.append('FIX1: orb DOM element added')
else:
    changes.append('FIX1 SKIPPED — marker not found (already done?)')

# ─────────────────────────────────────────────────────────────────────
# FIX 2 — Scope initNotifFilters to #notif-filters only
# ─────────────────────────────────────────────────────────────────────
OLD2 = (
    'function initNotifFilters() {\n'
    '  document.querySelectorAll(\'.filter-pill\').forEach(btn => {\n'
    '    btn.addEventListener(\'click\', () => {\n'
    '      document.querySelectorAll(\'.filter-pill\').forEach(b=>b.classList.remove(\'on\'));\n'
    '      btn.classList.add(\'on\');\n'
    '      notifFilter = btn.dataset.src;\n'
    '      renderNotifList();\n'
    '    });\n'
    '  });\n'
    '}'
)
NEW2 = (
    'function initNotifFilters() {\n'
    '  // Scope to #notif-filters only — task filter pills share the .filter-pill class\n'
    '  document.querySelectorAll(\'#notif-filters .filter-pill\').forEach(btn => {\n'
    '    btn.addEventListener(\'click\', () => {\n'
    '      document.querySelectorAll(\'#notif-filters .filter-pill\').forEach(b=>b.classList.remove(\'on\'));\n'
    '      btn.classList.add(\'on\');\n'
    '      notifFilter = btn.dataset.src;\n'
    '      renderNotifList();\n'
    '    });\n'
    '  });\n'
    '}'
)
if OLD2 in c:
    c = c.replace(OLD2, NEW2, 1)
    changes.append('FIX2: initNotifFilters scoped to #notif-filters')
else:
    changes.append('FIX2 SKIPPED — marker not found (already done?)')

# ─────────────────────────────────────────────────────────────────────
# FIX 3 — setOrbState: target by id not class (make robust)
# ─────────────────────────────────────────────────────────────────────
OLD3 = (
    'function setOrbState(state) {\n'
    '  const orb = document.querySelector(\'.orb\');\n'
    '  if (!orb) return;\n'
    '  orb.className = \'orb\' + (state && state !== \'idle\' ? \' \' + state : \'\');\n'
    '}'
)
NEW3 = (
    'function setOrbState(state) {\n'
    '  const orb = document.getElementById(\'ava-orb\');\n'
    '  if (!orb) return;\n'
    '  orb.className = \'orb\' + (state && state !== \'idle\' ? \' \' + state : \'\');\n'
    '}'
)
if OLD3 in c:
    c = c.replace(OLD3, NEW3, 1)
    changes.append('FIX3: setOrbState uses getElementById(ava-orb)')
else:
    changes.append('FIX3 SKIPPED — marker not found (already done?)')

# ─────────────────────────────────────────────────────────────────────
# FIX 4 — syncDotFromState: also use getElementById
# ─────────────────────────────────────────────────────────────────────
OLD4 = (
    '  // Only sync if orb isn\'t currently in a transient state (thinking managed by assistant_typing)\n'
    '  const orb = document.querySelector(\'.orb\');\n'
    '  if (orb && orb.classList.contains(\'thinking\')) return; // thinking wins'
)
NEW4 = (
    '  // Only sync if orb isn\'t currently in a transient state (thinking managed by assistant_typing)\n'
    '  const orb = document.getElementById(\'ava-orb\');\n'
    '  if (orb && orb.classList.contains(\'thinking\')) return; // thinking wins'
)
if OLD4 in c:
    c = c.replace(OLD4, NEW4, 1)
    changes.append('FIX4: syncDotFromState uses getElementById(ava-orb)')
else:
    changes.append('FIX4 SKIPPED — marker not found (already done?)')

# ─────────────────────────────────────────────────────────────────────
# ADD — Tool-use chips: dispatch case + CSS
# ─────────────────────────────────────────────────────────────────────

# CSS for tool-use chips
OLD_CSS = '/* ── Tasks filter bar ── */'
NEW_CSS = (
    '/* ── Tool-use chips (orchestrator steps) ── */\n'
    '#tool-chips{display:flex;flex-wrap:wrap;gap:5px;padding:0 18px 6px;flex-shrink:0;min-height:0}\n'
    '.tool-chip{\n'
    '  font-size:10px;padding:2px 9px;border-radius:100px;\n'
    '  background:rgba(34,211,238,.08);border:1px solid rgba(34,211,238,.25);color:var(--cyan);\n'
    '  animation:fadeUp .2s ease;\n'
    '}\n'
    '.tool-chip.done{opacity:.45;border-color:var(--border);color:var(--text3);background:none}\n'
    '.tool-chip.err{border-color:rgba(248,113,113,.4);color:var(--red);background:rgba(248,113,113,.06)}\n'
    '\n'
    '/* ── Tasks filter bar ── */'
)
if OLD_CSS in c:
    c = c.replace(OLD_CSS, NEW_CSS, 1)
    changes.append('ADD: tool-chip CSS')
else:
    changes.append('ADD tool-chip CSS SKIPPED')

# HTML — add tool-chips div inside panel-ava, just before orb-container
OLD_CHIPS_HTML = '          <div class="orb-container">\n            <div class="orb" id="ava-orb"></div>\n          </div>'
NEW_CHIPS_HTML = (
    '          <div id="tool-chips"></div>\n'
    '          <div class="orb-container">\n'
    '            <div class="orb" id="ava-orb"></div>\n'
    '          </div>'
)
if OLD_CHIPS_HTML in c:
    c = c.replace(OLD_CHIPS_HTML, NEW_CHIPS_HTML, 1)
    changes.append('ADD: #tool-chips div in AVA panel')
else:
    changes.append('ADD tool-chips HTML SKIPPED — orb not yet inserted (FIX1 may have been skipped)')

# JS dispatch case for orchestrator_step
OLD_DISPATCH_END = (
    '      case \'tts_error\':\n'
    '        sysMsg(`\u26a0 TTS error: ${msg.message}`, true);\n'
    '        break;\n'
    '\n'
    '      case \'voice_config_ok\':\n'
    '        sysMsg(`Voice config saved \u2014 ${msg.enabled ? \'on\' : \'off\'} / ${msg.voice}`);\n'
    '        break;\n'
    '\n'
    '      case \'error\':\n'
    '        sysMsg(`\u26a0 ${msg.message}`, true);\n'
    '        break;\n'
    '    }'
)
NEW_DISPATCH_END = (
    '      case \'tts_error\':\n'
    '        sysMsg(`\u26a0 TTS error: ${msg.message}`, true);\n'
    '        break;\n'
    '\n'
    '      case \'voice_config_ok\':\n'
    '        sysMsg(`Voice config saved \u2014 ${msg.enabled ? \'on\' : \'off\'} / ${msg.voice}`);\n'
    '        break;\n'
    '\n'
    '      case \'orchestrator_step\':\n'
    '        addToolChip(msg.chip_id, msg.label, msg.status || \'active\');\n'
    '        break;\n'
    '\n'
    '      case \'error\':\n'
    '        sysMsg(`\u26a0 ${msg.message}`, true);\n'
    '        break;\n'
    '    }'
)
if OLD_DISPATCH_END in c:
    c = c.replace(OLD_DISPATCH_END, NEW_DISPATCH_END, 1)
    changes.append('ADD: orchestrator_step dispatch case')
else:
    changes.append('ADD orchestrator_step SKIPPED — dispatch end marker not found')

# ─────────────────────────────────────────────────────────────────────
# ADD — Memory context chip at session start
# ─────────────────────────────────────────────────────────────────────
OLD_CONNECTED_END = (
    "        if (msg.key_count !== undefined) updateKeyCountDisplay(msg.key_count);\n"
    "        send({action:'get_state'});\n"
    "        break;"
)
NEW_CONNECTED_END = (
    "        if (msg.key_count !== undefined) updateKeyCountDisplay(msg.key_count);\n"
    "        send({action:'get_state'});\n"
    "        // Fetch memories to populate context chip\n"
    "        send({action:'get_memories', query:'', top_k:50});\n"
    "        break;"
)
if OLD_CONNECTED_END in c:
    c = c.replace(OLD_CONNECTED_END, NEW_CONNECTED_END, 1)
    changes.append('ADD: get_memories call on session connect')
else:
    changes.append('ADD get_memories on connect SKIPPED')

# ─────────────────────────────────────────────────────────────────────
# ADD — updateMemoryChip() call when memories arrive + addToolChip() function
# ─────────────────────────────────────────────────────────────────────

# Wire memories dispatch to also call updateMemoryChip
OLD_MEM_DISPATCH = "      case 'memories':\n        renderMiniMemList(msg.records);\n        break;"
NEW_MEM_DISPATCH = (
    "      case 'memories':\n"
    "        renderMiniMemList(msg.records);\n"
    "        updateMemoryChip(msg.records);\n"
    "        break;"
)
if OLD_MEM_DISPATCH in c:
    c = c.replace(OLD_MEM_DISPATCH, NEW_MEM_DISPATCH, 1)
    changes.append('ADD: updateMemoryChip call in memories dispatch')
else:
    changes.append('ADD updateMemoryChip dispatch SKIPPED')

# ─────────────────────────────────────────────────────────────────────
# FIX 5 — Remove dead allTasks variable (was never used after allTasksData added)
# ─────────────────────────────────────────────────────────────────────
OLD_DEAD = "// \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550 TASKS PAGE\n\nconst allTasks = [];\n"
NEW_DEAD = "// \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550 TASKS PAGE\n\n"
if OLD_DEAD in c:
    c = c.replace(OLD_DEAD, NEW_DEAD, 1)
    changes.append('FIX5: removed dead allTasks variable')
else:
    changes.append('FIX5 SKIPPED — allTasks removal marker not found')

# ─────────────────────────────────────────────────────────────────────
# FIX 6 — Remove empty second DOMContentLoaded handler (lines ~1573)
# ─────────────────────────────────────────────────────────────────────
OLD_EMPTY_DCL = (
    "// When memories arrive, render both sidebar and history page\n"
    "document.addEventListener('DOMContentLoaded', () => {\n"
    "  // Override memories dispatch to also update history page\n"
    "});\n"
)
NEW_EMPTY_DCL = "// memories dispatch → renderHistoryPage() called from renderMiniMemList()\n"
if OLD_EMPTY_DCL in c:
    c = c.replace(OLD_EMPTY_DCL, NEW_EMPTY_DCL, 1)
    changes.append('FIX6: removed empty second DOMContentLoaded handler')
else:
    changes.append('FIX6 SKIPPED — empty DOMContentLoaded not found')

# ─────────────────────────────────────────────────────────────────────
# ADD — addToolChip() + updateMemoryChip() functions before closing </script>
# ─────────────────────────────────────────────────────────────────────
OLD_SCRIPT_END = (
    "// \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550 LIVE ELAPSED TIMER"
)
NEW_SCRIPT_END = (
    "// \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550 TOOL-USE CHIPS\n"
    "\n"
    "// chip_id \u2192 DOM element; cleared per-turn\n"
    "const _chips = {};\n"
    "\n"
    "function addToolChip(chipId, label, status) {\n"
    "  const bar = document.getElementById('tool-chips');\n"
    "  if (!bar) return;\n"
    "  let el = _chips[chipId];\n"
    "  if (!el) {\n"
    "    el = document.createElement('div');\n"
    "    el.className = 'tool-chip';\n"
    "    bar.appendChild(el);\n"
    "    _chips[chipId] = el;\n"
    "  }\n"
    "  el.textContent = label;\n"
    "  el.className = 'tool-chip' + (status === 'done' ? ' done' : status === 'error' ? ' err' : '');\n"
    "}\n"
    "\n"
    "function clearToolChips() {\n"
    "  const bar = document.getElementById('tool-chips');\n"
    "  if (bar) bar.innerHTML = '';\n"
    "  Object.keys(_chips).forEach(k => delete _chips[k]);\n"
    "}\n"
    "\n"
    "// \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550 MEMORY CONTEXT CHIP\n"
    "\n"
    "function updateMemoryChip(records) {\n"
    "  const count = records ? records.length : 0;\n"
    "  const pinned = records ? records.filter(r => r.pinned).length : 0;\n"
    "  // Update the sys-info welcome message or add a memory indicator to the header dot title\n"
    "  const dot = document.getElementById('ava-dot');\n"
    "  if (dot && count > 0) {\n"
    "    const cur = dot.title || '';\n"
    "    dot.title = cur.split(' \u2014')[0] + ` \u2014 ${count} memor${count!==1?'ies':'y'} loaded`;\n"
    "  }\n"
    "  // Show a subtle chip in the AVA panel if we have memories\n"
    "  const bar = document.getElementById('tool-chips');\n"
    "  if (!bar) return;\n"
    "  const existingMem = bar.querySelector('.mem-ctx-chip');\n"
    "  if (existingMem) existingMem.remove();\n"
    "  if (count > 0) {\n"
    "    const chip = document.createElement('div');\n"
    "    chip.className = 'tool-chip mem-ctx-chip';\n"
    "    chip.style.cssText = 'background:rgba(167,139,250,.08);border-color:rgba(167,139,250,.3);color:var(--accent2);cursor:pointer';\n"
    "    chip.title = 'Click to view loaded memories';\n"
    "    chip.textContent = `\ud83e\udde0 ${count} memor${count!==1?'ies':'y'} loaded${pinned?' (\u2605 '+pinned+' pinned)':''}`;\n"
    "    chip.onclick = () => showTab('history');\n"
    "    bar.insertBefore(chip, bar.firstChild);\n"
    "  }\n"
    "}\n"
    "\n"
    "// \u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550\u2550 LIVE ELAPSED TIMER"
)
if OLD_SCRIPT_END in c:
    c = c.replace(OLD_SCRIPT_END, NEW_SCRIPT_END, 1)
    changes.append('ADD: addToolChip() + clearToolChips() + updateMemoryChip() functions')
else:
    changes.append('ADD new functions SKIPPED — elapsed timer section header not found')

# ─────────────────────────────────────────────────────────────────────
# ADD — clear tool chips when user sends a message (turn start)
# ─────────────────────────────────────────────────────────────────────
OLD_SEND_CHAT = (
    "function sendChat() {\n"
    "  const el = document.getElementById('chat-input');\n"
    "  const text = el.value.trim();\n"
    "  if (!text) return;\n"
    "  el.value = '';\n"
    "  el.style.height = '';\n"
    "  appendMsg('user', text);\n"
    "  send({action:'chat', text});\n"
    "}"
)
NEW_SEND_CHAT = (
    "function sendChat() {\n"
    "  const el = document.getElementById('chat-input');\n"
    "  const text = el.value.trim();\n"
    "  if (!text) return;\n"
    "  el.value = '';\n"
    "  el.style.height = '';\n"
    "  // Clear any prior-turn orchestrator chips (keep memory chip)\n"
    "  document.querySelectorAll('#tool-chips .tool-chip:not(.mem-ctx-chip)').forEach(e=>e.remove());\n"
    "  Object.keys(_chips).forEach(k => delete _chips[k]);\n"
    "  appendMsg('user', text);\n"
    "  send({action:'chat', text});\n"
    "}"
)
if OLD_SEND_CHAT in c:
    c = c.replace(OLD_SEND_CHAT, NEW_SEND_CHAT, 1)
    changes.append('ADD: clear tool chips on sendChat()')
else:
    changes.append('ADD chip clear on sendChat SKIPPED')

# ─────────────────────────────────────────────────────────────────────
# Write out
# ─────────────────────────────────────────────────────────────────────
with open(PATH, 'w', encoding='utf-8') as f:
    f.write(c)

print('=== EDIT RESULTS ===')
for ch in changes:
    print((' OK ' if 'SKIPPED' not in ch else 'SKIP'), ch)
print()
print(f'Old size: {original_len} bytes  New size: {len(c)} bytes  Delta: +{len(c)-original_len}')
