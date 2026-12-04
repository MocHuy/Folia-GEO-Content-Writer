# Folio GEO Agent - Backend Container
FROM python:3.11-slim

# Thiết lập thư mục làm việc
WORKDIR /app

# Cài đặt các gói hệ thống cần thiết
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Cài đặt thư viện Python
COPY requirements.txt .
ARG TORCH_VERSION=2.6.0
ARG TORCH_INDEX_URL=https://download.pytorch.org/whl/cu126
RUN pip install --no-cache-dir torch==${TORCH_VERSION} --index-url ${TORCH_INDEX_URL}
RUN pip install --no-cache-dir -r requirements.txt
RUN python -c "import torch, transformers; assert torch.version.cuda, 'CUDA-enabled PyTorch required'"

# Sao chép mã và dữ liệu cần cho runtime
COPY backend ./backend
COPY data ./data
COPY evals ./evals
COPY contracts ./contracts
COPY config ./config
COPY skills ./skills

# Mở cổng Backend
EXPOSE 3001

# Lệnh khởi chạy ứng dụng FastAPI
CMD ["python", "-m", "backend"]
