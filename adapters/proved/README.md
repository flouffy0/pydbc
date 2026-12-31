# Proved adapter fallback

No real proved backend passed the bake-off in this environment; see
`docs/research/backend-bakeoff.md`. This directory intentionally ships no
adapter that can report unbounded `proved`. CrossHair is falsification only and
ESBMC is bounded. Add a proved adapter only after a pinned real bake-off with
differential CPython evidence and the shared conformance suite.
