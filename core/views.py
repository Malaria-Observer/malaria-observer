from django.http import HttpRequest, HttpResponse
from django.views.decorators.http import require_safe

ROBOTS_TXT = """\
User-agent: *
Allow: /
Disallow: /explorer/
Disallow: /search/

Sitemap: https://malaria.observer/sitemap.xml
"""


@require_safe
def robots_txt(request: HttpRequest) -> HttpResponse:
    return HttpResponse(ROBOTS_TXT, content_type="text/plain; charset=utf-8")
