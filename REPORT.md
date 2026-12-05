# LockShield site-v2 verification

## Checks completed

- Read the site-v2 brief, the approved English page, and the LockShield README, product facts, recorded demo and bundled examples.
- Verified byte-for-byte equality with the approved English page after removing the two alternate links and the Arabic nav link. Verified reciprocal alternate URLs and language links under a sample site base path.
- Matched the Arabic terminal command to the README and all findings and the summary to the checked-in capture. Checked that the example has the corresponding statements on lines 9–11. Matched Arabic install commands and copy destinations to the README and the 15/1/0 figures to product.json.
- Verified matching section order and internal anchor and ARIA references. Checked the Arabic RTL root, LTR terminal and install code, visible focus styles, and reduced-motion rules. Exercised tab initialization, click, RTL arrow navigation with wraparound, Home and End against a mocked DOM.
- Parsed all three SVG assets as XML and tokens.json as JSON. Verified the 1200×630 social card dimensions and exact shield markup in all three assets and the Arabic header. Checked the Arabic data URI favicon and SoftwareSourceCode JSON-LD.

## WCAG contrast spot checks

Computed using relative luminance. The sampled text pairs exceed 4.5:1.

- Body text on the base background — 16.53:1.
- Muted text on the base background and panel — 8.03:1 and 7.10:1.
- Muted text against a conservative gradient-only background bound — 5.12:1.
- Selected tab and primary button text — 9.15:1 on amber and 7.97:1 at the orange gradient endpoint.
- Terminal error and path text on estimated error card fill — 5.61:1 and 9.56:1.
- Amber code and fix text on estimated warning card fill — 11.46:1.

## Unverified and scope notes

- Live agent installation, discovery, registry behavior, hosted metadata and social previews remain unverified. The Arabic canonical and Open Graph URLs use example.invalid, and the README install sample retains `QidarSarhan`.
- Headless Edge and Chrome did not return a usable rendered DOM in this environment. Visual layout, responsive rendering and assistive-technology behavior remain unverified.
- The Python launcher reported no installed interpreter. The linter was not rerun and its test suite was not executed in this environment.
- The approved English page retains its existing abbreviated terminal transcript, install instructions, test-count claim and metadata. The Arabic page uses the full recorded unsafe run and the current README installation steps, and describes unit test coverage without a numeric count.
- Publication and name or trademark clearance were not assessed.
