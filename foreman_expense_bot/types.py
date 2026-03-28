from typing import NewType

import uuid

ProjectId = NewType("ProjectId", uuid.UUID)
HelperId = NewType("HelperId", uuid.UUID)
TelegramId = NewType("TelegramId", int)
