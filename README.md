# Tinker: a homeschooling helper agent, built from scratch

Tinker helps a homeschooling parent with the jobs that eat their evenings: finding activities and
materials, answering research questions from real sources, explaining local rules, sharing spare
books and kits with other families, and finding meetups. It works for one family at a time, and
anything that would reach another family waits for the parent's yes.

This repo is the code for the series **Production agents from scratch** on
[prashantupadhyay.com](https://prashantupadhyay.com). Each part of the series adds one piece and gets
a git tag (`part-01`, `part-02`, ...), so you can check out the agent exactly as each post left it.

Plain Python 3.12+, no agent framework, no dependencies except `pytest` for the tests. Every test
runs on a scripted fake model, so you need no network and no API key.

## Run it

```bash
git clone https://github.com/prixroxx/homeschool-agent
cd homeschool-agent
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m pytest
python examples/part01_demo.py
```

## Where things are

```text
tinker/
  agent/loop.py        the agent loop: ask the model, run its tool calls, feed back the results, stop
  llm/base.py          what the loop needs from a model (messages in, text and tool calls out)
  llm/fake.py          FakeModel: a scripted model for tests and demos
  tools/base.py        Tool: name, description, JSON schema, function
  tools/activities.py  find_activities over the made-up activity catalogue
community/
  activities.json      24 made-up home activities with age ranges and materials
examples/
  part01_demo.py       three runs of the loop: a plain request, a bad argument, a model that won't stop
tests/
```

Later parts add `retrieval/`, `memory/`, `guards/`, `approvals/`, `observability/`, `evals/` and
`service/`, each around the same loop.

## The series

| Part | Title | Adds |
|---|---|---|
| 1 | The 40-line agent | The loop, one tool, a fake model |
| 2 | Tools that don't lie | Schemas, input checks, errors as observations, timeouts, safe retries |
| 3 | Answers with sources | Retrieval with citations and the date each source was read |
| 4 | Memory a parent can see | A family profile and learning journal, with consent and forgetting |
| 5 | Evals before features | A golden set, an LLM judge, a merge gate in CI |
| 6 | See every step | Structured events, traces, replaying a bad run |
| 7 | Cost and latency budgets | Token accounting, caching, routing, streaming |
| 8 | Guardrails for a child's world | Privacy, age-fit checks, instructions hidden in shared listings |
| 9 | Nothing leaves without the parent | An approval queue, runs that pause and resume |
| 10 | Planning a learning week | Plan-then-act, two sub-agents |
| 11 | Shipping it | A FastAPI service, a web chat, per-family data, a deploy |
| 12 | A month of real use | What broke, how the evals drifted |

The order will bend as the series goes.

## Data

Everything in `community/` is made up. No real family, child or address appears in this repo, and
none should be added to it.

## Licence

MIT. See [LICENSE](LICENSE).
