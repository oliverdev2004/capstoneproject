from fastapi import FastAPI

from app.api.routes import admin, auth, donors, hospitals, matching, patients, requests

app = FastAPI(title="Blood Donor Management & Matching System")
app.include_router(admin.router)
app.include_router(auth.router)
app.include_router(donors.router)
app.include_router(hospitals.router)
app.include_router(patients.router)
app.include_router(requests.router)
app.include_router(matching.router)


@app.get("/health")
def health():
    return {"status": "ok"}