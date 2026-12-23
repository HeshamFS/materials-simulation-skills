# PBS resource mapping

For uniform requests, a PBS `select` resource list contains the number of
chunks and the resource values per chunk. Multiply MPI ranks per chunk
(`mpiprocs`) by threads per rank (`ompthreads`) for that chunk's `ncpus`.
Optional `mem` is also per chunk. Walltime applies to the whole job.

PBS directives precede the first executable line in the job script. Confirm
the queue and the placement policy with the receiving site. The selected
number of chunks can differ from the number of physical hosts.

## Working directory

With the default home sandbox, PBS starts the job in `$HOME`. The variable
`PBS_O_WORKDIR` records the directory where the user ran `qsub`. When that
directory is accessible on the execution host, add this after all directives
to start the workload there:

```bash
cd "$PBS_O_WORKDIR" || exit 1
```

## Placement

`#PBS -l place=scatter:excl` requests one MPI-bearing chunk per host and
exclusive use of the selected virtual nodes (vnodes). On a cluster with
multiple vnodes per host, use `scatter:exclhost` to request an entire host
for each chunk. Confirm the site's sharing policy before adding either
directive.

## References

- [OpenPBS 23.06.06 qsub(1B)](https://github.com/openpbs/openpbs/blob/v23.06.06/doc/man1/qsub.1B)
- [OpenPBS 23.06.06 pbs_resources(7B)](https://github.com/openpbs/openpbs/blob/v23.06.06/doc/man1/pbs_resources.7B)
- [NCAR PBS job scripts](https://ncar-hpc-docs.readthedocs.io/en/latest/pbs/job-scripts/)
- [Argonne LCRC running jobs on PBS Pro](https://docs.lcrc.anl.gov/running-jobs-at-lcrc/pbs-pro/)
