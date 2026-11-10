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
    """Strip reasoning/thinking tags (e.g. <think>...</think>) from model output."""
    if not isinstance(text, str):
        return text
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def prepare_json_text(text: str) -> str:
    """Preprocess model output before json.loads: remove thinking tags and code fences."""
    cleaned = clean_reasoning_tags(text)
    return clean_json_markdown(cleaned)
