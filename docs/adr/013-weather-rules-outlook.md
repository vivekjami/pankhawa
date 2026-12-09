# ADR-013: A weather-rules outlook until the trained model exists

Status: accepted (replaced when the trained outlook passes Gate B)

## Context
The trained migration outlook (ARCHITECTURE §10) needs the eBird Basic Dataset and 16 years of
ERA5, and the plan does not expect it before Phase 2 (Gate B, August 2027). Until then the site
had no outlook at all with real data: the sample's outlook is synthetic.

## Decision
Publish an outlook from forecast weather and fixed rules, as `outlook-v0.x`
(`pipeline/pankhawa/process/conditions.py`, job `pankhawa outlook`), in the same files and
encoding as the trained model (A§8.5).

- **Inputs:** the newest 00/12 UTC ECMWF run (already downloaded by the wind job): wind at
  850 hPa at 15 UTC (about sunset + 3 h across India), rain from 12 to 00 UTC, cloud at 15 and
  18 UTC, sea-level pressure change over 24 h, and the land-sea mask.
- **Rules** (score on the trained model's -2..+2 scale, base +0.2):
  - In season (Sep-Nov heading south, Mar-May heading north, the web app's tailwind defaults):
    tailwind / 4 m/s, clipped to ±1.5.
  - Out of season: +0.3 for light winds (< 5 m/s), up to -1 for strong winds (8-16 m/s); the
    score is capped at +1, so it never says "Big".
  - Rain: up to -1.5 (4 mm or more overnight). Cloud: +0.25 when clear (< 20 %), up to -0.5 when
    overcast. Autumn only: +0.4 the night after pressure rises by more than 2 hPa (a cold front).
- **Ratings:** Low < -0.5 <= Normal < 0.5 <= Good < 1.0 <= Big.
- **Confidence:** 0.5 x lead (1, 0.85, 0.7), so never "high".
- **Reasons:** each rule's contribution, top three per cell, in the reasons tiles.
- **Where:** land cells inside India (Government of India boundaries) and the neighbours whose
  eBird data the project uses: Nepal, Bangladesh, Bhutan, Sri Lanka, Pakistan
  (`data/reference/outlook_mask.png`, built by `pipeline/scripts/make_outlook_mask.py` from
  Natural Earth's India point-of-view countries).
- **Wording:** the web app calls `outlook-v0.x` "Flying conditions … Not a bird count" and the
  trained model (1.x) "Migration outlook" (`outlookWording`).

## Consequences
- The site has a real, updating outlook layer now, honest about what it is.
- The rules are textbook nocturnal-migration weather, not calibrated for India. They are not
  verified against eBird; the skill page stays empty until the trained model.
- Replacing it needs no web change beyond the version number.
