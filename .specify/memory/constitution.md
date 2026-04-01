<!--
Sync Impact Report
- Version change: [template placeholders] → 1.0.0
- Principles: Initial adoption — Code Quality; Testing Standards; UX Consistency; Performance Requirements
- Added sections: Technical Decision Framework; Quality Gates & Evidence (non-template structure consolidated from SECTION_2/3 placeholders)
- Removed sections: None (placeholders replaced)
- Templates: plan-template.md ✅ | spec-template.md ✅ | tasks-template.md ✅ | commands/*.md — N/A (no templates/commands dir)
- Follow-up TODOs: None
-->

# testvllm Constitution

## Core Principles

### I. Code Quality

Code MUST be readable, maintainable, and reviewable. All changes MUST stay scoped to the requested behavior; unrelated refactors and drive-by edits are prohibited unless explicitly approved.

- **Structure**: Prefer small, composable units with clear names; complexity MUST be justified in design or review notes when it is not obvious.
- **Consistency**: Match existing project conventions for naming, imports, formatting, and error handling; when none exist, follow widely accepted language and framework defaults.
- **Static checks**: Linting and formatting gates defined for the repo MUST pass before merge; new code MUST not introduce new violations without fixing them or documenting an approved exception.
- **Reviewability**: Diffs SHOULD remain reviewable in size; large changes MUST be split or accompanied by a walkthrough when splitting is impractical.

**Rationale**: Sustainable velocity depends on code that the next contributor can change safely.

### II. Testing Standards

Testing MUST prove behavior that matters to users and maintainers. “No tests” is acceptable only when a feature is explicitly non-functional (e.g., pure documentation) and the spec states that exemption.

- **Levels**: Use the test pyramid: fast unit tests for logic, integration tests for boundaries (I/O, DB, HTTP, queues), and end-to-end or contract tests where multiple components must agree on behavior.
- **Traceability**: New or changed behavior MUST be covered by at least one test OR by an explicitly documented manual test procedure in the spec or plan when automation is infeasible.
- **Regression**: Fixes for defects MUST include a test that fails before the fix unless truly impossible (in which case record the reason in the change description).
- **CI**: Automated tests MUST run on every change set before merge when CI exists; merging with failing pipelines is not permitted except via documented emergency process with follow-up.

**Rationale**: Tests encode intent and prevent repeated failures; they are part of the product, not an afterthought.

### III. User Experience Consistency

User-facing surfaces (CLI, HTTP APIs, web UI, errors, docs) MUST feel coherent: predictable patterns, clear language, and accessible defaults.

- **Patterns**: Reuse established interaction patterns, components, and navigation within the product; new patterns MUST be documented and applied consistently once introduced.
- **Language**: Terminology, button labels, error messages, and API field names MUST align with existing vocabulary unless a deliberate rename is scoped and migrated.
- **Accessibility**: For graphical UIs, meet baseline accessibility expectations for the platform (e.g., keyboard use, focus, contrast, labels) as defined in project or feature specs.
- **Feedback**: Long-running or asynchronous operations MUST provide progress, completion, or failure feedback appropriate to the channel.

**Rationale**: Consistency reduces user error, support burden, and cognitive load.

### IV. Performance Requirements

Performance is a feature: work MUST meet stated budgets and MUST be measured when risk is non-trivial.

- **Budgets**: Features MUST define measurable targets in the spec or plan (e.g., latency percentiles, throughput, memory, frame time, cold start) before implementation; “fast” without numbers is insufficient for acceptance.
- **Measurement**: Changes that touch hot paths or shared infrastructure MUST include evidence (benchmarks, profiles, before/after metrics, or load tests) when budgets exist or when regression risk is high.
- **Degradation**: The system MUST fail gracefully under load (no unbounded resource growth when limits are known); resource limits SHOULD be explicit in configuration where applicable.
- **Trade-offs**: When performance conflicts with simplicity or time-to-ship, the trade-off MUST be recorded in the plan (Constitution Check or Complexity Tracking) with alternatives considered.

**Rationale**: Performance problems are cheapest to fix when requirements and measurements exist up front.

## Technical Decision Framework

These rules govern how principles guide implementation choices and trade-offs.

- **Precedence**: Safety, correctness, and security requirements override UX polish and micro-optimizations unless the spec explicitly prioritizes otherwise. Among equals, prefer simpler designs that satisfy the spec and non-functional requirements.
- **Constitution vs. convenience**: The constitution MUST NOT be silently ignored. If compliance is impractical for a feature, the plan MUST document the conflict and use Complexity Tracking (or equivalent) with owner approval before implementation proceeds.
- **Architectural decisions**: Significant choices (new dependencies, data stores, protocols, cross-cutting patterns) SHOULD be captured in short ADR-style notes or plan sections: context, decision, consequences.
- **Scope discipline**: Prefer extending existing modules and patterns over introducing parallel abstractions; new abstraction layers MUST justify their cost in maintainability and testability.

## Quality Gates & Evidence

Work is “done” when it satisfies the spec and the following gates:

- **Spec/plan alignment**: Implementation matches accepted user scenarios, requirements, and success criteria; deviations are documented and approved.
- **Tests**: Automated tests exist per Testing Standards, or an approved manual protocol is recorded; defect fixes include regression coverage where feasible.
- **Quality checks**: Lint/format/type checks pass; no new unjustified debt in static analysis.
- **UX/performance**: For features with UI or performance claims, verification evidence exists (screenshots, recordings, metrics, or checklists) as specified in the plan or spec.
- **Review**: At least one review MUST confirm constitution compliance for non-trivial changes; constitution conflicts MUST be escalated, not reinterpreted away.

## Governance

- **Authority**: This constitution supersedes informal habits and ad-hoc conventions when they conflict. Other guides (README, style guides) MUST align or explicitly defer to this document.
- **Amendments**: Changes require a version bump, an entry in the Sync Impact Report comment at the top of this file, and propagation to dependent templates when principles affect gates or workflows.
- **Versioning**: Semantic versioning applies: MAJOR — incompatible governance or principle removals/redefinitions; MINOR — new principles or materially expanded rules; PATCH — clarifications and non-semantic edits.
- **Compliance**: `/speckit.plan` and `/speckit.analyze` MUST treat constitution rules as non-negotiable within their scope; resolution of conflicts updates the spec, plan, or tasks—not silent waivers.
- **Ratification**: This document is binding from the ratification date for all new work; existing code MAY be grandfathered but MUST converge when touched.

**Version**: 1.0.0 | **Ratified**: 2026-04-01 | **Last Amended**: 2026-04-01
