# Reference data

- `grid_fixtures.json`: shared test cases for the Python and TypeScript grid code.
- `migrants.csv`: **DRAFT, not yet reviewed by an expert** (P1-SIGHT-01, P2-EBD-02). 118 regular
  long- and short-distance migrants to India, written from general knowledge and checked against
  the eBird taxonomy (every code exists; names are eBird's). Built by a one-off script, not kept.
  Partial migrants with large resident populations (for example Black Kite, Whiskered Tern) are
  left out on purpose. Sightings built from it are labelled beta on the site until a bird expert
  signs the list off. Columns: `species_code` (eBird code, as returned by the API),
  `common_name`, `sensitive` (0/1), `threatened` (0/1, IUCN EN or CR). In this draft every
  threatened species is also marked sensitive. Sensitive and threatened species are counted in
  each cell but never named. `apps/web/src/lib/data/species.ts` is generated from this file.
- `outlook_mask.png`: where the outlook is drawn, O25 shaped (181 x 161, white = drawn): India
  (Government of India boundaries), Nepal, Bangladesh, Bhutan, Sri Lanka and Pakistan. Built by
  `pipeline/scripts/make_outlook_mask.py` from Natural Earth (public domain). See ADR-013.
- `ebird_regions.txt`: eBird region codes to pull, one per line. See the file for the starting list.
- `cities.json`: ~470 places (most populous Indian towns plus birding sites) for "My sky tonight" search.
  Built by `pipeline/scripts/make_cities.py` from GeoNames (CC BY 4.0). Hindi names come from GeoNames
  alternates, with overrides for the largest cities; a Hindi reader should review them. Hotspot
  coordinates marked manual in the script are approximate centres.
