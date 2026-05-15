"""
Advanced Code Review Agent - uses Claude's built-in tools to read files
for deeper context beyond just the diff.

Usage:
    python review_agent_advanced.py --base main
    python review_agent_advanced.py --base main --cwd /path/to/repo
"""

import argparse
import asyncio
import subprocess
import sys

from claude_code_sdk import query, ClaudeCodeOptions


def run_git(args: list[str], cwd: str | None = None) -> str:
    result = subprocess.run(
        ["git"] + args, capture_output=True, text=True, cwd=cwd
    )
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed:\n{result.stderr}")
    return result.stdout.strip()


REVIEW_SYSTEM_PROMPT = """\
You are a senior code reviewer with access to the full repository.

Your workflow:
1. Read the diff provided by the user.
2. Use the Read tool to examine the FULL content of changed files for context.
3. If needed, use Bash(git log) to understand recent history.
4. Produce a structured review.

For each issue:
- **Severity**: critical / warning / suggestion
- **Location**: file:line
- **Problem**: what's wrong
- **Fix**: suggested code change

End with: APPROVE | REQUEST_CHANGES | NEEDS_DISCUSSION + rationale.

Focus on bugs, security, performance, error handling. Skip style nitpicks.
"""


async def run_review(base: str | None, cwd: str | None) -> None:
    cwd = cwd or "."

    # Get diff
    args = ["diff"]
    if base:
        args.append(f"{base}...HEAD")
    else:
        staged = run_git(["diff", "--cached"], cwd=cwd)
        if staged:
            diff = staged
        else:
            diff = run_git(["diff"], cwd=cwd)

    if base:
        diff = run_git(args, cwd=cwd)

    if not diff:
        print("No changes to review.", file=sys.stderr)
        sys.exit(0)

    changed = run_git(
        ["diff", "--name-only"] + (([f"{base}...HEAD"] if base else [])),
        cwd=cwd,
    )
    print(f"Reviewing: {changed}", file=sys.stderr)

    # Allow Claude to read files and run git commands for deeper analysis
    options = ClaudeCodeOptions(
        system_prompt=REVIEW_SYSTEM_PROMPT,
        max_turns=10,  # Allow multiple tool-use rounds
        allowed_tools=["Read", "Bash"],  # Can read files + run git commands
        cwd=cwd,
    )

    prompt = f"""\
Review these code changes. Use the Read tool to examine full file context \
where needed.

**Changed files:**
{changed}

**Diff:**
```diff
{diff}
```
"""

    # Stream output
    async for message in query(prompt=prompt, options=options):
        if hasattr(message, "content"):
            for block in message.content:
                if hasattr(block, "text"):
                    print(block.text, end="", flush=True)
    print()  # Final newline


def main():
    parser = argparse.ArgumentParser(description="Advanced code review agent")
    parser.add_argument("--base", default=None, help="Base branch (e.g. main)")
    parser.add_argument("--cwd", default=None, help="Git repo path")
    args = parser.parse_args()
    asyncio.run(run_review(base=args.base, cwd=args.cwd))


if __name__ == "__main__":
    main()
