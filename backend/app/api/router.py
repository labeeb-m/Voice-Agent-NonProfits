from fastapi import APIRouter

from app.api.routes import calls, nonprofits, queue, simulations, voice

api_router = APIRouter()
api_router.include_router(nonprofits.router)
api_router.include_router(calls.router)
api_router.include_router(queue.router)
api_router.include_router(simulations.router)
api_router.include_router(voice.router)
