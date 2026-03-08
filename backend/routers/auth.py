"""Auth router — fixed password login."""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from config import FIXED_USERNAME, FIXED_PASSWORD
from utils.auth import create_access_token

router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


class UserInfo(BaseModel):
    username: str


@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest):
    if req.username != FIXED_USERNAME or req.password != FIXED_PASSWORD:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )
    token = create_access_token(req.username)
    return LoginResponse(access_token=token, username=req.username)


@router.get("/me", response_model=UserInfo)
async def get_current_user():
    """No real auth check needed for single-user system."""
    return UserInfo(username=FIXED_USERNAME)
