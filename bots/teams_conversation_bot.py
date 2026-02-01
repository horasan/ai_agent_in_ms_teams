# Copyright (c) Microsoft Corporation. All rights reserved.
# Licensed under the MIT License.

import os
import json
import sys
from os.path import abspath, dirname


from typing import List
from botbuilder.core import CardFactory, TurnContext, MessageFactory
from botbuilder.core.teams import TeamsActivityHandler, TeamsInfo
from botbuilder.schema import CardAction, HeroCard, Mention, ConversationParameters, Attachment, Activity
from botbuilder.schema.teams import TeamInfo, TeamsChannelAccount
from botbuilder.schema._connector_client_enums import ActionTypes

import ollama
from botbuilder.core import TurnContext
from botbuilder.schema import Activity, ActivityTypes
import asyncio
import ollama

# Add the project root to the Python path
sys.path.insert(0, dirname(dirname(abspath(__file__))))
from app_data.app_prompt import BOT_SYSTEM_PROMPT, NON_TECHNICAL_SYSTEM_PROMPT

ADAPTIVECARDTEMPLATE = "resources/UserMentionCardTemplate.json"

class TeamsConversationBot(TeamsActivityHandler):
    conversation_references = {}

    def __init__(self, app_id: str, app_password: str):
        self._app_id = app_id
        self._app_password = app_password

    async def on_teams_members_added(  # pylint: disable=unused-argument
        self,
        teams_members_added: list[TeamsChannelAccount],
        team_info: TeamInfo,
        turn_context: TurnContext,
    ):
        for member in teams_members_added:
            if member.id != turn_context.activity.recipient.id:
                await turn_context.send_activity(
                    f"Welcome to the team { member.given_name } { member.surname }. "
                )


    async def on_message_activity(self, turn_context: TurnContext):

        # ---- LOG TENANT + USER INFO HERE ----
        print("=== TEAMS DEBUG INFO ===")
        print("Tenant ID:", turn_context.activity.conversation.tenant_id)
        print("User Name:", turn_context.activity.from_property.name)
        print("User AAD Object ID:", turn_context.activity.from_property.aad_object_id)
        print("User ID:", turn_context.activity.from_property.id)
        print("========================")


        TurnContext.remove_recipient_mention(turn_context.activity)
        text = (turn_context.activity.text or "").strip().lower()
        print(f"Received message text: {text}")
        # ---- ORIGINAL COMMAND LOGIC ----

        if "mention me" in text:
            await self._mention_adaptive_card_activity(turn_context)
            return

        if "mention" in text:
            await self._mention_activity(turn_context)
            return

        if "update" in text:
            await self._send_card(turn_context, True)
            return

        if "message" in text:
            # Save the conversation reference for proactive messaging
            conversation_reference = TurnContext.get_conversation_reference(turn_context.activity)
            user_id = turn_context.activity.from_property.id
            TeamsConversationBot.conversation_references[user_id] = conversation_reference

            await self._message_all_members(turn_context)
            return

        if "who" in text:
            await self._get_member(turn_context)
            return

        if "delete" in text:
            await self._delete_card_activity(turn_context)
            return

        # ---- FALLBACK TO OLLAMA AI ----

        await turn_context.send_activity(Activity(type=ActivityTypes.typing))

        try:
            import asyncio
            import ollama

            loop = asyncio.get_event_loop()
            
            #llm_context = BOT_SYSTEM_PROMPT
            llm_context = NON_TECHNICAL_SYSTEM_PROMPT

            response = await loop.run_in_executor(
                None,
                lambda: ollama.chat(
                    model="llama3",
                    messages=[
                        {
                            "role": "system",
                            "content": llm_context
                        },
                        {
                            "role": "user",
                            "content": text
                        }
                    ],
                )
            )

            reply_text = response.get("message", {}).get("content", "").strip()

            if not reply_text:
                reply_text = "⚠️ Ollama returned an empty response."

            await turn_context.send_activity(
                Activity(
                    type=ActivityTypes.message,
                    text=reply_text
                )
            )

        except Exception as e:
            await turn_context.send_activity(f"⚠️ Ollama Error: {str(e)}")

    async def on_message_activity_simple(self, turn_context: TurnContext):
        # Debug log
        print("MESSAGE RECEIVED FROM TEAMS")

        # Extract user text safely
        user_text = turn_context.activity.text or ""

        # Send typing indicator (Teams-safe)
        await turn_context.send_activity(
            Activity(type=ActivityTypes.typing)
        )

        try:
            # Run Ollama without blocking async loop
            loop = asyncio.get_event_loop()

            response = await loop.run_in_executor(
                None,
                lambda: ollama.chat(
                    model="llama3",
                    messages=[
                            {
                            "role": "system",
                            "content": """
                                You are a helpful assistant for my family.
                                My wife is wendy.
                                My daughter is dadi.
                                My son is mike.
                                My cat is Nink.
                                Answer in a friendly and concise manner.
                                Do not answer questions that are not about my family.
                                """
                        },
                        {"role": "user", "content": user_text}
                    ],
                )
            )

            reply_text = response.get("message", {}).get("content", "").strip()

            if not reply_text:
                reply_text = "⚠️ Ollama returned an empty response."

            # Send final reply (MUST be message type)
            await turn_context.send_activity(
                Activity(
                    type=ActivityTypes.message,
                    text=reply_text
                )
            )

        except Exception as e:
            await turn_context.send_activity(
                f"⚠️ Ollama Error: {str(e)}"
            )


    async def on_message_activity_old_1(self, turn_context: TurnContext):
        TurnContext.remove_recipient_mention(turn_context.activity)
        text = turn_context.activity.text.strip().lower()

        if "mention me" in text:
            await self._mention_adaptive_card_activity(turn_context)
            return

        if "mention" in text:
            await self._mention_activity(turn_context)
            return

        if "update" in text:
            await self._send_card(turn_context, True)
            return

        if "message" in text:
            # Save the conversation reference for proactive messaging
            conversation_reference = TurnContext.get_conversation_reference(turn_context.activity)
            user_id = turn_context.activity.from_property.id
            TeamsConversationBot.conversation_references[user_id] = conversation_reference

            await self._message_all_members(turn_context)
            return

        if "who" in text:
            await self._get_member(turn_context)
            return

        if "delete" in text:
            await self._delete_card_activity(turn_context)
            return

        await self._send_card(turn_context, False)
        return

    async def _mention_adaptive_card_activity(self, turn_context: TurnContext):
        try:
            member = await TeamsInfo.get_member(
                turn_context, turn_context.activity.from_property.id
            )
        except Exception as e:
            if "MemberNotFoundInConversation" in e.args[0]:
                await turn_context.send_activity("Member not found.")
                return
            else:
                raise

        card_path = os.path.join(os.getcwd(), ADAPTIVECARDTEMPLATE)
        with open(card_path, "rb") as in_file:
            template_json = json.load(in_file)
        
        for t in template_json["body"]:
            t["text"] = t["text"].replace("${userName}", member.name)        
        for e in template_json["msteams"]["entities"]:
            e["text"] = e["text"].replace("${userName}", member.name)
            e["mentioned"]["id"] = e["mentioned"]["id"].replace("${userUPN}", member.user_principal_name)
            e["mentioned"]["id"] = e["mentioned"]["id"].replace("${userAAD}", member.aad_object_id)
            e["mentioned"]["name"] = e["mentioned"]["name"].replace("${userName}", member.name)
        
        adaptive_card_attachment = Activity(
            attachments=[CardFactory.adaptive_card(template_json)]
        )
        await turn_context.send_activity(adaptive_card_attachment)

    async def _mention_activity(self, turn_context: TurnContext):
        mention = Mention(
            mentioned=turn_context.activity.from_property,
            text=f"<at>{turn_context.activity.from_property.name}</at>",
            type="mention",
        )

        reply_activity = MessageFactory.text(f"Hello {mention.text}")
        reply_activity.entities = [Mention().deserialize(mention.serialize())]
        await turn_context.send_activity(reply_activity)

    async def _send_card(self, turn_context: TurnContext, isUpdate):
        buttons = [
            CardAction(
                type=ActionTypes.message_back,
                title="Message all members",
                text="messageallmembers",
            ),
            CardAction(type=ActionTypes.message_back, title="Who am I?", text="whoami"),
            CardAction(type=ActionTypes.message_back, title="Find me in Adaptive Card", text="mention me"),
            CardAction(
                type=ActionTypes.message_back, title="Delete card", text="deletecard"
            ),
        ]
        if isUpdate:
            await self._send_update_card(turn_context, buttons)
        else:
            await self._send_welcome_card(turn_context, buttons)

    async def _send_welcome_card(self, turn_context: TurnContext, buttons):
        buttons.append(
            CardAction(
                type=ActionTypes.message_back,
                title="Update Card",
                text="updatecardaction",
                value={"count": 0},
            )
        )
        card = HeroCard(
            title="Welcome Card", text="Click the buttons.", buttons=buttons
        )
        await turn_context.send_activity(
            MessageFactory.attachment(CardFactory.hero_card(card))
        )

    async def _send_update_card(self, turn_context: TurnContext, buttons):
        data = turn_context.activity.value
        data["count"] += 1
        buttons.append(
            CardAction(
                type=ActionTypes.message_back,
                title="Update Card",
                text="updatecardaction",
                value=data,
            )
        )
        card = HeroCard(
            title="Updated card", text=f"Update count {data['count']}", buttons=buttons
        )

        updated_activity = MessageFactory.attachment(CardFactory.hero_card(card))
        updated_activity.id = turn_context.activity.reply_to_id
        await turn_context.update_activity(updated_activity)

    async def _get_member(self, turn_context: TurnContext):
        try:
            member = await TeamsInfo.get_member(
                turn_context, turn_context.activity.from_property.id
            )
        except Exception as e:
            if "MemberNotFoundInConversation" in e.args[0]:
                await turn_context.send_activity("Member not found.")
            else:
                raise
        else:
            await turn_context.send_activity(f"You are: {member.name}")

    async def _message_all_members(self, turn_context: TurnContext):
        team_members = await self._get_paged_members(turn_context)

        for member in team_members:
            user_id = member.id
            conversation_reference = TeamsConversationBot.conversation_references.get(user_id)
            if conversation_reference:
                async def send_message(tc: TurnContext):
                    await tc.send_activity(f"Hello {member.name}. I'm a Teams conversation bot.")

                await turn_context.adapter.continue_conversation(
                    conversation_reference,
                    send_message,
                    self._app_id
                )

        await turn_context.send_activity(
            MessageFactory.text("All messages have been sent")
        )

    async def _get_paged_members(
        self, turn_context: TurnContext
    ) -> List[TeamsChannelAccount]:
        paged_members = []
        continuation_token = None

        while True:
            current_page = await TeamsInfo.get_paged_members(
                turn_context, continuation_token, 100
            )
            continuation_token = current_page.continuation_token
            paged_members.extend(current_page.members)

            if continuation_token is None:
                break

        return paged_members

    async def _delete_card_activity(self, turn_context: TurnContext):
        await turn_context.delete_activity(turn_context.activity.reply_to_id)
