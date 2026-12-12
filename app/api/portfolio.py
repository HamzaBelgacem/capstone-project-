from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.security import get_current_user
from app.database.models import Holding, Portfolio, User
from app.database.session import get_db
from app.schemas import (
    DeleteResponse,
    HoldingAddRequest,
    HoldingResponse,
    PortfolioCreateRequest,
    PortfolioListResponse,
    PortfolioResponse,
    PortfolioUpdateRequest,
)

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


def _portfolio_or_404(db: Session, portfolio_id: int, user_id: int) -> Portfolio:
    portfolio = db.scalar(
        select(Portfolio)
        .options(selectinload(Portfolio.holdings))
        .where(Portfolio.id == portfolio_id, Portfolio.user_id == user_id)
    )
    if portfolio is None:
        raise HTTPException(status_code=404, detail="Portfolio not found")
    return portfolio


def _serialize_portfolio(portfolio: Portfolio) -> PortfolioResponse:
    return PortfolioResponse(
        id=portfolio.id,
        name=portfolio.name,
        risk_profile=portfolio.risk_profile,
        holdings=[
            HoldingResponse(id=h.id, ticker=h.ticker, weight=h.weight, sector=h.sector)
            for h in sorted(portfolio.holdings, key=lambda item: item.ticker)
        ],
        created_at=portfolio.created_at,
        updated_at=portfolio.updated_at,
    )


@router.post("/create", response_model=PortfolioResponse, status_code=status.HTTP_201_CREATED)
def create_portfolio(
    payload: PortfolioCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PortfolioResponse:
    portfolio = Portfolio(user_id=current_user.id, name=payload.name, risk_profile=payload.risk_profile)
    db.add(portfolio)
    db.flush()
    for item in payload.holdings:
        db.add(Holding(portfolio_id=portfolio.id, ticker=item.ticker, weight=item.weight, sector=item.sector))
    db.commit()
    db.refresh(portfolio)
    portfolio = _portfolio_or_404(db, portfolio.id, current_user.id)
    return _serialize_portfolio(portfolio)


@router.get("/all", response_model=PortfolioListResponse)
def list_portfolios(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PortfolioListResponse:
    portfolios = db.scalars(
        select(Portfolio)
        .options(selectinload(Portfolio.holdings))
        .where(Portfolio.user_id == current_user.id)
        .order_by(Portfolio.updated_at.desc())
    ).all()
    return PortfolioListResponse(items=[_serialize_portfolio(portfolio) for portfolio in portfolios])


@router.get("/{portfolio_id}", response_model=PortfolioResponse)
def get_portfolio(
    portfolio_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PortfolioResponse:
    return _serialize_portfolio(_portfolio_or_404(db, portfolio_id, current_user.id))


@router.put("/{portfolio_id}/update", response_model=PortfolioResponse)
def update_portfolio(
    portfolio_id: int,
    payload: PortfolioUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PortfolioResponse:
    portfolio = _portfolio_or_404(db, portfolio_id, current_user.id)
    if payload.name is not None:
        portfolio.name = payload.name
    if payload.risk_profile is not None:
        portfolio.risk_profile = payload.risk_profile
    if payload.holdings is not None:
        for existing in list(portfolio.holdings):
            db.delete(existing)
        db.flush()
        for item in payload.holdings:
            db.add(Holding(portfolio_id=portfolio.id, ticker=item.ticker, weight=item.weight, sector=item.sector))
    db.commit()
    portfolio = _portfolio_or_404(db, portfolio_id, current_user.id)
    return _serialize_portfolio(portfolio)


@router.delete("/{portfolio_id}/delete", response_model=DeleteResponse)
def delete_portfolio(
    portfolio_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DeleteResponse:
    portfolio = _portfolio_or_404(db, portfolio_id, current_user.id)
    db.delete(portfolio)
    db.commit()
    return DeleteResponse(deleted_id=portfolio_id)


@router.post("/{portfolio_id}/holding/add", response_model=PortfolioResponse, status_code=status.HTTP_201_CREATED)
def add_holding(
    portfolio_id: int,
    payload: HoldingAddRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PortfolioResponse:
    portfolio = _portfolio_or_404(db, portfolio_id, current_user.id)
    existing = next((h for h in portfolio.holdings if h.ticker == payload.ticker), None)
    if existing is not None:
        existing.weight = payload.weight
        existing.sector = payload.sector
    else:
        db.add(Holding(portfolio_id=portfolio.id, ticker=payload.ticker, weight=payload.weight, sector=payload.sector))
    db.commit()
    return _serialize_portfolio(_portfolio_or_404(db, portfolio_id, current_user.id))


@router.delete("/{portfolio_id}/holding/{ticker}/remove", response_model=PortfolioResponse)
def remove_holding(
    portfolio_id: int,
    ticker: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> PortfolioResponse:
    portfolio = _portfolio_or_404(db, portfolio_id, current_user.id)
    normalized_ticker = ticker.upper().strip()
    holding = next((h for h in portfolio.holdings if h.ticker == normalized_ticker), None)
    if holding is None:
        raise HTTPException(status_code=404, detail="Holding not found")
    db.delete(holding)
    db.commit()
    return _serialize_portfolio(_portfolio_or_404(db, portfolio_id, current_user.id))
