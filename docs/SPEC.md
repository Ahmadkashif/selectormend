# selectormend: spec

**User.** Someone who looks after browser tests and opens a build to find a check failing with "element not found" after a page changed.

**Core idea.** A selector says where a control is. The tool also records what the control does: the address a link opens, the form a button sends, the field a box fills. A repair is only proposed when the new page still has a control that does the same thing.

## Acceptance criteria

1. Given an old page, a new page and a CSS selector, the tool returns one of four answers: `holds`, `cosmetic`, `behavioural` or `unsure`.
2. A selector is proposed only for `cosmetic`. It matches exactly one element on the new page, and that element does the same thing as the original.
3. If the feature was removed, disabled, hidden, or its link now goes somewhere else, no repair is proposed, even when a control with the same look or label exists.
4. If the old selector still matches, but matches a different control, the tool warns about the silent pass.
5. Every answer lists the evidence behind it.
6. A bad check (invalid selector, no match or several matches on the old page) is an error, not an answer.
7. On archived pages from sites not used to write the rules, wrong repairs are counted and compared with a similarity-only healer.

## Out of scope

- Running a browser, applying style sheets or running scripts. Only the HTML is read.
- Editing test files. The tool proposes; a person applies.
- Deciding whether a changed page is better or worse, or whether a link's destination works.
