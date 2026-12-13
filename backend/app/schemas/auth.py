from pydantic import BaseModel


class LocalSessionResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
