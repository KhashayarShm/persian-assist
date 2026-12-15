from .assistant import suggest
from django.urls import path
from . import demo

app_name = 'myassist'
urlpatterns = [
    path('suggest/', suggest, name='suggest'),
    path('', demo.home, name='index'),
    path('draft/', demo.draft, name='draft'),
    path('save/', demo.save, name='save'),
]
