---
type: Link
title: profile link
quantities:
  tube_od_inches: {value: 1, unit: '1', source: ar4-mk4-robot-manul-1-1-p27-0348c0}
  tube_wall_inches: {value: 0.035, unit: '1', source: ar4-mk4-robot-manul-1-1-p27-a6d380}
  tube_od: {value: 25.4, unit: mm, formula: /links/profile.md#tube_od_inches * 25.4}
  tube_wall: {value: 0.889, unit: mm, formula: /links/profile.md#tube_wall_inches * 25.4}
sources:
- id: ar4-mk4-robot-manul-1-1-p27-0348c0
  resource: /documents/AR4-MK4-Robot-Manul-1.1.pdf
  page: 27
  quote: 1” OD aluminum tube
  bbox: [104.2, 169.65, 218.08, 181.65]
- id: ar4-mk4-robot-manul-1-1-p27-a6d380
  resource: /documents/AR4-MK4-Robot-Manul-1.1.pdf
  page: 27
  quote: .035” wall thickness
  bbox: [82.11, 584.92, 210.24, 600.88]
generated: {by: twinagent ingest, at: '2026-12-01T14:15:04+00:00'}
material: /materials/aluminum-6061-t6.md
---

# profile link

- tube_od_inches: 1 1[^ar4-mk4-robot-manul-1-1-p27-0348c0]
- tube_wall_inches: 0.035 1[^ar4-mk4-robot-manul-1-1-p27-a6d380]
- tube_od: 25.4 mm = `/links/profile.md#tube_od_inches * 25.4`
- tube_wall: 0.889 mm = `/links/profile.md#tube_wall_inches * 25.4`

[^ar4-mk4-robot-manul-1-1-p27-0348c0]: /documents/AR4-MK4-Robot-Manul-1.1.pdf, page 27: "1” OD aluminum tube"
[^ar4-mk4-robot-manul-1-1-p27-a6d380]: /documents/AR4-MK4-Robot-Manul-1.1.pdf, page 27: ".035” wall thickness"
