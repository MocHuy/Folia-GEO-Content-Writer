"""B03 keeps the judged set when the reply to a targeted repair cannot be read. Stub clients only."""
import json

import pytest

from backend.contracts.llm_contracts import ProviderError
from backend.domains.brand.prompt_generation import PromptGenerationError
from backend.tests.brand.test_prompt_rescue import BAD, GOOD, Rescue, case, run


class Broken(Rescue):
    """Some of the repair replies cannot be read; `script` holds an error code or None per repair call."""
    script = ()

    def json(self, **kwargs):
        self.names = [*getattr(self, 'names', []), kwargs['name']]
        if kwargs['name'] == 'brand_prompt_replacements':
            self.repairs = [*getattr(self, 'repairs', []), json.loads(kwargs['user'])]
            step = self.script[len(self.repairs) - 1] if len(self.repairs) <= len(self.script) else None
            if step:
                raise ProviderError(step, 'x')
        return super().json(**kwargs)


def broken(*script):
    options = ['Ghi chú thật gọn sau mỗi buổi học', 'Ghi thế nào cho khỏi phết mực?', 'Ghi sao cho khỏi phết trang sau?', GOOD]
    client = case(options)
    client.__class__, client.script = Broken, script
    return client


@pytest.mark.parametrize('code', ['invalid_output', 'token_limit'])
def test_the_next_repair_asks_for_the_same_row_again(code):
    client = broken(code)
    result = run(client)
    first, second = client.repairs
    assert client.names.count('brand_prompt_set') == 1 and result['report']['passed']
    assert first['repair_positions'] == second['repair_positions'] == [1]
    # No new text came back, so the second request is still a first repair of that row.
    assert second['repair_feedback'][0]['previous_text'] == BAD.format('một 0')
    assert not second['repair_feedback'][0]['rewrite_from_scratch']
    assert {row['code'] for row in second['repair_issues']} == {'prompt_quality_mismatch', code}
    assert sum(bool(row.get('schema_invalid')) for row in result['trace']) == 1


def test_a_malformed_last_repair_still_reaches_the_rescue():
    client = broken(None, 'invalid_output')
    result = run(client)
    assert client.names.count('brand_prompt_set') == 1 and len(client.rescue) == 1
    assert result['prompt_set']['prompts'][0]['text'] == GOOD and len(result['prompt_set']['prompts']) == 30


def test_too_many_malformed_replies_are_still_reported_without_a_rescue():
    client = broken('invalid_json', 'invalid_json', 'invalid_output')
    with pytest.raises(PromptGenerationError) as caught:
        run(client)
    assert caught.value.code == 'invalid_output' and client.rescue == [] and client.names.count('brand_prompt_set') == 1
    assert caught.value.provider_code == 'invalid_output'
