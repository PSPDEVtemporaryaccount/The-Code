# THE CODE

An open-source AI coding agent designed to learn from multiple AI teacher models and run locally.

## Training Control Room

A first dashboard prototype is available at [dashboard/index.html](dashboard/index.html).

It shows the planned multi-teacher workflow (Qwen, DeepSeek, StarCoder, NVIDIA Nemotron and other permitted teachers), six agent cards, the training pipeline, and an activity feed.

**Important:** the current dashboard is a visual prototype. Its animated activity and counters are simulated; it does not call teacher APIs, execute code, or train model weights yet.

### Run the dashboard

Open `dashboard/index.html` in a browser. It has no build step or external JavaScript dependencies.

### Backend event stream contract

The dashboard is prepared to consume Server-Sent Events from `GET /api/events`. Send JSON messages in the SSE `data:` field:

- `{"type":"agent_status","agent":"Qwen","status":"working","task":"Reviewing a Python solution","progress":42}`
- `{"type":"pipeline","stage":2,"status":"running"}`
- `{"type":"log","agent":"Trainer","message":"Validation batch completed"}`

Optional numeric fields: `samples`, `valid`, and `training_steps`.

## Planned architecture

- `core/`: base model, tokenizer and inference
- `agents/`: coder, reviewer, tester, designer, debugger and chatbot
- `training/`: teacher adapters, dataset builder, trainer and evaluator
- `mixer/`: teacher comparison and selection
- `dashboard/`: training observability UI

## Development principles

- Never label simulated events as real training.
- Validate teacher outputs with tests and provenance checks before including them in a dataset.
- Respect each model/API license and terms.
- Keep training checkpoints and evaluation results versioned.
