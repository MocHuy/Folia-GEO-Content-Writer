"""Explicit opt-in embedding and bounded refill trials; no dotenv or workspace writes."""
import json
import math
import os
import re
from pathlib import Path
import sys

from backend.llm.embeddings import UpstageEmbeddings, ENDPOINT, MODEL
from backend.domains.brand.semantic_dedup import deduplicate_prompt_set, unit_vectors, cosine, THRESHOLD, DedupError
from backend.contracts.brand_visibility import validate_contract
from backend.domains.brand.prompt_generation import prepare_inputs, check_prompt_set
from backend.tools.trials.support import TrialParser
from backend.llm.client import Client
from backend.contracts.llm_contracts import ProviderError
from urllib.parse import urlparse

from backend.paths import ROOT


class GenerationLog:
    """Observe JSON calls without retaining prompts, candidates or raw exceptions."""
    def __init__(self, client):
        self.client = client
        self.calls = []

    def json(self, **kwargs):
        record = dict(call=len(self.calls)+1, usage=None, error=None,
                      max_output_tokens=kwargs['maxTokens'], transport_attempts=None)
        self.calls.append(record)
        try:
            response = self.client.json(**kwargs)
            usage = response.get('usage')
            record['usage'] = {k:v for k,v in usage.items() if k in
                ('inputTokens','outputTokens','totalTokens','latencyMs') and type(v) in (int,float)
                and math.isfinite(v) and v >= 0} if isinstance(usage,dict) else None
            return response
        except ProviderError as error:
            record['error'] = dict(code=error.code, http_status=error.http_status)
            raise
        except Exception:
            record['error'] = dict(code='generation_client_failed')
            raise


def configuration(args, env):
    model = env.get('UPSTAGE_MODEL', '')
    base = env.get('UPSTAGE_BASE_URL', 'https://api.upstage.ai/v1')
    if args.max_refills:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}', model):
            raise DedupError('chat_model_unconfigured', '/configuration/chat_model')
        url = urlparse(base)
        if (url.scheme != 'https' or url.netloc != 'api.upstage.ai' or url.path.rstrip('/') != '/v1'
                or url.query or url.fragment):
            raise DedupError('invalid_chat_endpoint', '/configuration/chat_endpoint')
    return dict(embedding_model=MODEL, embedding_endpoint=ENDPOINT, revision=None,
        chat_model=model if args.max_refills else None,
        chat_endpoint=base.rstrip('/')+'/chat/completions' if args.max_refills else None,
        max_refills=args.max_refills, max_generation_calls=args.max_refills,
        max_review_calls=args.max_refills, max_review_http_attempts=3*args.max_refills,
        max_pair_review_calls=3*(args.max_refills+1), max_pair_review_http_attempts=9*(args.max_refills+1),
        max_review_output_tokens_per_call=4000,
        max_generation_http_attempts=3*args.max_refills, max_embedding_calls=1+args.max_refills,
        max_embedding_requests=2*(1+args.max_refills), embedding_retries=0,
        chat_retry=dict(max_retries=2, statuses=[429,502,503,504], backoff_seconds=[1,2],
                        timeout_connection_retries=0),
        embedding_timeout_seconds=args.timeout,
        chat_timeout_seconds=dict(connect=120,read=120,write=120,pool=120),
        max_generation_output_tokens_per_call=12000,
        key_present=bool(env.get('UPSTAGE_API_KEY','').strip()))


def read_json(path):
    with Path(path).open('rb') as stream:
        raw = stream.read(1_048_577)
    if len(raw) > 1_048_576:
        raise ValueError('input_too_large')
    return json.loads(raw.decode('utf-8-sig'))


def pair_table(ids, vectors):
    units, _ = unit_vectors(vectors, len(ids))
    return [dict(left=ids[i], right=ids[j], cosine=cosine(units[i], units[j]),
                 duplicate=cosine(units[i], units[j]) >= THRESHOLD)
            for i in range(len(ids)) for j in range(i + 1, len(ids))]


def validate_pairs(data):
    if not isinstance(data, dict) or not isinstance(data.get('questions'), list) or not 2 <= len(data['questions']) <= 120:
        raise ValueError('invalid_pairs')
    rows = data['questions']
    if any(not isinstance(r, dict) or not isinstance(r.get('id'), str) or not r['id']
           or not isinstance(r.get('text'), str) or not r['text'].strip() for r in rows):
        raise ValueError('invalid_pairs')
    ids = [r['id'] for r in rows]
    if len(set(ids)) != len(ids):
        raise ValueError('invalid_pairs')
    expected = data.get('expected_pairs', [])
    if not isinstance(expected, list) or any(not isinstance(p, dict) or p.get('left') not in ids
            or p.get('right') not in ids or p['left'] == p['right']
            or p.get('relation') not in ('same_meaning', 'related_distinct', 'different_topic') for p in expected):
        raise ValueError('invalid_pairs')
    return rows, expected


def main(argv=None, *, environ=None, client_factory=UpstageEmbeddings, generation_factory=Client, output=None):
    output = output or sys.stdout
    parser = TrialParser(description='B04 opt-in embedding trial with bounded optional refill.')
    parser.add_argument('--enable-provider', action='store_true')
    parser.add_argument('--check-config', action='store_true')
    parser.add_argument('--pairs-file')
    parser.add_argument('--brand-file')
    parser.add_argument('--prompt-set-file')
    parser.add_argument('--max-refills', type=int, choices=(0,1,2), default=0)
    parser.add_argument('--timeout', type=float, default=60)
    parser.add_argument('--output', default='.local/b04-trial-result.json')
    client = None
    generation = None
    review = None
    result = dict(status='disabled', request_count=0)
    target = None
    try:
        args = parser.parse_args(argv)
        if not math.isfinite(args.timeout) or args.timeout <= 0:
            raise ValueError('invalid_timeout')
        env = os.environ if environ is None else environ
        if args.pairs_file and args.max_refills:
            raise DedupError('pair_review_cannot_refill', '/max_refills')
        if args.check_config:
            result.update(status='configuration', endpoint=ENDPOINT, configuration=configuration(args,env), model=MODEL, revision=None,
                          key_present=bool(env.get('UPSTAGE_API_KEY', '').strip()),
                          proxy_present={k:bool(env.get(k) or env.get(k.lower())) for k in ('HTTP_PROXY','HTTPS_PROXY','ALL_PROXY')},
                          timeout_seconds=args.timeout)
        elif args.enable_provider:
            target = (ROOT / args.output).resolve()
            if not target.is_relative_to((ROOT / '.local').resolve()) or target == (ROOT / '.local').resolve():
                target = None
                raise ValueError('invalid_output_path')
            if args.pairs_file and not args.brand_file and not args.prompt_set_file:
                rows, expected = validate_pairs(read_json(args.pairs_file))
                brand = prompt_set = None
            elif not args.pairs_file and args.brand_file and args.prompt_set_file:
                brand, prompt_set = read_json(args.brand_file), read_json(args.prompt_set_file)
                validate_contract('BrandProfile', brand)
                validate_contract('PromptSet', prompt_set, brand=brand)
                prepare_inputs(brand, prompt_set['topics'])
                if not check_prompt_set(prompt_set, brand, prompt_set['topics'])['passed']:
                    raise ValueError('invalid_prompt_set')
                rows, expected = prompt_set['prompts'], []
            else:
                raise ValueError('invalid_input_selection')
            # Validate all input and output path BEFORE constructing an HTTP client.
            key = env.get('UPSTAGE_API_KEY', '').strip()
            if not key:
                raise DedupError('embedding_unconfigured')
            config = configuration(args,env)
            # Both configs checked before any embedding or chat request.
            print(json.dumps({'configuration':config},ensure_ascii=False),file=output)
            if args.max_refills:
                generation = GenerationLog(generation_factory(key,config['chat_model'],
                    env.get('UPSTAGE_BASE_URL','https://api.upstage.ai/v1')))
                review = GenerationLog(generation_factory(key,config['chat_model'],
                    env.get('UPSTAGE_BASE_URL','https://api.upstage.ai/v1')))
            client = client_factory(key, timeout=args.timeout)
            result = dict(status='failed', threshold=THRESHOLD, max_refills=args.max_refills, configuration=config,
                          semantic_quality='not_established', model=client.model,
                          input_kind='authored_pair_review' if brand is None else 'provided_prompt_set')
            if brand is None:
                response = client.embed([r['text'] for r in rows])
                result['status'] = 'pair_review_only'
            else:
                result['pair_rounds'] = []
                def observe(round_index, compared_rows, vectors):
                    result['pair_rounds'].append(dict(round=round_index,
                        pairs=pair_table([r['id'] for r in compared_rows],vectors)))
                result['dedup'] = deduplicate_prompt_set(prompt_set, brand, client,
                    embedding_model=client.model, max_refills=args.max_refills,
                    generation_client=generation, pair_observer=observe, review_client=review)
                result['status'] = result['dedup']['status']
                # Keep original-input pair table; subsequent rounds have their own IDs.
                if result['pair_rounds']:
                    result['pairs'] = result['pair_rounds'][0]['pairs']
            if brand is None and client.last_vectors is not None:
                result['pairs'] = pair_table([r['id'] for r in rows], client.last_vectors)
                lookup = {frozenset((p['left'], p['right'])):p for p in result['pairs']}
                result['label_review'] = [dict(**p, cosine=lookup[frozenset((p['left'],p['right']))]['cosine'],
                    decision='duplicate' if lookup[frozenset((p['left'],p['right']))]['duplicate'] else 'distinct',
                    mismatch=lookup[frozenset((p['left'],p['right']))]['duplicate'] != (p['relation']=='same_meaning')) for p in expected]
                from backend.tools.evaluations.embedding_evaluation import summarize
                result['evaluation'] = summarize(result['label_review'])
                result['questions'] = rows  # Local review artifact only; labels never sent to embed.
    except DedupError as error:
        result.update(status='failed', error=error.issue)
    except Exception:
        result.update(status='failed', error={'code':'invalid_trial_input_or_execution','path':'/'})
    finally:
        if client is not None:
            result.update(request_count=len(client.requests), requests=client.requests)
            client.close()
        result['generation'] = dict(call_count=len(generation.calls) if generation else 0,
                                    calls=generation.calls if generation else [])
        result['review'] = dict(call_count=len(review.calls) if review else 0,
                               calls=review.calls if review else [])
    if target is not None:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
        except OSError:
            result.update(status='failed', error={'code':'output_write_failed','path':'/output'})
    # No raw inputs, responses, keys or headers on console.
    print(json.dumps({k:result[k] for k in ('status','request_count','error') if k in result}
                     if not ('endpoint' in result) else result, ensure_ascii=False), file=output)
    return 0 if result['status'] in ('disabled','configuration','passed','pair_review_only') else 1


if __name__ == '__main__':
    raise SystemExit(main())
