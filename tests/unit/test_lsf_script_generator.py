import pytest

from tests.unit._utils import load_module


lsf = load_module(
    "lsf_script_generator",
    "skills/hpc-deployment/lsf-job-script-generator/scripts/lsf_script_generator.py",
)


def test_single_rank_header():
    output = lsf.build_header(job_name="run", walltime="0:01:00")
    assert output["directives"] == [
        "#BSUB -J run",
        "#BSUB -n 1",
        '#BSUB -R "span[ptile=1]"',
        "#BSUB -W 0:01",
    ]
    assert output["header"] == "\n".join(["#!/bin/bash", *output["directives"], ""])


def test_hybrid_job_counts_ranks_separately_from_cores():
    output = lsf.build_header(
        job_name="hybrid_2-a", walltime="01:05:00", nodes=3, ntasks_per_node=4,
        cpus_per_task=8, queue="gpu.long-1", project="7_project",
    )
    assert output["directives"] == [
        "#BSUB -J hybrid_2-a",
        "#BSUB -n 12",
        '#BSUB -R "span[ptile=4] affinity[core(8)]"',
        "#BSUB -W 1:05",
        "#BSUB -q gpu.long-1",
        "#BSUB -P 7_project",
    ]


@pytest.mark.parametrize("walltime", ["00:00:00", "1:60:00", "1:05:01", "1:5:00", "1:05", "1000:00:00"])
def test_invalid_walltime(walltime):
    with pytest.raises(ValueError):
        lsf.build_header(job_name="run", walltime=walltime)


@pytest.mark.parametrize("field", ["job_name", "queue", "project"])
def test_identifier_limits(field):
    args = {"job_name": "run", "walltime": "999:59:00", field: "a" * 63}
    output = lsf.build_header(**args)
    assert "a" * 63 in output["header"]
    assert "#BSUB -W 999:59" in output["directives"]
    for invalid in ("a" * 64, "a\n#BSUB -q other", "-option", "caf\u00e9"):
        with pytest.raises(ValueError):
            lsf.build_header(**{**args, field: invalid})


@pytest.mark.parametrize("job_name", ["1run", "run.name", "bad name"])
def test_job_name_rejects_invalid_characters(job_name):
    with pytest.raises(ValueError):
        lsf.build_header(job_name=job_name, walltime="1:00:00")


@pytest.mark.parametrize("field, maximum", [("nodes", 100_000), ("ntasks_per_node", 4096), ("cpus_per_task", 4096)])
def test_resource_limits(field, maximum):
    args = {"job_name": "run", "walltime": "1:00:00"}
    lsf.build_header(**args, **{field: maximum})
    for invalid in (0, maximum + 1):
        with pytest.raises(ValueError):
            lsf.build_header(**args, **{field: invalid})


def test_core_limit_applies_per_host():
    args = {"job_name": "run", "walltime": "1:00:00", "nodes": 2, "cpus_per_task": 8}
    assert "#BSUB -n 1024" in lsf.build_header(**args, ntasks_per_node=512)["directives"]
    with pytest.raises(ValueError):
        lsf.build_header(**args, ntasks_per_node=513)
