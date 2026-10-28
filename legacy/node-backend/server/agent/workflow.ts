import { readFileSync } from 'node:fs';
import { randomUUID } from 'node:crypto';
import { retrieve } from './retrieval.ts';
import { DATA_POLICY } from './security.ts';
import { validateJson } from './schema.ts';
import { draftSchema, outlineSchema, materializeDraft, wordCount, draftIssues } from './drafts.ts';
import { advanceVerification } from './verification.ts';
import { beginVerification, contentHash, evidenceHash, touchContent } from './content.ts';
import type { AgentArticle, Brand, LlmClient, LlmInput, Outline, SourceInput } from './types.ts';

export {ensureDraft,materializeDraft,wordCount} from './drafts.ts';
export {evidenceBank,resolveEvidence,validateClaims} from './verification.ts';
export function researchSources(sources:SourceInput[],brand:Brand,topic='') {
  return retrieve(sources,topic,{brand}).sources;
}
function log(article:AgentArticle,node:string,message:string,kind='info') {
  article.trace.push({id:randomUUID(),at:new Date().toISOString(),node,message,kind});
}
function sourceContext(article:AgentArticle) {
  return (article.evidenceSources||[]).map((source,index)=>({citation:index+1,sourceId:source.id,originalUrl:source.originalUrl,snapshotId:source.snapshotId,origin:source.origin,chunks:source.chunks.map(chunk=>({id:chunk.id,text:chunk.quote,metadata:chunk.metadata}))}));
}

export async function advanceAiWorkflow(article:AgentArticle,state:{sources:SourceInput[]},baseClient:LlmClient):Promise<void> {
  const client=baseClient.forModel(article.model||baseClient.model);
  const brand=article.brandSnapshot;
  if(!brand)throw new Error('Thiếu brand snapshot cho workflow.');
  article.engine='ai';article.model=client.model;article.llmCalls||=[];
  const limit=article.maxRunCalls??24;
  if((article.runCallCount||0)>=limit) {
    if(article.content.length&&!article.verification)beginVerification(article);
    if(article.verification){article.verification.complete=false;article.verification.phase='incomplete';article.verification.uncheckedReason=`Chưa kiểm đủ: đã chạm giới hạn ${limit} lời gọi trong lượt này.`;}
    article.status='review';article.progress=100;
    log(article,'budget','Chạm giới hạn lời gọi; giữ toàn bộ claim chưa kiểm và khóa duyệt.','warning');return;
  }
  async function call(node:string,input:LlmInput) {
    const hash=contentHash(article);const sourceHash=evidenceHash(article.evidenceSources);
    article.runCallCount=(article.runCallCount||0)+1;
    log(article,node,`Gọi ${client.model} · JSON Schema · quyền tool read-only.`);
    const result=await client.json(input);
    if(hash!==contentHash(article)||sourceHash!==evidenceHash(article.evidenceSources))throw new Error('Nội dung/nguồn thay đổi trong lúc LLM đang chạy; không áp dụng kết quả cũ.');
    article.llmCalls!.push({node,model:result.model,...result.usage});
    const validated=validateJson(input.schema,result.data,node);
    log(article,node,`${result.model} trả JSON đã validate · ${result.usage.totalTokens} token · ${(result.usage.latencyMs/1000).toFixed(1)} giây.`);
    return validated;
  }
  if((article.stageIndex??-1)<0) {
    article.researchResult=retrieve(state.sources,`${article.title} ${article.keyword||''}`,{brand,topK:16,maxSources:4});
    article.evidenceSources=article.researchResult.sources;
    article.sourceIds=article.evidenceSources.map(source=>source.id);
    log(article,'kb-search',`BM25 theo chủ đề: ${article.sourceIds.length} nguồn / ${article.researchResult.chunks.length} đoạn; ${article.researchResult.excludedChunks} đoạn có dấu hiệu chỉ dẫn bị loại bằng kiểm tra nội dung. Không dùng nhãn đáp án.`);
    if(!article.sourceIds.length) {
      article.status='review';article.progress=100;article.validationIssues=['Không đủ nguồn liên quan cho chủ đề; không tạo bài bằng cách bịa nguồn.'];return;
    }
    article.skillContext=['brand-voice','geo-outline'].map(skill=>{
      log(article,'skill',`Nạp contract ${skill}.`);
      return readFileSync(new URL(`../../skills/${skill}/SKILL.md`,import.meta.url),'utf8');
    }).join('\n\n');
    // URLs are relative to server/agent/: skills lives two levels above.
    const raw=await call('outline',{system:`${DATA_POLICY}\nBạn lập dàn ý GEO tiếng Việt theo các contract tin cậy sau:\n${article.skillContext}`,user:JSON.stringify({topic:article.title,keyword:article.keyword,brand,untrustedSources:sourceContext(article),request:'Lập 5–7 mục, có bảng và FAQ ít nhất 4 câu; không thêm dữ kiện ngoài nguồn.'}),schema:outlineSchema,name:'geo_outline',maxTokens:1800});
    article.outline=raw as Outline;article.stageIndex=0;article.status='writing';article.progress=30;
  } else if(article.stageIndex===0) {
    const raw=await call('writer',{system:`${DATA_POLICY}\nBạn viết bài tiếng Việt theo brand kit. Không bịa số liệu, URL hay công dụng sức khỏe. SourceIds chỉ định vị nguồn, không chứng minh dữ kiện đúng. Mỗi paragraphs là {text,sourceIds}. Dùng ID nguồn được cung cấp, backend sẽ gắn citation. Thương hiệu hư cấu phải ghi đúng là mẫu.\nContract tin cậy:\n${article.skillContext||''}`,user:JSON.stringify({topic:article.title,keyword:article.keyword,brand,outline:article.outline,untrustedSources:sourceContext(article),feedback:article.review?{review:article.review,unresolved:article.claims.filter(claim=>claim.verdict!=='supported'),issues:article.validationIssues}:null,request:'Viết hoàn chỉnh 900–1.100 từ, mỗi mục mở bằng câu trả lời trực tiếp. Có bảng, FAQ 4 câu. Không dùng từ cấm. List/table không dùng để []. sourceIds của section áp cho bảng và list. Không viết số citation trong text.'}),schema:draftSchema,name:'geo_draft',maxTokens:6500});
    const draft=materializeDraft(raw,article.evidenceSources||[]);
    article.content=draft.sections;article.excerpt=draft.excerpt;article.aiDisclosure=true;
    article.wordCount=wordCount(draft.sections);touchContent(article);
    article.stageIndex=1;article.status='checking';article.progress=65;
  } else if(article.stageIndex===1) {
    await advanceVerification(article,call);
    const report=article.verification!;
    if(!report.complete) {
      const examined=Object.keys(report.classifications).length;
      article.progress=65+Math.floor(20*examined/Math.max(report.units.length,1));
      log(article,'coverage',`${examined}/${report.units.length} đơn vị đã phân loại; ${report.claims.filter(claim=>claim.checked).length}/${report.claims.length} claim đã kiểm.`);
      return;
    }
    article.validationIssues=draftIssues(article);
    const failed=report.claims.some(claim=>!claim.checked||claim.verdict!=='supported')||article.validationIssues.length;
    if(failed&&(article.revisionCount||0)<1&&(article.runCallCount||0)+2<limit) {
      article.revisionCount=1;article.stageIndex=0;article.status='writing';article.progress=50;
      // Preserve the report for Writer feedback until the revised text replaces it.
      log(article,'revise','Fact-checker yêu cầu sửa; báo cáo cũ gắn với hash cũ, không dùng để duyệt.','warning');
      article.approval=null;
    } else {
      article.stageIndex=2;article.status='review';article.progress=100;
      log(article,'approval',failed?'Đã kiểm đủ batch, còn khẳng định thiếu bằng chứng; khóa duyệt.':'Đã kiểm đủ các đơn vị/claim của phiên bản hiện tại; chờ người duyệt.',failed?'warning':'approval');
    }
  }
  article.updatedAt=new Date().toISOString();
}
