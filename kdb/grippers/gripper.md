---
type: Gripper
title: gripper gripper
quantities:
  pinion_teeth: {value: 18, unit: '1', source: gripper-measurements-b2}
  pinion_tip_radius: {value: 10.541, unit: mm, source: gripper-measurements-b3}
  jaw1_size_x: {value: 30.86, unit: mm, source: gripper-measurements-b4}
  jaw1_size_y: {value: 34.3, unit: mm, source: gripper-measurements-b5}
  jaw1_size_z: {value: 31.35, unit: mm, source: gripper-measurements-b6}
  jaw2_size_x: {value: 30.86, unit: mm, source: gripper-measurements-b7}
  jaw2_size_y: {value: 31.5, unit: mm, source: gripper-measurements-b8}
  jaw2_size_z: {value: 31.35, unit: mm, source: gripper-measurements-b9}
  open_servo_angle: {value: 35, unit: deg, source: driver-values-b8}
  closed_servo_angle: {value: 0, unit: deg, source: driver-values-b9}
  jaw_travel: {value: 0.014, unit: m, source: driver-values-b10}
  servo_time_per_60deg: {value: 0.16, unit: s, source: ds3225-datasheet-p2-e9ffc5}
  servo_stall_torque: {value: 24.5, unit: kg cm, source: ds3225-datasheet-p2-5855a1}
  pinion_pitch_radius: {value: 9.4869, unit: mm, formula: /grippers/gripper.md#pinion_tip_radius * /grippers/gripper.md#pinion_teeth / (/grippers/gripper.md#pinion_teeth + 2)}
  jaw_stroke: {value: 14, unit: mm, formula: /grippers/gripper.md#jaw_travel * 1.0 / 0.001}
  jaw_force: {value: 126.628785483, unit: N, formula: /grippers/gripper.md#servo_stall_torque * 0.0980665 / (2 * /grippers/gripper.md#pinion_pitch_radius * 0.001)}
  jaw_speed: {value: 62.091615303, unit: mm/s, formula: 1.0471975511965976 / /grippers/gripper.md#servo_time_per_60deg * /grippers/gripper.md#pinion_pitch_radius}
  base_size_x: {value: 60, unit: mm, source: gripper-measurements-b10}
  base_size_y: {value: 37.8, unit: mm, source: gripper-measurements-b11}
  base_size_z: {value: 26.4, unit: mm, source: gripper-measurements-b12}
sources:
- {id: gripper-measurements-b2, resource: /documents/gripper-measurements.csv, cell: B2, value: '18'}
- {id: gripper-measurements-b3, resource: /documents/gripper-measurements.csv, cell: B3, value: '10.541'}
- {id: gripper-measurements-b4, resource: /documents/gripper-measurements.csv, cell: B4, value: '30.86'}
- {id: gripper-measurements-b5, resource: /documents/gripper-measurements.csv, cell: B5, value: '34.3'}
- {id: gripper-measurements-b6, resource: /documents/gripper-measurements.csv, cell: B6, value: '31.35'}
- {id: gripper-measurements-b7, resource: /documents/gripper-measurements.csv, cell: B7, value: '30.86'}
- {id: gripper-measurements-b8, resource: /documents/gripper-measurements.csv, cell: B8, value: '31.5'}
- {id: gripper-measurements-b9, resource: /documents/gripper-measurements.csv, cell: B9, value: '31.35'}
- {id: driver-values-b8, resource: /documents/driver-values.csv, cell: B8, value: '35'}
- {id: driver-values-b9, resource: /documents/driver-values.csv, cell: B9, value: '0'}
- {id: driver-values-b10, resource: /documents/driver-values.csv, cell: B10, value: '0.014'}
- id: ds3225-datasheet-p2-e9ffc5
  resource: /documents/ds3225-datasheet.pdf
  page: 2
  quote: 0.16 sec/60°
  bbox: [340.99, 639.7, 397.21, 649.84]
- id: ds3225-datasheet-p2-5855a1
  resource: /documents/ds3225-datasheet.pdf
  page: 2
  quote: 24.5 kg-cm
  bbox: [344.59, 622.3, 393.68, 632.26]
- {id: gripper-measurements-b10, resource: /documents/gripper-measurements.csv, cell: B10, value: '60.0'}
- {id: gripper-measurements-b11, resource: /documents/gripper-measurements.csv, cell: B11, value: '37.8'}
- {id: gripper-measurements-b12, resource: /documents/gripper-measurements.csv, cell: B12, value: '26.4'}
generated: {by: twinagent ingest, at: '2026-12-01T13:58:35+00:00'}
material: /materials/petg.md
---

# gripper gripper

- pinion_teeth: 18 1[^gripper-measurements-b2]
- pinion_tip_radius: 10.541 mm[^gripper-measurements-b3]
- jaw1_size_x: 30.86 mm[^gripper-measurements-b4]
- jaw1_size_y: 34.3 mm[^gripper-measurements-b5]
- jaw1_size_z: 31.35 mm[^gripper-measurements-b6]
- jaw2_size_x: 30.86 mm[^gripper-measurements-b7]
- jaw2_size_y: 31.5 mm[^gripper-measurements-b8]
- jaw2_size_z: 31.35 mm[^gripper-measurements-b9]
- open_servo_angle: 35 deg[^driver-values-b8]
- closed_servo_angle: 0 deg[^driver-values-b9]
- jaw_travel: 0.014 m[^driver-values-b10]
- servo_time_per_60deg: 0.16 s[^ds3225-datasheet-p2-e9ffc5]
- servo_stall_torque: 24.5 kg cm[^ds3225-datasheet-p2-5855a1]
- pinion_pitch_radius: 9.4869 mm = `/grippers/gripper.md#pinion_tip_radius * /grippers/gripper.md#pinion_teeth / (/grippers/gripper.md#pinion_teeth + 2)`
- jaw_stroke: 14 mm = `/grippers/gripper.md#jaw_travel * 1.0 / 0.001`
- jaw_force: 126.628785483 N = `/grippers/gripper.md#servo_stall_torque * 0.0980665 / (2 * /grippers/gripper.md#pinion_pitch_radius * 0.001)`
- jaw_speed: 62.091615303 mm/s = `1.0471975511965976 / /grippers/gripper.md#servo_time_per_60deg * /grippers/gripper.md#pinion_pitch_radius`
- base_size_x: 60 mm[^gripper-measurements-b10]
- base_size_y: 37.8 mm[^gripper-measurements-b11]
- base_size_z: 26.4 mm[^gripper-measurements-b12]

[^gripper-measurements-b2]: /documents/gripper-measurements.csv, cell B2: 18
[^gripper-measurements-b3]: /documents/gripper-measurements.csv, cell B3: 10.541
[^gripper-measurements-b4]: /documents/gripper-measurements.csv, cell B4: 30.86
[^gripper-measurements-b5]: /documents/gripper-measurements.csv, cell B5: 34.3
[^gripper-measurements-b6]: /documents/gripper-measurements.csv, cell B6: 31.35
[^gripper-measurements-b7]: /documents/gripper-measurements.csv, cell B7: 30.86
[^gripper-measurements-b8]: /documents/gripper-measurements.csv, cell B8: 31.5
[^gripper-measurements-b9]: /documents/gripper-measurements.csv, cell B9: 31.35
[^driver-values-b8]: /documents/driver-values.csv, cell B8: 35
[^driver-values-b9]: /documents/driver-values.csv, cell B9: 0
[^driver-values-b10]: /documents/driver-values.csv, cell B10: 0.014
[^ds3225-datasheet-p2-e9ffc5]: /documents/ds3225-datasheet.pdf, page 2: "0.16 sec/60°"
[^ds3225-datasheet-p2-5855a1]: /documents/ds3225-datasheet.pdf, page 2: "24.5 kg-cm"
[^gripper-measurements-b10]: /documents/gripper-measurements.csv, cell B10: 60.0
[^gripper-measurements-b11]: /documents/gripper-measurements.csv, cell B11: 37.8
[^gripper-measurements-b12]: /documents/gripper-measurements.csv, cell B12: 26.4
