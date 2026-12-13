"""Offline Simulator endpoints (`POST /simulations/run`, `GET /simulations`, `GET /simulations/{id}`)."""

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.routing.base import NoEligibleModelError
from app.schemas.phase6 import SimulationRunRequest, SimulationRunResponse
from app.services.simulator_service import SimulatorService

router = APIRouter(prefix="/simulations", tags=["Simulator"])


@router.post("/run", response_model=SimulationRunResponse, status_code=status.HTTP_201_CREATED)
async def run_simulation(
    payload: SimulationRunRequest,
    db: AsyncSession = Depends(get_db),
) -> SimulationRunResponse:
    """Run an offline 100/500/1000-request simulation compared against `always_large_model`."""
    try:
        sim = await SimulatorService().run_simulation(db, payload)
    except NoEligibleModelError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    return SimulationRunResponse.model_validate(sim)


@router.get("", response_model=List[SimulationRunResponse])
async def list_simulations(
    db: AsyncSession = Depends(get_db),
) -> List[SimulationRunResponse]:
    """List historical offline simulation runs."""
    rows = await SimulatorService().list_simulations(db)
    return [SimulationRunResponse.model_validate(r) for r in rows]


@router.get("/{simulation_id}", response_model=SimulationRunResponse)
async def get_simulation(
    simulation_id: str,
    db: AsyncSession = Depends(get_db),
) -> SimulationRunResponse:
    """Retrieve a single offline simulation run and persisted trace data."""
    sim = await SimulatorService().get_simulation(db, simulation_id)
    if sim is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"SimulationRun '{simulation_id}' not found.",
        )
    return SimulationRunResponse.model_validate(sim)
