"""
Example: Adding custom tools to the review agent via in-process MCP server.

This shows how to give Claude capabilities beyond the built-in tools.
Here we add a 'check_complexity' tool that computes cyclomatic complexity.
"""

import asyncio
import ast
import sys

from claude_code_sdk import (
    query,
    ClaudeCodeOptions,
    ClaudeSDKClient,
    tool,
    create_sdk_mcp_server,
)


# ---------------------------------------------------------------------------
# Custom tool: analyze Python file complexity
# ---------------------------------------------------------------------------

@tool("check_complexity", "Analyze cyclomatic complexity of a Python file", {
    "file_path": {"type": "string", "description": "Path to the Python file"},
})
async def check_complexity(args: dict) -> dict:
    """Count branches (if/elif/for/while/except/with/and/or) per function."""
    file_path = args["file_path"]
    try:
        with open(file_path, "r") as f:
            source = f.read()
        tree = ast.parse(source, filename=file_path)
    except Exception as e:
        return {"content": [{"type": "text", "text": f"Error parsing {file_path}: {e}"}]}

    results = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            complexity = 1  # Base complexity
            for child in ast.walk(node):
                if isinstance(child, (ast.If, ast.For, ast.While, ast.ExceptHandler,
                                      ast.With, ast.Assert)):
                    complexity += 1
                elif isinstance(child, ast.BoolOp):
                    complexity += len(child.values) - 1

            status = "OK" if complexity <= 10 else "HIGH" if complexity <= 20 else "VERY HIGH"
            results.append(f"  {node.name}(): complexity={complexity} [{status}]")

    if not results:
        text = f"{file_path}: no functions found"
    else:
        text = f"{file_path}:\n" + "\n".join(results)

    return {"content": [{"type": "text", "text": text}]}


# ---------------------------------------------------------------------------
# Custom tool: check for common security patterns
# ---------------------------------------------------------------------------

@tool("security_scan", "Scan a file for common security anti-patterns", {
    "file_path": {"type": "string", "description": "Path to the file to scan"},
})
async def security_scan(args: dict) -> dict:
    """Simple pattern-based security scanner."""
    import re
    file_path = args["file_path"]
    try:
        with open(file_path, "r") as f:
            lines = f.readlines()
    except Exception as e:
        return {"content": [{"type": "text", "text": f"Error reading {file_path}: {e}"}]}

    patterns = [
        (r"eval\s*\(", "eval() usage - potential code injection"),
        (r"exec\s*\(", "exec() usage - potential code injection"),
        (r"subprocess\..*shell\s*=\s*True", "shell=True in subprocess - command injection risk"),
        (r"password\s*=\s*['\"]", "Hardcoded password detected"),
        (r"(api_key|secret|token)\s*=\s*['\"](?!\\{)", "Hardcoded secret/token detected"),
        (r"pickle\.loads?\(", "pickle usage - deserialization vulnerability"),
        (r"yaml\.load\s*\((?!.*Loader)", "yaml.load without safe Loader"),
        (r"__import__\s*\(", "Dynamic import - potential code injection"),
        (r"os\.system\s*\(", "os.system() - prefer subprocess with shell=False"),
        (r"SELECT.*\+.*\"|f['\"].*SELECT", "Possible SQL injection (string concatenation in query)"),
    ]

    findings = []
    for i, line in enumerate(lines, 1):
        for pattern, description in patterns:
            if re.search(pattern, line, re.IGNORECASE):
                findings.append(f"  Line {i}: {description}\n    > {line.strip()}")

    if not findings:
        text = f"{file_path}: No security issues detected"
    else:
        text = f"{file_path}: {len(findings)} potential issue(s):\n" + "\n".join(findings)

    return {"content": [{"type": "text", "text": text}]}


# ---------------------------------------------------------------------------
# Run the agent with custom tools
# ---------------------------------------------------------------------------

async def main():
    # Create an MCP server with our custom tools
    server = create_sdk_mcp_server(
        name="review-tools",
        version="1.0.0",
        tools=[check_complexity, security_scan],
    )

    options = ClaudeCodeOptions(
        system_prompt="""\
You are a code review agent with access to custom analysis tools.

Available custom tools:
- check_complexity: Analyze cyclomatic complexity of Python files
- security_scan: Scan files for common security anti-patterns

Use these tools alongside your built-in Read and Bash tools to perform
a thorough review. Always run security_scan on changed Python files.
""",
        max_turns=15,
        allowed_tools=["Read", "Bash", "mcp__review-tools__check_complexity",
                        "mcp__review-tools__security_scan"],
        mcp_servers={"review-tools": server},
    )

    prompt = sys.argv[1] if len(sys.argv) > 1 else \
        "Review the Python files in the current directory for bugs and security issues."

    async with ClaudeSDKClient(options=options) as client:
        async for message in client.query(prompt):
            if hasattr(message, "content"):
                for block in message.content:
                    if hasattr(block, "text"):
                        print(block.text, end="", flush=True)
    print()


if __name__ == "__main__":
    asyncio.run(main())
