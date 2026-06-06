"""Phase 8.5 — pass memory_block as user_context when spawning ResearchAgent in server.py."""
import pathlib

path = pathlib.Path(r'C:\Users\john\Documents\ClaudeUSEpc\ava\src\ui\server.py')
src  = path.read_text(encoding='utf-8')

# ── 1. ACKNOWLEDGE_AND_WORK branch in handle_chat ────────────────────────────
OLD1 = (
    '                agent = ResearchAgent(\n'
    '                    task_name=text[:60],\n'
    '                    query=text,\n'
    '                    task_registry=self.tasks,\n'
    '                    event_bus=self.bus,\n'
    '                    llm=self.llm,\n'
    '                )'
)
NEW1 = (
    '                agent = ResearchAgent(\n'
    '                    task_name=text[:60],\n'
    '                    query=text,\n'
    '                    task_registry=self.tasks,\n'
    '                    event_bus=self.bus,\n'
    '                    llm=self.llm,\n'
    '                    user_context=memory_block,  # Phase 8.5\n'
    '                )'
)
assert OLD1 in src, 'MISS 1'
src = src.replace(OLD1, NEW1, 1)
print('OK 1: ACKNOWLEDGE_AND_WORK agent spawn')

# ── 2. handle_research() — Research panel spawns agent directly ───────────────
OLD2 = (
    '    async def handle_research(self, query: str) -> None:\n'
    '        """Spawn a ResearchAgent background task."""\n'
    '        agent = ResearchAgent(\n'
    '            task_name=f"research: {query[:40]}",\n'
    '            query=query,\n'
    '            task_registry=self.tasks,\n'
    '            event_bus=self.bus,\n'
    '            llm=self.llm,\n'
    '        )'
)
NEW2 = (
    '    async def handle_research(self, query: str) -> None:\n'
    '        """Spawn a ResearchAgent background task."""\n'
    '        # Phase 8.5 — pull memory context scoped to the query\n'
    '        ctx_records  = self.mem.session_context(query, top_k=3)\n'
    '        ctx_records += [r for r in self.mem.mid_session_context(query, top_k=2)\n'
    '                        if r["id"] not in {x["id"] for x in ctx_records}]\n'
    '        user_context = self.mem.format_context_block(ctx_records) if ctx_records else ""\n'
    '        agent = ResearchAgent(\n'
    '            task_name=f"research: {query[:40]}",\n'
    '            query=query,\n'
    '            task_registry=self.tasks,\n'
    '            event_bus=self.bus,\n'
    '            llm=self.llm,\n'
    '            user_context=user_context,  # Phase 8.5\n'
    '        )'
)
assert OLD2 in src, 'MISS 2'
src = src.replace(OLD2, NEW2, 1)
print('OK 2: handle_research agent spawn')

path.write_text(src, encoding='utf-8')
print(f'Done. server.py {path.stat().st_size} bytes')
