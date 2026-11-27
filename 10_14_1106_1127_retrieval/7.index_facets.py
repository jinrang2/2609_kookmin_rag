"""기존 BM25 및 벡터 인덱스에 제목별 분류를 채웁니다."""

import json
import os
from pathlib import Path

from elasticsearch import Elasticsearch


INDICES = ["rag-miracl-ko-bm25", "rag-miracl-ko-bge-m3-title-body"]
FACET_FIELDS = {"topic": {"type": "keyword"}, "article_type": {"type": "keyword"}}


def index_facets(client, indices, facets_by_title):
    client.indices.put_mapping(index=indices, properties=FACET_FIELDS)
    return client.update_by_query(
        index=indices,
        refresh=True,
        script={
            "lang": "painless",
            "source": """
                def facets = params.facets.get(ctx._source.title);
                if (facets == null ||
                    (ctx._source.topic == facets.topic &&
                     ctx._source.article_type == facets.article_type)) {
                    ctx.op = 'noop';
                } else {
                    ctx._source.topic = facets.topic;
                    ctx._source.article_type = facets.article_type;
                }
            """,
            "params": {"facets": facets_by_title},
        },
    )


def main():
    path = Path(__file__).with_name("dataset") / "facets-by-title.json"
    facets_by_title = json.loads(path.read_text(encoding="utf-8"))
    with Elasticsearch(
        "https://localhost:9200",
        basic_auth=("elastic", os.environ["ES_PASSWORD"]),
        verify_certs=False,
        ssl_show_warn=False,
        request_timeout=120,
    ) as client:
        result = index_facets(client, INDICES, facets_by_title)
    print(f"분류 갱신: {result['updated']}개 청크 · 변경 없음: {result['noops']}개")


if __name__ == "__main__":
    main()
