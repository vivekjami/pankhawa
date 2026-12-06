# Reference data

- `grid_fixtures.json`: shared test cases for the Python and TypeScript grid code.
- `migrants.csv`: **intentionally empty until an expert reviews it** (P1-SIGHT-01, P2-EBD-02).
  Columns: `species_code` (eBird code, as returned by the API), `common_name`, `sensitive` (0/1, on the
  eBird sensitive-species list), `threatened` (0/1, IUCN EN or CR). Sensitive and threatened species are
  counted in each cell but never named. The sightings job refuses to run with an empty list, so no
  guessed codes can reach the public site.
- `ebird_regions.txt`: eBird region codes to pull, one per line. See the file for the starting list.
- `cities.json`: ~470 places (most populous Indian towns plus birding sites) for "My sky tonight" search.
  Built by `pipeline/scripts/make_cities.py` from GeoNames (CC BY 4.0). Hindi names come from GeoNames
  alternates, with overrides for the largest cities; a Hindi reader should review them. Hotspot
  coordinates marked manual in the script are approximate centres.
