# twin improve

Each round: the findings, the agent's fix for each, and whether it is gone afterwards.

## Round 1 (2026-12-02T13:42:29)

Result: 5 of 5 findings resolved, 1 remain.

- **F1** `okf-validate` `ar4.required` at `joints/j3.md`: a Joint needs the quantity upper_limit
  - fix (applied): rewrite_joint_limits — re-parsed every joint's range string from the DH workbook; joints/j3.md now has upper_limit: 52 deg cited to ar4-dh.xlsm Sheet1!A6 ("J3 * ( -89 / 52 )"), alongside lower_limit -89 deg from the same cell.. Reason: A missing joint limit is fixed by rewriting limits from the DH workbook's range strings, not by typing a number; the upper bound 52 comes from the cell the joint already cites.
  - afterwards: gone
- **F2** `twin-sync` `sync.value` at `cad/link-2.FCStd`: row 1 (/links/link-2.md#length): the sheet has 300 mm but the kDB has 305 mm
  - fix (applied): Re-read ar4-dh.xlsm Sheet1!E14 (still 305 mm, so the kDB length of 305 mm via /joints/j2.md#dh_a is correct), then rebuild_link_cad link-2 (expected size 305 x 25.4 x 25.4 mm, 20879.1 mm^3) and assemble_and_guisave.. Reason: twin-sync sync.value means the CAD document had drifted from the kDB (300 mm vs 305 mm); the kDB value is confirmed against its cited cell, so the fix is to rebuild the link document from the kDB and re-assemble/save with GUI FreeCAD.
  - afterwards: gone
- **F3** `twin-check` `build` at `build.py`: KdbError: joints/j3.md has no quantity upper_limit; it has total_reduction, example_q, dh_theta, dh_alpha, dh_d, dh_a, dh_theta_offset, lower_limit, velocity_limit, effort_limit
  - fix (applied): rewrite_joint_limits — j3 now exposes upper_limit, so the build's KdbError on joints/j3.md no longer applies; recheck shows the build error gone.. Reason: The build failure was a direct consequence of the missing joint limit; supplying the limit from the DH range string removes the missing-quantity error.
  - afterwards: gone
- **F4** `sanity` `value.not-in-quote` at `materials/aluminum-6061-t6.md#density`: density is 27 but its source aluminum-6061-t6-p1-aca27a states [2.7]
  - fix (applied): reingest aluminum-6061-t6.pdf page 1 — density replaced with 2.7 g/cm^3 as stated in the quoted text ("2.7 g/cc").. Reason: The kDB value (27 g/cm^3) did not match its cited source (2.7 g/cc), so the document it cites was re-read and the value replaced with what the document states.
  - afterwards: gone
- **F5** `sanity` `tool.failed` at `scripts/twin_facts.py`:          ^^^^^^^^^^^^^^^^^^^^^^^
  File "/opt/conda/lib/python3.11/site-packages/twin_tools/kdb.py", line 108, in si
    raise KdbError(f"{page} has no quantity {name}; it has {', '.join(found) or 'none'}")
twin_tools.kdb.KdbError: joints/j3.md has no quantity upper_limit; it has total_reduction, example_q, dh_theta, dh_alpha, dh_d, dh_a, dh_theta_offset, lower_limit, velocity_limit, effort_limit

  - fix (applied): rewrite_joint_limits — the joints/j3.md upper_limit quantity now exists, so scripts/twin_facts.py's kdb.si('upper_limit') lookup succeeds; recheck reports no tool failure.. Reason: The tool crash was caused by the same missing upper_limit quantity as F1/F3, fixed at its source rather than by patching the script.
  - afterwards: gone

## Round 2 (2026-12-02T13:45:11)

Result: 0 of 1 findings resolved, 1 remain.

- **F1** `sanity` `mass.gap` at `twin/build.py (all bodies)`: the twin weighs 0.268 kg; the manual states 12.25 kg (/documents/AR4-MK4-Robot-Manul-1.1.pdf p360: "Robot weight (aluminum) – 27lbs (12.25kg)")
  - fix (not_fixable): nothing. Reason: The twin's mass is the sum of the per-body masses listed in the evidence (base, link-1..6, gripper base, jaw1, jaw2). There is no tool that can change a body's mass, and I may not type a number into the kDB; a value can only come from re-reading its source, a derive command over cited values, or a CAD rebuild from the kDB. The manual (p360) only states a total robot weight of 12.25 kg, with no per-body mass breakdown, so reingest of that page cannot supply the individual body masses. Reconciling 0.268 kg against 12.25 kg would require a source document that gives per-body masses or a mass budget (e.g. a BOM/parts list with masses, or material densities plus reliable part volumes). No such allowed document exists, so this cannot be fixed from the permitted sources.
  - afterwards: still there

## Round 3 (2026-12-02T13:45:57)

Result: stopped: only findings the agent judged not fixable remain.

- **F1** `sanity` `mass.gap` at `twin/build.py (all bodies)`: the twin weighs 0.268 kg; the manual states 12.25 kg (/documents/AR4-MK4-Robot-Manul-1.1.pdf p360: "Robot weight (aluminum) – 27lbs (12.25kg)")
  - afterwards: not run
