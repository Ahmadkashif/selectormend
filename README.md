# selectormend

When a website gets a new look, its browser tests often fail even though nothing is broken. Tools that "heal" the test by picking the most similar element can hide a real fault, because the test then passes on the wrong thing.

selectormend compares the old and new page and asks a different question: **does the new page still have a control that does the same thing?** If yes, it proposes a new selector. If no, it says so and leaves the test failing.

![Demo page: repairs by selectormend and simpler healers, then real examples](demo/screenshot.png)

## Quick start

```sh
uv run selectormend demo          # offline, writes demo/index.html
```

Try it on your own pages:

```sh
uv run selectormend compare old.html new.html --url https://example.com/ --selector "div.menu > a:nth-of-type(3)"
```

Use `--checks checks.json` for a list of `{"name", "selector"}` items and `--json` for machine output. The exit code is 0 when every check still holds, 1 when any needs attention and 2 for a bad check.

| Answer | Meaning | Repair proposed? |
|---|---|---|
| `holds` | The selector still finds the same behaviour | Not needed |
| `cosmetic` | Same behaviour, different markup | Yes |
| `behavioural` | The feature is gone or disabled | No |
| `unsure` | Something similar exists, but it may do something else, or it is hidden | No, a person decides |

If the old selector still matches but now finds a *different* control, the tool warns you. That test would have passed without testing anything.

## How it works

1. It finds the control on the old page and records what it does: the address a link opens, the form a button sends, the field a box fills, plus its label.
2. It scores every control on the new page by that action first and the label second. Class names and position do not count.
3. The same action, or the same label at a moved address on the same site, is cosmetic. The same label with a different action is `unsure`.
4. The new selector is checked to match exactly one element.

These are fixed rules. No language model is used.

## Measured results

We took archived home pages of public bodies from 2015, 2019 and 2023. The rules were written on 8 sites. The scores come from 15 other sites, with one pair of pages each. Selectors were recorded the way a click recorder writes them. We kept the 155 checks whose selector no longer found a control with the same label and action. On 114 of them the new page still did the job, and on 41 it did not.

| Method | Right repairs | Wrong repairs | Wrong share (95% interval) |
|---|---|---|---|
| **selectormend** | 84 | 2 | 2% (1% to 8%) |
| Same label | 63 | 11 | 15% (9% to 25%) |
| Most similar element, cutoff 0.5 | 97 | 41 | 30% (23% to 38%) |
| Most similar element, cutoff 0.7 | 77 | 7 | 8% (4% to 16%) |
| Most similar element, cutoff 0.8 | 57 | 1 | 2% (0% to 9%) |

- A strict similarity cutoff is just as safe, but it repairs 57 checks where selectormend repairs 84. A loose one repairs more, and gets many wrong.
- Of the 84, 13 still worked with the old selector. The other 71 needed a new one.
- selectormend missed 29 repairs. It sent 18 to a person and wrongly called 11 broken, usually because both the label and the address had changed.

We also planted faults in the real new pages by removing, disabling or repointing the right control (228 cases). selectormend still moved the test to another control in 10. The same-label method did so in 77, and the similarity method in 185, 58 and 14 at cutoffs of 0.5, 0.7 and 0.8. These faults are made up, so treat this as a stress test, not a real-world rate.

To run it again:

```sh
uv run python scripts/fetch_pages.py   # slow and polite, about 40 minutes
uv run selectormend study
```

## Limits

- **Pages with several search boxes.** Any search box counts as a match for another. On the NIH page, with the right box removed, the tool moved to a different search. This caused 6 of the 10 planted-fault mistakes. We left it unfixed, because fixing it on the test pages would spoil the score.
- **HTML only.** Scripts and style sheets are not run. A control hidden by a style sheet looks usable, and a page drawn by scripts looks empty. The NASA site was left out for this reason.
- **Labels came from one reviewer.** An AI coding agent read both pages and wrote the answers before scoring, without seeing the tool's output. Nobody checked them a second time. Eight unclear checks were left out. The notes are in `study/judgements.json`.
- **One change was made after the first test pages were seen.** The HTML parser misread one of them, so it was replaced with one that follows browser rules. The decision rules did not change.
- **A narrow sample.** These are home pages of public bodies with four years between copies, and most checks are links. Shops, web apps and small weekly changes may give different numbers.
- **The similarity healer is our own short version**, not a vendor's product.
- A matching address does not prove that the page behind it still works.

## Data

Pages come from the Internet Archive's Wayback Machine. See [DATA_LICENSES.md](DATA_LICENSES.md) for terms and for the four trimmed public-domain pages in `examples/`.

## Licence

MIT, for the code.
