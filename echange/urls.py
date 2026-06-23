# lesson_exchange/urls.py
from django.urls import path
from . import views

app_name = 'echange'

urlpatterns = [
    path('upload/', views.upload_item_view, name='upload_item'),
    path('upload/success/', views.upload_success_view, name='upload_success'),
    path('view/', views.view_items_view, name='view_items'),
]