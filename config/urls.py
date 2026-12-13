from django.conf import settings
from django.contrib import admin
from django.http import FileResponse, Http404
from django.urls import include, path, re_path
from django.views.static import serve


def spa(request):
    """Serve the React app's index.html for any client-side route."""
    index = settings.FRONTEND_DIST / "index.html"
    if not index.exists():
        raise Http404("Frontend not built: run `npm run build` in frontend/.")
    response = FileResponse(open(index, "rb"), content_type="text/html")
    response["Cache-Control"] = "no-cache"
    return response


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("rentals.urls")),
    path("api/", include("rbac.urls")),
]

if settings.DEBUG or settings.SERVE_MEDIA:
    media = settings.MEDIA_URL.strip("/")
    urlpatterns.append(re_path(rf"^{media}/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}))

# Everything else is the React app (only when it has been built).
urlpatterns.append(re_path(r"^(?!api/|admin/|media/|static/).*$", spa))
