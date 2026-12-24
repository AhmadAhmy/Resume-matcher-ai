from pathlib import Path
from src.matcher.data_gen import generate_synthetic_data, run_generation


def test_dataset_volumes_and_schema():
    data = generate_synthetic_data(seed=42)

    assert len(data["candidates"]) == 300
    assert len(data["jobs"]) == 60
    assert len(data["applications"]) == 1200

    sample_cand = data["candidates"][0]
    assert set(sample_cand.keys()) == {
        "candidate_id",
        "city",
        "years_exp",
        "raw_skills",
        "resume_text",
    }

    sample_job = data["jobs"][0]
    assert set(sample_job.keys()) == {
        "job_id",
        "title",
        "required_skills",
        "preferred_skills",
        "created_at",
    }

    sample_app = data["applications"][0]
    assert set(sample_app.keys()) == {
        "candidate_id",
        "job_id",
        "applied_at",
        "shortlisted",
    }
    assert sample_app["shortlisted"] in (0, 1)


def test_realistic_messiness_present():
    data = generate_synthetic_data(seed=42)
    all_raw_skills = [
        skill for cand in data["candidates"] for skill in cand["raw_skills"]
    ]

    # Check mixed casing / trailing spaces / aliases exist
    has_lowercase_or_space = any(s != s.strip() or s.islower() for s in all_raw_skills)
    has_fresh_grads = any(cand["years_exp"] == 0 for cand in data["candidates"])

    assert has_lowercase_or_space
    assert has_fresh_grads


def test_deterministic_byte_identical_runs(tmp_path: Path):
    run1_dir = tmp_path / "run1"
    run2_dir = tmp_path / "run2"

    paths1 = run_generation(output_dir=run1_dir, seed=42)
    paths2 = run_generation(output_dir=run2_dir, seed=42)

    for key in ("candidates", "jobs", "applications"):
        bytes1 = paths1[key].read_bytes()
        bytes2 = paths2[key].read_bytes()
        assert bytes1 == bytes2, f"Mismatch in {key}.jsonl between identical seed runs"