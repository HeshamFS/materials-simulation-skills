<p align="center">
  <a href="https://heshamfs.github.io/materials-simulation-skills/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://heshamfs.github.io/materials-simulation-skills/readme/banner-dark.webp">
      <img src="https://heshamfs.github.io/materials-simulation-skills/readme/banner-light.webp" width="100%" alt="Materials Simulation Skills. Give your AI coding agent tested Python tools for computational materials science.">
    </picture>
  </a>
</p>

<h3 align="center">
  <a href="https://heshamfs.github.io/materials-simulation-skills/#library">Browse&nbsp;the&nbsp;skills</a> &nbsp;&nbsp;
  <a href="https://heshamfs.github.io/materials-simulation-skills/#install">Install</a> &nbsp;&nbsp;
  <a href="https://heshamfs.github.io/materials-simulation-skills/#how">Try&nbsp;a&nbsp;live&nbsp;check</a> &nbsp;&nbsp;
  <a href="#documentation">Docs</a>
</h3>

<p align="center">
  <a href="https://github.com/HeshamFS/materials-simulation-skills/actions/workflows/ci.yml"><img src="https://github.com/HeshamFS/materials-simulation-skills/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://pypi.org/project/materials-simulation-skills/"><img src="https://img.shields.io/pypi/v/materials-simulation-skills.svg?color=164fea" alt="PyPI"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10--3.12-164fea.svg" alt="Python 3.10 to 3.12"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-164fea.svg" alt="Apache 2.0 license"></a>
  <a href="https://agentskills.io"><img src="https://img.shields.io/badge/Agent_Skills-standard-164fea.svg" alt="Agent Skills standard"></a>
</p>

## Ask a question, get a checked answer

<p align="center">
  <a href="https://heshamfs.github.io/materials-simulation-skills/#how"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/stable.svg" width="410" alt="Grid spacing 10 mm, flow speed 2 m/s, time step 4 ms. Yes, it is stable. The Courant number is 0.8, within the limit of 1. The computed pulse stays close to the exact one."></a>
  <a href="https://heshamfs.github.io/materials-simulation-skills/#how"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/unstable.svg" width="410" alt="The same case with a time step of 6 ms. No, it will blow up. The Courant number is 1.2, above the limit of 1. The computed pulse breaks into growing oscillations."></a>
</p>

A skill is a folder of instructions plus small, tested scripts. Your agent finds the right one on its own, runs its script with your numbers and explains the result, so it stops guessing. This is the command behind the second answer, and every script runs by hand like this:

```bash
pip install materials-simulation-skills
mss run numerical-stability cfl_checker -- --dx 0.01 --dt 0.006 --velocity 2 --json
```

## Install

```bash
npx skills add HeshamFS/materials-simulation-skills
```

This works with Claude Code, Codex, Cursor, GitHub Copilot, Antigravity and other tools that follow the open [Agent Skills standard](https://agentskills.io). The **[installer on the website](https://heshamfs.github.io/materials-simulation-skills/#install)** builds the exact command for your agent.

<details>
<summary>Other ways to install</summary>

**Pinned to a release**

```bash
gh skill install HeshamFS/materials-simulation-skills --pin v1.1.0
```

**As a Claude Code plugin**

```text
/plugin marketplace add HeshamFS/materials-simulation-skills
```

**A curated bundle into one agent, with the `mss` CLI**

```bash
pip install materials-simulation-skills
mss bundles                                                  # list bundles
mss install --agent claude --bundle verification-and-validation
```

The per-agent guide is in **[docs/INSTALL.md](docs/INSTALL.md)**.

</details>

Then ask in your own words:

```text
Is dt=0.001 stable for advection with v=2.0 m/s and dx=0.01?
```

```text
My GMRES solve stalls. Which preconditioner should I try?
```

```text
Use convergence-study to check if my mesh is in the asymptotic range:
h = 0.4, 0.2, 0.1 gave stress = 98.5, 99.6, 99.9 MPa.
```

## The skills

**26 skills** in 8 categories. Select one to see what it does, with real commands and outputs.

<p align="center">
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-convergence-study"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/convergence-study.svg" width="160" alt="Convergence study: Measure the real order of convergence and the error on your finest mesh." title="Measure the real order of convergence and the error on your finest mesh."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-differentiation-schemes"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/differentiation-schemes.svg" width="160" alt="Differentiation schemes: Pick a finite-difference scheme and get its exact stencil coefficients." title="Pick a finite-difference scheme and get its exact stencil coefficients."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-linear-solvers"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/linear-solvers.svg" width="160" alt="Linear solvers: Choose a solver and preconditioner for Ax = b, and find out why one stalls." title="Choose a solver and preconditioner for Ax = b, and find out why one stalls."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-mesh-generation"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/mesh-generation.svg" width="160" alt="Mesh generation: Size a grid from the physics and check cell quality before you run." title="Size a grid from the physics and check cell quality before you run."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-nonlinear-solvers"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/nonlinear-solvers.svg" width="160" alt="Nonlinear solvers: Choose and tune Newton-type solvers, and diagnose slow convergence." title="Choose and tune Newton-type solvers, and diagnose slow convergence."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-numerical-integration"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/numerical-integration.svg" width="160" alt="Numerical integration: Pick a time integrator, set tolerances and control the step size." title="Pick a time integrator, set tolerances and control the step size."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-numerical-stability"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/numerical-stability.svg" width="160" alt="Numerical stability: Check whether a time step is stable before the run blows up." title="Check whether a time step is stable before the run blows up."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-time-stepping"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/time-stepping.svg" width="160" alt="Time stepping: Plan the time step, ramp-up, output times and checkpoints." title="Plan the time step, ramp-up, output times and checkpoints."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-md-analysis-planner"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/md-analysis-planner.svg" width="160" alt="MD analysis planner: Plan RDF, diffusion and other MD analysis before trusting the trajectory." title="Plan RDF, diffusion and other MD analysis before trusting the trajectory."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-parameter-optimization"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/parameter-optimization.svg" width="160" alt="Parameter optimization: Design experiments, rank parameters and choose an optimizer." title="Design experiments, rank parameters and choose an optimizer."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-performance-profiling"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/performance-profiling.svg" width="160" alt="Performance profiling: Find the slow phase, measure parallel scaling and estimate memory." title="Find the slow phase, measure parallel scaling and estimate memory."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-post-processing"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/post-processing.svg" width="160" alt="Post processing: Extract fields, statistics and convergence from simulation output." title="Extract fields, statistics and convergence from simulation output."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-simulation-orchestrator"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/simulation-orchestrator.svg" width="160" alt="Simulation orchestrator: Generate parameter sweeps, track the jobs and collect the results." title="Generate parameter sweeps, track the jobs and collect the results."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-simulation-validator"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/simulation-validator.svg" width="160" alt="Simulation validator: Check a simulation before, during and after the run." title="Check a simulation before, during and after the run."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-workflow-engine-mapper"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/workflow-engine-mapper.svg" width="160" alt="Workflow engine mapper: Decide between atomate2, jobflow, AiiDA, pyiron or a plain script." title="Decide between atomate2, jobflow, AiiDA, pyiron or a plain script."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-ontology-explorer"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/ontology-explorer.svg" width="160" alt="Ontology explorer: Browse and search the classes and properties in CMSO and ASMO." title="Browse and search the classes and properties in CMSO and ASMO."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-ontology-mapper"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/ontology-mapper.svg" width="160" alt="Ontology mapper: Translate terms and crystal data into standard ontology annotations." title="Translate terms and crystal data into standard ontology annotations."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-ontology-validator"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/ontology-validator.svg" width="160" alt="Ontology validator: Check annotations for unknown terms, wrong relations and missing fields." title="Check annotations for unknown terms, wrong relations and missing fields."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-hpc-runtime-doctor"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/hpc-runtime-doctor.svg" width="160" alt="HPC runtime doctor: Find out why a cluster job failed, stalled or ran slowly." title="Find out why a cluster job failed, stalled or ran slowly."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-slurm-job-script-generator"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/slurm-job-script-generator.svg" width="160" alt="SLURM job script generator: Get a correct sbatch script, with conflicting requests flagged." title="Get a correct sbatch script, with conflicting requests flagged."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-pbs-job-script-generator"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/pbs-job-script-generator.svg" width="160" alt="PBS job script generator: Generate PBS Professional and OpenPBS job headers for MPI and OpenMP jobs." title="Generate PBS Professional and OpenPBS job headers for MPI and OpenMP jobs."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-lsf-job-script-generator"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/lsf-job-script-generator.svg" width="160" alt="LSF job script generator: Generate IBM Spectrum LSF headers with MPI task placement and core affinity." title="Generate IBM Spectrum LSF headers with MPI task placement and core affinity."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-benchmark-and-mms-planner"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/benchmark-and-mms-planner.svg" width="160" alt="Benchmark and MMS planner: Plan the benchmarks and manufactured solutions that put a solver to the test." title="Plan the benchmarks and manufactured solutions that put a solver to the test."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-fair-simulation-packager"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/fair-simulation-packager.svg" width="160" alt="FAIR simulation packager: Package inputs, outputs, units and hashes so others can reproduce the run." title="Package inputs, outputs, units and hashes so others can reproduce the run."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-simulation-failure-triage"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/simulation-failure-triage.svg" width="160" alt="Simulation failure triage: Classify a failed run and get a safe, one-change-at-a-time retry plan." title="Classify a failed run and get a safe, one-change-at-a-time retry plan."></a>
<a href="https://heshamfs.github.io/materials-simulation-skills/#skill-skill-evaluator"><img src="https://heshamfs.github.io/materials-simulation-skills/readme/skill-evaluator.svg" width="160" alt="Skill evaluator: Test whether a skill actually helps an agent, on any agent CLI." title="Test whether a skill actually helps an agent, on any agent CLI."></a>
</p>

The same list as text is in **[docs/SKILLS.md](docs/SKILLS.md)**, and in machine-readable form in [`skills_index.json`](skills_index.json).

## How it's tested

- **Scripts are tested.** Unit, integration, analytic-oracle and negative-control tests run in CI on Python 3.10 to 3.12 across Linux, macOS and Windows.
- **Documented numbers are checked.** Every eval case runs its script and asserts the exact output, so the docs cannot drift from the code. Latest run ([2026-10-20](docs/evaluations/2026-10-20.md)): 115 cases, 131 checks, 725 assertions passed.
- **Rules cite their source**, such as ASME V&V20, the SchedMD `sbatch` spec and CMSO IRIs.
- **Not yet shown:** that a live agent gives better scientific answers with these skills than without them. The harness to measure it exists, and the work is tracked in [#13](https://github.com/HeshamFS/materials-simulation-skills/issues/13).

Read **[validation scope and remaining limits](docs/VALIDATION_SCOPE.md)** before treating a passing check as evidence about a physical simulation. Method and harness: [evaluation methodology](docs/EVALUATION_METHODOLOGY.md) and [eval harness](docs/EVAL_HARNESS.md).

## Contributing

Contributions are welcome: a new skill, a fix, docs, or just an idea.

- **Looking for something to pick up?** See the [roadmap issues](https://github.com/HeshamFS/materials-simulation-skills/issues?q=is%3Aissue+is%3Aopen+label%3Aroadmap) and the [good first issues](https://github.com/HeshamFS/materials-simulation-skills/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22).
- **Have an idea or a skill to propose?** Open an [issue](https://github.com/HeshamFS/materials-simulation-skills/issues/new/choose). Early ideas are useful even without code.
- **Want to build a skill?** **[CONTRIBUTING.md](CONTRIBUTING.md)** has a step-by-step guide with script and test templates. A skill ships a tested script plus an eval case with a deterministic `script_check`, and passes `mss validate` and `mss eval`.
- **Where it's headed:** **[ROADMAP.md](ROADMAP.md)**.

To work on the repository itself:

```bash
git clone https://github.com/HeshamFS/materials-simulation-skills.git
cd materials-simulation-skills && pip install -e ".[dev]"

mss eval                      # run the deterministic eval gate
python -m pytest tests/       # full test suite
```

## Documentation

| Doc | What's in it |
|---|---|
| [docs/SKILLS.md](docs/SKILLS.md) | Full skill catalog, how skills work, repo layout |
| [docs/INSTALL.md](docs/INSTALL.md) | Install for every supported agent |
| [docs/EVALUATION_METHODOLOGY.md](docs/EVALUATION_METHODOLOGY.md) | How skills are evaluated, with results |
| [docs/EVAL_HARNESS.md](docs/EVAL_HARNESS.md) | The three-layer evaluation harness |
| [docs/PROTOCOL.md](docs/PROTOCOL.md) | The Materials Simulation Skill Protocol |
| [docs/SECURITY.md](docs/SECURITY.md) | Safeguards and security tiers |
| [CONTRIBUTING.md](CONTRIBUTING.md), [ROADMAP.md](ROADMAP.md) | Contributing guide, direction |

## Citation

If you use Materials Simulation Skills in research or teaching, please cite it (see also [CITATION.cff](CITATION.cff)):

```bibtex
@software{salama2026materials_simulation_skills,
  author  = {Salama, Hesham},
  title   = {Materials Simulation Skills},
  version = {1.1.0},
  year    = {2026},
  url     = {https://github.com/HeshamFS/materials-simulation-skills},
  license = {Apache-2.0}
}
```

## License

[Apache 2.0](LICENSE)

## Acknowledgements

- [Agent Skills standard](https://agentskills.io): open specification for portable agent capabilities
- [Anthropic](https://anthropic.com): original developer of the Agent Skills format
- [agentskills/agentskills](https://github.com/agentskills/agentskills): reference implementation and validation library
