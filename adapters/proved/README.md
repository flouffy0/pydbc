# Proved adapter notes

The real proved adapters are the narrow entries `pyprove-adapter-touchstone`
and `pyprove-adapter-nagini` under `src/pyprove/adapters/`; see
`docs/backends.md` and `docs/research/backend-bakeoff.md`. This directory
ships no additional executable. CrossHair remains falsification only and ESBMC
remains bounded only. Add any new proved adapter only after a pinned real
bake-off with differential CPython evidence and the shared conformance suite.

This file is kept as a signpost for the earlier fallback layout.
