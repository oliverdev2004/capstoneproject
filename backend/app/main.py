from fastapi import FastAPI

from app.api.routes import auth, donors, matching

app = FastAPI(title="Blood Donor Management & Matching System")
app.include_router(auth.router)
app.include_router(donors.router)
app.include_router(matching.router)


@app.get("/health")
def health():
    return {"status": "ok"}