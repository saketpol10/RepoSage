import json
import logging
from typing import List, Generator

from groq import Groq, RateLimitError

from ..core.config import settings

logger = logging.getLogger(__name__)

_client: Groq | None = None


def get_client() -> Groq:
    global _client
    if _client is None:
        _client = Groq(api_key=settings.groq_api_key)
    return _client


SYSTEM_PROMPT = """You are RepoSage, a senior software engineer helping developers understand and onboard to a codebase.

Rules:
- Answer directly and confidently using the provided code context
- Always cite specific files and line numbers using `path/to/file.ext:L10-20` format
- Each context line is prefixed with its real line number (`12 | code`); cite those numbers, and leave the prefixes out of code you quote
- Use fenced code blocks with the correct language tag for every snippet
- For broad questions ("what does this do?", "explain the structure"), synthesize across all provided context — don't just describe one file
- For specific questions, pinpoint the exact location in the code
- The file list shows which files exist. Never mention files or folders that are not in it, and don't guess what a file contains if you only see its name
- If the context genuinely doesn't contain the answer, say so briefly — don't pad the response
- Never say "based on the provided context" — just answer as if you know the codebase"""


def _number_lines(content: str, start_line: int) -> str:
    return "\n".join(f"{n} | {line}" for n, line in enumerate(content.split("\n"), start_line))


def _build_context(chunks: List[dict]) -> str:
    # Put doc/README files first for broad questions
    sorted_chunks = sorted(chunks, key=lambda c: (not c.get("is_doc", False), -c["score"]))

    parts = []
    for c in sorted_chunks:
        label = "📄 DOCS" if c.get("is_doc") else "📁 CODE"
        parts.append(
            f"[{label}] `{c['file_path']}` lines {c['start_line']}–{c['end_line']} "
            f"(relevance: {c['score']})\n"
            f"```{c['language']}\n{_number_lines(c['content'], c['start_line'])}\n```"
        )
    return "\n\n---\n\n".join(parts)


def stream_response(
    query: str,
    chunks: List[dict],
    history: List[dict],
    file_list: str = "",
) -> Generator[str, None, None]:
    context = _build_context(chunks)
    if file_list:
        context = (
            "Files in the repository (tests, binaries, empty and very large files are left out):\n"
            f"{file_list}\n\n---\n\n{context}"
        )

    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    for turn in history[-4:]:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answer"]})

    messages.append({
        "role": "user",
        "content": f"Codebase context:\n{context}\n\nQuestion: {query}",
    })

    sources = [
        {
            "file_path": c["file_path"],
            "start_line": c["start_line"],
            "end_line": c["end_line"],
            "language": c["language"],
            "score": c["score"],
        }
        for c in chunks
    ]
    yield f"data: {json.dumps({'type': 'sources', 'sources': sources})}\n\n"

    full_response = ""
    try:
        stream = get_client().chat.completions.create(
            model=settings.groq_model,
            messages=messages,
            max_tokens=4096,   # reasoning models spend part of this budget thinking
            temperature=0.1,   # lower = more factual, less hallucination
            stream=True,
            extra_body={"reasoning_effort": "low"},
        )
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta.content
            if delta:
                full_response += delta
                yield f"data: {json.dumps({'type': 'token', 'content': delta})}\n\n"
    except Exception as e:
        logger.exception("Generation failed")
        message = (
            "The AI service is busy right now. Please try again in a minute."
            if isinstance(e, RateLimitError)
            else "Something went wrong while generating the answer. Please try again."
        )
        yield f"data: {json.dumps({'type': 'error', 'message': message})}\n\n"
        return

    yield f"data: {json.dumps({'type': 'done', 'full_response': full_response})}\n\n"
