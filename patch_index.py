"""
patch_index.py — Apply all Vision + Hands UI additions to index.html
Run: py patch_index.py
"""

path = r'C:/Users/john/Documents/ClaudeUSEpc/ava/src/ui/static/index.html'

with open(path, 'rb') as f:
    content = f.read().decode('utf-8')

CRLF = '\r\n'
NL   = CRLF  # file uses Windows line endings

def rp(old, new, content):
    if old not in content:
        print(f'[WARN] not found: {repr(old[:60])}')
        return content
    count = content.count(old)
    if count > 1:
        print(f'[WARN] found {count} times (expected 1): {repr(old[:60])}')
    return content.replace(old, new, 1)

# ── 1. Add Vision + Hands tab buttons ────────────────────────────────────────
OLD_TABS = (
    '      <button class="tab" onclick="showTab(\'publish\')">📤 Publish</button>\r\n'
    '    </div>'
)
NEW_TABS = (
    '      <button class="tab" onclick="showTab(\'publish\')">📤 Publish</button>\r\n'
    '        <button class="tab" onclick="showTab(\'vision\')">👁 Vision</button>\r\n'
    '        <button class="tab" onclick="showTab(\'hands\')">🤖 Hands</button>\r\n'
    '    </div>'
)
content = rp(OLD_TABS, NEW_TABS, content)

# ── 2. Add Vision + Hands panels (after the </div> closing the publish panel) ─
OLD_AFTER_PUBLISH = (
    '      </div>\r\n'
    '\r\n'
    '    </div><!-- /panels -->\r\n'
    '  </div><!-- /left-col -->'
)
NEW_AFTER_PUBLISH = (
    '      </div>\r\n'
    '\r\n'
    '      <!-- Vision panel -->\r\n'
    '      <div id="panel-vision" class="panel">\r\n'
    '        <div class="research-area" style="gap:12px">\r\n'
    '          <div style="display:flex;gap:8px;align-items:center;padding-bottom:10px;border-bottom:1px solid var(--border);">\r\n'
    '            <span style="color:var(--text2);font-size:12px;font-weight:500;">Screen Watcher</span>\r\n'
    '            <span id="vision-pill" class="pill" style="font-size:10px;">off</span>\r\n'
    '            <div style="margin-left:auto;display:flex;gap:6px;">\r\n'
    '              <button id="vision-enable-btn" class="primary" onclick="toggleVision(true)">Enable</button>\r\n'
    '              <button id="vision-stop-btn" class="danger" style="display:none" onclick="toggleVision(false)">Stop</button>\r\n'
    '            </div>\r\n'
    '          </div>\r\n'
    '          <div class="form-row">\r\n'
    '            <div class="field">\r\n'
    '              <label>Watch context</label>\r\n'
    '              <input type="text" id="vision-context" value="general screen monitoring" placeholder="watching for boss spawns, alerts…">\r\n'
    '            </div>\r\n'
    '            <div class="field" style="max-width:110px">\r\n'
    '              <label>Interval (sec)</label>\r\n'
    '              <input type="number" id="vision-interval" value="5" min="1" max="60">\r\n'
    '            </div>\r\n'
    '          </div>\r\n'
    '          <div style="font-size:10px;color:var(--text3);text-transform:uppercase;letter-spacing:.08em;">Observations</div>\r\n'
    '          <div id="vision-log" style="flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:8px;">\r\n'
    '            <div class="empty-state">No observations yet — enable vision to start watching.</div>\r\n'
    '          </div>\r\n'
    '        </div>\r\n'
    '      </div>\r\n'
    '\r\n'
    '      <!-- Hands panel -->\r\n'
    '      <div id="panel-hands" class="panel">\r\n'
    '        <div class="research-area" style="gap:12px">\r\n'
    '          <div style="display:flex;gap:8px;align-items:center;padding-bottom:10px;border-bottom:1px solid var(--border);">\r\n'
    '            <span style="color:var(--text2);font-size:12px;font-weight:500;">Computer Control</span>\r\n'
    '            <button style="margin-left:auto" onclick="send({action:\'get_windows\'})">📋 List Windows</button>\r\n'
    '          </div>\r\n'
    '          <div id="windows-list" style="display:flex;flex-wrap:wrap;gap:6px;min-height:24px;">\r\n'
    '            <span style="color:var(--text3);font-size:11px;">Click List Windows to see open apps.</span>\r\n'
    '          </div>\r\n'
    '          <div class="field">\r\n'
    '            <label>Command</label>\r\n'
    '            <textarea id="hands-input" rows="2" placeholder="open Notepad and type hello world…"></textarea>\r\n'
    '          </div>\r\n'
    '          <div style="display:flex;gap:10px;align-items:center;">\r\n'
    '            <input type="checkbox" id="hands-confirmed" style="width:14px;height:14px;">\r\n'
    '            <label for="hands-confirmed" style="font-size:11px;color:var(--text2);">Allow destructive actions (close window etc)</label>\r\n'
    '            <button class="primary" onclick="sendHandsCommand()" style="margin-left:auto">▶ Execute</button>\r\n'
    '          </div>\r\n'
    '          <div id="hands-plan-box" style="display:none;background:var(--bg2);border:1px solid var(--border);border-radius:6px;padding:10px;">\r\n'
    '            <div style="font-size:10px;color:var(--text3);text-transform:uppercase;letter-spacing:.08em;margin-bottom:6px;">Action Plan</div>\r\n'
    '            <div id="hands-plan-content" style="font-size:12px;color:var(--text2);white-space:pre-wrap;line-height:1.6;"></div>\r\n'
    '          </div>\r\n'
    '          <div id="hands-result-log" style="flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:8px;"></div>\r\n'
    '        </div>\r\n'
    '      </div>\r\n'
    '\r\n'
    '    </div><!-- /panels -->\r\n'
    '  </div><!-- /left-col -->'
)
content = rp(OLD_AFTER_PUBLISH, NEW_AFTER_PUBLISH, content)

# ── 3. Add CSS for vision-card, hands-result-card, window-chip ───────────────
OLD_SCROLLBAR_CSS = '  /* ── Scrollbars ── */'
NEW_CSS_BLOCKS = '''\
  /* ── Vision observation card ── */
  .vision-card {
    background: var(--bg2);
    border: 1px solid var(--border);
    border-left: 3px solid var(--text3);
    border-radius: 6px;
    padding: 8px 12px;
    animation: fadeUp 0.2s ease;
  }
  .vision-card.P0, .vision-card.P1 { border-left-color: var(--red); }
  .vision-card.P2 { border-left-color: var(--yellow); }
  .vision-card.P3 { border-left-color: var(--text3); }
  .vision-card .v-meta { font-size: 10px; color: var(--text3); display: flex; gap: 8px; margin-bottom: 4px; }
  .vision-card .v-desc { font-size: 12px; color: var(--text); line-height: 1.5; }

  /* ── Hands result card ── */
  .hands-card {
    background: var(--bg2);
    border: 1px solid var(--border);
    border-radius: 6px;
    padding: 8px 12px;
    animation: fadeUp 0.2s ease;
  }
  .hands-card.ok  { border-left: 3px solid var(--green); }
  .hands-card.err { border-left: 3px solid var(--red); }
  .hands-card .h-summary { font-size: 12px; font-weight: 500; margin-bottom: 4px; }
  .hands-card.ok  .h-summary { color: var(--green); }
  .hands-card.err .h-summary { color: var(--red); }
  .hands-card pre { font-size: 10px; color: var(--text2); white-space: pre-wrap; line-height: 1.5; margin-top: 4px; }

  /* ── Window chip ── */
  .win-chip {
    padding: 3px 10px;
    background: var(--bg3);
    border: 1px solid var(--border2);
    border-radius: 4px;
    font-size: 11px;
    color: var(--text2);
    cursor: pointer;
    white-space: nowrap;
    max-width: 200px;
    overflow: hidden;
    text-overflow: ellipsis;
    transition: all .15s;
  }
  .win-chip:hover { border-color: var(--accent); color: var(--accent2); }

  /* ── Scrollbars ── */'''

content = rp(OLD_SCROLLBAR_CSS, NEW_CSS_BLOCKS, content)

# ── 4. Update showTab() JS to include vision + hands ─────────────────────────
OLD_SHOWTAB = "    const names = ['chat','research','events','publish'];"
NEW_SHOWTAB = "    const names = ['chat','research','events','publish','vision','hands'];"
content = rp(OLD_SHOWTAB, NEW_SHOWTAB, content)

OLD_SHOWTAB2 = "    if (name === 'events') send({action:'get_events'});\r\n    if (name === 'research') send({action:'get_tasks'});"
NEW_SHOWTAB2 = (
    "    if (name === 'events')   send({action:'get_events'});\r\n"
    "    if (name === 'research') send({action:'get_tasks'});\r\n"
    "    if (name === 'vision')   send({action:'get_state'});\r\n"
    "    if (name === 'hands')    send({action:'get_windows'});"
)
content = rp(OLD_SHOWTAB2, NEW_SHOWTAB2, content)

# ── 5. Add dispatch cases for new message types ───────────────────────────────
OLD_CASE_ERROR = "      case 'error':\r\n        systemMsg(`⚠ Error: ${msg.message}`, true);\r\n        break;\r\n    }"
NEW_CASE_ERROR = (
    "      case 'error':\r\n"
    "        systemMsg(`\u26a0 Error: ${msg.message}`, true);\r\n"
    "        break;\r\n"
    "\r\n"
    "      case 'vision_status':\r\n"
    "        onVisionStatus(msg);\r\n"
    "        break;\r\n"
    "\r\n"
    "      case 'vision_observation':\r\n"
    "        appendVisionObs(msg);\r\n"
    "        break;\r\n"
    "\r\n"
    "      case 'hands_planning':\r\n"
    "        document.getElementById('hands-plan-box').style.display = 'block';\r\n"
    "        document.getElementById('hands-plan-content').textContent = `Planning: \"${msg.text}\"\u2026`;\r\n"
    "        break;\r\n"
    "\r\n"
    "      case 'hands_plan': {\r\n"
    "        const lines = (msg.actions||[]).map((a,i) => {\r\n"
    "          const detail = a.text ? ` \"${a.text}\"` : a.app ? ` (${a.app})` : a.key ? ` [${a.key}]` : a.title ? ` \"${a.title}\"` : '';\r\n"
    "          return `${i+1}. ${a.type}${detail}`;\r\n"
    "        }).join('\\n');\r\n"
    "        document.getElementById('hands-plan-content').textContent = (msg.summary||'') + '\\n\\n' + lines;\r\n"
    "        break;\r\n"
    "      }\r\n"
    "\r\n"
    "      case 'hands_result':\r\n"
    "        appendHandsResult(msg);\r\n"
    "        break;\r\n"
    "\r\n"
    "      case 'windows_list':\r\n"
    "        renderWindows(msg.windows||[]);\r\n"
    "        break;\r\n"
    "    }"
)
content = rp(OLD_CASE_ERROR, NEW_CASE_ERROR, content)

# ── 6. Add new JS functions before the boot line ─────────────────────────────
OLD_BOOT = '// ── Boot ──────────────────────────────────────────────────────────────────\r\nconnect();'
NEW_BOOT = '''\
// ── Vision ────────────────────────────────────────────────────────────────
let visionActive = false;

function toggleVision(enable) {
  const context  = document.getElementById('vision-context').value.trim();
  const interval = parseFloat(document.getElementById('vision-interval').value) || 5;
  send({action:'vision_toggle', enabled:enable, context, interval});
}

function onVisionStatus(msg) {
  visionActive = !!(msg.available && msg.enabled);
  document.getElementById('vision-enable-btn').style.display = visionActive ? 'none' : '';
  document.getElementById('vision-stop-btn').style.display   = visionActive ? '' : 'none';
  const pill = document.getElementById('vision-pill');
  if (!msg.available) {
    pill.textContent = '\u26a0 unavailable';
    pill.style.cssText = 'border-color:var(--red);color:var(--red);background:rgba(248,113,113,.08)';
    if (msg.error) systemMsg(msg.error, true);
  } else if (msg.enabled) {
    pill.textContent = '\u25cf watching';
    pill.style.cssText = 'border-color:var(--green);color:var(--green);background:rgba(74,222,128,.08)';
  } else {
    pill.textContent = '\u25cb off';
    pill.style.cssText = 'border-color:var(--border2);color:var(--text3)';
  }
}

function appendVisionObs(msg) {
  const log = document.getElementById('vision-log');
  if (log.querySelector('.empty-state')) log.innerHTML = '';
  const card = document.createElement('div');
  const p    = msg.priority || 'P3';
  card.className = `vision-card ${p}`;
  const time = msg.captured_at ? new Date(msg.captured_at).toLocaleTimeString() : new Date().toLocaleTimeString();
  card.innerHTML = `
    <div class="v-meta">
      <span style="text-transform:uppercase;letter-spacing:.06em">${escHtml(msg.event_type||'observation')}</span>
      <span class="pill" style="font-size:9px;padding:0 5px">${p}</span>
      <span style="margin-left:auto">${time}</span>
    </div>
    <div class="v-desc">${escHtml(msg.description||'')}</div>
  `;
  log.insertBefore(card, log.firstChild);
}

// ── Hands ─────────────────────────────────────────────────────────────────
function sendHandsCommand() {
  const text = document.getElementById('hands-input').value.trim();
  if (!text || !ws) return;
  const confirmed = document.getElementById('hands-confirmed').checked;
  send({action:'hands_command', text, confirmed});
}

document.addEventListener('DOMContentLoaded', () => {
  document.getElementById('hands-input').addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendHandsCommand(); }
  });
});

function appendHandsResult(msg) {
  const log  = document.getElementById('hands-result-log');
  const card = document.createElement('div');
  const ok   = msg.success;
  card.className = `hands-card ${ok ? 'ok' : 'err'}`;
  const detail = (msg.results||[]).map(r => `  ${r.action_type}: ${r.message}`).join('\\n');
  const errLine = msg.error ? `<div style="font-size:11px;color:var(--red)">${escHtml(msg.error)}</div>` : '';
  card.innerHTML = `
    <div class="h-summary">${ok ? '\u2713' : '\u2717'} ${escHtml(msg.summary||msg.error||'')}</div>
    ${errLine}
    ${detail ? `<pre>${escHtml(detail)}</pre>` : ''}
  `;
  log.insertBefore(card, log.firstChild);
  document.getElementById('hands-plan-box').style.display = 'none';
}

function renderWindows(windows) {
  const el = document.getElementById('windows-list');
  if (!windows || !windows.length) {
    el.innerHTML = '<span style="color:var(--text3);font-size:11px;">No open windows found.</span>';
    return;
  }
  el.innerHTML = windows.slice(0, 16).map(w =>
    `<div class="win-chip" title="${escHtml(w.title)}"
       onclick="document.getElementById('hands-input').value='focus the window: '+this.title"
     >${escHtml(w.title)}</div>`
  ).join('');
}

// ── Boot ──────────────────────────────────────────────────────────────────
connect();'''

content = rp(OLD_BOOT, NEW_BOOT, content)

# ── Write ─────────────────────────────────────────────────────────────────────
with open(path, 'w', encoding='utf-8', newline='') as f:
    f.write(content)

print('Done. Patches applied:')
print('  [1] Vision + Hands tab buttons')
print('  [2] Vision + Hands panel HTML')
print('  [3] Vision/Hands/Window CSS')
print('  [4] showTab() updated')
print('  [5] Dispatch cases added')
print('  [6] JS functions added')
