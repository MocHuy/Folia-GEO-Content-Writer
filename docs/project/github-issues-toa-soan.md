# Nội dung issue cho GitHub Project #19

Các issue đã được tạo trong repo nhom-19. Chép nội dung trong khung Markdown khi cần sửa phần mô tả trên GitHub. Các mục N6 thuộc issue cha #29. Hai việc Visibility thuộc #12 và có thể chạy song song với N6.

Các assignee và thứ tự dưới đây dùng cách chia việc đã thống nhất cho đợt tòa soạn. Các issue cũ #7, #8, #9, #12, #18, #20 và #21 có liên kết trong từng mô tả để nhóm đối chiếu phần việc chung.

- **Bắt đầu** Chốt quyền, trạng thái và mẫu API ở #7. Nghĩa có thể bắt đầu UC-07 trên mini-web snapshot. Các phần giao diện và dữ liệu mẫu bắt đầu khi có contract.
- **Ghép luồng Solo** Nền tòa soạn → màn tạo tòa soạn → bài viết và kho nguồn → báo cáo → duyệt và đăng giả lập.
- **Ghép luồng Team** API thành viên → màn quản lý thành viên → Writer gửi bài → Owner hoặc Reviewer duyệt → người có quyền đăng chủ động gửi.
- **Phụ thuộc** Các mối quan hệ bên dưới áp dụng ở bước ghép và nghiệm thu. Thành viên có thể dựng giao diện, dữ liệu thử và kiểm thử module trước.

## N6 · Tòa soạn và phân quyền xuất bản

**Assignee** `MocHuy`  
**GitHub** [#29](https://github.com/se373agenticengineering/nhom-19/issues/29)

```markdown
## Mục tiêu

Một tài khoản Folio có thể tự tạo tòa soạn hoặc tham gia nhiều tòa soạn. Người tạo có quyền Owner trong tòa soạn đó. Owner có thể làm việc một mình hoặc thêm Writer bằng username và cấp thêm quyền Reviewer khi cần.

| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| **1. Khởi tạo tòa soạn.** Đăng ký, đăng nhập, nhập tên tòa soạn và mở ngay danh sách bài viết. Mỗi tòa soạn có dữ liệu và quyền riêng.<br><br>**2. Làm việc cá nhân.** Owner tạo bài, kiểm chứng, tự duyệt và chủ động gửi bài đã duyệt tới WordPress qua luồng xuất bản hiện có.<br><br>**3. Làm việc cùng nhóm.** Owner thêm Writer theo username. Writer tạo bài, sửa bài được phép và gửi duyệt. Owner hoặc Reviewer được cấp quyền có thể duyệt hoặc trả sửa. Quyền đăng WordPress thuộc Owner mặc định và có thể cấp riêng.<br><br>**4. Kiểm tra theo tòa soạn.** Máy chủ kiểm tra tư cách thành viên, quyền thao tác và phiên bản của bài hoặc báo cáo. Nghiệm thu cả luồng thành công và ca truy cập khác tòa soạn. | UC-02, UC-03, UC-04, UC-05, UC-06, UC-10 | Hai kịch bản Solo và Team trên SQLite với WordPress giả lập, bảng quyền, tài liệu dữ liệu/API và bằng chứng kiểm thử. |

## Thứ tự triển khai

- [ ] Chốt bảng quyền, trạng thái bài và dữ liệu bàn giao trong #7. Chia sẻ request/response mẫu để frontend và các module phát triển song song.
- [ ] Nền tòa soạn và tài khoản có thể tạo/đọc độc lập. Ghép frontend tạo tòa soạn và chọn tòa soạn.
- [ ] Ghép tạo bài, kho nguồn, kiểm chứng, hàng chờ và quyết định duyệt.
- [ ] Ghép thành viên, quyền WordPress và kiểm tra hai kịch bản xuyên suốt.

Công việc tạo/sửa bài liên quan #8. Màn duyệt liên quan #9 và #18. JSON-LD và adapter WordPress liên quan #20 và #21. Nhánh UC-07 tiếp tục ở #12 và có thể chạy phép đo trước/sau song song.

## Nghiệm thu

- [ ] Owner tạo tòa soạn và hoàn tất luồng tự viết, tự duyệt, chủ động đăng bài qua CMS giả lập.
- [ ] Writer được thêm bằng username, gửi bài cho Owner hoặc Reviewer. Writer mặc định bị từ chối khi gọi API xuất bản.
- [ ] Bài, nguồn, báo cáo và job của tòa soạn A được giữ riêng với tòa soạn B.
- [ ] Có link PR, kết quả kiểm thử và hướng dẫn chạy lại hai kịch bản.
```

## N6.1 · Đăng ký, tạo tòa soạn và kiểm quyền thành viên

**Assignee** `MocHuy`  
**GitHub** [#30](https://github.com/se373agenticengineering/nhom-19/issues/30)  
**Issue cha** #29

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Đăng ký và phiên đăng nhập.** Cho người dùng đăng ký bằng username và mật khẩu. Tận dụng cơ chế băm mật khẩu và session đang có. Chuẩn hóa username nhất quán với đăng nhập và thêm thành viên. Xử lý username trùng, đầu vào thiếu và yêu cầu chưa đăng nhập.<br><br>2. **Tạo tòa soạn.** Nhận tên tòa soạn. Tạo bản ghi tòa soạn và tư cách Owner cho người tạo trong cùng một giao dịch. API danh sách trả các tòa soạn người dùng sở hữu hoặc tham gia cùng quyền của họ trong từng tòa.<br><br>3. **Cung cấp quyền cho các tính năng.** Chốt cùng #7 cách truyền ID tòa soạn và cách server kiểm tra quyền trên đối tượng thuộc tòa đó. Trả các quyền cần cho UI tạo bài, duyệt, đăng và quản lý thành viên. API xác định người dùng từ phiên đăng nhập.<br><br>4. **Xử lý dữ liệu cũ.** Chốt cách migrate workspace SQLite hiện tại và giữ bài, nguồn, cấu hình cùng lịch sử theo phạm vi được xác định. Chạy thử migration trên bản sao và kiểm tra chạy lại an toàn. | Nền tảng cho UC-03, UC-10 | API xác thực và tòa soạn, migration SQLite, dữ liệu mẫu cho frontend, kiểm thử quyền. |

## Nghiệm thu

- [ ] Tài khoản mới đăng ký và đăng nhập được. Username trùng trả lỗi rõ ràng.
- [ ] Tạo tòa soạn tên hợp lệ thì người tạo là Owner. Tạo thất bại không để lại tòa soạn hoặc membership dở dang.
- [ ] Một tài khoản có thể sở hữu hai tòa soạn. Người ngoài chỉ nhận dữ liệu của tòa họ có quyền.
- [ ] Có mẫu request/response cho Đông, Quỳnh và Dương để tích hợp.

## Liên quan

#7.
```

## N6.2 · API thêm thành viên và cấp quyền trong tòa soạn

**Assignee** `MocHuy`  
**GitHub** [#31](https://github.com/se373agenticengineering/nhom-19/issues/31)  
**Issue cha** #29

**Phụ thuộc khi tích hợp hoặc nghiệm thu**

- N6.1 · Đăng ký, tạo tòa soạn và kiểm quyền thành viên

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Thêm theo username.** Owner nhập username tài khoản đã đăng ký. Thành viên mới mặc định là Writer. Chuẩn hóa lookup giống đăng nhập và xử lý tài khoản chưa tồn tại, đã là thành viên hoặc đã là Owner.<br><br>2. **Cấp quyền theo tòa soạn.** Owner có thể cấp quyền Reviewer để duyệt hoặc trả sửa. Quyền đăng WordPress được cấp và thu hồi riêng. Các thay đổi áp dụng trong đúng tòa soạn.<br><br>3. **Kiểm tra trên máy chủ.** Giới hạn thao tác quản lý thành viên cho Owner. Kiểm tra quyền hiện hành cho lần gọi tiếp theo, kể cả khi người dùng đang mở màn hình cũ. Cung cấp lỗi rõ ràng cho frontend. | Nền tảng cho UC-05, UC-10 | API danh sách/thêm/cập nhật thành viên, kiểm thử quyền trên API và tài liệu lỗi cho frontend. |

## Nghiệm thu

- [ ] Một tài khoản là Owner ở tòa A và Writer ở tòa B. Quyền thay đổi ở B giữ nguyên quyền của tài khoản ở A.
- [ ] Writer mới có quyền soạn và gửi bài. Gọi API quản lý thành viên hoặc đăng WordPress bằng quyền Writer mặc định bị từ chối.
- [ ] Cấp Reviewer và cấp quyền đăng là hai thao tác độc lập. Thu hồi quyền đăng khiến yêu cầu đăng tiếp theo bị từ chối.

## Liên quan

#7.

## Phụ thuộc khi tích hợp hoặc nghiệm thu

- #30 · N6.1 · Đăng ký, tạo tòa soạn và kiểm quyền thành viên
```

## N6.3 · Giao diện đăng ký, tạo và chuyển tòa soạn

**Assignee** `donguit2006`  
**GitHub** [#32](https://github.com/se373agenticengineering/nhom-19/issues/32)  
**Issue cha** #29

**Phụ thuộc khi tích hợp hoặc nghiệm thu**

- N6.1 · Đăng ký, tạo tòa soạn và kiểm quyền thành viên

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Đăng ký và danh sách tòa soạn.** Sau khi đăng nhập hoặc hoàn tất đăng ký, cho người dùng thấy các tòa họ sở hữu hoặc tham gia. Khi chưa có tòa soạn, đưa thao tác Tạo tòa soạn ra ngay trong trạng thái rỗng.<br><br>2. **Tạo tòa soạn.** Form chỉ yêu cầu tên. Khi server trả kết quả thành công, mở danh sách bài viết của tòa mới. Hồ sơ thương hiệu, thành viên và WordPress được cấu hình sau trong Cài đặt.<br><br>3. **Chuyển tòa soạn.** Hiển thị tòa đang mở, cập nhật quyền và dữ liệu theo tòa được chọn. Xử lý trường hợp hết phiên hoặc quyền đã thay đổi. Giữ hướng giao diện hiện tại, mở vào danh sách bài và giữ các thao tác gần dữ liệu liên quan.<br><br>4. **Phát triển song song.** Dựng luồng với mẫu request/response của #7. Ghép API thật sau khi phần tài khoản và tòa soạn sẵn sàng. | Nền tảng cho UC-03, UC-10 | Luồng đăng ký, màn Tòa soạn của tôi, form tạo tòa soạn và chuyển tòa soạn qua API. |

## Nghiệm thu

- [ ] Người mới tạo được tòa soạn chỉ với tên và vào thẳng danh sách bài.
- [ ] Người tham gia hai tòa chuyển được qua lại và thấy dữ liệu cùng quyền tương ứng.
- [ ] Có trạng thái đang tải, lỗi tạo tòa soạn và chưa có tòa soạn. Lỗi tải hiển thị rõ để tránh lẫn với danh sách rỗng.

## Liên quan

#7.

## Phụ thuộc khi tích hợp hoặc nghiệm thu

- #30 · N6.1 · Đăng ký, tạo tòa soạn và kiểm quyền thành viên
```

## N6.4 · Giao diện quản lý thành viên theo username

**Assignee** `donguit2006`  
**GitHub** [#33](https://github.com/se373agenticengineering/nhom-19/issues/33)  
**Issue cha** #29

**Phụ thuộc khi tích hợp hoặc nghiệm thu**

- N6.2 · API thêm thành viên và cấp quyền trong tòa soạn
- N6.3 · Giao diện đăng ký, tạo và chuyển tòa soạn

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Danh sách thành viên.** Trong Cài đặt tòa soạn, Owner xem username, vai trò và quyền đăng WordPress của từng thành viên.<br><br>2. **Thêm thành viên.** Form nhận username và báo kết quả từ server. Thành viên mới hiện là Writer. Phân biệt tài khoản chưa tồn tại, đã có trong tòa và lỗi gửi yêu cầu.<br><br>3. **Cấp quyền.** Hiển thị rõ thao tác cấp Reviewer và cấp quyền đăng WordPress. Đọc lại quyền sau thay đổi. Khi API từ chối, giữ trạng thái đã được server xác nhận và hiển thị lý do.<br><br>4. **Phát triển song song.** Dùng dữ liệu mẫu theo #7 để làm màn và các trạng thái. Bước tích hợp cần API thành viên và shell tòa soạn. | Nền tảng cho UC-05, UC-10 | Màn Thành viên trong Cài đặt tòa soạn, thao tác thêm Writer và cấp/thu hồi quyền. |

## Nghiệm thu

- [ ] Owner thêm được một Writer và người được thêm thấy tòa soạn khi đăng nhập hoặc tải lại.
- [ ] Owner cấp quyền Reviewer mà quyền đăng WordPress vẫn giữ nguyên. Khi cấp hoặc thu hồi quyền đăng, giao diện cập nhật đúng theo API.
- [ ] Writer bị từ chối nếu gọi trực tiếp thao tác quản lý thành viên.

## Liên quan

#7.

## Phụ thuộc khi tích hợp hoặc nghiệm thu

- #31 · N6.2 · API thêm thành viên và cấp quyền trong tòa soạn
- #32 · N6.3 · Giao diện đăng ký, tạo và chuyển tòa soạn
```

## N6.5 · Tạo, sửa và gửi bài trong đúng tòa soạn

**Assignee** `wuindapoet`  
**GitHub** [#34](https://github.com/se373agenticengineering/nhom-19/issues/34)  
**Issue cha** #29

**Phụ thuộc khi tích hợp hoặc nghiệm thu**

- N6.1 · Đăng ký, tạo tòa soạn và kiểm quyền thành viên

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Hiển thị và tạo bài.** Tận dụng nút Tạo bài và màn soạn thảo hiện có. Owner và Writer có quyền tạo bài trong tòa đang mở. Backend lưu người tạo cùng tòa soạn của bài. Bản thảo thủ công có thể lưu trước khi cấu hình WordPress.<br><br>2. **Sửa và gửi duyệt.** Áp dụng quyền sửa theo #7. Hỗ trợ lưu nháp, gửi revision hiện tại, rút bài nếu trạng thái cho phép và tiếp tục sửa sau khi nhận góp ý.<br><br>3. **Bàn giao revision.** Khi nội dung đổi, cung cấp ID phiên bản mới và trạng thái các báo cáo cũ theo contract. Gửi mẫu bản thảo và revision cho Fact-checker, Editor và N5.<br><br>4. **Trạng thái giao diện.** Giữ nhãn dữ liệu mẫu và dữ liệu AI. Thể hiện rõ lưu thất bại, xung đột phiên bản và thao tác bị từ chối. #8 theo dõi luồng tạo và chỉnh sửa chung. | UC-03, UC-10 | Danh sách bài và luồng tạo/sửa/gửi duyệt theo tòa soạn, dữ liệu bài và revision mẫu cho Dương, Đông và Huy. |

## Nghiệm thu

- [ ] Owner và Writer tạo được bài bằng tài khoản riêng trong tòa được cấp quyền.
- [ ] Mở tòa A chỉ thấy bài của A. Tài khoản tòa B bị từ chối khi truy cập URL hoặc gọi API cho bài của A.
- [ ] Writer gửi bản nháp để duyệt. Sau khi trả sửa, lần gửi tiếp tham chiếu revision mới và báo cáo cũ không được tính cho revision mới.

## Liên quan

#7, #8.

## Phụ thuộc khi tích hợp hoặc nghiệm thu

- #30 · N6.1 · Đăng ký, tạo tòa soạn và kiểm quyền thành viên
```

## N6.6 · Kho nguồn và truy hồi theo từng tòa soạn

**Assignee** `elaine-tran-24`  
**GitHub** [#35](https://github.com/se373agenticengineering/nhom-19/issues/35)  
**Issue cha** #29

**Phụ thuộc khi tích hợp hoặc nghiệm thu**

- N6.1 · Đăng ký, tạo tòa soạn và kiểm quyền thành viên

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Gắn nguồn với tòa soạn.** Áp dụng phạm vi cho thao tác thêm nguồn, danh sách, chi tiết nguồn, snapshot và chunk. Chốt với Huy cách dùng lại dữ liệu nguồn cũ và nguồn demo.<br><br>2. **Truy hồi theo phạm vi.** Luồng viết và kiểm chứng nhận đúng kho nguồn của bài. Kết quả trả về có ID nguồn hoặc chunk, URL, trích đoạn và thông tin cấp độ nguồn theo contract hiện có.<br><br>3. **Bàn giao corpus thử.** Chuẩn bị hai tòa có chủ đề tương tự và mỗi bên có nguồn riêng. Dùng corpus này để kiểm truy hồi, trang Kho nguồn và tính riêng tư ở API. Phát triển retrieval và dữ liệu thử trước khi ghép API tòa soạn. | UC-02 | API và truy hồi theo tòa soạn, corpus thử cho hai tòa, nguồn mẫu có citation dùng cho Writer và Fact-checker. |

## Nghiệm thu

- [ ] Từ tòa A không đọc được nguồn riêng của tòa B bằng truy hồi hoặc mở trực tiếp ID nguồn.
- [ ] Bản thảo tại A dùng được citation hợp lệ từ A. Tra cứu nguồn trích dẫn trả về đúng snapshot.
- [ ] Dữ liệu demo giữ nhãn nguồn mẫu khi hiển thị và chạy kiểm thử.

## Liên quan

#7, #13, #14.

## Phụ thuộc khi tích hợp hoặc nghiệm thu

- #30 · N6.1 · Đăng ký, tạo tòa soạn và kiểm quyền thành viên
```

## N6.7 · Gắn báo cáo kiểm chứng đúng bài và phiên bản

**Assignee** `elaine-tran-24`  
**GitHub** [#36](https://github.com/se373agenticengineering/nhom-19/issues/36)  
**Issue cha** #29

**Phụ thuộc khi tích hợp hoặc nghiệm thu**

- N6.5 · Tạo, sửa và gửi bài trong đúng tòa soạn
- N6.6 · Kho nguồn và truy hồi theo từng tòa soạn

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Gắn kết quả tại backend.** Dùng ranh giới gắn báo cáo N3 → N5 hiện có. Bài, revision và bằng chứng đều phải thuộc đúng tòa soạn. Kiểm tra kết quả về muộn và giữ báo cáo trước đó cho lịch sử khi phù hợp.<br><br>2. **Giữ chính sách bằng chứng.** Với claim số liệu, áp dụng một nguồn Tier A hoặc hai nguồn Tier B độc lập theo chính sách hiện có. Giữ các lý do chưa đủ bằng chứng và vị trí claim để giao diện giải thích.<br><br>3. **Bàn giao báo cáo cho màn duyệt.** Cung cấp mẫu báo cáo đạt, chưa đủ nguồn và đã cũ sau khi sửa. Reviewer mở trích đoạn theo nhu cầu. Chuẩn bị contract và ca kiểm thử trước khi tích hợp bài thật. | UC-04, hỗ trợ UC-10 | Báo cáo kiểm chứng và panel bằng chứng theo revision, ca đạt/thiếu nguồn và ca báo cáo về muộn. |

## Nghiệm thu

- [ ] Có ca claim đủ bằng chứng và claim thiếu bằng chứng cho cùng một revision. Kết quả được gate và màn duyệt đọc nhất quán.
- [ ] Kết quả cho revision cũ bị từ chối khi bài đã thay đổi. Bằng chứng từ tòa khác bị từ chối.
- [ ] Người duyệt mở được nguồn phù hợp với claim và thấy lý do cần bổ sung bằng chứng.

## Liên quan

#7, #15.

## Phụ thuộc khi tích hợp hoặc nghiệm thu

- #34 · N6.5 · Tạo, sửa và gửi bài trong đúng tòa soạn
- #35 · N6.6 · Kho nguồn và truy hồi theo từng tòa soạn
```

## N6.8 · Hàng chờ và màn duyệt cho Owner hoặc Reviewer

**Assignee** `donguit2006`  
**GitHub** [#37](https://github.com/se373agenticengineering/nhom-19/issues/37)  
**Issue cha** #29

**Phụ thuộc khi tích hợp hoặc nghiệm thu**

- N6.5 · Tạo, sửa và gửi bài trong đúng tòa soạn
- N6.7 · Gắn báo cáo kiểm chứng đúng bài và phiên bản

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Hàng chờ theo tòa soạn.** Hiện bài đã gửi, tác giả và trạng thái. Owner hoặc Reviewer có quyền mở bản gửi. Writer xem được trạng thái và góp ý cho bài được phép truy cập.<br><br>2. **Ghép báo cáo.** Tận dụng báo cáo kiểm chứng của Dương và Editor độc lập trong #18. Hiện các trạng thái chưa chạy, đang chạy, chưa đạt, đã cũ và lỗi. Cho mở bằng chứng và chi tiết checklist khi cần.<br><br>3. **Thao tác duyệt.** Tích hợp duyệt và trả sửa theo quyền và phiên bản đã gửi. Hiện phản hồi của người duyệt ở bài của Writer. Chốt với Huy contract thao tác và lỗi, gồm trường hợp quyền đổi hoặc revision đã cũ.<br><br>4. **Tách thao tác đăng.** Sau khi nội dung được duyệt, màn hình hiển thị trạng thái phù hợp. Thao tác đăng xuất hiện theo quyền đăng và các điều kiện do server trả về. | UC-05, UC-10 | Hàng chờ và màn duyệt đúng tòa, báo cáo Editor theo revision, demo trả sửa và duyệt. |

## Nghiệm thu

- [ ] Writer gửi bài và Owner hoặc Reviewer được cấp quyền mở đúng bản gửi để duyệt hoặc trả sửa.
- [ ] Góp ý đến đúng bản thảo của Writer. Phiên bản mới cần kiểm và duyệt lại khi nội dung đổi.
- [ ] Màn duyệt thể hiện rõ thiếu báo cáo, báo cáo cũ và lỗi quyền. Reviewer chỉ có quyền duyệt không thể dùng thao tác đăng.

## Liên quan

#7, #9, #18.

## Phụ thuộc khi tích hợp hoặc nghiệm thu

- #34 · N6.5 · Tạo, sửa và gửi bài trong đúng tòa soạn
- #36 · N6.7 · Gắn báo cáo kiểm chứng đúng bài và phiên bản
```

## N6.9 · Áp dụng quyền tòa soạn vào duyệt và đăng WordPress

**Assignee** `MocHuy`  
**GitHub** [#38](https://github.com/se373agenticengineering/nhom-19/issues/38)  
**Issue cha** #29

**Phụ thuộc khi tích hợp hoặc nghiệm thu**

- N6.2 · API thêm thành viên và cấp quyền trong tòa soạn
- N6.5 · Tạo, sửa và gửi bài trong đúng tòa soạn
- N6.7 · Gắn báo cáo kiểm chứng đúng bài và phiên bản

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Quyết định duyệt.** Thay kiểm tra role toàn hệ thống ở luồng N5 bằng quyền theo tòa soạn. Owner trong Solo có thể tự duyệt đúng revision. Trong Team, Owner hoặc Reviewer được cấp quyền duyệt bài Writer theo chính sách đã chốt trong #7.<br><br>2. **Xác nhận và đăng.** Giữ luồng duyệt nội dung, sinh/kiểm JSON-LD, xác nhận payload và chủ động gửi. Owner có quyền đăng mặc định. Thành viên được cấp quyền đăng thực hiện theo chính sách tòa soạn, kể cả kiểm tra tại lần thực thi job.<br><br>3. **Cấu hình WordPress theo tòa.** Đọc đúng cấu hình và site đích của tòa sở hữu bài. Kiểm tra tòa, revision, payload, site và quyền ở thao tác liên quan. Giữ thông tin kết nối ở backend. Tận dụng adapter #21 và kiểm JSON-LD từ #20.<br><br>4. **Đối soát và chống trùng.** Giữ lịch sử job và audit. Khi timeout sau lần gửi, cho đối soát trạng thái trước khi quyết định bước tiếp. Chuẩn bị ca WordPress giả lập ngay trong lúc các màn giao diện đang phát triển. | UC-06, UC-10 | Approval Gate và job WordPress theo tòa soạn, kiểm thử quyền, revision, xác nhận chủ động và đối soát. |

## Nghiệm thu

- [ ] Owner Solo tự duyệt được bài của mình và có thể chủ động gửi đúng revision qua WordPress giả lập.
- [ ] Writer mặc định và Reviewer chỉ có quyền duyệt bị từ chối khi gọi API đăng. Quyền được cấp hoặc thu hồi có hiệu lực tại lần thực thi tiếp theo.
- [ ] Sửa bài sau duyệt hoặc thay site/payload khiến quyết định cũ không dùng được.
- [ ] WordPress giả lập ghi thành công rồi timeout. Đối soát xác định được bài đích và ghi nhận chỉ một lần tạo bài.

## Liên quan

#7, #20, #21.

## Phụ thuộc khi tích hợp hoặc nghiệm thu

- #31 · N6.2 · API thêm thành viên và cấp quyền trong tòa soạn
- #34 · N6.5 · Tạo, sửa và gửi bài trong đúng tòa soạn
- #36 · N6.7 · Gắn báo cáo kiểm chứng đúng bài và phiên bản
```

## N6.10 · Nghiệm thu luồng Solo và Team trên SQLite

**Assignee** `MocHuy`  
**GitHub** [#39](https://github.com/se373agenticengineering/nhom-19/issues/39)  
**Issue cha** #29

**Phụ thuộc khi tích hợp hoặc nghiệm thu**

- N6.3 · Giao diện đăng ký, tạo và chuyển tòa soạn
- N6.4 · Giao diện quản lý thành viên theo username
- N6.8 · Hàng chờ và màn duyệt cho Owner hoặc Reviewer
- N6.9 · Áp dụng quyền tòa soạn vào duyệt và đăng WordPress

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Kịch bản Solo.** Đăng ký, tạo tòa soạn bằng tên, tạo bản thảo, chạy kiểm chứng, xem báo cáo, tự duyệt, tạo JSON-LD và xác nhận gửi WordPress giả lập.<br><br>2. **Kịch bản Team.** Owner thêm Writer bằng username. Writer tạo bài và gửi duyệt. Owner hoặc Reviewer trả sửa. Writer gửi phiên bản mới, bài được duyệt và người có quyền chủ động đăng.<br><br>3. **Ca từ chối.** Thử Writer gọi API đăng khi chưa có quyền, thành viên tòa B mở tài nguyên của tòa A và kết quả đến muộn cho revision cũ. Kiểm tra quyền bị thu hồi khi phiên người dùng vẫn còn hiệu lực.<br><br>4. **Minh chứng.** Lưu link PR, lệnh chạy lại và kết quả thực tế. Dùng SQLite thử nghiệm, stub provider và WordPress giả lập. Chạy npm test, npm run build và npm run eval sau thay đổi chức năng. | UC-02, UC-03, UC-04, UC-05, UC-06, UC-10 | Bộ kịch bản demo, link PR và kết quả kiểm thử Solo, Team, tách dữ liệu và phục hồi lỗi. |

## Nghiệm thu

- [ ] Có thể chạy lại được cả hai kịch bản từ dữ liệu sạch.
- [ ] Có bằng chứng cho các ca từ chối quyền, revision cũ và WordPress timeout sau khi đã ghi.
- [ ] Kết quả minh họa ghi rõ dữ liệu nào đến từ stub hoặc fixture.

## Liên quan

#7.

## Phụ thuộc khi tích hợp hoặc nghiệm thu

- #32 · N6.3 · Giao diện đăng ký, tạo và chuyển tòa soạn
- #33 · N6.4 · Giao diện quản lý thành viên theo username
- #37 · N6.8 · Hàng chờ và màn duyệt cho Owner hoặc Reviewer
- #38 · N6.9 · Áp dụng quyền tòa soạn vào duyệt và đăng WordPress
```

## [UC-07] Lưu tiến độ, giới hạn chi phí và tiếp tục phép đo

**Assignee** `huunghiac`  
**GitHub** [#40](https://github.com/se373agenticengineering/nhom-19/issues/40)  
**Issue cha** #12

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Lưu tiến độ từng lượt.** Lưu prompt, lần lặp, model, cấu hình hoặc phiên bản snapshot trước/sau, kết quả và usage. Tạo khóa ổn định để nhận ra các lượt đã hoàn tất khi chạy lại.<br><br>2. **Dừng và tiếp tục.** Tiếp tục batch từ các lượt còn thiếu sau khi dừng tiến trình. Ghi cache hit, tiến độ và kết quả từng lượt để đối chiếu số lời gọi.<br><br>3. **Kiểm soát chi phí và lỗi.** Áp dụng giới hạn call/token, báo phần chưa hoàn tất khi chạm giới hạn. Dùng stub mô phỏng 429 và timeout, retry có giới hạn theo yêu cầu UC. Ghi lỗi từng lượt để các lượt khác có thể tiếp tục.<br><br>4. **Tích hợp.** Phát triển job độc lập theo contract answer engine #12. Khi cần lưu lịch sử theo tòa soạn, dùng quyền và phạm vi dữ liệu của N6. | UC-07, trọng tâm K4 | Job lưu trạng thái theo lượt, cache, resume, ngân sách và log thử nghiệm lỗi. |

## Nghiệm thu

- [ ] Dừng batch khoảng 50% rồi chạy lại. Log cho thấy các lượt đã hoàn tất có 0 lời gọi lặp.
- [ ] Khi hết ngân sách, hệ thống báo phần còn thiếu và dừng đúng giới hạn.
- [ ] Stub 429 hoặc timeout kiểm được retry và việc các lượt khác vẫn hoàn tất.

## Liên quan

#12.
```

## [UC-07] Nghiệm thu 5 chỉ số Visibility trước và sau

**Assignee** `huunghiac`  
**GitHub** [#41](https://github.com/se373agenticengineering/nhom-19/issues/41)  
**Issue cha** #12

**Phụ thuộc khi tích hợp hoặc nghiệm thu**

- [UC-07] Lưu tiến độ, giới hạn chi phí và tiếp tục phép đo

```markdown
| Chi tiết | UC | Bàn giao |
| --- | --- | --- |
| 1. **Cố định hai bộ snapshot.** Bộ trước chưa có bài của nhóm, bộ sau có thêm bài. Giữ cùng tập prompt, cấu hình model và các điều kiện đo. Chạy ít nhất ba lượt độc lập mỗi prompt cho mỗi điều kiện.<br><br>2. **Đánh giá parser.** Chuẩn bị 50 phản hồi được gán nhãn, gồm nhắc thương hiệu, tên viết tắt hoặc không dấu, chỉ nhắc đối thủ và nhận xét tiêu cực. Đo accuracy phát hiện nhắc thương hiệu và đối chiếu ngưỡng 90% của UC-07.<br><br>3. **Báo cáo phép đo.** Công bố Brand Mentions, Citation, Share of Voice, Sentiment, Prominence, mẫu số, mean/std và số lượt thiếu hoặc lỗi. Ghi rõ bộ snapshot và chế độ chạy để nhóm có thể tái lập.<br><br>4. **Kiểm tra sáu ca theo đề.** Ghi bằng chứng cho nhắc thương hiệu, alias, chỉ nhắc đối thủ, sắc thái tiêu cực, ngắt/resume và lỗi 429. Giữ đáp án trong evals/ và ghi đúng nhãn nguồn kết quả. | UC-07, K2, K4, K7 | Tập dữ liệu gán nhãn, báo cáo 5 chỉ số, trace có thể tái lập và bằng chứng các ca lỗi. |

## Nghiệm thu

- [ ] Có báo cáo thực tế cho 5 chỉ số và 50 phản hồi gán nhãn. Kết quả nêu rõ tiêu chí nào đạt và tiêu chí nào còn thiếu.
- [ ] Có trace cho phép đo trước/sau và các ca resume, giới hạn, lỗi provider.
- [ ] Chuẩn bị dữ liệu gán nhãn song song. Phần nghiệm thu đầy đủ cần answer engine #12 và job có thể tiếp tục.

## Liên quan

#12.

## Phụ thuộc khi tích hợp hoặc nghiệm thu

- #40 · [UC-07] Lưu tiến độ, giới hạn chi phí và tiếp tục phép đo
```
