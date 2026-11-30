"""Local stand-in for the SkillEngine API, for demos and tests only.

Paths and the token flow follow TechWolf's public docs. Response bodies are
ILLUSTRATIVE: the public reference does not publish the full skill profile
schema, so the receiver stores whatever JSON the API returns without
depending on field names.
"""
from fastapi import FastAPI, HTTPException, Request

app = FastAPI(title="Mock SkillEngine API")

EMPLOYEES = {
    "E-1001": {"external_id": "E-1001", "skills": [
        {"skill_id": "s-python", "name": "Python", "validation_state": "validated"},
        {"skill_id": "s-sql", "name": "SQL", "validation_state": "suggested"},
    ]},
    "E-2002": {"external_id": "E-2002", "skills": []},  # empty profile is valid
}
JOBS = {"J-ENG-3": {"external_id": "J-ENG-3", "skills": [
    {"skill_id": "s-python", "name": "Python", "validation_state": "validated"}]}}
SKILLS = {"s-python": {"skill_id": "s-python", "name": "Python"}}
CALLS: list[str] = []


@app.post("/oauth/token")
async def token(request: Request):
    body = await request.json()
    if body.get("grant_type") != "client_credentials" or not body.get("client_id"):
        raise HTTPException(401)
    return {"access_token": "mock-token", "token_type": "Bearer", "expires_in": 10800}


def _auth(request: Request) -> None:
    if request.headers.get("Authorization") != "Bearer mock-token":
        raise HTTPException(401)


@app.get("/employees/{external_id}/skill_profile")
def employee(external_id: str, request: Request):
    _auth(request)
    CALLS.append(request.url.path)
    if external_id not in EMPLOYEES:
        raise HTTPException(404)
    return EMPLOYEES[external_id]


@app.get("/job_architecture/jobs/{external_id}/skill_profile")
def job(external_id: str, request: Request):
    _auth(request)
    CALLS.append(request.url.path)
    if external_id not in JOBS:
        raise HTTPException(404)
    return JOBS[external_id]


@app.get("/taxonomy/skills/{skill_id}")
def skill(skill_id: str, request: Request):
    _auth(request)
    CALLS.append(request.url.path)
    if skill_id not in SKILLS:
        raise HTTPException(404)
    return SKILLS[skill_id]
