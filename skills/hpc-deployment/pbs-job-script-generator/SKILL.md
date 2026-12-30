---
name: pbs-job-script-generator
description: >
  Generates PBS Professional and OpenPBS job headers with uniform MPI and
  OpenMP layouts. Use when translating a basic SLURM resource request to PBS
  or composing and checking PBS CPU, memory, walltime and queue directives.
allowed-tools: Read, Bash
metadata:
  version: "1.0.0"
  security_tier: high
  agent_evaluation_status: "not_revalidated"
  standards:
    - "OpenPBS 23.06.06 qsub(1B): https://github.com/openpbs/openpbs/blob/v23.06.06/doc/man1/qsub.1B"
    - "OpenPBS 23.06.06 pbs_resources(7B): https://github.com/openpbs/openpbs/blob/v23.06.06/doc/man1/pbs_resources.7B"
---

# PBS Job Script Generator

## Goal

Generate a PBS header for identical CPU resource chunks.

## Requirements

Python 3.10 or newer. Header generation needs no scheduler installation.

## Inputs to Gather

| Input | Meaning |
| --- | --- |
| `--job-name` | PBS job name, up to 63 characters. Use at most 15 for classic PBS compatibility. |
| `--time` | Positive duration in HH:MM:SS, up to 999:59:59 |
| `--nodes` | 1 to 100,000 identical chunks |
| `--ntasks-per-node` | 1 to 4,096 MPI ranks per chunk |
| `--cpus-per-task` | 1 to 4,096 threads per MPI rank |
| `--mem-gb` | Optional integer GB of memory per chunk, from 1 to 1,048,576 |
| `--queue` | Optional `queue` or `queue@server`. The queue name can have up to 63 characters. OpenPBS 23.06.06 limits it to 15. |
| `--account` | Optional accounting identifier for `#PBS -A`, up to 63 characters |
| `--place` | Optional `free`, `pack`, `scatter` or `vscatter` arrangement, with an optional `:shared`, `:excl` or `:exclhost` suffix |

Ranks times threads must fit within 4,096 CPUs per chunk. Check local site
limits before submitting a job.

## Decision Guidance

For a pure MPI job, use one thread per rank. For a hybrid job, request the MPI
rank count and threads per rank separately. Check local site policy for the
queue name, the resources per chunk and whether each chunk occupies one node.
Use `--place scatter:exclhost` when each MPI chunk needs a whole host.
Plain `scatter` controls placement without requesting exclusive access.
Supply `--account` when the site requires a billing allocation.

## Script Outputs

| Script | Output | Meaning |
| --- | --- | --- |
| `scripts/pbs_script_generator.py` | `inputs` | Parsed arguments and defaults, with `walltime` for `--time` and `null` for omitted memory, queue, account and placement |
| same | `results.header` | Shebang and complete directives |
| same | `results.directives` | Directive lines in order |
| same | `notes` | Warnings for long job or queue names and multi-chunk requests without explicit placement |

## Workflow

1. Identify the target scheduler and collect the site's resource limits.
2. Generate the PBS header and check the chunk count, ranks and threads.
3. Append the user's existing workload commands after the directives.

## Verification checklist

- `ncpus` per chunk equals MPI ranks times threads per rank.
- `mem` is allocated per resource chunk and `walltime` applies to the job.
- PBS directives appear before the workload commands.

## Common pitfalls

- Request the thread and rank counts separately. Multiply them to get the
  CPU count for each chunk.
- PBS can start the job in `$HOME`. To run in the submission directory,
  add `cd "$PBS_O_WORKDIR" || exit 1` after all directives if that directory
  is accessible from the execution host.
- Multiple chunks can share one host when placement is omitted. Use
  `--place scatter:excl` to spread MPI chunks across hosts and reserve the
  selected vnodes where site policy allows it. Use `scatter:exclhost` when the
  job needs whole hosts.

## CLI Examples

```bash
python skills/hpc-deployment/pbs-job-script-generator/scripts/pbs_script_generator.py \
  --job-name example --time 00:30:00 --nodes 2 --ntasks-per-node 4 \
  --cpus-per-task 8 --mem-gb 32 --queue compute@pbs.example.org \
  --account P123 --place scatter:exclhost --json
```

## Conversational Workflow Example

For two chunks with four MPI ranks and eight threads per rank, the request has
32 CPUs per chunk. Verify that the site's compute queue can provide this layout.

## Error Handling

Invalid arguments return status 2 with a description. Correct the requested
resource or ask for the site's allowed values.

## Limitations

The script emits a header only. Mixed chunks, GPUs and resource grouping
are outside its resource model. Verify that the account can use the queue.

## Security

### Input Validation

Queue names and accounts must start with an ASCII letter or digit and may
also contain periods, underscores and hyphens. The optional server hostname
allows up to 253 characters in labels of up to 63 characters each.
Resource counts must be positive bounded integers. Invalid inputs return exit status 2.

### File Access

The script writes the header to standard output and does not read or write
workload files.

### Tool Restrictions

Use the shell to run the header generator during planning. The generator
does not launch a scheduler command.

### Safety Measures

Check the generated resource limits and local queue policy before submitting
the completed script to a cluster.

## References

Read the [PBS resource mapping and scheduler references](references/pbs_directives.md)
when choosing a working directory or placement policy.

## Version History

- v1.0.0 (2026-11-18) — Initial PBS header generator.
