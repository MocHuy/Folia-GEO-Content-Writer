import { readFileSync } from 'node:fs';
import { snapshotSource } from './agent/retrieval.ts';
import { prepareCorpus } from './agent/retrieval.ts';
import { stampDemoVerification, approveCurrentVersion } from './agent/content.ts';

const date = '2026-10-19T03:30:00.000Z';
export const defaultBrand = {
  name: 'Hiên Trà',
  tagline: 'Dịu một tách, nhẹ một ngày.',
  description: 'Thương hiệu trà thảo mộc hư cấu của nhóm SE373. Hiên Trà phối trộn và đóng gói các dòng trà dùng tại nhà; thông tin sản phẩm và giá trong workspace chỉ là dữ liệu minh họa.',
  audience: 'Người đi làm muốn có một nghi thức pha trà tại nhà; người tìm quà tặng nhỏ gọn có hướng dẫn pha rõ ràng.',
  voice: 'Gần gũi, điềm đạm, có kiến thức. Xưng hô mình – bạn. Viết câu ngắn, ưu tiên mô tả hương vị và cách pha; không hứa hẹn công dụng sức khỏe.',
  forbidden: 'chữa bệnh, trị mất ngủ, giảm cân, thải độc, tốt nhất, số 1 Việt Nam',
  personas: [
    { name: 'Lan, nhân viên văn phòng', need: 'Muốn pha một tách trà nhanh tại bàn làm việc, có hướng dẫn lượng trà và thời gian hãm.' },
    { name: 'Minh, người chọn quà', need: 'Tìm bộ trà gọn gàng, có mô tả thành phần và cách pha minh bạch.' },
  ],
  competitors: [
    { name: 'Vườn Sớm', aliases: ['vuon som', 'VS'], note: 'Thương hiệu hư cấu.' },
    { name: 'Trà Mộc Thềm', aliases: ['tra moc them', 'TMT'], note: 'Thương hiệu hư cấu.' },
    { name: 'Lá Thong Thả', aliases: ['la thong tha', 'LTT'], note: 'Thương hiệu hư cấu.' },
  ],
  approvedClaims: [
    { claim: 'Thành phần và khối lượng tịnh như ghi trên nhãn mẫu.', evidenceId: 'product-catalog' },
    { claim: 'Hướng dẫn pha và bảo quản trong bộ tài liệu minh họa.', evidenceId: 'tea-guide' },
  ],
  products: [
    { name: 'Cúc Mộc', detail: 'Hoa cúc sấy · túi 40 g · hương dịu', price: '85.000 ₫' },
    { name: 'Gừng Sả', detail: 'Gừng và sả sấy · túi 60 g · vị ấm, thơm', price: '78.000 ₫' },
    { name: 'Cam Quế', detail: 'Vỏ cam và quế · túi 50 g · hương cam rõ', price: '89.000 ₫' },
    { name: 'Atiso Đỏ', detail: 'Đài hoa atiso đỏ sấy · túi 50 g · vị chua dịu', price: '92.000 ₫' },
    { name: 'Bộ Pha Thảnh Thơi', detail: 'Bình lọc thủy tinh và một túi trà Cam Quế', price: '165.000 ₫' },
  ],
};

export const fixtureSources = JSON.parse(readFileSync(new URL('../data/runtime/sources.json', import.meta.url), 'utf8'));

export function makeContent(title, keyword, sourceIds = ['tea-guide', 'brewing-guide', 'product-catalog', 'storage-guide']) {
  const cite = (id) => {
    const index = sourceIds.indexOf(id);
    return index < 0 ? '' : ` [${index + 1}]`;
  };
  return [
    {
      heading: 'Bắt đầu từ một tách trà vừa ý',
      paragraphs: [
        `${title} có thể bắt đầu từ một câu hỏi đơn giản: bạn thích hương vị nào và có bao nhiêu thời gian để pha? Mình gợi ý chọn một loại trà, giữ cách pha ổn định rồi ghi lại cảm nhận sau mỗi lần thử.`,
        `Với chủ đề “${keyword}”, hãy xem hướng dẫn pha như điểm bắt đầu. Tài liệu trong workspace là nguồn mẫu tự biên soạn để minh họa quy trình biên tập, chưa thay thế nghiên cứu độc lập.${cite('tea-guide')}`,
      ],
    },
    {
      heading: 'Chọn trà theo hương vị',
      paragraphs: [
        'Nếu thích mùi hương nhẹ, bạn có thể thử trà hoa cúc; nếu muốn vị thơm rõ hơn, hãy xem mô tả thành phần của trà gừng sả hoặc cam quế. Đây là gợi ý theo khẩu vị, không phải lời khuyên sức khỏe.',
        `Danh mục Hiên Trà gồm Cúc Mộc, Gừng Sả, Cam Quế, Atiso Đỏ và Bộ Pha Thảnh Thơi. Tên gọi, thành phần, khối lượng và giá đều là dữ liệu hư cấu của brand kit demo.${cite('product-catalog')}`,
      ],
      table: [
        ['Bạn đang tìm', 'Gợi ý trong danh mục mẫu'],
        ['Hương dịu', 'Cúc Mộc · hoa cúc sấy'],
        ['Vị thơm ấm', 'Gừng Sả · gừng và sả sấy'],
        ['Mùi cam rõ', 'Cam Quế · vỏ cam và quế'],
      ],
    },
    {
      heading: 'Pha theo một quy trình dễ lặp lại',
      paragraphs: [
        `Tráng ấm trước khi pha, đong lượng trà theo hướng dẫn trên nhãn mẫu và dùng nước nóng phù hợp với loại trà. Thời gian hãm có thể điều chỉnh theo khẩu vị; hãy thay đổi từng yếu tố để dễ nhận ra khác biệt.${cite('brewing-guide')}`,
      ],
      list: [
        'Làm sạch và tráng ấm hoặc dụng cụ lọc.',
        'Đong trà theo hướng dẫn của sản phẩm mẫu.',
        'Rót nước, canh thời gian rồi nếm thử.',
        'Ghi lại cảm nhận trước khi điều chỉnh lần pha sau.',
      ],
    },
    {
      heading: 'Bảo quản và câu hỏi thường gặp',
      paragraphs: [
        `Đóng kín túi sau khi mở, để nơi khô ráo và tránh nắng trực tiếp. Không tự đặt thời hạn dùng sau khi mở nếu chưa có nhãn hoặc hướng dẫn nhà sản xuất.${cite('storage-guide')}`,
        'Có một công thức đúng cho mọi loại trà không? Không. Loại lá, dụng cụ và khẩu vị khác nhau; hãy xem nhãn sản phẩm và điều chỉnh thận trọng.',
        'Nên chọn sản phẩm nào của Hiên Trà? Xem thành phần và mô tả hương vị trong danh mục mẫu, rồi chọn theo sở thích cá nhân.',
      ],
    },
  ];
}

export function makeClaims(blocked = false, sourceIds = ['tea-guide', 'brewing-guide', 'product-catalog', 'storage-guide'], evidenceSources = null) {
  const all = [
    { id: 'c1', text: 'Tráng ấm và dụng cụ trước khi pha trà.', verdict: 'supported', sourceId: 'tea-guide', quote: 'Trước khi pha, làm sạch và tráng ấm hoặc dụng cụ lọc.' },
    { id: 'c2', text: 'Thời gian hãm có thể điều chỉnh theo khẩu vị.', verdict: 'supported', sourceId: 'brewing-guide', quote: 'thời gian hãm có thể điều chỉnh theo khẩu vị.' },
    { id: 'c3', text: 'Cúc Mộc gồm hoa cúc sấy, túi 40 g.', verdict: 'supported', sourceId: 'product-catalog', quote: 'Cúc Mộc gồm hoa cúc sấy, túi 40 g, giá mẫu 85.000 đồng.' },
    { id: 'c4', text: 'Đóng kín túi trà sau khi mở và tránh nắng trực tiếp.', verdict: 'supported', sourceId: 'storage-guide', quote: 'Đóng kín túi sau khi mở, để nơi khô ráo và tránh ánh nắng trực tiếp.' },
  ];
  const available = all.filter((claim) => sourceIds.includes(claim.sourceId));
  const grounded = evidenceSources ? available.flatMap((claim) => {
    const source = evidenceSources.find((item) => item.id === claim.sourceId);
    const patterns = {
      'tea-guide': /làm sạch và tráng ấm/i,
      'brewing-guide': /thời gian hãm có thể điều chỉnh/i,
      'product-catalog': /Cúc Mộc:/i,
      'storage-guide': /đóng kín túi sau khi mở/i,
    };
    const chunk = source?.chunks.find((item) => !item.security.suspicious && patterns[claim.sourceId]?.test(item.quote));
    return chunk ? [{ ...claim, text: chunk.quote, quote: chunk.quote, evidenceIds: [chunk.id], evidence: [chunk], checked: true }] : [];
  }) : available;
  if (blocked) grounded.push({ id: 'c5', text: '90% người dùng chọn Cúc Mộc để uống mỗi tối.', verdict: 'unverifiable', sourceId: null, quote: '', evidenceIds: [], checked: true });
  return grounded;
}

function seedArticle(id, title, keyword, status, score, day, blocked = false, sourceBank = fixtureSources) {
  const sourceIds = ['tea-guide', 'brewing-guide', 'product-catalog', 'storage-guide'];
  const evidenceSources = sourceIds.map((sourceId) => snapshotSource(sourceBank.find((source) => source.id === sourceId)));
  const content = makeContent(title, keyword, sourceIds);
  if (blocked) content[0].paragraphs.push('90% người dùng chọn Cúc Mộc để uống mỗi tối.');
  const claims = status === 'draft' ? [] : makeClaims(blocked, sourceIds, evidenceSources);
  if (status !== 'draft') {
    for (const claim of claims) {
      const citation = claim.sourceId ? `[${sourceIds.indexOf(claim.sourceId) + 1}]` : '';
      const sectionIndex = claim.id === 'c1' || claim.id === 'c2' ? 2 : claim.id === 'c3' ? 1 : 3;
      content[sectionIndex].paragraphs.push(`${claim.text} ${citation}`.trim());
    }
  }
  const article = {
    id, title, keyword, intent: 'informational', status, score, content,
    excerpt: content[0].paragraphs[0],
    wordCount: content.reduce((n, section) => n + [...section.paragraphs, ...section.list || [], ...(section.table || []).flat()].join(' ').split(/\s+/).length, 0),
    createdAt: `2026-10-${day}T02:00:00.000Z`, updatedAt: `2026-10-${day}T04:30:00.000Z`, author: 'Minh Anh',
    aiDisclosure: true, progress: status === 'draft' ? 0 : 100, sourceIds,
    claims,
    evidenceSources,
    trace: [{ id: `${id}-t1`, at: date, node: 'workspace', kind: 'info', message: 'Bài minh họa từ fixture tự biên soạn; kết quả kiểm chứng được gắn nhãn demo, chưa gọi LLM.' }],
    engine: 'demo', contentVersion: 1,
  };
  stampDemoVerification(article);
  if (status === 'published' && !blocked) approveCurrentVersion(article, 'seed-demo-fixture');
  return article;
}

export function createSeed() {
  const sources = prepareCorpus(fixtureSources, defaultBrand);
  return {
    schemaVersion: 2,
    brand: structuredClone(defaultBrand),
    sources: structuredClone(sources),
    articles: [
      seedArticle('a1', 'Pha trà thảo mộc tại nhà: bắt đầu từ một tách vừa ý', 'cách pha trà thảo mộc', 'review', 92, '19', false, sources),
      seedArticle('a2', 'Chọn trà thảo mộc theo hương vị và thành phần', 'chọn trà thảo mộc', 'review', 74, '19', true, sources),
      seedArticle('a3', 'Giữ hương trà sau khi mở túi', 'bảo quản trà thảo mộc', 'published', 95, '18', false, sources),
      seedArticle('a4', 'Một góc pha trà nhỏ cho những buổi sáng ở nhà', 'dụng cụ pha trà', 'published', 89, '17', false, sources),
      seedArticle('a5', 'Hoa cúc, gừng sả hay cam quế?', 'so sánh trà thảo mộc', 'draft', null, '16', false, sources),
      seedArticle('a6', 'Chọn một bộ trà làm quà', 'quà tặng trà', 'draft', null, '15', false, sources),
    ],
    measurements: [],
  };
}
