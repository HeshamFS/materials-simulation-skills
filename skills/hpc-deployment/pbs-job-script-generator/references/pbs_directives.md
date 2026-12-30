# PBS resource mapping

For uniform requests, a PBS `select` resource list contains the number of
chunks and the resource values per chunk. Multiply MPI ranks per chunk
(`mpiprocs`) by threads per rank (`ompthreads`) for that chunk's `ncpus`.
Optional `mem` is also per chunk. Walltime applies to the whole job.

PBS directives precede the first executable line in the job script. Confirm
the queue and the placement policy with the receiving site. The selected
number of chunks can differ from the number of physical hosts.

## Destination and accounting

`#PBS -q compute@pbs.example.org` selects a queue on a particular server.
Omit the suffix to use the default server. The generator allows queue names
up to 63 characters for sites that support them. OpenPBS 23.06.06 defines
[`PBS_MAXQUEUENAME` as 15](https://github.com/openpbs/openpbs/blob/v23.06.06/src/include/pbs_ifl.h#L451).
Use `#PBS -A P123` to charge the job to a site-provided account.

## Working directory

With the default home sandbox, PBS starts the job in `$HOME`. The variable
`PBS_O_WORKDIR` records the directory where the user ran `qsub`. When that
directory is accessible on the execution host, add this after all directives
to start the workload there:

```bash
cd "$PBS_O_WORKDIR" || exit 1
```

## Placement

`scatter` spreads MPI-bearing chunks across hosts. `vscatter` spreads
them across virtual nodes (vnodes), which can share a physical host.
Neither arrangement alone requests exclusivity. Use `scatter:excl` to
reserve the selected vnodes or `scatter:exclhost` for a whole host per
chunk. Confirm the site's sharing policy before submitting the job.

## References

- [PBS Professional User's Guide, table 4-3, placement modifiers](https://help.altair.com/2021.1.1/PBSProfessional/PBS2021.1.1.pdf#page=1705)

- [OpenPBS 23.06.06 qsub(1B)](https://github.com/openpbs/openpbs/blob/v23.06.06/doc/man1/qsub.1B)
- [OpenPBS 23.06.06 pbs_resources(7B)](https://github.com/openpbs/openpbs/blob/v23.06.06/doc/man1/pbs_resources.7B)
- [NCAR PBS job scripts](https://ncar-hpc-docs.readthedocs.io/en/latest/pbs/job-scripts/)
- [Argonne LCRC running jobs on PBS Pro](https://docs.lcrc.anl.gov/running-jobs-at-lcrc/pbs-pro/)
