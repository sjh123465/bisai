"""自定义词书 API 测试：鉴权、三种格式解析、去重、用户隔离、删除。"""
from app.services.vocab_service import VocabValidationError, parse_wordbook


def _upload(client, headers, name, content):
    return client.post("/api/vocab/books", headers=headers, files={"file": (name, content, "text/plain")})


def test_vocab_books_require_login(client):
    assert client.get("/api/vocab/books").status_code == 401
    assert client.post("/api/vocab/books", files={"file": ("a.txt", b"a n. A", "text/plain")}).status_code == 401


def test_vocab_parse_formats():
    content = "abandon\tabandon vt. 放弃\nbook, n. 书\napple [ˈæpl] n. 苹果\n".encode("utf-8")
    name, words = parse_wordbook(content, "我的词书.txt")
    assert name == "我的词书"
    assert [w["w"] for w in words] == ["abandon", "book", "apple"]
    assert words[1]["t"] == "n. 书" and words[2]["p"] == "ˈæpl"

    csv_text = b"word,meaning,phonetic\nbook,v. \xe9\xa2\x84\xe8\xae\xa2,/b\xca\x8ak/\nbook,dup,"
    name, words = parse_wordbook(csv_text, "wb.csv")
    assert len(words) == 1 and words[0]["w"] == "book" and words[0]["p"] == "/bʊk/"

    payload = (
        '{"name": "JSON词书", "words": ['
        '{"word": "run", "meaning": "v. 跑", "phonetic": "rʌn"}, {"w": "run", "t": "dup"}]}'
    )
    name, words = parse_wordbook(payload.encode("utf-8"), "x.json")
    assert name == "JSON词书" and len(words) == 1 and words[0]["w"] == "run"

    # qwerty-learner 风格（name=单词, trans=释义数组, usphone=音标）
    qwerty = '[{"name": "cancel", "trans": ["vt. 取消"], "usphone": "kænsl"}]'
    name, words = parse_wordbook(qwerty.encode("utf-8"), "q.json")
    assert words[0]["w"] == "cancel" and words[0]["t"] == "vt. 取消" and words[0]["p"] == "kænsl"

    for raw, fname in ((b"no valid words", "bad.txt"), (b"{}", "a.exe"), (b"[]", "empty.json")):
        try:
            parse_wordbook(raw, fname)
            raise AssertionError(f"应该解析失败: {fname}")
        except VocabValidationError:
            pass


def test_vocab_upload_list_get_delete_and_isolation(client, student_headers, teacher_headers):
    content = "abandon\tabandon v. 放弃\nbound\ta. 必定的\n".encode("utf-8")
    resp = _upload(client, student_headers, "我的四级补漏.txt", content)
    assert resp.status_code == 200, resp.text
    book = resp.json()["book"]
    assert book["count"] == 2 and book["name"] == "我的四级补漏"

    listed = client.get("/api/vocab/books", headers=student_headers)
    assert listed.status_code == 200
    assert any(b["id"] == book["id"] for b in listed.json()["books"])

    got = client.get(f"/api/vocab/books/{book['id']}", headers=student_headers)
    assert got.status_code == 200
    data = got.json()
    assert data["book"]["id"] == book["id"]
    assert [w["w"] for w in data["words"]] == ["abandon", "bound"]

    # 其他用户看不到、删不掉
    assert client.get(f"/api/vocab/books/{book['id']}", headers=teacher_headers).status_code == 404
    assert client.delete(f"/api/vocab/books/{book['id']}", headers=teacher_headers).status_code == 404

    assert client.delete(f"/api/vocab/books/{book['id']}", headers=student_headers).status_code == 200
    assert client.get(f"/api/vocab/books/{book['id']}", headers=student_headers).status_code == 404


def test_vocab_upload_rejects_invalid(client, student_headers):
    assert _upload(client, student_headers, "bad.txt", b"not a wordbook").status_code == 400
    assert _upload(client, student_headers, "bad.exe", "abandon v. 放弃".encode()).status_code == 400
    assert _upload(client, student_headers, "big.txt", b"a n. x\n" * 300000).status_code == 400
