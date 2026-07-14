from django.urls import path

from .views import CopilotChatView, CopilotHistoryDetailView, CopilotHistoryView, CopilotNewChatView


urlpatterns = [
    path("chat", CopilotChatView.as_view()),
    path("new-chat", CopilotNewChatView.as_view()),
    path("history", CopilotHistoryView.as_view()),
    path("history/<int:pk>", CopilotHistoryDetailView.as_view()),
]
