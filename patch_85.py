"""Phase 8.5 — add user_context param to ResearchAgent and inject into prompt."""
import pathlib

path = pathlib.Path(r'C:\Users\john\Documents\ClaudeUSEpc\ava\src\brain\agent.py')
src  = path.read_text(encoding='utf-8')

# 1. Add user_context to __init__ signature and body
OLD1 = (
    '    def __init__(\n'
    '        self,\n'
    '        task_name:     str,\n'
    '        query:         str,\n'
    '        task_registry: ITaskRegistry,\n'
    '        event_bus:     IEventBus,\n'
    '        llm:           Any,          # GeminiClient | MockLLMClient\n'
    '    ) -> None:\n'
    '        # Register first — caller gets task_id immediately, no async wait.\n'
    '        self._task:     Task         = task_registry.register(task_name)\n'
    '        self._query:    str          = query\n'
    '        self._registry: ITaskRegistry = task_registry\n'
    '        self._bus:      IEventBus    = event_bus\n'
    '        self._llm:      Any          = llm\n'
    '        self._thread:   threading.Thread | None = None'
)
NEW1 = (
    '    def __init__(\n'
    '        self,\n'
    '        task_name:     str,\n'
    '        query:         str,\n'
    '        task_registry: ITaskRegistry,\n'
    '        event_bus:     IEventBus,\n'
    '        llm:           Any,          # GeminiClient | MockLLMClient\n'
    '        user_context:  str = "",     # Phase 8.5 — scoped memory summary for this task\n'
    '    ) -> None:\n'
    '        # Register first — caller gets task_id immediately, no async wait.\n'
    '        self._task:         Task          = task_registry.register(task_name)\n'
    '        self._query:        str           = query\n'
    '        self._user_context: str           = user_context\n'
    '        self._registry:     ITaskRegistry = task_registry\n'
    '        self._bus:          IEventBus     = event_bus\n'
    '        self._llm:          Any           = llm\n'
    '        self._thread:       threading.Thread | None = None'
)
assert OLD1 in src, 'MISS 1'
src = src.replace(OLD1, NEW1, 1)
print('OK 1: __init__ signature + body')

# 2. In _run(), prepend user_context to the LLM call
OLD2 = (
    '        try:\n'
    '            print(f"[ResearchAgent] Working on \'{task_name}\' \u2026")\n'
    '            result: str = self._llm.generate(self._query, system=RESEARCH_SYSTEM)'
)
NEW2 = (
    '        try:\n'
    '            print(f"[ResearchAgent] Working on \'{task_name}\' \u2026")\n'
    '            # Phase 8.5 — inject scoped memory context if provided\n'
    '            prompt = self._query\n'
    '            if self._user_context:\n'
    '                prompt = (\n'
    '                    f"[Relevant context about the user:\\n{self._user_context}]\\n\\n"\n'
    '                    f"{self._query}"\n'
    '                )\n'
    '            result: str = self._llm.generate(prompt, system=RESEARCH_SYSTEM)'
)
assert OLD2 in src, 'MISS 2'
src = src.replace(OLD2, NEW2, 1)
print('OK 2: _run() prompt injection')

path.write_text(src, encoding='utf-8')
print(f'Done. agent.py {path.stat().st_size} bytes')
