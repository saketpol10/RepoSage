from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..core.config import settings
from ..core.database import get_db
from ..core.security import get_current_user
from ..models.models import User, Repository
from ..schemas.schemas import RepoCreate, RepoOut
from ..services.ingestion import check_github_repo, ingest_repo, delete_repo_vectors

router = APIRouter(prefix="/repos", tags=["repos"])

# Indexing can't outlive the 5-minute function limit, so anything older was interrupted
STALE_AFTER = timedelta(minutes=10)


def readable_by(user: User):
    """Filter for the repos a user may view and chat with: their own and the example."""
    return or_(Repository.owner_id == user.id, Repository.id == settings.example_repo_id)


def _fail_if_interrupted(repo: Repository, db: Session) -> Repository:
    if repo.status in ("pending", "indexing") and datetime.utcnow() - repo.created_at > STALE_AFTER:
        repo.status = "failed"
        db.commit()
        db.refresh(repo)
    return repo


@router.get("", response_model=List[RepoOut])
def list_repos(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repos = db.query(Repository).filter(
        readable_by(current_user)
    ).order_by(Repository.id.desc()).all()
    repos.sort(key=lambda r: r.is_example)  # the example goes last
    repos = [_fail_if_interrupted(r, db) for r in repos]
    # Other users can't fix a broken example, so don't show it to them
    return [
        r for r in repos
        if r.owner_id == current_user.id or r.status == "indexed"
    ]


@router.post("", response_model=RepoOut, status_code=status.HTTP_201_CREATED)
def create_repo(
    data: RepoCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    try:
        check_github_repo(data.github_url, token=settings.github_token)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    repo = Repository(
        name=data.name,
        description=data.description,
        github_url=data.github_url,
        owner_id=current_user.id,
        status="pending",
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)

    background_tasks.add_task(ingest_repo, repo.id, data.github_url, db)
    return repo


@router.get("/{repo_id}", response_model=RepoOut)
def get_repo(
    repo_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = db.query(Repository).filter(
        Repository.id == repo_id, readable_by(current_user)
    ).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    return _fail_if_interrupted(repo, db)


@router.delete("/{repo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_repo(
    repo_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    repo = db.query(Repository).filter(
        Repository.id == repo_id, Repository.owner_id == current_user.id
    ).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")

    delete_repo_vectors(repo_id)
    db.delete(repo)
    db.commit()
