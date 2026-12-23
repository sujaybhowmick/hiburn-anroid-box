# Feature Specification: uv Project Setup, Make Targets & PyPI Packaging

**Feature Branch**: `001-uv-project-setup`

**Created**: 2026-12-23

**Status**: Draft

**Input**: User description: "I want to convert the project to include uv based projects so that I can install project dependencies."

**Amendment (2026-12-23)**: "Include commands to run the tests using make file and pypi packaging as well."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - One-command install and run (Priority: P1)

A firmware developer clones the HiBurn repository onto a fresh GNU/Linux machine. Instead of
installing system packages and running privileged global package installs, they run a single
project command that creates an isolated environment containing every runtime dependency, then
launch HiBurn and see its help output.

**Why this priority**: This is the core ask: dependencies are installable reproducibly from the
project itself. Without it nothing else in this feature has value.

**Independent Test**: On a machine with only the package manager installed (no project
dependencies, no admin rights), clone the repo, run the documented install command, then run the
documented launch command with `--help`; the full help text is printed without errors.

**Acceptance Scenarios**:

1. **Given** a fresh clone and no prior environment, **When** the user runs the documented install
   command, **Then** an isolated project environment is created containing all runtime
   dependencies, without requiring administrator privileges or touching system-wide packages.
2. **Given** the environment is installed, **When** the user runs the documented launch command
   with `--help`, **Then** HiBurn prints its usage including all actions (printenv, ping, download,
   upload, boot, download_sf) and exits with status 0.
3. **Given** the environment is installed, **When** the user selects the serial-over-telnet
   connection mode, **Then** the tool starts without missing-module errors.
4. **Given** two developers install on different days, **When** each inspects the installed
   dependency versions, **Then** the versions are identical (pinned by a committed lock record).

---

### User Story 2 - Run the test suite through the project tooling (Priority: P2)

A contributor wants to run the hardware-independent tests before opening a pull request. They run
one documented command that installs development-only tools (e.g., the test runner) into the
project environment and executes the suite.

**Why this priority**: Constitution Principle IV requires hardware-independent tests to pass before
merge; contributors need a reproducible way to run them. It builds on Story 1.

**Independent Test**: From a fresh clone, run the documented test command; the existing test suite
runs and reports results without any manual environment setup.

**Acceptance Scenarios**:

1. **Given** a fresh clone, **When** the contributor runs the documented test command, **Then**
   development dependencies are installed into the project environment and all existing tests run
   and pass.
2. **Given** a user who only wants to run HiBurn, **When** they perform the standard install,
   **Then** development-only tools are not required for the tool to work.

---

### User Story 3 - Installable as a named command (Priority: P3)

A user who deploys firmware frequently wants to invoke HiBurn as a named command (`hiburn ...`)
from any directory, rather than calling a script by path from inside the repository.

**Why this priority**: Convenience improvement; the existing script-path workflow remains usable.

**Independent Test**: Install the project as a tool, change to an unrelated directory, run
`hiburn --help`; help text is printed.

**Acceptance Scenarios**:

1. **Given** the project is installed, **When** the user runs `hiburn --help` from the project
   environment, **Then** the same help as the legacy script is printed.
2. **Given** an existing user's workflow calls `./hiburn_app.py ...` from the repo root, **When**
   they use the new environment, **Then** that invocation continues to work unchanged.

---

### User Story 4 - Common developer tasks via `make` (Priority: P2)

A contributor who doesn't remember the package-manager commands runs short, memorable `make`
targets for every routine task: installing the environment, running tests, building
distributable packages, and publishing. `make help` lists the available targets.

**Why this priority**: The Makefile is the project's existing entry point for tests. Giving it the
full workflow lowers the barrier for contributors and keeps CI and local commands identical.

**Independent Test**: From a fresh clone, run `make help`, `make install`, `make test` and
`make build` in sequence. Each succeeds and prints what it did.

**Acceptance Scenarios**:

1. **Given** a fresh clone, **When** the contributor runs `make help`, **Then** every available
   target is listed with a one-line description.
2. **Given** a fresh clone, **When** the contributor runs `make test`, **Then** the environment is
   prepared if needed and the full test suite runs, and the exit status reflects the test result.
3. **Given** the existing `make run-tests` target, **When** a user runs it, **Then** it still
   works (as an alias of `make test`).
4. **Given** a clean checkout, **When** the contributor runs `make build`, **Then** a source
   distribution and a wheel are produced in a single output directory.

---

### User Story 5 - Install HiBurn from PyPI (Priority: P3)

A firmware developer who doesn't want to clone the repository installs HiBurn straight from the
public Python Package Index and runs it as the `hiburn` command.

**Why this priority**: This is the widest-reach distribution channel, but it depends on Stories 1,
3 and 4 being complete. Until then, users can still install from source.

**Independent Test**: In a clean environment with no repository checkout, install the published
package by name and run `hiburn --help`. The help text lists all actions.

**Acceptance Scenarios**:

1. **Given** a release has been published, **When** a user installs it by name from the package
   index (or runs it in a throwaway environment), **Then** the `hiburn` command is available and
   `hiburn --help` succeeds.
2. **Given** a maintainer is preparing a release, **When** they publish to the test package index
   first, **Then** the package can be installed and run from there before the real release.
3. **Given** the built packages, **When** their metadata is validated, **Then** the project
   description renders correctly and the name, version, license, supported Python versions,
   homepage and dependencies are all present.
4. **Given** the publishing process, **When** a release is published, **Then** it happens
   automatically from CI when a version tag is pushed, authenticated by token-less trusted
   publishing (no long-lived PyPI token exists anywhere), and only after the full test suite and
   `check-dist` pass in that same CI run.
5. **Given** a maintainer wants a dry run, **When** they run `make publish-test` locally with a
   TestPyPI token in their environment, **Then** the package is uploaded to TestPyPI and can be
   installed from there.

---

### Edge Cases

- The user's machine lacks the required Python version: the package manager MUST either provision
  a suitable interpreter automatically or report a clear error naming the required version.
- The user has a pre-existing, untracked local environment directory in the repo: installation
  MUST reuse or replace it without manual cleanup, and environment directories MUST be ignored by
  version control.
- Dependency declarations are changed but the lock record is not updated: the documented install
  check (and CI) MUST detect the mismatch rather than silently install different versions.
- A user without network access at install time: installation fails with a clear message (offline
  install is out of scope).
- Binding the default TFTP port requires root; running the tool via `sudo` MUST still be possible
  with the project environment, and the README MUST describe how.
- A version tag is pushed that does not match the package version (e.g., tag `v0.2.0` but the
  version is still `0.1.0`): the release job MUST fail before uploading.
- A maintainer tries to publish a version that already exists on the package index: publishing
  MUST fail clearly without partial uploads. Versions are immutable, so the version must be
  bumped.
- Publishing credentials are missing or invalid: the publish step MUST fail before uploading,
  with a message explaining how to supply them. Credentials MUST NOT be stored in the repository.
- Stale build outputs from an earlier version exist: `make build` MUST start from a clean output
  directory, so old packages are never uploaded by mistake.
- A built package that is missing files (e.g., the launcher module): MUST be caught before
  publishing by installing the built wheel into a clean environment and running `hiburn --help`.
- `make` targets run on a machine without the package manager: they MUST fail with a message
  that names the missing prerequisite and links its install instructions.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The project MUST declare all runtime dependencies (serial-port access, TFTP serving,
  and the telnet-module backport needed for serial-over-telnet, per FR-005) in its packaging
  metadata.
- **FR-002**: The project MUST declare development-only dependencies (test runner) separately from
  runtime dependencies.
- **FR-003**: The project MUST include a committed lock record so that every install resolves to
  identical dependency versions.
- **FR-004**: Users MUST be able to create a complete runtime environment with a single documented
  command, without administrator privileges.
- **FR-005**: The project MUST declare a supported Python version range, and all HiBurn code paths
  (including serial-over-telnet) MUST import and start on every version in that range.
  Supported range: Python ≥3.14. Because the standard-library telnet module was removed in
  Python 3.13, telnet support MUST be restored by declaring a third-party backport of that module
  as a runtime dependency; the serial-over-telnet transport code itself MUST NOT be rewritten.
- **FR-006**: The project MUST expose a `hiburn` command entry point equivalent to
  `hiburn_app.py`, while `./hiburn_app.py` continues to work from the repository root.
- **FR-007**: Users MUST be able to run the existing test suite with a single documented command.
- **FR-008**: The README installation section MUST be updated to document the new install, run,
  and test commands, including how to run with root privileges for TFTP; the old
  system-package/global-install instructions MUST be replaced (an optional plain-pip fallback MAY
  remain).
- **FR-009**: The Makefile MUST provide these targets, all running through the project
  environment rather than system-wide tools:
  - `help`: the default target; lists the targets.
  - `install`: creates or updates the environment.
  - `test`: runs the full test suite. `run-tests` is kept as an alias.
  - `build`: cleans the output, then builds a source distribution and a wheel.
  - `check-dist`: validates package metadata, installs the built wheel into a clean environment
    and runs `hiburn --help`.
  - `publish-test`: publishes to the test package index.
  - `publish`: publishes to the real package index.
  - `clean`: removes build outputs and caches.

  Each target's exit status MUST reflect success or failure.
- **FR-013**: The project MUST be publishable to the public Python Package Index (PyPI) under the
  distribution name `hiburn`, so that users can install it by
  name and get the `hiburn` command.
- **FR-014**: Package metadata MUST include the description (rendered from the README), license,
  supported Python versions, project homepage/source URL, classifiers, and the
  runtime dependencies. Metadata validation MUST pass before any upload.
- **FR-015**: `publish` and `publish-test` MUST refuse to run unless the build and `check-dist`
  steps succeed first, and the full test suite passes.
- **FR-018**: Real PyPI releases MUST be published only by a CI job that runs when a version tag
  (e.g. `v0.1.0`) is pushed. It uses trusted publishing (no stored PyPI token), runs the test
  suite and `check-dist` first, and fails if the tag does not match the package version. The
  `make publish` target MUST NOT upload to the real index from a local machine. Instead it
  explains how to cut a release by tagging. `make publish-test` uploads to TestPyPI manually,
  using a token supplied through the environment.
- **FR-013a**: Before the first real PyPI upload, the maintainer MUST agree the use of the `hiburn`
  name with the upstream OpenHisiIpCam/hiburn maintainers, or contribute the packaging upstream.
  That agreement (an issue or PR link) MUST be recorded in the README or release notes. Until then,
  only TestPyPI uploads are permitted. Package metadata MUST credit the upstream project and keep
  its MIT license and copyright notice.
- **FR-016**: Publishing credentials MUST NOT be committed to the repository or written into
  project files. They are supplied at publish time through the environment or a token-less
  trusted-publishing mechanism.
- **FR-017**: The package version MUST be defined in exactly one place. The README or a release
  note MUST document how to bump it before a release.
- **FR-010**: Local environment directories and build artifacts MUST be excluded from version
  control.
- **FR-011**: Continuous integration MUST install the locked environment and run the test suite on
  pull requests, failing if the lock record is out of date.
- **FR-012**: No change in this feature MAY alter device-facing behaviour (actions, defaults,
  commands sent to U-Boot) — this is a packaging-only change (Constitution Principle I).

### Key Entities

- **Project metadata**: Name, version, supported Python range, runtime dependencies,
  development dependency group, command entry point.
- **Lock record**: The exact resolved version of every direct and transitive dependency; committed
  to the repository.
- **Project environment**: Local, isolated, disposable environment built from metadata + lock
  record; never committed.
- **Distribution packages**: A source distribution and a wheel for one version, produced by
  `make build` into a single output directory. They are never committed and are immutable once
  published.
- **Release**: A published version on the package index (and optionally the test index),
  identified by its version number.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A new user goes from fresh clone to seeing HiBurn's help output in under 2 minutes
  using no more than 2 documented commands, with no administrator privileges.
- **SC-002**: 100% of HiBurn actions and both connection modes start without missing-dependency
  errors in the installed environment.
- **SC-003**: Two installs performed on different machines/days produce identical dependency
  version lists.
- **SC-004**: The full existing test suite runs and passes via one documented command, locally and
  in CI, on every pull request.
- **SC-005**: Zero system-wide package installs are required by the documented setup instructions.
- **SC-006**: Every routine developer task (install, test, build, validate, publish, clean) can
  be started with a single `make` target, and `make help` lists all of them.
- **SC-007**: A user with no repository checkout can install HiBurn by name from the package index
  and see its help output in under 1 minute.
- **SC-008**: 100% of published releases pass metadata validation and the clean-environment
  install-and-run check before upload. No release ships broken or with a missing launcher.
- **SC-009**: Zero publishing credentials appear in the repository or its history.

## Assumptions

- "uv based project" means using uv (already installed on the user's machine, v0.11.x) as the
  package/environment manager, with standard Python packaging metadata so plain `pip` remains a
  viable fallback.
- The existing `pyproject.toml` stub and untracked `.venv` are the starting point and will be
  replaced/regenerated; neither contains anything that must be preserved.
- Runtime dependencies are limited to what the code already imports (serial-port library, TFTP
  library, telnet-module backport); no new features are added.
- The telnet backport is a drop-in replacement exposing the same module name and interface as the
  removed standard-library module, so no HiBurn source changes are needed for it.

## Clarifications

### Session 2026-12-23

- Q: How are releases published to PyPI? → A: Both. CI publishes real releases on version
  tags via trusted publishing (no long-lived token). `make publish-test` uploads to TestPyPI
  manually with a token from the environment.
- Q: What PyPI distribution name? → A: `hiburn`, claimed only after agreeing with upstream
  OpenHisiIpCam/hiburn (or contributing upstream). TestPyPI is allowed before that (FR-013a).

- Q: Supported Python version range, given the standard-library telnet module was removed in
  3.13? → A: Keep Python ≥3.14 and add a third-party backport of the telnet module as a runtime
  dependency (no transport rewrite).
- The current flat package layout (`hiburn/` package + `hiburn_app.py` launcher) is kept;
  restructuring to a `src/` layout is out of scope.
- Publishing to PyPI is **in scope** (amendment 2026-12-23). The maintainer creates the PyPI and
  TestPyPI accounts, registers the trusted publisher on PyPI (repository, workflow file and
  environment name), and creates a TestPyPI API token. These are manual prerequisites outside the
  repository.
- The CI release job runs on the GitHub repository that holds the trusted-publisher registration.
  That is either upstream (if the packaging is contributed there) or the fork (if upstream agrees
  the fork publishes). The release workflow MUST NOT hard-code a repository owner.
- Coordination with upstream is a manual, out-of-band step. The feature is complete for this repo
  when everything up to and including TestPyPI publishing works; the first real PyPI release waits
  for that agreement.
- Only pure-Python, platform-independent packages are built; no compiled extensions.
- Versioning follows semantic versioning starting from the existing `0.1.0`; automated version
  bumping is out of scope.
- The `make` targets assume GNU Make on GNU/Linux, consistent with the supported host platform.
- Target host remains GNU/Linux; other operating systems are best-effort.
