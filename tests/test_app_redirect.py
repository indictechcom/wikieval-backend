import pytest
import app as app_module


@pytest.mark.parametrize("path", ["/", "/index"])
def test_index_redirects_to_frontend_in_dev(monkeypatch, path):
    monkeypatch.setitem(app_module.app.config, "ENV", "dev")
    monkeypatch.setattr(
        app_module, "FRONTEND_URL", "http://localhost:5173"
    )

    with app_module.app.test_client() as client:
        response = client.get(path)

    assert response.status_code == 302
    assert response.location == "http://localhost:5173"


@pytest.mark.parametrize("path", ["/", "/index"])
def test_index_renders_template_in_production(monkeypatch, path):
    monkeypatch.setitem(app_module.app.config, "ENV", "prod")

    monkeypatch.setattr(
        app_module, "render_template",
        lambda template: "backend index"
    )

    with app_module.app.test_client() as client:
        response = client.get(path)

    assert response.status_code == 200
    assert response.get_data(as_text=True) == "backend index"