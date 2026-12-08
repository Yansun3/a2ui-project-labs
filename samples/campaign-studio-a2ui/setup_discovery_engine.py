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

"""Setup script to create OAuth 2.0 Authorization and link a Discovery Engine Remote Agent."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

import google.auth
import google.auth.transport.requests

A2UI_V1_EXTENSION_URI = "https://a2ui.org/a2a-extension/a2ui/v1.0"
DEFAULT_CATALOG_ID = (
    "https://www.gstatic.com/vertexaisearch/a2ui/v1_0/"
    "gemini_enterprise_composite_catalog.json"
)
OAUTH_REDIRECT_URI = "https://vertexaisearch.cloud.google.com/static/oauth/oauth.html"
OAUTH_SCOPES = (
    "openid",
    "email",
    "https://www.googleapis.com/auth/cloud-platform",
)


def build_oauth_authorization_uri(
    client_id: str,
    redirect_uri: str = OAUTH_REDIRECT_URI,
) -> str:
    """Builds a properly URL-encoded Google OAuth 2.0 authorization URI."""
    query = urllib.parse.urlencode({
        "client_id": client_id,
        "scope": " ".join(OAUTH_SCOPES),
        "response_type": "code",
        "access_type": "offline",
        "prompt": "consent",
        "redirect_uri": redirect_uri,
    })
    return f"https://accounts.google.com/o/oauth2/v2/auth?{query}"


def build_agent_patch_body(
    *,
    project: str,
    project_number: str,
    app_id: str,
    agent_id: str,
    auth_id: str,
    location: str,
    reasoning_engine_id: str,
    catalog_id: str = DEFAULT_CATALOG_ID,
) -> dict[str, object]:
    """Builds the Discovery Engine remote agent PATCH payload with A2UI v1.0 metadata."""
    auth_resource_name = (
        f"projects/{project_number}/locations/global/authorizations/{auth_id}"
    )
    a2a_url = (
        f"https://{location}-aiplatform.googleapis.com/v1beta1/"
        f"projects/{project_number}/locations/{location}/"
        f"reasoningEngines/{reasoning_engine_id}:query"
    )
    return {
        "name": (
            f"projects/{project}/locations/global/collections/default_collection/"
            f"engines/{app_id}/assistants/default_assistant/agents/{agent_id}"
        ),
        "authorizationConfig": {"agentAuthorization": auth_resource_name},
        "a2aAgent": {
            "endpoint": a2a_url,
            "protocol": "A2A_PROTOCOL_REST_HTTP",
            "capabilities": {
                "extensions": [{
                    "uri": A2UI_V1_EXTENSION_URI,
                    "params": {
                        "supportedCatalogIds": [catalog_id],
                        "acceptsInlineCatalogs": False,
                    },
                }]
            },
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Create OAuth 2.0 authorization and link a Discovery Engine remote agent."
            " Set the OAUTH_CLIENT_SECRET environment variable (or enter it"
            " interactively) instead of passing secrets on the command line."
        )
    )
    parser.add_argument("--project", required=True, help="Google Cloud Project ID")
    parser.add_argument(
        "--project_number", required=True, help="Google Cloud Project Number"
    )
    parser.add_argument(
        "--app_id", required=True, help="Discovery Engine App/Engine ID"
    )
    parser.add_argument(
        "--agent_id", required=True, help="Discovery Engine Remote Agent ID"
    )
    parser.add_argument(
        "--reasoning_engine_id",
        required=True,
        help="Deployed Vertex AI Reasoning Engine Resource ID",
    )
    parser.add_argument("--client_id", required=True, help="OAuth 2.0 Web Client ID")
    parser.add_argument(
        "--auth_id",
        default="marketing-assistant-oauth",
        help="Authorization resource ID",
    )
    parser.add_argument("--location", default="us-central1", help="Vertex AI region")
    parser.add_argument(
        "--catalog_id",
        default=DEFAULT_CATALOG_ID,
        help="A2UI v1.0 catalog identifier advertised via supportedCatalogIds",
    )
    parser.add_argument(
        "--timeout", type=float, default=30.0, help="HTTP request timeout in seconds"
    )
    args = parser.parse_args()

    client_secret = os.environ.get("OAUTH_CLIENT_SECRET", "").strip()
    if not client_secret:
        if sys.stdin.isatty():
            client_secret = getpass.getpass("OAuth 2.0 Client Secret: ").strip()
        if not client_secret:
            print(
                "Error: OAUTH_CLIENT_SECRET environment variable is required.",
                file=sys.stderr,
            )
            sys.exit(1)

    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    credentials.refresh(google.auth.transport.requests.Request())

    headers = {
        "Authorization": f"Bearer {credentials.token}",
        "Content-Type": "application/json",
        "X-Goog-User-Project": args.project_number,
    }

    auth_uri = build_oauth_authorization_uri(args.client_id)
    create_query = urllib.parse.urlencode({"authorizationId": args.auth_id})
    create_url = (
        "https://discoveryengine.googleapis.com/v1alpha/"
        f"projects/{args.project_number}/locations/global/authorizations?{create_query}"
    )
    body = {
        "displayName": "Marketing Assistant OAuth",
        "serverSideOauth2": {
            "clientId": args.client_id,
            "clientSecret": client_secret,
            "tokenUri": "https://oauth2.googleapis.com/token",
            "authorizationUri": auth_uri,
            "scopes": list(OAUTH_SCOPES),
        },
    }

    print(f"Step 1: Creating Authorization '{args.auth_id}'...")
    create_req = urllib.request.Request(
        create_url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(create_req, timeout=args.timeout) as resp:
            print("Successfully created Authorization:")
            print(json.dumps(json.loads(resp.read().decode("utf-8")), indent=2))
    except urllib.error.HTTPError as err:
        if err.code == 409:
            print(f"Authorization '{args.auth_id}' already exists, continuing...")
        else:
            print(
                f"HTTP Error {err.code}:"
                f" {err.read().decode('utf-8', errors='replace')}",
                file=sys.stderr,
            )
            sys.exit(1)
    except (urllib.error.URLError, OSError) as err:
        print(f"Error creating authorization: {err}", file=sys.stderr)
        sys.exit(1)

    print(f"\nStep 2: Updating Remote Agent '{args.agent_id}'...")
    patch_query = urllib.parse.urlencode(
        {"updateMask": "a2a_agent,authorization_config.agent_authorization"}
    )
    patch_url = (
        "https://global-discoveryengine.googleapis.com/v1alpha/"
        f"projects/{args.project}/locations/global/collections/default_collection/"
        f"engines/{args.app_id}/assistants/default_assistant/agents/{args.agent_id}"
        f"?{patch_query}"
    )
    patch_body = build_agent_patch_body(
        project=args.project,
        project_number=args.project_number,
        app_id=args.app_id,
        agent_id=args.agent_id,
        auth_id=args.auth_id,
        location=args.location,
        reasoning_engine_id=args.reasoning_engine_id,
        catalog_id=args.catalog_id,
    )
    patch_req = urllib.request.Request(
        patch_url,
        data=json.dumps(patch_body).encode("utf-8"),
        headers=headers,
        method="PATCH",
    )
    try:
        with urllib.request.urlopen(patch_req, timeout=args.timeout) as resp:
            print("Successfully updated Discovery Engine Remote Agent:")
            print(json.dumps(json.loads(resp.read().decode("utf-8")), indent=2))
    except urllib.error.HTTPError as err:
        print(
            f"HTTP Error {err.code}: {err.read().decode('utf-8', errors='replace')}",
            file=sys.stderr,
        )
        sys.exit(1)
    except (urllib.error.URLError, OSError) as err:
        print(f"Error updating agent: {err}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
