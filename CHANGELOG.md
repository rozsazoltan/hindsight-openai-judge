# Changelog

All notable changes to this project will be documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [Unreleased]

### Added

- Linux and macOS shell launchers for installation and benchmarking.
- One-command installation of the pinned upstream eval suite into a managed checkout.
- Repository-local judge configuration and benchmark results.
- Benchmark launcher with automatic judge preflight, suite selection and report comparison.
- Optional installation into an existing Hindsight checkout.
- OpenAI-compatible judge backend for Hindsight System Evals.
- Patch installer with a compatibility check and dependency synchronization.
- Independent judge preflight and offline regression tests.
- Configuration example and benchmark comparison instructions.

### Fixed

- Avoided reusing closed asynchronous judge clients across pytest event loops.
- Rejected malformed judge verdicts instead of coercing string values into booleans.
- Reported unsupported judge providers explicitly instead of falling through to VertexAI.
