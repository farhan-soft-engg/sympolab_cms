import io

import pytest
from PIL import Image
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import main as api
from seed_data import seed


@pytest.fixture()
def client_and_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    api.Base.metadata.create_all(engine)

    def override_db():
        with Session(engine) as session:
            yield session

    api.app.dependency_overrides[api.db] = override_db
    try:
        with TestClient(api.app) as client:
            yield client, engine
    finally:
        api.app.dependency_overrides.clear()
        api.Base.metadata.drop_all(engine)
        engine.dispose()


def admin_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        data={"username": api.ADMIN_EMAIL, "password": api.ADMIN_PASSWORD},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_health_endpoint_checks_database_connectivity(client_and_engine):
    client, _ = client_and_engine
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "connected"


def test_health_endpoint_returns_503_when_database_is_unavailable(client_and_engine):
    client, _ = client_and_engine

    class UnavailableSession:
        def execute(self, statement):
            from sqlalchemy.exc import OperationalError
            raise OperationalError("SELECT 1", {}, Exception("database unavailable"))

    def unavailable_db():
        yield UnavailableSession()

    api.app.dependency_overrides[api.db] = unavailable_db
    response = client.get("/api/health")
    assert response.status_code == 503
    assert response.json()["detail"] == "Database is unavailable"


def test_admin_login_accepts_valid_credentials_and_rejects_invalid(client_and_engine):
    client, _ = client_and_engine
    valid = client.post(
        "/api/v1/auth/login",
        data={"username": api.ADMIN_EMAIL, "password": api.ADMIN_PASSWORD},
    )
    invalid = client.post(
        "/api/v1/auth/login",
        data={"username": api.ADMIN_EMAIL, "password": "incorrect-password"},
    )
    assert valid.status_code == 200
    assert valid.json()["token_type"] == "bearer"
    assert invalid.status_code == 401


def test_public_content_hides_unpublished_records_and_sorts(client_and_engine):
    client, engine = client_and_engine
    with Session(engine) as session:
        session.add_all(
            [
                api.CMSItem(
                    resource="services",
                    data={"title": "Second", "is_published": True, "sort_order": 2},
                ),
                api.CMSItem(
                    resource="services",
                    data={"title": "Hidden", "is_published": False, "sort_order": 1},
                ),
                api.CMSItem(
                    resource="services",
                    data={"title": "First", "is_published": True, "sort_order": 1},
                ),
            ]
        )
        session.commit()

    response = client.get("/api/v1/public/services")
    assert response.status_code == 200
    assert [item["title"] for item in response.json()] == ["First", "Second"]


def test_public_service_lookup_filters_published_records_in_database(client_and_engine):
    client, engine = client_and_engine
    with Session(engine) as session:
        session.add_all([
            api.CMSItem(resource="services", data={"slug": "visible-service", "title": "Visible"}),
            api.CMSItem(resource="services", data={"slug": "hidden-service", "title": "Hidden", "is_published": False}),
        ])
        session.commit()

    visible = client.get("/api/v1/public/services/visible-service")
    hidden = client.get("/api/v1/public/services/hidden-service")
    assert visible.status_code == 200
    assert visible.json()["title"] == "Visible"
    assert hidden.status_code == 404


def test_admin_content_requires_token_and_supports_crud(client_and_engine):
    client, _ = client_and_engine
    assert client.get("/api/v1/cms/admin/services").status_code == 401

    headers = admin_headers(client)
    created = client.post(
        "/api/v1/cms/admin/services",
        headers=headers,
        json={"title": "Website Development", "is_published": True},
    )
    assert created.status_code == 201
    item_id = created.json()["id"]

    listed = client.get("/api/v1/cms/admin/services", headers=headers)
    assert listed.status_code == 200
    assert listed.json()[0]["title"] == "Website Development"

    updated = client.patch(
        f"/api/v1/cms/admin/services/{item_id}",
        headers=headers,
        json={"title": "Web App Development"},
    )
    assert updated.status_code == 200
    assert updated.json()["title"] == "Web App Development"

    deleted = client.delete(
        f"/api/v1/cms/admin/services/{item_id}", headers=headers
    )
    assert deleted.status_code == 204
    assert client.get("/api/v1/cms/admin/services", headers=headers).json() == []



def test_core_website_sections_can_be_edited_but_not_deleted(client_and_engine):
    client, engine = client_and_engine
    headers = admin_headers(client)
    with Session(engine) as session:
        seed(session)

    sections = client.get("/api/v1/cms/admin/sections", headers=headers)
    assert sections.status_code == 200
    core_keys = {"home", "services", "projects", "about", "contact"}
    core_sections = {
        item["section_key"]: item
        for item in sections.json()
        if item.get("section_key") in core_keys
    }
    assert set(core_sections) == core_keys

    for key, item in core_sections.items():
        deleted = client.delete(
            f"/api/v1/cms/admin/sections/{item['id']}", headers=headers
        )
        assert deleted.status_code == 409
        assert "cannot be deleted" in deleted.json()["detail"].lower()

        updated = client.patch(
            f"/api/v1/cms/admin/sections/{item['id']}",
            headers=headers,
            json={"title": item["title"] + " Updated"},
        )
        assert updated.status_code == 200
        assert updated.json()["title"] == item["title"] + " Updated"

    custom = client.post(
        "/api/v1/cms/admin/sections",
        headers=headers,
        json={"section_key": "custom-test", "title": "Custom section", "sort_order": 99},
    )
    assert custom.status_code == 201
    custom_deleted = client.delete(
        f"/api/v1/cms/admin/sections/{custom.json()['id']}", headers=headers
    )
    assert custom_deleted.status_code == 204



def test_contact_inquiry_is_saved_and_visible_only_to_admin(client_and_engine):
    client, _ = client_and_engine
    payload = {
        "name": "Ayesha Rahman",
        "email": "ayesha@example.com",
        "phone": "+8801700000000",
        "service": "Web Application Development",
        "project_details": "I need a booking platform for my business.",
    }
    created = client.post("/api/v1/cms/inquiries", json=payload)
    assert created.status_code == 201
    assert created.json()["message"] == "Inquiry received"

    assert client.get("/api/v1/cms/admin/inquiries").status_code == 401
    inquiries = client.get(
        "/api/v1/cms/admin/inquiries", headers=admin_headers(client)
    )
    assert inquiries.status_code == 200
    assert inquiries.json()["total"] == 1
    assert len(inquiries.json()["items"]) == 1
    assert inquiries.json()["items"][0]["email"] == payload["email"]
    assert inquiries.json()["items"][0]["status"] == "new"


def test_contact_inquiry_validates_email_and_required_details(client_and_engine):
    client, _ = client_and_engine
    response = client.post(
        "/api/v1/cms/inquiries",
        json={"name": "A", "email": "not-an-email", "project_details": "Hi"},
    )
    assert response.status_code == 422



def test_public_settings_ignores_unpublished_contact_settings(client_and_engine):
    client, engine = client_and_engine
    with Session(engine) as session:
        session.add_all(
            [
                api.CMSItem(
                    resource="contact_settings",
                    data={"company_name": "Draft Company", "email": "draft@example.com", "is_published": False},
                ),
                api.CMSItem(
                    resource="contact_settings",
                    data={"company_name": "Published Company", "email": "hello@example.com", "is_published": True},
                ),
            ]
        )
        session.commit()

    response = client.get("/api/v1/public/settings")
    assert response.status_code == 200
    assert response.json()["company_name"] == "Published Company"
    assert response.json()["email"] == "hello@example.com"


def test_public_settings_returns_empty_when_all_contact_settings_are_unpublished(client_and_engine):
    client, engine = client_and_engine
    with Session(engine) as session:
        session.add(
            api.CMSItem(
                resource="contact_settings",
                data={"company_name": "Draft Company", "is_published": False},
            )
        )
        session.commit()

    response = client.get("/api/v1/public/settings")
    assert response.status_code == 200
    assert response.json() == {}


def test_seed_data_adds_missing_about_blocks_without_overwriting_existing_content(client_and_engine):
    _, engine = client_and_engine
    with Session(engine) as session:
        session.add(
            api.CMSItem(
                resource="blocks",
                data={
                    "block_key": "about_who",
                    "section_key": "about",
                    "title": "Administrator-edited title",
                    "is_published": True,
                },
            )
        )
        session.commit()

        seed(session)
        seed(session)  # Re-running the seeder must not create duplicates.

        blocks = [
            row
            for row in session.scalars(
                select(api.CMSItem).where(api.CMSItem.resource == "blocks")
            ).all()
            if (row.data or {}).get("section_key") == "about"
        ]
        by_key = {row.data["block_key"]: row.data for row in blocks}

        assert by_key["about_who"]["title"] == "Administrator-edited title"
        assert by_key["about_mission"]["title"] == "Make useful technology accessible."
        assert by_key["about_vision"]["title"] == "A future where technology works for people."
        assert by_key["about_why_choose_us"]["title"] == "A thoughtful partner from idea to impact."
        assert len([row for row in blocks if row.data["block_key"] == "about_mission"]) == 1


def test_public_projects_only_exposes_published_records_in_display_order(client_and_engine):
    client, engine = client_and_engine
    with Session(engine) as session:
        session.add_all(
            [
                api.CMSItem(
                    resource="projects",
                    data={"title": "Second Project", "is_published": True, "sort_order": 2},
                ),
                api.CMSItem(
                    resource="projects",
                    data={"title": "Unpublished Project", "is_published": False, "sort_order": 1},
                ),
                api.CMSItem(
                    resource="projects",
                    data={"title": "First Project", "is_published": True, "sort_order": 1},
                ),
            ]
        )
        session.commit()

    response = client.get("/api/v1/public/projects")
    assert response.status_code == 200
    assert [item["title"] for item in response.json()] == [
        "First Project",
        "Second Project",
    ]


def test_image_upload_requires_admin_authentication(client_and_engine):
    client, _ = client_and_engine
    response = client.post(
        "/api/v1/cms/admin/uploads",
        files={"file": ("pixel.png", bytes([137, 80, 78, 71, 13, 10, 26, 10]), "image/png")},
    )
    assert response.status_code == 401


def make_test_image(image_format: str) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (2, 2), color="white").save(buffer, format=image_format)
    return buffer.getvalue()


def test_image_upload_accepts_valid_png_and_returns_public_url(client_and_engine, monkeypatch, tmp_path):
    client, _ = client_and_engine
    monkeypatch.setattr(api, "UPLOAD_DIR", tmp_path)
    png = make_test_image("PNG")
    response = client.post(
        "/api/v1/cms/admin/uploads",
        headers=admin_headers(client),
        files={"file": ("pixel.png", png, "image/png")},
    )
    assert response.status_code == 201
    assert response.json()["url"].endswith(".png")
    assert (tmp_path / response.json()["filename"]).read_bytes() == png


def test_image_upload_rejects_pixel_decode_failure(client_and_engine, monkeypatch):
    client, _ = client_and_engine
    png = make_test_image("PNG")

    class CorruptPixelData:
        format = "PNG"
        width = 2
        height = 2

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def seek(self, frame):
            assert frame == 0

        def load(self):
            raise OSError("corrupt compressed pixel data")

    monkeypatch.setattr(api.Image, "open", lambda *_args, **_kwargs: CorruptPixelData())
    response = client.post(
        "/api/v1/cms/admin/uploads",
        headers=admin_headers(client),
        files={"file": ("corrupt.png", png, "image/png")},
    )
    assert response.status_code == 415


def test_image_upload_rejects_excessive_pixel_dimensions(client_and_engine, monkeypatch):
    client, _ = client_and_engine
    monkeypatch.setattr(api, "MAX_IMAGE_PIXELS", 3)
    response = client.post(
        "/api/v1/cms/admin/uploads",
        headers=admin_headers(client),
        files={"file": ("large.png", make_test_image("PNG"), "image/png")},
    )
    assert response.status_code == 415


def test_image_upload_rejects_truncated_image_with_valid_signature(client_and_engine):
    client, _ = client_and_engine
    truncated_png = bytes([137, 80, 78, 71, 13, 10, 26, 10])
    response = client.post(
        "/api/v1/cms/admin/uploads",
        headers=admin_headers(client),
        files={"file": ("truncated.png", truncated_png, "image/png")},
    )
    assert response.status_code == 415


def test_image_upload_rejects_content_type_mismatch_and_unsupported_type(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    png_as_jpeg = client.post(
        "/api/v1/cms/admin/uploads",
        headers=headers,
        files={"file": ("fake.jpg", make_test_image("PNG"), "image/jpeg")},
    )
    unsupported = client.post(
        "/api/v1/cms/admin/uploads",
        headers=headers,
        files={"file": ("file.svg", b"<svg/>", "image/svg+xml")},
    )
    assert png_as_jpeg.status_code == 415
    assert unsupported.status_code == 415


def test_image_upload_accepts_supported_image_formats(client_and_engine, monkeypatch, tmp_path):
    client, _ = client_and_engine
    monkeypatch.setattr(api, "UPLOAD_DIR", tmp_path)
    headers = admin_headers(client)
    for image_format, mime, suffix in (
        ("JPEG", "image/jpeg", ".jpg"),
        ("PNG", "image/png", ".png"),
        ("WEBP", "image/webp", ".webp"),
        ("GIF", "image/gif", ".gif"),
    ):
        response = client.post(
            "/api/v1/cms/admin/uploads",
            headers=headers,
            files={"file": (f"valid{suffix}", make_test_image(image_format), mime)},
        )
        assert response.status_code == 201
        assert response.json()["url"].endswith(suffix)

def test_image_upload_rejects_mismatched_signature_and_unsupported_type(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    mismatch = client.post(
        "/api/v1/cms/admin/uploads",
        headers=headers,
        files={"file": ("fake.png", b"not a png", "image/png")},
    )
    unsupported = client.post(
        "/api/v1/cms/admin/uploads",
        headers=headers,
        files={"file": ("file.svg", b"<svg/>", "image/svg+xml")},
    )
    assert mismatch.status_code == 415
    assert unsupported.status_code == 415


def test_image_upload_enforces_configured_size_limit(client_and_engine, monkeypatch):
    client, _ = client_and_engine
    monkeypatch.setattr(api, "MAX_UPLOAD_BYTES", 8)
    response = client.post(
        "/api/v1/cms/admin/uploads",
        headers=admin_headers(client),
        files={"file": ("large.png", bytes([137, 80, 78, 71, 13, 10, 26, 10, 0]), "image/png")},
    )
    assert response.status_code == 413



def test_inquiry_csv_export_requires_admin_and_includes_saved_inquiries(client_and_engine):
    client, _ = client_and_engine
    assert client.get("/api/v1/cms/admin/inquiries/export.csv").status_code == 401

    client.post(
        "/api/v1/cms/inquiries",
        json={
            "name": "Export Test",
            "email": "export@example.com",
            "service": "Web",
            "project_details": "Please contact me, thanks.",
        },
    )
    response = client.get(
        "/api/v1/cms/admin/inquiries/export.csv",
        headers=admin_headers(client),
    )
    assert response.status_code == 200
    assert response.content.startswith(b"\xef\xbb\xbf")
    assert "text/csv" in response.headers["content-type"]
    assert "attachment;" in response.headers["content-disposition"]
    assert "Name,Email,Phone,Service,Project details" in response.text
    assert "Export Test,export@example.com,,Web," in response.text


def test_inquiry_csv_export_neutralizes_spreadsheet_formulas(client_and_engine):
    client, _ = client_and_engine
    client.post(
        "/api/v1/cms/inquiries",
        json={
            "name": "=HYPERLINK(\"https://example.com\",\"click\")",
            "email": "formula@example.com",
            "service": "+cmd",
            "project_details": "@SUM(1,2)",
        },
    )
    response = client.get(
        "/api/v1/cms/admin/inquiries/export.csv",
        headers=admin_headers(client),
    )
    assert response.status_code == 200
    assert "'=HYPERLINK" in response.text
    assert "'+cmd" in response.text
    assert "'@SUM" in response.text



def test_admin_can_filter_inquiries_by_status(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    for name in ("New message", "Completed message"):
        response = client.post(
            "/api/v1/cms/inquiries",
            json={
                "name": name,
                "email": "filter@example.com",
                "service": "Web",
                "project_details": "Please contact me about this project.",
            },
        )
        assert response.status_code == 201
    inquiries = client.get("/api/v1/cms/admin/inquiries", headers=headers)
    completed_id = next(item["id"] for item in inquiries.json()["items"] if item["name"] == "Completed message")
    updated = client.patch(
        f"/api/v1/cms/admin/inquiries/{completed_id}",
        headers=headers,
        json={"status": "completed"},
    )
    assert updated.status_code == 200

    new_only = client.get("/api/v1/cms/admin/inquiries?status_filter=new", headers=headers)
    completed_only = client.get("/api/v1/cms/admin/inquiries?status_filter=completed", headers=headers)
    assert new_only.status_code == 200
    assert [item["name"] for item in new_only.json()["items"]] == ["New message"]
    assert completed_only.status_code == 200
    assert [item["name"] for item in completed_only.json()["items"]] == ["Completed message"]


def test_admin_inquiry_filter_rejects_unknown_status(client_and_engine):
    client, _ = client_and_engine
    response = client.get(
        "/api/v1/cms/admin/inquiries?status_filter=unknown",
        headers=admin_headers(client),
    )
    assert response.status_code == 422


def test_admin_dashboard_summary_requires_authentication_and_counts_content(client_and_engine):
    client, engine = client_and_engine
    assert client.get("/api/v1/cms/admin/dashboard/summary").status_code == 401
    with Session(engine) as session:
        session.add_all([
            api.CMSItem(resource="services", data={"title": "Published service", "is_published": True}),
            api.CMSItem(resource="services", data={"title": "Draft service", "is_published": False}),
            api.CMSItem(resource="services", data={"title": "Legacy published service"}),
            api.CMSItem(resource="projects", data={"title": "Published project", "is_published": True}),
            api.Inquiry(name="New inquiry", email="new@example.com", project_details="Please contact me.", status="new"),
            api.Inquiry(name="Done inquiry", email="done@example.com", project_details="Project details here.", status="completed"),
        ])
        session.commit()
    response = client.get("/api/v1/cms/admin/dashboard/summary", headers=admin_headers(client))
    assert response.status_code == 200
    data = response.json()
    assert data["inquiries"] == {"total": 2, "new": 1, "in_progress": 0, "completed": 1, "spam": 0}
    assert data["content"]["services"] == {"total": 3, "published": 2, "draft": 1}
    assert data["content"]["projects"] == {"total": 1, "published": 1, "draft": 0}
    assert data["content"]["team"] == {"total": 0, "published": 0, "draft": 0}


def test_general_site_settings_are_managed_and_public_only_when_published(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    assert client.get("/api/v1/cms/admin/general-settings", headers=headers).status_code == 200
    created = client.post(
        "/api/v1/cms/admin/general-settings",
        headers=headers,
        json={
            "site_name": "SympoLab",
            "tagline": "Products. Services. Growth.",
            "meta_title": "SympoLab — Digital Products",
            "meta_description": "Thoughtful software and digital solutions.",
            "is_published": False,
        },
    )
    assert created.status_code == 201
    record_id = created.json()["id"]
    assert client.get("/api/v1/public/general-settings").json() == []

    updated = client.patch(
        f"/api/v1/cms/admin/general-settings/{record_id}",
        headers=headers,
        json={"is_published": True, "meta_title": "SympoLab | Products. Services. Growth."},
    )
    assert updated.status_code == 200
    public = client.get("/api/v1/public/general-settings")
    assert public.status_code == 200
    assert len(public.json()) == 1
    assert public.json()[0]["meta_title"] == "SympoLab | Products. Services. Growth."
    assert client.get("/api/v1/cms/admin/general-settings").status_code == 401



def test_service_and_project_slugs_must_be_unique(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)

    service = client.post(
        "/api/v1/cms/admin/services",
        headers=headers,
        json={"slug": "web-development", "title": "Web Development"},
    )
    duplicate_service = client.post(
        "/api/v1/cms/admin/services",
        headers=headers,
        json={"slug": "web-development", "title": "Another service"},
    )
    uppercase_service = client.post(
        "/api/v1/cms/admin/services",
        headers=headers,
        json={"slug": "WEB-DEVELOPMENT", "title": "Uppercase slug"},
    )
    project = client.post(
        "/api/v1/cms/admin/projects",
        headers=headers,
        json={"slug": "booking-platform", "title": "Booking Platform"},
    )
    duplicate_project = client.post(
        "/api/v1/cms/admin/projects",
        headers=headers,
        json={"slug": "booking-platform", "title": "Another project"},
    )

    assert service.status_code == 201
    assert duplicate_service.status_code == 409
    assert uppercase_service.status_code == 422
    assert project.status_code == 201
    assert duplicate_project.status_code == 409


def test_updating_record_to_another_records_slug_is_rejected_but_own_slug_is_allowed(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    first = client.post(
        "/api/v1/cms/admin/services",
        headers=headers,
        json={"slug": "first-service", "title": "First"},
    ).json()
    second = client.post(
        "/api/v1/cms/admin/services",
        headers=headers,
        json={"slug": "second-service", "title": "Second"},
    ).json()

    conflict = client.patch(
        f"/api/v1/cms/admin/services/{second['id']}",
        headers=headers,
        json={"slug": "first-service"},
    )
    unchanged = client.patch(
        f"/api/v1/cms/admin/services/{first['id']}",
        headers=headers,
        json={"slug": "first-service"},
    )

    assert conflict.status_code == 409
    assert unchanged.status_code == 200



def test_inquiries_support_status_filtered_pagination(client_and_engine, monkeypatch):
    # This test exercises pagination, not the public submission throttle.
    monkeypatch.setattr(api, "INQUIRY_RATE_LIMIT", 10)
    client, _ = client_and_engine
    headers = admin_headers(client)
    for index in range(7):
        response = client.post(
            "/api/v1/cms/inquiries",
            json={
                "name": f"Visitor {index}",
                "email": f"visitor{index}@example.com",
                "service": "Web",
                "project_details": "Please contact me about a website.",
            },
        )
        assert response.status_code == 201

    first_page = client.get(
        "/api/v1/cms/admin/inquiries?page=1&per_page=3",
        headers=headers,
    )
    second_page = client.get(
        "/api/v1/cms/admin/inquiries?page=2&per_page=3",
        headers=headers,
    )
    filtered = client.get(
        "/api/v1/cms/admin/inquiries?status_filter=new&page=1&per_page=5",
        headers=headers,
    )

    assert first_page.status_code == second_page.status_code == filtered.status_code == 200
    assert first_page.json()["total"] == 7
    assert first_page.json()["pages"] == 3
    assert first_page.json()["page"] == 1
    assert len(first_page.json()["items"]) == 3
    assert len(second_page.json()["items"]) == 3
    assert {item["id"] for item in first_page.json()["items"]}.isdisjoint(
        {item["id"] for item in second_page.json()["items"]}
    )
    assert filtered.json()["total"] == 7
    assert all(item["status"] == "new" for item in filtered.json()["items"])



def test_inquiry_search_matches_all_fields_and_combines_with_status_filter(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    entries = [
        {
            "name": "Amina Rahman",
            "email": "amina@example.com",
            "service": "Brand design",
            "project_details": "Need a new visual identity.",
        },
        {
            "name": "Karim Hasan",
            "email": "karim@example.com",
            "service": "Web development",
            "project_details": "Please build an online store.",
        },
        {
            "name": "Nadia Islam",
            "email": "nadia@example.com",
            "service": "SEO",
            "project_details": "Improve organic search visibility.",
        },
    ]
    created_ids = []
    for entry in entries:
        response = client.post("/api/v1/cms/inquiries", json=entry)
        assert response.status_code == 201
        created_ids.append(response.json()["id"])

    client.patch(
        f"/api/v1/cms/admin/inquiries/{created_ids[1]}",
        headers=headers,
        json={"status": "completed"},
    )

    by_email = client.get(
        "/api/v1/cms/admin/inquiries?search=KARIM%40EXAMPLE.COM",
        headers=headers,
    )
    by_details = client.get(
        "/api/v1/cms/admin/inquiries?search=visual%20identity",
        headers=headers,
    )
    combined = client.get(
        "/api/v1/cms/admin/inquiries?search=example.com&status_filter=completed",
        headers=headers,
    )

    assert by_email.status_code == by_details.status_code == combined.status_code == 200
    assert [item["name"] for item in by_email.json()["items"]] == ["Karim Hasan"]
    assert [item["name"] for item in by_details.json()["items"]] == ["Amina Rahman"]
    assert combined.json()["total"] == 1
    assert [item["name"] for item in combined.json()["items"]] == ["Karim Hasan"]


def test_inquiry_search_treats_percent_and_underscore_as_literal_characters(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    records = [
        {
            "name": "Percent Match",
            "email": "percent@example.com",
            "service": "Web",
            "project_details": "The launch is 100% ready.",
        },
        {
            "name": "Underscore Match",
            "email": "underscore@example.com",
            "service": "Web",
            "project_details": "The internal project code is alpha_beta.",
        },
        {
            "name": "Ordinary Match",
            "email": "ordinary@example.com",
            "service": "Web",
            "project_details": "The launch is fully ready.",
        },
    ]
    for record in records:
        response = client.post("/api/v1/cms/inquiries", json=record)
        assert response.status_code == 201

    percent = client.get(
        "/api/v1/cms/admin/inquiries?search=%25",
        headers=headers,
    )
    underscore = client.get(
        "/api/v1/cms/admin/inquiries?search=alpha_beta",
        headers=headers,
    )
    assert percent.status_code == underscore.status_code == 200
    assert [item["name"] for item in percent.json()["items"]] == ["Percent Match"]
    assert [item["name"] for item in underscore.json()["items"]] == ["Underscore Match"]


def test_inquiry_search_rejects_excessively_long_query(client_and_engine):
    client, _ = client_and_engine
    response = client.get(
        "/api/v1/cms/admin/inquiries?search=" + ("x" * 201),
        headers=admin_headers(client),
    )
    assert response.status_code == 422


def test_inquiry_pagination_rejects_invalid_bounds(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    assert client.get(
        "/api/v1/cms/admin/inquiries?page=0", headers=headers
    ).status_code == 422
    assert client.get(
        "/api/v1/cms/admin/inquiries?per_page=101", headers=headers
    ).status_code == 422



def test_service_and_project_slugs_reject_unsafe_url_characters(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    for resource in ("services", "projects"):
        response = client.post(
            "/api/v1/cms/admin/" + resource,
            headers=headers,
            json={"slug": "Invalid Slug/Path", "title": "Invalid URL"},
        )
        assert response.status_code == 422


def test_cms_content_payload_size_is_limited_on_create_and_update(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    oversized = {"title": "Large content", "description": "x" * (101 * 1024)}
    created = client.post(
        "/api/v1/cms/admin/blocks", headers=headers, json=oversized
    )
    assert created.status_code == 413

    normal = client.post(
        "/api/v1/cms/admin/blocks", headers=headers, json={"title": "Small"}
    )
    assert normal.status_code == 201
    updated = client.patch(
        "/api/v1/cms/admin/blocks/" + str(normal.json()["id"]),
        headers=headers,
        json={"description": "x" * (101 * 1024)},
    )
    assert updated.status_code == 413


def test_inquiry_csv_export_respects_status_and_search_filters(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    for name, email, details in (
        ("New website inquiry", "new@example.com", "Need a company website."),
        ("Completed app inquiry", "done@example.com", "Need a mobile application."),
        ("Another new inquiry", "other@example.com", "Need a booking platform."),
    ):
        client.post(
            "/api/v1/cms/inquiries",
            json={"name": name, "email": email, "service": "Development", "project_details": details},
        )
    listed = client.get("/api/v1/cms/admin/inquiries", headers=headers)
    completed_id = next(
        item["id"] for item in listed.json()["items"]
        if item["name"] == "Completed app inquiry"
    )
    client.patch(
        f"/api/v1/cms/admin/inquiries/{completed_id}",
        headers=headers,
        json={"status": "completed"},
    )

    filtered = client.get(
        "/api/v1/cms/admin/inquiries/export.csv?status_filter=completed&search=mobile",
        headers=headers,
    )
    assert filtered.status_code == 200
    assert "Completed app inquiry" in filtered.text
    assert "done@example.com" in filtered.text
    assert "New website inquiry" not in filtered.text
    assert "Another new inquiry" not in filtered.text

    invalid = client.get(
        "/api/v1/cms/admin/inquiries/export.csv?status_filter=unknown",
        headers=headers,
    )
    assert invalid.status_code == 422


def test_inquiry_csv_export_rejects_overlong_search(client_and_engine):
    client, _ = client_and_engine
    response = client.get(
        "/api/v1/cms/admin/inquiries/export.csv?search=" + ("x" * 201),
        headers=admin_headers(client),
    )
    assert response.status_code == 422


def test_inquiry_timestamps_include_explicit_utc_offset(client_and_engine):
    client, engine = client_and_engine
    from datetime import datetime

    with Session(engine) as session:
        session.add(
            api.Inquiry(
                name="Timezone Test",
                email="timezone@example.com",
                project_details="Please contact me about timezone handling.",
                created_at=datetime(2026, 1, 2, 3, 4, 5),
            )
        )
        session.commit()

    response = client.get(
        "/api/v1/cms/admin/inquiries", headers=admin_headers(client)
    )
    assert response.status_code == 200
    timestamp = response.json()["items"][0]["created_at"]
    assert timestamp == "2026-01-02T03:04:05+00:00"



def test_admin_content_lists_follow_configured_display_order(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    created = []
    for title, order in (("Third", 30), ("First", 10), ("Second", 20)):
        response = client.post(
            "/api/v1/cms/admin/services",
            headers=headers,
            json={"title": title, "sort_order": order},
        )
        assert response.status_code == 201
        created.append(response.json()["id"])

    response = client.get("/api/v1/cms/admin/services", headers=headers)

    assert response.status_code == 200
    assert [item["title"] for item in response.json()] == ["First", "Second", "Third"]


def test_admin_content_order_keeps_records_without_order_at_end(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    client.post("/api/v1/cms/admin/projects", headers=headers, json={"title": "Unordered"})
    client.post("/api/v1/cms/admin/projects", headers=headers, json={"title": "Ordered", "sort_order": 1})

    response = client.get("/api/v1/cms/admin/projects", headers=headers)

    assert response.status_code == 200
    assert [item["title"] for item in response.json()] == ["Ordered", "Unordered"]



def test_public_content_lists_follow_configured_display_order(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)
    for title, order in (("Third", 30), ("First", 10), ("Second", 20)):
        response = client.post(
            "/api/v1/cms/admin/services",
            headers=headers,
            json={"title": title, "sort_order": order, "is_published": True},
        )
        assert response.status_code == 201
    client.post(
        "/api/v1/cms/admin/services",
        headers=headers,
        json={"title": "Unordered", "is_published": True},
    )
    client.post(
        "/api/v1/cms/admin/services",
        headers=headers,
        json={"title": "Hidden", "sort_order": 5, "is_published": False},
    )

    response = client.get("/api/v1/public/services")

    assert response.status_code == 200
    assert [item["title"] for item in response.json()] == [
        "First", "Second", "Third", "Unordered"
    ]



def test_admin_login_is_rate_limited_after_five_failed_attempts(client_and_engine):
    client, engine = client_and_engine
    for attempt in range(5):
        response = client.post(
            "/api/v1/auth/login",
            data={"username": api.ADMIN_EMAIL, "password": f"wrong-password-{attempt}"},
        )
        assert response.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        data={"username": api.ADMIN_EMAIL, "password": api.ADMIN_PASSWORD},
    )

    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"].isdigit()
    assert "Too many login attempts" in blocked.json()["detail"]
    with Session(engine) as session:
        assert session.scalar(select(api.LoginAttempt).limit(1)) is not None


def test_successful_admin_login_clears_failed_attempts(client_and_engine):
    client, engine = client_and_engine
    for attempt in range(4):
        response = client.post(
            "/api/v1/auth/login",
            data={"username": api.ADMIN_EMAIL, "password": f"wrong-password-{attempt}"},
        )
        assert response.status_code == 401

    valid = client.post(
        "/api/v1/auth/login",
        data={"username": api.ADMIN_EMAIL, "password": api.ADMIN_PASSWORD},
    )

    assert valid.status_code == 200
    with Session(engine) as session:
        assert session.scalars(select(api.LoginAttempt)).all() == []



def test_contact_inquiry_honeypot_silently_discards_automated_submission(client_and_engine):
    client, engine = client_and_engine
    response = client.post(
        "/api/v1/cms/inquiries",
        json={
            "name": "Automated Visitor",
            "email": "bot@example.com",
            "phone": None,
            "service": "Development",
            "project_details": "Please contact me about an automated inquiry.",
            "website": "https://spam.example",
        },
    )

    assert response.status_code == 201
    assert response.json() == {"message": "Inquiry received"}
    with Session(engine) as session:
        assert session.scalar(select(api.Inquiry).limit(1)) is None


def test_contact_inquiry_accepts_empty_honeypot_field(client_and_engine):
    client, engine = client_and_engine
    response = client.post(
        "/api/v1/cms/inquiries",
        json={
            "name": "Real Visitor",
            "email": "real@example.com",
            "phone": None,
            "service": "Development",
            "project_details": "I would like to discuss a real project.",
            "website": "",
        },
    )

    assert response.status_code == 201
    with Session(engine) as session:
        saved = session.scalar(select(api.Inquiry).limit(1))
        assert saved is not None
        assert saved.email == "real@example.com"



def test_public_contact_form_is_rate_limited_by_client_ip(client_and_engine, monkeypatch):
    client, engine = client_and_engine
    monkeypatch.setattr(api, "INQUIRY_RATE_LIMIT", 2)
    monkeypatch.setattr(api, "INQUIRY_RATE_WINDOW_MINUTES", 15)
    payload = {
        "name": "Contact Visitor",
        "email": "visitor@example.com",
        "service": "Development",
        "project_details": "I would like to discuss a website project.",
    }

    first = client.post("/api/v1/cms/inquiries", json=payload)
    second = client.post("/api/v1/cms/inquiries", json=payload)
    blocked = client.post("/api/v1/cms/inquiries", json=payload)

    assert first.status_code == 201
    assert second.status_code == 201
    assert blocked.status_code == 429
    assert blocked.headers["Retry-After"].isdigit()
    assert "Too many inquiries" in blocked.json()["detail"]
    with Session(engine) as session:
        assert len(session.scalars(select(api.Inquiry)).all()) == 2
        attempts = session.scalars(select(api.InquiryAttempt)).all()
        assert len(attempts) == 2
        assert all(len(item.fingerprint) == 64 for item in attempts)



def test_api_responses_include_baseline_security_headers(client_and_engine):
    client, _ = client_and_engine
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
    assert response.headers["x-permitted-cross-domain-policies"] == "none"


def test_authentication_and_admin_responses_are_not_cacheable(client_and_engine):
    client, _ = client_and_engine
    login = client.post(
        "/api/v1/auth/login",
        data={"username": api.ADMIN_EMAIL, "password": api.ADMIN_PASSWORD},
    )
    assert login.status_code == 200
    assert login.headers["cache-control"] == "no-store"
    assert login.headers["pragma"] == "no-cache"

    admin = client.get(
        "/api/v1/cms/admin/services",
        headers={"Authorization": "Bearer invalid-token"},
    )
    assert admin.status_code == 401
    assert admin.headers["cache-control"] == "no-store"
    assert admin.headers["pragma"] == "no-cache"



def test_admin_content_changes_are_recorded_in_audit_log(client_and_engine):
    client, _ = client_and_engine
    headers = admin_headers(client)

    created = client.post(
        "/api/v1/cms/admin/services",
        headers=headers,
        json={"title": "Audit test service", "description": "Private description must not be copied"},
    )
    assert created.status_code == 201
    record_id = created.json()["id"]

    updated = client.patch(
        f"/api/v1/cms/admin/services/{record_id}",
        headers=headers,
        json={"title": "Updated audit test service"},
    )
    assert updated.status_code == 200

    deleted = client.delete(
        f"/api/v1/cms/admin/services/{record_id}",
        headers=headers,
    )
    assert deleted.status_code == 204

    log = client.get("/api/v1/cms/admin/audit-log?page=1&per_page=10", headers=headers)
    assert log.status_code == 200
    assert log.json()["total"] == 3
    entries = log.json()["items"]
    assert [entry["action"] for entry in entries] == ["delete", "update", "create"]
    assert all(entry["resource"] == "services" for entry in entries)
    assert all(entry["record_id"] == record_id for entry in entries)
    assert all(entry["actor"] == api.ADMIN_EMAIL for entry in entries)
    assert "description" not in str(entries)


def test_audit_log_requires_admin_authentication_and_paginates(client_and_engine):
    client, _ = client_and_engine
    assert client.get("/api/v1/cms/admin/audit-log").status_code == 401
    headers = admin_headers(client)
    for index in range(3):
        response = client.post(
            "/api/v1/cms/admin/projects",
            headers=headers,
            json={"title": f"Audit project {index}"},
        )
        assert response.status_code == 201

    page = client.get(
        "/api/v1/cms/admin/audit-log?page=1&per_page=2",
        headers=headers,
    )
    assert page.status_code == 200
    assert page.json()["total"] == 3
    assert page.json()["pages"] == 2
    assert len(page.json()["items"]) == 2

    filtered = client.get(
        "/api/v1/cms/admin/audit-log?action=create&resource=projects&search=admin",
        headers=headers,
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 3
    assert all(entry["action"] == "create" for entry in filtered.json()["items"])
    assert all(entry["resource"] == "projects" for entry in filtered.json()["items"])

    action_search = client.get(
        "/api/v1/cms/admin/audit-log?search=create",
        headers=headers,
    )
    assert action_search.status_code == 200
    assert action_search.json()["total"] == 3
    assert all(entry["action"] == "create" for entry in action_search.json()["items"])

    no_matches = client.get(
        "/api/v1/cms/admin/audit-log?action=delete&resource=projects",
        headers=headers,
    )
    assert no_matches.status_code == 200
    assert no_matches.json()["total"] == 0
