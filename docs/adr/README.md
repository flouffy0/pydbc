# Repository ADRs

Architecture Decision Records for pyprove live in this directory. Each record
has a stable four-digit number, a front matter block and a fixed section set.

## Front matter

Every ADR starts with YAML front matter containing:

- `id`: `pyprove/NNNN`, matching the file number.
- `title`: one-line decision summary.
- `status`: one of `accepted`, `superseded` or `rejected`.
- `date`: decision date in `YYYY-MM-DD`.
- `decided_by`: who accepted the decision, such as `owner (YYYY-MM-DD)`.

## Sections

Every ADR contains the sections `Problem`, `Criteria`, `Options`,
`Decision`, `Rules`, `Check`, `Consequences` and `Revisit when`.

## Status rules

- An ADR starts as `accepted` with the owner and decision date recorded in
  `decided_by`, or as `rejected` when the owner declines it.
- Only an accepted ADR is binding. A rejected ADR is never marked accepted.
- An accepted ADR is never edited to change its decision. A later ADR that
  replaces it gets a new number and sets the older record's status to
  `superseded`, linking the replacement.
- File names are `NNNN-short-slug.md` and never reused.
