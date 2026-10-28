"""Public request errors with messages safe to return to the local client."""


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def text(value, label, minimum=1, maximum=200):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= maximum:
        raise ApiError(400, f"{label} cần từ {minimum} đến {maximum} ký tự.")
    return value.strip()
