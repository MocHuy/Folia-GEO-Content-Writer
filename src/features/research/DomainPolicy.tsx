import { useState } from 'react';
import { X } from 'lucide-react';
import { Modal } from '../../components';
import { api } from '../../api';
import type { ResearchStatus } from '../../types';

export default function DomainPolicy({ status, canEdit, refresh }: {
  status?: ResearchStatus | null; canEdit: boolean; refresh: () => Promise<void>;
}) {
  const [domain, setDomain] = useState('');
  const [tier, setTier] = useState('C');
  const [topics, setTopics] = useState('general');
  const [message, setMessage] = useState('');
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState<string | null>(null);
  const entries = status?.domainPolicy ?? [];
  return <details className="research-settings domain-policy">
    <summary>Nguồn được phép · {entries.length} domain</summary>
    <p>Thêm domain vào nguồn được phép của tòa soạn; mặc định tier C và topic general. Nhập tên miền như example.org, không kèm https:// hoặc đường dẫn. Mỗi host, kể cả www, cần được thêm riêng.</p>
    <div className="table-wrap"><table><thead><tr><th>Domain</th><th>Tier</th><th>Topics</th>{canEdit && <th />}</tr></thead>
      <tbody>{entries.map(entry => <tr key={entry.domain}>
        <td>{entry.domain}</td><td><span className={`tier-badge tier-${entry.tier.toLowerCase()}`}>{entry.tier}</span></td><td><div className="policy-topics">{entry.topics.map(topic => <span key={topic}>{topic}</span>)}</div></td>
        {canEdit && <td><div className="policy-actions"><button disabled={busy} className="button button-secondary" onClick={() => {
          setDomain(entry.domain); setTier(entry.tier); setTopics(entry.topics.join(', '));
        }}>Sửa</button><button disabled={busy} className="icon-button" aria-label={`Xóa nguồn ${entry.domain}`} title="Xóa nguồn" onClick={() => { setRemoving(entry.domain); setMessage(''); }}><X size={16} /></button></div></td>}
      </tr>)}</tbody></table></div>
    {canEdit && <form className="research-form policy-form" onSubmit={async event => {
      event.preventDefault(); setBusy(true); setMessage('');
      const entry = { domain: domain.trim().toLowerCase(), tier, topics: topics.split(',').map(t => t.trim()).filter(Boolean) };
      try {
        await api('/research/policy', { method: 'PUT', body: JSON.stringify({
          version: status?.policyVersion ?? 0,
          domains: [...entries.filter(e => e.domain !== entry.domain), entry],
          excludedDomains: (status?.excludedDomains ?? []).filter(host => host !== entry.domain),
        }) });
        await refresh(); setDomain(''); setTier('C'); setTopics('general'); setMessage('Đã lưu nguồn vào danh sách được phép.');
      } catch (error) { setMessage(error instanceof Error ? error.message : 'Không lưu được nguồn.'); }
      finally { setBusy(false); }
    }}>
      <label>Domain<input required value={domain} onChange={e => setDomain(e.target.value)} placeholder="example.org" /></label>
      <label>Tier<select value={tier} onChange={e => setTier(e.target.value)}><option>A</option><option>B</option><option>C</option></select></label>
      <label>Topics<input required value={topics} onChange={e => setTopics(e.target.value)} /></label>
      <button className="button button-primary" disabled={busy || !status}>{busy ? 'Đang lưu…' : entries.some(entry => entry.domain === domain.trim().toLowerCase()) ? 'Lưu thay đổi' : 'Thêm domain'}</button>
    </form>}
    {message && <p role="status">{message}</p>}
    <Modal open={!!removing} onOpenChange={open => { if (!open && !busy) setRemoving(null); }} title="Xóa nguồn khỏi allowlist?" description={`Bạn có chắc chắn muốn xóa “${removing ?? ''}”?`}>
      <p>Domain này sẽ không còn được phép thu thập hoặc dùng làm nguồn web cho nghiên cứu.</p>
      {message && <p role="alert">{message}</p>}
      <div className="knowledge-delete-actions">
        <button className="button button-secondary" disabled={busy} onClick={() => setRemoving(null)}>Hủy</button>
        <button className="button button-primary" disabled={busy || !status} onClick={async () => {
          if (!removing) return;
          setBusy(true); setMessage('');
          try {
            await api('/research/policy', { method: 'PUT', body: JSON.stringify({ version: status?.policyVersion ?? 0,
              domains: entries.filter(entry => entry.domain !== removing),
              excludedDomains: [...(status?.excludedDomains ?? []), removing] }) });
            await refresh(); if (domain === removing) setDomain(''); setRemoving(null); setMessage('Đã xóa nguồn.');
          } catch (error) { setMessage((error as Error).message); }
          finally { setBusy(false); }
        }}>{busy ? 'Đang xóa…' : 'Xóa nguồn'}</button>
      </div>
    </Modal>
  </details>;
}
