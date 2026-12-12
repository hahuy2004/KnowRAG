"""Small, versioned Vietnamese/English synthetic retrieval evaluation, not a quality certification."""

import json
import math
import time
from pathlib import Path
from uuid import uuid4

CORPUS = {
    "solar": "Điện mặt trời dùng các tấm quang điện chuyển ánh sáng thành điện năng. Nguồn năng lượng tái tạo này không đốt than.",
    "refund": "Khách hàng được hoàn tiền trong vòng ba mươi ngày sau khi mua hàng nếu sản phẩm còn nguyên vẹn. Cần xuất trình hóa đơn.",
    "backup": "Dữ liệu được sao lưu mỗi đêm lúc hai giờ sáng. Bản sao lưu được giữ ba mươi ngày ở một kho riêng.",
    "leave": "Nhân viên chính thức có mười hai ngày nghỉ phép có lương mỗi năm. Đơn nghỉ cần gửi cho quản lý trước ba ngày.",
    "encryption": "Hệ thống mã hóa dữ liệu lưu trữ bằng AES-256. Kết nối truyền dữ liệu dùng TLS để bảo vệ nội dung.",
    "garden": "Cây cà chua cần đất thoát nước và ánh nắng. Tưới nước vào gốc vào sáng sớm, tránh làm ướt lá.",
    "ocean": "Cá voi xanh là động vật có vú sống dưới đại dương. Chúng hô hấp bằng phổi và ăn các loài nhuyễn thể nhỏ.",
    "cookies": "Phiên đăng nhập dùng cookie HttpOnly. Yêu cầu thay đổi dữ liệu phải có token CSRF và Origin tin cậy.",
}
QUERIES = [
    ("q01", "Tấm quang điện tạo ra loại năng lượng gì?", ["solar"]),
    ("q02", "Can I get my money back after purchasing a product?", ["refund"]),
    ("q03", "Khi nào dữ liệu được sao lưu?", ["backup"]),
    ("q04", "How many paid vacation days does an employee have?", ["leave"]),
    ("q05", "Dữ liệu lưu trữ được bảo vệ bằng thuật toán nào?", ["encryption"]),
    ("q06", "How should I water tomato plants?", ["garden"]),
    ("q07", "Cá voi xanh thở bằng gì?", ["ocean"]),
    ("q08", "Which safeguards protect state-changing authenticated requests?", ["cookies"]),
    ("q09", "Chính sách thời hạn hoàn tiền và lưu bản sao lưu là gì?", ["refund", "backup"]),
    ("q10", "Bảo vệ dữ liệu khi truyền và bảo vệ phiên đăng nhập?", ["encryption", "cookies"]),
]


def metrics(ranking, relevant, k=5):
    ranking = list(dict.fromkeys(ranking))[:k]
    relevant = set(relevant)
    found = [1 if identity in relevant else 0 for identity in ranking]
    recall = sum(found) / len(relevant)
    reciprocal = next((1 / rank for rank, found_it in enumerate(found, 1) if found_it), 0)
    dcg = sum(value / math.log2(rank + 1) for rank, value in enumerate(found, 1))
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(k, len(relevant)) + 1))
    return {"recall_at_5": recall, "mrr_at_5": reciprocal, "ndcg_at_5": dcg / ideal}


def wait_index(client, base, ids, *, timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = client.get(base + "/search/sources")
        assert response.status_code == 200, response.text
        states = {item["source_id"]: item for item in response.json()["items"]}
        if all(identity in states and states[identity]["status"] == "ready" for identity in ids):
            return states
        failures = [item for identity, item in states.items() if identity in ids and item["status"] in {"failed", "degraded"}]
        assert not failures, failures
        time.sleep(0.25)
    raise AssertionError("Timed out waiting for real model/index publication")


def evaluate(client, notebook, output: Path):
    base = f"/api/v1/notebooks/{notebook}"
    source_ids = {}
    for key, text in CORPUS.items():
        response = client.post(base + "/sources", files={
            "files": (f"eval-{key}.txt", text.encode(), "text/plain"),
        }, headers={"Idempotency-Key": str(uuid4())})
        assert response.status_code == 202, response.text
        source_ids[key] = response.json()["items"][0]["id"]
    states = wait_index(client, base, list(source_ids.values()))
    reverse = {identity: key for key, identity in source_ids.items()}
    report = {"corpus": "stage4-synthetic-vi-en-v1", "documents": len(CORPUS), "queries": len(QUERIES),
              "relevance_level": "source", "k": 5, "candidates": 60,
              "query_set": [{"id": key, "query": query, "qrels": relevant} for key, query, relevant in QUERIES],
              "scope": list(CORPUS), "modes": {}}
    for mode in ("bm25", "dense", "hybrid"):
        runs = []
        for query_id, query, qrels in QUERIES:
            response = client.post(base + "/search", json={
                "query": query, "mode": mode, "top_k": 5, "expand": False, "source_ids": list(source_ids.values()),
            })
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["used_mode"] == mode and not result["degraded"], result
            assert result["indexed_sources"] == len(CORPUS)
            ranking = list(dict.fromkeys(reverse[hit["source_id"]] for hit in result["results"]))
            runs.append({"query_id": query_id, "ranking": ranking, "elapsed_ms": result["elapsed_ms"], **metrics(ranking, qrels)})
        report["modes"][mode] = {
            **{metric: round(sum(run[metric] for run in runs) / len(runs), 4)
               for metric in ("recall_at_5", "mrr_at_5", "ndcg_at_5")},
            "mean_ms": round(sum(run["elapsed_ms"] for run in runs) / len(runs), 2), "runs": runs,
        }
    # Exact source selection is checked against the same real corpus/index.
    selected = client.post(base + "/search", json={
        "query": "Hoàn tiền và sao lưu", "source_ids": [source_ids["backup"]], "mode": "hybrid",
    }).json()
    assert selected["results"] and all(hit["source_id"] == source_ids["backup"] for hit in selected["results"])
    assert client.post(base + "/search", json={"query": "data", "source_ids": []}).json()["results"] == []
    report["source_selection_passed"] = True
    report["real_embedding"] = True
    report["ready_sources"] = len(states)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report, source_ids
