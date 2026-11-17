"""reproduce_all.py: every step points at an existing script or module, names are unique, and a dry run prints without running."""
import importlib.util
from pathlib import Path

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("reproduce_all", ROOT / "tools" / "reproduce_all.py")
ra = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ra)


def test_steps_exist_and_are_unique():
    for eps in ("yahoo", "factset"):
        steps = ra.DOWNLOADS + ra.local_steps(eps)
        names = [s[0] for s in steps]
        assert len(names) == len(set(names))
        for name, _, cmd, _ in steps:
            if cmd[0] == "-m":
                assert (ROOT / "src" / Path(*cmd[1].split("."))).with_suffix(".py").exists(), name
            else:
                assert (ROOT / cmd[0]).exists(), f"{name}: {cmd[0]}"


def test_events_before_density_before_m4_and_audit_before_m6b():
    names = [s[0] for s in ra.local_steps("yahoo")]
    assert names.index("events") < names.index("density") < names.index("consensus") < names.index("m4") < names.index("m6")
    assert names.index("m6") < names.index("eps_audit") < names.index("m6b")


def test_dry_run_runs_nothing(capsys):
    assert ra.main(["--dry-run", "--eps", "factset", "--from", "m6"]) == 0
    out = capsys.readouterr().out
    assert "run_m6.py --eps-main factset" in out and "run_m6b.py --eps-main factset" in out and "density" not in out
