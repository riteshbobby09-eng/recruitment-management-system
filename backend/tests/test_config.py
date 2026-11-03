from rms import config


def test_update_env_file_replaces_and_appends(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# comment\nLLM_PROVIDER=groq\nTIMEZONE=Asia/Kolkata\n")
    monkeypatch.setattr(config, "ENV_FILE", env)
    config.update_env_file({"LLM_PROVIDER": "openrouter", "OPENROUTER_API_KEY": "sk-or-v1-abc"})
    assert env.read_text() == "# comment\nLLM_PROVIDER=openrouter\nTIMEZONE=Asia/Kolkata\nOPENROUTER_API_KEY=sk-or-v1-abc\n"
    assert oct(env.stat().st_mode)[-3:] == "600"
