from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import torch
from peft import LoraConfig, TaskType, get_peft_model
from torch.utils.data import Dataset
from transformers import (
    AutoModelForCausalLM,
    AutoTokenizer,
    Trainer,
    TrainingArguments,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = ROOT / "data" / "approved.jsonl"
DEFAULT_OUTPUT = ROOT / "models" / "Code-1-lora"
DEFAULT_MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"


class ApprovedExamples(Dataset):
    def __init__(self, path: Path, tokenizer: Any, max_length: int) -> None:
        self.rows: list[dict[str, list[int]]] = []
        if not path.exists():
            raise FileNotFoundError(
                f"Dataset absent : {path}. Collecte puis approuve des exemples avant l'entraînement."
            )

        with path.open("r", encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                    prompt = str(item["prompt"]).strip()
                    answer = str(item["response"]).strip()
                except (json.JSONDecodeError, KeyError, TypeError) as exc:
                    raise ValueError(f"Entrée invalide à la ligne {line_number}.") from exc
                if not prompt or not answer:
                    continue

                prompt_messages = [{"role": "user", "content": prompt}]
                full_messages = prompt_messages + [{"role": "assistant", "content": answer}]
                prompt_text = tokenizer.apply_chat_template(
                    prompt_messages, tokenize=False, add_generation_prompt=True
                )
                full_text = tokenizer.apply_chat_template(
                    full_messages, tokenize=False, add_generation_prompt=False
                )
                prompt_ids = tokenizer(prompt_text, add_special_tokens=False)["input_ids"]
                full_ids = tokenizer(
                    full_text, add_special_tokens=False, truncation=True, max_length=max_length
                )["input_ids"]
                if len(full_ids) < 2:
                    continue

                # Mask the prompt so the loss trains the assistant response, not the question.
                prefix_length = min(len(prompt_ids), len(full_ids) - 1)
                labels = list(full_ids)
                labels[:prefix_length] = [-100] * prefix_length
                if all(token == -100 for token in labels):
                    continue
                self.rows.append({"input_ids": full_ids, "labels": labels})

        if not self.rows:
            raise ValueError("Aucun exemple exploitable dans le dataset approuvé.")

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> dict[str, list[int]]:
        return self.rows[index]


class PaddingCollator:
    def __init__(self, pad_token_id: int) -> None:
        self.pad_token_id = pad_token_id

    def __call__(self, batch: list[dict[str, list[int]]]) -> dict[str, torch.Tensor]:
        width = max(len(row["input_ids"]) for row in batch)
        input_ids, attention_masks, labels = [], [], []
        for row in batch:
            pad = width - len(row["input_ids"])
            input_ids.append(row["input_ids"] + [self.pad_token_id] * pad)
            attention_masks.append([1] * len(row["input_ids"]) + [0] * pad)
            labels.append(row["labels"] + [-100] * pad)
        return {
            "input_ids": torch.tensor(input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(attention_masks, dtype=torch.long),
            "labels": torch.tensor(labels, dtype=torch.long),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune Code-1 with LoRA on approved examples.")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--epochs", type=float, default=1.0)
    parser.add_argument("--max-length", type=int, default=2048)
    args = parser.parse_args()

    if not torch.cuda.is_available():
        raise SystemExit(
            "Aucun GPU CUDA détecté. Ce script est prévu pour un environnement cloud GPU; "
            "il ne lancera pas un entraînement lourd sur le CPU."
        )

    args.output.mkdir(parents=True, exist_ok=True)
    tokenizer = AutoTokenizer.from_pretrained(args.model, use_fast=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token

    dataset = ApprovedExamples(args.data, tokenizer, args.max_length)
    model = AutoModelForCausalLM.from_pretrained(args.model, torch_dtype="auto")
    model.config.use_cache = False
    model.gradient_checkpointing_enable()

    lora = LoraConfig(
        task_type=TaskType.CAUSAL_LM,
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        target_modules=[
            "q_proj", "k_proj", "v_proj", "o_proj",
            "gate_proj", "up_proj", "down_proj",
        ],
        bias="none",
    )
    model = get_peft_model(model, lora)
    model.print_trainable_parameters()

    bf16 = torch.cuda.is_bf16_supported()
    training_args = TrainingArguments(
        output_dir=str(args.output),
        num_train_epochs=args.epochs,
        per_device_train_batch_size=1,
        gradient_accumulation_steps=8,
        learning_rate=2e-4,
        warmup_ratio=0.03,
        lr_scheduler_type="cosine",
        logging_steps=5,
        save_strategy="epoch",
        save_total_limit=2,
        fp16=not bf16,
        bf16=bf16,
        gradient_checkpointing=True,
        optim="adamw_torch",
        report_to="none",
        remove_unused_columns=False,
    )
    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=dataset,
        data_collator=PaddingCollator(tokenizer.pad_token_id),
    )
    trainer.train()
    trainer.save_model(str(args.output))
    tokenizer.save_pretrained(str(args.output))
    print(f"Code-1 LoRA sauvegardé dans : {args.output}")
    print(f"Exemples utilisés : {len(dataset)}")


if __name__ == "__main__":
    main()
