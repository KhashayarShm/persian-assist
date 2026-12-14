from functools import lru_cache


MODEL_NAME = "HooshvareLab/bert-fa-base-uncased-ner-peyma"


@lru_cache(maxsize=1)
def get_ner_pipeline():
    import torch

    from transformers import (
        AutoTokenizer,
        AutoModelForTokenClassification,
        pipeline,
    )

    device = 0 if torch.cuda.is_available() else -1

    tokenizer = AutoTokenizer.from_pretrained(
        MODEL_NAME,
        model_max_length=512,
    )

    model = AutoModelForTokenClassification.from_pretrained(
        MODEL_NAME
    )

    # Normalize BIO labels
    model.config.id2label = {
        index: label.replace("_", "-", 1)
        for index, label in model.config.id2label.items()
    }

    model.config.label2id = {
        label: index
        for index, label in model.config.id2label.items()
    }

    model.eval()

    return pipeline(
        task="ner",
        model=model,
        tokenizer=tokenizer,
        aggregation_strategy="simple",
        device=device,
    )


def extract_entities(text):
    if not text or not text.strip():
        return []

    nlp = get_ner_pipeline()
    results = nlp(text)

    return [
        {
            "text": text[item["start"]:item["end"]],
            "type": item["entity_group"],
            "score": round(float(item["score"]), 4),
        }
        for item in results
    ]


def extract_keywords(text):
    entities = extract_entities(text)

    return list(
        dict.fromkeys(
            entity["text"] for entity in entities
        )
    )