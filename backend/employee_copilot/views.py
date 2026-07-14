import json

from django.db.models import Prefetch
from django.http import HttpResponse
from rest_framework.views import APIView

from office_work_tracker.responses import api_response

from .models import Conversation, Message
from .permissions import IsEmployeeCopilotUser
from .serializers import ChatRequestSerializer, ConversationDetailSerializer, ConversationListSerializer, ConversationUpdateSerializer
from .services import employee_conversations, prepare_chat, rate_limit_employee, stream_chat_response


def sse_event(event, data):
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


class CopilotChatView(APIView):
    permission_classes = [IsEmployeeCopilotUser]

    def post(self, request):
        employee = request.user.employee_profile
        if not rate_limit_employee(employee.id):
            return api_response(False, "Too many Copilot messages. Please wait a minute.", None, 429)
        serializer = ChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        conversation, _ = prepare_chat(employee, serializer.validated_data["message"], serializer.validated_data.get("conversation_id"))

        events = [sse_event("conversation", {"id": conversation.id, "title": conversation.title})]
        for chunk in stream_chat_response(employee, conversation, serializer.validated_data["message"]):
            events.append(sse_event("chunk", {"content": chunk}))
        events.append(sse_event("done", {"conversation_id": conversation.id}))

        response = HttpResponse("".join(events), content_type="text/event-stream")
        response["Cache-Control"] = "no-cache"
        response["X-Accel-Buffering"] = "no"
        return response


class CopilotNewChatView(APIView):
    permission_classes = [IsEmployeeCopilotUser]

    def post(self, request):
        conversation = Conversation.objects.create(employee=request.user.employee_profile, title="New chat")
        return api_response(True, "Chat created.", ConversationDetailSerializer(conversation).data, 201)


class CopilotHistoryView(APIView):
    permission_classes = [IsEmployeeCopilotUser]

    def get(self, request):
        conversations = employee_conversations(request.user.employee_profile)
        search = request.query_params.get("search")
        if search:
            conversations = conversations.filter(title__icontains=search)
        return api_response(True, "Copilot history fetched.", ConversationListSerializer(conversations[:60], many=True).data)

    def delete(self, request):
        employee_conversations(request.user.employee_profile).delete()
        return api_response(True, "Copilot history cleared.", None)


class CopilotHistoryDetailView(APIView):
    permission_classes = [IsEmployeeCopilotUser]

    def get_object(self, request, pk):
        return Conversation.objects.prefetch_related(
            Prefetch("messages", queryset=Message.objects.order_by("created_at", "id"))
        ).get(id=pk, employee=request.user.employee_profile)

    def get(self, request, pk):
        return api_response(True, "Copilot conversation fetched.", ConversationDetailSerializer(self.get_object(request, pk)).data)

    def patch(self, request, pk):
        conversation = self.get_object(request, pk)
        serializer = ConversationUpdateSerializer(conversation, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return api_response(True, "Copilot conversation updated.", ConversationListSerializer(conversation).data)

    def delete(self, request, pk):
        self.get_object(request, pk).delete()
        return api_response(True, "Copilot conversation deleted.", None)
