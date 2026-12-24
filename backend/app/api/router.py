from fastapi import APIRouter

from app.api.routes import nonprofits

api_router = APIRouter()
api_router.include_router(nonprofits.router)
