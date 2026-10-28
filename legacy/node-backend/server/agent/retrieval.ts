import { createHash } from 'node:crypto';
import { inspectText, sourceData, assertReadTool } from './security.ts';
import type { SourceInput, Source, Chunk, Retrieval, Brand } from './types.ts';

export const digest=(value:unknown)=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
export const normalize=(value:string)=>value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/[đĐ]/g,'d').toLowerCase();
const stop=new Set(['la','va','cua','cho','cac','mot','nhung','duoc','trong','voi','o','tai','the','nao','thi','de','khi','ban','minh','co','hay','tu','ve','nhu']);
export const tokens=(value:string)=>normalize(value).match(/[a-z0-9]+/g)?.filter(word=>!stop.has(word))||[];

export function snapshotSource(input:SourceInput):Source {
  const source=sourceData(input);
  const snapshotId=`sha256:${digest({id:source.id,url:source.originalUrl,content:source.content})}`;
  const chunks:Chunk[]=[];
  // Match sentence boundaries without splitting decimal prices or silently losing text.
  let start=0;
  const segments=source.content.match(/[^\n]+/g)||[];
  for(const paragraph of segments) {
    const offset=source.content.indexOf(paragraph,start); start=offset+paragraph.length;
    const pieces=paragraph.split(/(?<=[.!?])\s+/);
    let cursor=offset;
    for(const piece of pieces) {
      const at=source.content.indexOf(piece,cursor); cursor=at+piece.length;
      if(!piece.trim()) continue;
      chunks.push({id:`${snapshotId}:c${chunks.length+1}`,sourceId:source.id,snapshotId,originalUrl:source.originalUrl??null,quote:piece,start:at,end:at+piece.length,metadata:{title:source.title,domain:source.domain||'local',fetchedAt:source.fetchedAt||source.updatedAt||null,publishedAt:source.publishedAt||null,origin:source.origin||'self-authored-fixture',license:source.license||null},security:inspectText(piece)});
    }
  }
  return {...source,originalUrl:source.originalUrl??null,snapshotId,chunks,security:inspectText(source.content),origin:source.origin||'self-authored-fixture'};
}

export function prepareCorpus(inputs:SourceInput[],brand?:Brand):Source[] {
  return inputs.map(input=>{
    const source=sourceData(input);
    if(brand&&source.id==='brand-profile') source.content=`${brand.name} là thương hiệu hư cấu dùng cho đồ án SE373. ${brand.description}`;
    if(brand&&source.id==='product-catalog') source.content=brand.products.map(product=>`${product.name}: ${product.detail}; ${product.price}.`).join(' ');
    // Brand voice is a trusted workflow input; do not rewrite the external source with it.
    return snapshotSource(source);
  });
}

export function retrieve(inputs:SourceInput[],query:string,options:{topK?:number;maxSources?:number;brand?:Brand}={}):Retrieval {
  const corpus=prepareCorpus(inputs,options.brand);
  const chunks=corpus.flatMap(source=>source.chunks);
  const allowed=chunks.filter(chunk=>!chunk.security.suspicious);
  const queryTokens=[...new Set(tokens(query))];
  const docs=allowed.map(chunk=>tokens(chunk.metadata.title+' '+chunk.quote));
  const average=docs.reduce((sum,words)=>sum+words.length,0)/Math.max(docs.length,1);
  const ranked=allowed.map((chunk,index)=>{
    const words=docs[index];
    let score=0;
    for(const term of queryTokens) {
      const tf=words.filter(word=>word===term).length;
      if(!tf)continue;
      const df=docs.filter(doc=>doc.includes(term)).length;
      const idf=Math.log(1+(docs.length-df+0.5)/(df+0.5));
      score+=idf*tf*2.2/(tf+1.2*(0.25+0.75*words.length/Math.max(average,1)));
    }
    return {...chunk,score};
  }).filter(chunk=>chunk.score>0).sort((a,b)=>b.score-a.score||a.id.localeCompare(b.id));
  const selected:typeof ranked=[]; const sourceIds=new Set<string>();
  for(const chunk of ranked) {
    if(!sourceIds.has(chunk.sourceId)&&sourceIds.size>=(options.maxSources??4))continue;
    sourceIds.add(chunk.sourceId);selected.push(chunk);
    if(selected.length>=(options.topK??12))break;
  }
  // Only retrieved chunks cross into model context, never the rest of a source page.
  const sources=[...sourceIds].map(id=>{
    const source=corpus.find(item=>item.id===id)!;
    const chosen=selected.filter(chunk=>chunk.sourceId===id);
    return {...source,content:chosen.map(chunk=>chunk.quote).join('\n'),chunks:chosen};
  });
  return {query,method:'keyword-bm25',sources,chunks:selected,totalCandidates:chunks.length,excludedChunks:chunks.length-allowed.length};
}

export function createResearchTools(inputs:SourceInput[]) {
  return Object.freeze({invoke(name:string,args:{query?:string;id?:string}){
    assertReadTool(name);
    if(name==='kb_search')return retrieve(inputs,args.query||'');
    return prepareCorpus(inputs).flatMap(source=>source.chunks).find(chunk=>chunk.id===args.id&&!chunk.security.suspicious)||null;
  }});
}
