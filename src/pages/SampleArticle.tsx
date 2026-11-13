import { ArrowRight, FileText } from "lucide-react";

export default function SampleArticle({ inWorkspace = false, navigate }: {
  inWorkspace?: boolean;
  navigate: (hash: string) => void;
}) {
  return (
    <section className="sample-page">
      <button className="back-link" onClick={() => navigate("home")}>
        {inWorkspace ? "← Trang chủ" : "← Giới thiệu Folia"}
      </button>
      <div className="sample-disclosure">
        <FileText size={16} />
        <span>
          Bài minh họa · Chỉ đọc
        </span>
      </div>
      <h1>Cách bảo quản trà thảo mộc tại nhà</h1>
      <p className="sample-lede">
        Ví dụ dưới đây minh họa cách đọc một bài có trích dẫn và nhận biết
        thông tin cần xem lại.
      </p>
      <div className="sample-reading">
        <article>
          <h2>Giữ trà trong hộp kín, nơi khô ráo</h2>
          <p>
            Đóng kín hộp sau mỗi lần sử dụng, tránh ánh nắng trực tiếp và
            những nơi có độ ẩm cao. <sup>[1]</sup>
          </p>
          <h2>Không suy ra hạn dùng từ mùi trà</h2>
          <p>
            “Mọi loại trà thảo mộc đều dùng tốt trong 24 tháng” là một câu
            cần kiểm tra thêm, vì ví dụ này chưa cung cấp bằng chứng cho
            mọi loại trà.
          </p>
        </article>
        <aside>
          <span className="outlined-label">VÍ DỤ ĐỐI CHIẾU</span>
          <h3>Chưa đủ bằng chứng</h3>
          <p>Chưa có tài liệu hỗ trợ mốc 24 tháng cho mọi loại trà.</p>
          <hr />
          <h3>Nguồn [1]</h3>
          <p>
            Hướng dẫn bảo quản Hiên Trà · Tài liệu minh họa
          </p>
          <blockquote>
            “Bảo quản nơi khô ráo, tránh nắng; đóng kín sau khi dùng.”
          </blockquote>
        </aside>
      </div>
      {!inWorkspace && <div className="sample-end">
        <p>
          Mở tòa soạn để bắt đầu với bài viết của bạn.
        </p>
        <button
          className="button button-primary"
          onClick={() => navigate("login")}
        >
          Mở tòa soạn <ArrowRight size={16} />
        </button>
      </div>}
    </section>
  );
}
