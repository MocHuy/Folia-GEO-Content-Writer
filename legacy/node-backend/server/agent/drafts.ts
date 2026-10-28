import { objectSchema, str, strings, validateJson } from './schema.ts';
import type { AgentArticle, Section, Source } from './types.ts';

export const outlineSchema=objectSchema({sections:{type:'array',minItems:3,maxItems:15,items:objectSchema({heading:str,points:strings,format:{type:'string',enum:['paragraph','list','steps','table']}})},faq:strings});
const section=objectSchema({heading:str,paragraphs:{type:'array',items:objectSchema({text:str,sourceIds:strings})},list:strings,table:{type:'array',items:strings},sourceIds:strings});
export const draftSchema=objectSchema({excerpt:str,sections:{type:'array',minItems:3,maxItems:15,items:section}});
export const normalizedDraftSchema=objectSchema({excerpt:{type:'string'},sections:{type:'array',minItems:1,maxItems:20,items:objectSchema({heading:str,paragraphs:strings,list:strings,table:{type:'array',items:strings}})}});
export function ensureDraft(data:unknown):void {validateJson(normalizedDraftSchema,data,'Bản thảo');}
interface RawDraft {excerpt:string;sections:{heading:string;paragraphs:{text:string;sourceIds:string[]}[];list:string[];table:string[][];sourceIds:string[]}[]}
export function materializeDraft(input:unknown,sources:Pick<Source,'id'>[]) {
  const data=validateJson<RawDraft>(draftSchema,input,'Writer');
  const refs=(ids:string[])=>[...new Set(ids)].map(id=>{
    const index=sources.findIndex(source=>source.id===id);
    if(index<0)throw new Error('Writer chọn sourceId không tồn tại.');
    return `[${index+1}]`;
  }).join(' ');
  const sections=data.sections.map(section=>{
    const sectionRefs=refs(section.sourceIds);
    return {heading:section.heading,paragraphs:section.paragraphs.map(paragraph=>`${paragraph.text.replace(/\[\d+\]/g,'').trim()} ${refs(paragraph.sourceIds)}`.trim()),list:section.list.map(item=>`${item} ${sectionRefs}`.trim()),table:section.table.map((row,r)=>r===0?row.map((cell,c)=>c===0?`${cell} ${sectionRefs}`.trim():cell):row)};
  });
  const draft={excerpt:data.excerpt,sections};ensureDraft(draft);return draft;
}
export function wordCount(sections:Section[]):number {
  return sections.map(section=>[section.heading,...section.paragraphs,...section.list||[],...(section.table||[]).flat()].join(' ')).join(' ').trim().split(/\s+/).filter(Boolean).length;
}
export function draftIssues(article:AgentArticle):string[] {
  const body=[article.title,article.excerpt,...article.content.flatMap(section=>[section.heading,...section.paragraphs,...section.list||[],...(section.table||[]).flat()])].join(' ');
  const issues:string[]=[];
  for(const word of (article.brandSnapshot?.forbidden||'').split(',').map(value=>value.trim()).filter(Boolean))if(body.toLowerCase().includes(word.toLowerCase()))issues.push(`Có từ/khẳng định bị cấm: ${word}.`);
  for(const match of body.matchAll(/\[(\d+)\]/g))if(Number(match[1])<1||Number(match[1])>article.sourceIds.length)issues.push(`Trích dẫn [${match[1]}] không có nguồn.`);
  if(!/\[\d+\]/.test(body))issues.push('Bài chưa có trích dẫn nguồn.');
  if((article.wordCount||0)<800||(article.wordCount||0)>2000)issues.push(`Bài có ${article.wordCount} từ; mục tiêu bản nháp là 800–2.000 từ.`);
  if(!article.content.some(section=>section.table?.length))issues.push('Bài chưa có bảng tóm tắt.');
  return [...new Set(issues)];
}
