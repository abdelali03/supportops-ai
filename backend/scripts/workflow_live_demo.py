import argparse
import json
import os

import httpx

API = "http://127.0.0.1:8000"

parser = argparse.ArgumentParser()
parser.add_argument("--reject", action="store_true")
args = parser.parse_args()


def post(endpoint, payload):
    response = httpx.post(
        f"{API}{endpoint}",
        json=payload,
        headers={"Authorization": f"Bearer {os.environ['SUPPORTOPS_API_TOKEN']}"},
        timeout=180,
    )

    print(f"\nHTTP {response.status_code}")
    data = response.json()

    if response.status_code != 200:
        print(json.dumps(data, indent=2, ensure_ascii=False))
        raise SystemExit("API-Anfrage fehlgeschlagen")

    return data


print("=== WORKFLOW STARTEN ===")

result = post(
    "/workflow/run",
    {
        "message": (
            "Analysiere unsere Rückgaben der letzten 30 Tage, "
            "prüfe die Rückgaberichtlinie für beschädigte Artikel "
            "und erstelle aus beiden Ergebnissen einen "
            "E-Mail-Bericht zur menschlichen Freigabe."
        )
    },
)

print("Status:", result["status"])
print("Agents:", result["agents_used"])
print("Tools:", result["tools_used"])
print("Quellen:", result["sources"])
print("Thread:", result["thread_id"])
print("Entwurf:", result["email_draft"])

assert result["status"] == "pending_approval"
assert set(result["agents_used"]) == {
    "analytics", "knowledge", "email"
}
assert "get_return_statistics" in result["tools_used"]
assert "search_company_policies" in result["tools_used"]
assert result["email_draft"] is not None

print("\n=== WORKFLOW FORTSETZEN ===")

approved = not args.reject

final = post(
    "/workflow/approve",
    {
        "thread_id": result["thread_id"],
        "approved": approved,
    },
)

expected = "approved" if approved else "rejected"

assert final["status"] == expected

print("Endstatus:", final["status"])
print("Antwort:", final["reply"])
print("\nLIVE-TEST ERFOLGREICH!")
