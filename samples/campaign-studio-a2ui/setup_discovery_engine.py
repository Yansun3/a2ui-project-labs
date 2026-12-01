"""Setup script to create OAuth 2.0 Authorization and link Discovery Engine Remote Agent."""

import argparse
import json
import urllib.error
import urllib.request
import google.auth
import google.auth.transport.requests


def main():
  parser = argparse.ArgumentParser(
      description="Setup OAuth 2.0 Authorization and Discovery Engine Remote Agent."
  )
  parser.add_argument(
      "--project",
      required=True,
      help="Google Cloud Project ID (e.g. your-project-id)",
  )
  parser.add_argument(
      "--project_number",
      required=True,
      help="Google Cloud Project Number (e.g. 123456789012)",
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
  parser.add_argument(
      "--client_id", required=True, help="OAuth 2.0 Web Client ID"
  )
  parser.add_argument(
      "--client_secret", required=True, help="OAuth 2.0 Client Secret"
  )
  parser.add_argument(
      "--auth_id",
      default="marketing-assistant-oauth",
      help="Authorization resource ID",
  )
  parser.add_argument(
      "--location", default="us-central1", help="Vertex AI location"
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
      "X-Goog-User-Project": args.project_number,
  }

  redirect_uri = (
      "https://vertexaisearch.cloud.google.com/static/oauth/oauth.html"
  )
  auth_uri = (
      f"https://accounts.google.com/o/oauth2/v2/auth?"
      f"client_id={args.client_id}&"
      f"scope=openid%20email%20https://www.googleapis.com/auth/cloud-platform&"
      f"response_type=code&"
      f"access_type=offline&"
      f"prompt=consent&"
      f"redirect_uri={redirect_uri}"
  )

  # Step 1: Create Authorization Resource
  create_url = (
      f"https://discoveryengine.googleapis.com/v1alpha/projects/{args.project_number}/locations/global/authorizations?authorizationId={args.auth_id}"
  )
  body = {
      "displayName": "Marketing Assistant OAuth",
      "serverSideOauth2": {
          "clientId": args.client_id,
          "clientSecret": args.client_secret,
          "tokenUri": "https://oauth2.googleapis.com/token",
          "authorizationUri": auth_uri,
          "scopes": [
              "openid",
              "email",
              "https://www.googleapis.com/auth/cloud-platform",
          ],
      },
  }

  print(f"Step 1: Creating Authorization '{args.auth_id}'...")
  create_req = urllib.request.Request(
      create_url, data=json.dumps(body).encode(), headers=headers, method="POST"
  )
  try:
    with urllib.request.urlopen(create_req) as resp:
      print("✓ Successfully created Authorization!")
      print(json.dumps(json.loads(resp.read().decode()), indent=2))
  except urllib.error.HTTPError as e:
    if e.code == 409:
      print(f"Authorization '{args.auth_id}' already exists, continuing...")
    else:
      print(f"HTTP Error {e.code}: {e.read().decode()}")
      return
  except Exception as e:
    print(f"Error creating authorization: {e}")
    return

  # Step 2: Link Remote Agent to Vertex AI Reasoning Engine & Authorization
  print(f"\nStep 2: Updating Remote Agent '{args.agent_id}'...")
  patch_url = (
      f"https://global-discoveryengine.googleapis.com/v1alpha/projects/{args.project}/locations/global/collections/default_collection/engines/{args.app_id}/assistants/default_assistant/agents/{args.agent_id}?updateMask=a2a_agent,authorization_config.agent_authorization"
  )
  auth_resource_name = f"projects/{args.project_number}/locations/global/authorizations/{args.auth_id}"
  a2a_url = f"https://{args.location}-aiplatform.googleapis.com/v1beta1/projects/{args.project_number}/locations/{args.location}/reasoningEngines/{args.reasoning_engine_id}:query"

  patch_body = {
      "name": (
          f"projects/{args.project}/locations/global/collections/default_collection/engines/{args.app_id}/assistants/default_assistant/agents/{args.agent_id}"
      ),
      "authorizationConfig": {"agentAuthorization": auth_resource_name},
      "a2aAgent": {
          "endpoint": a2a_url,
          "protocol": "A2A_PROTOCOL_REST_HTTP",
          "capabilities": {
              "extensions": [{
                  "uri": "https://a2ui.org/a2a-extension/a2ui/v0.9",
                  "params": {
                      "catalog_url": (
                          "https://www.gstatic.com/vertexaisearch/a2ui/v0_9/gemini_enterprise_composite_catalog.json"
                      )
                  },
              }]
          },
      },
  }

  patch_req = urllib.request.Request(
      patch_url,
      data=json.dumps(patch_body).encode(),
      headers=headers,
      method="PATCH",
  )
  try:
    with urllib.request.urlopen(patch_req) as resp:
      print("✓ Successfully updated Discovery Engine Remote Agent!")
      print(json.dumps(json.loads(resp.read().decode()), indent=2))
  except Exception as e:
    print(f"Error updating agent: {e}")


if __name__ == "__main__":
  main()
