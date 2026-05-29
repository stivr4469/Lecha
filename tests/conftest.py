"""Shared fixtures for all tests."""
import pytest
import asyncio
import sys
import os

# Ensure src is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


class MockLLMAdapter:
    """Minimal LLM mock that returns predictable responses."""

    def __init__(self, response: str = "Всё нормально"):
        self._response = response
        self.base_model = "mock-model"
        self.calls: list = []

    async def generate(self, messages, role=None, max_tokens=None) -> str:
        self.calls.append({"messages": messages, "role": role, "max_tokens": max_tokens})
        return self._response

    async def generate_raw(self, prompt: str, model: str = None) -> str:
        self.calls.append({"prompt": prompt})
        return self._response

    async def close(self):
        pass


@pytest.fixture
def mock_llm():
    return MockLLMAdapter()


@pytest.fixture
def mock_llm_factory():
    def _factory(response: str):
        return MockLLMAdapter(response)
    return _factory
