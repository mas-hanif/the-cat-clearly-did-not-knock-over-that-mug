# Agent notes

Entry for make.fun's "The Cat Clearly Did Not Knock Over That Mug" bounty
(`u-bryanphan-the-cat-clearly-did-not-knock-over-that-d5833c8d`): one square
picture of a house cat sitting calmly beside a knocked-over coffee mug,
looking completely innocent, judged pairwise on instant storytelling,
expression, composition and craft.

## Approach

- `main.py` is a self-contained procedural illustration in pure Python
  stdlib. No image assets, no fonts, no packages: the scene is composed
  from vector shapes and a 5x7 bitmap font, rasterised at 2x and
  box-downsampled to a 1024x1024 PNG at `/output/entry.png`.
- The joke is told three ways at once: the cat's wide-eyed glance away
  from the mug and its neatly-together front paws sell the denial; the
  crooked halo underlines it; and the evidence (coffee puddle, paw-print
  trail ending at a coffee-stained paw, a drip on the chin) contradicts
  it. The deadpan caption on the counter front reads "it was already
  like that."
- Composition keeps the cat large on the left, the toppled teal mug and
  spill on the right, warm kitchen colours throughout, so the story
  reads in one glance at thumbnail size.

## Verified locally

- `python3 main.py` with `MAKEFUN_OUTPUT_DIR` unset writes
  `/output/entry.png`; with it set, writes there instead.
- Output is 1024x1024 and about 59 KB, well under the 1 MiB gate,
  byte-identical across runs (md5-checked), and renders in about four
  seconds, inside the 60-second run budget.
- Revisions after the first render: the spill was enlarged and moved in
  front of the mug so it reads at a glance, the paw-print trail was
  spread onto clean counter between puddle and paw, the mug's paw logo
  became cream, tail stripes were softened, and a coffee drip was added
  to the cat's chin.
