from backend.agent.timing import RunTimer


def test_spans_belong_to_the_current_run_only():
    article = {'activityId': 'a'}
    timer = RunTimer(article)
    with timer.busy('writer'):
        assert [agent for agent, _ in timer.snapshot()['active']] == ['writer']
    timer.add('fact-check', 1, 2)
    assert [span[0] for span in article['agentTiming']['spans']] == ['writer', 'check']
    article['activityId'] = 'b'
    assert timer.snapshot() is None
    with timer.busy(None):
        pass
    assert article['agentTiming']['runId'] == 'a'
    timer.add('web-search', 3, 4)
    assert article['agentTiming'] == {'runId': 'b', 'spans': [['research', 3, 4]]}
