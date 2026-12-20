import {useEffect, useState} from 'react';
import {api} from '../../api';
import {useAdminData} from './useAdminData';
import './refresh-online.css';

type Row = {id:string; title:string; mode?:string; expected?:string; actual?:string; passed:boolean; error?:string; errorCode?:string; checks?:Record<string,boolean>; proposalDecision?:string;
  changes?:{location:string;before:string;after:string;reason:string}[]};
export type RefreshOnlineStatus = {error?:string;unavailable?:string;staleReport?:boolean;label?:string;
  source?:{originalUrl:string;content:string;captureMethod?:string};cases?:{id:string;title:string;scope:string;mode?:string}[];
  progress?:{completed:number;total:number;stage:string};
  report?:{id:string;model:string;finishedAt:string;passed:number;total:number;error?:string;cases:Row[];
    metrics?:{completed:number;failedCalls:number;detected:number;expectedChanges:number;proposedChanges:number;onlineTotal:number;onlinePassed:number;logicTotal:number;logicPassed:number}}};
const labels:Record<string,string> = {targetedChanges:'Đủ vị trí cần sửa',preserveCorrectParts:'Giữ phần đang đúng',scope:'Đúng phạm vi',
  requiredFacts:'Có dữ kiện đúng theo rubric',removedWrongFacts:'Bỏ dữ kiện sai theo rubric',citations:'Có citation',keep:'Đúng hành vi giữ/sửa',unchangedWhilePending:'Chưa ghi đè bài'};

export default function RefreshOnlineEvaluation({onUpdated}:{onUpdated:()=>void}) {
  const {data,error,loading,refresh} = useAdminData<RefreshOnlineStatus>('/admin/evaluations/refresh-online');
  const [starting,setStarting]=useState(false);
  const [failure,setFailure]=useState('');
  useEffect(()=>{
    if(!data?.progress)return;
    const timer=window.setTimeout(()=>{refresh();onUpdated();},2000);
    return ()=>window.clearTimeout(timer);
  },[data?.progress,refresh,onUpdated]);
  const report=data?.report;
  return <section className="refresh-online" aria-label="Đánh giá model UC08">
    <h3>Đánh giá UC08 trên bộ ca cố định</h3>
    <p className="role-context">Một lượt gồm 13 ca: 9 ca tự kiểm logic quyền, duyệt/từ chối, xung đột, nguồn và phiên bản; 4 ca gọi model thật để kiểm nội dung. Không gán sẵn kết quả Đạt. Nguồn dùng trích đoạn cố định, không tải lại web và không sửa bài trong tòa soạn.</p>
    <p className="role-context">{data?.label}. Đáp án chỉ dùng sau khi AI trả kết quả. Điểm khớp rubric tự động chưa thay thế đánh giá đầy đủ chất lượng nội dung.</p>
    <div className="modal-actions">
      <button type="button" className="button button-secondary" disabled={loading} onClick={()=>{refresh();onUpdated();}}>Tải lại</button>
      <button type="button" className="button button-primary" disabled={starting||!!data?.progress||!!data?.unavailable} onClick={async()=>{
        setStarting(true);setFailure('');
        try{await api('/admin/evaluations/refresh-online',{method:'POST',body:'{}'});refresh();onUpdated();}
        catch(cause){setFailure((cause as Error).message);}finally{setStarting(false);}
      }}>{starting||data?.progress?'Đang chạy…':'Chạy đánh giá UC08'}</button>
    </div>
    <p className="role-context">Lượt chạy gọi dịch vụ model thật và có thể phát sinh chi phí. Kết quả được lưu dùng chung trong trang quản trị.</p>
    {(failure||error||data?.error||data?.unavailable)&&<p className="error-inline" role="alert">{failure||error||data?.error||data?.unavailable}</p>}
    {data?.progress&&<p role="status">{data.progress.stage}: {data.progress.completed}/{data.progress.total} ca hoàn tất</p>}
    <details><summary>Đầu vào và nguồn đối chứng</summary>
      {data?.source&&<div className="refresh-online-case"><a href={data.source.originalUrl} target="_blank" rel="noreferrer">Nguồn: WHO History</a><p>{data.source.captureMethod}</p><blockquote>{data.source.content}</blockquote></div>}
      <ul>{data?.cases?.map(c=><li key={c.id}>{c.id}: {c.title} ({c.mode==='offline-logic'?'logic tự động':c.scope==='all'?'model, toàn bài':'model, phần chọn'})</li>)}</ul>
    </details>
    {report&&<>
      <h3>Kết quả UC08: {report.passed}/{report.total} ca đạt</h3>
      <p className="role-context">Model: {report.model}. Kết thúc: {new Date(report.finishedAt).toLocaleString('vi-VN')}.</p>
      {data?.staleReport&&<p role="alert">Bộ ca đã thay đổi. Cần chạy lại trước khi dùng điểm này.</p>}
      {report.metrics&&<><p className="role-context">Logic tự động: {report.metrics.logicPassed}/{report.metrics.logicTotal}. Model: {report.metrics.onlinePassed}/{report.metrics.onlineTotal}. Đây là hai loại kiểm khác nhau; tổng không phải độ chính xác AI.</p>
        <p className="role-context">Model đã chấm: {report.metrics.completed}/{report.metrics.onlineTotal}. Ca lỗi gọi/đầu ra: {report.metrics.failedCalls}. Vị trí cần sửa được đổi: {report.metrics.detected}/{report.metrics.expectedChanges}. Tổng vị trí AI đổi: {report.metrics.proposedChanges}.</p></>}
      {report.error&&<p role="alert" className="error-inline">{report.error}</p>}
      {report.cases.map(row=><details key={row.id}><summary>{row.id}: {row.passed?'Đạt':'Chưa đạt'}</summary>
        <div className="refresh-online-case"><strong>{row.title}</strong>
          {row.mode==='offline-logic'&&<><p>Mong đợi: {row.expected}</p><p>Thực tế: {row.actual}</p></>}
          {row.error&&<p>{row.error} ({row.errorCode})</p>}
          <ul>{Object.entries(row.checks||{}).map(([key,value])=><li key={key}>{labels[key]||key}: {value?'Đạt':'Chưa đạt'}</li>)}</ul>
          {row.changes?.map(c=><div className="refresh-online-case" key={c.location}><strong>{c.location}</strong><p>Trước: {c.before}</p><p>Sau: {c.after}</p><p>Lý do: {c.reason}</p></div>)}
        </div>
      </details>)}
    </>}
  </section>;
}
