# Copyright 2024 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Verification prober for the Discovery Engine streamAssist API with A2UI v1.0."""

from __future__ import annotations

import argparse
import base64
import json
import sys
import urllib.error
import urllib.request

import google.auth
import google.auth.transport.requests


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify Discovery Engine streamAssist endpoint."
    )
    parser.add_argument(
        "--project", required=True, help="Google Cloud Project ID or Project Number"
    )
    parser.add_argument(
        "--app_id", required=True, help="Discovery Engine App/Engine ID"
    )
    parser.add_argument(
        "--agent_id", required=True, help="Discovery Engine Remote Agent ID"
    )
    parser.add_argument(
        "--query",
        default="Analyze the LEGO Icons Dragon Ball Shenron Set trend",
        help="Query to send to the remote agent",
    )
    parser.add_argument(
        "--timeout", type=float, default=60.0, help="HTTP request timeout in seconds"
    )
    args = parser.parse_args()

    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    credentials.refresh(google.auth.transport.requests.Request())

    headers = {
        "Authorization": f"Bearer {credentials.token}",
        "Content-Type": "application/json",
        "X-Goog-User-Project": args.project,
    }
    url = (
        "https://discoveryengine.googleapis.com/v1alpha/"
        f"projects/{args.project}/locations/global/collections/default_collection/"
        f"engines/{args.app_id}/assistants/default_assistant:streamAssist"
    )
    body = {
        "query": {"text": args.query},
        "answerGenerationMode": "AGENT",
        "agentsConfig": {
            "agent": (
                f"projects/{args.project}/locations/global/collections/"
                f"default_collection/engines/{args.app_id}/assistants/"
                f"default_assistant/agents/{args.agent_id}"
            ),
        },
    }

    print(f"Calling streamAssist at {url} with query: '{args.query}'...")
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=args.timeout) as resp:
            print(f"Response status: {resp.status}")
            raw = resp.read().decode("utf-8")
            data = json.loads(raw)
    except urllib.error.HTTPError as err:
        print(
            f"HTTP Error {err.code}: {err.read().decode('utf-8', errors='replace')}",
            file=sys.stderr,
        )
        sys.exit(1)
    except (urllib.error.URLError, OSError, ValueError) as err:
        print(f"Error calling streamAssist: {err}", file=sys.stderr)
        sys.exit(1)

    chunks = data if isinstance(data, list) else [data]
    print(f"\nReceived {len(chunks)} stream chunks from Discovery Engine:\n")
    for i, chunk in enumerate(chunks):
        ans = chunk.get("answer", {})
        replies = ans.get("replies", [])
        print(f"=== Chunk {i + 1} [Author: {ans.get('adkAuthor')}] ===")
        for reply in replies:
            content = reply.get("groundedContent", {}).get("content", {})
            if "text" in content:
                print(f"  [Text]: {content['text']}")
            if "inlineData" in content:
                mime = content["inlineData"].get("mimeType")
                b64_val = content["inlineData"].get("data", "")
                try:
                    decoded = base64.b64decode(b64_val).decode("utf-8")
                    parsed = json.loads(decoded)
                    messages = parsed if isinstance(parsed, list) else [parsed]
                    for msg in messages:
                        print(
                            f"  [A2UI InlineData ({mime})]:"
                            f" version={msg.get('version')}"
                        )
                        if "createSurface" in msg:
                            print(f"    createSurface: {msg['createSurface']}")
                        if "updateComponents" in msg:
                            comps = msg["updateComponents"].get("components", [])
                            print(f"    updateComponents: {len(comps)} components")
                        if "updateDataModel" in msg:
                            val = msg["updateDataModel"].get("value")
                            keys = list(val.keys()) if isinstance(val, dict) else []
                            print(f"    updateDataModel value keys: {keys}")
                except (ValueError, KeyError) as err:
                    print(f"  [Decode Error]: {err}", file=sys.stderr)


if __name__ == "__main__":
    main()
