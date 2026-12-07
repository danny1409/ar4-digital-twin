"""twin improve's fix agent gets the tools of its group of findings only: a kDB or mass finding cannot reach FreeCAD."""

from kdb_tools.config import Config

from twinagent import improve

CAD_TOOLS = {"rebuild_link_cad", "rebuild_gripper_cad", "rebuild_motor_cad", "assemble_and_guisave", "assemble_motors_and_guisave"}
KDB_TOOLS = {"reingest", "rewrite_joint_limits", "derive", "search_manual", "read_manual_page", "cite_motor_mount"}


def _tools(kind):
    cfg = Config(model="test", base_url="http://localhost:1/v1", api_key="x", context=8000)
    agent = improve.make_agent(cfg, kind)
    return set(agent._function_toolset.tools)


def test_kdb_group_has_no_freecad_tools():
    tools = _tools("kdb")
    assert KDB_TOOLS <= tools and not (CAD_TOOLS & tools)


def test_cad_group_has_no_kdb_writers():
    tools = _tools("cad")
    assert CAD_TOOLS <= tools and not (KDB_TOOLS & tools)
    assert {"read_page", "recheck"} <= tools


def test_grouping():
    sync = improve.Finding(id="F1", source="twin-sync", rule="sync.value", where="cad/link-2.FCStd", message="")
    mass = improve.Finding(id="F2", source="sanity", rule="mass.gap", where="twin/build.py", message="")
    assert improve.is_cad(sync) and not improve.is_cad(mass)
    drift = improve.Finding(id="F3", source="motor-cad", rule="motor-cad.drift", where="cad/motors/j3.FCStd", message="")
    assert improve.is_cad(drift)                                  # a motor document finding gets the FreeCAD tools, not the kDB's
