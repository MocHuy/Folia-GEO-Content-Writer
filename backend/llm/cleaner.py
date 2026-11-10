"""Output cleaning utilities: strip reasoning tags and markdown code blocks."""
import re


def clean_json_markdown(text: str) -> str:
    """Strip markdown code block fences (e.g. ```json ... ```) while preserving inner text."""
    if not isinstance(text, str):
        return text
    s = text.strip()
    if s.startswith("```"):
        match = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```$", s, flags=re.DOTALL)
        if match:
            return match.group(1).strip()
    return s


def clean_reasoning_tags(text: str) -> str:
    """Strip reasoning/thinking tags (e.g. <think>...</think>, <thought>...</thought>) from model output."""
    if not isinstance(text, str):
        return text
    # Strip closed tags (<think>...</think> or <thought>...</thought>)
    cleaned = re.sub(r"<(?:think|thought)>.*?</(?:think|thought)>", "", text, flags=re.DOTALL)
    # Strip unclosed think tag if it appears before JSON structure
    if "<think>" in cleaned and "</think>" not in cleaned:
        json_start = cleaned.find("{")
        think_start = cleaned.find("<think>")
        if 0 <= think_start < json_start:
            cleaned = cleaned[json_start:]
    elif "<thought>" in cleaned and "</thought>" not in cleaned:
        json_start = cleaned.find("{")
        thought_start = cleaned.find("<thought>")
        if 0 <= thought_start < json_start:
            cleaned = cleaned[json_start:]
    return cleaned.strip()


def prepare_json_text(text: str) -> str:
    """Preprocess model output before json.loads: remove thinking tags and code fences."""
    cleaned = clean_reasoning_tags(text)
    return clean_json_markdown(cleaned)

