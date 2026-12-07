"""motor-bodies: masses from stated net weights, the bulk-density formula for a motor with none, and densities on the mount
links that give back the mass over the box volume."""

import pytest
import yaml

from twinagent import motors
from twinagent.ingest import _write

SPECS = {  # joint: (frame mm, lengths, weight, mount)
    1: (42, {"body_length": 99.5}, (602, "g"), "base"),
    2: (57, {"motor_length": 55, "gearbox_length": 73}, None, "link-1"),
    3: (42, {"motor_length": 39, "gearbox_length": 67}, (694, "g"), "link-2"),
    4: (28, {"body_length": 99}, (338, "g"), "link-3"),
    5: (42, {"motor_length": 48}, (450, "g"), "link-4"),
    6: (35, {"body_length": 77.5}, (0.38, "kg"), "link-5"),
}


def _kdb(tmp_path, specs=SPECS):
    for name in ["base"] + [f"link-{n}" for n in range(1, 7)]:
        _write(tmp_path / f"links/{name}.md", {"type": "Link", "title": name, "quantities": {}}, "")
    for n, (frame, lengths, weight, mount) in specs.items():
        q = {"frame_size": {"value": frame, "unit": "mm", "source": "s"}}
        q |= {k: {"value": v, "unit": "mm", "source": "s"} for k, v in lengths.items()}
        if weight:
            q["weight"] = {"value": weight[0], "unit": weight[1], "source": "s"}
        fm = {"type": "Motor", "title": f"J{n} motor", "quantities": q, "mount": f"/links/{mount}.md", "sources": []}
        _write(tmp_path / f"motors/j{n}.md", fm, "")
        if n != 5:
            _write(tmp_path / f"gearboxes/j{n}.md", {"type": "Gearbox", "quantities": {}}, "")
    return tmp_path


def test_a_rebuilt_body_keeps_the_mount_sentence():
    """An ingest after the mount was cited (the shaft quantities from the product page) rebuilds the body from the page's own
    quantities and sources; it used to turn the manual sentence into 'also stated in' and drop 'mounted on'."""
    from twinagent.ingest import _body

    fm = {"type": "Motor", "title": "J3 motor", "quantities": {"frame_size": {"value": 42, "unit": "mm", "source": "page"}},
          "sources": [{"id": "page", "resource": "/documents/p.pdf", "page": 4, "quote": "Frame Size: 42 x 42mm"},
                      {"id": "manual-p130-x", "resource": "/documents/m.pdf", "page": 130, "quote": "Secure J3 motor assembly"}],
          "mount": "/links/link-2.md", "mount_source": "manual-p130-x"}
    body = _body(fm)
    assert "- mounted on [link-2](/links/link-2.md)[^manual-p130-x]" in body and "also stated in" not in body
    assert _body({k: v for k, v in fm.items() if k not in ("mount", "mount_source")}).count("also stated in[^manual-p130-x]") == 1


def _q(root, rel):
    return yaml.safe_load((root / rel).read_text().split("---")[1])["quantities"]


def test_masses_and_densities(tmp_path):
    root = _kdb(tmp_path)
    motors.derive_motor_bodies(root)
    q = {n: _q(root, f"motors/j{n}.md") for n in range(1, 7)}
    assert q[1]["body_mass"]["value"] == pytest.approx(0.602)
    assert q[6]["body_mass"]["value"] == pytest.approx(0.38)
    assert q[3]["envelope_length"]["value"] == 106 and q[5]["envelope_length"]["value"] == 48
    assert "bulk_density" not in q[5]                       # the lead-screw motor has no gearbox: not in the mean
    env = lambda n, a, L: (a * 1e-3) ** 2 * (L * 1e-3)
    mean = (0.602 / env(1, 42, 99.5) + 0.694 / env(3, 42, 106) + 0.338 / env(4, 28, 99) + 0.38 / env(6, 35, 77.5)) / 4
    assert q[2]["body_mass"]["value"] == pytest.approx(mean * env(2, 57, 128))
    assert "bulk_density" in q[2]["body_mass"]["formula"]
    for n, (frame, _, _, mount) in SPECS.items():
        rho = _q(root, f"links/{mount}.md")[f"j{n}_motor_density"]["value"]
        assert rho * env(n, frame, q[n]["envelope_length"]["value"]) == pytest.approx(q[n]["body_mass"]["value"])


def test_missing_mount_and_weights_are_named(tmp_path):
    specs = {n: (s[0], s[1], None, s[3]) for n, s in SPECS.items()}
    root = _kdb(tmp_path, specs)
    fm = yaml.safe_load((root / "motors/j4.md").read_text().split("---")[1])
    del fm["mount"]
    _write(root / "motors/j4.md", fm, "")
    with pytest.raises(ValueError, match="j4.md has no mount.*no geared motor states a net weight"):
        motors.derive_motor_bodies(root)
    assert "body_mass" not in _q(root, "motors/j1.md")      # nothing written
