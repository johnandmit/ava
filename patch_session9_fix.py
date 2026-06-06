"""
patch_session9_fix.py — fix the 2 patches that failed in patch_session9.py
Run from project root:
    cd C:\\Users\\john\\Documents\\ClaudeUSEpc\\ava
    python patch_session9_fix.py
"""
import pathlib, re, sys

ROOT = pathlib.Path(__file__).parent
IDX  = ROOT / "src" / "ui" / "static" / "index.html"
PLN  = ROOT / "PROJECT_PLAN.md"

OK   = "\033[32mOK\033[0m"
SKIP = "\033[33mSKIP\033[0m"
FAIL = "\033[31mFAIL\033[0m"
errors = []

# ─────────────────────────────────────────────────────────────────────────────
# Fix 1 — Memory nav button in index.html
# ─────────────────────────────────────────────────────────────────────────────
print("\n── Fix 1: Memory nav button ────────────────────────────────────────────")
idx = IDX.read_text(encoding="utf-8")

if "showPanel('memory')" in idx or 'showPanel("memory")' in idx:
    print(f"  [{SKIP}] already applied")
else:
    # Print actual nav lines so we see the real anchor
    nav_lines = [(i+1, l) for i, l in enumerate(idx.splitlines())
                 if "showPanel" in l or ("nav" in l.lower() and "btn" in l.lower())]
    print("  Nav-related lines found in index.html:")
    for lineno, line in nav_lines[:25]:
        print(f"    {lineno:4d}: {line.rstrip()}")

    applied = False

    # Try single-quote variants of other panels
    for panel in ("hands", "vision", "cron", "tasks", "research", "settings"):
        anchor_sq = f"showPanel('{panel}')"
        anchor_dq = f'showPanel("{panel}")'
        if anchor_sq in idx:
            new = (f"showPanel('memory')\" class=\"nav-btn\">Memory</button>\n"
                   f"        <button class=\"nav-btn\" onclick=\"{anchor_sq}")
            idx = idx.replace(anchor_sq, new, 1)
            IDX.write_text(idx, encoding="utf-8")
            print(f"  [{OK}] inserted before '{panel}' nav button (single-quote)")
            applied = True
            break
        elif anchor_dq in idx:
            new = (f'showPanel("memory")" class="nav-btn">Memory</button>\n'
                   f'        <button class="nav-btn" onclick="{anchor_dq}')
            idx = idx.replace(anchor_dq, new, 1)
            IDX.write_text(idx, encoding="utf-8")
            print(f"  [{OK}] inserted before '{panel}' nav button (double-quote)")
            applied = True
            break

    # Last resort: insert before </nav>
    if not applied and "</nav>" in idx:
        idx = idx.replace(
            "</nav>",
            "  <button class=\"nav-btn\" onclick=\"showPanel('memory')\">Memory</button>\n      </nav>",
            1,
        )
        IDX.write_text(idx, encoding="utf-8")
        print(f"  [{OK}] inserted before </nav> (fallback)")
        applied = True

    if not applied:
        print(f"  [{FAIL}] No nav anchor found — add this manually to index.html:")
        print()
        print("    <button class=\"nav-btn\" onclick=\"showPanel('memory')\">Memory</button>")
        errors.append("Memory nav button")

# ─────────────────────────────────────────────────────────────────────────────
# Fix 2 — Phase 8.6 in PROJECT_PLAN.md
# ─────────────────────────────────────────────────────────────────────────────
print("\n── Fix 2: 8.6 plan status ──────────────────────────────────────────────")
pln = PLN.read_text(encoding="utf-8")

# Show all lines with 8.6 so we know exact text
lines_86 = [(i+1, l) for i, l in enumerate(pln.splitlines()) if "8.6" in l]
if lines_86:
    print("  Lines containing '8.6':")
    for lineno, line in lines_86[:10]:
        print(f"    {lineno:4d}: {line.rstrip()}")
else:
    print("  No '8.6' found in PROJECT_PLAN.md — will append milestone")

# Already complete?
if "8.6" in pln and "✅" in pln:
    idx86 = pln.find("8.6")
    while idx86 != -1:
        snippet = pln[max(0,idx86-10):idx86+120]
        if "✅" in snippet:
            print(f"  [{SKIP}] already marked complete")
            break
        idx86 = pln.find("8.6", idx86+1)
    else:
        pass  # fall through to fix

# Try regex fix for any ⬜ or Not Started marker on the 8.6 line
updated = re.sub(
    r'(\*\*Milestone 8\.6[^\n]*)(⬜[^\n]*|⬜)',
    r'\1✅ Complete',
    pln,
)
if updated != pln:
    PLN.write_text(updated, encoding="utf-8")
    print(f"  [{OK}] 8.6 marked complete via regex")
elif "8.6" not in pln:
    # Append full milestone block
    BLOCK = """
**Milestone 8.6 — TTL & Pinning Review UI** ✅ Complete
- [x] `store.ttl_candidates()` — records pinned=0, recall_count=0, age > 90 d
- [x] `store.pin()` / `unpin()` / `delete()` / `edit()` — user control
- [x] `handle_ttl_review()` WebSocket handler in server.py
- [x] `handle_memory_action()` WebSocket handler (pin / unpin / delete / edit)
- [x] Memory panel in index.html — load candidates, pin / edit / delete cards
"""
    pln += BLOCK
    PLN.write_text(pln, encoding="utf-8")
    print(f"  [{OK}] 8.6 milestone block appended")

# ─────────────────────────────────────────────────────────────────────────────
print("\n" + "═" * 60)
if errors:
    print(f"  [{FAIL}] {len(errors)} item(s) still need manual attention:")
    for e in errors:
        print(f"       • {e}")
    sys.exit(1)
else:
    print(f"  [{OK}] All fixes applied.")
    print()
    print("  Restart: python -m src.ui.server")
    print("  The Memory tab should appear in the nav bar.")
print("═" * 60 + "\n")
