from django.conf import settings


def cloudflare_web_analytics(request):
    # No beacon in the Wagtail and Django admin or in page previews, so
    # editors' own visits aren't counted. The admin test is the same one the
    # CSP scope middleware uses.
    in_admin = request.path_info.lstrip("/").startswith(
        tuple(settings.ADMIN_PATH_PREFIXES)
    )
    if in_admin or getattr(request, "is_preview", False):
        return {"CLOUDFLARE_WEB_ANALYTICS_TOKEN": ""}
    return {"CLOUDFLARE_WEB_ANALYTICS_TOKEN": settings.CLOUDFLARE_WEB_ANALYTICS_TOKEN}


def app_version(request):
    # The footer reads "Version 1.4.0+2/31fc1c7", so drop the tag's leading
    # "v" (settings.APP_VERSION is "v1.4.0+2/31fc1c7").
    return {"APP_VERSION": settings.APP_VERSION.removeprefix("v")}
