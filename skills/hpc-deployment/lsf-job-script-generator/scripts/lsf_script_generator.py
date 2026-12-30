"""Generate a uniform MPI/OpenMP job header for IBM Spectrum LSF."""

import argparse
import json
import re


_JOB = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,62}")
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,62}")
_MAX_HOSTS = 100_000
_MAX_CORES_PER_HOST = 4096


def build_header(
    *,
    job_name: str,
    walltime: str,
    nodes: int = 1,
    ntasks_per_node: int = 1,
    cpus_per_task: int = 1,
    queue: str | None = None,
    project: str | None = None,
) -> dict[str, str | list[str]]:
    """Translate a uniform task layout into bsub directives without submitting it."""
    if not _JOB.fullmatch(job_name):
        raise ValueError("job-name must start with a letter and use at most 63 letters, digits, _ or -")
    for name, value in (("queue", queue), ("project", project)):
        if value is not None and not _IDENTIFIER.fullmatch(value):
            raise ValueError(f"{name} must start with a letter or digit and use at most 63 letters, digits, _, . or -")

    match = re.fullmatch(r"([0-9]{1,3}):([0-5][0-9]):([0-5][0-9])", walltime)
    if not match:
        raise ValueError("time must have the form HH:MM:SS with at most 999 hours")
    hours, minutes, seconds = map(int, match.groups())
    if seconds:
        raise ValueError("time must use whole minutes because LSF -W has no seconds field")
    if not (hours or minutes):
        raise ValueError("time must be greater than zero")

    for name, count, limit in (
        ("nodes", nodes, _MAX_HOSTS),
        ("ntasks-per-node", ntasks_per_node, _MAX_CORES_PER_HOST),
        ("cpus-per-task", cpus_per_task, _MAX_CORES_PER_HOST),
    ):
        if type(count) is not int or not 1 <= count <= limit:
            raise ValueError(f"{name} must be an integer from 1 to {limit}")
    if ntasks_per_node * cpus_per_task > _MAX_CORES_PER_HOST:
        raise ValueError(f"MPI ranks times threads must be at most {_MAX_CORES_PER_HOST} cores per host")

    # With LSF affinity, -n and ptile count tasks. Cores per task belong in -R.
    placement = f"span[ptile={ntasks_per_node}]"
    if cpus_per_task > 1:
        placement += f" affinity[core({cpus_per_task})]"
    directives = [
        f"#BSUB -J {job_name}",
        f"#BSUB -n {nodes * ntasks_per_node}",
        f'#BSUB -R "{placement}"',
        f"#BSUB -W {hours}:{minutes:02d}",
    ]
    if queue is not None:
        directives.append(f"#BSUB -q {queue}")
    if project is not None:
        directives.append(f"#BSUB -P {project}")
    return {"header": "\n".join(["#!/bin/bash", *directives, ""]), "directives": directives}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-name", required=True, help="LSF job name")
    parser.add_argument("--time", required=True, dest="walltime", help="Run limit in HH:MM:00")
    parser.add_argument("--nodes", type=int, default=1, help="Number of hosts")
    parser.add_argument("--ntasks-per-node", type=int, default=1, help="MPI ranks per host")
    parser.add_argument("--cpus-per-task", type=int, default=1, help="Cores per rank on an affinity-enabled cluster")
    parser.add_argument("--queue", help="Optional LSF queue")
    parser.add_argument("--project", help="Optional LSF accounting project")
    parser.add_argument("--json", action="store_true", help="Return the header, inputs and notes as JSON")
    args = vars(parser.parse_args())
    as_json = args.pop("json")
    try:
        results = build_header(**args)
    except ValueError as exc:
        parser.error(str(exc))
    else:
        if not as_json:
            print(results["header"], end="")
            return
        notes = ["Check the site's runtime normalization policy before using -W as a wall-clock limit."]
        if args["cpus_per_task"] > 1:
            notes.append("Confirm LSF affinity support and check OMP_NUM_THREADS against the requested cores per task.")
        print(json.dumps({"inputs": args, "results": results, "notes": notes}))


if __name__ == "__main__":
    main()
