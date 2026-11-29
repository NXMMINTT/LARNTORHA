"""หลานโทรหา on AgentCore Runtime: the text version of the daily call, behind the runtime's entrypoint.

This file is the source. cloud/sync.py copies it, with agent/ and data/, into LarnTorHaCloud/app/LarnTorHa/,
which is what `agentcore deploy` packages. Edit here, then run the sync, then deploy.
Send {"stream": true} in the payload to get the reply as it is written (server-sent events); without it the reply
comes back in one piece. Telephone, voice and LINE are still stubbed: LINE cards come back in the reply. Seed data only.
"""
import asyncio

from bedrock_agentcore.runtime import BedrockAgentCoreApp

from agent.call_api import handle, handle_stream, live_turn, live_turn_stream

app = BedrockAgentCoreApp()


@app.entrypoint
async def invoke(payload, context=None):
    session_id = getattr(context, "session_id", None) or "local-dev-session-000000000000000000"
    if isinstance(payload, dict) and payload.get("action") == "warm":
        # The website wakes this session while the phone rings (and EventBridge keeps it warm by day):
        # no model call, no call state.
        return {"ok": True}
    if isinstance(payload, dict) and payload.get("action") == "live_turn":
        if payload.get("stream"):
            return live_turn_stream(payload)  # the website's /call page: sentences are spoken as they come
        return await asyncio.to_thread(live_turn, payload)  # the LarnTorHa website's /demo live call
    if isinstance(payload, dict) and payload.get("stream"):
        return handle_stream(payload, session_id)  # the runtime streams an async generator as server-sent events
    return await asyncio.to_thread(handle, payload, session_id)


if __name__ == "__main__":
    app.run()
