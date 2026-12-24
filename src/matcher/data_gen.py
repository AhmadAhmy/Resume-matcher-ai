import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


CITIES = [
    "Lahore",
    "Karachi",
    "Islamabad",
    "Rawalpindi",
    "Faisalabad",
    "Remote",
]

# Base skills with realistic noisy variants (casing, spaces, aliases)
SKILL_VARIANTS: dict[str, list[str]] = {
    "Python": ["Python", "python", "python ", "PYTHON", "Py"],
    "Node.js": ["Node.js", "NodeJS", "node.js", "nodejs ", "Node JS"],
    "React": ["React", "react", "ReactJS", "react.js", "REACT "],
    "FastAPI": ["FastAPI", "fastapi", "Fast API", "FASTAPI"],
    "PostgreSQL": ["PostgreSQL", "Postgres", "postgres", "psql", "POSTGRESQL"],
    "Docker": ["Docker", "docker", "docker ", "DOCKER"],
    "Machine Learning": ["Machine Learning", "ML", "machine learning", "ml "],
    "TensorFlow": ["TensorFlow", "tensorflow", "TF", "Tensorflow "],
    "Git": ["Git", "git", "GIT", "git "],
    "SQL": ["SQL", "sql", "Sql ", "MySQL"],
    "AWS": ["AWS", "aws", "Amazon Web Services", "aws "],
    "TypeScript": ["TypeScript", "TS", "typescript", "ts "],
}

CANONICAL_SKILLS = list(SKILL_VARIANTS.keys())

JOB_TITLES = [
    "Junior AI/ML Engineer",
    "Backend Python Developer",
    "Full Stack Software Engineer",
    "Data Scientist",
    "Machine Learning Intern",
    "API & Cloud Engineer",
    "Frontend React Developer",
    "Associate Software Engineer",
]


def _pick_noisy_skills(rng: random.Random, count: int) -> list[str]:
    chosen_canonical = rng.sample(CANONICAL_SKILLS, k=min(count, len(CANONICAL_SKILLS)))
    return [rng.choice(SKILL_VARIANTS[skill]) for skill in chosen_canonical]


def generate_synthetic_data(seed: int = 42) -> dict[str, list[dict[str, Any]]]:
    rng = random.Random(seed)
    base_time = datetime(2026, 1, 1, 9, 0, 0, tzinfo=timezone.utc)
    six_months_seconds = 180 * 24 * 3600

    # 1. Generate 300 Candidates
    candidates: list[dict[str, Any]] = []
    for i in range(1, 301):
        cand_id = f"CAND-{i:04d}"
        city = rng.choice(CITIES)

        # ~20% fresh-grad / sparse profiles
        is_fresh_grad = rng.random() < 0.20
        if is_fresh_grad:
            years_exp = 0
            skill_count = rng.randint(1, 2)
            raw_skills = _pick_noisy_skills(rng, skill_count)
            resume_text = (
                f"Recent CS graduate based in {city}. "
                f"Familiar with {', '.join(s.strip() for s in raw_skills)}. "
                f"Looking for entry-level opportunities."
            )
        else:
            years_exp = rng.randint(1, 10)
            skill_count = rng.randint(3, 7)
            raw_skills = _pick_noisy_skills(rng, skill_count)
            resume_text = (
                f"Software professional in {city} with {years_exp} years of experience. "
                f"Hands-on work in {', '.join(s.strip() for s in raw_skills)}."
            )

        candidates.append(
            {
                "candidate_id": cand_id,
                "city": city,
                "years_exp": years_exp,
                "raw_skills": raw_skills,
                "resume_text": resume_text,
            }
        )

    # 2. Generate 60 Jobs
    jobs: list[dict[str, Any]] = []
    for j in range(1, 61):
        job_id = f"JOB-{j:03d}"
        title = rng.choice(JOB_TITLES)
        req_skills = rng.sample(CANONICAL_SKILLS, k=rng.randint(2, 4))
        remaining = [s for s in CANONICAL_SKILLS if s not in req_skills]
        pref_skills = rng.sample(remaining, k=rng.randint(1, 3))

        # Created within first 5 months so applications can span up to 6 months
        offset_sec = rng.randint(0, int(six_months_seconds * 0.80))
        created_at = (base_time + timedelta(seconds=offset_sec)).isoformat()

        jobs.append(
            {
                "job_id": job_id,
                "title": title,
                "required_skills": req_skills,
                "preferred_skills": pref_skills,
                "created_at": created_at,
            }
        )

    # Map noisy skill variants back to canonical for realistic shortlisting probability
    variant_to_canonical = {
        variant.strip().lower(): canon
        for canon, variants in SKILL_VARIANTS.items()
        for variant in variants
    }

    # 3. Generate 1,200 Applications
    applications: list[dict[str, Any]] = []
    used_pairs: set[tuple[str, str]] = set()

    while len(applications) < 1200:
        cand = rng.choice(candidates)
        job = rng.choice(jobs)
        pair = (cand["candidate_id"], job["job_id"])
        if pair in used_pairs:
            continue
        used_pairs.add(pair)

        job_created = datetime.fromisoformat(job["created_at"])
        max_apply_delay = max(3600, int((base_time + timedelta(seconds=six_months_seconds) - job_created).total_seconds()))
        applied_at = (job_created + timedelta(seconds=rng.randint(60, max_apply_delay))).isoformat()

        cand_canon_skills = {
            variant_to_canonical.get(s.strip().lower(), s.strip())
            for s in cand["raw_skills"]
        }
        req_set = set(job["required_skills"])
        overlap_ratio = len(cand_canon_skills & req_set) / max(1, len(req_set))

        # Higher overlap + experience increases shortlist probability
        prob = 0.10 + (0.55 * overlap_ratio) + min(0.20, cand["years_exp"] * 0.03)
        shortlisted = 1 if rng.random() < prob else 0

        applications.append(
            {
                "candidate_id": cand["candidate_id"],
                "job_id": job["job_id"],
                "applied_at": applied_at,
                "shortlisted": shortlisted,
            }
        )

    return {
        "candidates": candidates,
        "jobs": jobs,
        "applications": applications,
    }


def save_jsonl(records: list[dict[str, Any]], filepath: Path) -> None:
    filepath.parent.mkdir(parents=True, exist_ok=True)
    with filepath.open("w", encoding="utf-8", newline="\n") as f:
        for row in records:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def run_generation(output_dir: str | Path = "data/synthetic", seed: int = 42) -> dict[str, Path]:
    out_path = Path(output_dir)
    dataset = generate_synthetic_data(seed=seed)

    paths = {
        "candidates": out_path / "candidates.jsonl",
        "jobs": out_path / "jobs.jsonl",
        "applications": out_path / "applications.jsonl",
    }

    save_jsonl(dataset["candidates"], paths["candidates"])
    save_jsonl(dataset["jobs"], paths["jobs"])
    save_jsonl(dataset["applications"], paths["applications"])
    return paths


if __name__ == "__main__":
    generated = run_generation()
    for name, path in generated.items():
        print(f"Generated {name}: {path}")