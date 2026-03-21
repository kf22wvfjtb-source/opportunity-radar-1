"""Test that all expected API routes are registered."""
from app.main import app


def test_all_routes_registered():
    """Verify that all expected route paths exist in the app."""
    routes = [route.path for route in app.routes]

    expected_routes = [
        "/health",
        "/api/v1/reports",
        "/api/v1/reports/today",
        "/api/v1/reports/{report_date}",
        "/api/v1/opportunities",
        "/api/v1/opportunities/{opportunity_id}",
        "/api/v1/sources",
        "/api/v1/sources/{source_id}",
        "/api/v1/preferences",
        "/api/v1/preferences/stated",
        "/api/v1/preferences/learning-status",
        "/api/v1/analyze/trigger",
        "/api/v1/stats",
    ]

    for route in expected_routes:
        assert route in routes, f"Route {route} not found. Available routes: {routes}"


def test_route_methods():
    """Verify key routes have the correct HTTP methods."""
    # Collect all methods per path (a path can appear multiple times for different methods)
    route_methods: dict[str, set[str]] = {}
    for route in app.routes:
        if hasattr(route, "methods"):
            if route.path not in route_methods:
                route_methods[route.path] = set()
            route_methods[route.path].update(route.methods)

    assert "GET" in route_methods.get("/api/v1/reports", set())
    assert "GET" in route_methods.get("/api/v1/reports/today", set())
    assert "GET" in route_methods.get("/api/v1/opportunities", set())
    assert "PATCH" in route_methods.get("/api/v1/opportunities/{opportunity_id}", set())
    assert "GET" in route_methods.get("/api/v1/sources", set())
    assert "POST" in route_methods.get("/api/v1/sources", set())
    assert "DELETE" in route_methods.get("/api/v1/sources/{source_id}", set())
    assert "GET" in route_methods.get("/api/v1/preferences", set())
    assert "PUT" in route_methods.get("/api/v1/preferences/stated", set())
    assert "POST" in route_methods.get("/api/v1/analyze/trigger", set())
    assert "GET" in route_methods.get("/api/v1/stats", set())
