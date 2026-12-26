# THE CODE

THE CODE is a coding-AI project built around a student model named **Code-1**. Five external teacher models can provide programming examples; examples are reviewed before they enter the training dataset.

## Android app

- Package: `org.thecode.ai`
- Native UI: Kotlin + Jetpack Compose
- Embedded Python: Chaquopy / Python 3.13
- Minimum Android: API 24
- App version: 0.1.0 Alpha

The navigation drawer contains **Accueil**, **Entraînement**, **Agents** and **Paramètres**.

### Teacher workflow

The **Entraînement** screen supports five teacher adapters:

1. Qwen
2. DeepSeek
3. StarCoder
4. NVIDIA Nemotron
5. Gemini

For each teacher, enter an HTTPS OpenAI-compatible Chat Completions base URL, the provider's model identifier and an API key if required. The app saves the credentials encrypted using Android Keystore and restores them into the embedded Python process at startup. The app never writes API keys into the Git repository.

Use **Tester** to send a small test request. A configured status only means settings were saved; a successful test is needed to verify that the endpoint actually works.

Enter a programming prompt and select **Interroger les enseignants**. THE CODE sends it to all configured teachers concurrently. Responses are saved in the private app dataset and displayed for human review. Only select **Approuver pour entraîner Code-1** after checking a response. Approval adds it to `approved.jsonl`; it does not immediately update model weights.

Only use provider accounts and credentials that you are authorized to use. Some providers require an adult-managed account or have age-related terms; follow those requirements.

### What “teaching” means here

The Android app collects teacher outputs and prepares a curated dataset. The student model does not learn live or change its weights after each answer. Fine-tuning is a separate operation run on a compatible cloud GPU using `training/train_lora.py`. The current training script is an initial LoRA baseline and still needs proper held-out evaluation and dataset-quality checks.

## Build the APK

GitHub Actions runs **Build THE CODE APK** when Android app files change. It can also be started manually from the Actions tab.

After a successful run, download the artifact named `the-code-debug-apk`. It contains `app/build/outputs/apk/debug/app-debug.apk`. This is a debug build for testing, not a signed public release.

## Python backend and dashboard

The original standard-library backend and web dashboard remain in `backend/` and `dashboard/`. To run the standalone local dashboard:

```bash
python backend/run_android.py
```

It listens on `127.0.0.1:8000`. Keep it local; do not expose it publicly without authentication and deployment hardening.

## Fine-tuning

The student candidate is `Qwen/Qwen2.5-Coder-1.5B-Instruct`. Install `training/requirements.txt` in a CUDA cloud environment, then run:

```bash
python training/train_lora.py --epochs 1 --max-length 2048
```

The script refuses to run without CUDA and reads only manually approved examples from `data/approved.jsonl`. No trained Code-1 weights are included yet.

## Current limitations

- Teacher providers may expose different endpoint formats; the adapter currently expects OpenAI-compatible `/chat/completions`.
- A successful test request is required to verify each configured provider.
- The app currently sends one prompt to every configured teacher; per-teacher selection and richer task templates are future improvements.
- Human review is required. Automated code execution, security analysis, deduplication and benchmark scoring are not implemented yet.
- Fine-tuning has not yet been run on a cloud GPU.
- ChatGPT is not a live teacher API connection. Any examples prepared with ChatGPT must be manually added through an appropriate workflow and used consistently with applicable terms.

## Principles

- Do not label mock output as real model training.
- Preserve teacher and model provenance.
- Review outputs before training.
- Respect provider terms, model licenses and dataset rights.
- Keep secrets, private datasets and model weights out of Git.
- Evaluate Code-1 on held-out tasks before claiming improvement.
