import { useEffect, useMemo, useRef, useState } from 'react';
import { api, post } from '../api';
import type { BrandProfile } from '../features/brand-brief/types';
import type { PromptSet, PromptResult, SemanticDedupResult } from '../features/prompt-generation/types';
import PromptGenerationPanel from '../features/prompt-generation/PromptGenerationPanel';

type Input = {key:string; brand:BrandProfile; prompt_set:PromptSet; origin:string};
type Run = {id:string; input_key:string; input:Input; status:string; origin:string; result:SemanticDedupResult|null};
type Config = {configured:boolean; chat_configured:boolean; embedding_model:string; chat_model:string|null};
const unused = async ():Promise<never> => { throw new Error('Chỉ xem tập đã nhập.'); };
const states:Record<string,string> = {pending:'Đang xử lý',passed:'Đạt quy tắc',not_passed:'Không đạt',needs_review:'Cần người review',failed:'Lỗi'};

export default function PromptDedup({readOnly}:{readOnly:boolean}) {
  const [inputs,setInputs]=useState<Input[]>([]), [runs,setRuns]=useState<Run[]>([]);
  const [config,setConfig]=useState<Config|null>(null), [selected,setSelected]=useState('');
  const [brand,setBrand]=useState(''), [prompts,setPrompts]=useState('');
  const [origin,setOrigin]=useState('user_supplied'), [budget,setBudget]=useState(0);
  const [confirmed,setConfirmed]=useState(false), [busy,setBusy]=useState(false), [error,setError]=useState('');
  const guard=useRef(false);
  async function refresh() {
    const [i,r,c]=await Promise.all([api<Input[]>('/b04/inputs'),api<Run[]>('/b04/runs'),api<Config>('/b04/config')]);
    setInputs(i);setRuns(r);setConfig(c);
  }
  useEffect(()=>{void refresh().catch(e=>setError(e.message));},[]);
  useEffect(()=>{if(!runs.some(r=>r.status==='pending'))return;const timer=setInterval(()=>{void refresh().catch(e=>setError(e.message));},3000);return()=>clearInterval(timer);},[runs]);
  const input=inputs.find(i=>i.key===selected);
  const run=runs.find(r=>r.input_key===selected);
  const display=useMemo<PromptResult|undefined>(()=>input ? ({prompt_set:input.prompt_set,
    origin:input.origin==='authored_fixture'||input.origin==='fixture'?'fixture':'provider',attempts:0,repairs:0,
    report:{passed:true,issues:[],semantic_quality:'not_evaluated',semantic_dedup:'not_run'}}) : undefined,[input]);
  async function perform(action:()=>Promise<void>) {
    if(guard.current)return;guard.current=true;setBusy(true);setError('');
    try{await action();await refresh();}catch(e){setError(e instanceof Error?e.message:'Không xử lý được.');}
    finally{guard.current=false;setBusy(false);}
  }
  return <section className="prompt-generation" aria-busy={busy}>
    <h1 className="sr-only">Lọc trùng prompt B04</h1>
    <p>Nhập BrandProfile và PromptSet B01. Không tự chuyển brand demo của workspace thành dữ liệu B01.</p>
    {!readOnly && <details><summary>Nhập JSON và kiểm tra phía server</summary>
      <label>BrandProfile<textarea rows={5} value={brand} onChange={e=>setBrand(e.target.value)} disabled={busy}/></label>
      <label>PromptSet<textarea rows={5} value={prompts} onChange={e=>setPrompts(e.target.value)} disabled={busy}/></label>
      <label>Nguồn đầu vào<select value={origin} onChange={e=>setOrigin(e.target.value)} disabled={busy}><option value="user_supplied">Người dùng cung cấp</option><option value="authored_fixture">Fixture viết sẵn</option></select></label>
      <button className="button" disabled={busy} onClick={()=>void perform(async()=>{const saved=await post<Input>('/b04/inputs',{brand:JSON.parse(brand),prompt_set:JSON.parse(prompts),origin});setSelected(saved.key);})}>Kiểm tra và lưu phiên bản</button>
    </details>}
    <label>Tập / phiên bản<select disabled={busy} value={selected} onChange={e=>{setSelected(e.target.value);setConfirmed(false);}}><option value="">Chọn tập đã lưu</option>{inputs.map(i=><option key={i.key} value={i.key}>{i.prompt_set.id} · v{i.prompt_set.version} · {i.origin}</option>)}</select></label>
    <p>Embedding: {config?.embedding_model??'—'} · Chat/review: {config?.chat_model??'chưa cấu hình'} · Loại cosine ≥0.9.</p>
    <label>Vòng bổ sung<select value={budget} disabled={busy||readOnly} onChange={e=>{setBudget(Number(e.target.value));setConfirmed(false);}}>{[0,1,2].map(n=><option key={n} value={n}>{n}</option>)}</select></label>
    <p>Tối đa {budget} lượt sinh + {budget} lượt review, mỗi call chat tối đa 3 HTTP attempts; tối đa {2*(budget+1)} POST embedding, không retry. Review ≤4.000 token/call; sinh ≤12.000 token/call. Timeout embedding 60s/pha, chat 120s/pha. Review tự động không chứng nhận chất lượng; tập đầu vào chưa được review toàn diện.</p>
    {!readOnly && <><label><input type="checkbox" checked={confirmed} disabled={busy} onChange={e=>setConfirmed(e.target.checked)}/> Tôi đồng ý gửi câu hỏi/thuộc tính cần thiết tới Upstage để chạy thật.</label>
      <button className="button button-primary" disabled={busy||!input||!confirmed||!config?.configured||(budget>0&&!config.chat_configured)||run?.status==='pending'} onClick={()=>void perform(async()=>{await post('/b04/runs',{input_key:selected,request_id:crypto.randomUUID(),max_refills:budget,confirm_provider:true});})}>{busy?'Đang xử lý…':'Bắt đầu B04'}</button></>}
    <p role="status">{busy?'Đang xử lý…':run?`${states[run.status]||run.status} · ${run.origin}`:input?'Chưa chạy B04':'Chưa chọn tập prompt'}</p>
    {error&&<p role="alert">{error}</p>}
    {input&&display&&<PromptGenerationPanel key={input.key} brand={input.brand} generate={unused} mode={display.origin} suppliedResult={display} suppliedDedup={run?.result}/>}
    <details><summary>Lịch sử bất biến ({runs.length})</summary>{runs.map(r=><div key={r.id}><button className="button" onClick={()=>setSelected(r.input_key)}>{r.id} · {states[r.status]||r.status}</button><details><summary>Báo cáo JSON</summary><pre>{JSON.stringify(r,null,2)}</pre></details></div>)}</details>
  </section>;
}
