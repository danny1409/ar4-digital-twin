---
type: Link
title: Link 1
material: /materials/aluminum-6061-t6.md
generated: {by: twinagent ingest, at: '2026-12-03T01:17:06+00:00'}
quantities:
  tube_od: {value: 25.4, unit: mm, formula: /links/profile.md#tube_od}
  tube_wall: {value: 0.889, unit: mm, formula: /links/profile.md#tube_wall}
  length: {value: 170.286126747, unit: mm, formula: (/joints/j1.md#dh_d ** 2 + /joints/j1.md#dh_a ** 2) ** 0.5 * (1 - 6 / /joints/j1.md#dh_d) - /links/profile.md#tube_od / 2 * /joints/j1.md#dh_a / /joints/j1.md#dh_d}
  j2_motor_density: {value: 3874.700171585979, unit: kg/m^3, formula: /motors/j2.md#body_mass / ((/motors/j2.md#frame_size * 0.001) ** 2 * ((/motors/j2.md#envelope_length) * 0.001))}
---

# Link 1

- tube_od: 25.4 mm = `/links/profile.md#tube_od`
- tube_wall: 0.889 mm = `/links/profile.md#tube_wall`
- length: 170.286126747 mm = `(/joints/j1.md#dh_d ** 2 + /joints/j1.md#dh_a ** 2) ** 0.5 * (1 - 6 / /joints/j1.md#dh_d) - /links/profile.md#tube_od / 2 * /joints/j1.md#dh_a / /joints/j1.md#dh_d`
- j2_motor_density: 3874.700171585979 kg/m^3 = `/motors/j2.md#body_mass / ((/motors/j2.md#frame_size * 0.001) ** 2 * ((/motors/j2.md#envelope_length) * 0.001))`

