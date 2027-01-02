# Contributing to pyprove

pyprove is experimental. Contributions are welcome through focused pull
requests against the dev branch.

- Run the hermetic gate before opening a pull request:
  scripts/check-gates.sh.
- Keep production installs dependency-free; proof backends stay external
  adapters.
- Add tests for behaviour changes, including fail-closed diagnostics and
  strict-gate behaviour.
- Keep source, documentation and commit messages ASCII; write English docs and
  code comments.
- Report security issues privately as described in SECURITY.md.
- Share reproducible usage with the
  [case study template](docs/community/case-study-template.md) and
  [feedback template](docs/community/feedback-template.md).

## Work item split rule

Every issue holds one behaviour. If the work is not size:S, split it into
smaller issues instead of opening a larger pull request. Each work item has
one issue, one worktree, one branch and one pull request.

## Workflow

1. Issue: open a work-item issue using the work item template. State the
   goal, required lines, rules, edit paths, test, run command and stop
   conditions.
2. Worktree: create a dedicated git worktree for that issue only.
3. Branch: create a branch in that worktree for the issue; do not reuse a
   worktree or branch for another work item.
4. Pull request: open a pull request against dev using the pull request
   template. Link the issue with `Closes #`, record the item id, worktree
   and branch name, and list the commands run with their exit codes. Keep
   edits limited to the item paths and keep files and commits ASCII with
   Angular commit messages.
5. Rebase-merge: keep the branch rebased on dev with no merge commits. Once
   the required checks pass, merge with Rebase and merge; squash and merge
   commits are disabled on dev and main.
