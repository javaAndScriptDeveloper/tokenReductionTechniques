# Token reduction techniques for Claude Code: a reproducible benchmark

Can popular "save tokens" add-ons for Claude Code actually cut the cost of real work?
This repo runs the same production-style tasks on real open-source codebases with and without
each technique, and records tokens, cost, turns, time and whether the task was solved.

It backs the article [*"Caveman, graphify, Serena: do token savers cut Claude Code cost?"*](https://codewithkyryl.dev/2026/12/15/claude-code-token-reduction-benchmark/)
(DOU.ua, codewithkyryl.dev).

## What is compared

| arm | what it is | how it tries to save tokens |
|-----|-----------|-----------------------------|
| `baseline` | plain Claude Code | nothing |
| `caveman-skill` | [caveman](https://github.com/JuliusBrussee/caveman) rules loaded as user `CLAUDE.md` | terse **output** |
| `caveman-proxy` | `caveman claude` from [`@caveman-ai/cli`](https://www.npmjs.com/package/@caveman-ai/cli) 5.1.0 | local proxy compresses **input** (logs, tool output) before each model call |
| `graphify` | [graphify](https://github.com/safishamsi/graphify) code graph + project skill + PreToolUse hook | navigate by graph instead of reading files |
| `serena` | [Serena](https://github.com/oraios/serena) MCP server on language servers (jdtls, tsserver, pyright) | symbol-level reads/edits instead of whole files |

Every arm runs with its **own empty `CLAUDE_CONFIG_DIR`** (only the OAuth credentials are shared,
via symlink), so no personal plugins, hooks, memory or MCP servers leak into any arm.

## Codebases (pinned in [`repos.lock`](repos.lock))

| id | project | size |
|----|---------|------|
| `java-spring` | [spring-petclinic-microservices](https://github.com/spring-petclinic/spring-petclinic-microservices) | ~70 Java files, 8 Spring Boot/Cloud services |
| `node-nest` | [brocoders/nestjs-boilerplate](https://github.com/brocoders/nestjs-boilerplate) | ~160 TS files, NestJS + TypeORM/Mongoose |
| `python-django` | [saleor/saleor](https://github.com/saleor/saleor) | ~4,400 Python files, Django + GraphQL |

## Tasks (`tasks/<repo>/<task>/`)

Two per codebase: one **feature** ticket and one read-only **investigation**.

| repo | feature (graded by hidden acceptance tests) | investigation (graded by symbol checklist) |
|------|---------------------------------------------|--------------------------------------------|
| java-spring | paginated `GET /owners/search` with last-name filter | trace gateway → customers → visits for owner details, circuit breaker |
| node-nest | list/revoke own sessions (`/auth/sessions`) in both DB variants | trace refresh-token rotation |
| python-django | `customerNote` filter on `orders(where:)` | trace `checkoutComplete`, payment vs order creation |

The agent only sees `prompt.md`. `grade.sh` runs after the session:
feature tasks copy in a hidden acceptance test and run the project's test command (score 0 or 1);
investigation tasks score the fraction of required symbols named in the answer (0..1).

## Reproduce

Requirements: Claude Code (logged in), JDK 21, Node 22+, `uv`, Docker.

```bash
./setup.sh                                   # clone repos at pinned commits
# deps
(cd workspace/java-spring/base && ./mvnw -q -pl spring-petclinic-customers-service -am test)
(cd workspace/node-nest/base && npm ci)
(cd workspace/python-django/base && UV_PROJECT_ENVIRONMENT=../venv uvx --from 'uv>=0.13.5' uv sync --python 3.12 --frozen)
docker run -d --name trt-saleor-pg -e POSTGRES_USER=saleor -e POSTGRES_PASSWORD=saleor -p 55432:5432 postgres:17-alpine
# tools
npm i -g @caveman-ai/cli@5.1.0 && caveman setup --install   # binaries only, no config changes
uv tool install graphifyy
uv tool install git+https://github.com/oraios/serena

uv run --no-project python -m bench.run --repeat 0 --prepare-only --parallel 6   # build arm copies, graphs, indexes
uv run --no-project python -m bench.run --repeat 1                                # one pass over 6 tasks x 5 arms
uv run --no-project python -m bench.analyze                                       # results/summary.md
```

The runner is resumable (existing results are skipped) and shuffles the run order per repeat with a
fixed seed. Model: `BENCH_MODEL` (default `sonnet`). Each run: `claude -p ... --output-format stream-json`,
`--permission-mode bypassPermissions` inside a throwaway working copy reset to the `arm-setup` commit.

## Results

`results/raw/r<repeat>/<repo>__<task>__<arm>.{json,stream.jsonl,diff,answer.md,grade.log}` hold every
run's full transcript, the diff, the answer and the grader log. `results/summary.md` holds the medians.

Cost is `total_cost_usd` from Claude Code's JSON output: the API-list-price equivalent, even when
running on a subscription. Graph building and index warm-up happen in `--prepare-only` and are not
counted in run cost.

## Caveats

- n is small (3 repeats planned). Look at min/max, not only medians.
- Investigation scoring checks that symbols are named, not that the explanation is right; read the answers.
- Tools change fast. Versions are recorded in every result JSON.

## Harness tests

```bash
uvx pytest -q
```
