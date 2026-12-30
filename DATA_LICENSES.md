# Data sources and terms

## Archived home pages

- **Source:** Internet Archive Wayback Machine, https://web.archive.org/. The site list and dates are in `scripts/pages.json`, and each exact snapshot is in `study/snapshots.json`.
- **Fetched:** 2026-12-30 and 2026-12-31, one request at a time with a pause between them.
- **Archive terms:** "Access to the Archive's Collections is provided at no cost to you and is granted for scholarship and research purposes only." They also ask that use be "limited to noninfringing or fair use under copyright law". Read in the archived copy of the terms page, dated 31 Dec 2014: https://web.archive.org/web/20210303143050/http://archive.org/about/terms.php. The live page needs JavaScript and its text could not be read, so check it for later changes.
- **In the repo:** no full page. `study/` holds labels, selectors, short link labels, link addresses and scores. `scripts/fetch_pages.py` downloads the pages again into `data/`, which git ignores.

## Trimmed pages in `examples/`

Four trimmed pages, from two US federal agencies, are in the repo so the demo and tests work offline. Scripts, styles, metadata and image sources were removed.

- `bls-2019.html`, `bls-2023.html`: US Bureau of Labor Statistics. "everything that we publish, both in hard copy and electronically, is in the public domain, except for previously copyrighted photographs and illustrations." Source and statement read at the archived copy of https://www.bls.gov/opub/copyright-information.htm on 2026-12-30. BLS asks to be cited as the source.
- `archives-2015.html`, `archives-2019.html`: US National Archives. "Works of the U.S. Government that have been produced by the National Archives and Records Administration are in the public domain and may be copied and distributed without permission." Read at the archived copy of https://www.archives.gov/global-pages/privacy.html on 2026-12-30.

No photograph or illustration is included. The MIT licence covers our code only, not these pages.

## Other sites in the study

The other pages come from US federal agencies and the UK Office for National Statistics (Open Government Licence v3.0). GOV.UK pages were used only while writing the rules. None of those pages is in the repo.
