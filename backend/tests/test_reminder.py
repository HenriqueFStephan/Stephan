"""The reminder template cobra_resposta, and the script that sends it."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from app.core.config import Settings
from app.services import invitation_whatsapp as wa

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "send_reminder.py"


def _ready() -> Settings:
    return Settings(whatsapp_token="t", whatsapp_phone_number_id="123")


def test_the_reminder_is_the_approved_template_with_one_named_greeting_in_its_header():
    body = wa.build_reminder_payload("5511987654321", "Bom dia")
    assert body == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "5511987654321",
        "type": "template",
        "template": {
            "name": "cobra_resposta",
            "language": {"code": "pt_BR"},
            "components": [
                {"type": "header", "parameters": [{"type": "text", "parameter_name": "sauda", "text": "Bom dia"}]}
            ],
        },
    }
    # No link and no name travel with it.
    assert "http" not in str(body)


@pytest.mark.parametrize("greeting", ["bom dia", "Bom dia!", "", "Olá", "Bom dia\nBoa noite"])
def test_only_a_known_greeting_is_accepted(greeting):
    with pytest.raises(ValueError):
        wa.build_reminder_payload("5511987654321", greeting)


def test_send_reminder_posts_that_payload_and_needs_whatsapp_configured(monkeypatch):
    posted = []
    monkeypatch.setattr(wa, "_post", lambda settings, payload: posted.append(payload))
    wa.send_reminder("5511987654321", "Boa tarde", _ready())
    assert posted == [wa.build_reminder_payload("5511987654321", "Boa tarde")]
    with pytest.raises(wa.WhatsAppNotConfigured):
        wa.send_reminder("5511987654321", "Bom dia", Settings(whatsapp_token="", whatsapp_phone_number_id=""))
    assert len(posted) == 1


def _script():
    spec = importlib.util.spec_from_file_location("send_reminder_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _file(tmp_path, text: str) -> Path:
    path = tmp_path / "lista.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_the_script_sends_nothing_without_send(tmp_path, monkeypatch, capsys):
    module = _script()
    calls = []
    monkeypatch.setattr(module, "send_reminder", lambda *a, **k: calls.append(a))
    path = _file(tmp_path, "contato\n[A]\n+55 11 91234-5678\n[B]\n+55 11 98765-4321\n")
    monkeypatch.setattr("sys.argv", ["send_reminder.py", str(path)])
    assert module.main() == 0
    assert calls == []
    out = capsys.readouterr().out
    assert "Phones to send to: 2" in out and "Dry run" in out and "A 1, B 1" in out


def test_the_script_sends_to_each_phone_once_with_send(tmp_path, monkeypatch, capsys):
    module = _script()
    calls = []
    monkeypatch.setattr(module, "send_reminder", lambda phone, greeting, settings: calls.append((phone, greeting)))
    monkeypatch.setattr(module, "get_settings", _ready)
    path = _file(tmp_path, "contato\n[A]\n+55 11 91234-5678\n[B]\n+55 11 91234-5678\n+55 11 98765-4321\n")
    monkeypatch.setattr("sys.argv", ["send_reminder.py", str(path), "--send"])
    assert module.main() == 0
    assert sorted(calls) == [("5511912345678", "Bom dia"), ("5511987654321", "Bom dia")]
    assert "Accepted by Meta: 2" in capsys.readouterr().out


def test_the_script_can_send_to_one_number_as_a_test_and_lists_failures(tmp_path, monkeypatch, capsys):
    module = _script()
    calls = []
    monkeypatch.setattr(module, "get_settings", _ready)

    def fake(phone, greeting, settings):
        calls.append(phone)
        if phone == "5511987654321":
            raise RuntimeError("status=400 meta_code=131026")

    monkeypatch.setattr(module, "send_reminder", fake)
    path = _file(tmp_path, "contato\n+55 11 91234-5678\n+55 11 98765-4321\n")

    monkeypatch.setattr("sys.argv", ["send_reminder.py", str(path), "--only", "+55 11 91234-5678", "--send"])
    assert module.main() == 0
    assert calls == ["5511912345678"]

    calls.clear()
    monkeypatch.setattr("sys.argv", ["send_reminder.py", str(path), "--send"])
    assert module.main() == 1
    out = capsys.readouterr().out
    assert "Accepted by Meta: 1" in out and "Could not receive: 1" in out and "+5511987654321" in out

    monkeypatch.setattr("sys.argv", ["send_reminder.py", str(path), "--only", "+55 11 90000-0000", "--send"])
    assert module.main() == 1


def test_a_refused_token_stops_the_rest(tmp_path, monkeypatch, capsys):
    module = _script()
    calls = []
    monkeypatch.setattr(module, "get_settings", _ready)

    def refuse(phone, greeting, settings):
        calls.append(phone)
        raise wa.WhatsAppDeliveryError()

    monkeypatch.setattr(module, "send_reminder", refuse)
    path = _file(tmp_path, "contato\n+55 11 91234-5678\n+55 11 98765-4321\n+55 11 97777-6666\n")
    monkeypatch.setattr("sys.argv", ["send_reminder.py", str(path), "--send"])
    assert module.main() == 1
    assert len(calls) == 1
    assert "Could not receive: 3" in capsys.readouterr().out
