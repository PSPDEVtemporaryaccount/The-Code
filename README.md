# THE CODE

An open-source coding AI project. The first student candidate is **Code-1**, initialized from `Qwen/Qwen2.5-Coder-1.5B-Instruct` (1.54B parameters, Apache-2.0 according to its model card).

## Training Control Room

The dashboard is served by the backend at `http://127.0.0.1:8000/`. It now reads live server events and can submit a programming task to configured teacher endpoints. It does not invent activity when the backend is offline.

## Current implementation

- **Backend:** FastAPI server, health/status endpoints and Server-Sent Events.
- **Teacher adapters:** Qwen, DeepSeek, StarCoder, NVIDIA Nemotron and Gemini through configurable OpenAI-compatible chat-completion endpoints.
- **Collection:** `POST /api/collect` sends the same programming task to configured teachers in parallel and stores their answers in `data/inbox.jsonl`.
- **Human review:** the dashboard can approve an individual answer. Approved examples are stored in `data/approved.jsonl`.
- **Student training:** a GPU-only LoRA fine-tuning script uses the approved examples and saves an adapter under `models/Code-1-lora`.

A teacher marked **configured** only has endpoint settings present. It is not marked as successfully tested until it actually answers a request. No API credentials are included in this repository.

## Run the backend

Python 3.10+ is recommended.

```bash
python -m venv .venv
```

Activate the environment, then install the backend dependencies:

```bash
pip install -r backend/requirements.txt
cd backend
uvicorn app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`. Keep the server bound to localhost. **Do not expose this first prototype to the public internet**: authentication, rate limiting and deployment security still need to be added.

## Configure teacher models

Set the following environment variables on the machine running the backend. The base URL must be an OpenAI-compatible API base, usually ending in `/v1`; the adapter appends `/chat/completions`.

Example for one locally hosted Qwen teacher:

```bash
export TEACHER_QWEN_BASE_URL="http://127.0.0.1:8001/v1"
export TEACHER_QWEN_MODEL="Qwen/Qwen2.5-Coder-7B-Instruct"
export TEACHER_QWEN_API_KEY=""
```

The same pattern applies to:

- `TEACHER_DEEPSEEK_BASE_URL`, `TEACHER_DEEPSEEK_MODEL`, `TEACHER_DEEPSEEK_API_KEY`
- `TEACHER_STARCODER_BASE_URL`, `TEACHER_STARCODER_MODEL`, `TEACHER_STARCODER_API_KEY`
- `TEACHER_NEMOTRON_BASE_URL`, `TEACHER_NEMOTRON_MODEL`, `TEACHER_NEMOTRON_API_KEY`
- `TEACHER_GEMINI_BASE_URL`, `TEACHER_GEMINI_MODEL`, `TEACHER_GEMINI_API_KEY`

Only configure providers and model versions whose licenses and terms permit the intended use. The Gemini adapter also requires an endpoint that supports the OpenAI-compatible chat-completions format. Keep keys in the host's secret manager or environment; never commit them or paste them into public issues.

See [config/teachers.example.env](config/teachers.example.env) for the full variable list.

## Collect and approve examples

1. Configure at least one teacher endpoint and restart the backend.
2. Open the dashboard and submit a programming task.
3. Inspect each returned answer; the dashboard does not approve answers automatically.
4. Click **Approuver cet exemple** only for answers that have been reviewed. The current review is manual; automated code execution, security review, deduplication and benchmark scoring are not implemented yet.

Raw teacher answers are stored locally in `data/inbox.jsonl`; approved examples go to `data/approved.jsonl`. These data files are git-ignored.

## Fine-tune Code-1 in a cloud GPU environment

Install the training dependencies in the GPU environment:

```bash
pip install -r training/requirements.txt
```

Then run:

```bash
python training/train_lora.py --epochs 1 --max-length 2048
```

The script refuses to start without a CUDA GPU. It uses the approved dataset only and saves a LoRA adapter to `models/Code-1-lora`. This is a first training baseline, not a finished production trainer. The resulting adapter still needs held-out evaluation, regression tests, safety checks and a documented model card before it can be called a release.

## Planned architecture

- `backend/`: API, events and teacher connectors
- `core/`: local inference runtime and model loading
- `agents/`: coder, reviewer, tester, designer, debugger and chat agent
- `training/`: dataset curation, fine-tuning and evaluation
- `mixer/`: teacher comparison and selection
- `dashboard/`: live training control room
- `data/`: local-only teacher responses and approved examples
- `models/`: local model checkpoints and adapters

## Current limitations

- No teacher is connected by default; provider endpoints and credentials must be configured by the account owner.
- Teacher connectivity is only proven after a real collection request succeeds.
- Responses are collected, but automatic execution of generated code and automatic quality scoring are not implemented.
- Fine-tuning has not been run yet. No Code-1 weights or adapter are included in this repository.
- GPT-6 contributions from ChatGPT are manual examples prepared during conversations, not a live API connection or background training process.

## Development principles

- Never label simulated events as real training.
- Preserve teacher/model provenance for every example.
- Review outputs before adding them to training data.
- Respect model licenses, provider terms and dataset rights.
- Keep secrets, raw datasets and model weights out of Git.
- Evaluate on held-out tasks before claiming a capability improvement.
