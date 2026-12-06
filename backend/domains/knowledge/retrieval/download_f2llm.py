"""Tải và khởi tạo mô hình F2LLM embedding phục vụ chạy retrieval/vector search.

Hỗ trợ 2 kiến trúc model:
- codefuse-ai/F2LLM-v2-330M (330M params, dimension=896)
- codefuse-ai/F2LLM-v2-0.6B (0.6B params, dimension=1024)

File có thể chạy độc lập bằng CLI:
    python -m backend.domains.knowledge.retrieval.download_f2llm
hoặc import provider F2LLM330MEmbeddingProvider vào pipeline retrieval.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, List, Optional

# task instruction theo chuẩn model card F2LLM
QUERY_INSTRUCTION = (
    "Instruct: Given a question, retrieve passages that can help answer the question.\nQuery: "
)


class F2LLM330MEmbeddingProvider:
    """Embedding Provider adapter cho codefuse-ai/F2LLM-v2-330M.

    Tuân thủ đúng giao diện EmbeddingProvider Protocol của Folio:
    - provider_name: 'f2llm'
    - model_id: 'codefuse:f2llm-v2-330m'
    - dimension: 896
    - embed_query(query) -> List[float]
    - embed_passages(texts, batch_size=32) -> List[List[float]]
    """

    def __init__(
        self,
        model_name_or_path: str = "codefuse-ai/F2LLM-v2-330M",
        device: Optional[str] = None,
        dimension: int = 896,
    ) -> None:
        self.model_name_or_path = model_name_or_path
        self._model_id = "codefuse:f2llm-v2-330m"
        self._dimension = dimension
        self.device = device
        self._tokenizer: Any = None
        self._model: Any = None
        self._torch: Any = None
        self._f: Any = None

    @property
    def provider_name(self) -> str:
        return "f2llm"

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimension(self) -> int:
        return self._dimension

    def _ensure_model(self) -> None:
        if self._model is not None:
            return

        try:
            import torch
            import torch.nn.functional as f
            from transformers import AutoModel, AutoTokenizer
        except ImportError as err:
            raise ImportError(
                "Để chạy F2LLM local embedding, hãy cài đặt:\n"
                "    pip install torch transformers\n"
                f"Lỗi gốc: {err}"
            ) from err

        self._torch = torch
        self._f = f

        if not self.device or self.device == "auto":
            self.device = "cuda" if torch.cuda.is_available() else "cpu"

        dtype = torch.bfloat16 if (self.device.startswith("cuda") and torch.cuda.is_bf16_supported()) else torch.float32
        print(f"[F2LLM] Đang nạp model '{self.model_name_or_path}' trên device '{self.device}'...")
        try:
            self._tokenizer = AutoTokenizer.from_pretrained(self.model_name_or_path, local_files_only=True)
            self._model = AutoModel.from_pretrained(
                self.model_name_or_path,
                torch_dtype=dtype,
                local_files_only=True,
            ).to(self.device)
        except Exception:
            self._tokenizer = AutoTokenizer.from_pretrained(self.model_name_or_path)
            self._model = AutoModel.from_pretrained(
                self.model_name_or_path,
                torch_dtype=dtype,
            ).to(self.device)
        self._model.eval()
        print(f"[F2LLM] Khởi tạo model thành công ({self.model_name_or_path}).")

    def _encode_sentences(self, sentences: List[str], batch_size: int = 32) -> List[List[float]]:
        self._ensure_model()
        torch = self._torch
        f = self._f

        all_embeddings: List[List[float]] = []

        with torch.no_grad():
            for i in range(0, len(sentences), batch_size):
                batch_texts = sentences[i : i + batch_size]
                inputs = self._tokenizer(
                    batch_texts,
                    padding=True,
                    truncation=True,
                    max_length=512,
                    return_tensors="pt",
                ).to(self.device)

                outputs = self._model(**inputs)
                last_hidden_state = outputs.last_hidden_state

                # Lấy vector tại vị trí token EOS cuối cùng theo đúng chuẩn model card F2LLM
                eos_positions = inputs.attention_mask.sum(dim=1) - 1
                batch_size_curr = len(batch_texts)
                raw_emb = last_hidden_state[
                    torch.arange(batch_size_curr, device=self.device), eos_positions
                ]

                # Chuẩn hóa L2 norm
                normed_emb = f.normalize(raw_emb.float(), p=2, dim=1)
                all_embeddings.extend(normed_emb.cpu().tolist())

        return all_embeddings

    def embed_query(self, query: str) -> List[float]:
        formatted_query = f"{QUERY_INSTRUCTION}{query.strip()}"
        vectors = self._encode_sentences([formatted_query], batch_size=1)
        return vectors[0]

    def embed_passages(self, texts: List[str], batch_size: int = 32) -> List[List[float]]:
        if not texts:
            return []
        return self._encode_sentences(texts, batch_size=batch_size)


def download_model(model_name: str = "codefuse-ai/F2LLM-v2-330M") -> None:
    """Tải trước model và tokenizer về máy."""
    print("=" * 60)
    print(f"Bắt đầu tải model: {model_name}")
    print("Mô hình sẽ được cache tự động bởi Hugging Face.")
    print("=" * 60)

    try:
        import torch
        from transformers import AutoModel, AutoTokenizer
    except ImportError:
        print("LỖI: Chưa cài đặt 'torch' hoặc 'transformers'.")
        print("Hãy chạy lệnh sau trong terminal:")
        print("    pip install torch transformers")
        sys.exit(1)

    print(f"1. Tải tokenizer cho '{model_name}'...")
    tokenizer = AutoTokenizer.from_pretrained(model_name)
    print("   Tokenizer tải xong.")

    print(f"2. Tải weights cho '{model_name}'...")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    dtype = torch.bfloat16 if (device.startswith("cuda") and torch.cuda.is_bf16_supported()) else torch.float32
    model = AutoModel.from_pretrained(model_name, torch_dtype=dtype)
    print(f"   Model tải xong ({device}, dtype={dtype}).")

    print("\n3. Chạy thử nghiệm embedding kiểm chứng kết quả:")
    provider = F2LLM330MEmbeddingProvider(model_name_or_path=model_name, device=device)
    provider._tokenizer = tokenizer
    provider._model = model.to(device)
    provider._torch = torch
    import torch.nn.functional as f
    provider._f = f

    sample_query = "What is F2LLM used for?"
    sample_docs = [
        "We present F2LLM, a family of fully open embedding LLMs that achieve a strong balance.",
        "Trà xanh Thái Nguyên có hương cốm non tự nhiên và vị chát dịu ngọt hậu.",
    ]

    q_vec = provider.embed_query(sample_query)
    doc_vecs = provider.embed_passages(sample_docs)

    print(f" - Chiều vector query: {len(q_vec)} (kỳ vọng 896 cho bản 330M)")
    print(f" - Số lượng passages: {len(doc_vecs)}, mỗi vector: {len(doc_vecs[0])}")

    # Tính cosine similarity bằng dot product do đã normalize L2
    sim_0 = sum(q * d for q, d in zip(q_vec, doc_vecs[0]))
    sim_1 = sum(q * d for q, d in zip(q_vec, doc_vecs[1]))
    print(f" - Độ tương đồng với doc 1 (tiếng Anh liên quan): {sim_0:.4f}")
    print(f" - Độ tương đồng với doc 2 (chè Thái Nguyên): {sim_1:.4f}")
    print("=" * 60)
    print("HOÀN TẤT! Mô hình đã sẵn sàng trong máy của bạn.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Tải model F2LLM embedding về máy")
    parser.add_argument(
        "--model",
        default="codefuse-ai/F2LLM-v2-330M",
        help="Tên model trên HuggingFace (mặc định: codefuse-ai/F2LLM-v2-330M)",
    )
    args = parser.parse_args()
    download_model(args.model)


if __name__ == "__main__":
    main()
