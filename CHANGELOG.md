# Changelog

All notable changes to this plugin are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2027-01-02

### Added
- `/cicd:setup`, `/cicd:audit` and `/cicd:harden`.
- `cicd-check`: decides CICD-010 (the shared guardrails run on every pull request and nothing skips them) and CICD-020 (short-lived credentials and documented environments).
- `pipeline-reviewer`: an agent that only reads, and looks for ways to bring untested code to an environment.
- Guides for hardening GitHub Actions and for deploying from them.
- Six eval cases.

[Unreleased]: https://github.com/Secure-SDLC-Agents/sdlc-cicd/compare/cicd--v0.1.0...HEAD
[0.1.0]: https://github.com/Secure-SDLC-Agents/sdlc-cicd/releases/tag/cicd--v0.1.0
