from typing import List

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.security import get_current_user
from ..models.models import User, Repository
from ..schemas.schemas import RepoCreate, RepoOut
from ..services.ingestion import ingest_repo, delete_repo_vectors

router = APIRouter(prefix="/repos", tags=["repos"])


@router.get("", response_model=List[RepoOut])
def list_repos(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return db.query(Repository).filter(Repository.owner_id == current_user.id).all()


@router.post("", response_model=RepoOut, status_code=status.HTTP_201_CREATED)
def create_repo(
    data: RepoCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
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
        Repository.id == repo_id, Repository.owner_id == current_user.id
    ).first()
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    return repo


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
