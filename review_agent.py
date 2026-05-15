"""
Auto Code Review Agent using Claude Agent SDK.

Usage:
    # Review staged changes
    python review_agent.py

    # Review changes against a specific branch
    python review_agent.py --base main

    # Review a specific file
    python review_agent.py --file src/app.py

    # Output as JSON
    python review_agent.py --format json
"""

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

from claude_code_sdk import query, ClaudeCodeOptions


# ---------------------------------------------------------------------------
# Git helpers
# ---------------------------------------------------------------------------

def run_git(args: list[str], cwd: str | None = None) -> str:
    """Run a git command and return stdout."""
    result = subprocess.run(
        ["git"] + args,
        capture_output=True,
        text=True,
        cwd=cwd,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout.strip()


def get_diff(base: str | None = None, file: str | None = None, cwd: str | None = None) -> str:
    """Get the diff to review."""
    args = ["diff"]
    if base:
        args.append(f"{base}...HEAD")
    else:
        # Default: staged changes, fall back to unstaged
        staged = run_git(["diff", "--cached"], cwd=cwd)
        if staged:
            return staged
        # No staged changes, show unstaged
    if file:
        args += ["--", file]
    return run_git(args, cwd=cwd)


def get_changed_files(base: str | None = None, cwd: str | None = None) -> list[str]:
    """List changed file names."""
    args = ["diff", "--name-only"]
    if base:
        args.append(f"{base}...HEAD")
    else:
        staged = run_git(["diff", "--cached", "--name-only"], cwd=cwd)
        if staged:
            return staged.splitlines()
    return run_git(args, cwd=cwd).splitlines()


# ---------------------------------------------------------------------------
# Review prompt
# ---------------------------------------------------------------------------

REVIEW_SYSTEM_PROMPT = """\
You are a senior code reviewer. Analyze the provided code diff and produce a \
structured review. For each issue found, include:

1. **Severity**: critical / warning / suggestion / nitpick
2. **File and line**: where the issue is
3. **Description**: what the problem is
4. **Fix**: how to fix it (with code if helpful)

Focus on:
- Bugs and logic errors
- Security vulnerabilities (injection, XSS, auth issues, secrets in code)
- Performance problems
- Error handling gaps
- Race conditions or concurrency issues
- API misuse

Do NOT comment on:
- Minor style preferences (unless they hide bugs)
- Missing comments on self-explanatory code
- Import ordering

At the end, give an overall summary: APPROVE, REQUEST_CHANGES, or NEEDS_DISCUSSION, \
with a one-paragraph rationale.
"""


def build_review_prompt(diff: str, changed_files: list[str]) -> str:
    """Build the prompt sent to Claude."""
    files_list = "\n".join(f"  - {f}" for f in changed_files)
    return f"""\
Review the following code changes.

**Changed files:**
{files_list}

**Diff:**
```diff
{diff}
```

Provide your structured review now.
"""


# ---------------------------------------------------------------------------
# Agent runner
# ---------------------------------------------------------------------------

async def run_review(
    base: str | None,
    file: str | None,
    cwd: str | None,
    output_format: str,
) -> None:
    cwd = cwd or "."

    # 1. Gather diff
    print("Gathering changes...", file=sys.stderr)
    try:
        diff = get_diff(base=base, file=file, cwd=cwd)
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    if not diff:
        print("No changes to review.", file=sys.stderr)
        sys.exit(0)

    changed_files = get_changed_files(base=base, cwd=cwd)
    print(f"Reviewing {len(changed_files)} file(s)...", file=sys.stderr)

    # 2. Build prompt
    prompt = build_review_prompt(diff, changed_files)

    # 3. Configure SDK options
    options = ClaudeCodeOptions(
        system_prompt=REVIEW_SYSTEM_PROMPT,
        max_turns=1,  # Single-turn review, no tool use needed
    )

    # 4. Stream the review from Claude
    review_text = ""
    async for message in query(prompt=prompt, options=options):
        # message is an AssistantMessage or similar
        if hasattr(message, "content"):
            for block in message.content:
                if hasattr(block, "text"):
                    review_text += block.text

    # 5. Output
    if output_format == "json":
        print(json.dumps({
            "changed_files": changed_files,
            "review": review_text,
        }, indent=2, ensure_ascii=False))
    else:
        print(review_text)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Auto code review agent powered by Claude")
    parser.add_argument("--base", default=None, help="Base branch to diff against (e.g. main)")
    parser.add_argument("--file", default=None, help="Review only a specific file")
    parser.add_argument("--cwd", default=None, help="Working directory of the git repo")
    parser.add_argument("--format", dest="output_format", choices=["text", "json"], default="text")
    args = parser.parse_args()

    asyncio.run(run_review(
        base=args.base,
        file=args.file,
        cwd=args.cwd,
        output_format=args.output_format,
    ))


if __name__ == "__main__":
    main()
