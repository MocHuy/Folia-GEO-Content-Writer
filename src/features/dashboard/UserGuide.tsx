import { useEffect, useId, useRef, useState } from 'react';
import { ArrowRight } from 'lucide-react';
import './user-guide.css';

const topics = [
  { id: 'start', label: 'Chuẩn bị tòa soạn', title: 'Chuẩn bị trước khi viết', steps: [
    ['Chọn hoặc tạo tòa soạn', 'Mở tên tòa soạn ở góc trên bên trái để chuyển không gian làm việc hoặc tạo tòa soạn mới. Kiểm tra đúng tòa soạn trước khi thêm tài liệu hay tạo bài.'],
    ['Hoàn thiện hồ sơ thương hiệu', 'Điền tên thương hiệu, phần giới thiệu, khách hàng mục tiêu và giọng văn. Bổ sung thông điệp, từ cấm và chân dung khách hàng theo biểu mẫu. Hồ sơ này được dùng khi lập dàn ý, viết và kiểm tra nội dung.'],
    ['Chuẩn bị ít nhất 30 câu hỏi khách hàng', 'Mở Câu hỏi khách hàng để tạo hoặc nhập câu hỏi. Hoàn tất các bước rà soát của bộ câu hỏi; tòa soạn cần tối thiểu 30 câu để mở khóa tạo bài viết.'],
    ['Thêm tài liệu có nội dung đọc được', 'Vào Kho tri thức, chọn Thêm tài liệu và nhập URL. Chọn tài liệu thương hiệu nếu muốn dùng chung; tài liệu tham khảo riêng cần gắn với bài phù hợp. Hoàn tất bước kiểm tra tên miền nếu hệ thống yêu cầu.'],
  ], note: 'Nguồn riêng của bài khác không tự được dùng cho bài mới. Có số lượng tài liệu trong kho chưa có nghĩa tất cả tài liệu đều đủ điều kiện làm nguồn.' },
  { id: 'write', label: 'Tạo và sửa bản thảo', title: 'Từ chủ đề đến bản thảo', steps: [
    ['Nhập chủ đề và mục đích', 'Ở Trang chủ hoặc màn tạo bài, nhập chủ đề cụ thể và chọn mục đích nội dung. Ví dụ: cách pha trà thảo mộc tại nhà cho người mới bắt đầu.'],
    ['Chọn cách dùng nguồn', 'Chọn kho nguồn đã lưu hoặc tìm thêm trên web. Kho nguồn đã lưu dùng được khi có nguồn hợp lệ và không bắt buộc cấu hình tìm kiếm web. Nếu cần gắn nguồn riêng trước, lưu bản nháp rồi thêm tài liệu trong bài.'],
    ['Tạo bản thảo và theo dõi tiến độ', 'Bấm Tạo bản thảo. Theo dõi các bước nghiên cứu, lập dàn ý, viết, kiểm chứng và biên tập. Nếu một bước dừng, đọc thông báo lỗi trước khi bấm Chạy lại.'],
    ['Đọc và chỉnh sửa', 'Mở nội dung bài để kiểm tra tiêu đề, dàn ý, các mục và trích dẫn. Dùng phần chỉnh sửa nội dung hoặc chọn đoạn cần góp ý để gửi yêu cầu cho AI. Nội dung đã thay đổi cần được kiểm lại.'],
  ], note: 'Bản thảo chưa được xuất bản. AI cần nguồn hợp lệ và kết nối sẵn sàng để tạo bài; dữ liệu mẫu không phải kết quả AI thật.' },
  { id: 'review', label: 'Kiểm chứng và duyệt', title: 'Đối chiếu trước khi duyệt bài', steps: [
    ['Xem các mục cần xử lý', 'Trong bài viết, mở phần Kiểm tra và các khẳng định cần đối chiếu. Chọn một khẳng định để xem đoạn bằng chứng và nguồn liên quan.'],
    ['Sửa nội dung thiếu căn cứ', 'Đối chiếu câu viết với nội dung nguồn. Nếu chưa đủ bằng chứng, bổ sung nguồn phù hợp, sửa cách diễn đạt hoặc bỏ khẳng định đó. Có ký hiệu trích dẫn chưa tự chứng minh câu viết đúng.'],
    ['Chạy kiểm lại sau khi sửa', 'Sau khi sửa bài hoặc thay nguồn, thực hiện kiểm lại và xử lý các điều kiện còn thiếu. Báo cáo cũ có thể mất hiệu lực khi nội dung đổi.'],
    ['Gửi người có quyền duyệt', 'Người có quyền reviewer xem nội dung và kết quả kiểm tra để chấp nhận hoặc yêu cầu sửa. Người chỉ có quyền writer không có thao tác duyệt; chủ tòa soạn có cả hai quyền.'],
    ['Tiếp tục xuất bản khi đủ điều kiện', 'Duyệt nội dung và xuất bản là hai thao tác riêng. Kiểm tra kết nối WordPress và điều kiện xuất bản trước khi thực hiện; hệ thống không tự đăng bài chỉ vì đã tạo xong bản thảo.'],
  ], note: 'Nếu nút duyệt hoặc xuất bản bị khóa, đọc lý do thiếu điều kiện tại bài viết thay vì chỉ chạy AI lại nhiều lần.' },
  { id: 'refresh', label: 'Làm mới bài đã đăng', title: 'Cập nhật bài cũ qua đề xuất', steps: [
    ['Mở một bài đã đăng', 'Chọn Làm mới bài viết trong bài cần cập nhật. Luồng này dành cho bài đã xuất bản; sửa một bản nháp thông thường là thao tác chỉnh sửa nội dung.'],
    ['Chọn phạm vi, yêu cầu và nguồn', 'Chọn toàn bài hoặc các phần cần sửa. Nêu rõ điều cần cập nhật, sau đó chọn nguồn đã lưu hoặc nhập URL mới làm căn cứ.'],
    ['Tạo và xem đề xuất', 'AI tạo bản sửa và phần đối chiếu trước/sau. Xem đoạn thêm, bớt, thay đổi cùng nguồn được đề xuất. Trong lúc chờ duyệt, bài và nguồn đang sử dụng chưa bị ghi đè.'],
    ['Người duyệt quyết định', 'Reviewer xem đề xuất rồi chấp nhận hoặc từ chối. Nếu từ chối, bài hiện tại giữ nguyên. Nếu xác nhận giữ nguyên vì không có thay đổi, hệ thống không tạo phiên bản nội dung mới.'],
    ['Kiểm tra phiên bản mới', 'Khi đề xuất có thay đổi được chấp nhận, hệ thống lưu bản cũ và đưa bản mới về vòng kiểm chứng, duyệt lại. Mở lịch sử phiên bản để đối chiếu hoặc khôi phục bản được phép khôi phục.'],
  ], note: 'Chấp nhận đề xuất làm mới chưa phải xuất bản lại. Nếu bài, nguồn hoặc hồ sơ đã đổi từ lúc tạo đề xuất, hệ thống có thể yêu cầu tạo lại để tránh ghi đè bằng bản cũ.' },
  { id: 'team', label: 'Thành viên và điều hướng', title: 'Làm việc trong cùng tòa soạn', steps: [
    ['Phân biệt tài khoản và quyền trong tòa soạn', 'Một người dùng có thể tham gia nhiều tòa soạn. Người tạo tòa soạn là owner và có quyền viết, duyệt, quản lý thành viên trong tòa soạn đó. Quyền ở tòa soạn này không tự áp dụng sang tòa soạn khác.'],
    ['Mời người cùng làm', 'Chủ tòa soạn mở Thành viên tòa soạn, nhập tên tài khoản và bấm Kiểm tra. Chọn quyền viết, duyệt hoặc cả hai theo các lựa chọn trong biểu mẫu, rồi gửi lời mời. Bổ sung email nếu biểu mẫu yêu cầu.'],
    ['Nhận lời mời', 'Người được mời mở biểu tượng thông báo để xem và chấp nhận lời mời. Sau khi tham gia, tòa soạn sẽ có trong danh sách chuyển không gian làm việc.'],
    ['Ghim hoặc thu gọn sidebar', 'Bấm biểu tượng ghim cạnh tên tòa soạn để luôn mở thanh điều hướng; bấm lại để bỏ ghim. Khi bỏ ghim, đưa chuột hoặc di chuyển focus vào thanh để mở tạm. Lựa chọn được nhớ theo tài khoản trên trình duyệt này.'],
  ], note: 'Nếu không thấy thao tác viết, duyệt hoặc quản lý thành viên, kiểm tra tòa soạn hiện tại và quyền được chủ tòa soạn cấp.' },
  { id: 'keyboard', label: 'Bàn phím và popup', title: 'Thao tác không cần chuột', steps: [
    ['Di chuyển giữa các điều khiển', 'Dùng Tab để đi tới và Shift+Tab để quay lại. Enter kích hoạt nút hoặc liên kết; Space bật nút, checkbox hoặc mục chọn khi điều khiển hỗ trợ.'],
    ['Đóng đúng lớp đang mở', 'Esc đóng dropdown, lịch hoặc popup con trước. Bấm Esc tiếp để đóng popup cha. Khi đóng, focus trở về nút đã mở popup; Tab không đi ra trang nền khi hộp thoại đang mở.'],
    ['Đọc nội dung dài', 'Tab vào vùng nội dung của popup rồi dùng PageDown/PageUp hoặc các phím mũi tên để cuộn. Tiêu đề và nút đóng vẫn nằm ngoài vùng nội dung cuộn.'],
    ['Tìm bài hoặc tạo bài nhanh', 'Trong tòa soạn, Ctrl+K trên Windows hoặc Cmd+K trên macOS mở tìm bài. Phím N mở tạo bài khi bạn có quyền và không đang nhập văn bản. Phím tắt trang nền tạm dừng khi popup đang mở.'],
    ['Chuyển chủ đề hướng dẫn', 'Trong danh sách chủ đề bên trái, dùng phím mũi tên lên/xuống để chuyển mục; Home/End tới mục đầu/cuối. Trên màn hình hẹp cũng có thể dùng mũi tên trái/phải.'],
  ], note: 'Một số hộp thoại giữ nguyên khi thao tác đang xử lý hoặc cần xác nhận bỏ thay đổi chưa lưu. Không đóng trang nếu bạn vẫn muốn giữ phần đang nhập.' },
  { id: 'trouble', label: 'Khi chưa thao tác được', title: 'Kiểm tra điều kiện còn thiếu', steps: [
    ['Không tạo được bài', 'Kiểm tra bộ câu hỏi đã đủ 30 câu, hồ sơ đã hoàn thiện và có nguồn hợp lệ cho chế độ đang chọn. Đọc thông báo cạnh nút bị khóa để biết điều kiện cụ thể.'],
    ['Kho có tài liệu nhưng không dùng được', 'Kiểm tra tài liệu đã đọc được nội dung, thuộc đúng tòa soạn và được phép dùng cho bài. Nguồn thiếu đoạn trích, bị chặn hoặc chỉ thuộc bài khác có thể không mở khóa việc viết.'],
    ['AI báo lỗi hoặc phản hồi chậm', 'Đọc tên bước đang lỗi và thông báo trong tiến độ. Kiểm tra kết nối của hệ thống, đợi dịch vụ sẵn sàng rồi thử lại. Không xem bản thảo mẫu là bằng chứng rằng model đã chạy thành công.'],
    ['Không lưu hoặc duyệt được đề xuất', 'Nếu có thông báo bài hay nguồn đã thay đổi, tải lại trạng thái và tạo đề xuất mới. Kiểm tra quyền reviewer trước khi duyệt.'],
  ], note: 'Khi báo lỗi cho người hỗ trợ, ghi lại tòa soạn, tên bài, thao tác vừa làm và thông báo hiện trên màn hình để người hỗ trợ lần lại đúng bước.' },
];

export default function UserGuide({ canCreateArticle, onCreateArticle }: { canCreateArticle: boolean; onCreateArticle: () => void }) {
  const [selected, setSelected] = useState(0);
  const id = useId();
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  const panel = useRef<HTMLElement | null>(null);
  const topic = topics[selected];
  useEffect(() => {
    const body = panel.current?.closest('.modal-body');
    if (body) body.scrollTop = 0;
  }, [selected]);
  return <div className="user-guide">
    <div className="user-guide-layout">
      <div className="user-guide-topics" role="tablist" aria-label="Chủ đề hướng dẫn" aria-orientation="vertical"
        onKeyDown={event => {
          if (!['ArrowUp', 'ArrowDown', 'ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
          event.preventDefault();
          const next = event.key === 'Home' ? 0 : event.key === 'End' ? topics.length - 1
            : (selected + (['ArrowUp', 'ArrowLeft'].includes(event.key) ? -1 : 1) + topics.length) % topics.length;
          setSelected(next); buttons.current[next]?.focus();
        }}>
        {topics.map((item, index) => <button key={item.id} ref={element => { buttons.current[index] = element; }}
          type="button" role="tab" id={`${id}-${item.id}`} aria-controls={`${id}-content`} aria-selected={selected === index}
          tabIndex={selected === index ? 0 : -1} onClick={() => setSelected(index)}>{item.label}</button>)}
      </div>
      <section ref={panel} className="user-guide-panel" id={`${id}-content`} role="tabpanel" aria-labelledby={`${id}-${topic.id}`} tabIndex={0}>
        <h3>{topic.title}</h3>
        <ol className="user-guide-steps">{topic.steps.map(([heading, text]) => <li key={heading}><strong>{heading}</strong><p>{text}</p></li>)}</ol>
        <p className="user-guide-note">{topic.note}</p>
      </section>
    </div>
    <div className="user-guide-footer">
      <span><kbd>Esc</kbd> Đóng hướng dẫn</span>
      {canCreateArticle && <button type="button" className="button button-primary" onClick={onCreateArticle}>Tạo bài viết <ArrowRight size={16}/></button>}
    </div>
  </div>;
}
