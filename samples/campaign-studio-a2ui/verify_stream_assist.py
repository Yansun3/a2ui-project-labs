"""Verification prober for Discovery Engine StreamAssist API with A2UI v1.0."""

import argparse
import base64
import json
import urllib.error
import urllib.request
import google.auth
import google.auth.transport.requests


def main():
  parser = argparse.ArgumentParser(
      description="Verify Discovery Engine StreamAssist endpoint."
  )
  parser.add_argument(
      "--project",
      required=True,
      help="Google Cloud Project ID or Project Number",
  )
  parser.add_argument(
      "--app_id", required=True, help="Discovery Engine App/Engine ID"
  )
  parser.add_argument(
      "--agent_id", required=True, help="Discovery Engine Remote Agent ID"
  )
  parser.add_argument(
      "--query",
      default="Show latest labubu trend",
      help="Query to test with the agent",
  )
  args = parser.parse_args()

  credentials, _ = google.auth.default(
      scopes=["https://www.googleapis.com/auth/cloud-platform"]
  )
  auth_req = google.auth.transport.requests.Request()
  credentials.refresh(auth_req)
  token = credentials.token

  headers = {
      "Authorization": f"Bearer {token}",
      "Content-Type": "application/json",
      "X-Goog-User-Project": args.project,
  }

  url = (
      f"https://discoveryengine.googleapis.com/v1alpha/projects/{args.project}/locations/global/collections/default_collection/engines/{args.app_id}/assistants/default_assistant:streamAssist"
  )

  body = {
      "query": {"text": args.query},
      "answerGenerationMode": "AGENT",
      "agentsConfig": {
          "agent": (
              f"projects/{args.project}/locations/global/collections/default_collection/engines/{args.app_id}/assistants/default_assistant/agents/{args.agent_id}"
          ),
      },
  }

  print(f"Calling streamAssist at {url} with query: '{args.query}'...")
  req = urllib.request.Request(
      url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST"
  )

  try:
    with urllib.request.urlopen(req) as resp:
      print(f"Response status: {resp.status}")
      raw = resp.read().decode("utf-8")
      data = json.loads(raw)

      print(f"\nReceived {len(data)} stream chunks from Discovery Engine:\n")
      for i, chunk in enumerate(data):
        ans = chunk.get("answer", {})
        replies = ans.get("replies", [])
        print(f"=== Chunk {i+1} [Author: {ans.get('adkAuthor')}] ===")
        for j, r in enumerate(replies):
          gc = r.get("groundedContent", {})
          c = gc.get("content", {})
          if "text" in c:
            print(f"  [Text]: {c['text']}")
          if "inlineData" in c:
            mime = c["inlineData"].get("mimeType")
            b64_val = c["inlineData"].get("data")
            try:
              decoded = base64.b64decode(b64_val).decode("utf-8")
              parsed = json.loads(decoded)
              a2ui_messages = parsed if isinstance(parsed, list) else [parsed]
              for msg in a2ui_messages:
                print(
                    f"  [A2UI InlineData ({mime})]: Version="
                    f" {msg.get('version')}"
                )
                if "createSurface" in msg:
                  cs = msg["createSurface"]
                  print(f"    createSurface: {cs}")
                  if isinstance(cs.get("components"), list):
                    print(
                        "    createSurface inline components:"
                        f" {len(cs['components'])} components rendered"
                    )
                if "updateComponents" in msg:
                  comps = msg["updateComponents"].get("components", [])
                  print(
                      f"    updateComponents: {len(comps)} components rendered"
                  )
                if "updateDataModel" in msg:
                  udm = msg["updateDataModel"]
                  val = udm.get("value")
                  if val is None:
                    val = udm.get("data")
                  keys = list(val.keys()) if isinstance(val, dict) else []
                  print(f"    updateDataModel value keys: {keys}")
            except Exception as e:
              print(f"  [Decode Error]: {e}")
  except urllib.error.HTTPError as e:
    print(f"HTTP Error {e.code}: {e.read().decode('utf-8')}")
  except Exception as e:
    print(f"Error: {e}")


if __name__ == "__main__":
  main()
