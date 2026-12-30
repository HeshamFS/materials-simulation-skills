# IBM Spectrum LSF 10.1 directive reference

## Script layout

Use uppercase `#BSUB` directives at the start of lines before the workload.
LSF reads these options from a script supplied on standard input, as in
`bsub < job.sh`. Options on the submission command line take precedence.
The generator only prints the header.

| Directive | Purpose |
| --- | --- |
| `#BSUB -J phasefield` | Name the job |
| `#BSUB -q compute` | Select a queue when requested |
| `#BSUB -P P123` | Associate the job with an accounting project when requested |

Check the site's valid queue and project names. See IBM's
[job script syntax](https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=bsub-write-job-scripts),
[job names](https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=o-j),
[queues](https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=o-q-1) and
[project names](https://www.ibm.com/docs/en/SSWRJV_10.1.0/pdf/spectrum-lsf-10.1.0-documentation.pdf#page=307).

## Tasks, slots and threads

The generator assumes one LSF task per MPI rank. For `H` hosts with `P`
ranks per host and `T` cores per rank, request `H * P` tasks with `-n`.
The scheduler uses the task count to allocate slots. The mapping from slots
to physical CPUs depends on site configuration.

The resource string `span[ptile=P]` groups the tasks by host. LSF can give
the last host a smaller group when the total is uneven. Here the total
is a multiple of `P`. For `T > 1`, the same resource string also includes
`affinity[core(T)]`. This asks LSF to allocate `T` cores per task on hosts
configured for affinity scheduling.

For two hosts with four ranks each and eight cores per rank, the relevant
directives are

```text
#BSUB -n 8
#BSUB -R "span[ptile=4] affinity[core(8)]"
```

This requests 64 cores across eight tasks. Verify the MPI launcher's
mapping and the OpenMP runtime settings. LSF may set `OMP_NUM_THREADS`
from the affinity request when the variable is unset. A value already set
at submission can override the intended thread count.

See IBM's [task count](https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=o-n-1),
[span syntax](https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=strings-span-string),
[CPU allocation examples](https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=tips-allocating-cpus-as-blocks-parallel-jobs),
[hybrid affinity examples](https://www.ibm.com/docs/en/SSWRJV_10.1.0/pdf/spectrum-lsf-10.1.0-documentation.pdf#page=761),
[host affinity configuration](https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=files-lsbhosts)
and [environment variables](https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=variables-environment-variable-reference).

## Run limits

LSF accepts `-W` in minutes or hours and minutes. The generator takes
`H:MM:SS`, requires zero seconds and writes `H:MM`. For example,
`01:30:00` becomes `#BSUB -W 1:30`.

LSF can normalize the requested run limit using CPU factors for the reference
and execution hosts. With `ABS_RUNLIMIT=Y` the cluster uses elapsed wall time.
Check that policy before relying on a specific elapsed duration.

See IBM's [run limit option](https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=o-w-1)
and [run-time normalization](https://www.ibm.com/docs/en/spectrum-lsf/10.1.0?topic=limit-normalized-run-time).
