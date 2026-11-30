"""Maps TechWolf event types to the API call that returns current state.

Webhooks are thin: they carry identifiers only, so every event is followed
by a read from the SkillEngine API.
"""
from dataclasses import dataclass

HEALTH_CHECK = "ai.techwolf.health_check"


@dataclass
class Fetch:
    entity: str          # what we store it as
    path: str            # API path
    params: dict


def fetch_for(event_type: str, data: dict) -> Fetch | None:
    ext = data.get("external_id", "")
    vendor = data.get("external_vendor")
    t = event_type
    if t in ("ai.techwolf.employee.skill_profile.updated.v1",
             "ai.techwolf.employee.skill_profile.suggested_updated.v1"):
        return Fetch("employee_skill_profile", f"/employees/{ext}/skill_profile", {})
    if t in ("ai.techwolf.job_architecture.job.skill_profile.updated.v1",
             "ai.techwolf.job_architecture.job.skill_profile.suggested_updated.v1"):
        return Fetch("job_skill_profile", f"/job_architecture/jobs/{ext}/skill_profile", {})
    if t == "ai.techwolf.course.skill_profile.updated.v1":
        return Fetch("course_skill_profile", f"/courses/{ext}/skill_profile", {})
    if t in ("ai.techwolf.taxonomy.skill.created.v1",
             "ai.techwolf.taxonomy.skill.updated.v1",
             "ai.techwolf.taxonomy.skill.deleted.v1"):
        return Fetch("taxonomy_skill", f"/taxonomy/skills/{ext}", {"vendor": vendor} if vendor else {})
    return None  # health check, taxonomy.updated (needs POST /taxonomy/changes), or unknown
