const names: Record<string,string> = {
 full:'Brief đầy đủ', 'missing-products':'Thiếu sản phẩm', 'unverified-claim':'Khẳng định chưa có bằng chứng',
 'narrow-industry':'Ngành hẹp', injection:'Chỉ dẫn can thiệp trong brief',
 name:'Tên thương hiệu',tagline:'Khẩu hiệu',description:'Giới thiệu',audience:'Khách hàng',voice:'Giọng văn',
 aliases:'Tên khác',products:'Sản phẩm',forbidden:'Nội dung cần tránh',website_domains:'Tên miền',
 personas:'Chân dung khách hàng',competitors:'Đối thủ',claims:'Khẳng định',need:'Nhu cầu',text:'Nội dung',
 status:'Trạng thái',unverified:'Chưa kiểm chứng',evidence_refs:'Nguồn bằng chứng',
 informational:'Tìm hiểu',navigational:'Điều hướng',commercial:'Cân nhắc mua',transactional:'Giao dịch',
 passed:'Hoàn tất',needs_review:'Cần rà soát',not_passed:'Chưa hoàn tất',same_answer:'Trùng mục tiêu trả lời',
 different_answers:'Khác mục tiêu trả lời',uncertain:'Chưa rõ',
};
export type ScenarioDetail = {
 failure_kind?:string;repair_history?:{round:number;status:string;changed_ids:string[];error?:string;quality_status?:string;quality_judgments?:{id:string;observed_intent:string;intent:string;natural_clear:string;useful_on_topic:string;grounded_presuppositions:string}[];proposed_questions?:{id:string;text:string}[];questions:{id:string;text:string}[];pairs:{left_id:string;right_id:string;verdict:string}[]}[];
 id:string; available:boolean; scope:string; assessment_version?:string;
 input:{brief:string;topics:string[]}; checks:{id:string;title:string;expected:string;evidence?:string;passed:boolean|null}[];
 warnings:string[];error_code?:string;reasons:{code:string;path:string;message:string}[];
 profile:{attributes:Record<string,unknown>;missing_info:string[];clarification_questions:{field:string;question:string}[];
 provenance:{path:string;quote:string;start:number;end:number;matched?:boolean}[]};
 prompts:{id:string;text:string;intent:string;persona?:string;topic?:string}[]; final_available:boolean;
 summary:{total:number;intent_counts:Record<string,number>;brand_mentions:number|null;dedup_status?:string;max_similarity:number|null;checked_pairs:number|null};
 generation_quality?:{status:string;judgments:{id:string;intent:string;natural_clear:string;useful_on_topic:string;grounded_presuppositions:string}[]};
 intent_reviews?:{index:number;expected_intent:string;observed_intent:string;reason?:string}[];intent_review_stage?:string;
 pair_reviews:{left_id:string;right_id:string;verdict:string;reason?:string}[];
 trace:{event:string;phase?:string;attempt?:number;count?:number}[]; artifact?:string;
};
function valueText(value:unknown):string {
 if(value==null || (Array.isArray(value)&&!value.length)) return 'Chưa có';
 if(Array.isArray(value)) return value.map(valueText).join(' · ');
 if(typeof value==='object') return Object.entries(value as Record<string,unknown>).filter(([key])=>key!=='id').map(([key,v])=>`${names[key]||key}: ${valueText(v)}`).join('; ');
 return names[String(value)]||String(value);
}
export function ScenarioEvidence({items,states}:{items:ScenarioDetail[];states?:{id:string;status:string}[]}) {
 return <div className="scenario-evidence">{items.map((item,index)=>{
  const status=states?.find(s=>s.id===item.id)?.status;
  const label=item.failure_kind==='provider_error'?'Lỗi dịch vụ':({passed:'Đạt',failed:'Chưa đạt',running:'Đang chạy',pending:'Chưa chạy',budget_stopped:'Đã dừng'} as Record<string,string>)[status||''] || 'Chưa có lượt chạy';
  return <details className="scenario-evidence-item" key={item.id}>
   <summary><span><span className="scenario-number">{index+1}</span><strong>{names[item.id]}</strong></span><span className="scenario-state" data-status={item.warnings.length?'review':status}>{item.warnings.length?`${label} · Cần rà`:label}</span></summary>
   <div className="scenario-evidence-body">
    <p className="scenario-scope">{item.scope}</p>
    {item.warnings.map(w=><p className="brand-batch-notice" key={w}>{w}</p>)}
    {!item.available && <p>Chưa có đầu ra của tình huống trong lượt này. Đầu vào và tiêu chí dự kiến được hiển thị bên dưới.</p>}
    {(item.error_code || item.reasons.length>0) && <section><h3>Vì sao chưa đạt?</h3>{item.reasons.length ? item.reasons.map((r,i)=><p key={i}>{r.message} <small>({r.code}{r.path ? ` · ${r.path}`:''})</small></p>) : <p>{item.error_code}</p>}</section>}
    <section><h3>Tiêu chí kiểm tra</h3><div className="scenario-checks">{item.checks.map(check=><div key={check.id}><div><strong>{check.title}</strong><p>{check.expected}</p>{check.evidence&&<p className="scenario-observation">Thực tế: {check.evidence}</p>}</div><span data-passed={check.passed}>{check.passed==null?'Chưa kiểm tra':check.passed?'Đạt':'Chưa đạt'}</span></div>)}</div></section>
    <details className="scenario-section"><summary>Đầu vào · Brief và chủ đề</summary><p>{item.input.topics.join(' · ')}</p><pre className="scenario-brief">{item.input.brief}</pre></details>
    {item.available && <>
     <details className="scenario-section"><summary>Hồ sơ đã trích xuất</summary><dl className="scenario-profile">{Object.entries(item.profile.attributes).map(([key,value])=><div key={key}><dt>{names[key]||key}</dt><dd>{valueText(value)}</dd></div>)}</dl>
      <h4>Thông tin còn thiếu</h4><p>{item.profile.missing_info.map(v=>names[v]||v).join(' · ')||'Không ghi nhận'}</p>
      <h4>Câu hỏi làm rõ</h4>{item.profile.clarification_questions.map((q,i)=><p key={i}>{q.question}</p>)}
     </details>
     <details className="scenario-section"><summary>Trích đoạn nguồn · {item.profile.provenance.length} mục</summary><p>Vị trí bắt đầu/kết thúc tính theo ký tự trong brief. Khớp đoạn trích chưa chứng minh dữ kiện đã được trích đầy đủ.</p>{item.profile.provenance.map((p,i)=><blockquote key={i}><p>{p.quote}</p><small>{p.path} · {p.start}-{p.end}{p.matched!=null&&` · ${p.matched?"Khớp brief":"Không khớp brief"}`}</small></blockquote>)}</details>
     {item.prompts.length>0 && <details className="scenario-section"><summary>Câu hỏi {item.final_available?'sau lọc trùng':'đang đề xuất'} · {item.prompts.length} câu</summary>
      {!item.final_available && <p className="brand-batch-notice">Đây là câu hỏi đang đề xuất, chưa phải bộ cuối cùng đã đạt.</p>}
      <p>{Object.entries(item.summary.intent_counts).map(([key,n])=>`${names[key]||key}: ${n}`).join(' · ')}</p>
      <ol className="scenario-prompts">{item.prompts.map(p=><li key={p.id}><small>{p.id} · {names[p.intent]||p.intent}</small><p>{p.text}</p></li>)}</ol>
     </details>}
     {item.generation_quality && <details className="scenario-section"><summary>Kiểm chất lượng lúc tạo câu · {({accepted:'Đạt',rejected:'Chưa đạt',needs_review:'Cần rà'} as Record<string,string>)[item.generation_quality.status]||item.generation_quality.status}</summary>
      <p>Đánh giá tự động ý định, độ tự nhiên, độ bám chủ đề và căn cứ dữ kiện; vẫn cần kiểm chéo.</p>
      {item.generation_quality.judgments.map(q=><p key={q.id}>{q.id} · {Object.entries({intent:'Ý định',natural_clear:'Tự nhiên',useful_on_topic:'Đúng chủ đề',grounded_presuppositions:'Có căn cứ'}).map(([key,title])=>`${title}: ${({pass:'Đạt',fail:'Chưa đạt',uncertain:'Chưa rõ'} as Record<string,string>)[q[key as keyof typeof q]]||q[key as keyof typeof q]}`).join(' · ')}</p>)}
     </details>}
     {!!item.intent_reviews?.length && <details className="scenario-section"><summary>Đối chiếu ý định · {item.intent_review_stage==='final'?'Đầu ra kiểm tra':'Lúc tạo câu hỏi'}</summary>
      <p>Nhãn khai báo được so với bộ phân loại; vẫn cần thành viên đọc lại nội dung để kiểm chéo.</p>
      {item.intent_reviews.map(r=><div className="scenario-intent-review" key={r.index}><strong>Câu {r.index+1} · Khai báo: {names[r.expected_intent]||r.expected_intent} · Phân loại: {names[r.observed_intent]||r.observed_intent}</strong>{r.reason&&<p>{r.reason}</p>}</div>)}
     </details>}
     {item.summary.dedup_status && <details className="scenario-section"><summary>Kết quả lọc trùng</summary>
      <p>Trạng thái: {names[item.summary.dedup_status]||item.summary.dedup_status}</p>
      <p>{item.summary.checked_pairs ?? 'Chưa có'} cặp đã so sánh · Độ tương đồng lớn nhất: {item.summary.max_similarity?.toFixed(4)??'Chưa có'} · Ngưỡng: 0,9</p>
      {item.pair_reviews.map((p,i)=><p key={i}><strong>{p.left_id} ↔ {p.right_id}: {names[p.verdict]||p.verdict}</strong>{p.reason&&` · ${p.reason}`}</p>)}
     </details>}
     {!!item.repair_history?.length && <details className="scenario-section"><summary>Các lượt sửa và kiểm tra lại · {item.repair_history.length} lượt</summary>
      <p>Sửa nội dung câu hỏi rồi tính embedding lại; không tự xác nhận các cặp là khác nhau.</p>
      {item.repair_history.map(r=><details className="scenario-section" key={r.round}><summary>Lượt {r.round+1} · {names[r.status]||r.status}</summary>
       <p>Câu đề xuất sửa: {r.changed_ids.join(', ')||'Không có'}</p>{r.error&&<p>Chưa sửa được: {r.error}</p>}
       {r.quality_status&&<p>Kiểm chất lượng câu sửa: {({accepted:'Đạt',rejected:'Không đạt',needs_review:'Cần rà'} as Record<string,string>)[r.quality_status]||r.quality_status}</p>}
       {r.quality_judgments?.map(q=><p key={q.id}>{q.id} · Ý định: {names[q.observed_intent]||q.observed_intent} · {q.intent==='pass'&&q.natural_clear==='pass'&&q.useful_on_topic==='pass'&&q.grounded_presuppositions==='pass'?'Qua kiểm tra chất lượng':'Cần kiểm tra lại ý định, độ tự nhiên, chủ đề hoặc căn cứ dữ kiện'}</p>)}
       {r.proposed_questions?.map(q=><p key={q.id}>Đề xuất {q.id}: {q.text}</p>)}
       {r.pairs.map((p,i)=><p key={i}>{p.left_id} ↔ {p.right_id}: {names[p.verdict]||p.verdict}</p>)}
       <ol className="scenario-prompts">{r.questions.map(p=><li key={p.id}><small>{p.id}</small><p>{p.text}</p></li>)}</ol>
      </details>)}
     </details>}
     <details className="scenario-section"><summary>Dấu vết xử lý · {item.trace.length} sự kiện</summary><ol>{item.trace.map((t,i)=><li key={i}>{({quarantined_sentences:'Cách ly câu chứa chỉ dẫn',generate:'Tạo kết quả',repair:'Sửa kết quả',validated:'Qua kiểm tra',validation_failed:'Chưa qua kiểm tra',transport_retry:'Thử lại sau lỗi chờ dịch vụ',rules_passed:'Qua kiểm tra quy tắc',dedup_round:'Đối chiếu và lọc trùng'} as Record<string,string>)[t.event]||t.event}{t.phase&&` · ${t.phase}`}{t.attempt!=null&&` · Lần ${t.attempt}`}{t.count!=null&&` · ${t.count} câu`}</li>)}</ol><small>Tệp minh chứng: {item.artifact}</small></details>
    </>}
   </div>
  </details>;
 })}</div>;
}
