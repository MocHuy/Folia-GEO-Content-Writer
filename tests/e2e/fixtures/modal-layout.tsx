import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { Modal } from '../../../src/components';
import ArticleDocument from '../../../src/features/articles/ArticleDocument';
import { NewsroomMembers } from '../../../src/features/newsrooms/members/NewsroomMembers';
import Brand from '../../../src/pages/Brand';
import DateTimeFilter from '../../../src/features/articles/DateTimeFilter';
import UserGuide from '../../../src/features/dashboard/UserGuide';
import Articles from '../../../src/features/articles/Articles';
import type { Article } from '../../../src/types';
import RefreshOnlineEvaluation from '../../../src/features/admin/RefreshOnlineEvaluation';
import '../../../src/tokens.css';
import '../../../src/styles.css';
import '../../../src/styles-responsive.css';
import '../../../src/styles-workspace.css';
import '../../../src/styles-product.css';
import '../../../src/styles-shell.css';
import '../../../src/styles-articles.css';
import '../../../src/styles-surfaces.css';
import '../../../src/styles-editorial.css';
import '../../../src/features/dashboard/profile.css';
import '../../../src/features/articles/editorial-desk.css';
import '../../../src/features/articles/writer.css';
import '../../../src/features/newsrooms/members/newsroom-members.css';
import '../../../src/workspace-layout.css';
import '../../../src/styles-controls.css';

// Only the member list request is needed. Never send a request to a live service.
Object.assign(window, { backgroundEscapes: 0, fixtureRequests: [] });
window.fetch = async (input, options) => {
  (window as any).fixtureRequests.push({ path: String(input), method: options?.method || 'GET', body: options?.body });
  if (String(input).includes('/evaluations/refresh-online')) {
    const control = window as any;
    if (options?.method === 'POST') control.onlineRun = true;
    return new Response(JSON.stringify({report:control.onlineRun ? {id:'stub-run',model:'stub-model',actor:'admin',
      sourceUrl:'https://example.org/source',finishedAt:'2026-12-16T01:00:00Z',passed:10,total:13,
      metrics:{logicPassed:9,logicTotal:9,onlinePassed:1,onlineTotal:4,completed:1,failedCalls:3,detected:0,expectedChanges:4,proposedChanges:0},
      cases:Array.from({length:13},(_,i)=>({id:`uc08-case-${i}`,title:`Ca mẫu ${i}`,mode:i<9?'offline-logic':'online-model',passed:i<10,expected:'Kiểm tự động',actual:'Kết quả giả lập',changes:i===9?[{location:'content.0.paragraphs.0',before:'Cũ',after:'Mới',reason:'Nguồn giả lập'}]:[]}))} : null}),
      {status:200,headers:{'Content-Type':'application/json'}});
  }
  return new Response(JSON.stringify(options?.method === 'PUT' ? {} : [
    { username: 'user', displayName: 'Người dùng mẫu', role: 'owner' },
  ]), { status: 200, headers: { 'Content-Type': 'application/json' } });
};
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    const state = window as typeof window & { backgroundEscapes: number };
    state.backgroundEscapes += 1;
  }
});

const article = {
  contentVersion: 2, engine: 'demo' as const, sourceIds: [], metaDescription: '',
  excerpt: 'Bản lưu minh họa để kiểm tra bố cục, không phải nội dung do model tạo.',
  content: Array.from({ length: 24 }, (_, i) => ({
    id: `section-${i}`, heading: `Nội dung đã lưu ${i + 1}`, level: 2,
    paragraphs: [
      'Bún chả là một món ăn của Việt Nam. Nội dung dài được dùng để kiểm tra khoảng đệm và vùng cuộn trong hộp thoại phiên bản.',
      `Nguồn tham khảo: https://example.org/${'reference-path-'.repeat(22)}`,
    ], list: [], table: [],
  })),
};

function Fixture() {
  const [queue, setQueue] = useState({ query: '', filter: 'all', sort: 'newest', mode: 'all' });
  if (new URLSearchParams(location.search).has('online')) return <RefreshOnlineEvaluation onUpdated={()=>{}}/>;
  if (new URLSearchParams(location.search).has('queues')) {
    const base = {id:'ready',title:'Bài đủ điều kiện',keyword:'bài',status:'review',aiDisclosure:true,contentVersion:1,contentHash:'hash',
      verification:{complete:true,contentVersion:1,contentHash:'hash'},claims:[{checked:true,verdict:'supported'}],validationIssues:[],approvalReasons:[],
      content:[],wordCount:900,engine:'ai',sourceIds:[],updatedAt:'2026-12-16T01:00:00Z'};
    const items = [base, {...base,id:'attention',title:'Bài cần sửa',claims:[{checked:false,verdict:'uncertain'}]},
      {...base,id:'submitted',title:'Bài đã gửi',n5SubmissionId:'s1'},
      {...base,id:'refresh',title:'Bài chờ làm mới',status:'published',approvalCurrent:true,refreshProposal:{status:'pending',requiresWriter:false}}] as Article[];
    return <Articles articles={items} role="owner" state={queue} onStateChange={patch=>setQueue(value=>({...value,...patch}))} onCreate={()=>{}} openArticle={()=>{}} onSample={()=>{}}/>;
  }
  const [kind, setKind] = useState('');
  const [nested, setNested] = useState(false);
  const [busy, setBusy] = useState(false);
  return <>
    <nav aria-label="Mở hộp thoại kiểm thử">
      {['revision', 'members', 'form', 'brand', 'refresh', 'help', 'source'].map(name =>
        <button key={name} type="button" onClick={() => setKind(name)}>{name}</button>)}
    </nav>
    <Modal open={!!kind} onOpenChange={open => { if (!open && !busy) setKind(''); }}
      title={kind === 'revision' ? 'Phiên bản 2' : kind === 'members' ? 'Thành viên tòa soạn' : 'Cài đặt và nội dung'}
      description={kind === 'revision' ? '' : 'Dữ liệu mẫu kiểm tra giao diện'}
      wide={kind === 'brand'} className={kind === 'revision' ? 'article-revision-dialog' : kind === 'source' ? 'article-source-dialog' : kind === 'help' ? 'help-dialog' : ''}>
      {kind === 'revision' && <div className="article-revision-content"><h3>Tinh thần của món bún chả Hà Nội</h3><ArticleDocument article={article} saved highlight={false}/></div>}
      {kind === 'members' && <NewsroomMembers newsroomId="fixture"/>}
      {kind === 'brand' && <Brand brand={{ name: 'Thương hiệu mẫu', tagline: '', description: 'Hồ sơ dùng để kiểm tra giao diện.', audience: 'Người đọc cần thông tin rõ ràng.', voice: 'Gần gũi và dễ hiểu.', forbidden: '', products: [] }}
        refresh={async () => {}} notify={() => {}} onDirtyChange={() => {}}
        newsroom={{ id: 'fixture', name: 'Ban Marketing', owner: 'user', role: 'owner', articleCount: 2, sourceCount: 3 }}/>}
      {kind === 'help' && <UserGuide canCreateArticle onCreateArticle={() => setKind('form')}/>}
      {kind === 'source' && <section className="source-details"><h3>Nguồn minh họa</h3><p>{`https://example.org/${'long-url-'.repeat(50)}`}</p></section>}
      {kind === 'refresh' && <details open className="article-refresh-panel"><summary>Làm mới bài</summary><form className="form-stack">
        <label>Yêu cầu<textarea defaultValue="Cập nhật từ nguồn mới"/></label>
        <fieldset><legend>Phạm vi</legend><label><input type="checkbox"/>Toàn bài</label></fieldset>
        <div className="modal-actions"><button type="button" className="button">Hủy</button><button type="button" className="button button-primary">Tạo đề xuất</button></div>
      </form></details>}
      {kind === 'form' && <form className="form-stack" onSubmit={event => event.preventDefault()}>
        <label>Tên hiển thị<input defaultValue="Người dùng mẫu"/></label>
        <label>Giọng văn<select defaultValue="friendly"><option value="friendly">Gần gũi</option><option value="formal">Trang trọng</option></select></label>
        <DateTimeFilter label="Ngày hẹn" onChange={() => {}}/>
        <details><summary>Tùy chọn thêm</summary><label>Ghi chú<textarea/></label></details>
        <button type="button" onClick={() => setNested(true)}>Mở xác nhận</button>
        <button type="button" onClick={() => setBusy(!busy)}>{busy ? 'Kết thúc xử lý' : 'Bắt đầu xử lý'}</button>
        <div className="modal-actions"><button type="button" onClick={() => setKind('')} className="button">Hủy</button><button type="submit" className="button button-primary">Lưu</button></div>
        <Modal open={nested} onOpenChange={setNested} title="Xác nhận thay đổi" description="Kiểm tra trước khi lưu."><p>Thay đổi chưa được lưu.</p><button type="button" onClick={() => setNested(false)}>Quay lại</button></Modal>
      </form>}
    </Modal>
  </>;
}
createRoot(document.getElementById('root')!).render(<Fixture/>);
