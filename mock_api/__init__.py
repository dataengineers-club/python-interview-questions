"""Deterministic fake HTTP API for the book's API problems. No network, no randomness."""
from .fake_api import FakeClock, FakeOrdersAPI, Response

__all__ = ["FakeClock", "FakeOrdersAPI", "Response"]
