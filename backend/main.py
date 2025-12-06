from fastapi import FastAPI
import subprocess
import uuid
import os
import json

app = FastAPI()

# Root endpoint
@app.get("/")
def home():
    return {"message": "TestBotX Backend Running 🚀"}


@app.post("/run-tests")
def run_tests():
    # Create unique run ID
    run_id = str(uuid.uuid4())

    # Output report paths
    report_html = f"reports/report_{run_id}.html"
    report_json = f"reports/report_{run_id}.json"

    # Make sure reports folder exists
    os.makedirs("reports", exist_ok=True)

    # Pytest command: generates HTML + JSON report
    command = (
        f"pytest "
        f"tests/test_fail_demo.py "
        f"--html={report_html} "
        f"--json-report "
        f"--json-report-file={report_json}"
    )

    # Run the tests
    subprocess.run(command, shell=True)

    # Default summary
    summary = {
        "total": 0,
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "duration": 0
    }

    failures = []

    # Load JSON report after pytest
    if os.path.exists(report_json):
        with open(report_json, "r", encoding="utf-8") as f:
            data = json.load(f)

            # Extract summary
            if "summary" in data:
                summary = {
                    "total": data["summary"].get("total", 0),
                    "passed": data["summary"].get("passed", 0),
                    "failed": data["summary"].get("failed", 0),
                    "skipped": data["summary"].get("skipped", 0),
                    "duration": round(data.get("duration", 0), 2)
                }

            # Extract failures
            if "tests" in data:
                for test in data["tests"]:
                    if test.get("outcome") == "failed":
                        failures.append({
                            "name": test.get("nodeid"),
                            "message": test.get("call", {}).get("longreprtext", "")[:800]  # limit size
                        })

    # Return result to Telegram bot
    return {
        "status": "Tests Completed",
        "run_id": run_id,
        "summary": summary,
        "failures": failures,
        "report_html": report_html,
        "report_json": report_json
    }
