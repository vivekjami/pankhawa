# ADR-012: Wind particles on a 2D canvas overlay (spike S1)

Status: accepted (provisional until measured on a real phone)

## Context
A§11.5 wanted WebGL2 ping-pong particles and left the globe open: MapLibre v5's globe gives custom
layers its own projection data, and advecting in a shader against it is the riskiest part of the
front end (spike S1).

## Decision
Advect particles on the CPU in lon/lat, project each with `map.project()`, and draw short
segments into a 2D canvas laid over the map. Trails come from fading the canvas each frame.

- Works the same on the globe and on Mercator, because the projection is MapLibre's own.
- Back-of-globe particles are culled with a great-circle test against the map centre.
- Tiers: 65,536 / 16,384 / 4,096 particles, picked from device hints and lowered at run time if the
  frame rate stays under 30 fps for about 2 s.
- Two frames are blended by `t` in the sampler, so scrubbing is smooth.
- `prefers-reduced-motion`: a still picture of streamlines, redrawn when the view stops moving.
- 8-bit banding: not visible in the particle motion at 0.1 m/s rounding; `rg16` stays the fallback.

## Consequences
- Not yet measured: 50 fps at 65k on a laptop and 30 fps at 16k on a mid-range Android. The CPU
  cost of 65k `project()` calls per frame is the open question. If it misses, the fallback is the
  WebGL custom layer on Mercator only, with a static wind texture on the globe (option b in A§11.5).
- The sandbox the code was written in has no GPU, so only correctness (screenshots, unit tests)
  was checked here.

## Update, 2026-12-06: view-bound particles and a colour field
- Particles are now born only inside the current view (re-scattered on `moveend`), so every one is
  on screen. Tiers drop to 14,000 / 7,000 / 3,000, which gives the same on-screen density as before
  at a fraction of the `project()` cost, and makes the 50 / 30 fps targets far more likely.
- Streaks are drawn with additive blending, a width that grows with speed and a soft CSS glow; the
  fade is time-based so trails have the same length at any frame rate.
- Under the particles, a wind colour field (speed, or tailwind/headwind in tailwind mode) is drawn
  from the same blended sampler into a MapLibre canvas source. Rows are resampled to even
  Mercator spacing so the field sits correctly on the globe. It is redrawn at most every 180 ms.
- Still not measured on real phones.
- Particle drift is now set in screen pixels (3 px/s per m/s at every zoom) from the metres per
  pixel at the map centre. The earlier zoom-based scale moved a 10 m/s wind about 3 px/s at the
  default view, so particles read as dots and direction was hard to see.
- A sparse grid of direction arrows (one per 64 px, length and brightness by speed) sits over the
  particles, so direction is readable in a still frame; it can be switched off.
