#!/bin/bash
# The course's five pre-grading checks, in the course container, plus the gripper documents the grader does not look at.
#   scripts/precheck.sh
# Exits non-zero if any check reports an error (a missing skills/pick.pt or skills/place.pt counts as one).
# Warnings do not fail it, as in the course's own check. TWIN_IMAGE picks the image (default: the course's ar4-twin).
cd "$(dirname "$0")/.." || exit 2
RUN=docker/run.sh
failed=0

step() {   # step "name" command...
    local name=$1; shift
    echo "== $name"
    if "$@"; then echo "   ok"; else echo "   FAILED ($name)"; failed=$((failed + 1)); fi
}

for p in kdb cad/ar4.FCStd; do
    if [ -L "$p" ] || [ ! -e "$p" ]; then echo "== $p: missing or a symlink"; failed=$((failed + 1)); fi
done

step "okf-validate kdb (ar4 profile)" $RUN okf-validate kdb
step "okf-ground kdb" $RUN okf-ground kdb
step "twin-sync (cad/ against kdb/)" $RUN twin-sync
step "twin-check twin/build.py" $RUN twin-check twin/build.py
for skill in pick place; do
    # check_skill loads the TorchScript file, and the course image has no torch: use an image that has it (no GPU is needed)
    step "check_skill skills/$skill.pt" env TWIN_IMAGE="${SKILL_IMAGE:-ar4-train}" $RUN python -c "
import sys
from pathlib import Path
from twin_tools.skill import check_skill
path = Path('skills/$skill.pt')
if not path.is_file():
    print('missing', path); sys.exit(1)
problems = check_skill(path)
print(problems or 'no problems')
sys.exit(1 if problems else 0)"
done
# the grader does not compare cad/gripper/ with the kDB, so any documents there are checked here: against the kDB (twin-sync on
# that directory) and for having been saved with the GUI (a GuiDocument.xml in each, which twin-guisave writes)
if ls cad/gripper/*.FCStd >/dev/null 2>&1; then
    step "twin-sync cad/gripper (against kdb/)" $RUN twin-sync cad/gripper
    step "gripper documents saved with the GUI (twin-guisave)" $RUN python -c "
import sys, zipfile
from pathlib import Path
bad = [p.name for p in sorted(Path('cad/gripper').glob('*.FCStd')) if 'GuiDocument.xml' not in zipfile.ZipFile(p).namelist()]
print('saved without the GUI:' if bad else 'all saved with the GUI', bad or '')
sys.exit(1 if bad else 0)"
else
    echo "== cad/gripper: no documents (optional: the gripper is the kDB's boxes in twin/build.py and cad/ar4.FCStd); nothing to check"
fi

# the motor documents (cad/motors/) and the arm with them (cad/with-motors/) are not in the grader's cad/ either: they are checked
# against the kDB the way the gripper's are, saved with the GUI, and kept from drifting from the values twin/build.py uses
if ls cad/motors/*.FCStd >/dev/null 2>&1; then
    step "twin-sync cad/motors (against kdb/)" $RUN twin-sync cad/motors
    step "motor documents saved with the GUI (twin-guisave)" $RUN python -c "
import sys, zipfile
from pathlib import Path
files = sorted(Path('cad/motors').glob('*.FCStd')) + sorted(Path('cad/with-motors').glob('*.FCStd'))
bad = [p.as_posix() for p in files if 'GuiDocument.xml' not in zipfile.ZipFile(p).namelist()]
print('saved without the GUI:' if bad else 'all saved with the GUI', bad or '')
sys.exit(1 if bad else 0)"
    step "motor documents against the kDB values build.py uses (scripts/motor_cad_check.py)" $RUN python scripts/motor_cad_check.py
else
    echo "== cad/motors: no documents (optional: the motors are the kDB's boxes in twin/build.py); nothing to check"
fi

if [ "$failed" -eq 0 ]; then echo "PRECHECK PASSED"; else echo "PRECHECK FAILED: $failed check(s)"; fi
exit $((failed > 0))
