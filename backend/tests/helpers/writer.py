import copy

from backend.tools.demos.n4_demo import sample
from backend.agent.writer_contracts import draft_output


def outline_for(payload):
    value = copy.deepcopy(sample()['outline'])
    value['target_prompts'] = payload['target_prompts']
    value['sections'][0]['target_prompt_ids'] = [p['id'] for p in payload['target_prompts']]
    return value


def draft_for(payload):
    value = copy.deepcopy(sample()['draft'])
    value['sections'][0]['paragraphs'] = value['sections'][0]['paragraphs'][:1]
    value['sections'][0]['target_prompt_ids'] = [p['id'] for p in payload['target_prompts']]
    return draft_output(value)
