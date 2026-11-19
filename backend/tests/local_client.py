"""A test client that calls the app the way a browser on this machine does."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

# Starlette's default is `http://testserver`, a name the Host check rightly refuses.
LOCAL_URL = "http://127.0.0.1:8787"


def local_client(app: FastAPI) -> TestClient:
    return TestClient(app, base_url=LOCAL_URL)
