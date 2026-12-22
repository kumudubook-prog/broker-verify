from fastapi.testclient import TestClient

from bv.core.models import ParsedDoc
from bv.web import server


def _doc(name: str, texts: list[str]) -> ParsedDoc:
    return ParsedDoc(
        path=f"/tmp/{name}",
        markdown="<!-- image -->",
        spans=[{"text": t, "page": 1} for t in texts],
        pages=[{"page_no": 1, "texts": texts}],
    )


def test_web_auto_extract_verify_export(monkeypatch):
    case = server.Case()
    case.docs = [
        _doc(
            "ARF.pdf",
            [
                "AGENCY REGISTRATION FORM", "COMPANY NAME", "TRADE LICENSE NO.",
                "LOTUSBELLA REAL ESTATE L.L.C", "1377059", "EXPIRY DATE", "04/07/2027",
                "NATIONALITY", "INDIA", "BANK NAME", "Abu Dhabi Islamic Bank",
                "IBAN", "AE75050000000019308414", "DUBAI",
            ],
        ),
        _doc("passport.pdf", ["Passport", "BINU MURALIDHARAN", "INDIAN", "17/07/2035"]),
    ]
    monkeypatch.setattr(server, "CASES", {"test-case": case})
    client = TestClient(server.app)
    client.cookies.set(server.COOKIE, "test-case")

    state = client.get("/api/state").json()
    assert state["agency_saved"] is False

    response = client.post("/api/agency/extract", json={})
    assert response.status_code == 200
    state = response.json()
    assert state["values"]["full_name"] == "LOTUSBELLA REAL ESTATE L.L.C"
    assert state["values"]["trade_license_no"] == "1377059"
    assert state["extraction"]["filled"] >= 8
    assert state["agency_saved"] is True

    response = client.post("/api/verify")
    assert response.status_code == 200
    findings = response.json()["findings"]
    assert len(findings) > 0
    assert any(f["status"] == "PASS" for f in findings)
    assert not all(f["status"] == "SKIP" for f in findings)

    report = client.get("/api/export/json").json()
    assert report["agency"]["full_name"] == "LOTUSBELLA REAL ESTATE L.L.C"
    assert report["agency"]["iban"] is not None
    assert report["findings"]

    pdf = client.get("/api/export/pdf")
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")


def test_optional_basic_auth(monkeypatch):
    monkeypatch.setattr(server, "BASIC_USER", "staff")
    monkeypatch.setattr(server, "BASIC_PASS", "secret")
    monkeypatch.setattr(server, "CASES", {})
    client = TestClient(server.app)

    assert client.get("/api/state").status_code == 401
    assert client.get("/api/state", auth=("staff", "wrong")).status_code == 401
    assert client.get("/api/state", auth=("staff", "secret")).status_code == 200


def test_each_browser_session_has_its_own_case(monkeypatch):
    monkeypatch.setattr(server, "CASES", {})
    alice = TestClient(server.app)
    bob = TestClient(server.app)

    assert alice.get("/api/state").cookies.get(server.COOKIE)
    assert bob.get("/api/state").cookies.get(server.COOKIE)
    assert alice.cookies.get(server.COOKIE) != bob.cookies.get(server.COOKIE)

    alice.post("/api/agency", json={"values": {"full_name": "Alice Agency"}})
    assert alice.get("/api/state").json()["values"]["full_name"] == "Alice Agency"
    assert bob.get("/api/state").json()["values"].get("full_name", "") == ""

    # Reset only affects the current browser session.
    alice.post("/api/case/reset")
    assert alice.get("/api/state").json()["values"].get("full_name", "") == ""
    assert bob.get("/api/state").json()["values"].get("full_name", "") == ""
