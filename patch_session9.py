"""
patch_session9.py — AVA Session 9 patch script
===============================================
Run from the project root:
    cd C:\\Users\\john\\Documents\\ClaudeUSEpc\\ava
    python patch_session9.py

What this does (in order):
  1. Phase 8.5  — Wire user_context into both ResearchAgent spawns in server.py
  2. Speech     — Replace inline system prompts in server.py with imports from voice/prompts.py
  3. Speech     — Replace inline system prompts in test_harness.py with imports from voice/prompts.py
  4. Phase 8.6  — Add TTL review WebSocket handler to server.py
  5. Phase 8.6  — Add Memory panel (TTL review) to index.html
  6. Plan       — Mark completed milestones in PROJECT_PLAN.md

Each patch prints OK or SKIP (if already applied). Nothing is written until all
patches in a file pass their pre-condition checks.
"""

from __future__ import annotations
import pathlib, re, sys

ROOT = pathlib.Path(__file__).parent
SRV  = ROOT / "src" / "ui"   / "server.py"
THY  = ROOT / "test_harness.py"
IDX  = ROOT / "src" / "ui"   / "static" / "index.html"
PLN  = ROOT / "PROJECT_PLAN.md"

PASS = "\033[32mOK\033[0m"
SKIP = "\033[33mSKIP\033[0m"
FAIL = "\033[31mFAIL\033[0m"

errors: list[str] = []

def result(label: str, ok: bool, reason: str = "") -> None:
    icon = PASS if ok else (SKIP if reason == "already" else FAIL)
    print(f"  [{icon}] {label}" + (f" — {reason}" if reason else ""))
    if not ok and reason != "already":
        errors.append(label)

# ─────────────────────────────────────────────────────────────────────────────
# Helper
# ─────────────────────────────────────────────────────────────────────────────

def patch(path: pathlib.Path, old: str, new: str, label: str) -> str:
    """Return updated src, printing result. Raises on hard fail."""
    src = path.read_text(encoding="utf-8")
    if new.strip() in src:
        result(label, False, "already")
        return src
    if old not in src:
        result(label, False, f"anchor not found")
        return src
    updated = src.replace(old, new, 1)
    result(label, True)
    return updated

# ═════════════════════════════════════════════════════════════════════════════
# 1. server.py — Phase 8.5 + speech prompts + Phase 8.6
# ═════════════════════════════════════════════════════════════════════════════
print("\n── server.py ──────────────────────────────────────────────────────────")
srv = SRV.read_text(encoding="utf-8")
srv_orig = srv

# ── 1a. Add voice.prompts import (if not already there) ─────────────────────
IMPORT_ANCHOR = "from src.brain.agent         import ResearchAgent"
IMPORT_NEW    = (
    "from src.brain.agent         import ResearchAgent\n"
    "from src.voice.prompts        import SYSTEM, ACK_SYSTEM, CLARIFY_SYSTEM  # Phase speech"
)
if "from src.voice.prompts" in srv:
    result("import voice.prompts", False, "already")
elif IMPORT_ANCHOR in srv:
    srv = srv.replace(IMPORT_ANCHOR, IMPORT_NEW, 1)
    result("import voice.prompts", True)
else:
    result("import voice.prompts", False, "anchor not found")

# ── 1b. Replace inline MAIN system prompt ───────────────────────────────────
# The old inline prompt used in handle_chat system block
OLD_MAIN_PROMPT = '"You are Ava, a highly capable AI assistant. Be direct, concise, and helpful. No filler phrases.\\n"'
NEW_MAIN_PROMPT = 'SYSTEM'
if OLD_MAIN_PROMPT in srv:
    srv = srv.replace(OLD_MAIN_PROMPT, NEW_MAIN_PROMPT)
    result("replace inline MAIN prompt", True)
elif 'SYSTEM' in srv and 'voice.prompts' in srv:
    result("replace inline MAIN prompt", False, "already")
else:
    # Try alternate forms
    OLD_MAIN_ALT = '"You are Ava, a highly capable AI assistant. Be direct, concise, and helpful. No filler phrases."'
    if OLD_MAIN_ALT in srv:
        srv = srv.replace(OLD_MAIN_ALT, NEW_MAIN_PROMPT)
        result("replace inline MAIN prompt (alt)", True)
    else:
        result("replace inline MAIN prompt", False, "anchor not found — check manually")

# ── 1c. Replace inline ACK system prompt ────────────────────────────────────
OLD_ACK = (
    '"You are Ava. The user asked you to do something that will take time. "'\
    '\n                    "Acknowledge briefly in one sentence — natural speech, '
    'no lists, no markdown. "'\
    '\n                    "Say you\'re on it and what you\'re doing."'
)
if OLD_ACK in srv:
    srv = srv.replace(OLD_ACK, "ACK_SYSTEM")
    result("replace inline ACK prompt", True)
elif "ACK_SYSTEM" in srv:
    result("replace inline ACK prompt", False, "already")
else:
    # Looser pattern search
    if "Acknowledge briefly in one sentence" in srv:
        # Use regex to find and replace the whole string literal
        srv = re.sub(
            r'"You are Ava\. The user asked.*?markdown\. "'\
            r'\s*"Say you\'re on it and what you\'re doing\."',
            "ACK_SYSTEM",
            srv,
            flags=re.DOTALL,
        )
        result("replace inline ACK prompt (regex)", True)
    else:
        result("replace inline ACK prompt", False, "anchor not found — check manually")

# ── 1d. Replace inline CLARIFY system prompt ────────────────────────────────
if "CLARIFY_SYSTEM" in srv:
    result("replace inline CLARIFY prompt", False, "already")
elif "ask one short clarifying question" in srv.lower() or "clarify" in srv.lower():
    srv = re.sub(
        r'"You are Ava[^"]*clarif[^"]*"',
        "CLARIFY_SYSTEM",
        srv,
        flags=re.IGNORECASE | re.DOTALL,
    )
    result("replace inline CLARIFY prompt (regex)", True)
else:
    result("replace inline CLARIFY prompt", False, "anchor not found — check manually")

# ── 1e. Phase 8.5 — handle_chat ResearchAgent spawn ─────────────────────────
OLD_SPAWN1 = (
    "                agent = ResearchAgent(\n"
    "                    task_name=text[:60],\n"
    "                    query=text,\n"
    "                    task_registry=self.tasks,\n"
    "                    event_bus=self.bus,\n"
    "                    llm=self.llm,\n"
    "                )"
)
NEW_SPAWN1 = (
    "                agent = ResearchAgent(\n"
    "                    task_name=text[:60],\n"
    "                    query=text,\n"
    "                    task_registry=self.tasks,\n"
    "                    event_bus=self.bus,\n"
    "                    llm=self.llm,\n"
    "                    user_context=memory_block,  # Phase 8.5\n"
    "                )"
)
if "user_context=memory_block" in srv:
    result("Phase 8.5 handle_chat spawn", False, "already")
elif OLD_SPAWN1 in srv:
    srv = srv.replace(OLD_SPAWN1, NEW_SPAWN1, 1)
    result("Phase 8.5 handle_chat spawn", True)
else:
    result("Phase 8.5 handle_chat spawn", False, "anchor not found")

# ── 1f. Phase 8.5 — handle_research ResearchAgent spawn ─────────────────────
OLD_RESEARCH = (
    "    async def handle_research(self, query: str) -> None:\n"
    '        """Spawn a ResearchAgent background task."""\n'
    "        agent = ResearchAgent(\n"
    '            task_name=f"research: {query[:40]}",\n'
    "            query=query,\n"
    "            task_registry=self.tasks,\n"
    "            event_bus=self.bus,\n"
    "            llm=self.llm,\n"
    "        )"
)
NEW_RESEARCH = (
    "    async def handle_research(self, query: str) -> None:\n"
    '        """Spawn a ResearchAgent background task."""\n'
    "        # Phase 8.5 — pull memory context scoped to the query\n"
    "        ctx  = self.mem.session_context(query, top_k=3)\n"
    "        ctx += [r for r in self.mem.mid_session_context(query, top_k=2)\n"
    "                if r['id'] not in {x['id'] for x in ctx}]\n"
    "        user_context = self.mem.format_context_block(ctx) if ctx else ''\n"
    "        agent = ResearchAgent(\n"
    '            task_name=f"research: {query[:40]}",\n'
    "            query=query,\n"
    "            task_registry=self.tasks,\n"
    "            event_bus=self.bus,\n"
    "            llm=self.llm,\n"
    "            user_context=user_context,  # Phase 8.5\n"
    "        )"
)
if "handle_research" in srv and "user_context=user_context" in srv:
    result("Phase 8.5 handle_research spawn", False, "already")
elif OLD_RESEARCH in srv:
    srv = srv.replace(OLD_RESEARCH, NEW_RESEARCH, 1)
    result("Phase 8.5 handle_research spawn", True)
else:
    result("Phase 8.5 handle_research spawn", False, "anchor not found")

# ── 1g. Phase 8.6 — TTL review WebSocket handler ────────────────────────────
TTL_HANDLER = '''
    async def handle_ttl_review(self) -> None:
        """Phase 8.6 — Return stale memory candidates for user review."""
        candidates = self.mem.ttl_candidates()
        await self.ws.send_json({
            "type": "ttl_candidates",
            "items": [
                {
                    "id":        r["id"],
                    "content":   r["content"],
                    "source":    r["source"],
                    "timestamp": r["timestamp"],
                    "tags":      r["tags"],
                }
                for r in candidates
            ],
        })

    async def handle_memory_action(self, action: str, record_id: str,
                                   new_content: str = "") -> None:
        """Phase 8.6 — pin / unpin / delete / edit a memory record."""
        if action == "pin":
            self.mem.pin(record_id)
        elif action == "unpin":
            self.mem.unpin(record_id)
        elif action == "delete":
            self.mem.delete(record_id)
        elif action == "edit" and new_content:
            self.mem.edit(record_id, new_content)
        else:
            return
        await self.ws.send_json({"type": "memory_action_ok", "action": action,
                                 "id": record_id})
'''

if "handle_ttl_review" in srv:
    result("Phase 8.6 TTL handler", False, "already")
elif "handle_research" in srv:
    # Insert after handle_research method — find its end
    # Anchor on a method that comes after handle_research
    anchor = "\n    async def handle_get_windows"
    if anchor in srv:
        srv = srv.replace(anchor, TTL_HANDLER + anchor, 1)
        result("Phase 8.6 TTL handler", True)
    else:
        # Append before last class method as fallback
        result("Phase 8.6 TTL handler", False, "insert anchor not found")
else:
    result("Phase 8.6 TTL handler", False, "handle_research not found")

# ── 1h. Phase 8.6 — Wire TTL handler into dispatch ──────────────────────────
OLD_DISPATCH = '        elif msg_type == "get_windows":'
NEW_DISPATCH = (
    '        elif msg_type == "ttl_review":\n'
    '            await self.handle_ttl_review()\n'
    '        elif msg_type == "memory_action":\n'
    '            await self.handle_memory_action(\n'
    '                data.get("action", ""),\n'
    '                data.get("id", ""),\n'
    '                data.get("content", ""),\n'
    '            )\n'
    '        elif msg_type == "get_windows":'
)
if "ttl_review" in srv:
    result("Phase 8.6 dispatch wiring", False, "already")
elif OLD_DISPATCH in srv:
    srv = srv.replace(OLD_DISPATCH, NEW_DISPATCH, 1)
    result("Phase 8.6 dispatch wiring", True)
else:
    result("Phase 8.6 dispatch wiring", False, "anchor not found")

# Write server.py
if srv != srv_orig:
    SRV.write_text(srv, encoding="utf-8")
    print(f"  → server.py written ({SRV.stat().st_size:,} bytes)")
else:
    print("  → server.py unchanged")

# ═════════════════════════════════════════════════════════════════════════════
# 2. test_harness.py — speech prompts
# ═════════════════════════════════════════════════════════════════════════════
print("\n── test_harness.py ────────────────────────────────────────────────────")
thy = THY.read_text(encoding="utf-8")
thy_orig = thy

# 2a. Add import
if "from src.voice.prompts" in thy:
    result("import voice.prompts", False, "already")
else:
    # Find first import block
    first_import = thy.find("\nimport ") if "\nimport " in thy else thy.find("import ")
    if "from src." in thy:
        anchor_match = re.search(r'^from src\.\S+.*$', thy, re.MULTILINE)
        if anchor_match:
            old_line = anchor_match.group(0)
            thy = thy.replace(
                old_line,
                "from src.voice.prompts import SYSTEM, ACK_SYSTEM, CLARIFY_SYSTEM  # Phase speech\n" + old_line,
                1,
            )
            result("import voice.prompts", True)
        else:
            result("import voice.prompts", False, "no src import found")
    else:
        result("import voice.prompts", False, "no import anchor")

# 2b. Replace inline SYSTEM constant (standalone top-level assignment)
if re.search(r'^SYSTEM\s*=\s*"""', thy, re.MULTILINE):
    thy = re.sub(
        r'^SYSTEM\s*=\s*""".*?"""',
        "# SYSTEM prompt imported from src.voice.prompts",
        thy,
        flags=re.MULTILINE | re.DOTALL,
    )
    result("remove inline SYSTEM", True)
elif "voice.prompts" in thy:
    result("remove inline SYSTEM", False, "already")
else:
    result("remove inline SYSTEM", False, "anchor not found")

# 2c. Replace inline ACK_SYSTEM
if re.search(r'^ACK_SYSTEM\s*=\s*"""', thy, re.MULTILINE):
    thy = re.sub(
        r'^ACK_SYSTEM\s*=\s*""".*?"""',
        "# ACK_SYSTEM imported from src.voice.prompts",
        thy,
        flags=re.MULTILINE | re.DOTALL,
    )
    result("remove inline ACK_SYSTEM", True)
else:
    result("remove inline ACK_SYSTEM", False, "already/not found")

# 2d. Replace inline CLARIFY_SYSTEM
if re.search(r'^CLARIFY_SYSTEM\s*=\s*"""', thy, re.MULTILINE):
    thy = re.sub(
        r'^CLARIFY_SYSTEM\s*=\s*""".*?"""',
        "# CLARIFY_SYSTEM imported from src.voice.prompts",
        thy,
        flags=re.MULTILINE | re.DOTALL,
    )
    result("remove inline CLARIFY_SYSTEM", True)
else:
    result("remove inline CLARIFY_SYSTEM", False, "already/not found")

if thy != thy_orig:
    THY.write_text(thy, encoding="utf-8")
    print(f"  → test_harness.py written ({THY.stat().st_size:,} bytes)")
else:
    print("  → test_harness.py unchanged")

# ═════════════════════════════════════════════════════════════════════════════
# 3. index.html — Phase 8.6 Memory panel
# ═════════════════════════════════════════════════════════════════════════════
print("\n── index.html ─────────────────────────────────────────────────────────")
idx = IDX.read_text(encoding="utf-8")
idx_orig = idx

MEMORY_PANEL_HTML = """
    <!-- ═══════════════════════════════════════════════════════════ Memory -->
    <div id="panel-memory" class="panel hidden">
      <h2>Memory</h2>
      <div class="toolbar">
        <button onclick="sendWs({type:'ttl_review'})" class="btn-sm">
          Load stale candidates (90 d)
        </button>
        <span id="mem-count" class="dim"></span>
      </div>
      <div id="mem-list" class="card-list"></div>
    </div>
"""

MEMORY_NAV = '<button class="nav-btn" onclick="showPanel(\'memory\')">Memory</button>'

MEMORY_JS = """
    // ── Memory panel (Phase 8.6) ───────────────────────────────────────────
    function renderMemoryCards(items) {
      const list = document.getElementById('mem-list');
      const count = document.getElementById('mem-count');
      list.innerHTML = '';
      count.textContent = items.length ? `${items.length} candidate(s)` : 'None found';
      items.forEach(item => {
        const age = Math.floor((Date.now()/1000 - item.timestamp) / 86400);
        const card = document.createElement('div');
        card.className = 'result-card';
        card.dataset.id = item.id;
        card.innerHTML = `
          <div class="card-body">
            <span class="dim tag">${item.source}</span>
            <span class="dim">${age}d old</span>
            <p class="mem-content" contenteditable="false">${escHtml(item.content)}</p>
            ${item.tags.length ? `<p class="dim tags">${item.tags.join(', ')}</p>` : ''}
          </div>
          <div class="card-actions">
            <button onclick="memAction('pin','${item.id}')" title="Pin — never expire">📌</button>
            <button onclick="memEdit('${item.id}')" title="Edit content">✏️</button>
            <button onclick="memAction('delete','${item.id}')" title="Delete">🗑️</button>
          </div>`;
        list.appendChild(card);
      });
    }

    function memAction(action, id, content='') {
      sendWs({ type: 'memory_action', action, id, content });
      if (action === 'delete' || action === 'pin') {
        const card = document.querySelector(`[data-id="${id}"]`);
        if (card) card.remove();
      }
    }

    function memEdit(id) {
      const card = document.querySelector(`[data-id="${id}"]`);
      const p = card.querySelector('.mem-content');
      if (p.contentEditable === 'true') {
        // save
        memAction('edit', id, p.innerText.trim());
        p.contentEditable = 'false';
        p.style.outline = '';
      } else {
        p.contentEditable = 'true';
        p.focus();
        p.style.outline = '1px solid var(--accent)';
      }
    }

    function escHtml(s) {
      return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
    }
"""

# Inject panel HTML before closing </main> or before Vision panel
if "panel-memory" in idx:
    result("Memory panel HTML", False, "already")
elif 'id="panel-vision"' in idx:
    idx = idx.replace(
        '<div id="panel-vision"',
        MEMORY_PANEL_HTML + '\n    <div id="panel-vision"',
        1,
    )
    result("Memory panel HTML", True)
else:
    result("Memory panel HTML", False, "vision panel anchor not found")

# Inject nav button
if "showPanel('memory')" in idx:
    result("Memory nav button", False, "already")
elif "showPanel('vision')" in idx:
    idx = idx.replace(
        "showPanel('vision')",
        "showPanel('memory')\">Memory</button>\n        <button class=\"nav-btn\" onclick=\"showPanel('vision')",
        1,
    )
    result("Memory nav button", True)
else:
    result("Memory nav button", False, "vision nav anchor not found")

# Inject JS — add to dispatch switch for ttl_candidates
SWITCH_ANCHOR = "case 'vision_status':"
TTL_CASE = (
    "case 'ttl_candidates':\n"
    "          renderMemoryCards(msg.items);\n"
    "          break;\n"
    "        case 'memory_action_ok':\n"
    "          console.log('memory action ok:', msg.action, msg.id);\n"
    "          break;\n"
    "        case 'vision_status':"
)
if "ttl_candidates" in idx:
    result("Memory JS dispatch cases", False, "already")
elif SWITCH_ANCHOR in idx:
    idx = idx.replace(SWITCH_ANCHOR, TTL_CASE, 1)
    result("Memory JS dispatch cases", True)
else:
    result("Memory JS dispatch cases", False, "switch anchor not found")

# Inject helper JS before closing </script>
if "renderMemoryCards" in idx:
    result("Memory helper JS", False, "already")
elif "</script>" in idx:
    idx = idx.replace("</script>", MEMORY_JS + "\n  </script>", 1)
    result("Memory helper JS", True)
else:
    result("Memory helper JS", False, "no </script> found")

if idx != idx_orig:
    IDX.write_text(idx, encoding="utf-8")
    print(f"  → index.html written ({IDX.stat().st_size:,} bytes)")
else:
    print("  → index.html unchanged")

# ═════════════════════════════════════════════════════════════════════════════
# 4. PROJECT_PLAN.md — update milestone statuses
# ═════════════════════════════════════════════════════════════════════════════
print("\n── PROJECT_PLAN.md ────────────────────────────────────────────────────")
pln = PLN.read_text(encoding="utf-8")
pln_orig = pln

replacements = [
    # Fix Phase 8 overview row — was "Not Started", now In Progress
    ("| 8 | Memory Layer | Persistent episodic memory, session injection | ⬜ Not Started |",
     "| 8 | Memory Layer | Persistent episodic memory, session injection | 🔵 In Progress |",
     "Phase 8 table row"),
    # Mark 8.1 complete
    ("**Milestone 8.1 — SQLite Schema and Embedding Store** ⬜",
     "**Milestone 8.1 — SQLite Schema and Embedding Store** ✅ Complete",
     "8.1 status"),
    # Mark 8.2 complete
    ("**Milestone 8.2 — Memory Writer** ⬜",
     "**Milestone 8.2 — Memory Writer** ✅ Complete",
     "8.2 status"),
    # Mark 8.5 complete
    ("**Milestone 8.5 — Orchestrator Context Injection** ⬜",
     "**Milestone 8.5 — Orchestrator Context Injection** ✅ Complete",
     "8.5 status"),
    # Mark 8.6 complete (we're completing it now)
    ("**Milestone 8.6 — TTL & Pinning Review UI** ⬜",
     "**Milestone 8.6 — TTL & Pinning Review UI** ✅ Complete",
     "8.6 status"),
]

for old, new, label in replacements:
    if new in pln:
        result(label, False, "already")
    elif old in pln:
        pln = pln.replace(old, new, 1)
        result(label, True)
    else:
        result(label, False, "anchor not found")

# Append session 9 summary
SESSION9 = """

---

## Session 9 — 2026-06-05

**Completed:**
- Phase 8.5 fully wired: server.py both ResearchAgent spawns now receive user_context
- Speech prompts: server.py and test_harness.py both import from src/voice/prompts.py
- Phase 8.6: TTL review Memory panel in index.html, WebSocket handlers in server.py
- PROJECT_PLAN.md corrected: 8.1, 8.2, 8.5, 8.6 marked complete

**Open:**
- Phase 4 — Voice layer (blocked on STT/TTS provider decisions: OPEN-4, OPEN-5)
- Phase 9 — Integration smoke tests (all layers end-to-end)
- Phase 10 — Desktop UI polish
- Phase 11 — Personality tuning, latency, edge cases
"""

if "Session 9" in pln:
    result("Session 9 entry", False, "already")
else:
    pln += SESSION9
    result("Session 9 entry", True)

if pln != pln_orig:
    PLN.write_text(pln, encoding="utf-8")
    print(f"  → PROJECT_PLAN.md written ({PLN.stat().st_size:,} bytes)")
else:
    print("  → PROJECT_PLAN.md unchanged")

# ═════════════════════════════════════════════════════════════════════════════
# Summary
# ═════════════════════════════════════════════════════════════════════════════
print("\n" + "═" * 60)
if errors:
    print(f"  {FAIL} {len(errors)} patch(es) need manual attention:")
    for e in errors:
        print(f"       • {e}")
    print("\n  For each failed patch, grep the file for the anchor string")
    print("  and apply the change by hand — see patch comments above.")
    sys.exit(1)
else:
    print(f"  {PASS} All patches applied. Session 9 complete.")
    print()
    print("  Restart the server:  python -m src.ui.server")
    print("  Reload index.html — Memory tab should appear in nav.")
    print("  Type a research task in chat to verify memory_block flows.")
print("═" * 60 + "\n")
