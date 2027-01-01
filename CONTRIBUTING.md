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
