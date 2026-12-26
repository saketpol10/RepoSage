import json
from datetime import datetime, timedelta

from app.api import repos
from app.core.config import settings
from app.models.models import ChatMessage, ChatSession, Repository
from app.services import ingestion, retrieval


def add_repo(client, auth):
    r = client.post(
        "/api/repos", json={"name": "w", "github_url": "https://github.com/o/w"}, headers=auth
    )
    assert r.status_code == 201
    return r.json()["id"]


def ask(client, auth, repo_id, query, session_id=None):
    r = client.post(
        "/api/chat/stream",
        json={"repo_id": repo_id, "query": query, "session_id": session_id},
        headers={**auth, "Origin": "http://localhost:3000"},
    )
    events = [json.loads(x[6:]) for x in r.text.split("\n") if x.startswith("data: ")]
    return r, events


def test_auth(client, signup):
    auth = signup()
    assert client.get("/api/auth/me", headers=auth).json()["username"] == "ada"
    assert client.get("/api/repos").status_code in (401, 403)
    assert client.get("/api/repos", headers={"Authorization": "Bearer x"}).status_code == 401
    bad = {"email": "ada@example.com", "password": "nope"}
    assert client.post("/api/auth/login", json=bad).status_code == 401


def test_short_password_rejected(client):
    body = {"email": "b@example.com", "username": "b", "password": "short"}
    assert client.post("/api/auth/register", json=body).status_code == 422


def test_index_chat_and_follow_up(client, signup, llm):
    auth = signup()
    rid = add_repo(client, auth)
    repo = client.get(f"/api/repos/{rid}", headers=auth).json()
    assert (repo["status"], repo["file_count"]) == ("indexed", 2)

    r, events = ask(client, auth, rid, "how does login work")
    assert [e["type"] for e in events] == ["sources", "token", "token", "done"]
    # Browsers can only read the session id if CORS exposes it
    assert "x-session-id" in r.headers["access-control-expose-headers"].lower()

    ask(client, auth, rid, "and then?", int(r.headers["x-session-id"]))
    sent = [m["content"] for m in llm.calls[1]]
    assert "how does login work" in sent and "answer 1!" in sent


def test_context_has_line_numbers(client, signup, llm):
    auth = signup()
    ask(client, auth, add_repo(client, auth), "login user")
    assert "2 |     return check_password(user)" in llm.calls[0][-1]["content"]


def test_broad_question_includes_readme_intro(client, signup, llm):
    auth = signup()
    _, events = ask(client, auth, add_repo(client, auth), "zzz qqq?")
    assert "README.md" in [s["file_path"] for s in events[0]["sources"]]


def test_llm_failure_is_reported_and_not_saved(client, signup, llm, db_session):
    auth = signup()
    rid = add_repo(client, auth)
    llm.error = RuntimeError("secret detail")
    r, events = ask(client, auth, rid, "login")
    assert events[-1]["type"] == "error"
    assert "secret detail" not in r.text
    assert db_session().query(ChatMessage).filter_by(role="assistant").count() == 0

    # The failed turn must not break the pairing of later history
    llm.error = None
    sid = int(r.headers["x-session-id"])
    ask(client, auth, rid, "second", sid)
    ask(client, auth, rid, "third", sid)
    roles = [m["role"] for m in llm.calls[-1]]
    assert roles == ["system", "user", "assistant", "user"]
    assert llm.calls[-1][1]["content"] == "second"


def test_users_are_isolated(client, signup, llm):
    a, b = signup("ada"), signup("bob")
    rid = add_repo(client, a)
    assert client.get(f"/api/repos/{rid}", headers=b).status_code == 404
    assert client.delete(f"/api/repos/{rid}", headers=b).status_code == 404
    assert ask(client, b, rid, "login")[0].status_code == 404


def test_session_belongs_to_one_repo(client, signup, llm):
    auth = signup()
    first, second = add_repo(client, auth), add_repo(client, auth)
    r, _ = ask(client, auth, first, "login")
    assert ask(client, auth, second, "login", int(r.headers["x-session-id"]))[0].status_code == 404


def test_unknown_repo_rejected_up_front(client, signup, monkeypatch):
    def missing(url, token=""):
        raise ValueError("Repository not found")

    auth = signup()
    monkeypatch.setattr(repos, "check_github_repo", missing)
    r = client.post("/api/repos", json={"name": "x", "github_url": "x"}, headers=auth)
    assert (r.status_code, r.json()["detail"]) == (400, "Repository not found")
    assert client.get("/api/repos", headers=auth).json() == []


def test_interrupted_indexing_becomes_failed(client, signup, db_session):
    auth = signup()
    rid = add_repo(client, auth)
    db = db_session()
    repo = db.get(Repository, rid)
    repo.status, repo.created_at = "indexing", datetime.utcnow() - timedelta(minutes=11)
    db.commit()
    assert client.get("/api/repos", headers=auth).json()[0]["status"] == "failed"


def test_indexing_past_deadline_fails_and_cleans_up(client, signup, qdrant, monkeypatch):
    monkeypatch.setattr(ingestion, "INDEX_TIME_LIMIT", -1)
    auth = signup()
    rid = add_repo(client, auth)
    assert client.get(f"/api/repos/{rid}", headers=auth).json()["status"] == "failed"
    assert qdrant.count("code_chunks").count == 0


def test_delete_removes_vectors(client, signup, qdrant, llm):
    auth = signup()
    rid = add_repo(client, auth)
    ask(client, auth, rid, "login")
    assert qdrant.count("code_chunks").count > 0
    assert client.delete(f"/api/repos/{rid}", headers=auth).status_code == 204
    assert qdrant.count("code_chunks").count == 0


def test_example_repo_is_shared_but_read_only(client, signup, llm, monkeypatch):
    owner, visitor = signup("ada"), signup("bob")
    example, private = add_repo(client, owner), add_repo(client, owner)
    monkeypatch.setattr(settings, "example_repo_id", example)
    own = add_repo(client, visitor)

    listed = client.get("/api/repos", headers=visitor).json()
    assert [(r["id"], r["is_example"]) for r in listed] == [(own, False), (example, True)]
    assert client.get(f"/api/repos/{example}", headers=visitor).status_code == 200
    assert client.get(f"/api/repos/{private}", headers=visitor).status_code == 404
    assert ask(client, visitor, example, "login")[1][-1]["type"] == "done"
    assert client.delete(f"/api/repos/{example}", headers=visitor).status_code == 404

    # Conversations about the example stay private to each user
    assert client.get(f"/api/chat/sessions/{example}", headers=owner).json() == []


def test_broken_example_is_hidden_from_other_users(client, signup, monkeypatch, db_session):
    owner, visitor = signup("ada"), signup("bob")
    example = add_repo(client, owner)
    monkeypatch.setattr(settings, "example_repo_id", example)
    db = db_session()
    db.get(Repository, example).status = "failed"
    db.commit()
    assert client.get("/api/repos", headers=visitor).json() == []
    assert len(client.get("/api/repos", headers=owner).json()) == 1


def test_latest_session_can_be_restored(client, signup, llm, db_session):
    auth = signup()
    rid = add_repo(client, auth)
    ask(client, auth, rid, "old")
    r, _ = ask(client, auth, rid, "first")
    sid = int(r.headers["x-session-id"])
    ask(client, auth, rid, "second", sid)
    db = db_session()
    db.add(ChatSession(user_id=1, repo_id=rid))  # empty: its first question failed
    db.commit()

    sessions = client.get(f"/api/chat/sessions/{rid}?limit=1", headers=auth).json()
    assert [s["id"] for s in sessions] == [sid]
    messages = sessions[0]["messages"]
    assert [m["content"] for m in messages] == ["first", "answer 2!", "second", "answer 3!"]
    assert messages[1]["sources"]


def test_search_health(client, signup, monkeypatch):
    add_repo(client, signup())
    assert client.get("/health/search").json() == {"status": "ok"}

    def down():
        raise ConnectionError("secret host")

    monkeypatch.setattr(retrieval, "get_qdrant", down)
    r = client.get("/health/search")
    assert r.status_code == 503 and "secret" not in r.text


def test_prompt_lists_only_this_repos_files(client, signup, llm, monkeypatch):
    auth = signup()
    rid = add_repo(client, auth)
    monkeypatch.setattr(ingestion, "fetch_github_files", lambda url, token="": [("other.py", "x = 1")])
    add_repo(client, auth)
    ask(client, auth, rid, "structure")
    prompt = llm.calls[0][-1]["content"]
    assert "README.md\nsrc/auth.py\n" in prompt and "other.py" not in prompt


def test_chat_works_without_file_list(client, signup, llm, qdrant, monkeypatch):
    def broken(**_):
        raise RuntimeError("no facets")

    auth = signup()
    rid = add_repo(client, auth)
    monkeypatch.setattr(qdrant, "facet", broken)
    assert ask(client, auth, rid, "login")[1][-1]["type"] == "done"


def test_long_file_lists_are_shortened():
    small = retrieval._format_file_list(["b.py", "a/x.py"])
    assert small == "a/x.py\nb.py"

    deep = [f"src/pkg{i % 5}/module{i}/file.py" for i in range(400)] + ["README.md"]
    text = retrieval._format_file_list(deep)
    assert text == "README.md\n" + "\n".join(f"src/pkg{i}/ (80 files)" for i in range(5))

    flat = retrieval._format_file_list([f"file_number_{i}.py" for i in range(1000)])
    assert len(flat) < retrieval.MAX_FILE_LIST_CHARS + 50 and flat.endswith("(list shortened)")
