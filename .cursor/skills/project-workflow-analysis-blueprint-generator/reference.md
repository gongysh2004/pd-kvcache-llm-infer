# Original template parameters (verbatim-style)

This file preserves the upstream [awesome-copilot](https://github.com/github/awesome-copilot/blob/main/skills/project-workflow-analysis-blueprint-generator/SKILL.md) conditional structure for manual substitution or custom prompts.

## Configuration placeholders

- `PROJECT_TYPE` — Auto-detect | .NET | Java | Spring | Node.js | Python | React | Angular | Microservices | Other
- `ENTRY_POINT` — API | GraphQL | Frontend | CLI | Message Consumer | Scheduled Job | Custom
- `PERSISTENCE_TYPE` — Auto-detect | SQL Database | NoSQL Database | File System | External API | Message Queue | Cache | None
- `ARCHITECTURE_PATTERN` — Auto-detect | Layered | Clean | CQRS | Microservices | MVC | MVVM | Serverless | Event-Driven | Other
- `WORKFLOW_COUNT` — 1–5
- `DETAIL_LEVEL` — Standard | Implementation-Ready
- `INCLUDE_SEQUENCE_DIAGRAM` — true | false
- `INCLUDE_TEST_PATTERNS` — true | false

## Conditional branches (apply when hand-authoring prompts)

When `PROJECT_TYPE == "Auto-detect"`, instruct: examine structure; detect stacks; infer architecture. Else: focus on the named stack.

When `ENTRY_POINT == "Auto-detect"`, instruct: find routes, GraphQL, UI initiators, consumers, cron. Else: focus on the named entry type.

When `PERSISTENCE_TYPE == "Auto-detect"`, instruct: DB, repos, ORM, APIs, files. Else: focus on the named persistence.

Sections **API / GraphQL / Frontend / Message Consumer** under entry points apply when `ENTRY_POINT` matches or is Auto-detect (then include all relevant types found).

**CQRS** subsection applies when pattern is CQRS or Auto-detect (and CQRS is present). **Clean** subsection when pattern is Clean or Auto-detect (and Clean is present).

**SQL / NoSQL** bullets apply when persistence matches or Auto-detect (and that store type appears).

**Testing** section 9 only if `INCLUDE_TEST_PATTERNS` is true. **Sequence diagram** section 10 only if `INCLUDE_SEQUENCE_DIAGRAM` is true.

Technology blocks (.NET, Spring, React) apply when `PROJECT_TYPE` matches or Auto-detect (and that technology is present).
