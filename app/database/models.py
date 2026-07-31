"""Register all SQLAlchemy models for Alembic metadata discovery."""

from app.admin.models import AuditLog
from app.calls.models import Call, CallEvent, CallParticipant
from app.chats.models import Chat, ChatParticipant
from app.groups.models import (
    Group,
    GroupAnnouncement,
    GroupInvite,
    GroupMember,
    GroupPoll,
    PollOption,
    PollVote,
)
from app.location.models import LiveLocation
from app.media.models import MediaFile
from app.messages.models import Message, MessageDeletion, MessageReaction, MessageReceipt
from app.notifications.models import Notification
from app.profiles.models import Profile
from app.servers.models import (
    Server,
    ServerBan,
    ServerCategory,
    ServerChannel,
    ServerChannelReadState,
    ServerEmoji,
    ServerInvite,
    ServerMember,
    ServerMessage,
    ServerMessageReaction,
    ServerRole,
)
from app.settings.models import UserSettings
from app.status.models import (
    Status,
    StatusMedia,
    StatusMute,
    StatusReaction,
    StatusReply,
    StatusViewer,
)
from app.users.models import Block, FriendRequest, Friendship, RefreshToken, Report, User

__all__ = [
    "AuditLog",
    "Block",
    "Call",
    "CallEvent",
    "CallParticipant",
    "Chat",
    "ChatParticipant",
    "FriendRequest",
    "Friendship",
    "Group",
    "GroupAnnouncement",
    "GroupInvite",
    "GroupMember",
    "GroupPoll",
    "LiveLocation",
    "MediaFile",
    "Message",
    "MessageDeletion",
    "MessageReaction",
    "MessageReceipt",
    "Notification",
    "PollOption",
    "PollVote",
    "Profile",
    "RefreshToken",
    "Report",
    "Server",
    "ServerBan",
    "ServerCategory",
    "ServerChannel",
    "ServerChannelReadState",
    "ServerEmoji",
    "ServerInvite",
    "ServerMember",
    "ServerMessage",
    "ServerMessageReaction",
    "ServerRole",
    "Status",
    "StatusMedia",
    "StatusMute",
    "StatusReaction",
    "StatusReply",
    "StatusViewer",
    "User",
    "UserSettings",
]
