# Install & Set Up rtree-workflow

Follow every step below in order inside the target repository. Do not skip checks, do not invent flags, and never push to any remote without explicit user approval.

## Step 1 — Check Prerequisites FIRST

Run both checks before installing anything:

```sh
git --version
python3 --version || python --version
```

- Require Git to be installed and Python **>= 3.10**.
- **If Git is missing, Python is missing, or Python < 3.10: STOP immediately and ask the user** how they want to install it or which environment path to use. Do **not** run system package managers on your own and do **not** proceed.

## Step 2 — Install the `rtree` CLI from GitHub

Install using the first available tool (direct from GitHub):

```sh
# Preferred
uv tool install git+https://github.com/SShiRkiT/rtree-workflow.git

# Fallback 1
pipx install git+https://github.com/SShiRkiT/rtree-workflow.git

# Fallback 2
pip install git+https://github.com/SShiRkiT/rtree-workflow.git
```

Verify the CLI is available with `rtree --help`.

## Step 3 — Install the Skill for YOUR Current Agent ONLY

Identify the **single** host agent you are currently running in, and install only its target:

| Current agent | Command |
| --- | --- |
| Claude Code | `rtree install-skills --target claude` |
| Cursor | `rtree install-skills --target cursor` |
| Codex | `rtree install-skills --target codex` |
| Gemini CLI | `rtree install-skills --target gemini` |
| Other custom IDE / CLI | `rtree install-skills --dir <your_skills_dir>` |

- **Never default to `--target all`.** Only install multiple targets if the user explicitly asks you to configure more than one agent. For an unknown host, identify your own skills root or ask the user whether to install globally or inside the project (`--project .`).
- Immediately read the installed `rtree-workflow` `SKILL.md` and follow it for the rest of the session.

## Step 4 — Confirm Language & Initialize the Repository

1. Check `git status` and `git branch --show-current`. If there are unrelated uncommitted changes, inform the user first so they are not mixed into setup commits.
2. Infer a suggestion from the conversation language and existing docs, then **ask the user to confirm** whether `.rtree/` workflow docs should be English (`--lang en`) or Chinese (`--lang zh`).
3. Preview initialization without writing, review the JSON result (`exit 0` means ok, `1` means error, `2` means confirmation or target selection is required), then run the real setup:

   ```sh
   rtree setup . --lang <en|zh> --dry-run --json
   rtree setup . --lang <en|zh> --json
   ```

   If adopting an existing repository with a dirty working tree leaves you on your original branch instead of `rtree-workflow`, confirm the active branch with the user before committing workflow files.

## Step 5 — Populate Real Project Context

Never overwrite the user's existing prose.

- **`AGENTS.md`**: Edit **only** inside `<!-- rtree-begin -->` ... `<!-- rtree-end -->`; user prose outside the markers is kept as-is and never restricted, while the managed block alone is stripped on publish. Inspect real project configs (`pyproject.toml`, `package.json`, `Cargo.toml`, `Makefile`, CI files) and replace `TBD` build/test/lint commands with verified commands. Keep the managed block within **85 lines** as a soft guideline (warnings, not hard errors) and preserve its `Do NOT load` section.
- **`.rtree/` docs**: Fill `.rtree/OVERVIEW.md` (module map & boundaries), `.rtree/CONTEXT.md` (domain glossary), `.rtree/STATE.md` (soft guideline **<= 120 lines**), and matching files under `.rtree/.state-files/`. Replace `TBD` and `[...]` placeholders. Use explicit status markers only (`[x]`, `[>]`, `[ ]`, `[-]`) and keep summaries consistent with task specs.

## Step 6 — Validate, Preview & Commit (Never Auto-Push)

1. Run `rtree validate --json` and fix every reported error until it exits `0`.
2. Ensure public docs (such as `README.md`) contain **no** relative Markdown links pointing to `.rtree/` or the managed block in `AGENTS.md`.
3. Confirm with `git branch --show-current` that you are on `rtree-workflow` (if setup stayed on another branch due to a previously dirty working tree, confirm with the user first), review the changed files, and create a clean commit with a `<=72`-char Conventional Commit subject and 2–6 `- <change>` bullets (e.g., `chore: adopt rtree-workflow`) without sweeping in unrelated scratch files.
4. Run `rtree publish --dry-run --json` and share the projected clean public tree summary with the user.
5. **NEVER run `git push` or `rtree push` without explicit user permission.**
6. Finish with a concise report covering: installed CLI/skill target, active branch, files created or updated, validation result, and the publish preview outcome.
