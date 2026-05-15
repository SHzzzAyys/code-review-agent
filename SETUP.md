# Code Review Agent — GitHub Actions Setup

## Choose Your Approach

| Approach | File | Pros | Cons |
|----------|------|------|------|
| **Official Action** | `.github/workflows/code-review-official.yml` | Zero setup, supports @claude mentions, Anthropic-maintained | Less customizable |
| **Custom Agent** | `.github/workflows/code-review-custom.yml` | Full control over prompt/logic, extensible | More setup, you maintain it |

## Setup Steps (Both Approaches)

### 1. Add your API key

```
Repo → Settings → Secrets and variables → Actions → New repository secret
Name:  ANTHROPIC_API_KEY
Value: sk-ant-...
```

### 2. Copy the workflow file

Pick one approach and copy it to your repo:

```bash
# Option 1: Official
cp .github/workflows/code-review-official.yml YOUR_REPO/.github/workflows/code-review.yml

# Option 2: Custom
cp .github/workflows/code-review-custom.yml YOUR_REPO/.github/workflows/code-review.yml
```

### 3. Push and open a PR

```bash
cd YOUR_REPO
git add .github/workflows/code-review.yml
git commit -m "Add Claude code review CI"
git push
```

Open a pull request — the review will run automatically.

## Option 1: Official Action Details

Uses `anthropics/claude-code-action@v1`. Features:

- Auto-reviews on PR open/sync
- Responds to `@claude` comments on PRs (e.g., `@claude review this`)
- Posts inline review comments
- Configurable via `custom_instructions`

Full docs: https://github.com/anthropics/claude-code-action

## Option 2: Custom Agent Details

Runs `claude -p` directly in CI. The workflow:

1. Checks out code with full git history
2. Computes diff between base branch and PR head
3. Pipes diff to `claude -p` with a review prompt
4. Posts the review as a PR comment
5. Updates the same comment on subsequent pushes (no comment spam)

### Customizing the prompt

Edit the `PROMPT` variable in the workflow to change review behavior:

```yaml
PROMPT=$(cat <<'PROMPT_EOF'
# Your custom instructions here
PROMPT_EOF
)
```

### Adding custom tools

If you want Claude to use custom tools (like the security scanner from
`custom_tool_example.py`), switch from `claude -p` to running the Python
agent directly:

```yaml
- name: Setup Python
  uses: actions/setup-python@v5
  with:
    python-version: "3.12"

- name: Install dependencies
  run: pip install claude-code-sdk

- name: Run review agent
  env:
    ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
  run: python review_ci.py --base origin/${{ github.base_ref }}
```

## Cost

These use your Claude Agent SDK monthly credit (separate from chat quota).
Each review consumes tokens proportional to the diff size. Typical PR
review: ~$0.02–0.10 depending on diff size and model.

## Troubleshooting

| Issue | Fix |
|-------|-----|
| "Claude Code CLI not found" | Ensure `npm install -g @anthropic-ai/claude-code` step exists |
| Empty review output | Check ANTHROPIC_API_KEY is set correctly |
| Permission denied posting comment | Ensure `pull-requests: write` permission is set |
| Review too slow | Add `--max-turns 1` to limit tool use rounds |
| Diff too large | Add file filters: `git diff --name-only \| grep -E '\.(py\|ts\|js)$'` |
