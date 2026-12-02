from django.conf import settings


def google_analytics(request):
    return {"GOOGLE_ANALYTICS_ID": settings.GOOGLE_ANALYTICS_ID}


def app_version(request):
    return {"APP_VERSION": settings.APP_VERSION}
