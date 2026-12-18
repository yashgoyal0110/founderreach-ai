from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.core.storage import sanitize_filename, storage_service, validate_and_scan_upload
from app.models.resume import CandidateProfile, CandidateProfileVersion, Resume
from app.schemas.resume import CandidateProfileUpdateRequest, ProfileVersionResponse, ResumeResponse
from app.services.audit_service import record_audit_log
from app.services.resume_parser import extract_resume_content, parse_resume_to_profile

router = APIRouter(prefix="/resumes", tags=["resumes"])


def _serialize_resume(db: Session, resume: Resume) -> ResumeResponse:
    prof = db.execute(select(CandidateProfile).where(CandidateProfile.resume_id == resume.id)).scalar_one_or_none()
    latest_ver = (
        db.execute(
            select(CandidateProfileVersion)
            .where(CandidateProfileVersion.candidate_profile_id == prof.id)
            .order_by(CandidateProfileVersion.version_number.desc())
        ).scalars().first()
        if prof else None
    )
    return ResumeResponse(
        id=resume.id, original_filename=resume.original_filename, file_ext=resume.file_ext,
        file_size_bytes=resume.file_size_bytes, version_number=resume.version_number,
        is_active=resume.is_active, parse_status=resume.parse_status, parse_error=resume.parse_error,
        extracted_links=resume.extracted_links or [],
        profile_id=prof.id if prof else None,
        current_profile_version_id=latest_ver.id if latest_ver else None,
        current_profile_version_number=prof.current_version_number if prof else None,
        profile_data=prof.profile_data if prof else None,
        explicit_skills=prof.explicit_skills if prof else [],
        inferred_skills=prof.inferred_skills if prof else [],
        created_at=resume.created_at, updated_at=resume.updated_at,
    )


@router.post("/upload", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    content = await file.read()
    try:
        ext, checksum = validate_and_scan_upload(file.filename or "resume.pdf", content, file.content_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    try:
        raw_text, links = extract_resume_content(ext, content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read uploaded resume file: {str(exc)[:200]}")

    safe_name = sanitize_filename(file.filename or f"resume{ext}")
    max_ver = db.execute(select(func.coalesce(func.max(Resume.version_number), 0)).where(Resume.workspace_id == ctx.workspace.id)).scalar()
    next_ver = int(max_ver or 0) + 1

    for prev in db.execute(select(Resume).where(Resume.workspace_id == ctx.workspace.id, Resume.deleted_at.is_(None), Resume.is_active.is_(True))).scalars().all():
        prev.is_active = False

    object_key = f"workspaces/{ctx.workspace.id}/resumes/v{next_ver}_{checksum[:12]}_{safe_name}"
    storage_uri = storage_service.put_bytes(object_key, content, content_type=file.content_type or "application/octet-stream")

    profile_schema, parse_status, parse_error = parse_resume_to_profile(
        db, raw_text=raw_text, extracted_links=links, workspace_id=ctx.workspace.id, user_id=ctx.user.id,
    )
    resume = Resume(
        workspace_id=ctx.workspace.id, user_id=ctx.user.id, original_filename=safe_name, file_ext=ext,
        content_type=file.content_type or "application/octet-stream", file_size_bytes=len(content),
        checksum_sha256=checksum, storage_uri=storage_uri, raw_extracted_text=raw_text, extracted_links=links,
        version_number=next_ver, is_active=True, parse_status=parse_status, parse_error=parse_error,
    )
    db.add(resume)
    db.flush()

    prof_dict = profile_schema.model_dump()
    prof = CandidateProfile(
        workspace_id=ctx.workspace.id, user_id=ctx.user.id, resume_id=resume.id, current_version_number=1,
        profile_data=prof_dict, explicit_skills=profile_schema.explicit_skills, inferred_skills=profile_schema.inferred_skills,
    )
    db.add(prof)
    db.flush()
    db.add(CandidateProfileVersion(
        workspace_id=ctx.workspace.id, candidate_profile_id=prof.id, version_number=1,
        profile_data=prof_dict, explicit_skills=profile_schema.explicit_skills, inferred_skills=profile_schema.inferred_skills,
        change_source="ai_parse", change_summary="Initial extraction from uploaded resume",
    ))
    record_audit_log(
        db, action="resume.upload", resource_type="resume", resource_id=resume.id,
        workspace_id=ctx.workspace.id, actor_user_id=ctx.user.id,
        details={"version": next_ver, "file_ext": ext, "parse_status": parse_status},
    )
    db.commit()
    return _serialize_resume(db, resume)


@router.get("", response_model=list[ResumeResponse])
def list_resumes(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Resume)
        .where(Resume.workspace_id == ctx.workspace.id, Resume.deleted_at.is_(None))
        .order_by(Resume.version_number.desc())
    ).scalars().all()
    return [_serialize_resume(db, r) for r in rows]


@router.get("/{resume_id}", response_model=ResumeResponse)
def get_resume(resume_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    resume = db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.workspace_id == ctx.workspace.id, Resume.deleted_at.is_(None))
    ).scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found.")
    return _serialize_resume(db, resume)


@router.patch("/{resume_id}/profile", response_model=ResumeResponse)
def update_candidate_profile(
    resume_id: str,
    payload: CandidateProfileUpdateRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    resume = db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.workspace_id == ctx.workspace.id, Resume.deleted_at.is_(None))
    ).scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found.")
    prof = db.execute(
        select(CandidateProfile).where(CandidateProfile.resume_id == resume.id, CandidateProfile.workspace_id == ctx.workspace.id)
    ).scalar_one_or_none()
    if not prof:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")

    prof_dict = payload.profile.model_dump()
    next_v = prof.current_version_number + 1
    prof.current_version_number = next_v
    prof.profile_data = prof_dict
    prof.explicit_skills = payload.profile.explicit_skills or payload.profile.skills
    prof.inferred_skills = payload.profile.inferred_skills
    db.add(
        CandidateProfileVersion(
            workspace_id=ctx.workspace.id, candidate_profile_id=prof.id, version_number=next_v,
            profile_data=prof_dict, explicit_skills=prof.explicit_skills, inferred_skills=prof.inferred_skills,
            change_source="manual_edit", change_summary=payload.change_summary,
        )
    )
    db.commit()
    return _serialize_resume(db, resume)


@router.get("/{resume_id}/versions", response_model=list[ProfileVersionResponse])
def list_profile_versions(resume_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    prof = db.execute(
        select(CandidateProfile).where(CandidateProfile.resume_id == resume_id, CandidateProfile.workspace_id == ctx.workspace.id)
    ).scalar_one_or_none()
    if not prof:
        raise HTTPException(status_code=404, detail="Candidate profile not found.")
    versions = db.execute(
        select(CandidateProfileVersion)
        .where(CandidateProfileVersion.candidate_profile_id == prof.id, CandidateProfileVersion.workspace_id == ctx.workspace.id)
        .order_by(CandidateProfileVersion.version_number.desc())
    ).scalars().all()
    return [
        ProfileVersionResponse(
            id=v.id, version_number=v.version_number, profile_data=v.profile_data,
            explicit_skills=v.explicit_skills, inferred_skills=v.inferred_skills,
            change_source=v.change_source, change_summary=v.change_summary, created_at=v.created_at,
        )
        for v in versions
    ]


@router.post("/{resume_id}/activate", response_model=ResumeResponse)
def activate_resume(resume_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    target = db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.workspace_id == ctx.workspace.id, Resume.deleted_at.is_(None))
    ).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Resume not found.")
    for r in db.execute(select(Resume).where(Resume.workspace_id == ctx.workspace.id, Resume.deleted_at.is_(None))).scalars().all():
        r.is_active = r.id == target.id
    db.commit()
    return _serialize_resume(db, target)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(resume_id: str, ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    resume = db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.workspace_id == ctx.workspace.id, Resume.deleted_at.is_(None))
    ).scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found.")
    resume.deleted_at = datetime.now(timezone.utc)
    resume.is_active = False
    db.commit()
    return None
