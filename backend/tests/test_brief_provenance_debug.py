"""B02 record debug/repair: MockTransport only, never env or live provider."""
import io
import json
from copy import deepcopy
import httpx
import pytest
from backend.brand_brief import analyze_brief, BriefAnalysisError, EXTRACTION_SCHEMA, extraction_request_schema
from backend.brand_brief_demo import DEMO_BRIEF, demo_candidate, demo_assignments
from backend.brief_trial import main
from backend.brief_output_debug import BriefOutputRecorder
from backend.provider import Client

def reply(data):
    return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':json.dumps(data)}}]})

def broken_source():
    c = demo_candidate(); c['scalar_records'][0]['quote'] = 'private-nonexistent-quote'; return c

def test_schema_then_source_details_reach_repair_without_values():
    bad = demo_candidate(); bad['scalar_records'][0]['field'] = 'private-invalid-field'
    calls = []
    def handler(request):
        calls.append(json.loads(request.content))
        return reply([bad,broken_source(),demo_candidate()][len(calls)-1])
    r = analyze_brief(DEMO_BRIEF,Client('private-key',transport=httpx.MockTransport(handler)),max_repairs=2)
    assert r['attempts'] == 3
    first = json.loads(calls[1]['messages'][1]['content'])['repair_issues']
    assert [(i['code'], i['path'], i['keyword']) for i in first] == [('schema_enum','/scalar_records/0/field','enum')]
    issues = json.loads(calls[2]['messages'][1]['content'])['repair_issues']
    assert any(i['code'] == 'source_quote_not_in_segment' and i['path'] == '/scalar_records/0/quote' for i in issues)
    assert 'private-' not in json.dumps(issues)

@pytest.mark.parametrize('debug',[False,True])
def test_cli_separate_schema_and_source_debug_without_raw_output(tmp_path,monkeypatch,debug):
    path = tmp_path/'brief.txt'; path.write_text(DEMO_BRIEF,encoding='utf-8')
    recorder = BriefOutputRecorder('private-key',root=tmp_path)
    monkeypatch.setattr('backend.brief_output_debug.BriefOutputRecorder',lambda key:recorder)
    bad = demo_candidate(); bad['scalar_records'][0]['value'] = {'private-value':'private-key'}
    bad['headers'] = {'Authorization':'private-header'}
    calls = []
    def handler(request):
        calls.append(request)
        if json.loads(request.content)['response_format']['json_schema']['name'] == 'brand_brief_routing':
            return reply(demo_assignments())
        return reply(bad if len(calls)==2 else broken_source())
    def factory(*args,**kwargs): return Client(*args,transport=httpx.MockTransport(handler),**kwargs)
    out = io.StringIO(); args = ['--enable-provider','--brief-file',str(path),'--max-repairs','1']
    if debug: args.append('--debug-invalid-output')
    assert main(args,environ={'UPSTAGE_API_KEY':'private-key'},client_factory=factory,output=out)==1
    value = json.loads(out.getvalue())
    assert len(calls)==3 and 'private-' not in out.getvalue() and 'Authorization' not in out.getvalue()
    if debug:
        files = value['output_debug']['files']; assert len(files)==4
        saved = [json.loads((tmp_path/f).read_text(encoding='utf-8')) for f in files]
        first,second = [f for f in saved if f['reason'] != 'extraction_metadata']
        metadata = [f for f in saved if f['reason'] == 'extraction_metadata']
        assert [f['attempt'] for f in metadata] == [2,3]
        assert all(f['metadata']['routing']['assignments'] == demo_assignments()['assignments'] for f in metadata)
        assert len({f['run_id'] for f in saved}) == 1
        assert first['attempt']==2 and first['reason']=='invalid_output'
        assert second['attempt']==3 and second['reason']=='invalid_contract' and second['output']==broken_source()
        raw = json.dumps(first)
        assert 'private-value' in raw and 'private-key' not in raw and 'private-header' not in raw
        assert all(f.startswith('.local/brief-output-debug/') for f in files)
    else: assert value['output_debug']['enabled'] is False and not (tmp_path/'.local').exists()

def test_debug_default_off_and_invalid_input_no_env_client_or_recorder(tmp_path,monkeypatch):
    class NoEnvironment:
        def get(self,*args): raise AssertionError('No env access')
    def forbidden(*args,**kwargs): raise AssertionError('No client/recorder')
    monkeypatch.setattr('backend.brief_output_debug.BriefOutputRecorder',forbidden)
    out = io.StringIO()
    assert main(['--debug-invalid-output'],environ=NoEnvironment(),client_factory=forbidden,output=out)==0
    assert json.loads(out.getvalue())['output_debug']['enabled'] is False
    path = tmp_path/'brief.txt'; path.write_text('   ',encoding='utf-8')
    assert main(['--enable-provider','--debug-invalid-output','--brief-file',str(path)],environ=NoEnvironment(),client_factory=forbidden,output=io.StringIO())==2

def test_descriptions_do_not_mutate_schema():
    before = deepcopy(EXTRACTION_SCHEMA); s = extraction_request_schema()
    fields = s['properties']['scalar_records']['items']['properties']
    assert 'đúng kiểu' in fields['value']['description'] and 'server' in fields['segment_id']['description']
    assert 'start' not in fields and 'context' not in fields and EXTRACTION_SCHEMA==before

def test_debug_write_failure_not_replace_source_error(tmp_path):
    (tmp_path/'.local').write_text('blocking file',encoding='utf-8')
    recorder = BriefOutputRecorder('key',root=tmp_path)
    with pytest.raises(BriefAnalysisError) as e:
        analyze_brief(DEMO_BRIEF,Client('key',transport=httpx.MockTransport(lambda req:reply(broken_source()))),max_repairs=0,invalid_candidate_observer=recorder.record_candidate)
    assert recorder.status=='write_failed' and any(i['code']=='source_quote_not_in_segment' for i in e.value.issues)

def test_valid_candidate_not_recorded(tmp_path):
    recorder = BriefOutputRecorder('key',root=tmp_path)
    client = Client('key',transport=httpx.MockTransport(lambda req:reply(demo_candidate())),invalid_output_observer=recorder)
    assert analyze_brief(DEMO_BRIEF,client,max_repairs=0,invalid_candidate_observer=recorder.record_candidate)['attempts']==1
    assert not recorder.files and not (tmp_path/'.local').exists()

def test_field_type_error_can_be_recorded_after_generic_adapter_validation(tmp_path):
    c = demo_candidate(); c['string_list_records'][0]['value'] = 'private-value'
    class Stub:
        def json(self,**kwargs): return dict(data=deepcopy(c))
    recorder = BriefOutputRecorder('key',root=tmp_path)
    with pytest.raises(BriefAnalysisError) as e:
        analyze_brief(DEMO_BRIEF,Stub(),max_repairs=0,invalid_candidate_observer=recorder.record_candidate)
    assert [{k:v for k,v in i.items() if k != 'explanation'} for i in e.value.issues] == [dict(
        code='schema_type', path='/string_list_records/0/value', keyword='type', expected_type='array',
        binding=dict(field='products', state='present', segment_id='line-3'))]
    assert len(recorder.files)==1 and json.loads((tmp_path/recorder.files[0]).read_text(encoding='utf-8'))['output']==c


@pytest.mark.parametrize('failure', ['contract','invalid_json','connection'])
def test_failed_extraction_retains_own_routing_and_wire_schema_locally(tmp_path, monkeypatch, failure):
    path = tmp_path/'brief.txt'; path.write_text(DEMO_BRIEF,encoding='utf-8')
    route = demo_assignments()
    route['assignments'].reverse()  # Preserve actual received order, not a canned reconstruction.
    bad = demo_candidate(); bad['scalar_records'].append(deepcopy(bad['scalar_records'][0]))
    calls, recorders = [], []
    def recorder_factory(key):
        recorder = BriefOutputRecorder(key,root=tmp_path); recorders.append(recorder); return recorder
    monkeypatch.setattr('backend.brief_output_debug.BriefOutputRecorder',recorder_factory)
    def handler(request):
        body = json.loads(request.content); calls.append(body)
        if len(calls)==1: return reply(route)
        if failure=='connection': raise httpx.ConnectError('private-key private-transport')
        if failure=='invalid_json':
            return httpx.Response(200,json={'choices':[{'finish_reason':'stop','message':{'content':'{broken'}}]})
        return reply(bad)
    def factory(*args,**kwargs): return Client(*args,transport=httpx.MockTransport(handler),**kwargs)
    out = io.StringIO()
    assert main(['--enable-provider','--brief-file',str(path),'--debug-invalid-output'],
                environ={'UPSTAGE_API_KEY':'private-key'},client_factory=factory,output=out)==1
    result=json.loads(out.getvalue())
    files=[json.loads((tmp_path/f).read_text(encoding='utf-8')) for f in result['output_debug']['files']]
    sidecar=next(f for f in files if f['reason']=='extraction_metadata')
    metadata=sidecar['metadata']
    assert metadata['routing']['assignments']==route['assignments']
    assert metadata['routing']['attempt']==1 and metadata['routing']['semantic_review']=='required'
    assert metadata['phase']=='extraction' and metadata['attempt']==2 and metadata['phase_attempt']==1
    assert metadata['provider_request_schema']==calls[1]['response_format']['json_schema']['schema']
    assert metadata['config']['model']=='solar-mini4' and metadata['config']['read_timeout']==120
    assert metadata['config']['max_output_tokens']==7000
    assert metadata['validation_schema'] != metadata['provider_request_schema']
    serialized=json.dumps(metadata)
    assert 'private-key' not in serialized and DEMO_BRIEF not in serialized
    assert not any(k in metadata for k in ('brief','headers','request','user','system','source_segments'))
    assert len({f['run_id'] for f in files})==1 and sidecar['run_id']==recorders[0].run_id
    assert len(calls)==result['error']['attempts']==2  # Capture added no calls/repairs.
    assert 'assignments' not in result['error'] and 'routing' not in result['error']
    assert 'validation_schema' not in out.getvalue() and 'provider_request_schema' not in out.getvalue()
    assert 'private-' not in out.getvalue()


def test_metadata_write_failure_does_not_change_two_step_result_or_calls(tmp_path):
    from backend.brief_analysis import analyze_brief_two_step
    from backend.brand_brief_demo import DemoBriefClient
    recorder=BriefOutputRecorder('key',root=tmp_path)
    (tmp_path/'.local').write_text('blocking file',encoding='utf-8')
    result=analyze_brief_two_step(DEMO_BRIEF,DemoBriefClient(),max_repairs=0,
                                 debug_metadata_observer=recorder.record_metadata)
    assert result['attempts']==2 and result['repairs']==0 and recorder.status=='write_failed'
