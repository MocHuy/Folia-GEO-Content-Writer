import { normalize, tokens } from './retrieval.ts';
import { inspectText } from './security.ts';
import { cleanText } from './content.ts';
import type { Chunk, Verdict } from './types.ts';

const text=(value:string)=>normalize(cleanText(value)).replace(/[^a-z0-9%]+/g,' ').trim();
const numbers=(value:string)=>(cleanText(value).match(/\d+(?:[.,]\d+)*(?:\s*(?:%|kg|g|ml|°C|đồng|₫))?/gi)||[]).map(value=>normalize(value).replace(/[.,\s]/g,''));
const negated=(value:string)=>/\b(khong|chua|never|not|no)\b/.test(text(value));

export function assessEvidence(claim:string,evidence:Pick<Chunk,'quote'>[]):{verdict:Verdict;eligible:boolean;reason:string} {
  const safe=evidence.filter(item=>!inspectText(item.quote).suspicious);
  if(!safe.length)return {verdict:'unverifiable',eligible:false,reason:'Không có bằng chứng an toàn để đánh giá.'};
  const claimText=text(claim);
  const query=[...new Set(tokens(claim))];
  const ranked=safe.map(item=>{
    const words=new Set(tokens(item.quote));
    const overlap=query.filter(word=>words.has(word)).length/Math.max(query.length,1);
    return {quote:item.quote,overlap};
  }).sort((a,b)=>b.overlap-a.overlap);
  const best=ranked[0];
  const quoteText=text(best.quote);
  const claimNumbers=numbers(claim);
  // Keep quantities tied to the best individual evidence segment. Pooling numbers
  // across unrelated sources can make a wrong product/quantity appear supported.
  const quoteNumbers=numbers(best.quote);
  const numericMatch=claimNumbers.every(value=>quoteNumbers.includes(value));
  const lexicalMatch=best.overlap>=0.65&&query.length>=2;
  const polarityMismatch=negated(claim)!==negated(best.quote);
  if(lexicalMatch&&((claimNumbers.length>0&&quoteNumbers.length>0&&!numericMatch)||polarityMismatch))return {verdict:'contradicted',eligible:false,reason:'Bằng chứng khác con số/đơn vị hoặc phủ định của khẳng định.'};
  if(query.length>=2&&quoteText.includes(claimText)&&numericMatch)return {verdict:'supported',eligible:true,reason:'Khẳng định xuất hiện nguyên văn trong bằng chứng.'};
  const eligible=lexicalMatch&&numericMatch&&!polarityMismatch;
  return {verdict:'unverifiable',eligible,reason:eligible?'Cần đánh giá entailment ngữ nghĩa; overlap không tự chứng minh dữ kiện đúng.':'Bằng chứng không hỗ trợ đủ nội dung, thực thể hoặc số liệu của khẳng định.'};
}

export function adjudicate(claim:string,evidence:Chunk[],model:{verdict:Verdict;checks:{subject:boolean;predicate:boolean;quantity:boolean;scope:boolean};explanation:string}) {
  const guard=assessEvidence(claim,evidence);
  if(guard.verdict==='contradicted')return {verdict:'contradicted' as Verdict,reason:guard.reason};
  if(model.verdict==='supported'&&(!evidence.length||!guard.eligible||!Object.values(model.checks).every(Boolean)))return {verdict:'unverifiable' as Verdict,reason:guard.reason};
  if(model.verdict==='contradicted'&&(!evidence.length||!guard.eligible))return {verdict:'unverifiable' as Verdict,reason:'Kết luận mâu thuẫn chưa được bằng chứng hỗ trợ.'};
  return {verdict:model.verdict,reason:model.explanation};
}
