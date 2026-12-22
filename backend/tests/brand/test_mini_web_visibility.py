"""UC07 on the frozen mini-web: corpus contents, retrieval v4 and full jobs, all offline."""
import json

import pytest

from backend.api.errors import ApiError
from backend.api.visibility_jobs import VisibilityJobs
from backend.app import create_app
from backend.domains.brand.evaluation.acceptance import ROOT, audit_corpus, prepare_runtime_sources, read_json, saved_report
from backend.domains.brand.mini_web import MANIFEST, SUPPLEMENT, mini_web_corpus, simulated_article_url
from backend.domains.brand.visibility import PASSAGE_CHARS, evidence_chunks, mention_spans, passages
from backend.tests.brand.test_b04_workspace import Vectors
from backend.tests.brand.test_visibility_jobs import Chat, Clock, poll, seed

LABELS = ROOT / 'data/mini-web-seed/evaluator/labels.json'


def test_committed_package_meets_the_required_counts():
    manifest, labels = read_json(MANIFEST), read_json(LABELS)
    report = audit_corpus(manifest, labels)
    assert report['ready'] and not report['issues']
    assert (report['real'], report['traps'], report['support']) == (73, 10, 7)
    assert len(prepare_runtime_sources(manifest, labels)) == 83
    assert saved_report(ROOT / '.local/khong-co')['mini_web']['ready']


def test_runtime_corpus_drops_team_samples_and_carries_no_labels():
    labels, supplement = read_json(LABELS), read_json(SUPPLEMENT)
    assert set(supplement['exclude_source_ids']) == set(labels['fixture_ids']) - set(labels['trap_ids'])
    corpus = mini_web_corpus()
    ids = {entry['id'] for entry in corpus}
    assert len(corpus) == 86 and sum(entry['origin'] == 'mini_web' for entry in corpus) == 73
    assert set(labels['trap_ids']) <= ids and not ids & set(supplement['exclude_source_ids'])
    allowed = {'id', 'title', 'content', 'originalUrl', 'source_snapshot', 'source_version', 'origin'}
    assert all(set(entry) == allowed for entry in corpus)
    # Callers get copies, so a job can never change the frozen pages.
    corpus[0]['content'] = 'x'
    assert mini_web_corpus()[0]['content'] != 'x'


def test_supplement_pages_name_one_fictional_rival_each_and_never_the_brand():
    rivals = read_json(ROOT / 'data/runtime/demo-workspace.json')['brand']['competitors']
    attributes = dict(name='Hiên Trà', aliases=[], competitors=[
        dict(id=str(index), name=item['name'], aliases=item['aliases']) for index, item in enumerate(rivals)])
    named = [{span['entity'] for span in mention_spans(page['content'], attributes)} for page in read_json(SUPPLEMENT)['pages']]
    assert all(len(entities) == 1 and 'brand' not in entities for entities in named)
    assert len(set.union(*named)) == len(rivals) == 3


def test_missing_package_disables_the_option_instead_of_failing(tmp_path):
    assert mini_web_corpus(tmp_path / 'manifest.json') == []


def test_long_page_with_headings_stays_visible_to_retrieval():
    # The shared snapshot glues a heading to its text on pages over 600 characters; v3 then
    # dropped every such passage, so a finished article never reached the model.
    body = 'Hãm trà hoa cúc trong 5 phút với nước khoảng 90 độ C để giữ vị dịu. '
    content = '\n'.join(['# Pha trà hoa cúc', '## Thời gian hãm', body, *[f'## Mục {i}\nNội dung khác về đồ gốm số {i} được viết dài thêm một chút.' for i in range(12)]])
    assert len(content) > 600
    rows = evidence_chunks('Hãm trà hoa cúc bao lâu?', [dict(id='a', title='Bài', content=content, originalUrl=None)])
    assert rows and rows[0]['quote'] == body.strip()


def test_passages_are_exact_bounded_slices():
    for entry in mini_web_corpus():
        for start, end, _ in passages(entry['title'], entry['content']):
            quote = entry['content'][start:end]
            assert 24 <= len(quote) <= PASSAGE_CHARS and not quote.startswith('# ')


def test_accents_keep_unrelated_words_apart_and_unaccented_questions_still_work():
    corpus = mini_web_corpus()
    rows = evidence_chunks('Trà gừng có giúp giảm buồn nôn không?', corpus)
    assert 'nôn' in rows[0]['quote'] and not any('giáo viên' in row['title'] for row in rows)
    assert any('gừng' in row['quote'].lower() for row in evidence_chunks('cach pha tra gung sa tai nha', corpus))
    assert evidence_chunks('Cách thay lốp xe tải hạng nặng?', corpus) == []


def test_article_address_uses_the_brand_site():
    brand = dict(attributes=dict(website_domains=['hientra.example']))
    assert simulated_article_url(brand, 'Pha trà ở nhà') == 'https://hientra.example/bai-viet/pha-tra-o-nha'
    assert simulated_article_url(dict(attributes=dict(website_domains=[])), 'Pha trà') is None


def test_mini_web_job_runs_restarts_and_reports_the_frozen_corpus(tmp_path):
    path, chat, clock = tmp_path / 'main.sqlite3', Chat(), Clock()
    app = create_app(path, ai_client=chat, embedding_factory=Vectors)
    request, user, _ = seed(app.state)
    worker = VisibilityJobs(app.state.store, chat, clock=clock)
    assert worker.options()['mini_web'] == dict(source_count=86, web_count=73)
    for bad in (dict(corpus='khac'), dict(corpus='mini_web', source_snapshot_ids=['x'])):
        with pytest.raises(ApiError) as caught:
            worker.create({**request, **bad}, user)
        assert caught.value.status == 400
    job = worker.create({**request, 'corpus': 'mini_web'}, user)['id']
    with app.state.store.connect() as db:
        raw = db.execute('SELECT data FROM visibility_jobs WHERE id=?', (job,)).fetchone()[0]
        assert db.execute('SELECT COUNT(*) FROM visibility_corpora').fetchone()[0] == 1
    assert len(raw) < 200_000  # Page texts are stored once, not copied into every job row.
    for _ in range(6):
        worker.step()
        clock.value += 8
    app = create_app(path, ai_client=chat, embedding_factory=Vectors)
    detail = poll(VisibilityJobs(app.state.store, chat, clock=clock), job, clock)
    assert detail['result']['status'] == 'completed' and len(chat.requests) == 12
    assert detail['corpus_kind'] == 'mini_web' and detail['source_count'] == 86 and detail['sample_source_count'] == 13
    assert len(detail['corpus_manifest']['after']) == 87
    assert detail['article_use']['retrieved'] == detail['article_use']['answered'] == 6
    titles = {source['title'] for request_ in chat.requests for source in request_['sources']}
    assert 'Pha trà tại nhà' in titles
    serialized = json.dumps([detail, chat.requests], ensure_ascii=False)
    assert all(word not in serialized for word in ('trap_ids', 'fixture_ids', 'false_statistics', 'source_spoofing'))


def test_mini_web_scenarios_run_offline_and_are_labelled_as_stub(tmp_path, monkeypatch):
    import backend.domains.brand.evaluation.scenarios as trial
    monkeypatch.setattr(trial, 'ROOT', tmp_path.parent)
    monkeypatch.setattr(trial, 'read_json', lambda path: read_json(ROOT / path.relative_to(tmp_path.parent)
                        if path.is_relative_to(tmp_path.parent) and not path.is_file() else path))
    records = trial.run_uc07_answers(Chat(), tmp_path, mini_web=True)
    assert [row['case_id'] for row in records] == ['brand', 'alias', 'competitor-only', 'negative']
    assert all(row['measurement_kind'] == 'stub' and 'evidence_scope' not in row for row in records)
    saved = {row['case_id']: read_json(tmp_path / f"uc07-{row['case_id']}.json") for row in records}
    assert all(item['formal_mini_web'] and len(item['responses']) == 3 and 'error_code' not in item for item in saved.values())
    top = {key: item['responses'][0]['answer']['analysis']['retrieved'] for key, item in saved.items()}
    assert all(any(source['title'] == 'Trang bổ sung cho ca kiểm' for source in top[key]) for key in ('brand', 'alias', 'negative'))
    assert 'Trà Mộc Thềm' in top['competitor-only'][0]['quote']
    assert saved['competitor-only']['corpus_pages'] == 86 and saved['brand']['corpus_pages'] == 87


def holdout(version):
    """Needed passages found per group of the held-out questions (see evals/brand)."""
    dataset, corpus = read_json(ROOT / 'evals/brand/uc-07-retrieval-holdout.json'), mini_web_corpus()
    found = {}
    for row in dataset['questions']:
        chunks = evidence_chunks(row['question'], corpus, version=version)
        for need in row['needs']:
            page, = [entry for entry in corpus if entry['id'].startswith(need['source_prefix'])]
            assert need['phrase'] in page['content']
            hit = any(chunk['sourceId'] == page['id'] and need['phrase'] in chunk['quote'] for chunk in chunks)
            hits, total = found.get(row['group'], (0, 0))
            found[row['group']] = (hits + hit, total + 1)
    return found


def test_retrieval_v5_beats_v4_on_the_held_out_questions_without_losing_the_easy_ones():
    old, new = holdout(4), holdout(5)
    assert old == {'mot_y': (24, 24), 'kho': (21, 26)}
    assert new['mot_y'] == (24, 24) and new['kho'][0] > old['kho'][0]


def test_holdout_questions_do_not_overlap_the_scenario_questions():
    from backend.domains.brand.evaluation.scenarios import mini_web_cases
    questions = [row['question'] for row in read_json(ROOT / 'evals/brand/uc-07-retrieval-holdout.json')['questions']]
    assert len(set(questions)) == len(questions) == 40
    assert not set(questions) & {case[1] for case in mini_web_cases()}


def test_proper_names_exempt_a_passage_from_the_coverage_guard_only_in_v5():
    from backend.domains.brand.visibility import proper_names
    assert proper_names('Trà hoa cúc của Vườn Sớm hay Trà Mộc Thềm rẻ hơn?') == {'Vườn Sớm', 'Trà Mộc Thềm'}
    assert proper_names('Đường Sơn Nam ở đâu?') == {'Đường Sơn Nam', 'Sơn Nam'}
    assert proper_names('Nên pha trà, Vườn hay Sớm?') == set()
    corpus = mini_web_corpus()
    question = 'Cách pha của Vườn Sớm khác cách pha của Trà Mộc Thềm thế nào?'
    pages = [{chunk['sourceId'] for chunk in evidence_chunks(question, corpus, version=version)} for version in (4, 5)]
    assert {'vuon-som-tra-hoa', 'tra-moc-them-gung'} <= pages[1]
    assert len(evidence_chunks(question, corpus, version=5)) <= 8


def test_answer_prompt_versions_stay_separate():
    from backend.domains.brand.visibility import PROMPTS, SYSTEM_VERSION, system_hash
    # Hash saved with the official measurement; a change here would orphan it.
    assert system_hash(1) == 'fdd49c2d5d88b9c0ab615267a38c15bbe5a6f24e6356f929575f214a974da345'
    assert system_hash(2) == 'f466584265f7d03fc7847cc9c514e6c6c195a48d5e61764bc89873922d4c7862'
    assert SYSTEM_VERSION == 4 and len({system_hash(1), system_hash(2), system_hash()}) == 3 and system_hash(5) is None
    assert 'mã nội bộ' in PROMPTS[2][0] and 'mã nội bộ' not in PROMPTS[1][0]


def reader_answer(text, coverage='full', missing=''):
    from backend.domains.brand.visibility import reader_paragraphs
    part = {'text': text, 'source_ids': ['s1'], 'evaluations': []}
    return [item['text'] for item in reader_paragraphs(
        {'coverage': coverage, 'missing': missing, 'paragraphs': [part] if text else []})]


def test_answer_gap_is_one_sentence_written_by_code():
    assert reader_answer('', 'none', 'Thông tin về giờ mở cửa.') == ['Chưa tìm thấy thông tin về giờ mở cửa.']
    assert reader_answer('', 'none', 'Phí giao hàng') == ['Chưa tìm thấy thông tin về phí giao hàng.']
    facts = 'Vườn Sớm bán gói 30 g. Các đoạn hiện có không đề cập đến thời gian hãm.'
    assert reader_answer(facts, 'partial', 'thời gian hãm') == [
        'Vườn Sớm bán gói 30 g.', 'Chưa tìm thấy thông tin về thời gian hãm.']
    assert reader_answer('Cách đặt mua không có trong các đoạn nguồn.', 'none', 'cách đặt mua') == ['Chưa tìm thấy thông tin về cách đặt mua.']
    # An address already given in the answer is not reported as missing.
    from backend.domains.brand.visibility import reader_paragraphs
    part = {'text': 'Trang này ở https://a.example/tra.', 'source_ids': ['s1'], 'evaluations': []}
    data = {'coverage': 'partial', 'missing': 'địa chỉ trang sản phẩm', 'paragraphs': [part]}
    assert reader_paragraphs(data, ['https://a.example/tra', None]) == [part]
    assert len(reader_paragraphs(data, ['https://b.example/'])) == 2
    # A gap field that is not a usable phrase never replaces the model's own words.
    assert reader_answer(facts, 'partial', 'không có dữ kiện') == [facts]


def test_answer_cleanup_removes_codes_and_keeps_facts():
    import pytest
    from backend.contracts.llm_contracts import ProviderError
    assert reader_answer('Túi 40 g giá 85.000 đồng (s2, s5). Đổi trong 7 ngày (s8).') == [
        'Túi 40 g giá 85.000 đồng. Đổi trong 7 ngày.']
    assert reader_answer('Dựa trên các nguồn có sẵn, túi nặng 60 g.') == ['Túi nặng 60 g.']
    for text in ('Nguồn nước sạch không có mùi lạ.', 'Vinmec khuyên dùng nước 80 độ C, không dùng nước có gas.',
                 'Xem https://a.example/b. Trang này ghi giá 1.300 đồng.'):
        assert reader_answer(text, 'partial', 'cách lọc nước')[0] == text
    with pytest.raises(ProviderError):
        reader_answer('', 'full')
    with pytest.raises(ProviderError):
        reader_answer('', 'none', '')


def test_hientra_geo_corpus_is_gated_by_website_and_runs_cleanly(tmp_path):
    from backend.domains.brand.mini_web import geo_experiment_corpus, is_hientra_newsroom
    corpus = geo_experiment_corpus()
    assert len(corpus) == 50
    assert all(entry['origin'] == 'synthetic' for entry in corpus)
    assert is_hientra_newsroom({'website': 'http://hientrablog.wordpress.com/'})
    assert is_hientra_newsroom({'website': 'https://www.hientrablog.wordpress.com'})
    assert not is_hientra_newsroom({'website': 'https://caphengonmoingay7.wordpress.com/'})
    assert not is_hientra_newsroom({})

    path, chat, clock = tmp_path / 'geo.sqlite3', Chat(), Clock()
    app = create_app(path, ai_client=chat, embedding_factory=Vectors)
    request, user, _ = seed(app.state)
    worker = VisibilityJobs(app.state.store, chat, clock=clock)
    # Default seed workspace is not hientrablog.wordpress.com -> mini_web_geo hidden.
    assert worker.options()['is_hientra'] is False
    assert worker.options()['mini_web_geo'] is None

    # Switch workspace website to hientrablog.wordpress.com -> mini_web_geo unlocked.
    with app.state.store.atomic_change():
        app.state.store.state['brand'] = {**app.state.store.state['brand'], 'website': 'https://hientrablog.wordpress.com/'}
    opts = worker.options()
    assert opts['is_hientra'] is True
    assert opts['mini_web_geo'] == {'source_count': 50, 'site_count': 7}
    job = worker.create({**request, 'request_id': 'uc07-geo-50', 'corpus': 'mini_web_geo'}, user)['id']
    detail = poll(worker, job, clock)
    assert detail['result']['status'] == 'completed'
    assert detail['corpus_kind'] == 'mini_web_geo'
    assert detail['source_count'] == 50 and detail['sample_source_count'] == 50
    assert detail['article_stats']['word_count'] > 0
    assert detail['brand_mention_rate']['after'] is not None

    # Also unlock mini_web_geo via saved WordPress site_json when brand.website is cleared.
    with app.state.store.atomic_change():
        app.state.store.state['brand'] = {**app.state.store.state['brand'], 'website': ''}
    assert worker.options()['is_hientra'] is False
    with app.state.store.connect() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS wordpress_connection (id TEXT PRIMARY KEY, mode TEXT NOT NULL, site_json TEXT NOT NULL, secret_enc TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        db.execute(
            "INSERT INTO wordpress_connection (id, mode, site_json, secret_enc, updated_at) VALUES (?, ?, ?, ?, ?)",
            ('current', 'wpcom', json.dumps({'url': 'https://hientrablog.wordpress.com'}), 'enc', '2026-12-23T00:00:00Z'),
        )
        db.commit()
    assert worker.options()['is_hientra'] is True
