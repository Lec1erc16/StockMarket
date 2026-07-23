"""Bearer authentication shared by protected HTTP routes."""

from fastapi.security import HTTPBearer


bearer_scheme = HTTPBearer()
