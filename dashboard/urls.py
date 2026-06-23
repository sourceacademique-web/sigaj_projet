from django.urls import path

from . import views

app_name = 'dashboard'

urlpatterns = [
    path('', views.home, name='home'),
    path('systemes/', views.system_list, name='system_list'),
    path('systemes/<str:app_label>/', views.system_detail, name='system_detail'),
    path('faiblesses/', views.weakness_list, name='weakness_list'),
    path('faiblesses/<str:app_label>/<int:pk>/', views.weakness_detail, name='weakness_detail'),
    path('categories/<slug:slug>/', views.category_detail, name='category_detail'),
    path('solutions/', views.solutions, name='solutions'),
]
