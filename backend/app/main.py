from fastapi import FastAPI


app = FastAPI(title="Valuation Research Tool")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
