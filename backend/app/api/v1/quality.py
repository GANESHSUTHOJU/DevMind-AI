from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.events.bus import event_emitter
from app.execution.testing_engine import run_project_tests_with_self_healing
from app.models.auth import User, UserSettings
from app.models.project import ProjectFile
from app.models.quality import ReviewFinding, SecurityFinding, TestResult, TestRun
from app.schemas.quality import FindingResponse, RunTestsRequest, TestRunResponse
from app.security.deps import get_current_user, verify_project_access
from app.security.scanner import scan_project_files

router = APIRouter(tags=["Testing, Security & Code Review"])


def _test_run_to_schema(db: Session, run: TestRun) -> TestRunResponse:
    results = (
        db.execute(select(TestResult).where(TestResult.test_run_id == run.id)).scalars().all()
    )
    return TestRunResponse(
        id=run.id,
        project_id=run.project_id,
        suite_type=run.suite_type,
        status=run.status,
        total_tests=run.total_tests,
        passed_tests=run.passed_tests,
        failed_tests=run.failed_tests,
        skipped_tests=run.skipped_tests,
        coverage_percent=run.coverage_percent,
        duration_ms=run.duration_ms,
        raw_output=run.raw_output,
        repair_attempts=run.repair_attempts,
        repair_history_json=run.repair_history_json,
        results=[
            {
                "id": r.id,
                "test_name": r.test_name,
                "file_path": r.file_path,
                "status": r.status,
                "duration_ms": r.duration_ms,
                "failure_message": r.failure_message,
                "root_cause": r.root_cause,
            }
            for r in results
        ],
        created_at=run.created_at,
    )


@router.post("/testing/run", response_model=TestRunResponse)
async def run_tests(
    body: RunTestsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, body.project_id, current_user)
    user_settings = db.execute(
        select(UserSettings).where(UserSettings.user_id == current_user.id)
    ).scalar_one_or_none()
    run = await run_project_tests_with_self_healing(
        db=db,
        project=project,
        user_id=current_user.id,
        suite_type=body.suite_type,
        auto_heal=body.auto_heal,
        max_repair_attempts=body.max_repair_attempts,
        user_settings=user_settings,
    )
    return _test_run_to_schema(db, run)


@router.get("/testing/{project_id}", response_model=List[TestRunResponse])
def list_test_runs(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    runs = (
        db.execute(
            select(TestRun)
            .where(TestRun.project_id == project_id)
            .order_by(TestRun.created_at.desc())
            .limit(30)
        )
        .scalars()
        .all()
    )
    return [_test_run_to_schema(db, r) for r in runs]


@router.post("/security/{project_id}/scan")
async def run_security_and_review_scan(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = verify_project_access(db, project_id, current_user)
    files = (
        db.execute(select(ProjectFile).where(ProjectFile.project_id == project.id))
        .scalars()
        .all()
    )
    findings = scan_project_files(files)
    sec_count = 0
    rev_count = 0

    for item in findings:
        if item.kind == "security":
            db.add(
                SecurityFinding(
                    project_id=project.id,
                    rule_id=item.rule_id,
                    severity=item.severity,
                    source_type="deterministic",
                    file_path=item.file_path,
                    line_number=item.line_number,
                    title=item.title,
                    evidence=item.evidence,
                    remediation=item.remediation,
                )
            )
            sec_count += 1
        else:
            db.add(
                ReviewFinding(
                    project_id=project.id,
                    category=item.category,
                    severity=item.severity,
                    source_type="deterministic",
                    file_path=item.file_path,
                    line_number=item.line_number,
                    title=item.title,
                    evidence=item.evidence,
                    remediation=item.remediation,
                )
            )
            rev_count += 1
    db.commit()

    await event_emitter.emit(
        db,
        project.id,
        "security.finding",
        {"security_findings": sec_count, "review_findings": rev_count},
    )
    return {
        "scanned_files": len(files),
        "security_findings_added": sec_count,
        "review_findings_added": rev_count,
        "disclaimer": "Deterministic static checks + AI review assist engineers but do not guarantee the absence of vulnerabilities.",
    }


@router.get("/security/{project_id}/findings", response_model=List[FindingResponse])
def list_security_findings(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    rows = (
        db.execute(
            select(SecurityFinding)
            .where(SecurityFinding.project_id == project_id)
            .order_by(SecurityFinding.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [
        FindingResponse(
            id=r.id,
            project_id=r.project_id,
            severity=r.severity,
            source_type=r.source_type,
            file_path=r.file_path,
            line_number=r.line_number,
            title=r.title,
            evidence=r.evidence,
            remediation=r.remediation,
            verification_status=r.verification_status,
            rule_id=r.rule_id,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/review/{project_id}/findings", response_model=List[FindingResponse])
def list_review_findings(
    project_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    verify_project_access(db, project_id, current_user)
    rows = (
        db.execute(
            select(ReviewFinding)
            .where(ReviewFinding.project_id == project_id)
            .order_by(ReviewFinding.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [
        FindingResponse(
            id=r.id,
            project_id=r.project_id,
            severity=r.severity,
            source_type=r.source_type,
            file_path=r.file_path,
            line_number=r.line_number,
            title=r.title,
            evidence=r.evidence,
            remediation=r.remediation,
            verification_status=r.verification_status,
            category=r.category,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.patch("/quality/finding/{finding_id}/verify")
def update_finding_status(
    finding_id: str,
    status_value: str = "verified",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sec = db.execute(select(SecurityFinding).where(SecurityFinding.id == finding_id)).scalar_one_or_none()
    if sec:
        verify_project_access(db, sec.project_id, current_user)
        sec.verification_status = status_value
        db.commit()
        return {"id": sec.id, "verification_status": sec.verification_status}
    rev = db.execute(select(ReviewFinding).where(ReviewFinding.id == finding_id)).scalar_one_or_none()
    if rev:
        verify_project_access(db, rev.project_id, current_user)
        rev.verification_status = status_value
        db.commit()
        return {"id": rev.id, "verification_status": rev.verification_status}
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found")
