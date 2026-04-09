---
name: project-workflow-analysis-blueprint-generator
description: Analyzes codebases and documents end-to-end workflows as implementation blueprints covering entry points, services, data access, responses, errors, async behavior, naming, and templates; supports auto-detected or narrowed stacks (.NET, Spring, React, etc.). Use when documenting architecture, onboarding developers, generating feature implementation templates, workflow analysis, E2E flow documentation, or blueprint-style specs.
---

# Project Workflow Documentation Generator

Upstream reference: [awesome-copilot skill](https://github.com/github/awesome-copilot/blob/main/skills/project-workflow-analysis-blueprint-generator/SKILL.md).

## Configuration variables

Defaults: use **Auto-detect** for every dimension unless the user specifies otherwise.

| Variable | Options |
|----------|---------|
| `PROJECT_TYPE` | Auto-detect, .NET, Java, Spring, Node.js, Python, React, Angular, Microservices, Other |
| `ENTRY_POINT` | Auto-detect, API, GraphQL, Frontend, CLI, Message Consumer, Scheduled Job, Custom |
| `PERSISTENCE_TYPE` | Auto-detect, SQL Database, NoSQL Database, File System, External API, Message Queue, Cache, None |
| `ARCHITECTURE_PATTERN` | Auto-detect, Layered, Clean, CQRS, Microservices, MVC, MVVM, Serverless, Event-Driven, Other |
| `WORKFLOW_COUNT` | 1–5 |
| `DETAIL_LEVEL` | Standard, Implementation-Ready |
| `INCLUDE_SEQUENCE_DIAGRAM` | true, false |
| `INCLUDE_TEST_PATTERNS` | true, false |

## Instructions for the agent

Follow the **generated prompt** below. Where the original used template conditionals, apply this mapping:

- If `PROJECT_TYPE` is Auto-detect: examine structure for languages, frameworks, and architectural patterns. If set to a specific value: emphasize that stack’s conventions.
- If `ENTRY_POINT` is Auto-detect: consider API routes, GraphQL, frontend callers, message handlers, and scheduled jobs. If set: focus on that entry type.
- If `PERSISTENCE_TYPE` is Auto-detect: infer DB, repos, ORM, external APIs, files, caches, queues. If set: focus on that persistence style.
- If `ARCHITECTURE_PATTERN` is Auto-detect: infer from folders and boundaries. If CQRS/Clean: include command/query or use-case sections as listed below.
- Include section **9 Testing** only when `INCLUDE_TEST_PATTERNS` is true.
- Include section **10 Sequence diagram** only when `INCLUDE_SEQUENCE_DIAGRAM` is true.

## Generated prompt (execute against the codebase)

Analyze the codebase and document **N** representative end-to-end workflows (N = `WORKFLOW_COUNT`) that can serve as implementation templates for similar features. Use the following approach.

### Initial detection phase

**Technologies (`PROJECT_TYPE`):**

- Auto-detect: examine codebase structure; check for .NET, Spring, Node/Express, Python/FastAPI, etc.; identify primary languages/frameworks and architecture from layout and key modules.
- Otherwise: focus on the chosen `PROJECT_TYPE` patterns and conventions.

**Entry points (`ENTRY_POINT`):**

- Auto-detect: API controllers/routes, GraphQL resolvers, UI components initiating requests, message handlers, scheduled jobs.
- Otherwise: focus on the chosen entry type.

**Persistence (`PERSISTENCE_TYPE`):**

- Auto-detect: DB configuration, repositories, ORM mappings, external API clients, file interactions, caches, queues.
- Otherwise: focus on the chosen persistence style.

### Workflow documentation (repeat per workflow)

For each of the top **N** representative workflows:

#### 1. Workflow overview

- Name and short description; business purpose; trigger; list of files/classes in the full path.

#### 2. Entry point implementation

Cover only what applies given `ENTRY_POINT` (when Auto-detect, cover all that exist in this workflow):

- **API:** controller/route class and method; signatures; request DTO/model; validation; authz/authn.
- **GraphQL:** resolver; schema for query/mutation; inputs; resolver implementation.
- **Frontend:** component initiating the call; handler; API client; related state.
- **Message consumer:** handler; subscription config; message model; deserialize/validate.

#### 3. Service layer

- Services involved, dependencies, signatures, key logic, interfaces, DI registration.
- If CQRS (or Auto-detect and CQRS present): command/query handlers.
- If Clean (or Auto-detect and Clean present): use cases/interactors.

#### 4. Data mapping

- DTO ↔ domain mapping; mapper config or manual mapping; validation; domain events.

#### 5. Data access

- Repositories; signatures; queries; entity/model fields; transactions.
- SQL (or Auto-detect and SQL): ORM/SQL specifics.
- NoSQL (or Auto-detect and NoSQL): document shapes; query/update ops.

#### 6. Response construction

- Response DTOs; mapping to responses; status codes; error response shape.

#### 7. Error handling

- Exception types; try/catch per layer; global handlers; logging; retries/circuit breakers; compensating actions.

#### 8. Asynchronous processing

- Jobs, events, queues, callbacks/webhooks; how async work is tracked.

#### 9. Testing approach (optional)

Include only if `INCLUDE_TEST_PATTERNS` is true: unit tests per layer; mocks/fixtures; integration tests; test data; API tests.

#### 10. Sequence diagram (optional)

Include only if `INCLUDE_SEQUENCE_DIAGRAM` is true: components, calls with types, returns, branches and error paths.

#### 11. Naming conventions

Document project patterns: controllers, services, repos, DTOs, CRUD-style methods, variables, file layout.

#### 12. Implementation templates

Reusable sketches for: new endpoint, new service method, new repo method, new domain types, error handling consistent with the codebase.

### Technology-specific patterns (if detected or selected)

**.NET:** controllers, DI, `Program`/`Startup` registration, EF/Dapper, AutoMapper, middleware, options, `ILogger`, auth filters/policies.

**Spring/Java:** controllers, transactional services, repos, JPA entities, DTOs, beans, exception handlers, validators.

**React:** components, hooks, API layer, state (Context/Redux), forms, routing.

### Implementation guidelines

1. **Step-by-step:** where to start for a similar feature; order (e.g. model → persistence → service → API); cross-cutting integration.
2. **Pitfalls:** fragile areas, performance, common bugs.
3. **Extension:** extension points, adding behavior with minimal churn, configuration-driven options.

**Conclusion:** Summarize the most important patterns to follow for consistency.

## Additional resources

For the original variable-heavy template wording, see [reference.md](reference.md).
