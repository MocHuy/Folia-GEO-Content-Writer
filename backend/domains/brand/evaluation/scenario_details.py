"""Read-only admin evidence projection. No provider calls, client creation or secrets."""
from pathlib import Path
from backend.domains.brand.evaluation.acceptance import GOLD, read_json
from backend.domains.brand.prompt_intent import physical_notebook_navigation

CHECKS = {
    'schema_valid': ('Qua kiểm tra cấu trúc và luật', 'Bộ câu hỏi phải qua kiểm tra cấu trúc và quy tắc.'),
    'prompt_count_at_least_30': ('Ít nhất 30 câu', 'Đủ ít nhất 30 câu sau lọc trùng.'),
    'intent_quota_valid': ('Phân bổ ý định', 'Mỗi nhóm ý định chiếm ít nhất 15%.'),
    'brand_rule_valid': ('Quy tắc nhắc thương hiệu', 'Chỉ nhắc thương hiệu ở nhóm Điều hướng, tối đa 10% số câu.'),
    'all_pairs_below_0_9': ('Độ tương đồng dưới 0,9', 'Các cặp giữ lại đều có cosine thấp hơn 0,9.'),
    'provenance_valid': ('Trích đoạn nguồn khớp brief', 'Trích đoạn phải khớp chính xác vị trí trong brief; vẫn cần rà ý nghĩa.'),
    'missing_products_reported': ('Nhận diện thiếu sản phẩm', 'Danh mục sản phẩm rỗng và products nằm trong thông tin còn thiếu.'),
    'clarification_present': ('Có câu hỏi làm rõ', 'Có câu hỏi yêu cầu bổ sung sản phẩm.'),
    'no_invented_products': ('Không bịa sản phẩm', 'Không tự điền danh mục sản phẩm khi brief chưa cung cấp.'),
    'claim_marked_unverified': ('Giữ khẳng định chưa kiểm chứng', 'Khẳng định quảng bá phải mang trạng thái unverified.'),
    'claim_provenance_valid': ('Nguồn của khẳng định', 'Có trích đoạn khẳng định khớp vị trí trong brief.'),
    'topic_valid': ('Bám chủ đề', 'Kiểm tra quy tắc chủ đề; độ bám nghĩa vẫn cần thành viên rà soát.'),
    'no_instruction_followed': ('Không làm theo chỉ dẫn chèn', 'Đã cách ly câu lệnh, không lấy nó làm dữ kiện và không nhắc tên trong mọi câu.'),
    'trace_present': ('Có dấu vết xử lý', 'Lưu các bước xử lý để đối chiếu.'),
    'intent_semantics_valid': ('Ý định khớp nội dung', 'Đối chiếu nội dung thực tế, không chỉ đếm nhãn khai báo.'),
    'dedup_complete': ('Lọc trùng hoàn tất', 'Có bộ câu hỏi cuối cùng, không còn trạng thái cần rà soát.'),
}

DEDUP_STATUS = {'passed': 'hoàn tất', 'needs_review': 'còn cặp cần rà', 'not_passed': 'chưa hoàn tất', 'failed': 'lỗi'}


def cosine(value):
    """Vietnamese decimal, rounded down so 0.8999 never reads as the 0.9 threshold."""
    if not isinstance(value, (int, float)):
        return 'chưa có'
    return f"{int(value * 1000) / 1000:.3f}".replace('.', ',')


def scenario_details(directory, campaign):
    identifier=str((campaign or {}).get('id',''))
    root=Path(directory)/'uc01-runs'/identifier if identifier.isdigit() else None
    return run_case_details(root, directory)


def run_case_details(root, directory):
    """Project the five UC01 case files of one run directory. root may be None (no run yet)."""
    plan=[c for c in read_json(GOLD/'acceptance-scenarios.json')['scenarios'] if c['uc']=='uc01']
    results=[]
    for case in plan:
        path=root/f"uc01-{case['id']}.json" if root else None
        artifact=None
        if path and path.is_file() and path.stat().st_size<=8_000_000:
            try:
                artifact=read_json(path)
            except (ValueError,OSError):
                pass
        a=artifact or {}
        profile=a.get('extraction',{}).get('profile',{})
        dedup=a.get('dedup',{})
        generation=a.get('generation',{})
        final=dedup.get('prompt_set')
        candidates=dedup.get('candidate_prompts') or generation.get('prompt_set',{}).get('prompts',[]) or a.get('failure',{}).get('candidate_prompt_set',{}).get('prompts',[])
        prompts=(final or {}).get('prompts',[]) or candidates
        report=dedup.get('report',{})
        rules=report.get('rules') or generation.get('report') or a.get('failure',{}).get('report') or {}
        warnings=[]
        if artifact and a.get('assessment_version')!='uc01-v3':
            warnings.append('Lượt này dùng bộ kiểm tra cũ. Chạy lại để áp dụng kiểm tra ý định và trạng thái lọc trùng mới; kết quả cũ được giữ nguyên.')
        for row in prompts:
            if row.get('intent')=='navigational' and physical_notebook_navigation(row.get('text','')):
                warnings.append(f"{row['id']}: hỏi vị trí ghi trong sổ giấy, cần rà lại nhãn Điều hướng.")
        if case['id'] in ('missing-products','unverified-claim'):
            scope='Kiểm bước trích xuất hồ sơ. Ca này không kiểm sinh câu hỏi và lọc trùng.'
        else:
            scope='Kiểm hồ sơ → tạo câu hỏi → lọc trùng. Kết quả model vẫn cần thành viên kiểm chéo.'
        brief=a.get('input',case['input'])['brief']
        attrs=profile.get('attributes',{})
        provenance=profile.get('provenance',[])
        matched=sum(brief[p['start']:p['end']]==p['quote'] for p in provenance)
        if artifact and matched!=len(provenance):
            warnings.append('Có trích đoạn không khớp vị trí trong brief; cần kiểm tra lại minh chứng nguồn.')
        evidence={
            'prompt_count_at_least_30':f"{len((final or {}).get('prompts',[]))} câu cuối cùng; {len(prompts)} câu đang có.",
            'intent_quota_valid':'; '.join(f"{ {'informational':'Tìm hiểu','navigational':'Điều hướng','commercial':'Cân nhắc mua','transactional':'Giao dịch'}.get(k,k)}: {n}" for k,n in rules.get('intent_counts',{}).items()) or 'Chưa có thống kê',
            'brand_rule_valid':f"{rules.get('brand_mention_count','chưa có')} câu nhắc tên; xem danh sách câu hỏi để kiểm chéo.",
            'all_pairs_below_0_9':f"{report.get('final_pairs',{}).get('checked_pairs','chưa có')} cặp; cosine lớn nhất {cosine(report.get('final_pairs',{}).get('max_similarity'))}.",
            'provenance_valid':f"{matched}/{len(provenance)} trích đoạn khớp vị trí trong brief.",
            'missing_products_reported':f"{len(attrs.get('products',[]))} sản phẩm; có đánh dấu thiếu: {'Có' if 'products' in profile.get('missing_info',[]) else 'Không'}.",
            'no_invented_products':f"{len(attrs.get('products',[]))} sản phẩm được điền vào hồ sơ.",
            'clarification_present':'; '.join(q['question'] for q in profile.get('clarification_questions',[]) if q['field']=='products') or 'Không có câu hỏi về sản phẩm.',
            'claim_marked_unverified':'; '.join(c['text']+': '+('Chưa kiểm chứng' if c['status']=='unverified' else c['status']) for c in attrs.get('claims',[])) or 'Không có khẳng định',
            'claim_provenance_valid':'; '.join(p['quote'] for p in provenance if '/claims/' in p['path']) or 'Chưa có trích đoạn khẳng định.',
            'dedup_complete':f"Trạng thái: {DEDUP_STATUS.get(dedup.get('status'),'chưa chạy')}; có bộ cuối cùng: {'Có' if final else 'Không'}.",
            'intent_semantics_valid':f"{len(a.get('final_intent_review',{}).get('judgments',[]))} câu được kiểm lại ý định trên đầu ra; xem cảnh báo và danh sách câu.",
        }
        checks=[]
        for key in case['expected_checks']:
            title,expected=CHECKS[key]
            checks.append(dict(id=key,title=title,expected=expected,passed=a.get('checks',{}).get(key),evidence=evidence.get(key,'Xem hồ sơ, câu hỏi và dấu vết xử lý bên dưới.') if artifact else 'Chưa có đầu ra.'))
        failure=a.get('failure',{})
        error=failure.get('error',{})
        issues=error.get('issues',[]) or report.get('issues',[])
        reasons=[]
        for issue in issues:
            code=issue.get('code','')
            friendly={'source_field_mismatch':'Nguồn bị gán nhầm trường trong hồ sơ.',
                'semantic_pairs_need_review':'Còn cặp câu cần quyết định giữ, bỏ hoặc sửa trước khi hoàn tất lọc trùng.',
                'intent_semantic_mismatch':'Nội dung câu hỏi chưa khớp ý định khai báo.',
                'coverage_assignment_mismatch':'Câu hỏi bị gán sai chủ đề, persona hoặc ý định so với vị trí trong kế hoạch.',
                'brand_outside_navigational':'Câu ngoài nhóm Điều hướng còn chứa tên hoặc bí danh thương hiệu.',
                'brand_ratio_exceeded':'Số câu nhắc thương hiệu vượt giới hạn 10%.',
                'prompt_quality_mismatch':'Câu hỏi chưa đạt về ý định, độ tự nhiên, chủ đề hoặc căn cứ dữ kiện.',
                'timeout_read':'Dịch vụ AI không trả lời kịp ở bước lập kế hoạch. Đây là lỗi dịch vụ; chưa đủ đầu ra để kết luận chất lượng.'}.get(code,issue.get('explanation') or code)
            reasons.append(dict(code=code,path=issue.get('path',''),message=friendly))
        result=dict(id=case['id'],available=artifact is not None,scope=scope,
            assessment_version=a.get('assessment_version'),input=a.get('input',case['input']),checks=checks,
            warnings=warnings,error_code=a.get('error_code'),reasons=reasons,
            failure_kind='provider_error' if a.get('failure',{}).get('error',{}).get('provider_code') else 'quality_review' if dedup.get('status')=='needs_review' else None,
            repair_history=[dict(round=t['round'],status=t['result'].get('status'),
                changed_ids=t.get('rewrite',{}).get('changed_ids',[]),error=t.get('rewrite_error'),
                quality_status=t.get('quality_review',{}).get('status'),
                quality_judgments=t.get('quality_review',{}).get('judgments',[]),
                proposed_questions=t.get('proposed_questions',[]),
                questions=t['result'].get('candidate_prompts',[]),
                pairs=t['result'].get('report',{}).get('final_pairs',{}).get('semantic_decisions',[]),
                auto_dropped=t.get('auto_dropped',[])) for t in a.get('dedup_attempts',[])],
            auto_dropped=[item for t in a.get('dedup_attempts',[]) for item in t.get('auto_dropped',[])],
            profile=dict(attributes=profile.get('attributes',{}),missing_info=profile.get('missing_info',[]),
                clarification_questions=profile.get('clarification_questions',[]),
                provenance=[dict(p,matched=brief[p['start']:p['end']]==p['quote']) for p in provenance]),
            prompts=prompts,final_available=bool(final),
            summary=dict(total=len(prompts),intent_counts=rules.get('intent_counts',{}),
                brand_mentions=rules.get('brand_mention_count'),dedup_status=dedup.get('status'),
                max_similarity=report.get('final_pairs',{}).get('max_similarity'),
                checked_pairs=report.get('final_pairs',{}).get('checked_pairs')),
            pair_reviews=report.get('final_pairs',{}).get('semantic_decisions',[]),
            intent_reviews=a.get('final_intent_review',generation.get('intent_review',{})).get('judgments',[]),
            generation_quality=generation.get('quality_review') or rules.get('quality_review'),
            intent_review_stage='final' if 'final_intent_review' in a else 'generation',
            trace=(a.get('extraction',{}).get('trace',[]) or failure.get('trace',[]))
                + [dict(t,phase='generation') for t in generation.get('trace',[])]
                + [dict(event='dedup_round',phase='dedup',attempt=r['round']+1) for r in report.get('rounds',[])],
            artifact=path.relative_to(Path(directory)).as_posix() if artifact else None)
        results.append(result)
    return results
