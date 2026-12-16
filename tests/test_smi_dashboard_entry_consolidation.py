from pathlib import Path


def test_smi_conversation_entry_preserves_character_and_menu():
    source = (Path(__file__).resolve().parents[1] / "mission_control/templates/smi_command_dashboard.html").read_text()
    assert 'class="portrait" href="{{ command.sovereign_ui.primary_route }}"' in source
    assert 'href="{{ command.sovereign_ui.primary_route }}" aria-label="Talk to SMI"' in source
    assert '<div class="primary-actions">' not in source

def test_smi_inference_refresh_preserves_manual_check_and_avoids_overlap():
    source = (Path(__file__).resolve().parents[1] / "mission_control/templates/smi_command_dashboard.html").read_text()
    assert "if (refresh.disabled) return;" in source
    assert "if (!document.hidden) check();" in source
    assert "refresh.addEventListener('click', check);" in source
    assert "fetch('/mission/smi/status'" in source
