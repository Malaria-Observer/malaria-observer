from django.conf import settings


def google_analytics(request):
    return {"GOOGLE_ANALYTICS_ID": settings.GOOGLE_ANALYTICS_ID}


def app_version(request):
    # The footer reads "Version 1.4.0+2/31fc1c7", so drop the tag's leading
    # "v" (settings.APP_VERSION is "v1.4.0+2/31fc1c7").
    return {"APP_VERSION": settings.APP_VERSION.removeprefix("v")}
