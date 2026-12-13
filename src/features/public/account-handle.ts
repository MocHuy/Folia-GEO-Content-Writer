// New handles follow Folia's Instagram-style naming rules. Existing logins remain valid.
export const HANDLE_RULES = 'Tên tài khoản cần từ 1 đến 30 ký tự, chỉ gồm a-z, A-Z, 0-9, . và _. Không có khoảng trắng hoặc dấu tiếng Việt; không bắt đầu/kết thúc bằng . và không có hai dấu . liên tiếp. Tên không phân biệt chữ hoa/thường và phải chưa được sử dụng.';
export const validHandle = (value: string) => /^(?=.{1,30}$)(?!\.)(?!.*\.\.)(?!.*\.$)[a-zA-Z0-9._]+$/.test(value) && !/\s/.test(value);
