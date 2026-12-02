"""API-level tests through FastAPI's TestClient (background tasks run inline)."""
import json

from fastapi.testclient import TestClient

from app.demo.scenarios import SCENARIOS_BY_KEY
from app.main import app

client = TestClient(app)


def test_health_and_policy():
    assert client.get("/api/health").json()["status"] == "ok"
    pol = client.get("/api/policy").json()
    assert {d["type"] for d in pol["required_documents"]} == {"COI", "GST_CERT", "BANK_PROOF"}


def test_multipart_form_submission_full_path_and_masking():
    s = SCENARIOS_BY_KEY["clean-vendor"]
    files = {slot.lower(): (name, data, mime) for slot, name, data, mime in s.build_files()}
    r = client.post("/api/cases", data={"data": json.dumps(s.form())}, files=files)
    assert r.status_code == 201, r.text
    case = client.get(f"/api/cases/{r.json()['id']}").json()
    assert case["status"] == "APPROVED"
    raw_account = s.form()["bank_account_number"]
    assert raw_account not in json.dumps(case)            # never leaves the API unmasked
    assert case["form"]["bank_account_number"].endswith(raw_account[-4:])
    assert len(case["steps"]) == 9 and all(st["status"] != "QUEUED" for st in case["steps"])
    assert any(row["field"] == "Legal name" and row["status"] == "PASS" for row in case["comparison"])
    doc = case["documents"][0]
    f = client.get(f"/api/documents/{doc['id']}/file")
    assert f.status_code == 200 and f.headers["x-content-type-options"] == "nosniff"


def test_submission_with_no_documents_is_pending_not_an_error():
    r = client.post("/api/cases", data={"data": json.dumps({"legal_name": "Solo Test Pvt Ltd"})})
    assert r.status_code == 201
    case = client.get(f"/api/cases/{r.json()['id']}").json()
    assert case["status"] == "PENDING" and case["pending_owner"] == "VENDOR"
    assert len(case["follow_up"]["items"]) >= 2


def test_invalid_json_rejected():
    assert client.post("/api/cases", data={"data": "{not json"}).status_code == 422


def test_scenario_run_review_and_stats():
    r = client.post("/api/scenarios/bank-name-mismatch/run")
    cid = r.json()["id"]
    case = client.get(f"/api/cases/{cid}").json()
    assert case["status"] == "PENDING" and case["source"] == "demo-scenario"
    # stream endpoint finishes once processing is done
    with client.stream("GET", f"/api/cases/{cid}/stream") as resp:
        body = "".join(resp.iter_text())
    assert "event: done" in body
    rv = client.post(f"/api/cases/{cid}/reviews",
                     json={"reviewer": "Priya (AP)", "action": "REQUEST_INFO", "note": "Asked vendor for company-held account"})
    assert rv.status_code == 201
    after = rv.json()
    assert after["status"] == "PENDING"                       # automated decision untouched
    assert after["review_state"] == "REVIEWED" and after["reviews"][0]["reviewer"] == "Priya (AP)"
    assert any(a["event"] == "review.recorded" for a in after["audit"])
    st = client.get("/api/stats").json()
    assert st["total"] >= 1 and st["pending_review"] >= 1
    assert client.get("/api/cases?status=PENDING_REVIEW").json()[0]["id"] == cid
    assert client.get("/api/cases?q=Saffron").json()


def test_scenario_document_download_and_unknown():
    r = client.get("/api/scenarios/clean-vendor/documents/COI")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert client.get("/api/scenarios/nope/form").status_code == 404
