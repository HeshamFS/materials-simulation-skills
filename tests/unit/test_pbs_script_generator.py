import pytest

from tests.unit._utils import load_module


pbs = load_module(
    "pbs_script_generator",
    "skills/hpc-deployment/pbs-job-script-generator/scripts/pbs_script_generator.py",
)


def test_single_chunk_header():
    output = pbs.build_header(job_name="run", walltime="0:15:00")
    assert output["directives"] == [
        "#PBS -N run",
        "#PBS -l select=1:ncpus=1:mpiprocs=1:ompthreads=1",
        "#PBS -l walltime=00:15:00",
    ]
    assert output["header"] == "\n".join(["#!/bin/bash", *output["directives"], ""])


def test_explicit_chunk_placement():
    output = pbs.build_header(job_name="run", walltime="0:15:00", nodes=2, place="scatter:exclhost")
    assert "#PBS -l place=scatter:exclhost" in output["directives"]


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"job_name": "bad name"}, "job-name"),
        ({"queue": "bad queue"}, "queue"),
        ({"queue": "compute@"}, "queue"),
        ({"queue": "@server"}, "queue"),
        ({"queue": "compute@pbs@server"}, "queue"),
        ({"queue": "compute@pbs..example"}, "queue"),
        ({"queue": "compute@-pbs"}, "queue"),
        ({"queue": "compute@pbs\n#PBS -A other"}, "queue"),
        ({"queue": "compute@" + "x" * 64}, "queue"),
        ({"queue": "compute@" + ".".join(["x" * 63] * 4)}, "queue"),
        ({"account": ""}, "account"),
        ({"account": "-q"}, "account"),
        ({"account": "project other"}, "account"),
        ({"account": "project\n#PBS -q other"}, "account"),
        ({"account": "a" * 64}, "account"),
        ({"place": "scatter\n#PBS -q compute"}, "place"),
        ({"place": "pack:scatter"}, "place"),
        ({"walltime": "01:60:00"}, "HH:MM:SS"),
        ({"walltime": "00:00:00"}, "greater than zero"),
        ({"cpus_per_task": 0}, "cpus-per-task"),
        ({"mem_gb": float("inf")}, "mem-gb"),
    ],
)
def test_invalid_resources(overrides, message):
    defaults = {"job_name": "run", "walltime": "00:15:00"}
    with pytest.raises(ValueError, match=message):
        pbs.build_header(**{**defaults, **overrides})


@pytest.mark.parametrize(
    ("field", "maximum", "directive"),
    [
        ("nodes", 100_000, "select=100000:"),
        ("ntasks_per_node", 4_096, ":mpiprocs=4096:"),
        ("cpus_per_task", 4_096, ":ompthreads=4096"),
        ("mem_gb", 1_048_576, ":mem=1048576gb"),
    ],
)
def test_resource_limits(field, maximum, directive):
    defaults = {"job_name": "run", "walltime": "00:15:00"}
    assert directive in pbs.build_header(**defaults, **{field: maximum})["header"]
    with pytest.raises(ValueError, match=field.replace("_", "-")):
        pbs.build_header(**defaults, **{field: maximum + 1})


def test_pbs_identifier_and_walltime_limits():
    job_name = "a" * 63
    queue = "q" * 63
    account = "a" * 63
    output = pbs.build_header(job_name=job_name, walltime="999:59:59", queue=queue + "@pbs", account=account)
    assert f"#PBS -N {job_name}" in output["directives"]
    assert f"#PBS -q {queue}@pbs" in output["directives"]
    assert f"#PBS -A {account}" in output["directives"]
    assert "#PBS -l walltime=999:59:59" in output["directives"]

    with pytest.raises(ValueError, match="job-name"):
        pbs.build_header(job_name=job_name + "a", walltime="01:00:00")
    with pytest.raises(ValueError, match="queue"):
        pbs.build_header(job_name=job_name, walltime="01:00:00", queue=queue + "q")
    with pytest.raises(ValueError, match="999"):
        pbs.build_header(job_name=job_name, walltime="1000:00:00")


def test_combined_cpus_per_chunk_limit():
    with pytest.raises(ValueError, match="CPUs per chunk"):
        pbs.build_header(job_name="run", walltime="01:00:00", ntasks_per_node=2049, cpus_per_task=2)
