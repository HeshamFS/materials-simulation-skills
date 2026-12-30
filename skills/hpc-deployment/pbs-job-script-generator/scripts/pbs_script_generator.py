"""Generate a deterministic resource header for PBS Professional and OpenPBS."""

import argparse
import json
import re


_MAX_JOB_NAME_LENGTH = 63
_CLASSIC_JOB_NAME_LENGTH = 15
_MAX_QUEUE_LENGTH = 63
_OPENPBS_QUEUE_LENGTH = 15
_MAX_ACCOUNT_LENGTH = 63
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_HOST_LABEL = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?")
_MAX_NODES = 100_000
_MAX_CPUS_PER_CHUNK = 4_096
_MAX_MEM_GB = 1_048_576


def build_header(
    *,
    job_name: str,
    walltime: str,
    nodes: int = 1,
    ntasks_per_node: int = 1,
    cpus_per_task: int = 1,
    mem_gb: int | None = None,
    queue: str | None = None,
    account: str | None = None,
    place: str | None = None,
) -> dict[str, str | list[str]]:
    """Map a uniform MPI/OpenMP resource request to PBS directives."""
    if len(job_name) > _MAX_JOB_NAME_LENGTH:
        raise ValueError(f"job-name must be at most {_MAX_JOB_NAME_LENGTH} characters")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", job_name):
        raise ValueError("job-name must start with a letter and contain only letters, digits, _ and -")
    if queue is not None:
        name, separator, server = queue.partition("@")
        if len(name) > _MAX_QUEUE_LENGTH or not _IDENTIFIER.fullmatch(name):
            raise ValueError(f"queue name must be a valid identifier of at most {_MAX_QUEUE_LENGTH} characters")
        if separator and (len(server) > 253 or not all(_HOST_LABEL.fullmatch(part) for part in server.split("."))):
            raise ValueError("queue must be a queue name or queue@server with a valid hostname")
    if account is not None and (len(account) > _MAX_ACCOUNT_LENGTH or not _IDENTIFIER.fullmatch(account)):
        raise ValueError(f"account must be a valid identifier of at most {_MAX_ACCOUNT_LENGTH} characters")
    if place is not None and not re.fullmatch(r"(?:free|pack|scatter|vscatter)(?::(?:shared|excl|exclhost))?", place):
        raise ValueError("place must be free, pack, scatter or vscatter, optionally followed by :shared, :excl or :exclhost")

    match = re.fullmatch(r"([0-9]{1,3}):([0-5][0-9]):([0-5][0-9])", walltime)
    if not match:
        raise ValueError("time must be HH:MM:SS with at most 999 hours")
    hours, minutes, seconds = map(int, match.groups())
    if not (hours or minutes or seconds):
        raise ValueError("time must be greater than zero")

    for key, count, maximum in (
        ("nodes", nodes, _MAX_NODES),
        ("ntasks-per-node", ntasks_per_node, _MAX_CPUS_PER_CHUNK),
        ("cpus-per-task", cpus_per_task, _MAX_CPUS_PER_CHUNK),
        ("mem-gb", mem_gb, _MAX_MEM_GB),
    ):
        if count is None and key == "mem-gb":
            continue
        if type(count) is not int or count <= 0:
            raise ValueError(f"{key} must be a positive integer")
        if count > maximum:
            raise ValueError(f"{key} must be at most {maximum}")

    ncpus = ntasks_per_node * cpus_per_task
    if ncpus > _MAX_CPUS_PER_CHUNK:
        raise ValueError(f"MPI ranks times threads must be at most {_MAX_CPUS_PER_CHUNK} CPUs per chunk")
    select = f"{nodes}:ncpus={ncpus}:mpiprocs={ntasks_per_node}:ompthreads={cpus_per_task}"
    if mem_gb is not None:
        select += f":mem={mem_gb}gb"
    directives = [
        f"#PBS -N {job_name}",
        f"#PBS -l select={select}",
        f"#PBS -l walltime={hours:02d}:{minutes:02d}:{seconds:02d}",
    ]
    if place is not None:
        directives.append(f"#PBS -l place={place}")
    if queue is not None:
        directives.append(f"#PBS -q {queue}")
    if account is not None:
        directives.append(f"#PBS -A {account}")
    header = "\n".join(["#!/bin/bash", *directives, ""])
    return {"header": header, "directives": directives}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-name", required=True, help="PBS job name")
    parser.add_argument("--time", required=True, dest="walltime", help="Walltime as HH:MM:SS")
    parser.add_argument("--nodes", type=int, default=1, help="Number of identical resource chunks")
    parser.add_argument("--ntasks-per-node", type=int, default=1, help="MPI ranks per chunk")
    parser.add_argument("--cpus-per-task", type=int, default=1, help="OpenMP threads per MPI rank")
    parser.add_argument("--mem-gb", type=int, help="Memory in GB per chunk")
    parser.add_argument("--queue", help="PBS queue or queue@server")
    parser.add_argument("--account", help="PBS accounting identifier for -A")
    parser.add_argument("--place", help="Optional PBS chunk arrangement, e.g. scatter or scatter:exclhost")
    parser.add_argument("--json", action="store_true", help="Return a structured result")
    args = vars(parser.parse_args())
    as_json = args.pop("json")
    try:
        results = build_header(**args)
    except ValueError as exc:
        parser.error(str(exc))
    else:
        if as_json:
            notes = []
            if len(args["job_name"]) > _CLASSIC_JOB_NAME_LENGTH:
                notes.append(f"Classic PBS installations may limit job names to {_CLASSIC_JOB_NAME_LENGTH} characters.")
            if args["queue"] and len(args["queue"].partition("@")[0]) > _OPENPBS_QUEUE_LENGTH:
                notes.append(f"OpenPBS 23.06.06 limits queue names to {_OPENPBS_QUEUE_LENGTH} characters. Check the site's limit.")
            if args["nodes"] > 1 and args["place"] is None:
                notes.append("PBS may place multiple chunks on the same host. Use --place scatter:exclhost to request a whole host per chunk.")
            print(json.dumps({"inputs": args, "results": results, "notes": notes}, allow_nan=False))
        else:
            print(results["header"], end="")


if __name__ == "__main__":
    main()
