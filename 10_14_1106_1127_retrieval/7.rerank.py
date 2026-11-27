import os
from math import exp

import requests

base_url = "https://labiv-llm.z.cs.kookmin.ac.kr"
ID = os.environ["LABIV_API_ID"]
PASSWORD = os.environ["LABIV_API_PASSWORD"]


def sigmoid(score):
    if score >= 0:
        return 1 / (1 + exp(-score))
    exp_score = exp(score)
    return exp_score / (1 + exp_score)


path = "/v1/rerank"
payload = {
    "model": "bge-reranker-v2-m3",
    "query": "대한민국의 수도는 어디인가?",
    "documents": [
      "서울은 대한민국의 수도이다.",
      "파리는 프랑스의 수도이다.",
      "고양이는 포유류이다."
    ],
    "top_n": 3,
}

response = requests.post(
    f"{base_url}{path}", auth=(ID, PASSWORD), json=payload, timeout=60
)
response.raise_for_status()
for rank, result in enumerate(response.json()["results"], start=1):
    document = payload["documents"][result["index"]]
    score = result["relevance_score"]
    print(f"{rank}위 {document}")
    print(f"원점수: {score:.4f}, sigmoid: {sigmoid(score):.6f}")
