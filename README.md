# THE CODE

THE CODE is an open-source coding AI project. Its first student candidate is **Code-1**, based on `Qwen/Qwen2.5-Coder-1.5B-Instruct`. The project combines teacher-model data collection, human review and a separate GPU-based fine-tuning workflow.

## Android application

The Android project is in `app/` and uses:

- Application ID: `org.thecode.ai`
- Native interface: Kotlin + Jetpack Compose
- Embedded Python runtime: Chaquopy
- Python runtime: 3.13
- Minimum Android version: API 24
- Current Android target: arm64 devices and x86_64 emulators

The app has a navigation drawer with **Accueil**, **Entraînement**, **Agents** and **Paramètres**. The embedded Python bridge currently initializes the backend and reads teacher/dataset status. Teacher configuration, collection controls and approval actions in the native interface are still being completed; do not treat the current alpha screen as a finished training console.

## Build the APK

Every push changing the Android project triggers the GitHub Actions workflow **Build THE CODE APK**. You can also start it manually from the Actions tab with **Build THE CODE APK → Run workflow**.

When the workflow succeeds, download the artifact named `the-code-debug-apk`. It contains the debug APK:

`app/build/outputs/apk/debug/app-debug.apk`

The debug APK is for testing, not a signed public release.

## Python backend

The backend uses only Python's standard library. The local dashboard server can be started with:

```bash
python backend/run_android.py
```

It serves the dashboard on `http://127.0.0.1:8000/`. Keep this prototype bound to localhost. Do not expose it to the public internet before authentication, rate limiting and deployment security are added.

Teacher adapters support Qwen, DeepSeek, StarCoder, NVIDIA Nemotron and Gemini through configurable OpenAI-compatible chat-completion endpoints. A teacher is considered configured only when its base URL and model are present; that does not prove a successful live connection.

## Collect and approve examples

The backend exposes:

- `GET /api/health`
- `GET /api/teachers`
- `GET /api/dataset/stats`
- `GET /api/events` (Server-Sent Events)
- `POST /api/collect`
- `POST /api/approve`

Teacher responses are saved in `data/inbox.jsonl`. Only manually reviewed examples should be approved into `data/approved.jsonl`. Automated code execution, security review, deduplication and benchmark scoring are not implemented yet.

Configure providers using the variables documented in [config/teachers.example.env](config/teachers.example.env). Never commit API keys. Only use providers, model versions and datasets whose terms and licenses permit the intended use.

## Fine-tune Code-1 on a cloud GPU

Install the dependencies in a CUDA GPU environment:

```bash
pip install -r training/requirements.txt
python training/train_lora.py --epochs 1 --max-length 2048
```

The script refuses to run without CUDA. It trains a LoRA adapter from the approved dataset and saves it under `models/Code-1-lora`. This is an initial baseline, not a production training pipeline. The adapter still needs held-out evaluation, regression tests, safety checks and a model card before release.

## Current limitations

- No teacher is connected by default.
- Teacher connectivity is only proven after a real request succeeds.
- Native Android teacher settings and collection/review controls are still in development.
- The fine-tuning workflow has not yet been run on a cloud GPU; no trained Code-1 weights are included.
- GPT-6 contributions from ChatGPT are manual examples prepared during conversations, not a live API connection or background training process.

## Development principles

- Never label simulated events as real training.
- Preserve teacher/model provenance for every example.
- Review outputs before adding them to training data.
- Respect model licenses, provider terms and dataset rights.
- Keep secrets, raw datasets and model weights out of Git.
- Evaluate on held-out tasks before claiming a capability improvement.
