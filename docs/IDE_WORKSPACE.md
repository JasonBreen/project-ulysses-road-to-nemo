# Open the portable workspace

Open [Project-Ulysses.code-workspace](../Project-Ulysses.code-workspace) with VS Code's **File > Open Workspace from File**. Its single folder is `.`, so it follows this checkout when moved or opened in a worktree. No personal `.vscode` settings existed in the inspected baseline and none were overwritten.

Use **Terminal > Run Task**:

- **Ulysses: static validation** runs the existing PowerShell map/reference suite.
- **Ulysses: economy validation** runs the stdlib script and accounting tests.
- **Ulysses: validate all** runs both in sequence; it is also the default test task.

Prerequisites are already-installed PowerShell 7 (`pwsh` on PATH) for static checks and Python 3.9+ for economy checks. The Python task prompts for an executable command or path; the default is `python`. Enter an installed Python executable if that command is unavailable. The task invokes a process with separate arguments and works with paths containing spaces. It does not install Python, an extension or other software. CI uses its own Python setup independently of the desktop.

Equivalent commands from the repository root:

```powershell
pwsh -NoProfile -File tools/Test-UlyssesStatic.ps1
python -m unittest discover -s tools -p test_economy.py -v
# Optional PowerShell wrapper; supply an installed executable if needed:
pwsh -NoProfile -File tools/Test-UlyssesEconomy.ps1 -PythonCommand python
```

The workspace contains no absolute personal paths, credentials, extension recommendations, personal editor preferences, auto-start tasks, game launch task, security settings or workspace-trust changes. Tasks run only when selected. The map suite's inherited internal invocation behavior is unchanged.

This is a VS Code-compatible JSON workspace with standard process tasks. Its relative paths, task targets and absence of personal/security settings are covered by automated checks. Native IDE opening/task execution has not been exercised through desktop control. Antigravity was not launched or verified; if an installed version supports VS Code workspace files, the file may be useful there, but compatibility is not claimed.

## Keeping the Git views readable (Antigravity, VS Code)

The workspace file and `.vscode/settings.json` carry the same small set of shared settings, so they apply whether the workspace file or the folder is opened:

- **Agent worktrees stay out of Source Control.** Claude Code makes worktrees under `.claude/worktrees/` inside the checkout, and each one otherwise shows up as its own repository. `git.repositoryScanIgnoredFolders`, `git.detectWorktrees: false` and the `files.exclude` / `search.exclude` / `files.watcherExclude` entries hide them; `.gitignore` keeps them out of `git status`.
- **Deleted remote branches disappear on fetch.** `git.pruneOnFetch` and `git.autofetch` drop remote-tracking branches that no longer exist on GitHub.
- **Recent branches first.** `git.branchSortOrder: committerdate` puts active branches at the top of the branch picker.
- **The read-only source snapshots** (`source/archive-original`, `source/baseline`) and `runtime-output` are left out of search and file watching.

An editor that does not know a setting ignores it. None of these settings was checked in a running Antigravity.

Remote branches whose pull requests are merged still appear until they are deleted on GitHub. To clear ones already deleted there from an existing clone, run `git fetch --prune` once.
