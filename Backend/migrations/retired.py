"""
Tables and columns the code no longer uses but that are NOT dropped yet: dropping them deletes data
and needs the owner's approval. `alembic check` ignores them. See docs/RUNBOOK.md.
"""
RETIRED_TABLES = {"education", "experience", "projects", "skills", "job_skills", "job_embeddings", "resume_contents", "resume_analyses"}
RETIRED_COLUMNS = {
    "users": {"hireability_index", "ghost_job_detected"},
    "resumes": {"full_name", "email", "phone", "linkedin_url", "resume_file_url", "summary", "status", "parsed_data", "analysis_score",
                "analysis_feedback", "pipeline_status", "pipeline_error"},
    "resume_versions": {"changes", "optimized_flag", "parsed_data"},
    "resume_embeddings": {"embedding_vector", "created_at", "updated_at"},
    "jobs": {"job_title", "company_name", "experience_required", "job_description", "requirements", "salary_min", "salary_max", "is_ghost_job",
             "tags", "match_score", "selection_probability", "job_embedding"},
    "job_applications": {"success_probability", "match_breakdown"},
    "interview_sessions": {"current_question_index"},
    "interview_questions": {"focus_areas"},
    "interview_answers": {"answer_audio_url", "answer_video_url", "suggested_improvements", "tone_analysis", "filler_words_detected"},
}
SQL_ONLY_INDEXES = {"ix_jobs_search", "ix_jobs_vector"}


def include_object(obj, name, type_, reflected, compare_to):
    if type_ == "table":
        return name not in RETIRED_TABLES
    if type_ == "column" and reflected and compare_to is None:
        return name not in RETIRED_COLUMNS.get(obj.table.name, ())
    if type_ == "index" and reflected:
        if name in SQL_ONLY_INDEXES or obj.table.name in RETIRED_TABLES:
            return False
        cols = {c.name for c in obj.columns}
        return not cols or not cols <= RETIRED_COLUMNS.get(obj.table.name, set())
    return True
