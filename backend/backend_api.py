from fastapi import FastAPI, Request

app = FastAPI()

@app.get("/")
def root():
    return {"status": "running"}

@app.post("/ci/webhook")
async def ci_webhook(req: Request):
    payload = await req.json()
    print("Received CI payload:", payload)
    return {"ok": True}
