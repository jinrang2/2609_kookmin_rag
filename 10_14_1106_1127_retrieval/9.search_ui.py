"""9강에서 Elasticsearch에 색인된 청크를 브라우저로 조회합니다."""

import os
import re

import streamlit as st
from elasticsearch import ApiError, Elasticsearch, TransportError
from elasticsearch.helpers import scan


VECTOR_INDEX = "rag-miracl-ko-bge-m3-title-body"
PREVIEW_LIMIT = 25

CHUNK_TABLE = st.components.v2.component(
    "search_lab_chunk_table",
    html="""
<div class="chunk-grid">
  <table aria-label="색인된 청크 목록">
    <thead><tr><th scope="col">제목</th><th scope="col">청크 ID</th><th scope="col">내용</th></tr></thead>
    <tbody></tbody>
  </table>
</div>
""",
    css="""
.chunk-grid {
  max-height: 400px;
  overflow: auto;
  border: 1px solid var(--st-border-color);
  border-radius: var(--st-base-radius);
}
table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 0.875rem; }
th, td { padding: 0.5rem; text-align: left; border-bottom: 1px solid var(--st-border-color); }
th { position: sticky; top: 0; z-index: 1; background: var(--st-secondary-background-color); }
th:nth-child(-n+2), td:nth-child(-n+2) { width: 1%; white-space: nowrap; }
th:last-child, td:last-child { width: 100%; }
td:last-child > div { width: 0; min-width: 100%; }
td:last-child > div, label > span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
label { display: flex; align-items: center; gap: 0.4rem; }
label > span { max-width: min(35vw, 24rem); }
input { accent-color: var(--st-primary-color); }
tbody tr, label { cursor: pointer; }
tbody tr:hover { background: var(--st-secondary-background-color); }
tbody tr:has(input:checked) {
  background: color-mix(in srgb, var(--st-primary-color) 12%, var(--st-background-color));
}
""",
    js="""
export default function ({ data, parentElement, setStateValue }) {
  const tbody = parentElement.querySelector("tbody");
  const rows = data.rows.map(({ title, id, text }) => {
    const row = document.createElement("tr");
    const label = document.createElement("label");
    const input = document.createElement("input");
    const titleText = document.createElement("span");
    input.type = "radio";
    input.name = "chunk";
    input.checked = id === data.selectedId;
    input.setAttribute("aria-label", title + " · " + id);
    input.onchange = () => setStateValue("chunk_id", id);
    titleText.textContent = title;
    titleText.title = title;
    label.append(input, titleText);
    row.insertCell().append(label);
    row.insertCell().textContent = id;
    const excerpt = document.createElement("div");
    excerpt.textContent = text;
    row.insertCell().append(excerpt);
    row.onclick = (event) => {
      if (!event.target.closest("label") && !input.checked) input.click();
    };
    return row;
  });
  tbody.replaceChildren(...rows);
}
""",
)


@st.cache_resource(scope="session", on_release=lambda client: client.close())
def connect(password):
    return Elasticsearch(
        "https://localhost:9200",
        basic_auth=("elastic", password),
        verify_certs=False,
        ssl_show_warn=False,
        request_timeout=10,
        max_retries=0,
    )


def get_chunks(client, index, chunk_ids):
    if not chunk_ids:
        return {}
    docs = client.mget(index=index, ids=list(chunk_ids), source=["title", "text"])["docs"]
    return {doc["_id"]: doc["_source"] for doc in docs if doc.get("found")}


def chunk_id_sort_key(chunk_id):
    doc_id, _, number = chunk_id.partition("#")
    if doc_id.isdecimal() and number.isdecimal():
        return False, int(doc_id), int(number), chunk_id
    return True, 0, 0, chunk_id


def format_chunk_text(text):
    return re.sub(r"(\.[”’\"」』)\]]*)(?:[ \t]+(?=\S)|(?=[가-힣]))", r"\1\n", text)


def render_index(client):
    st.header("색인된 데이터")
    st.caption(f"인덱스 `{VECTOR_INDEX}`")
    search_col, doc_col, page_col = st.columns([3, 1, 1])
    keyword = search_col.text_input("제목+내용으로 찾기", placeholder="예: 나리마스 산원", key="index-title").strip()
    doc_number = doc_col.text_input("문서 번호", placeholder="예: 64649", key="index-doc").strip()
    if doc_number and not doc_number.isdecimal():
        st.warning("문서 번호는 청크 ID에서 # 앞에 있는 숫자만 입력하세요.")
        return
    filter_key = f"{doc_number}:{keyword}"
    query = {"multi_match": {"query": keyword, "fields": ["title", "text"]}} if keyword else {"match_all": {}}
    hits = scan(client, index=VECTOR_INDEX, query={"query": query, "_source": ["title"]})
    matches = sorted(
        (hit for hit in hits if not doc_number or hit["_id"].partition("#")[0] == doc_number),
        key=lambda hit: chunk_id_sort_key(hit["_id"]),
    )
    total = len(matches)
    if not total:
        st.info("표시할 청크가 없습니다.")
        return
    page_count = (total + PREVIEW_LIMIT - 1) // PREVIEW_LIMIT
    page = page_col.number_input("페이지", 1, page_count, 1, step=1, key=f"index-page:{filter_key}")
    offset = (page - 1) * PREVIEW_LIMIT
    chunk_ids = [hit["_id"] for hit in matches[offset:offset + PREVIEW_LIMIT]]
    st.caption(f"검색된 청크 {total:,}개 중 {offset + 1:,}–{offset + len(chunk_ids):,}번째 · {page}/{page_count} 페이지")
    sources = get_chunks(client, VECTOR_INDEX, chunk_ids)
    chunks = {chunk_id: sources[chunk_id] for chunk_id in chunk_ids if chunk_id in sources}
    if not chunks:
        st.info("표시할 청크가 없습니다.")
        return
    table_key = f"index-results:{filter_key}:{page}"
    first_id = next(iter(chunks))
    selected_id = st.session_state.get(table_key, {}).get("chunk_id")
    result = CHUNK_TABLE(
        data={
            "rows": [{"title": source["title"], "id": chunk_id, "text": source["text"]}
                     for chunk_id, source in chunks.items()],
            "selectedId": selected_id if selected_id in chunks else first_id,
        },
        key=table_key,
        default={"chunk_id": first_id},
        on_chunk_id_change=lambda: None,
    )
    chunk_id = result.chunk_id if result.chunk_id in chunks else first_id
    chunk = chunks[chunk_id]
    st.subheader("청크 본문")
    with st.container(border=True):
        st.caption("제목")
        st.text(chunk["title"])
        st.caption(f"청크 ID · {chunk_id}")
        st.caption("내용")
        st.text(format_chunk_text(chunk["text"]))


def main():
    st.set_page_config(page_title="검색 검증 도구", layout="wide")
    st.title("검색 검증 도구")
    password = os.getenv("ES_PASSWORD")
    if not password:
        st.error(".env에 ES_PASSWORD를 설정한 뒤 앱을 실행하세요.")
        return

    try:
        render_index(connect(password))
    except ApiError as error:
        st.error(f"Elasticsearch 요청 실패 · HTTP {error.status_code}")
    except TransportError:
        st.error("Elasticsearch에 연결할 수 없습니다. 서버 실행 상태를 확인하세요.")


if __name__ == "__main__":
    main()
