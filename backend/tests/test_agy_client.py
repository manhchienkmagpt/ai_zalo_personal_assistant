import asyncio
from unittest.mock import AsyncMock
import pytest
from app.db.models import Answer
from app.llm.agy_client import AgyCliClient, AgyError


async def test_schema_retry(cfg):
    client = AgyCliClient(cfg)
    flags = client.command(1)
    assert flags[1:5] == ["--model", "gemini-4-hydrogen-medium", "--effort", "medium"]
    assert "--sandbox" in flags
    client.generate_text = AsyncMock(side_effect=["{}", '{"answer":"Chào Tấm","citations":[1]}'])
    r = await client.generate_structured("Chào", Answer)
    assert r.answer == "Chào Tấm" and client.generate_text.await_count == 2


async def test_deadline(cfg, monkeypatch):
    cfg.agy_enabled = True
    proc = AsyncMock()
    proc.returncode = None
    from unittest.mock import Mock

    proc.kill = Mock()
    proc.stdin = Mock()
    proc.stdin.drain = AsyncMock(side_effect=TimeoutError)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", AsyncMock(return_value=proc))
    with pytest.raises(AgyError):
        await AgyCliClient(cfg).generate_text("tôi nói tiếng Việt")
    assert "tiếng Việt".encode() in proc.stdin.write.call_args.args[0]
    proc.kill.assert_called_once()
