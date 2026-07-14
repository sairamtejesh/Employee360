from django.urls import path

from .views import (
    ChatConversationClearView,
    ChatConversationDeleteView,
    ChatConversationDetailView,
    ChatConversationListCreateView,
    ChatMarkReadView,
    ChatMessageDeleteView,
    ChatMessageHistoryView,
    ChatUnreadCountView,
    ChatUserSearchView,
)

urlpatterns = [
    path("users/", ChatUserSearchView.as_view()),
    path("unread-count/", ChatUnreadCountView.as_view()),
    path("conversations/", ChatConversationListCreateView.as_view()),
    path("conversations/<int:pk>/", ChatConversationDetailView.as_view()),
    path("conversations/<int:pk>/clear/", ChatConversationClearView.as_view()),
    path("conversations/<int:pk>/delete/", ChatConversationDeleteView.as_view()),
    path("conversations/<int:pk>/messages/", ChatMessageHistoryView.as_view()),
    path("conversations/<int:pk>/read/", ChatMarkReadView.as_view()),
    path("messages/<int:pk>/", ChatMessageDeleteView.as_view()),
]
