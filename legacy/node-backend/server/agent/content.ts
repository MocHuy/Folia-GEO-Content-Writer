import { randomUUID } from 'node:crypto';
import { digest } from './retrieval.ts';
import type { AgentArticle, Claim, ContentUnit, Source, Verification } from './types.ts';

export const POLICY_VERSION='grounding-v2';
export const cleanText=(text:string)=>text.replace(/\[\d+\]/g,'').replace(/\s+/g,' ').trim();
export function contentHash(article:Pick<AgentArticle,'title'|'excerpt'|'content'|'aiDisclosure'|'keyword'|'intent'>) {
  return digest({title:article.title,excerpt:article.excerpt||'',keyword:article.keyword||'',intent:article.intent||'',aiDisclosure:!!article.aiDisclosure,content:article.content.map(section=>({heading:section.heading,paragraphs:section.paragraphs,list:section.list||[],table:section.table||[]}))});
}
export const evidenceHash=(sources:Source[]=[])=>digest(sources.map(source=>({id:source.id,snapshotId:source.snapshotId,url:source.originalUrl,content:source.content,chunks:source.chunks})));

export function touchContent(article:AgentArticle) {
  const hash=contentHash(article);
  if(hash!==article.contentHash) {article.contentVersion=(article.contentVersion||0)+1;article.contentHash=hash;invalidateVerification(article);}
  return hash;
}
export function invalidateVerification(article:AgentArticle) {
  article.verification=null;article.approval=null;article.approvedAt=null;
}

export function enumerateUnits(article:Pick<AgentArticle,'title'|'excerpt'|'content'>):ContentUnit[] {
  const output:ContentUnit[]=[];
  function add(path:string,text:string,category:ContentUnit['category'],context=text) {
    if(!text.trim())return;
    output.push({id:`u:${digest({path,text,context}).slice(0,24)}`,path,text,context,category,numerical:/\d/.test(cleanText(text))});
  }
  function sentences(path:string,text:string,category:ContentUnit['category']) {
    const parts=text.split(/(?<=[.!?])\s+/);
    parts.forEach((part,i)=>add(`${path}.sentence.${i}`,part,category,text));
  }
  add('title',article.title,'title');
  sentences('excerpt',article.excerpt||'','excerpt');
  article.content.forEach((section,s)=>{
    add(`content.${s}.heading`,section.heading,'heading');
    section.paragraphs.forEach((value,p)=>sentences(`content.${s}.paragraphs.${p}`,value,'paragraph'));
    (section.list||[]).forEach((value,l)=>sentences(`content.${s}.list.${l}`,value,'list'));
    (section.table||[]).forEach((row,r)=>row.forEach((value,c)=>{
      const header=section.table?.[0]||[];
      const context=r===0?row.join(' | '):row.map((cell,i)=>`${header[i]||`Cột ${i+1}`}: ${cell}`).join('; ');
      add(`content.${s}.table.${r}.${c}`,value,'table',context);
    }));
  });
  return output;
}

export function beginVerification(article:AgentArticle):Verification {
  touchContent(article);
  const report:Verification={id:randomUUID(),policyVersion:POLICY_VERSION,mode:'ai',contentHash:contentHash(article),contentVersion:article.contentVersion!,evidenceHash:evidenceHash(article.evidenceSources),complete:false,phase:'extracting',units:enumerateUnits(article),classifications:{},claims:[]};
  article.verification=report;article.claims=[];return report;
}
export function stampDemoVerification(article:AgentArticle) {
  touchContent(article);
  const claims=article.claims.map(claim=>({...claim,checked:true}));
  const report:Verification={id:randomUUID(),policyVersion:POLICY_VERSION,mode:'demo-fixture',contentHash:contentHash(article),contentVersion:article.contentVersion!,evidenceHash:evidenceHash(article.evidenceSources),complete:true,phase:'complete',units:[],classifications:{},claims,checkedAt:new Date().toISOString()};
  article.verification=report;article.claims=claims;
}

export function verificationReasons(article:AgentArticle):string[] {
  const report=article.verification;
  if(!report)return ['Chưa có kiểm chứng gắn với phiên bản nội dung hiện tại.'];
  const reasons:string[]=[];
  if(report.policyVersion!==POLICY_VERSION)reasons.push('Báo cáo dùng chính sách kiểm chứng cũ; cần kiểm lại.');
  if(report.contentHash!==contentHash(article)||report.contentVersion!==article.contentVersion)reasons.push('Nội dung đã đổi sau khi kiểm chứng.');
  if(report.evidenceHash!==evidenceHash(article.evidenceSources))reasons.push('Nguồn bằng chứng đã đổi sau khi kiểm chứng.');
  if(article.engine==='ai') {
    if(report.mode!=='ai')reasons.push('Báo cáo dữ liệu mẫu không thể dùng cho bài AI.');
    const expected=enumerateUnits(article);
    if(expected.length!==report.units.length||expected.some((unit,i)=>unit.id!==report.units[i]?.id))reasons.push('Kế hoạch kiểm chứng không bao phủ nội dung hiện tại.');
    const missing=expected.filter(unit=>!report.classifications[unit.id]);
    if(missing.length)reasons.push(`Chưa kiểm đủ ${missing.length} đơn vị nội dung, gồm excerpt/heading/list/table.`);
    const planned=Object.values(report.classifications).flatMap(item=>item.claimIds);
    if(planned.some(id=>!report.claims.some(claim=>claim.id===id&&claim.checked)))reasons.push('Còn khẳng định quan trọng chưa được kiểm tra.');
  }
  if(!report.complete||report.phase!=='complete')reasons.push(report.uncheckedReason||'Chưa hoàn tất tất cả batch kiểm chứng.');
  if(!report.claims.length||report.claims.some(claim=>!claim.checked||claim.verdict!=='supported'))reasons.push('Còn khẳng định chưa đủ nguồn, mâu thuẫn hoặc chưa được kiểm chứng.');
  const visibleClaims=article.claims||[];
  if(report.claims.length!==visibleClaims.length||report.claims.some(claim=>{
    const visible=visibleClaims.find(item=>item.id===claim.id);
    return !visible||visible.text!==claim.text||visible.verdict!==claim.verdict||visible.checked!==claim.checked||visible.sourceId!==claim.sourceId||visible.quote!==claim.quote;
  }))reasons.push('Danh sách claim hiển thị không khớp báo cáo đã lưu.');
  const sources=article.evidenceSources||[];
  for(const claim of report.claims.filter(item=>item.verdict==='supported')) {
    const source=sources.find(item=>item.id===claim.sourceId);
    const evidenceIds=claim.evidenceIds||[];
    const chunks=source?.chunks||[];
    if(!source?.snapshotId||!evidenceIds.length||evidenceIds.some(id=>!chunks.some(chunk=>chunk.id===id&&!chunk.security.suspicious))) {
      reasons.push('Có khẳng định được đánh dấu hỗ trợ nhưng thiếu đoạn bằng chứng trong snapshot nguồn.');
      break;
    }
    const quotes=evidenceIds.map(id=>chunks.find(chunk=>chunk.id===id)!.quote);
    if(claim.quote!==quotes.join('\n')) {
      reasons.push('Quote claim không khớp chính xác với các đoạn bằng chứng đã lưu.');
      break;
    }
  }
  return [...new Set(reasons)];
}

export function approveCurrentVersion(article:AgentArticle,actor='local-editor') {
  const reasons=verificationReasons(article);if(reasons.length)throw new Error(reasons.join(' '));
  const report=article.verification!;
  article.approval={contentHash:contentHash(article),contentVersion:article.contentVersion!,verificationId:report.id,evidenceHash:report.evidenceHash,at:new Date().toISOString(),actor};
  article.approvedAt=article.approval.at;
}
export function approvalCurrent(article:AgentArticle) {
  const approval=article.approval;
  return !!approval&&approval.contentHash===contentHash(article)&&approval.contentVersion===article.contentVersion&&approval.verificationId===article.verification?.id&&approval.evidenceHash===evidenceHash(article.evidenceSources)&&verificationReasons(article).length===0;
}
export function claimId(unitId:string,text:string){return `claim:${digest({unitId,text}).slice(0,24)}`;}
export function unverifiedClaim(unit:ContentUnit,text=cleanText(unit.text)):Claim {
  return {id:claimId(unit.id,text),unitId:unit.id,text,importance:'important',verdict:'unverifiable',checked:false,sourceId:null,quote:'',evidenceIds:[]};
}
