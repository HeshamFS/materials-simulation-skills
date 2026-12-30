---
name: lsf-job-script-generator
description: >
  Generates IBM Spectrum LSF job headers for uniform MPI and OpenMP workloads.
  Use when translating a CPU layout to bsub directives or checking task counts,
  placement, core affinity, run limits, queues and projects before submission.
allowed-tools: Read, Bash
metadata:
  version: "1.0.0"
  security_tier: high
  last_deterministic_eval: "2026-12-31"
  agent_evaluation_status: "not_revalidated"
  standards:
    - "IBM Spectrum LSF 10.1, job scripts: https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=bsub-write-job-scripts"
    - "IBM Spectrum LSF 10.1, bsub -n: https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=o-n-1"
    - "IBM Spectrum LSF 10.1, span: https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=strings-span-string"
    - "IBM Spectrum LSF 10.1, affinity examples: https://www.ibm.com/docs/en/SSWRJV_10.1.0/pdf/spectrum-lsf-10.1.0-documentation.pdf#page=761"
    - "IBM Spectrum LSF 10.1, bsub -W: https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=o-w-1"
---

# LSF Job Script Generator

## Goal

Turn a uniform CPU request into a header that preserves the number of MPI
ranks and the number of cores each rank needs.

## Requirements

Python 3.10 or newer. Generating a header works offline without LSF.

## Inputs to Gather

| Input | Meaning |
| --- | --- |
| `--job-name` | Job name starting with an ASCII letter, up to 63 characters |
| `--time` | Positive run limit in `H:MM:SS` with one to three hour digits, up to `999:59:00`. Seconds must be `00`. |
| `--nodes` | Number of hosts, 1 to 100,000 |
| `--ntasks-per-node` | MPI ranks per host, 1 to 4,096 |
| `--cpus-per-task` | Cores per rank, 1 to 4,096 |
| `--queue` | Optional site queue for `#BSUB -q` |
| `--project` | Optional accounting project for `#BSUB -P` |

The three resource counts each default to 1. The generator allows up to
4,096 cores per host across all ranks. The site may impose lower limits.

## Decision Guidance

For pure MPI, use one core per rank. For a threaded MPI solver, choose the
cores per rank separately. For a single OpenMP process, request one host
and one task with the desired number of cores.

## Script Outputs

The default output is the script header. Use `--json` to inspect the request
and site-dependent assumptions.

| Script | Output | Meaning |
| --- | --- | --- |
| `scripts/lsf_script_generator.py` | `inputs` | Parsed arguments with `walltime` for `--time`. Omitted queue and project are `null`. |
| same | `results.header` | Shebang and complete header |
| same | `results.directives` | Ordered `#BSUB` lines |
| same | `notes` | Run-limit normalization guidance and, for threaded tasks, affinity and `OMP_NUM_THREADS` guidance |

## Workflow

1. Confirm the queue, project, host capacity and run limit with the site.
2. Generate the header and compare the task layout with the solver's MPI
   decomposition.
3. Place the site's launch commands after the directives in the job script.

## Verification checklist

- `-n` equals hosts times MPI ranks per host.
- In `span[ptile=P]`, `P` is the rank count per host.
- For more than one core per rank, `affinity[core(T)]` requests `T`
  cores per task. Check the inherited `OMP_NUM_THREADS` setting.
- `-W` preserves the requested hours and minutes.

## Common pitfalls

- Multiplying the task count by the thread count can launch too many MPI
  ranks. Set the solver's rank count to match `-n`.
- A placement request alone does not reserve a whole host for exclusive use.
- LSF may scale the run limit according to host CPU factors. Confirm the
  cluster's normalization policy when planning checkpoint intervals.

## CLI Examples

```bash
python skills/hpc-deployment/lsf-job-script-generator/scripts/lsf_script_generator.py \
  --job-name phasefield --time 01:30:00 --nodes 2 --ntasks-per-node 4 \
  --cpus-per-task 8 --queue compute --project P123 --json
```

## Conversational Workflow Example

A phase-field solver decomposes a mesh into eight MPI subdomains. Each rank
uses eight OpenMP threads. With four ranks on each of two hosts, request
`#BSUB -n 8` and `#BSUB -R "span[ptile=4] affinity[core(8)]"`. Each host
needs 32 cores. The requested 90-minute run limit becomes `#BSUB -W 1:30`.

## Error Handling

Invalid input produces a message on standard error and exit status 2.
For a duration with nonzero seconds, choose a whole-minute limit explicitly.

## Limitations

The generator covers uniform CPU tasks. It leaves memory, GPUs and launcher
commands to the site. It cannot verify local queue access, host topology or
whether affinity scheduling is enabled.

## Security

### Input Validation

Job names allow ASCII letters, digits, underscores and hyphens after the
initial letter. Queue and project names start with an ASCII letter or digit
and also allow periods, underscores and hyphens. Each identifier is limited
to 63 characters. Resource counts are bounded positive integers.

### File Access

The generator writes to standard output. It does not read or modify workload
files.

### Tool Restrictions

Use Read to consult the directive reference and Bash to run the generator.
The script does not submit jobs or launch the solver.

### Safety Measures

The generator builds directive lines from validated values without evaluating
shell commands. Check the header against the site's policies before use.

## References

Read the [LSF directive reference](references/lsf_directives.md) when checking
slot allocation, thread placement or the effective run limit.

## Version History

- v1.0.0 (2026-12-31) - Initial LSF header generator.
