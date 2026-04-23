# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Running the Application

```bash
# Install dependencies (no requirements.txt — install manually)
pip install google-genai python-dotenv

# Run the CLI
python financialresearchpro.py
```

Requires a `.env` file with:
```
GEMINI_API_KEY=...
GEMINI_MODEL=...
SERPER_API_KEY=...
```

## Architecture

Single-file Python application (`financialresearchpro.py`) implementing an agentic research loop.

**Flow:**
1. `agent_driver()` — CLI entry point, prompts for company name and research type
2. Research type maps to a prompt builder (`companyOverview()`, `latestNews()`) that constructs the user query
3. `run_agent(system_prompt, user_query)` — main loop (max 5 iterations) maintaining a conversation history list
4. Each iteration: calls `call_gemini()` → `parse_llm_response()` → either returns `{"answer": ...}` (done) or `{"tool_name": ..., "tool_args": ...}` (execute tool)
5. Tool execution calls `call_serper()` for web search; result is appended to conversation history and the loop continues

**LLM interaction model:** The agent uses a single growing prompt string (not native multi-turn API calls) — `run_agent()` manually concatenates all turns into one string passed to `call_gemini()`.

## Known Issues

- `call_serper()` has a hardcoded `"q": "apple inc"` instead of using the `query` parameter — the search query is never actually passed through.
- `run_agent()` line ~208 has a `breakpoint()` call that will pause execution on every tool invocation.
- Tool dispatch calls `tool_name(**tool_args)` where `tool_name` is a string, not a function reference — tool execution will always raise `TypeError`.
- Research and Financial Data menu options (3 and 4) are unimplemented stubs.
- Agent returns `None` silently if `max_iterations` is reached without a final answer.
