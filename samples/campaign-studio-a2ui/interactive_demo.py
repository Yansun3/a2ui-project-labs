"""Interactive Campaign Studio & Creative Asset Studio Demo (A2UI v1.0).

Implements:
- Demo Scenario 1 ("Lego Dragon Ball Shenron Set" Trend Discovery & Deep-Dive
  Analysis) via `TrendExplanationCanvas` and `CampaignStudioShell`.
- Demo Scenario 2 (Creative Asset Studio & 12-Point Brand/Legal Compliance
  Review) via `AssetStudioCanvas` across 15 ad formats, 20 brand guidelines,
  and 82 supported languages.
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Mapping, Sequence
import copy
import http.server
import json
import os
import re
import socket
import socketserver
import subprocess
import sys
import threading
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

_PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
if _PACKAGE_DIR not in sys.path:
  sys.path.insert(0, _PACKAGE_DIR)

import a2ui_macros  # pyrefly: ignore[missing-import]  # pylint: disable=g-import-not-at-top,wrong-import-position
import deploy_agent  # pyrefly: ignore[missing-import]  # pylint: disable=g-import-not-at-top,wrong-import-position
from google.adk.models import llm_response as adk_llm_response  # pylint: disable=g-import-not-at-top,wrong-import-position
from google.genai import types  # pylint: disable=g-import-not-at-top,wrong-import-position

A2UI_METADATA_PATH = deploy_agent.A2UI_METADATA_PATH
A2UI_PROTOCOL_VERSION = a2ui_macros.A2UI_PROTOCOL_VERSION
A2UI_STREAM_MIME_TYPE = deploy_agent.A2UI_STREAM_MIME_TYPE
ADK_A2UI_MIME_TYPE = deploy_agent.ADK_A2UI_MIME_TYPE
A2aTaskBridge = deploy_agent.A2aTaskBridge
AD_FORMAT_SCHEMAS = deploy_agent.AD_FORMAT_SCHEMAS
AVAILABLE_MODEL_CATALOG = deploy_agent.AVAILABLE_MODEL_CATALOG
CAMPAIGN_STUDIO_MACROS = a2ui_macros.CAMPAIGN_STUDIO_MACROS
COMPOSITE_CATALOG_URL = a2ui_macros.COMPOSITE_CATALOG_URL
DEFAULT_GEMINI_FLASH_MODEL = deploy_agent.DEFAULT_GEMINI_FLASH_MODEL
DEFAULT_IMAGEN_MODEL = deploy_agent.DEFAULT_IMAGEN_MODEL
DEFAULT_VEO_VIDEO_MODEL = deploy_agent.DEFAULT_VEO_VIDEO_MODEL
EMIT_A2UI_SUCCESS = deploy_agent.EMIT_A2UI_SUCCESS
GEMINI_MODEL_CASCADE = deploy_agent.GEMINI_MODEL_CASCADE
GROUNDED_BRAND_GUIDELINES = deploy_agent.GROUNDED_BRAND_GUIDELINES
PUBLIC_IMAGE_MODELS = deploy_agent.PUBLIC_IMAGE_MODELS
PUBLIC_VIDEO_MODELS = deploy_agent.PUBLIC_VIDEO_MODELS
REFERENCE_DEPLOYMENTS = deploy_agent.REFERENCE_DEPLOYMENTS
SUPPORTED_82_LANGUAGES = deploy_agent.SUPPORTED_82_LANGUAGES
apply_grounded_resources_to_profile = (
    deploy_agent.apply_grounded_resources_to_profile
)
build_a2ui_action_step = deploy_agent.build_a2ui_action_step
convert_a2ui_document_to_text = deploy_agent.convert_a2ui_document_to_text
create_marketing_orchestrator = deploy_agent.create_marketing_orchestrator
emit_a2ui = deploy_agent.emit_a2ui
fetch_real_grounded_trend_resources = (
    deploy_agent.fetch_real_grounded_trend_resources
)
generate_asset_studio_with_gemini = (
    deploy_agent.generate_asset_studio_with_gemini
)
generate_creative_with_gemini = deploy_agent.generate_creative_with_gemini
generate_live_video_with_veo = deploy_agent.generate_live_video_with_veo
get_available_model_catalog = deploy_agent.get_available_model_catalog
get_genai_backend_status = deploy_agent.get_genai_backend_status
is_exact_video_url = deploy_agent.is_exact_video_url
is_grounded_deep_url = deploy_agent.is_grounded_deep_url
separate_a2ui_data_from_text = deploy_agent.separate_a2ui_data_from_text
sync_a2ui_metadata_file = deploy_agent.sync_a2ui_metadata_file

_GROUNDED_TREND_CACHE: dict[str, dict[str, list[dict[str, Any]]]] = {}
_CACHED_ORCHESTRATOR_SUBAGENTS: list[str] | None = None

DEFAULT_PORT = 8895
DEFAULT_PROJECT_NUMBER = os.environ.get("GCP_PROJECT_NUMBER", "")
DEFAULT_APP_ID = os.environ.get("DISCOVERY_ENGINE_APP_ID", "")
DEFAULT_AGENT_ID = os.environ.get("DISCOVERY_ENGINE_AGENT_ID", "")

# ---------------------------------------------------------------------------
# Demo Scenario 1 Data: 10 Explore Trends Cards + 40 Ranked Social Media Posts
# ---------------------------------------------------------------------------
EXPLORE_TRENDS_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "id": "faa_ground_stop",
        "name": "FAA Nationwide Ground Stop",
        "description": (
            "A sudden nationwide flight grounding issued by the FAA due to a"
            " telecommunication outage caused widespread travel disruption."
        ),
        "categories": ["News-based"],
        "region": "United States",
        "audience": "All Audiences",
        "product": "Google Search",
        "thumbnail": (
            "https://images.unsplash.com/photo-1436491865332-7a61a109cc05?w=300"
        ),
        "sparkline": [8, 8, 8, 9, 8, 12, 8, 8, 92, 18],
    },
    {
        "id": "sam_hartman_bachelor",
        "name": "Sam Hartman The Bachelor Announcement",
        "description": (
            "ABC revealed NFL quarterback Sam Hartman as the lead for Season 30"
            " of The Bachelor, sparking immediate crossover sports-reality"
            " buzz."
        ),
        "categories": ["News-based"],
        "region": "United States",
        "audience": "Millennials",
        "product": "YouTube TV",
        "thumbnail": (
            "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=300"
        ),
        "sparkline": [10, 10, 14, 10, 12, 10, 10, 10, 88, 35],
    },
    {
        "id": "bose_ultra_open_gen2",
        "name": "Bose Ultra Open Earbuds 2nd Gen",
        "description": (
            "Bose debuted the second generation of its Ultra Open Earbuds"
            " featuring updated open-ear clip architecture and spatial audio."
        ),
        "categories": ["Launch"],
        "region": "Global",
        "audience": "Creators",
        "product": "YouTube Shorts",
        "thumbnail": (
            "https://images.unsplash.com/photo-1590658268037-6bf12165a8df?w=300"
        ),
        "sparkline": [22, 68, 54, 72, 60, 75, 48, 69, 64, 74],
    },
    {
        "id": "coachella_lineup_reveal",
        "name": "Coachella Lineup Reveal",
        "description": (
            "The official announcement of the upcoming Coachella lineup"
            " triggered a rapid wave of music discovery and festival outfit"
            " planning."
        ),
        "categories": ["News-based"],
        "region": "North America",
        "audience": "GenZ",
        "product": "YouTube Shorts",
        "thumbnail": (
            "https://images.unsplash.com/photo-1514525253161-7a46d19cd819?w=300"
        ),
        "sparkline": [9, 9, 9, 10, 9, 11, 9, 90, 28, 19],
    },
    {
        "id": "lego_dragon_ball_shenron",
        "name": "Lego Dragon Ball Shenron Set",
        "description": (
            "Lego released its first-ever official Dragon Ball kit featuring a"
            " 1,764-piece detailed model of the mythical Eternal Dragon"
            " Shenron."
        ),
        "categories": ["Launch"],
        "region": "Global",
        "audience": "AFOLs & Anime Collectors (18+)",
        "product": "LEGO Icons",
        "thumbnail": (
            "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=300"
        ),
        "sparkline": [30, 25, 37, 46, 65, 58, 72, 47, 54, 62],
    },
    {
        "id": "manuel_turizo_apambichao",
        "name": "Manuel Turizo Apambichao Vol 2",
        "description": (
            "Latin urban star Manuel Turizo released 'Apambichao, Vol. 2', a"
            " 10-track follow-up album headlined by viral tropical-pop hooks."
        ),
        "categories": ["Launch", "Sound"],
        "region": "LATAM",
        "audience": "GenZ",
        "product": "YouTube Shorts",
        "thumbnail": (
            "https://images.unsplash.com/photo-1511671782779-c97d3d27a1d4?w=300"
        ),
        "sparkline": [12, 12, 12, 12, 48, 39, 64, 58, 14, 14],
    },
    {
        "id": "microsoft_364",
        "name": "Microsoft 364",
        "description": (
            "A viral joke and nickname mocking Microsoft 365 following a"
            " widespread global service outage in productivity apps."
        ),
        "categories": ["Meme / slang", "News-based"],
        "region": "Global",
        "audience": "Developers",
        "product": "Google Cloud",
        "thumbnail": (
            "https://images.unsplash.com/photo-1526374965328-7f61d4dc18c5?w=300"
        ),
        "sparkline": [8, 8, 8, 8, 8, 8, 8, 92, 12, 10],
    },
    {
        "id": "mogging",
        "name": "Mogging",
        "description": (
            "Widely highlighted after being named Collins Dictionary Word of"
            " the Year for 2026, 'mogging' describes outshining others in"
            " comedic comparisons."
        ),
        "categories": ["Meme / slang", "News-based"],
        "region": "Global",
        "audience": "GenZ",
        "product": "YouTube Shorts",
        "thumbnail": (
            "https://images.unsplash.com/photo-1534447677768-be436bb09401?w=300"
        ),
        "sparkline": [68, 42, 45, 36, 38, 82, 34, 41, 24, 22],
    },
    {
        "id": "nct_dream_boogie_woogie",
        "name": "NCT DREAM Boogie Woogie Drop",
        "description": (
            "K-pop group NCT DREAM launched their 6th studio album 'DREAM AFTER"
            " DREAM' alongside the official choreography challenge."
        ),
        "categories": ["Launch", "Sound"],
        "region": "APAC",
        "audience": "GenZ",
        "product": "YouTube Shorts",
        "thumbnail": (
            "https://images.unsplash.com/photo-1470225620780-dba8ba36b745?w=300"
        ),
        "sparkline": [14, 12, 14, 15, 14, 24, 86, 48, 76, 38],
    },
    {
        "id": "two_types_of_texters",
        "name": "Two Types of Texters Hook",
        "description": (
            "A short-form text commentary format displaying two side-by-side or"
            " stacked lock-screen text notification personas."
        ),
        "categories": ["Text hook"],
        "region": "United States",
        "audience": "Creators",
        "product": "YouTube Shorts",
        "thumbnail": (
            "https://images.unsplash.com/photo-1512941937669-90a1b58e7e9c?w=300"
        ),
        "sparkline": [10, 10, 10, 10, 10, 10, 10, 12, 90, 16],
    },
)


def _build_40_ranked_social_posts() -> list[dict[str, Any]]:
  """Builds the 40 relevancy-ranked YouTube and TikTok social media posts."""
  lead_posts: list[dict[str, Any]] = [
      {
          "rank": 1,
          "platform": "youtube",
          "creator": "Saiyan Boots",
          "age": "3 weeks ago",
          "caption": (
              'Comment "DBZ" if you want one! 👀🐉 #dbz #dragonballz #shenron'
              " #lego11390 #goku"
          ),
          "views": "1.08M views",
          "thumbnail_url": "https://i.ytimg.com/vi/YeB1z8nLVU0/hqdefault.jpg",
          "url": "https://www.youtube.com/watch?v=YeB1z8nLVU0",
          "sentiment": "96% Positive · High Purchase Intent",
          "comment_summary": (
              "Top comments praise the coiled Eternal Dragon posture above the"
              " 7 Dragon Balls and ask for a follow-up Capsule Corp & Vegeta"
              " wave in 2027."
          ),
      },
      {
          "rank": 2,
          "platform": "youtube",
          "creator": "De toys",
          "age": "3 months ago",
          "caption": "merakit LEGO SON GOKU OR KRILIN #lego #dragonball",
          "views": "850K views",
          "thumbnail_url": "https://i.ytimg.com/vi/Mg_QNyW-wCk/hqdefault.jpg",
          "url": "https://www.youtube.com/watch?v=Mg_QNyW-wCk",
          "sentiment": "93% Positive · Nostalgia & Minifigure Focus",
          "comment_summary": (
              "Viewers love the detachable Kid Goku on Flying Nimbus and debate"
              " custom minifigure display stands."
          ),
      },
      {
          "rank": 3,
          "platform": "youtube",
          "creator": "ZORK",
          "age": "1 month ago",
          "caption": (
              "LEGO Deleted Mega Bloks In 1 Second 💀 #lego #megabloks #fbi"
              " #dragonball #shenron"
          ),
          "views": "443K views",
          "thumbnail_url": "https://i.ytimg.com/vi/1sYz-yfeuDM/hqdefault.jpg",
          "url": "https://www.youtube.com/watch?v=1sYz-yfeuDM",
          "sentiment": "91% Positive · Brand Comparison Humor",
          "comment_summary": (
              "AFOLs compare the 1,764-piece LEGO Icons engineering and clutch"
              " power against legacy third-party anime brick kits."
          ),
      },
      {
          "rank": 4,
          "platform": "youtube",
          "creator": "Firan Bricks",
          "age": "1 month ago",
          "caption": (
              "First Dragon Ball set is here in the early review #lego #11390"
              " #rlfm #dragonball #shenron #goku"
          ),
          "views": "326K views",
          "thumbnail_url": "https://i.ytimg.com/vi/kqBpVE5Py-Y/hqdefault.jpg",
          "url": "https://www.youtube.com/shorts/kqBpVE5Py-Y",
          "sentiment": "98% Positive · Detailed AFOL Review",
          "comment_summary": (
              "Builders highlight the printed 2x8 Dragon Ball logo plaque, zero"
              " sticker sheet complaints, and sturdy internal Technic spine."
          ),
      },
      {
          "rank": 5,
          "platform": "youtube",
          "creator": "Marvin7",
          "age": "1 month ago",
          "caption": (
              "EL NUEVO LEGO DE DRAGON BALL!!! #dragonball #dragonballz"
              " #lego11390 #shenron"
          ),
          "views": "217K views",
          "thumbnail_url": "https://i.ytimg.com/vi/CiO-ngTX5Q4/hqdefault.jpg",
          "url": "https://www.youtube.com/watch?v=CiO-ngTX5Q4",
          "sentiment": "95% Positive · LATAM & Spanish Fandom Surge",
          "comment_summary": (
              "Massive excitement from LATAM Dragon Ball Z fans celebrating"
              " Akira Toriyama's legacy in official LEGO form."
          ),
      },
      {
          "rank": 6,
          "platform": "youtube",
          "creator": "Juanjo Bricks",
          "age": "1 month ago",
          "caption": (
              "¡Primera colaboración de LEGO y Dragon Ball! #lego #11390"
          ),
          "views": "128K views",
          "thumbnail_url": "https://i.ytimg.com/vi/CO17FWzccbo/hqdefault.jpg",
          "url": "https://www.youtube.com/shorts/CO17FWzccbo",
          "sentiment": "97% Positive · Collector Unboxing",
          "comment_summary": (
              "Spanish-speaking AFOL community praises the scale next to LEGO"
              " Ninjago and Pokémon Rayquaza display sets."
          ),
      },
  ]

  additional_templates = [
      (
          "tiktok",
          "BrickTokBuilds",
          "2 weeks ago",
          (
              "Building all 1,764 pieces of LEGO Shenron #11390 in 60 seconds!"
              " 🐉✨ #LEGODragonBall #Shenron #AFOL"
          ),
          "198K views",
      ),
      (
          "tiktok",
          "AnimeShelfClub",
          "2 weeks ago",
          (
              "LEGO Shenron vs LEGO Pokémon Rayquaza side-by-side dragon scale"
              " check 👀 #LEGO11390 #DragonBallZ"
          ),
          "184K views",
      ),
      (
          "youtube",
          "Beyond the Brick",
          "3 weeks ago",
          (
              "LEGO Icons Dragon Ball: Shenron & Goku (11390) Full Designer"
              " Breakdown & Easter Eggs"
          ),
          "172K views",
      ),
      (
          "tiktok",
          "KameHouseClips",
          "1 month ago",
          (
              "That printed 2x8 Dragon Ball plaque + Kid Goku on Flying Nimbus"
              " is perfection ☁️🟠 #Goku #LEGO"
          ),
          "165K views",
      ),
      (
          "youtube",
          "JANGBRiCKS",
          "2 weeks ago",
          "LEGO Icons 11390 Dragon Ball Shenron & Goku Honest Review!",
          "159K views",
      ),
      (
          "tiktok",
          "DeskSetupDaily",
          "1 week ago",
          (
              "Adding the 1,764-piece LEGO Shenron to my anime studio desk"
              " setup 🔥 #DeskSetup #LEGODragonBall"
          ),
          "148K views",
      ),
      (
          "youtube",
          "Tiago Catarino",
          "3 weeks ago",
          "LEGO Finally Made Dragon Ball! Set 11390 Shenron Early Review",
          "142K views",
      ),
      (
          "tiktok",
          "TokyoToyHunter",
          "2 weeks ago",
          (
              "LEGO Insiders Early Access line for Dragon Ball Shenron #11390!"
              " #AnimeCollector #ToeiAnimation"
          ),
          "136K views",
      ),
      (
          "youtube",
          "MandRproductions",
          "3 weeks ago",
          "LEGO Dragon Ball Shenron 11390 Unboxing & First Impressions!",
          "124K views",
      ),
      (
          "tiktok",
          "CapsuleCorpBuilds",
          "10 days ago",
          (
              "Wait until you see how the 7 translucent Dragon Balls lock into"
              " the base 🤩 #Shenron #LEGO11390"
          ),
          "119K views",
      ),
      (
          "youtube",
          "Solid Brix Studios",
          "2 weeks ago",
          "Is LEGO Dragon Ball 11390 Worth It? Complete Display Review",
          "112K views",
      ),
      (
          "tiktok",
          "RetroAnimeVault",
          "3 weeks ago",
          (
              "From 1986 Dragon Ball anime to a 1,764-piece LEGO Icons"
              " masterpiece 🐉 #AkiraToriyama #DragonBall"
          ),
          "108K views",
      ),
      (
          "youtube",
          "Brickset Reviews",
          "2 weeks ago",
          "Part-by-Part Analysis: New Green Scales on LEGO 11390 Shenron",
          "101K views",
      ),
      (
          "tiktok",
          "CosplayAndBricks",
          "12 days ago",
          (
              "Summoning Shenron with all 7 LEGO Dragon Balls! What's your"
              " wish? #LEGODragonBall #Goku"
          ),
          "97K views",
      ),
      (
          "youtube",
          "Cheesy Studios",
          "2 weeks ago",
          "Why LEGO Dragon Ball 11390 Is the Best Licensed Display Set of 2026",
          "94K views",
      ),
      (
          "tiktok",
          "AFOL Night Builds",
          "1 week ago",
          (
              "ASMR Midnight Build: Bag 1 to Bag 14 of LEGO Shenron & Kid Goku"
              " 🌙🧱 #LEGOASMR #LEGO11390"
          ),
          "89K views",
      ),
      (
          "youtube",
          "DuckBricks",
          "3 weeks ago",
          "Comparing Every LEGO Dragon Ever Made vs. 11390 Eternal Shenron!",
          "86K views",
      ),
      (
          "tiktok",
          "ShonenShelf",
          "9 days ago",
          (
              "LED light kit test on LEGO Dragon Ball Shenron #11390 ⚡🐉"
              " #AnimeRoom #LEGODragonBall"
          ),
          "82K views",
      ),
      (
          "youtube",
          "RacingBrick",
          "2 weeks ago",
          "Inside the Technic Core That Holds LEGO 11390 Shenron's Coiled Pose",
          "78K views",
      ),
      (
          "tiktok",
          "BrickQueenOfficial",
          "2 weeks ago",
          (
              "Kid Goku's Flying Nimbus cloud build technique is genius! #LEGO"
              " #DragonBall #Goku"
          ),
          "75K views",
      ),
      (
          "youtube",
          "Ashnflash",
          "1 month ago",
          "LEGO Dragon Ball Shenron & Goku (11390) Official Reveal Reaction!",
          "71K views",
      ),
      (
          "tiktok",
          "GokuCollectors",
          "8 days ago",
          (
              "Unboxing LEGO 11390 with the original Japanese Cha-La"
              " Head-Cha-La vinyl 🎶🐉 #DragonBallZ #LEGO"
          ),
          "68K views",
      ),
      (
          "youtube",
          "Brothers Brick",
          "2 weeks ago",
          "Hands-On Photo & Video Tour: LEGO Icons 11390 Shenron & Goku",
          "64K views",
      ),
      (
          "tiktok",
          "MinifigLab",
          "6 days ago",
          (
              "Close-up of the exclusive Kid Goku minifigure & Power Pole in"
              " #11390 #LEGOMinifigures #DragonBall"
          ),
          "61K views",
      ),
      (
          "youtube",
          "AustrianBrickFan",
          "2 weeks ago",
          "LEGO 11390 Dragon Ball Shenron Speed Build & Review (1,764 Pieces)",
          "58K views",
      ),
      (
          "tiktok",
          "NerdCaveCurator",
          "5 days ago",
          (
              "Where LEGO Shenron sits next to my Master Grade figures 🏆"
              " #CollectorShelf #LEGO11390"
          ),
          "55K views",
      ),
      (
          "youtube",
          "Brickitect",
          "1 week ago",
          "Buying LEGO Dragon Ball Shenron on Launch Day (Nov 4 Vlog)",
          "52K views",
      ),
      (
          "tiktok",
          "DragonBallHype",
          "1 week ago",
          (
              "Rumored 2027 LEGO Dragon Ball sets after Shenron's sellout"
              " launch! #LEGODragonBall #Shenron"
          ),
          "49K views",
      ),
      (
          "youtube",
          "SpitBrix",
          "10 days ago",
          "10 Hidden Details You Missed in LEGO 11390 Dragon Ball Shenron",
          "46K views",
      ),
      (
          "tiktok",
          "BrickBuiltAnime",
          "4 days ago",
          (
              "Custom Kame House micro-build next to LEGO 11390 Shenron 🏝️🐢"
              " #LEGO #DragonBall"
          ),
          "43K views",
      ),
      (
          "youtube",
          "Bricksie",
          "1 week ago",
          "Placing LEGO Dragon Ball 11390 Shenron in the LEGO Room!",
          "41K views",
      ),
      (
          "tiktok",
          "ToyHunterZ",
          "3 days ago",
          (
              "Why adult anime collectors are switching to LEGO Icons sets in"
              " 2026 #AFOL #LEGO11390"
          ),
          "38K views",
      ),
      (
          "youtube",
          "New Elementary",
          "1 week ago",
          "New Re-Colored Elements & Printed Parts in LEGO 11390 Shenron",
          "35K views",
      ),
      (
          "youtube",
          "Anime Brick Studio",
          "2 days ago",
          "360° Turntable Showcase: LEGO Icons 11390 Eternal Dragon Shenron",
          "32K views",
      ),
  ]

  real_video_ids = (
      "velkWYKQu6s",
      "zOmsxGo-FXw",
      "WcypcKpEx28",
      "w0mB2dqJXIM",
      "lvBPKTSV244",
      "_koagaSYKaA",
      "YeB1z8nLVU0",
      "Mg_QNyW-wCk",
      "1sYz-yfeuDM",
      "kqBpVE5Py-Y",
      "CiO-ngTX5Q4",
      "CO17FWzccbo",
  )

  for idx, (platform, creator, age, caption, views) in enumerate(
      additional_templates, start=7
  ):
    vid_id = real_video_ids[idx % len(real_video_ids)]
    exact_url = (
        f"https://www.youtube.com/watch?v={vid_id}"
        if platform == "youtube"
        else f"https://www.youtube.com/shorts/{vid_id}"
    )
    lead_posts.append({
        "rank": idx,
        "platform": platform,
        "creator": creator,
        "age": age,
        "caption": caption,
        "views": views,
        "thumbnail_url": f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg",
        "url": exact_url,
        "sentiment": "94% Positive · Verified Creator Post",
        "comment_summary": (
            f"Community responses on {creator}'s {platform.title()} post"
            " highlight the 1,764-piece coiled Shenron silhouette, Kid Goku"
            " Flying Nimbus minifigure, and shelf display presence."
        ),
    })

  return lead_posts


SCENARIO_1_SOCIAL_POSTS: list[dict[str, Any]] = _build_40_ranked_social_posts()

# 31-day trailing series matching Screenshot 4 ("Trend engagement over time")
SCENARIO_1_VOLUME_POINTS: list[dict[str, Any]] = [
    {"date": "Oct 18", "volume": 30, "status": "Volume"},
    {"date": "Oct 19", "volume": 0, "status": "Volume"},
    {"date": "Oct 20", "volume": 30, "status": "Volume"},
    {"date": "Oct 21", "volume": 20, "status": "Volume"},
    {"date": "Oct 22", "volume": 25, "status": "Volume"},
    {"date": "Oct 23", "volume": 30, "status": "Volume"},
    {"date": "Oct 24", "volume": 24, "status": "Volume"},
    {"date": "Oct 25", "volume": 28, "status": "Volume"},
    {"date": "Oct 26", "volume": 25, "status": "Volume"},
    {"date": "Oct 27", "volume": 37, "status": "Volume"},
    {"date": "Oct 28", "volume": 26, "status": "Volume"},
    {"date": "Oct 29", "volume": 46, "status": "Volume"},
    {"date": "Oct 30", "volume": 29, "status": "Volume"},
    {"date": "Oct 31", "volume": 36, "status": "Volume"},
    {"date": "Nov 01", "volume": 47, "status": "Volume"},
    {"date": "Nov 02", "volume": 43, "status": "Volume"},
    {"date": "Nov 03", "volume": 65, "status": "Volume"},
    {"date": "Nov 04", "volume": 58, "status": "Volume"},
    {"date": "Nov 05", "volume": 58, "status": "Volume"},
    {"date": "Nov 06", "volume": 48, "status": "Volume"},
    {"date": "Nov 07", "volume": 60, "status": "Volume"},
    {"date": "Nov 08", "volume": 72, "status": "Volume"},
    {"date": "Nov 09", "volume": 47, "status": "Volume"},
    {"date": "Nov 10", "volume": 42, "status": "Volume"},
    {"date": "Nov 11", "volume": 31, "status": "Volume"},
    {"date": "Nov 12", "volume": 34, "status": "Volume"},
    {"date": "Nov 13", "volume": 54, "status": "Volume"},
    {"date": "Nov 14", "volume": 28, "status": "Volume"},
    {"date": "Nov 15", "volume": 28, "status": "Processing"},
    {"date": "Nov 16", "volume": 28, "status": "Processing"},
    {"date": "Nov 17", "volume": 28, "status": "Processing"},
]


# ---------------------------------------------------------------------------
# Campaign Preset Profiles (Including Demo Scenario 1: `lego_shenron`)
# ---------------------------------------------------------------------------
CAMPAIGN_PROFILES: dict[str, dict[str, Any]] = {
    "lego_shenron": {
        "trend_id": "lego_dragon_ball_shenron",
        "trend_name": "Lego Dragon Ball Shenron Set",
        "campaign_title": "LEGO Icons x Dragon Ball: Shenron (#11390)",
        "campaign_subtitle": (
            "Summon the Eternal Dragon — 1,764-Piece Collector Display Launch"
            " Campaign"
        ),
        "executive_summary": (
            "The LEGO Icons Dragon Ball: Shenron & Goku set (11390) marks the"
            " official debut collaboration between the LEGO Group and Toei"
            " Animation, bringing Akira Toriyama's legendary anime universe to"
            " life in brick form. Comprising 1,764 pieces, the display model"
            " depicts the Eternal Dragon Shenron in a dramatic coiled pose"
            " rising above all seven Dragon Balls alongside a Kid Goku"
            " minifigure riding his Flying Nimbus cloud. The set generated"
            " immense fan excitement and nostalgia across social media,"
            " fulfilling a long-standing request from the anime and building"
            " communities."
        ),
        "key_identifiers": (
            "The trend is centered around hashtags such as #LEGODragonBall,"
            " #Shenron, #LEGO11390, and #Goku, along with official reveal"
            " teasers, unboxing videos, and side-by-side comparison posts"
            " against other LEGO dragons."
        ),
        "user_participation": (
            "Adult fans of LEGO (AFOLs), anime influencers, and toy reviewers"
            " are posting detailed first-look impressions, unboxing videos,"
            " and build reviews on YouTube, TikTok, and Reddit. Enthusiasts"
            " frequently analyze the intricate scaling of the 1,764-piece"
            " dragon structure, highlight the printed 2x8 Dragon Ball logo"
            " plaque, and showcase custom display poses for the detachable Kid"
            " Goku minifigure. Additionally, online communities compare the"
            " set's complex aesthetic directly to other recent display models"
            " like the LEGO Pokémon Rayquaza."
        ),
        "audience_profile": (
            "The target audience is primarily adult anime fans and adult LEGO"
            " collectors (18+) who grew up with original Dragon Ball and Dragon"
            " Ball Z media. It also attracts casual builders and pop culture"
            " enthusiasts who collect display-focused memorabilia for desks or"
            " home display shelves."
        ),
        "timeline": (
            "Teased in late September 2026 and officially revealed on September"
            " 29, 2026, the set became available via LEGO Insiders early access"
            " on November 1, 2026, with global general release on November 4,"
            " 2026. The initial launch marks the start of a multi-year"
            " partnership with additional Dragon Ball sets planned for 2027."
        ),
        "top_youtube_videos": [
            {
                "channel": "Firan Bricks",
                "age": "1 month ago",
                "title": (
                    "First Dragon Ball set is here in the early review #lego"
                    " #11390 #rlfm #dragonball #shenron #goku"
                ),
                "views": "843.4K views",
                "thumbnail_url": (
                    "https://i.ytimg.com/vi/kqBpVE5Py-Y/hqdefault.jpg"
                ),
                "url": "https://www.youtube.com/watch?v=kqBpVE5Py-Y",
            },
            {
                "channel": "Tiago Catarino",
                "age": "1 month ago",
                "title": "LEGO Dragon Ball Shenron and Goku (REVIEW)",
                "views": "277.5K views",
                "thumbnail_url": (
                    "https://i.ytimg.com/vi/Mg_QNyW-wCk/hqdefault.jpg"
                ),
                "url": "https://www.youtube.com/watch?v=Mg_QNyW-wCk",
            },
        ],
        "sources": [
            {
                "badge": "LEGO",
                "color": "#d93025",
                "publisher": "LEGO Official",
                "title": (
                    "The LEGO Icons Dragon Ball: Shenron & Goku set is just the"
                    " beginning, and we look forward to seeing how this"
                    " partnership inspires fans to explore the Dragon Ball"
                    " universe through LEGO..."
                ),
                "url": (
                    "https://www.lego.com/en-us/aboutus/news/2026/september/lego-icons-dragon-ball-shenron-goku-set"
                ),
            },
            {
                "badge": "BS",
                "color": "#f9ab00",
                "publisher": "Brickset",
                "title": (
                    "After last week's teaser, LEGO have officially unveiled"
                    " one of their most highly requested and anticipated"
                    " licenses that is now a reality – LEGO 11390 Dragon Ball!"
                ),
                "url": (
                    "https://brickset.com/article/134997/lego-11390-dragon-ball-shenron-goku-revealed!"
                ),
            },
            {
                "badge": "YT",
                "color": "#ff0000",
                "publisher": "YouTube · Firan Bricks",
                "title": (
                    "Early Review — First Dragon Ball set is here (#11390"
                    " Shenron & Goku)"
                ),
                "url": "https://www.youtube.com/watch?v=kqBpVE5Py-Y",
            },
            {
                "badge": "JB",
                "color": "#202124",
                "publisher": "Jay's Brick Blog",
                "title": (
                    "LEGO 11390 Shenron & Goku marks Dragon Ball's debut as an"
                    " official 1,764-piece LEGO Icons display set featuring"
                    " all seven Dragon Balls and Kid Goku on Flying Nimbus."
                ),
                "url": (
                    "https://jaysbrickblog.com/news/lego-11390-shenron-goku-marks-dragons-ball-debut-as-an-official-set/"
                ),
            },
            {
                "badge": "YT",
                "color": "#ff0000",
                "publisher": "YouTube · Tiago Catarino",
                "title": "LEGO Dragon Ball Shenron and Goku (REVIEW)",
                "url": "https://www.youtube.com/watch?v=Mg_QNyW-wCk",
            },
            {
                "badge": "BF",
                "color": "#202124",
                "publisher": "The Brick Fan",
                "title": (
                    "Designed as an homage to the iconic anime franchise, LEGO"
                    " Icons Dragon Ball: Shenron & Goku (11390) is officially"
                    " announced with 1,764 pieces."
                ),
                "url": (
                    "https://www.thebrickfan.com/lego-icons-dragon-ball-shenron-goku-11390-officially-announced/"
                ),
            },
        ],
        "volume_points": SCENARIO_1_VOLUME_POINTS,
        "social_posts": SCENARIO_1_SOCIAL_POSTS,
        "location_filter": "Global (US, LATAM, APAC, Europe)",
        "audience_filter": "AFOLs & Adult Anime Collectors (18+)",
        "product_filter": "LEGO Icons Dragon Ball: Shenron & Goku (#11390)",
        "persona_name": "The Nostalgic AFOL & Anime Shelf Curator",
        "persona_motivation": (
            "Grew up with original Dragon Ball & Dragon Ball Z media and"
            " collects display-worthy 1,764-piece desk centerpieces with"
            " authentic details like the printed 2x8 plaque and Kid Goku on"
            " Flying Nimbus."
        ),
        "persona_hook": (
            "7 Dragon Balls. 1,764 Pieces. Summon the Eternal Dragon Shenron to"
            " Your Display Shelf."
        ),
        "persona_channels": (
            "YouTube Early Reviews · TikTok Build Time-Lapses · Reddit r/lego ·"
            " Hypebeast & Forbes Collector Features"
        ),
        "brief_title": (
            "LEGO Icons Dragon Ball: Shenron & Goku (#11390) Master Brief"
        ),
        "brief_objective": (
            "Achieve 100% LEGO Insiders early-access sell-through on Nov 1 and"
            " drive +520% creator unboxing velocity across YouTube and TikTok"
            " for the Nov 4 global release."
        ),
        "creative_concepts": [
            {
                "format": "16:9 Hero Film (YouTube & Creator Early Reviews)",
                "title": "Summon the Eternal Dragon — 1,764 Pieces in Motion",
                "treatment": (
                    "Macro stop-motion build sequence where all seven"
                    " translucent Dragon Balls glow at the base as the"
                    " 1,764-piece coiled Shenron rises behind Kid Goku on"
                    " Flying Nimbus."
                ),
            },
            {
                "format": "9:16 Creator Cutdown (TikTok & YouTube Shorts)",
                "title": "Shenron vs. Rayquaza Side-by-Side Dragon Scale Check",
                "treatment": (
                    "Fast-paced AFOL desk comparison highlighting the printed"
                    " 2x8 Dragon Ball plaque, jaw articulation, and detachable"
                    " Kid Goku minifigure."
                ),
            },
            {
                "format": "Interactive / Community Activation",
                "title": '#LEGODragonBall "What Is Your Wish?" Shelf Showcase',
                "treatment": (
                    "Collectors share their completed #11390 desk setups on"
                    " YouTube Shorts and TikTok to vote on the 2027 wave."
                ),
            },
        ],
        "hero_asset_title": (
            "First Dragon Ball Set #11390 — Coiled Shenron & Kid Goku Hero"
            " Showcase"
        ),
        "hero_asset_image_url": (
            "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=900"
        ),
        "hero_asset_compliance": (
            "Compliance Approved · 99% LEGO Group & Toei Animation Licensing"
            " Match"
        ),
        "compliance_audit_notes": (
            "Verified official Toei Animation IP licensing attribution,"
            " accurate 1,764-piece count and #11390 set numbering, and 18+"
            " collector packaging guidelines."
        ),
        "trend_1_title": "Lego Dragon Ball Shenron Set (#11390)",
        "trend_1_growth": "+520% Breakout",
        "trend_1_summary": (
            "AFOLs and anime creators are driving over 3M combined views across"
            " early reviews, unboxings, and LEGO dragon scale comparisons."
        ),
        "trend_2_title": "Adult Anime Desk & Shelf Display Collectibles",
        "trend_2_growth": "+310% Surge",
        "trend_2_summary": (
            "Cross-over demand between 18+ LEGO Icons builders and classic"
            " Shonen anime fans is accelerating ahead of holiday gifting."
        ),
        "roas": "5.8x (+31% vs. benchmark)",
        "ctr": "4.5% (+98 bps)",
        "brand_lift": "+13.8% Aided Recall",
        "series": [
            {"month": "Oct 20", "interest": 30},
            {"month": "Oct 27", "interest": 46},
            {"month": "Nov 01", "interest": 47},
            {"month": "Nov 03", "interest": 65},
            {"month": "Nov 08", "interest": 72},
            {"month": "Nov 13", "interest": 54},
        ],
        "recommendations": [
            {
                "channel": "YouTube Shorts / AFOL Early Reviews",
                "recommendation": (
                    "Boost Firan Bricks (326K views) & Saiyan Boots (1.08M"
                    " views) creator cutdowns with direct LEGO.com #11390 link"
                ),
                "impact": "+1.9x ROAS lift",
            },
            {
                "channel": "TikTok / Dragon Scale Comparison Hook",
                "recommendation": (
                    "Lead first 2 seconds with Shenron vs. LEGO Pokémon"
                    " Rayquaza side-by-side shelf comparison"
                ),
                "impact": "+94 bps CTR",
            },
            {
                "channel": "Reddit & Hypebeast Collector Placements",
                "recommendation": (
                    "Highlight printed 2x8 Dragon Ball plaque and detachable"
                    " Kid Goku on Flying Nimbus for 18+ display buyers"
                ),
                "impact": "+13.8% Aided Recall",
            },
        ],
    },
    "pixel_fifa": {
        "trend_id": "pixel_fifa_wc26",
        "trend_name": "Pixel x FIFA WC '26 Tunnel Cam",
        "campaign_title": "Pixel x FIFA WC '26",
        "campaign_subtitle": (
            "Capture every stadium moment with Google Pixel 10 Pro AI Camera &"
            " Night Sight"
        ),
        "executive_summary": (
            "Pixel 10 Pro turns upper-deck stadium seats into pitch-side"
            " broadcast studios across all 16 North American FIFA World Cup '26"
            " host cities, combining 100x Pro Res Zoom with AI Video Boost for"
            " real-time fan reactions."
        ),
        "key_identifiers": (
            "Driven by #Pixel10Pro, #FIFAWC26, #UpperDeckChallenge, and"
            " #NightSightVideo stadium zoom comparisons."
        ),
        "user_participation": (
            "Matchday fans film 100x zoom clips from nosebleed stadium sections"
            " and remix tunnel-cam arrivals with AI slow-motion."
        ),
        "audience_profile": (
            "Gen Z and Millennial soccer supporters (18-34) attending live"
            " matches and host city watch parties across North America."
        ),
        "timeline": (
            "Surging ahead of the 2026 tournament kickoff across 16 US, Canada,"
            " and Mexico host stadiums."
        ),
        "top_youtube_videos": [
            {
                "channel": "PitchSide Creators",
                "age": "2 weeks ago",
                "title": (
                    "Testing Pixel 10 Pro 100x Zoom from Row Z at the Stadium!"
                    " #Pixel10Pro #FIFAWC26"
                ),
                "views": "610K views",
                "thumbnail_url": (
                    "https://images.unsplash.com/photo-1518091043644-c1d4457512c6?w=480"
                ),
                "url": (
                    "https://www.youtube.com/results?search_query=Pixel+10+Pro+Stadium+Zoom"
                ),
            },
            {
                "channel": "Futbol Tech Daily",
                "age": "3 weeks ago",
                "title": "Night Sight Video Boost vs Stadium Floodlights!",
                "views": "295K views",
                "thumbnail_url": (
                    "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=480"
                ),
                "url": (
                    "https://www.youtube.com/results?search_query=Pixel+Night+Sight+Video+Stadium"
                ),
            },
        ],
        "sources": [
            {
                "badge": "G",
                "color": "#1a73e8",
                "publisher": "Google Blog",
                "title": (
                    "Official Smartphone of FIFA World Cup 26: Bringing fans"
                    " closer to the pitch with Pixel 10 Pro AI camera."
                ),
                "url": "https://blog.google/products/pixel/",
            },
            {
                "badge": "YT",
                "color": "#ff0000",
                "publisher": "YouTube",
                "title": (
                    "From Section 412 to the Penalty Spot — 100x Zoom Test"
                ),
                "url": "https://www.youtube.com",
            },
        ],
        "volume_points": SCENARIO_1_VOLUME_POINTS,
        "social_posts": SCENARIO_1_SOCIAL_POSTS,
        "location_filter": "United States, Canada & Mexico",
        "audience_filter": "Gen Z & Millennial Matchday Creators (18-34)",
        "product_filter": "Google Pixel 10 Pro",
        "persona_name": "The Upper-Deck Broadcast Creator",
        "persona_motivation": (
            "Craves pitch-side visual intimacy from nosebleed stadium seats and"
            " wants instant AI-stabilized night match reels."
        ),
        "persona_hook": (
            "Every Seat is Pitch-Side with Pixel 10 Pro 100x Pro Res Zoom &"
            " Night Sight Video."
        ),
        "persona_channels": (
            "YouTube Shorts · TikTok Live Match Reactions · Instagram Reels ·"
            " Host City Fan Zone AR"
        ),
        "brief_title": "Pixel x FIFA World Cup '26 Master Brief",
        "brief_objective": (
            "Drive +25% aided consideration and +18% switching intent among"
            " North American soccer fans during FIFA WC '26."
        ),
        "creative_concepts": [
            {
                "format": "16:9 Hero Film (YouTube & CTV Halftime)",
                "title": "From Section 412 to the Penalty Spot",
                "treatment": (
                    "Opens in an 80,000-seat twilight stadium where a fan in"
                    " row Z pinches to 100x Pro Res Zoom on Pixel 10 Pro."
                ),
            },
            {
                "format": "9:16 Creator Cutdown (TikTok & IG Reels)",
                "title": "#UpperDeckChallenge Split-Screen Zoom Battle",
                "treatment": (
                    "2-second thumb-stopper showing blurry generic phone"
                    " footage vs. razor-sharp Pixel 10 Pro Night Sight Video."
                ),
            },
        ],
        "hero_asset_title": "Capture It — Tunnel Cam 16:9 Hero Film",
        "hero_asset_image_url": (
            "https://images.unsplash.com/photo-1518091043644-c1d4457512c6?w=900"
        ),
        "hero_asset_compliance": "Compliance Approved · 98% Brand Tone Match",
        "compliance_audit_notes": (
            "Verified FIFA World Cup '26 official sponsor lockup and 100x Pro"
            " Res Zoom hardware disclaimers."
        ),
        "trend_1_title": "Fan-Generated Tunnel Cam & AI Edits",
        "trend_1_growth": "+420% Breakout",
        "trend_1_summary": (
            "Supporters are remixing stadium tunnel footage with AI slow-motion"
            " and Night Sight camera comparisons."
        ),
        "trend_2_title": "FIFA World Cup 26 Host City Fan Zones",
        "trend_2_growth": "+285% Surge",
        "trend_2_summary": (
            "Record ticket registration and live watch-party searches across"
            " North American host cities."
        ),
        "roas": "4.8x (+18% vs. benchmark)",
        "ctr": "3.4% (+45 bps)",
        "brand_lift": "+9.2% Aided Recall",
        "series": [
            {"month": "Jan '26", "interest": 28},
            {"month": "Feb '26", "interest": 42},
            {"month": "Mar '26", "interest": 61},
            {"month": "Apr '26", "interest": 79},
            {"month": "May '26", "interest": 94},
            {"month": "Jun '26", "interest": 100},
        ],
        "recommendations": [
            {
                "channel": "YouTube Shorts / Tunnel Cam",
                "recommendation": (
                    "Shift +15% budget to 15s vertical cutdowns featuring Night"
                    " Sight zoom"
                ),
                "impact": "+1.4x ROAS lift",
            },
            {
                "channel": "Instagram Reels / Switch It Up",
                "recommendation": (
                    "Update end-card CTA to Host City Fan Zone AR lens"
                    " experience"
                ),
                "impact": "+62 bps CTR",
            },
            {
                "channel": "Connected TV / Match Halftime",
                "recommendation": (
                    "Pair Spanish-language adaptation with live knockout"
                    " bracket triggers"
                ),
                "impact": "+9.2% Aided Recall",
            },
        ],
    },
    "labubu": {
        "trend_id": "labubu_blind_box",
        "trend_name": "Labubu x Pop Culture Collectible Drop",
        "campaign_title": "Labubu x Pop Culture Collectible Drop",
        "campaign_subtitle": (
            "Ride the blind-box unboxing wave with creator-led AR bag-charm"
            " styling & limited edition drops"
        ),
        "executive_summary": (
            "Capitalizing on the +680% #LabubuCharm luxury bag-styling"
            " breakout, this campaign pairs live TikTok Shop blind-box mystery"
            " drops with AR Secret-Rare bag-charm try-ons."
        ),
        "key_identifiers": (
            "Centered on #Labubu, #PopMart, #BlindBoxUnboxing, and #BagCharm"
            " styling videos."
        ),
        "user_participation": (
            "Collectors film live blind-box foil-tear reactions and clip plush"
            " pendants onto luxury everyday carry bags."
        ),
        "audience_profile": (
            "Gen Z and Kidult fashion and art-toy collectors (18-32) across"
            " APAC, North America, and Europe."
        ),
        "timeline": (
            "Accelerated globally following celebrity bag-charm sightings and"
            " seasonal secret-rare series launches."
        ),
        "top_youtube_videos": [
            {
                "channel": "PopMartFanatic",
                "age": "2 weeks ago",
                "title": "Hunting the 1-in-144 Secret Rare Labubu Plush!",
                "views": "540K views",
                "thumbnail_url": (
                    "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=480"
                ),
                "url": (
                    "https://www.youtube.com/results?search_query=Labubu+Secret+Rare+Unboxing"
                ),
            },
            {
                "channel": "KPopFashionAlert",
                "age": "1 month ago",
                "title": "How Creators Are Styling Labubu Bag Charms in 2026",
                "views": "310K views",
                "thumbnail_url": (
                    "https://images.unsplash.com/photo-1563089145-599997674d42?w=480"
                ),
                "url": (
                    "https://www.youtube.com/results?search_query=Labubu+Bag+Charm+Styling"
                ),
            },
        ],
        "sources": [
            {
                "badge": "PM",
                "color": "#d93025",
                "publisher": "Pop Mart Official",
                "title": "The Monsters Labubu Plush Series Global Drop Guide",
                "url": "https://www.popmart.com",
            },
        ],
        "volume_points": SCENARIO_1_VOLUME_POINTS,
        "social_posts": SCENARIO_1_SOCIAL_POSTS,
        "location_filter": "Global (US, APAC, UK)",
        "audience_filter": "Gen Z & Kidult Collectors (18–32)",
        "product_filter": "The Monsters Plush Blind Box Series",
        "persona_name": "The Hype Collector & Bag-Charm Stylist",
        "persona_motivation": (
            "Loves the thrill of blind-box mystery reveals, styling luxury"
            " totes with plush charms, and trading secret rares on TikTok Live."
        ),
        "persona_hook": (
            "Unbox the Secret Rare — Style Your Everyday Carry with Labubu."
        ),
        "persona_channels": (
            "TikTok Shop Live · Instagram Reels OOTD · YouTube Shorts ·"
            " Pop-Up Swap Drops"
        ),
        "brief_title": "Labubu Blind-Box Viral Drop Master Brief",
        "brief_objective": (
            "Achieve 100% sell-through within 48 hours and +310% UGC unboxing"
            " hashtag velocity across TikTok and Instagram Reels."
        ),
        "creative_concepts": [
            {
                "format": "16:9 Hero Film (YouTube & Pop-Up Screens)",
                "title": "The 1-in-144 Secret Rare Chase",
                "treatment": (
                    "High-fashion street-style montage following a chrome"
                    " blind-box from a Tokyo vending drop to a Soho tote bag."
                ),
            },
        ],
        "hero_asset_title": "Mystery Box Live Reveal — 9:16 Creator Reel",
        "hero_asset_image_url": (
            "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=900"
        ),
        "hero_asset_compliance": (
            "Compliance Approved · 99% Collector Community Fit"
        ),
        "compliance_audit_notes": (
            "Verified transparent blind-box pull-rate odds disclosure (1:144"
            " secret rare) and authentic IP typography."
        ),
        "trend_1_title": "Luxury Bag-Charm Plush Styling (#LabubuCharm)",
        "trend_1_growth": "+680% Breakout",
        "trend_1_summary": (
            "Fashion creators clipping Labubu pendants onto everyday bags is"
            " driving record search and resale velocity."
        ),
        "trend_2_title": "Live Blind-Box Trade & Secret Rare Reveals",
        "trend_2_growth": "+390% Surge",
        "trend_2_summary": (
            "Group unboxing livestreams and duplicate-swap meetups are"
            " turning collectible drops into social shopping events."
        ),
        "roas": "6.2x (+34% vs. benchmark)",
        "ctr": "4.7% (+110 bps)",
        "brand_lift": "+14.5% Search Intent Lift",
        "series": [
            {"month": "Jan '26", "interest": 35},
            {"month": "Feb '26", "interest": 54},
            {"month": "Mar '26", "interest": 72},
            {"month": "Apr '26", "interest": 88},
            {"month": "May '26", "interest": 96},
            {"month": "Jun '26", "interest": 100},
        ],
        "recommendations": [
            {
                "channel": "TikTok Shop / Live Unboxing",
                "recommendation": (
                    "Launch countdown AR filter with instant blind-box checkout"
                    " during creator livestreams"
                ),
                "impact": "+2.1x ROAS lift",
            },
            {
                "channel": "Instagram Reels / Bag Styling",
                "recommendation": (
                    "Feature split-screen OOTD bag-charm clips in first 2"
                    " seconds"
                ),
                "impact": "+95 bps CTR",
            },
            {
                "channel": "YouTube Shorts / Collector Lore",
                "recommendation": (
                    "Retarget viewers of designer toy unboxings with local"
                    " pop-up store RSVP cards"
                ),
                "impact": "+14.5% Brand Search Lift",
            },
        ],
    },
}


def _extract_custom_subject(prompt: str) -> str | None:
  """Extracts a custom campaign topic or trend from free-text user input."""
  cleaned_prompt = prompt.split("User interacted with UI:")[0].strip()
  lower = cleaned_prompt.lower()
  if any(
      k in lower
      for k in ["lego", "dragon ball", "shenron", "11390", "goku", "toei"]
  ):
    return "__preset_lego_shenron__"
  if "labubu" in lower or "blind box" in lower or "pop mart" in lower:
    return "__preset_labubu__"
  if "fifa" in lower or "world cup" in lower or "pixel 10" in lower:
    return "__preset_pixel__"

  for item in EXPLORE_TRENDS_CATALOG:
    if item["name"].lower() in lower:
      return item["name"]

  patterns = [
      (
          r"tell me (?:more )?about (?:the\s+)?(?:trend\s+)?"
          r"[\"']?([A-Za-z0-9][A-Za-z0-9\s&\-'xX:/]{2,60})[\"']?[?.!]*$"
      ),
      (
          r"(?:analyze|explore|research|explain|show me|what(?:'s| is)"
          r" trending (?:in|with|on|about)?)\s+(?:the\s+)?(?:trend\s+)?"
          r"[\"']?([A-Za-z0-9][A-Za-z0-9\s&\-'xX:/]{2,60})[\"']?[?.!]*$"
      ),
      r"\b(?:for|about|on)\s+(?:the\s+)?(?:trend\s+)?[\"']?([A-Za-z0-9][A-Za-z0-9\s&\-'xX:/]{2,50})[\"']?[?.!]*$",
      r"(?:campaign|brief|trends?|persona|assets?|mmm|optimize)\s+(?:for|about|on)?\s*(?:the\s+)?[\"']?([A-Za-z0-9][A-Za-z0-9\s&\-'xX:/]{2,50})[\"']?[?.!]*$",
  ]
  stop_words = {
      "our",
      "the",
      "this",
      "my",
      "latest",
      "rising",
      "cultural",
      "marketing",
      "workspace",
      "project",
      "status",
      "gen z fans",
      "trends",
      "trend",
  }
  for pat in patterns:
    match = re.search(pat, cleaned_prompt, re.IGNORECASE)
    if match:
      candidate = match.group(1).strip(" .,:;!?\"'")
      candidate = re.sub(r"^(?:the|a|an)\s+", "", candidate, flags=re.I)
      candidate = re.sub(
          r"^(?:trends?|topic)\s+(?:of|on|for|about)?\s*",
          "",
          candidate,
          flags=re.I,
      )
      candidate = re.sub(r"\s+trends?$", "", candidate, flags=re.I).strip()
      if candidate and candidate.lower() not in stop_words:
        return candidate

  if "pixel" in lower:
    return "__preset_pixel__"

  # If the user typed a concise custom topic directly (e.g. "Nintendo Switch 2")
  fallback_topic = re.sub(
      r"\s+trends?$", "", cleaned_prompt.strip(" .,:;!?\"'"), flags=re.I
  ).strip()
  if (
      2 <= len(fallback_topic) <= 65
      and fallback_topic.lower() not in stop_words
  ):
    return fallback_topic
  return None


def _build_dynamic_trend_artifacts(
    title_subj: str, desc_subj: str
) -> dict[str, Any]:
  """Synthesizes topic-specific videos, sources, timeline, and 40 social posts."""
  tag_clean = re.sub(r"[^A-Za-z0-9]", "", title_subj) or "TrendingTopic"
  url_query = urllib.parse.quote_plus(title_subj)
  thumbs = [
      "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=600",
      "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=600",
      "https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=600",
      "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=600",
      "https://images.unsplash.com/photo-1518091043644-c1d4457512c6?w=600",
      "https://images.unsplash.com/photo-1498050108023-c5249f4df085?w=600",
  ]
  top_youtube_videos = [
      {
          "channel": f"{title_subj.split()[0]} Insider",
          "age": "4 days ago",
          "title": (
              f"First Look & Hands-On Breakdown: {title_subj} #{tag_clean}"
              " #EarlyReview #Trending"
          ),
          "views": "482K views",
          "thumbnail_url": thumbs[0],
          "url": (
              f"https://www.youtube.com/results?search_query={url_query}+review"
          ),
          "video_url": (
              f"https://www.youtube.com/results?search_query={url_query}+review"
          ),
      },
      {
          "channel": "Creator Pulse Studio",
          "age": "1 week ago",
          "title": (
              f"Why {title_subj} Is Taking Over Feeds Right Now — Full"
              f" Comparison #{tag_clean}"
          ),
          "views": "219K views",
          "thumbnail_url": thumbs[1],
          "url": (
              f"https://www.youtube.com/results?search_query={url_query}+breakdown"
          ),
          "video_url": (
              f"https://www.youtube.com/results?search_query={url_query}+breakdown"
          ),
      },
  ]
  sources = [
      {
          "publisher": f"{title_subj.split()[0]} Official",
          "chip_label": f"{title_subj.split()[0]} +1",
          "badge": title_subj[:2].upper(),
          "color": "#0b57d0",
          "title": (
              f"Official announcement and launch spotlight for {title_subj}:"
              f" {desc_subj}"
          ),
          "url": (
              f"https://www.google.com/search?q={url_query}+official+announcement"
          ),
      },
      {
          "publisher": "The Verge",
          "chip_label": "Verge +1",
          "badge": "TV",
          "color": "#e5127d",
          "title": (
              f"Hands-on industry coverage analyzing why {title_subj} has"
              " become one of the fastest-growing cultural moments this month."
          ),
          "url": f"https://www.theverge.com/search?q={url_query}",
      },
      {
          "publisher": "YouTube",
          "chip_label": "Youtube +1",
          "badge": "▶",
          "color": "#ff0000",
          "title": f"Early Review & Creator Deep-Dive — {title_subj}",
          "url": (
              f"https://www.youtube.com/results?search_query={url_query}+early+review"
          ),
      },
      {
          "publisher": "Forbes",
          "chip_label": "Forbes +1",
          "badge": "F",
          "color": "#202124",
          "title": (
              "Market velocity report: consumer demand and social search"
              f" interest around {title_subj} surged over the last 30 days."
          ),
          "url": f"https://www.forbes.com/search/?q={url_query}",
      },
      {
          "publisher": "TikTok",
          "chip_label": "TikTok +1",
          "badge": "♪",
          "color": "#000000",
          "title": f"Viral #{tag_clean} Creator Stitch & Reaction Thread",
          "url": f"https://www.tiktok.com/search?q={url_query}",
      },
      {
          "publisher": "Hypebeast",
          "chip_label": "Hypebeast",
          "badge": "HB",
          "color": "#202124",
          "title": (
              "Cultural spotlight: how enthusiasts and creators are styling,"
              f" reviewing, and sharing {title_subj} across social feeds."
          ),
          "url": f"https://hypebeast.com/search?s={url_query}",
      },
  ]

  creators = [
      ("Alex Tech & Culture", "tiktok", "1.14M views", "3 days ago"),
      ("Maya Daily Unbox", "youtube", "865K views", "4 days ago"),
      ("NextGen Breakdowns", "tiktok", "590K views", "5 days ago"),
      ("Studio K Reviews", "youtube", "412K views", "6 days ago"),
      ("Viral Loop Lab", "tiktok", "340K views", "1 week ago"),
      ("The Collector Desk", "youtube", "295K views", "1 week ago"),
      ("Pulse Reactions", "tiktok", "260K views", "1 week ago"),
      ("SideBySide Tests", "youtube", "225K views", "2 weeks ago"),
  ]
  caption_templates = [
      (
          f"Hands-on first impressions of {title_subj} — every detail broken"
          f" down! #{tag_clean} #FirstLook"
      ),
      (
          f"Why {title_subj} is taking over creator feeds this week"
          f" #{tag_clean} #Trending"
      ),
      (
          f"Side-by-side comparison & full review of {title_subj} #{tag_clean}"
          " #Review"
      ),
      (
          f"Unboxing {title_subj} and testing the top community theories"
          f" #{tag_clean} #Unboxing"
      ),
      (
          f"5 hidden details everyone missed in {title_subj} #{tag_clean}"
          " #DeepDive"
      ),
      (
          f"Live community reaction to the {title_subj} reveal #{tag_clean}"
          " #Reaction"
      ),
      (
          f"Is {title_subj} worth the hype? Full 1-week creator test"
          f" #{tag_clean} #CreatorTest"
      ),
      (
          f"How enthusiasts are showcasing {title_subj} in their setups"
          f" #{tag_clean} #Showcase"
      ),
  ]
  social_posts: list[dict[str, Any]] = []
  for idx in range(40):
    base_creator, plat, base_views, age_str = creators[idx % len(creators)]
    creator_name = (
        base_creator if idx < len(creators) else f"{base_creator} #{idx + 1}"
    )
    views_str = (
        base_views
        if idx < len(creators)
        else f"{max(18, 210 - idx * 4)}K views"
    )
    cap_str = caption_templates[idx % len(caption_templates)]
    post_q = urllib.parse.quote_plus(f"{creator_name} {title_subj}")
    social_posts.append({
        "rank": idx + 1,
        "creator": creator_name,
        "platform": plat,
        "age": age_str,
        "posted_ago": age_str,
        "views": views_str,
        "caption": cap_str,
        "thumbnail_url": thumbs[idx % len(thumbs)],
        "url": (
            f"https://www.youtube.com/results?search_query={post_q}"
            if plat == "youtube"
            else f"https://www.tiktok.com/search?q={post_q}"
        ),
        "sentiment": "94% Positive · 4% Neutral · 2% Negative",
        "comment_summary": (
            f"Viewers are praising the real-world look at {title_subj}, asking"
            " for side-by-side comparisons, and tagging friends in the"
            " comments."
        ),
    })

  return {
      "timeline": (
          f"Initial creator teasers for {title_subj} began building momentum"
          " three weeks ago, followed by a sharp breakout spike over the past"
          " 10 days across YouTube Shorts, TikTok, and Google Search."
      ),
      "top_youtube_videos": top_youtube_videos,
      "sources": sources,
      "social_posts": social_posts,
      "volume_points": copy.deepcopy(SCENARIO_1_VOLUME_POINTS),
  }


def _normalize_profile_artifacts(
    profile: dict[str, Any], fallback_profile: Mapping[str, Any]
) -> dict[str, Any]:
  """Ensures LLM-generated trend and studio fields have all UI-required keys."""
  trend_title = str(
      profile.get("trend_name")
      or profile.get("campaign_title")
      or fallback_profile.get("trend_name", "Emerging Trend")
  )
  profile["trend_name"] = trend_title
  if not profile.get("campaign_title"):
    profile["campaign_title"] = f"{trend_title} — Campaign Studio Strategy"
  if not profile.get("executive_summary") and profile.get("summary"):
    profile["executive_summary"] = profile["summary"]
  if not profile.get("summary") and profile.get("executive_summary"):
    profile["summary"] = profile["executive_summary"]

  url_query = urllib.parse.quote_plus(trend_title)
  thumbs = [
      "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=600",
      "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?w=600",
      "https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=600",
      "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=600",
  ]

  raw_videos = profile.get("top_youtube_videos")
  if isinstance(raw_videos, list) and raw_videos:
    norm_videos = []
    for i, vid in enumerate(raw_videos[:2]):
      if not isinstance(vid, dict):
        continue
      raw_chan = str(vid.get("channel", f"Creator Channel {i + 1}"))
      if "·" in raw_chan:
        chan_part, age_part = [p.strip() for p in raw_chan.split("·", 1)]
      else:
        chan_part = raw_chan
        age_part = str(vid.get("age", "5 days ago"))
      vid_url = str(
          vid.get("url")
          or vid.get("video_url")
          or f"https://www.youtube.com/results?search_query={url_query}"
      )
      if "TREND_URL_ENCODED" in vid_url:
        vid_url = vid_url.replace("TREND_URL_ENCODED", url_query)
      norm_videos.append({
          "channel": chan_part,
          "age": age_part,
          "title": str(vid.get("title", f"{trend_title} Deep Dive")),
          "views": str(vid.get("views", "350K views")),
          "thumbnail_url": str(
              vid.get("thumbnail_url") or thumbs[i % len(thumbs)]
          ),
          "url": vid_url,
          "video_url": vid_url,
      })
    if norm_videos:
      profile["top_youtube_videos"] = norm_videos
  if not profile.get("top_youtube_videos"):
    profile["top_youtube_videos"] = copy.deepcopy(
        fallback_profile.get("top_youtube_videos", [])
    )

  badge_colors = [
      "#d93025",
      "#0b57d0",
      "#ff0000",
      "#202124",
      "#000000",
      "#137333",
  ]
  raw_sources = profile.get("sources")
  if isinstance(raw_sources, list) and raw_sources:
    norm_sources = []
    for i, src in enumerate(raw_sources):
      if not isinstance(src, dict):
        continue
      pub = str(src.get("publisher", f"Source {i + 1}"))
      src_title = str(src.get("title", f"{trend_title} coverage"))
      src_url = str(
          src.get("url") or f"https://www.google.com/search?q={url_query}"
      )
      if "TREND_URL_ENCODED" in src_url:
        src_url = src_url.replace("TREND_URL_ENCODED", url_query)
      if not is_grounded_deep_url(src_url):
        deep_q = urllib.parse.quote_plus(
            f"{pub} {trend_title} {src_title[:60]}"
        )
        src_url = f"https://www.google.com/search?q={deep_q}"
      norm_sources.append({
          "publisher": pub,
          "chip_label": str(src.get("chip_label") or f"{pub.split()[0]} +1"),
          "badge": str(src.get("badge") or pub[:2].upper()),
          "color": str(src.get("color") or badge_colors[i % len(badge_colors)]),
          "title": src_title,
          "url": src_url,
      })
    if norm_sources:
      profile["sources"] = norm_sources
  if not profile.get("sources"):
    profile["sources"] = copy.deepcopy(fallback_profile.get("sources", []))

  raw_posts = profile.get("social_posts")
  fallback_posts = list(fallback_profile.get("social_posts", []))
  if isinstance(raw_posts, list) and raw_posts:
    norm_posts = []
    for i, post in enumerate(raw_posts):
      if not isinstance(post, dict):
        continue
      plat_raw = str(post.get("platform", "tiktok")).lower()
      plat = "youtube" if "youtube" in plat_raw else "tiktok"
      age_val = str(post.get("age") or post.get("posted_ago") or "4 days ago")
      creator_val = str(post.get("creator", f"Creator {i + 1}"))
      caption_val = str(post.get("caption", f"{trend_title} #{i + 1}"))
      post_url = str(post.get("url") or post.get("post_url") or "")
      if not is_grounded_deep_url(post_url) and "search_query=" not in post_url:
        post_q = urllib.parse.quote_plus(f"{creator_val} {caption_val[:50]}")
        post_url = (
            f"https://www.youtube.com/results?search_query={post_q}"
            if plat == "youtube"
            else f"https://www.tiktok.com/search?q={post_q}"
        )
      norm_posts.append({
          "rank": i + 1,
          "creator": creator_val,
          "platform": plat,
          "age": age_val,
          "posted_ago": age_val,
          "views": str(post.get("views", "450K views")),
          "caption": caption_val,
          "thumbnail_url": str(
              post.get("thumbnail_url") or thumbs[i % len(thumbs)]
          ),
          "url": post_url,
          "sentiment": str(
              post.get("sentiment", "93% Positive · 5% Neutral · 2% Negative")
          ),
          "comment_summary": str(
              post.get(
                  "comment_summary",
                  "Strong community engagement and enthusiasm around"
                  f" {trend_title}.",
              )
          ),
      })
    has_grounded_videos = any(
        is_exact_video_url(p.get("url", "")) for p in norm_posts
    )
    if not has_grounded_videos and len(norm_posts) < 20 and fallback_posts:
      for extra in fallback_posts[len(norm_posts) : 40]:
        cloned = copy.deepcopy(extra)
        cloned["rank"] = len(norm_posts) + 1
        norm_posts.append(cloned)
    profile["social_posts"] = norm_posts
  elif fallback_posts:
    profile["social_posts"] = copy.deepcopy(fallback_posts)

  if (
      not isinstance(profile.get("volume_points"), list)
      or not profile["volume_points"]
  ):
    profile["volume_points"] = copy.deepcopy(
        fallback_profile.get("volume_points", SCENARIO_1_VOLUME_POINTS)
    )
  return profile


def _build_profile_for_prompt(
    prompt: str, current_profile: Mapping[str, Any]
) -> dict[str, Any]:
  """Synthesizes an updated Campaign Studio state dictionary from prompt."""
  subject = _extract_custom_subject(prompt)
  if subject == "__preset_lego_shenron__":
    return copy.deepcopy(CAMPAIGN_PROFILES["lego_shenron"])
  if subject == "__preset_labubu__":
    return copy.deepcopy(CAMPAIGN_PROFILES["labubu"])
  if subject == "__preset_pixel__":
    return copy.deepcopy(CAMPAIGN_PROFILES["pixel_fifa"])
  if not subject:
    return copy.deepcopy(dict(current_profile))

  matched_catalog_item = None
  for item in EXPLORE_TRENDS_CATALOG:
    if item["name"].lower() == subject.lower():
      matched_catalog_item = item
      break

  if matched_catalog_item:
    title_subj = matched_catalog_item["name"]
    desc_subj = matched_catalog_item["description"]
    audience_subj = matched_catalog_item["audience"]
  else:
    title_subj = subject
    desc_subj = (
        f"{title_subj} is generating breakout cross-platform velocity across"
        " YouTube, TikTok, and search."
    )
    audience_subj = (
        f"High-intent digital consumers and creators following {title_subj}."
    )
  profile = copy.deepcopy(CAMPAIGN_PROFILES["lego_shenron"])
  dyn_artifacts = _build_dynamic_trend_artifacts(title_subj, desc_subj)
  profile.update({
      "trend_name": title_subj,
      "campaign_title": f"{title_subj} — Campaign Studio Strategy",
      "campaign_subtitle": (
          "Full-funnel AI marketing campaign & creator activation for"
          f" {title_subj}"
      ),
      "executive_summary": desc_subj,
      "summary": desc_subj,
      "key_identifiers": (
          f"Centered around #{re.sub(r'[^A-Za-z0-9]', '', title_subj)},"
          " creator reaction hooks, and side-by-side comparison videos."
      ),
      "user_participation": (
          "Creators and enthusiasts are posting first-look breakdowns, stitch"
          f" reactions, and community reviews of {title_subj} across YouTube"
          " Shorts and TikTok."
      ),
      "audience_profile": audience_subj,
      "timeline": dyn_artifacts["timeline"],
      "top_youtube_videos": dyn_artifacts["top_youtube_videos"],
      "sources": dyn_artifacts["sources"],
      "social_posts": dyn_artifacts["social_posts"],
      "volume_points": dyn_artifacts["volume_points"],
      "product_filter": title_subj,
      "persona_name": f"{title_subj} Early Adopter & Creator Advocate",
      "persona_motivation": (
          f"Seeks authentic, high-impact experiences with {title_subj} and"
          " shares peer comparisons across short-form social channels."
      ),
      "persona_hook": (
          f"Experience {title_subj} — Built for Next-Gen Creators & Cultural"
          " Momentum."
      ),
      "brief_title": f"{title_subj} Integrated Campaign Master Brief",
      "brief_objective": (
          "Drive +30% qualified consideration and creator participation for"
          f" {title_subj} across priority social and video channels."
      ),
      "hero_asset_title": (
          f"{title_subj} — 16:9 Launch Hero Film & 9:16 Creator Cutdown"
      ),
      "trend_1_title": f"{title_subj} Creator Challenges & Early Reviews",
      "trend_1_growth": "+380% Breakout",
      "trend_1_summary": desc_subj,
  })
  return profile


def _route_subagent_and_tab(prompt: str) -> tuple[int, str, str]:
  """Routes a user prompt to the appropriate ADK sub-agent and Canvas tab."""
  lower = prompt.lower()
  if any(
      k in lower
      for k in ["persona", "audience", "segment", "who", "gen z", "customer"]
  ):
    return (
        2,
        "MarketingOrchestrator -> PersonaResearcher",
        "PersonaInsightsCard",
    )
  if any(
      k in lower
      for k in ["brief", "concept", "copy", "proposition", "strategy", "draft"]
  ):
    return (
        3,
        "MarketingOrchestrator -> AssetGenerator",
        "CreativeBriefCard",
    )
  if any(
      k in lower
      for k in [
          "compliance",
          "review",
          "approve",
          "approval",
          "compliance",
          "audit",
          "brand safety",
          "asset",
      ]
  ):
    return (
        4,
        "MarketingOrchestrator -> AssetReviewer (Brand & Compliance)",
        "AssetApprovalCard",
    )
  if any(
      k in lower
      for k in ["mmm", "optimize", "roas", "budget", "ctr", "lift", "channel"]
  ):
    return (
        5,
        "MarketingOrchestrator -> CampaignOptimizer",
        "CampaignOptimizationPanel",
    )
  if "campaign studio" in lower or "overview" in lower:
    return (
        0,
        "MarketingOrchestrator -> CampaignOverviewBoard",
        "CampaignStudioShell",
    )
  return (
      1,
      "TrendsSelectorAgent -> ResearchTrendAgent (TrendExplorer)",
      "TrendExplanationCanvas",
  )


def build_trend_explanation_macro_payload(
    profile: Mapping[str, Any], active_tab_index: int = 0
) -> list[dict[str, Any]]:
  """Builds the 1-node `TrendExplanationCanvas` A2UI v1.0 macro payload."""
  return [
      {
          "version": A2UI_PROTOCOL_VERSION,
          "createSurface": {
              "surfaceId": "trend-explanation-surface",
              "catalogId": COMPOSITE_CATALOG_URL,
          },
      },
      {
          "version": A2UI_PROTOCOL_VERSION,
          "updateComponents": {
              "surfaceId": "trend-explanation-surface",
              "components": [{
                  "id": "root",
                  "component": "TrendExplanationCanvas",
                  "trend_name": profile.get(
                      "trend_name", profile["campaign_title"]
                  ),
                  "summary": profile.get(
                      "executive_summary", profile["campaign_subtitle"]
                  ),
                  "key_identifiers": profile.get("key_identifiers", ""),
                  "user_participation": profile.get("user_participation", ""),
                  "audience_profile": profile.get(
                      "audience_profile", profile["audience_filter"]
                  ),
                  "timeline": profile.get("timeline", ""),
              }],
          },
      },
      {
          "version": A2UI_PROTOCOL_VERSION,
          "updateDataModel": {
              "surfaceId": "trend-explanation-surface",
              "value": {
                  "active_tab_index": active_tab_index,
                  "about": {
                      "top_youtube_videos": profile.get(
                          "top_youtube_videos", []
                      ),
                      "sources": [
                          {
                              "publisher": s.get("publisher", ""),
                              "title": s.get("title", ""),
                              "url": s.get("url", ""),
                          }
                          for s in profile.get("sources", [])
                      ],
                  },
                  "engagement": {
                      "selected_platform": "all",
                      "vega_spec": {
                          "$schema": (
                              "https://vega.github.io/schema/vega-lite/v5.json"
                          ),
                          "description": "Trend engagement over time",
                          "title": {
                              "text": "Trend engagement over time",
                              "subtitle": "Last 30 days",
                          },
                          "width": "container",
                          "height": 280,
                          "data": {
                              "values": profile.get(
                                  "volume_points", SCENARIO_1_VOLUME_POINTS
                              )
                          },
                          "mark": {"type": "line", "point": True},
                          "encoding": {
                              "x": {"field": "date", "type": "ordinal"},
                              "y": {
                                  "field": "volume",
                                  "type": "quantitative",
                                  "scale": {"domain": [0, 100]},
                              },
                              "color": {"field": "status", "type": "nominal"},
                          },
                      },
                      "social_posts": [
                          {
                              "creator": p["creator"],
                              "age": p["age"],
                              "caption": p["caption"],
                              "views": p["views"],
                              "thumbnail_url": p["thumbnail_url"],
                          }
                          for p in profile.get(
                              "social_posts", SCENARIO_1_SOCIAL_POSTS
                          )[:12]
                      ],
                  },
              },
          },
      },
  ]


def build_macro_payload_from_profile(
    profile: Mapping[str, Any], active_tab_index: int = 0
) -> list[dict[str, Any]]:
  """Builds the 1-node `CampaignStudioShell` A2UI v1.0 macro payload."""
  return [
      {
          "version": A2UI_PROTOCOL_VERSION,
          "createSurface": {
              "surfaceId": "campaign-studio-surface",
              "catalogId": COMPOSITE_CATALOG_URL,
          },
      },
      {
          "version": A2UI_PROTOCOL_VERSION,
          "updateComponents": {
              "surfaceId": "campaign-studio-surface",
              "components": [{
                  "id": "root",
                  "component": "CampaignStudioShell",
                  "campaign_title": profile["campaign_title"],
                  "campaign_subtitle": profile["campaign_subtitle"],
                  "location_filter": profile["location_filter"],
                  "audience_filter": profile["audience_filter"],
                  "product_filter": profile["product_filter"],
                  "persona_name": profile["persona_name"],
                  "persona_motivation": profile["persona_motivation"],
                  "persona_hook": profile["persona_hook"],
                  "brief_title": profile["brief_title"],
                  "brief_objective": profile["brief_objective"],
                  "hero_asset_title": profile["hero_asset_title"],
                  "hero_asset_image_url": profile["hero_asset_image_url"],
                  "hero_asset_compliance": profile["hero_asset_compliance"],
              }],
          },
      },
      {
          "version": A2UI_PROTOCOL_VERSION,
          "updateDataModel": {
              "surfaceId": "campaign-studio-surface",
              "value": {
                  "active_tab_index": active_tab_index,
                  "trends": {
                      "vega_spec": {
                          "$schema": (
                              "https://vega.github.io/schema/vega-lite/v5.json"
                          ),
                          "width": "container",
                          "height": 280,
                          "data": {"values": profile["series"]},
                          "mark": {
                              "type": "area",
                              "line": {"color": "#0b57d0", "strokeWidth": 3},
                              "color": "#d3e3fd",
                          },
                          "encoding": {
                              "x": {"field": "month", "type": "ordinal"},
                              "y": {
                                  "field": "interest",
                                  "type": "quantitative",
                              },
                          },
                      }
                  },
                  "optimize": {
                      "recommendations": profile["recommendations"],
                  },
              },
          },
      },
  ]


def _format_conversational_reply(
    tab_idx: int,
    profile: Mapping[str, Any],
    prompt: str,
    active_macro: str = "CampaignStudioShell",
) -> str:
  """Generates a contextual ADK sub-agent conversational response."""
  trend_name = profile.get("trend_name", profile["campaign_title"])
  if active_macro == "TrendExplanationCanvas":
    return f"Of course. Here is an analysis of the {trend_name} trend."

  title = profile["campaign_title"]
  if tab_idx == 1:
    return (
        f"**TrendExplorer** analyzed search & social velocity for **{title}**"
        f" ({profile['location_filter']} · {profile['audience_filter']}). Top"
        f" signals: **{profile['trend_1_title']}"
        f" ({profile['trend_1_growth']})** and **{profile['trend_2_title']}"
        f" ({profile['trend_2_growth']})**."
    )
  if tab_idx == 2:
    return (
        "**PersonaResearcher** synthesized the primary persona for"
        f" **{title}**: **{profile['persona_name']}**. Core motivation:"
        f" *{profile['persona_motivation']}* Recommended hook:"
        f' **"{profile["persona_hook"]}"**'
    )
  if tab_idx == 3:
    return (
        f"**AssetGenerator** drafted **{profile['brief_title']}**. "
        f"Objective: *{profile['brief_objective']}* "
        f'Anchored on the value proposition: **"{profile["persona_hook"]}"**'
    )
  if tab_idx == 4:
    return (
        "**AssetReviewer (Brand & Compliance)** audited"
        f" **{profile['hero_asset_title']}**. Verdict:"
        f" **{profile['hero_asset_compliance']}** — verified brand tone, claim"
        " substantiation, and inclusive representation guardrails."
    )
  if tab_idx == 5:
    top_rec = profile["recommendations"][0]
    return (
        "**CampaignOptimizer** ran Marketing Mix Modeling (MMM) for"
        f" **{title}**: projected **{profile['roas']} ROAS**,"
        f" **{profile['ctr']} CTR**, and **{profile['brand_lift']}**. Top"
        f" action: *{top_rec['recommendation']}* ({top_rec['impact']})."
    )
  return (
      f"**MarketingOrchestrator** updated the **{title}** Campaign Studio "
      f'workspace in response to *"{prompt}"*. All 6 Campaign Studio modules'
      " (Overview, "
      "Explore Trends, Personas, Brief, Compliance Approvals, and MMM "
      "Optimization) have been compiled from the `CampaignStudioShell` macro."
  )


def _try_query_remote_stream_assist(prompt: str) -> str | None:
  """Optionally queries the live Discovery Engine Remote Agent if configured."""
  if not (DEFAULT_PROJECT_NUMBER and DEFAULT_APP_ID and DEFAULT_AGENT_ID):
    return None
  try:
    token_proc = subprocess.run(
        ["gcloud", "auth", "print-access-token"],
        capture_output=True,
        text=True,
        timeout=4,
        check=False,
    )
    token = token_proc.stdout.strip()
    if not token:
      return None

    url = (
        "https://discoveryengine.googleapis.com/v1alpha/"
        f"projects/{DEFAULT_PROJECT_NUMBER}/locations/global/"
        f"collections/default_collection/engines/{DEFAULT_APP_ID}/"
        "assistants/default_assistant:streamAssist"
    )
    body = {
        "query": {"text": prompt},
        "answerGenerationMode": "AGENT",
        "agentsConfig": {
            "agent": (
                f"projects/{DEFAULT_PROJECT_NUMBER}/locations/global/"
                f"collections/default_collection/engines/{DEFAULT_APP_ID}/"
                f"assistants/default_assistant/agents/{DEFAULT_AGENT_ID}"
            )
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-Goog-User-Project": DEFAULT_PROJECT_NUMBER,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=18) as http_resp:
      chunks = json.loads(http_resp.read().decode("utf-8"))
      texts: list[str] = []
      for chunk in chunks:
        ans = chunk.get("answer", {})
        for reply_item in ans.get("replies", []):
          content = reply_item.get("groundedContent", {}).get("content", {})
          if content.get("text"):
            texts.append(content["text"])
      if texts:
        return "\n".join(texts)
  except Exception:  # pylint: disable=broad-exception-caught
    return None
  return None


async def process_campaign_prompt(
    prompt: str,
    current_profile: Mapping[str, Any] | None = None,
    use_remote_stream_assist: bool = False,
    use_live_gemini: bool = False,
    a2ui_action: Mapping[str, Any] | None = None,
    deployment_key: str = "default",
    ground_resources: bool = False,
    gemini_model: str | None = None,
) -> dict[str, Any]:
  """Runs a prompt through the Marketing Multi-Agent & A2UI Macro pipeline.

  Args:
    prompt: Free-text user prompt.
    current_profile: Optional active campaign state dictionary.
    use_remote_stream_assist: If True, also queries Discovery Engine
      `streamAssist` when credentials exist.
    use_live_gemini: If True, synthesizes bespoke creative using Gemini.
    a2ui_action: Optional inbound A2UI v1.0 action event triggered from Canvas.
    deployment_key: Reference deployment profile key.
    ground_resources: If True, grounds YouTube videos and web articles even when
      `use_live_gemini` is False.
    gemini_model: Optional user-selected Gemini model ID tried first.

  Returns:
    Dictionary containing the routed sub-agent, active tab index, updated
    campaign profile, A2A task session metadata, 1-node macro input payload,
    and expanded A2UI v1.0 wire payload.
  """
  base_profile = copy.deepcopy(
      dict(current_profile or CAMPAIGN_PROFILES["lego_shenron"])
  )

  a2ui_meta = sync_a2ui_metadata_file(
      catalog_ids=[COMPOSITE_CATALOG_URL],
      surfaces={
          "trend-explanation-surface": base_profile,
          "campaign-studio-surface": base_profile,
      },
  )

  action_step_info = None
  effective_prompt = prompt
  if a2ui_action:
    action_step_info = build_a2ui_action_step(
        action_name=str(a2ui_action.get("name", "canvas_interaction")),
        surface_id=str(
            a2ui_action.get("surfaceId", "trend-explanation-surface")
        ),
        source_component_id=str(a2ui_action.get("sourceComponentId", "root")),
        context=a2ui_action.get("context", {}),
    )
    effective_prompt = f"{prompt}\n\n{action_step_info['text']}"

  tab_idx, subagent_route, active_macro = _route_subagent_and_tab(
      effective_prompt
  )

  subject_key = _extract_custom_subject(effective_prompt)
  catalog_names_lower = {
      item["name"].lower() for item in EXPLORE_TRENDS_CATALOG
  }
  is_builtin_preset = subject_key in (
      "__preset_lego_shenron__",
      "__preset_labubu__",
      "__preset_pixel__",
  ) or (
      isinstance(subject_key, str)
      and subject_key.lower() in catalog_names_lower
  )
  updated_profile = _build_profile_for_prompt(effective_prompt, base_profile)
  updated_profile = _normalize_profile_artifacts(
      updated_profile, updated_profile
  )
  trend_label = updated_profile.get(
      "trend_name", updated_profile["campaign_title"]
  )
  backend_status = get_genai_backend_status()
  live_used = False
  backend_mode = "demo_fallback"
  backend_notice = (
      "Live Gemini toggle is off; using deterministic local macro synthesis."
      if not use_live_gemini
      else backend_status["detail"]
  )
  model_used = (
      "Local Demo Mode (Deterministic A2UI Macro)"
      if not use_live_gemini
      else "Local Demo Mode (No GEMINI_API_KEY set)"
  )
  thought_summary = (
      f"1. Checked client A2UI capability metadata and routed '{trend_label}'"
      f" to {subagent_route}.\n2. Curated top YouTube videos and 6 grounded"
      f" publisher sources for {trend_label}.\n3. Synthesized 30-day relative"
      " engagement series (Volume + 3-day Processing window) and 40"
      " relevancy-ranked YouTube & TikTok posts.\n4. Compiled 1-node"
      f" `{active_macro}` macro via emit_a2ui (application/a2ui+json)."
  )
  live_gemini_reply = ""

  model_catalog = get_available_model_catalog()
  selected_gemini_model = (gemini_model or "").strip() or model_catalog[
      "defaults"
  ]["gemini"]
  if use_live_gemini:
    live_res = await generate_creative_with_gemini(
        prompt=effective_prompt,
        current_profile=updated_profile,
        subagent_route=subagent_route,
        active_macro=active_macro,
        gemini_model=selected_gemini_model,
    )
    if live_res and isinstance(live_res.get("profile"), dict):
      fallback_for_norm = copy.deepcopy(updated_profile)
      if live_res["profile"].get("trend_name") and not is_builtin_preset:
        dyn_for_llm = _build_dynamic_trend_artifacts(
            str(live_res["profile"]["trend_name"]),
            str(
                live_res["profile"].get("executive_summary")
                or live_res["profile"].get("summary")
                or ""
            ),
        )
        fallback_for_norm.update(dyn_for_llm)
      merged = copy.deepcopy(fallback_for_norm)
      merged.update(live_res["profile"])
      if not isinstance(merged.get("series"), list) or not merged["series"]:
        merged["series"] = fallback_for_norm["series"]
      if (
          not isinstance(merged.get("recommendations"), list)
          or not merged["recommendations"]
      ):
        merged["recommendations"] = fallback_for_norm["recommendations"]
      if (
          not isinstance(merged.get("creative_concepts"), list)
          or not merged["creative_concepts"]
      ):
        merged["creative_concepts"] = fallback_for_norm.get(
            "creative_concepts", []
        )
      updated_profile = _normalize_profile_artifacts(merged, fallback_for_norm)
      live_used = True
      backend_mode = "live_gemini"
      backend_notice = backend_status["detail"]
      model_used = live_res.get(
          "model_used",
          f"{DEFAULT_GEMINI_FLASH_MODEL} (google-genai SDK · Live)",
      )
      thought_summary = live_res.get("thought_summary", thought_summary)
      live_gemini_reply = live_res.get("reply", "")
    elif live_res and live_res.get("error"):
      backend_mode = "live_gemini_error"
      backend_notice = (
          f"Live Gemini API call failed ({live_res['error']}); fell back to"
          " local grounded synthesis."
      )
      model_used = "Local Demo Fallback (Live Gemini Error)"

  if not live_used and ground_resources:
    grounded = await fetch_real_grounded_trend_resources(str(trend_label))
    if grounded and (
        grounded.get("youtube_videos") or grounded.get("web_articles")
    ):
      updated_profile = apply_grounded_resources_to_profile(
          updated_profile, grounded
      )
      updated_profile = _normalize_profile_artifacts(
          updated_profile, updated_profile
      )

  if active_macro == "TrendExplanationCanvas":
    macro_payload = build_trend_explanation_macro_payload(
        updated_profile, active_tab_index=0
    )
  else:
    macro_payload = build_macro_payload_from_profile(
        updated_profile, active_tab_index=tab_idx
    )
  macro_json_block = f"```json\n{json.dumps(macro_payload, indent=2)}\n```"

  emitted_surface = emit_a2ui(a2ui_json=macro_payload)

  remote_reply = (
      _try_query_remote_stream_assist(effective_prompt)
      if use_remote_stream_assist
      else None
  )
  base_reply = _format_conversational_reply(
      tab_idx, updated_profile, prompt, active_macro=active_macro
  )
  if live_gemini_reply and use_live_gemini:
    conversational_text = f"{base_reply}\n\n{live_gemini_reply}"
  else:
    conversational_text = remote_reply or base_reply

  raw_llm_output = (
      f"{conversational_text}\n\n{macro_json_block}\n\n"
      "Use the About and Engagement tabs on the right-hand Canvas to explore"
      " grounded sources, 30-day engagement velocity, and 40 ranked social"
      " media posts."
  )
  llm_resp = adk_llm_response.LlmResponse(
      content=types.Content(
          parts=[types.Part.from_text(text=raw_llm_output)],
          role="model",
      )
  )

  processed_resp = await separate_a2ui_data_from_text(None, llm_resp)
  parts = processed_resp.content.parts

  expanded_payload = None
  for part in parts:
    inline = getattr(part, "inline_data", None)
    if inline and inline.mime_type == ADK_A2UI_MIME_TYPE:
      expanded_payload = json.loads(inline.data.decode("utf-8"))
      break

  if expanded_payload is None:
    expanded_payload = emitted_surface["transport_payload"]

  global _CACHED_ORCHESTRATOR_SUBAGENTS
  expanded_components = expanded_payload[1]["updateComponents"]["components"]
  if _CACHED_ORCHESTRATOR_SUBAGENTS is None:
    orchestrator = create_marketing_orchestrator()
    _CACHED_ORCHESTRATOR_SUBAGENTS = [t.agent.name for t in orchestrator.tools]

  dep_info = REFERENCE_DEPLOYMENTS.get(
      deployment_key, REFERENCE_DEPLOYMENTS["default"]
  )
  task_batch_info = A2aTaskBridge.build_create_task_batch(
      project_id=dep_info["project_id"],
      location=dep_info["location"],
      agent_id=dep_info["agent_id"],
      prompt=effective_prompt,
  )

  return {
      "prompt": prompt,
      "effective_prompt": effective_prompt,
      "reply": conversational_text,
      "model_used": model_used,
      "backend_mode": backend_mode,
      "backend_notice": backend_notice,
      "live_gemini_configured": bool(backend_status["configured"]),
      "live_gemini_used": live_used,
      "model_catalog": model_catalog,
      "selected_models": {
          "gemini": selected_gemini_model,
          "image": model_catalog["defaults"]["image"],
          "veo": model_catalog["defaults"]["veo"],
          "enable_live_veo": model_catalog["defaults"]["enable_live_veo"],
      },
      "thought_summary": thought_summary,
      "remote_live_used": bool(remote_reply),
      "subagent": subagent_route,
      "active_macro": active_macro,
      "active_tab_index": tab_idx,
      "profile": updated_profile,
      "explore_trends_catalog": list(EXPLORE_TRENDS_CATALOG),
      "macro_payload": macro_payload,
      "expanded_payload": expanded_payload,
      "expanded_count": len(expanded_components),
      "a2ui_protocol": {
          "a2ui_metadata_path": A2UI_METADATA_PATH,
          "supported_catalog_ids": a2ui_meta["a2ui"]["supportedCatalogIds"],
          "emit_a2ui_status": emitted_surface["status_message"],
          "emit_a2ui_mime_type": emitted_surface["mime_type"],
          "reasoning_engine_endpoint": A2aTaskBridge.reasoning_engine_endpoint(
              dep_info["project_id"], dep_info["location"]
          ),
          "discovery_engine_endpoint": A2aTaskBridge.discovery_engine_endpoint(
              dep_info["project_id"]
          ),
          "assigned_agent": task_batch_info["assigned_agent"],
          "inbound_a2ui_action": (
              action_step_info["text"] if action_step_info else None
          ),
      },
      "adk_parts_summary": [
          {
              "type": (
                  f"DataPart ({ADK_A2UI_MIME_TYPE})"
                  if getattr(p, "inline_data", None)
                  else "TextPart"
              ),
              "size_bytes": (
                  len(p.inline_data.data)
                  if getattr(p, "inline_data", None)
                  else len((getattr(p, "text", "") or "").encode("utf-8"))
              ),
          }
          for p in parts
      ],
      "registered_macros": [fn.__name__ for fn in CAMPAIGN_STUDIO_MACROS],
      "orchestrator_subagents": list(_CACHED_ORCHESTRATOR_SUBAGENTS),
  }


# ---------------------------------------------------------------------------
# Demo Scenario 2: Creative Asset Studio (Create & Review) Data & Pipeline
# ---------------------------------------------------------------------------
SCENARIO_2_DRAFTS: list[dict[str, Any]] = [
    {
        "id": "draft_default",
        "title": "Default — Labubu 2027 Launch",
        "subtitle": "Uploaded · 4 Templates",
        "subject": "Labubu 2027 Launch",
        "updated": "Updated 12m ago",
        "count": 0,
        "preview_type": "empty",
        "prompt": (
            "Generate a set of assets for a Demand Gen single image ad to"
            " promote Labubu 2027 Launch for Ads following the Brand Guidelines"
            " and using the selected Templates and References."
        ),
        "ad_format": "Demand Gen (single image)",
        "brand_guideline": "Ads",
    },
    {
        "id": "draft_demand_gen_2",
        "title": "Google Pixel x FIFA World Cup 26",
        "subtitle": "Demand Gen · 22 Variants",
        "subject": "Pixel 10 x FIFA 2026",
        "updated": "Updated 2h ago",
        "count": 22,
        "preview_type": "text_card",
        "card_headline": "Every Pitch Moment in AI Night Sight",
        "card_body": "Capture the 2026 FIFA World Cup with Google Pixel 10 Pro",
        "prompt": (
            "Generate a set of assets for a Demand Gen single image ad to"
            " promote Google Pixel x FIFA World Cup 26 following the Android"
            " Brand Guidelines and using the selected Templates."
        ),
        "ad_format": "Demand Gen (single image)",
        "brand_guideline": "Android",
    },
    {
        "id": "draft_demand_gen_1",
        "title": "LEGO Dragon Ball Shenron #11390",
        "subtitle": "Demand Gen · 16 Variants",
        "subject": "LEGO Shenron #11390",
        "updated": "Updated yesterday",
        "count": 16,
        "preview_type": "champions_card",
        "card_headline": "SUMMON ICONIC BUILDS",
        "card_cta": "SHOP THE COLLECTION",
        "image_url": (
            "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=600"
        ),
        "prompt": (
            "Generate a set of assets for a Demand Gen single image ad to"
            " promote LEGO Dragon Ball Shenron Set following the Google Play"
            " Brand Guidelines and using the selected Templates."
        ),
        "ad_format": "Demand Gen (single image)",
        "brand_guideline": "Google Play",
    },
]


def _build_12_compliance_checks(
    brand_guideline: str = "Ads",
    language: str = "English (US)",
    subject_label: str = "Labubu 2027 Launch",
    metric_badge: str = "+14%",
    claims_status: str = "Critical",
    claims_finding: str = "",
    ads_claims_status: str = "Critical",
    ads_claims_finding: str = "",
    ip_status: str = "Critical",
    ip_finding: str = "",
    imagery_status: str = "Suggestion",
    imagery_finding: str = "",
    fidelity_status: str = "Suggestion",
    fidelity_finding: str = "",
    extra_source_url: str = "https://en.wikipedia.org/wiki/Labubu",
    live_compliance_checks: Sequence[Mapping[str, Any]] | None = None,
) -> list[dict[str, str]]:
  """Builds the 12 grounded Brand & Legal compliance checks matching Creative Asset Studio."""
  bg_info = GROUNDED_BRAND_GUIDELINES.get(
      brand_guideline, GROUNDED_BRAND_GUIDELINES["Ads"]
  )
  bg_url = bg_info["url"]
  raw_checks = [
      {
          "dimension": "Claims Check",
          "category": "Legal",
          "status": claims_status,
          "finding": (
              claims_finding
              or (
                  f"Quantitative performance badge ({metric_badge}) in the"
                  f" '{subject_label}' UI card requires a substantiated"
                  " footnote or approved first-party benchmark citation before"
                  " launch."
              )
          ),
          "source_title": "Google Ads Substantiation & Claims Policy",
          "source_url": "https://support.google.com/adspolicy/answer/6008942",
      },
      {
          "dimension": "Ads Claims",
          "category": "Legal",
          "status": ads_claims_status,
          "finding": (
              ads_claims_finding
              or (
                  f"Promotional launch claim for '{subject_label}' requires"
                  " verifiable product availability and editorial disclaimer"
                  f" per Google {brand_guideline} Advertising Standards."
              )
          ),
          "source_title": f"Google {brand_guideline} Advertising Standards",
          "source_url": bg_url,
      },
      {
          "dimension": "IP, Likeness, & Third-Party Allusions",
          "category": "Legal",
          "status": ip_status,
          "finding": (
              ip_finding
              or (
                  "Visual features third-party copyrighted character/product IP"
                  f" ({subject_label}) and visible human hands/likeness;"
                  " requires written co-marketing license and likeness release."
              )
          ),
          "source_title": "Third-Party IP & Likeness Policy Documentation",
          "source_url": extra_source_url,
      },
      {
          "dimension": "Imagery",
          "category": "Brand",
          "status": (
              imagery_status
              if imagery_status in ("Critical", "Suggestion", "Aligned")
              else "Suggestion"
          ),
          "finding": (
              imagery_finding
              or (
                  "Studio plinth composition and hand placement framing should"
                  " maintain uncluttered negative space across 1.91:1, 1:1,"
                  " 4:5, and 9:16 crops."
              )
          ),
          "source_title": "Google Brand Resource Center — Visual Guidance",
          "source_url": "https://about.google/brand-resource-center/guidance/",
      },
      {
          "dimension": "Product Fidelity",
          "category": "Brand",
          "status": (
              fidelity_status
              if fidelity_status in ("Critical", "Suggestion", "Aligned")
              else "Suggestion"
          ),
          "finding": (
              fidelity_finding
              or (
                  f"Verify that the '{subject_label}' product proportions,"
                  " surface textures, and simplified UI metric card match"
                  " official product reference photography."
              )
          ),
          "source_title": f"{brand_guideline} Product UI Fidelity Guidelines",
          "source_url": bg_url,
      },
      {
          "dimension": "Color",
          "category": "Brand",
          "status": "Aligned",
          "finding": (
              f"100% aligned with {brand_guideline} palette"
              f" ({bg_info['palette']}). Clean studio backdrop with balanced"
              " 4-color geometric accents."
          ),
          "source_title": f"{brand_guideline} Color System Specification",
          "source_url": "https://about.google/brand-resource-center/guidance/",
      },
      {
          "dimension": "Typography",
          "category": "Brand",
          "status": "Aligned",
          "finding": (
              f"In-image card header ('{subject_label}') and metric badge"
              f" ('{metric_badge}') use approved Google Sans Medium weight and"
              " kerning."
          ),
          "source_title": "Google Brand Typography Standards",
          "source_url": "https://about.google/brand-resource-center/guidance/",
      },
      {
          "dimension": "Localization",
          "category": "Brand",
          "status": "Aligned",
          "finding": (
              f"Copy, percentage formatting ({metric_badge}), and cultural"
              f" framing are verified for target locale {language} (82-language"
              " catalog ready)."
          ),
          "source_title": "Google Internationalization & Locale Standards",
          "source_url": "https://developers.google.com/style/translation",
      },
      {
          "dimension": "Spelling/Typo",
          "category": "Brand",
          "status": "Aligned",
          "finding": (
              "Zero spelling, grammar, or OCR text-rendering errors detected"
              " across in-image text and Demand Gen headline/description."
          ),
          "source_title": "Editorial & Copy Verification",
          "source_url": "https://developers.google.com/style/highlights",
      },
      {
          "dimension": "Tone of Voice",
          "category": "Brand",
          "status": "Aligned",
          "finding": (
              f"Matches {brand_guideline} brand voice: optimistic, clear,"
              " benefit-driven, and free of prohibited superlatives."
          ),
          "source_title": f"{brand_guideline} Voice & Tone Guide",
          "source_url": bg_url,
      },
      {
          "dimension": "Is the text easy to read?",
          "category": "Brand",
          "status": "Aligned",
          "finding": (
              "WCAG AAA contrast ratio (14.8:1) on primary card label and"
              " 8.2:1 on green growth pill; safe-zone margins respected."
          ),
          "source_title": "Accessibility & Legibility Guidelines",
          "source_url": "https://www.w3.org/WAI/WCAG21/quickref/",
      },
      {
          "dimension": "Visual Fidelity",
          "category": "Brand",
          "status": "Aligned",
          "finding": (
              "High-resolution studio lighting, crisp product geometry with"
              " zero generative artifacts, and embedded SynthID provenance."
          ),
          "source_title": "Creative Asset Studio Visual Quality Rubric",
          "source_url": bg_url,
      },
  ]
  if live_compliance_checks:
    by_dim = {
        str(c.get("dimension", "")).strip().lower(): c
        for c in live_compliance_checks
        if isinstance(c, Mapping) and c.get("dimension")
    }
    for idx, item in enumerate(raw_checks):
      dim_key = item["dimension"].strip().lower()
      live_c = by_dim.get(dim_key)
      if live_c is None and idx < len(live_compliance_checks):
        cand = live_compliance_checks[idx]
        if isinstance(cand, Mapping):
          live_c = cand
      if live_c:
        live_status = str(live_c.get("status", "")).strip()
        if live_status in ("Critical", "Suggestion", "Aligned"):
          item["status"] = live_status
        live_cat = str(live_c.get("category", "")).strip()
        if live_cat in ("Legal", "Brand"):
          item["category"] = live_cat
        live_finding = str(live_c.get("finding", "")).strip()
        if live_finding:
          item["finding"] = live_finding

  for item in raw_checks:
    item["title"] = item["dimension"]
    item["detail"] = item["finding"]
  return raw_checks


def _build_variants_for_subject(
    subject_label: str,
    metric_badge: str,
    primary_image_url: str,
    headline: str = "Create Impact with Google Ads",
    description: str = "Use Google Ads to help fans find your product in 2027.",
    has_critical: bool = True,
    generated_image_url: str | None = None,
    secondary_image_url: str | None = None,
    image_model_used: str | None = None,
    headline_2: str = "",
    description_2: str = "",
    image_1_title: str = "",
    image_1_caption: str = "",
    image_2_title: str = "",
    image_2_caption: str = "",
    image_3_title: str = "",
    image_3_caption: str = "",
    image_4_title: str = "",
    image_4_caption: str = "",
    generated_video_svg_url: str | None = None,
    generated_video_mp4_url: str | None = None,
    video_model_used: str | None = None,
    video_title: str = "",
    video_script: str = "",
    video_embed_url: str = "",
    crit_count: int = 3,
    sug_count: int = 2,
) -> list[dict[str, Any]]:
  """Builds Output Asset Variants (4 image ratios + 2 video ads + 4 copy items)."""
  crit_or_aligned = "Critical" if has_critical else "Aligned"
  flags_n = crit_count if has_critical else 0
  sug_n = sug_count if has_critical else 0
  hero_img = generated_image_url or primary_image_url
  alt_img = secondary_image_url or primary_image_url or hero_img
  is_grounded_yt = primary_image_url.startswith("https://i.ytimg.com/vi/")
  photo_model = image_model_used or (
      "YouTube Grounded Product Photo"
      if is_grounded_yt
      else f"{DEFAULT_IMAGEN_MODEL} (Grounded Studio Reference)"
  )
  h2 = (headline_2 or f"Explore {subject_label} Today")[:40]
  d2 = (
      description_2
      or (
          f"Discover high-converting {subject_label} creative built with"
          " Google Creative Asset Studio."
      )
  )[:90]
  v_title = video_title or f"Video 1 — {subject_label} Veo Motion Ad"
  v_script = video_script or (
      f"Scene 1 (0–5s): Studio reveal of {subject_label} on a minimalist plinth"
      f" with {metric_badge} growth card. Scene 2 (5–10s): Dynamic camera orbit"
      " showcasing 4-color brand lighting and product detail. Scene 3"
      f" (10–15s): Full end-card with '{headline[:40]}' CTA and Google G badge."
  )
  v_model = video_model_used or DEFAULT_VEO_VIDEO_MODEL
  return [
      {
          "id": "Image_Horizontal_Variant1",
          "name": "Image_Horizontal_Variant1",
          "title": image_1_title or f"Image 1 — {subject_label} Horizontal",
          "kind": "image",
          "aspect_ratio": "Horizontal",
          "dimensions": "1200×628 (1.91:1)",
          "status": crit_or_aligned,
          "flags_count": flags_n,
          "suggestions_count": sug_n,
          "is_loading": False,
          "subject_label": subject_label,
          "metric_badge": metric_badge,
          "ui_card_metric": metric_badge,
          "image_url": hero_img,
          "generated_image_url": hero_img,
          "image_model_used": photo_model,
          "caption": (
              image_1_caption
              or f"{subject_label} studio plinth · {flags_n} Critical flags"
          ),
          "variant_style": "studio_plinth",
      },
      {
          "id": "Image_Square_Variant1",
          "name": "Image_Square_Variant1",
          "title": image_2_title or f"Image 2 — {subject_label} Square Feed",
          "kind": "image",
          "aspect_ratio": "Square",
          "dimensions": "1200×1200 (1:1)",
          "status": crit_or_aligned,
          "flags_count": flags_n,
          "suggestions_count": sug_n,
          "is_loading": False,
          "subject_label": subject_label,
          "metric_badge": metric_badge,
          "ui_card_metric": metric_badge,
          "image_url": alt_img,
          "generated_image_url": alt_img,
          "image_model_used": photo_model,
          "caption": (
              image_2_caption
              or f"{subject_label} centered square carousel composition"
          ),
          "variant_style": "square_center",
      },
      {
          "id": "Image_Horizontal_Variant3",
          "name": "Image_Horizontal_Variant3",
          "title": image_3_title or f"Image 3 — {subject_label} UI Metric Card",
          "kind": "image",
          "aspect_ratio": "Horizontal",
          "dimensions": "1200×628 (1.91:1)",
          "status": crit_or_aligned,
          "flags_count": flags_n,
          "suggestions_count": sug_n,
          "is_loading": False,
          "subject_label": subject_label,
          "metric_badge": metric_badge,
          "ui_card_metric": metric_badge,
          "image_url": hero_img,
          "generated_image_url": hero_img,
          "image_model_used": photo_model,
          "caption": (
              image_3_caption
              or (
                  f"{subject_label} + {metric_badge} UI metric card ·"
                  f" {flags_n} Critical, {sug_n} Suggestion"
              )
          ),
          "variant_style": "studio_plinth",
      },
      {
          "id": "Image_Vertical_4x5_Variant1",
          "name": "Image_Vertical_4x5_Variant1",
          "title": (
              image_4_title or f"Image 4 — {subject_label} Vertical 4x5 & 9x16"
          ),
          "kind": "image",
          "aspect_ratio": "Vertical 4x5",
          "dimensions": "960×1200 (4:5)",
          "status": "Suggestion" if (has_critical and sug_n > 0) else "Aligned",
          "flags_count": 0,
          "suggestions_count": sug_n,
          "is_loading": False,
          "subject_label": subject_label,
          "metric_badge": metric_badge,
          "ui_card_metric": metric_badge,
          "image_url": alt_img,
          "generated_image_url": alt_img,
          "image_model_used": photo_model,
          "caption": (
              image_4_caption
              or f"{subject_label} vertical mobile portrait safe-zone crop"
          ),
          "variant_style": "vertical_4x5",
      },
      {
          "id": "Video_Horizontal_16x9_Variant1",
          "name": "Video_Horizontal_16x9_Variant1",
          "title": v_title,
          "kind": "video",
          "aspect_ratio": "Horizontal",
          "dimensions": "1920×1080 (16:9 · 15s)",
          "status": crit_or_aligned,
          "flags_count": flags_n,
          "suggestions_count": sug_n,
          "is_loading": False,
          "subject_label": subject_label,
          "metric_badge": metric_badge,
          "ui_card_metric": metric_badge,
          "image_url": generated_video_svg_url or hero_img,
          "generated_image_url": generated_video_svg_url or hero_img,
          "generated_video_svg_url": generated_video_svg_url,
          "generated_video_mp4_url": generated_video_mp4_url,
          "video_embed_url": video_embed_url,
          "video_model_used": v_model,
          "image_model_used": v_model,
          "video_script": v_script,
          "caption": f"Veo 16:9 Motion Ad · {v_script[:95]}...",
      },
      {
          "id": "Video_Vertical_9x16_Variant2",
          "name": "Video_Vertical_9x16_Variant2",
          "title": f"Video 2 — {subject_label} YouTube Shorts (9:16)",
          "kind": "video",
          "aspect_ratio": "Vertical 9x16",
          "dimensions": "1080×1920 (9:16 · 15s)",
          "status": crit_or_aligned,
          "flags_count": flags_n,
          "suggestions_count": sug_n,
          "is_loading": False,
          "subject_label": subject_label,
          "metric_badge": metric_badge,
          "ui_card_metric": metric_badge,
          "image_url": generated_video_svg_url or hero_img,
          "generated_image_url": generated_video_svg_url or hero_img,
          "generated_video_svg_url": generated_video_svg_url,
          "generated_video_mp4_url": generated_video_mp4_url,
          "video_embed_url": video_embed_url,
          "video_model_used": v_model,
          "image_model_used": v_model,
          "video_script": v_script,
          "caption": f"Veo 9:16 Vertical Shorts/Reels · {v_script[:85]}...",
      },
      {
          "id": "Text_Headline_1",
          "name": "Text_Headline_1",
          "title": "Headline 1 (Primary)",
          "kind": "text",
          "aspect_ratio": "Headline (≤40 chars)",
          "dimensions": f"{len(headline[:40])}/40 chars",
          "status": "Aligned",
          "flags_count": 0,
          "text_value": headline[:40],
          "caption": "Primary Gemini-generated headline",
      },
      {
          "id": "Text_Headline_2",
          "name": "Text_Headline_2",
          "title": "Headline 2 (Action)",
          "kind": "text",
          "aspect_ratio": "Headline (≤40 chars)",
          "dimensions": f"{len(h2)}/40 chars",
          "status": "Aligned",
          "flags_count": 0,
          "text_value": h2,
          "caption": "Action-oriented Gemini companion headline",
      },
      {
          "id": "Text_Description_1",
          "name": "Text_Description_1",
          "title": "Description 1 (Primary)",
          "kind": "text",
          "aspect_ratio": "Description (≤90 chars)",
          "dimensions": f"{len(description[:90])}/90 chars",
          "status": "Aligned",
          "flags_count": 0,
          "text_value": description[:90],
          "caption": "Primary Gemini value proposition copy",
      },
      {
          "id": "Text_Description_2",
          "name": "Text_Description_2",
          "title": "Description 2 (Performance)",
          "kind": "text",
          "aspect_ratio": "Description (≤90 chars)",
          "dimensions": f"{len(d2)}/90 chars",
          "status": "Aligned",
          "flags_count": 0,
          "text_value": d2,
          "caption": "Secondary Gemini benefit description",
      },
  ]


def build_asset_studio_macro_payload(
    asset_state: Mapping[str, Any], active_tab_index: int = 0
) -> list[dict[str, Any]]:
  """Builds the 1-node `AssetStudioCanvas` A2UI v1.0 macro payload."""
  variants = asset_state.get("variants", [])
  selected = (
      variants[2] if len(variants) > 2 else (variants[0] if variants else {})
  )
  checks = asset_state.get("compliance_checks", [])
  crit_cnt = sum(1 for c in checks if c.get("status") == "Critical")
  sug_cnt = sum(1 for c in checks if c.get("status") == "Suggestion")
  aln_cnt = sum(1 for c in checks if c.get("status") == "Aligned")

  return [
      {
          "version": A2UI_PROTOCOL_VERSION,
          "createSurface": {
              "surfaceId": "asset-studio-surface",
              "catalogId": COMPOSITE_CATALOG_URL,
          },
      },
      {
          "version": A2UI_PROTOCOL_VERSION,
          "updateComponents": {
              "surfaceId": "asset-studio-surface",
              "components": [{
                  "id": "root",
                  "component": "AssetStudioCanvas",
                  "campaign_name": asset_state.get(
                      "campaign_name", "Demand Gen (single image) (3)"
                  ),
                  "ad_format": asset_state.get(
                      "ad_format", "Demand Gen (single image)"
                  ),
                  "brand_guideline": asset_state.get("brand_guideline", "Ads"),
                  "language": asset_state.get("language", "English (US)"),
                  "headline": asset_state.get(
                      "headline", "Create Impact with Google Ads"
                  ),
                  "description": asset_state.get(
                      "description",
                      "Use Google Ads to help Labubu fans find your product"
                      " in 2027.",
                  ),
                  "selected_variant_name": selected.get(
                      "name", "Image_Horizontal_Variant3"
                  ),
                  "selected_variant_dimensions": selected.get(
                      "dimensions", "1200 x 628"
                  ),
                  "selected_variant_image_url": selected.get(
                      "image_url",
                      "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=900",
                  ),
                  "compliance_summary": (
                      f"{crit_cnt} Critical · {sug_cnt} Suggestion ·"
                      f" {aln_cnt} Aligned"
                  ),
                  "ai_reasoning": asset_state.get("ai_reasoning", ""),
              }],
          },
      },
      {
          "version": A2UI_PROTOCOL_VERSION,
          "updateDataModel": {
              "surfaceId": "asset-studio-surface",
              "value": {
                  "active_tab_index": active_tab_index,
                  "compliance": {
                      "checks": [
                          {
                              "dimension": c["dimension"],
                              "category": c["category"],
                              "status": c["status"],
                              "finding": c["finding"],
                          }
                          for c in checks
                      ]
                  },
                  "versions": {
                      "history": asset_state.get("versions", []),
                  },
              },
          },
      },
  ]


def _extract_asset_studio_subject(prompt: str) -> str | None:
  """Extracts the promoted product or campaign subject from an Asset Studio prompt."""
  cleaned = prompt.strip()
  if not cleaned:
    return None
  lower_p = cleaned.lower()
  if any(kw in lower_p for kw in ("labubu", "pop mart", "blind box")):
    return "Labubu 2027 Launch"
  if any(kw in lower_p for kw in ("shenron", "dragon ball", "lego")):
    return "LEGO Shenron #11390"
  if any(kw in lower_p for kw in ("pixel", "fifa", "world cup")):
    return "Pixel 10 x FIFA 2026"

  patterns = (
      (
          r"\bto promote\s+(.+?)(?:\s+for\s+(?:ads|youtube|google|chrome|"
          r"android|gemini|cloud|pixel|search|shopping)\b|\s+following\b|"
          r"\s+using\b|[.,!?;]|$)"
      ),
      (
          r"\b(?:promote|featuring|showcasing|highlighting|launch(?:ing)?)\s+"
          r"(.+?)(?:\s+for\s+(?:ads|youtube|google)\b|\s+following\b|"
          r"\s+using\b|[.,!?;]|$)"
      ),
      (
          r"\b(?:ads?|assets?|creatives?|campaign|banners?|videos?)\s+for\s+"
          r"(.+?)(?:\s+following\b|\s+using\b|\s+under\b|[.,!?;]|$)"
      ),
      r"\bfor\s+(.+?)(?:\s+following\b|\s+using\b|\s+under\b|[.,!?;]|$)",
  )
  for pat in patterns:
    match = re.search(pat, cleaned, flags=re.IGNORECASE)
    if match:
      candidate = match.group(1).strip(" .,:;!?\"'-")
      candidate = re.sub(
          r"^(?:a|an|the)\s+(?:set of\s+)?(?:new\s+)?",
          "",
          candidate,
          flags=re.I,
      )
      candidate = re.sub(
          r"^(?:demand gen|display|search|performance max|single image|"
          r"responsive)\s+(?:ad|ads|assets?|campaign)\s*(?:for|to promote)?\s*",
          "",
          candidate,
          flags=re.I,
      ).strip(" .,:;!?\"'-")
      if 2 <= len(candidate) <= 60:
        return candidate

  fallback = _extract_custom_subject(cleaned)
  if fallback and not fallback.startswith("__preset_"):
    return fallback
  if 2 <= len(cleaned) <= 60:
    return cleaned.strip(" .,:;!?\"'")
  return None


async def process_asset_studio_prompt(
    prompt: str = (
        "Generate a set of assets for a Demand Gen single image ad to promote"
        " Labubu 2027 Launch for Ads following the Brand Guidelines and using"
        " the selected Templates and References."
    ),
    ad_format: str = "Demand Gen (single image)",
    brand_guideline: str = "Ads",
    language: str = "English (US)",
    templates_selected: Sequence[str] = (),
    references_count: int = 0,
    selected_templates: Sequence[str] | None = None,
    uploaded_references: Sequence[Any] | None = None,
    use_live_gemini: bool = True,
    gemini_model: str | None = None,
    image_model: str | None = None,
    veo_model: str | None = None,
    enable_live_veo: bool = False,
) -> dict[str, Any]:
  """Runs Demo Scenario 2 (`Creative Asset Studio`) through the ADK & A2UI pipeline."""
  if selected_templates is not None:
    templates_selected = list(selected_templates)
  elif not templates_selected:
    templates_selected = [
        "Image_Horizontal",
        "Image_Square",
        "Image_Vertical_4x5",
        "Image_Vertical_9x16",
    ]
  if uploaded_references is not None:
    references_count = len(uploaded_references)

  lower_p = prompt.strip().lower()
  bg_info = GROUNDED_BRAND_GUIDELINES.get(
      brand_guideline, GROUNDED_BRAND_GUIDELINES["Ads"]
  )
  backend_status = get_genai_backend_status()
  live_used = False
  backend_mode = "demo_fallback"
  backend_notice = (
      "Live Gemini toggle is off; using deterministic local studio fallback."
      if not use_live_gemini
      else backend_status["detail"]
  )

  # Default Scenario 2 preset (overridden dynamically for custom prompts).
  subject_label = "Labubu 2027 Launch"
  metric_badge = "+14%"
  campaign_name = f"{ad_format} (3)"
  headline = f"Create Impact with Google {brand_guideline}"
  description = (
      f"Use Google {brand_guideline} to help Labubu fans find your product"
      " in 2027."
  )
  ai_reasoning = (
      "This image showcases the product directly while highlighting campaign"
      " success through a simplified UI metric frame. By following the 'show,"
      " don't tell' principle and relying on a white background with core"
      " brand color accents, it captures attention for Demand Gen campaigns"
      " while staying strictly compliant with brand guidelines and no-face"
      " constraints."
  )
  thought_summary = (
      f"1. GuidelineManager loaded '{brand_guideline}' Product Area guardrails"
      f" ({bg_info['palette']}).\n"
      "2. ImageConceptAgent & GeminiImageAgent synthesized 10 multi-ratio"
      f" '{ad_format}' variants for '{prompt}' ({language}).\n"
      "3. ComplianceReviewAgent evaluated all 12 Brand & Legal"
      " compliance dimensions and compiled the 1-node `AssetStudioCanvas`"
      " A2UI v1.0 macro via `emit_a2ui`."
  )
  model_used = (
      "Local Demo Mode (Deterministic A2UI Macro)"
      if not use_live_gemini
      else "Local Demo Mode (No GEMINI_API_KEY set)"
  )
  primary_image_url = (
      "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=900"
  )
  secondary_image_url = (
      "https://images.unsplash.com/photo-1563089145-599997674d42?w=900"
  )
  extra_source_url = "https://en.wikipedia.org/wiki/Labubu"
  claims_status = "Critical"
  claims_finding = ""
  ads_claims_status = "Critical"
  ads_claims_finding = ""
  ip_status = "Critical"
  ip_finding = ""
  imagery_status = "Suggestion"
  imagery_finding = ""
  fidelity_status = "Suggestion"
  fidelity_finding = ""

  generated_image_url: str | None = None
  image_model_used: str | None = None
  generated_video_svg_url: str | None = None
  generated_video_mp4_url: str | None = None
  video_model_used: str | None = None
  veo_notice = ""
  model_catalog = get_available_model_catalog()
  selected_gemini_model = (gemini_model or "").strip() or model_catalog[
      "defaults"
  ]["gemini"]
  selected_image_model = (image_model or "").strip() or model_catalog[
      "defaults"
  ]["image"]
  selected_veo_model = (veo_model or "").strip() or model_catalog["defaults"][
      "veo"
  ]
  effective_live_veo = bool(
      enable_live_veo or model_catalog["defaults"]["enable_live_veo"]
  )
  video_title = ""
  video_script = ""
  video_embed_url = "https://www.youtube.com/embed/bTqVqk7FSmY?rel=0"
  live_compliance_checks: list[dict[str, str]] | None = None
  headline_2 = ""
  description_2 = ""
  image_1_title = ""
  image_1_caption = ""
  image_2_title = ""
  image_2_caption = ""
  image_3_title = ""
  image_3_caption = ""
  image_4_title = ""
  image_4_caption = ""

  extracted_subject = _extract_asset_studio_subject(prompt)
  if extracted_subject == "LEGO Shenron #11390":
    subject_label = "LEGO Shenron #11390"
    metric_badge = "+38%"
    headline = f"Summon Iconic Builds with Google {brand_guideline}"
    description = (
        "Reach adult LEGO & anime collectors with high-intent Demand Gen"
        " showcase campaigns."
    )
    primary_image_url = (
        "https://images.unsplash.com/photo-1558679908-541bcf1249ff?w=900"
    )
    secondary_image_url = primary_image_url
    extra_source_url = "https://www.lego.com/en-us/aboutus/news/2026/september/lego-icons-dragon-ball-shenron-goku-set"
  elif extracted_subject == "Pixel 10 x FIFA 2026":
    subject_label = "Pixel 10 x FIFA 2026"
    metric_badge = "+24%"
    headline = "Every Pitch Moment in AI Night Sight"
    description = (
        "Capture the 2026 FIFA World Cup with Google Pixel 10 Pro and official"
        f" {brand_guideline} creative."
    )
    primary_image_url = (
        "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?w=900"
    )
    secondary_image_url = primary_image_url
    extra_source_url = (
        "https://blog.google/products/pixel/google-pixel-fifa-world-cup-2026/"
    )
    ip_status = "Aligned"
    ip_finding = (
        "Official Google Pixel x FIFA World Cup 2026 global sponsor rights"
        " verified."
    )
  elif extracted_subject and extracted_subject != "Labubu 2027 Launch":
    subject_label = extracted_subject
    metric_badge = "+22%"
    campaign_name = f"{subject_label} — {ad_format}"
    headline = f"Discover {subject_label}"[:40]
    headline_2 = f"{subject_label} on Google {brand_guideline}"[:40]
    description = (
        f"Promote {subject_label} with high-contrast {ad_format} creative"
        f" aligned to Google {brand_guideline} guidelines."
    )[:90]
    description_2 = (
        f"Multi-ratio {language} assets tailored for {subject_label} across"
        " feed and short-form placements."
    )[:90]
    image_1_title = f"{subject_label} — Studio Hero (1.91:1)"
    image_1_caption = (
        f"Clean minimalist plinth showcasing {subject_label} under"
        f" {brand_guideline} brand palette."
    )
    image_2_title = f"{subject_label} — Square Feed Card (1:1)"
    image_2_caption = (
        f"Balanced square crop highlighting {subject_label} detail and CTA"
        " hierarchy."
    )
    image_3_title = f"{subject_label} — UI Metric Card (1.91:1)"
    image_3_caption = (
        f"Demand Gen visual pairing {subject_label} with a {metric_badge}"
        " performance callout for compliance review."
    )
    image_4_title = f"{subject_label} — Vertical Shorts Cut (9:16)"
    image_4_caption = (
        f"Full-screen mobile creative framing {subject_label} inside safe"
        " margins."
    )
    video_title = f"{subject_label} — 15s Motion Storyboard"
    video_script = (
        f"Scene 1: Studio plinth reveal of {subject_label}. Scene 2: Close-up"
        f" product craft with {brand_guideline} palette accents. Scene 3:"
        f" Call-to-action end-card in {language}."
    )
    ai_reasoning = (
        f"Generated tailored {ad_format} multi-ratio assets for"
        f" '{subject_label}' following Google {brand_guideline} Brand"
        f" Guidelines ({bg_info['palette']}) and safe-zone constraints."
    )
    slug = urllib.parse.quote(subject_label.replace(" ", "_"))
    extra_source_url = f"https://en.wikipedia.org/wiki/{slug}"

  if use_live_gemini:
    live_res = await generate_asset_studio_with_gemini(
        prompt=prompt,
        ad_format=ad_format,
        brand_guideline=brand_guideline,
        language=language,
        gemini_model=selected_gemini_model,
        image_model=selected_image_model,
        veo_model=selected_veo_model,
        enable_live_veo=effective_live_veo,
    )
    if live_res and isinstance(live_res.get("llm_fields"), dict):
      lf = live_res["llm_fields"]
      live_used = True
      backend_mode = "live_gemini"
      backend_notice = backend_status["detail"]
      model_used = live_res.get("model_used", model_used)
      generated_image_url = live_res.get("generated_image_url")
      secondary_image_url = (
          live_res.get("secondary_image_url") or secondary_image_url
      )
      image_model_used = live_res.get("image_model_used")
      generated_video_svg_url = live_res.get("generated_video_svg_url")
      generated_video_mp4_url = live_res.get("generated_video_mp4_url")
      video_model_used = live_res.get("video_model_used")
      veo_notice = str(live_res.get("veo_notice") or "")
      live_compliance_checks = live_res.get("live_compliance_checks")
      campaign_name = str(lf.get("campaign_name") or campaign_name)
      subject_label = str(lf.get("subject_label") or subject_label)
      metric_badge = str(lf.get("metric_badge") or metric_badge)
      headline = str(lf.get("headline") or headline)
      headline_2 = str(lf.get("headline_2") or headline_2)
      description = str(lf.get("description") or description)
      description_2 = str(lf.get("description_2") or description_2)
      video_title = str(lf.get("video_title") or video_title)
      video_script = str(lf.get("video_script") or video_script)
      image_1_title = str(lf.get("image_1_title") or image_1_title)
      image_1_caption = str(lf.get("image_1_caption") or image_1_caption)
      image_2_title = str(lf.get("image_2_title") or image_2_title)
      image_2_caption = str(lf.get("image_2_caption") or image_2_caption)
      image_3_title = str(lf.get("image_3_title") or image_3_title)
      image_3_caption = str(lf.get("image_3_caption") or image_3_caption)
      image_4_title = str(lf.get("image_4_title") or image_4_title)
      image_4_caption = str(lf.get("image_4_caption") or image_4_caption)
      ai_reasoning = str(lf.get("ai_reasoning") or ai_reasoning)
      thought_summary = str(lf.get("thought_summary") or thought_summary)
      claims_status = str(lf.get("claims_check_status") or claims_status)
      claims_finding = str(lf.get("claims_check_finding") or "")
      ads_claims_status = str(lf.get("ads_claims_status") or ads_claims_status)
      ads_claims_finding = str(lf.get("ads_claims_finding") or "")
      ip_status = str(lf.get("ip_likeness_status") or ip_status)
      ip_finding = str(lf.get("ip_likeness_finding") or "")
      imagery_status = str(lf.get("imagery_status") or imagery_status)
      imagery_finding = str(lf.get("imagery_finding") or "")
      fidelity_status = str(
          lf.get("product_fidelity_status") or fidelity_status
      )
      fidelity_finding = str(lf.get("product_fidelity_finding") or "")

      grounded = live_res.get("grounded_resources") or {}
      yt_vids = grounded.get("youtube_videos") or []
      web_arts = grounded.get("web_articles") or []
      if yt_vids:
        if "labubu" not in lower_p:
          primary_image_url = yt_vids[0].get("thumbnail_url", primary_image_url)
          if len(yt_vids) > 1:
            secondary_image_url = yt_vids[1].get(
                "thumbnail_url", primary_image_url
            )
          else:
            secondary_image_url = primary_image_url
        vid_id = str(yt_vids[0].get("video_id") or "").strip()
        if vid_id:
          video_embed_url = f"https://www.youtube.com/embed/{vid_id}?rel=0"
      if web_arts:
        extra_source_url = web_arts[0].get("url", extra_source_url)
      elif yt_vids:
        extra_source_url = yt_vids[0].get("url", extra_source_url)
    elif live_res and live_res.get("error"):
      backend_mode = "live_gemini_error"
      backend_notice = (
          f"Live Gemini/Imagen call failed ({live_res['error']}); fell back to"
          " local studio assets."
      )
      model_used = "Local Demo Fallback (Live Gemini Error)"

  if not generated_video_svg_url:
    vid_init = await generate_live_video_with_veo(
        prompt=subject_label,
        brand_guideline=brand_guideline,
        hero_image_url=primary_image_url,
        use_live_gemini=False,
    )
    generated_video_svg_url = vid_init.get("animated_svg_url")
    video_model_used = vid_init.get("video_model_used")

  # Also ground with cached YouTube/Web resources if not already overridden
  grounded_cached = _GROUNDED_TREND_CACHE.get("labubu")
  if (
      grounded_cached
      and extra_source_url == "https://en.wikipedia.org/wiki/Labubu"
  ):
    web_arts = grounded_cached.get("web_articles") or []
    if web_arts:
      extra_source_url = web_arts[0].get("url", extra_source_url)

  checks = _build_12_compliance_checks(
      brand_guideline=brand_guideline,
      language=language,
      subject_label=subject_label,
      metric_badge=metric_badge,
      claims_status=claims_status,
      claims_finding=claims_finding,
      ads_claims_status=ads_claims_status,
      ads_claims_finding=ads_claims_finding,
      ip_status=ip_status,
      ip_finding=ip_finding,
      imagery_status=imagery_status,
      imagery_finding=imagery_finding,
      fidelity_status=fidelity_status,
      fidelity_finding=fidelity_finding,
      extra_source_url=extra_source_url,
      live_compliance_checks=live_compliance_checks,
  )
  crit_count = sum(1 for c in checks if c["status"] == "Critical")
  sug_count = sum(1 for c in checks if c["status"] == "Suggestion")
  aligned_count = sum(1 for c in checks if c["status"] == "Aligned")
  variants = _build_variants_for_subject(
      subject_label=subject_label,
      metric_badge=metric_badge,
      primary_image_url=primary_image_url,
      headline=headline,
      description=description,
      has_critical=(crit_count > 0),
      generated_image_url=generated_image_url,
      secondary_image_url=secondary_image_url,
      image_model_used=image_model_used,
      headline_2=headline_2,
      description_2=description_2,
      image_1_title=image_1_title,
      image_1_caption=image_1_caption,
      image_2_title=image_2_title,
      image_2_caption=image_2_caption,
      image_3_title=image_3_title,
      image_3_caption=image_3_caption,
      image_4_title=image_4_title,
      image_4_caption=image_4_caption,
      generated_video_svg_url=generated_video_svg_url,
      generated_video_mp4_url=generated_video_mp4_url,
      video_model_used=video_model_used,
      video_title=video_title,
      video_script=video_script,
      video_embed_url=video_embed_url,
      crit_count=crit_count,
      sug_count=sug_count,
  )

  versions_list = [{
      "version_id": "v1.0",
      "label": "v1.0 — Initial AI Studio Generation",
      "flags": f"{crit_count} Flags",
      "flags_badge": f"{crit_count} Critical · {sug_count} Suggestion",
      "timestamp": "Nov 17, 9:20AM",
      "state": "Active",
      "author": "Creative Asset Studio (AssetGenerator)",
      "source": "Creative Asset Studio (AssetGenerator)",
      "notes": (
          f"Generated 10 multi-format '{ad_format}' variants for"
          f" {subject_label} ({language}) under {brand_guideline} Brand"
          " Guidelines. ComplianceReviewAgent identified"
          f" {crit_count} Critical flags, {sug_count} Suggestions, and"
          f" {aligned_count} Aligned checks."
      ),
  }]

  ad_formats_catalog = [
      {
          "name": fmt_name,
          "ratios": "1.91:1, 1:1, 4:5, 9:16",
          "headline_max": 40,
          "description_max": 90,
      }
      for fmt_name in AD_FORMAT_SCHEMAS
  ]
  brand_guidelines_catalog = [
      {
          "name": k,
          "palette": v["palette"],
          "policy_title": f"Google {k} Brand & Advertising Policy",
          "policy_url": v["url"],
      }
      for k, v in GROUNDED_BRAND_GUIDELINES.items()
  ]
  format_spec = {
      "name": ad_format,
      "ratios": "1.91:1, 1:1, 4:5, 9:16",
      "headline_max": 40,
      "description_max": 90,
  }
  brand_spec = {
      "name": brand_guideline,
      "palette": bg_info["palette"],
      "policy_title": f"Google {brand_guideline} Brand & Advertising Policy",
      "policy_url": bg_info["url"],
  }
  details_obj = {
      "name": "Image 3 — Horizontal UI Card",
      "dimensions": "1200 × 628 px (1.91:1 Horizontal)",
      "created": "Nov 17, 2026, 9:20 AM",
      "files": (
          f"PNG · 1.4 MB (SynthID Watermarked) · {references_count}"
          " reference(s)"
      ),
      "brand_guideline": brand_guideline,
      "brand_guideline_title": (
          f"Google {brand_guideline} Brand & Advertising Policy"
      ),
      "brand_guideline_url": bg_info["url"],
      "templates": (
          ", ".join(templates_selected) if templates_selected else "No upload"
      ),
      "language": language,
      "reasoning": ai_reasoning,
  }

  asset_state: dict[str, Any] = {
      "prompt": prompt,
      "campaign_name": campaign_name,
      "subject_label": subject_label,
      "metric_badge": metric_badge,
      "ad_format": ad_format,
      "brand_guideline": brand_guideline,
      "brand_guideline_info": bg_info,
      "language": language,
      "templates_selected": list(templates_selected),
      "references_count": references_count,
      "headline": headline,
      "description": description,
      "ai_reasoning": ai_reasoning,
      "thought_summary": thought_summary,
      "model_used": model_used,
      "created_date": "Nov 17, 2026",
      "files_status": (
          f"{references_count} reference file(s)"
          if references_count > 0
          else "No upload"
      ),
      "templates_status": (
          ", ".join(templates_selected) if templates_selected else "No upload"
      ),
      "variants": variants,
      "compliance_checks": checks,
      "versions": versions_list,
      "drafts": copy.deepcopy(SCENARIO_2_DRAFTS),
      "ad_format_options": list(AD_FORMAT_SCHEMAS),
      "brand_guideline_options": list(GROUNDED_BRAND_GUIDELINES.keys()),
      "supported_languages": list(SUPPORTED_82_LANGUAGES),
  }

  macro_payload = build_asset_studio_macro_payload(asset_state, 0)
  emitted_surface = emit_a2ui(a2ui_json=macro_payload)
  expanded_payload = emitted_surface["transport_payload"]
  expanded_components = expanded_payload[1]["updateComponents"]["components"]

  return {
      "asset_studio": asset_state,
      "subject": subject_label,
      "prompt": prompt,
      "ad_format": ad_format,
      "brand_guideline": brand_guideline,
      "language": language,
      "reply": (
          f"Generated 10 multi-format '{ad_format}' variants for"
          f" {subject_label} ({language}) following {brand_guideline} Brand"
          f" Guidelines ({bg_info['palette']}). ComplianceReviewAgent"
          f" audited 12 grounded compliance checks ({crit_count} Critical,"
          f" {sug_count} Suggestion, {aligned_count} Aligned)."
      ),
      "compliance_score": (
          f"{aligned_count}/12 Aligned · {crit_count} Critical · {sug_count}"
          " Suggestion"
      ),
      "format_spec": format_spec,
      "brand_spec": brand_spec,
      "ad_formats": ad_formats_catalog,
      "brand_guidelines": brand_guidelines_catalog,
      "supported_languages": list(SUPPORTED_82_LANGUAGES),
      "drafts": copy.deepcopy(SCENARIO_2_DRAFTS),
      "variants": variants,
      "compliance_checks": checks,
      "versions": versions_list,
      "details": details_obj,
      "active_macro": "AssetStudioCanvas",
      "model_used": model_used,
      "backend_mode": backend_mode,
      "backend_notice": backend_notice,
      "veo_notice": veo_notice,
      "live_gemini_configured": bool(backend_status["configured"]),
      "live_gemini_used": live_used,
      "model_catalog": model_catalog,
      "selected_models": {
          "gemini": selected_gemini_model,
          "image": selected_image_model,
          "veo": selected_veo_model,
          "enable_live_veo": effective_live_veo,
      },
      "thought_summary": thought_summary,
      "subagent": (
          "MarketingOrchestrator -> CreativeAgent (ImageConceptAgent +"
          " GeminiImageAgent + ComplianceReviewAgent)"
      ),
      "macro_payload": macro_payload,
      "expanded_payload": expanded_payload,
      "expanded_count": len(expanded_components),
  }


# ---------------------------------------------------------------------------
# Interactive HTML / JS Frontend (Scenario 1 + 6-Tab Campaign Studio)
# ---------------------------------------------------------------------------
HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Campaign Studio & Creative Asset Studio — A2UI v1.0 Macro Demo</title>
  <link href="https://fonts.googleapis.com/css2?family=Google+Sans:wght@400;500;700&family=Roboto+Mono:wght@400;500&display=swap" rel="stylesheet">
  <link href="https://fonts.googleapis.com/icon?family=Material+Icons+Outlined" rel="stylesheet">
  <style>
    :root {
      --bg: #f8fafd;
      --surface: #ffffff;
      --primary: #1a73e8;
      --primary-dark: #0b57d0;
      --primary-light: #e8f0fe;
      --text: #1f1f1f;
      --muted: #5f6368;
      --border: #dadce0;
      --green-bg: #e6f4ea;
      --green-text: #137333;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: 'Google Sans', system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      display: flex;
      height: 100vh;
      overflow: hidden;
    }
    /* Left App Navigation Rail (Matches Campaign Studio) */
    .nav-rail {
      width: 56px;
      background: #fff;
      border-right: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      align-items: center;
      padding: 14px 0;
      gap: 14px;
      z-index: 20;
    }
    .nav-icon {
      width: 38px;
      height: 38px;
      border-radius: 12px;
      display: flex;
      align-items: center;
      justify-content: center;
      color: var(--muted);
      cursor: pointer;
      transition: background 0.15s;
    }
    .nav-icon:hover { background: #f1f3f4; }
    .nav-icon.active {
      background: var(--primary-light);
      color: var(--primary-dark);
    }
    /* Main Workspace Container */
    .workspace-root {
      flex: 1;
      display: flex;
      flex-direction: column;
      height: 100vh;
      overflow: hidden;
    }
    /* Top Scenario Guide Bar */
    .demo-banner {
      background: #fff;
      border-bottom: 1px solid var(--border);
      padding: 8px 20px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      font-size: 12.5px;
    }
    .step-pills {
      display: flex;
      align-items: center;
      gap: 6px;
      flex-wrap: wrap;
    }
    .step-pill {
      border: 1px solid var(--border);
      background: #fff;
      color: var(--text);
      padding: 5px 11px;
      border-radius: 99px;
      font-size: 12px;
      font-weight: 500;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 5px;
      transition: all 0.15s;
    }
    .step-pill:hover { background: #f1f3f4; }
    .step-pill.active {
      background: var(--primary-dark);
      color: #fff;
      border-color: var(--primary-dark);
    }
    /* Step 1: Full-Screen Explore Trends View */
    .explore-view {
      flex: 1;
      overflow-y: auto;
      padding: 28px 42px 120px 42px;
      max-width: 1360px;
      width: 100%;
      margin: 0 auto;
    }
    .explore-header h1 {
      font-size: 28px;
      font-weight: 400;
      margin: 0 0 18px 0;
    }
    .filter-bar {
      display: flex;
      align-items: center;
      gap: 10px;
      margin-bottom: 22px;
      flex-wrap: wrap;
    }
    .filter-select {
      appearance: none;
      background: #f1f3f4;
      border: 1px solid transparent;
      border-radius: 99px;
      padding: 8px 16px;
      font-family: inherit;
      font-size: 13px;
      font-weight: 500;
      color: var(--text);
      cursor: pointer;
    }
    .filter-select:hover { background: #e8eaed; }
    .trends-grid-header {
      display: flex;
      justify-content: space-between;
      color: var(--muted);
      font-size: 12.5px;
      font-weight: 500;
      margin-bottom: 10px;
      padding: 0 6px;
    }
    .trends-grid {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 14px;
    }
    .trend-row-card {
      background: #fff;
      border: 1px solid #edf0f2;
      border-radius: 16px;
      padding: 14px 18px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      cursor: pointer;
      transition: all 0.16s;
      box-shadow: 0 1px 3px rgba(0,0,0,0.02);
    }
    .trend-row-card:hover {
      border-color: #a8c7fa;
      box-shadow: 0 4px 12px rgba(26,115,232,0.1);
      transform: translateY(-1px);
    }
    .trend-row-card.featured {
      border: 1.5px solid #a8c7fa;
      background: #fbfdff;
    }
    .trend-thumb {
      width: 68px;
      height: 68px;
      border-radius: 12px;
      object-fit: cover;
      flex-shrink: 0;
    }
    .trend-info {
      flex: 1;
      min-width: 0;
    }
    .trend-info h3 {
      margin: 0 0 4px 0;
      font-size: 15px;
      font-weight: 500;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .trend-info p {
      margin: 0 0 8px 0;
      font-size: 12.5px;
      color: var(--muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .tag-row {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
    }
    .cat-tag {
      background: #f1f3f4;
      color: #3c4043;
      font-size: 11px;
      font-weight: 500;
      padding: 3px 9px;
      border-radius: 99px;
      display: inline-flex;
      align-items: center;
      gap: 3px;
    }
    .floating-chat-bar {
      position: fixed;
      bottom: 18px;
      left: 50%;
      transform: translateX(-46%);
      width: 620px;
      max-width: 90vw;
      background: #fff;
      border: 1px solid var(--border);
      border-radius: 28px;
      padding: 8px 14px 6px 18px;
      box-shadow: 0 4px 18px rgba(0,0,0,0.08);
      z-index: 30;
    }
    /* Steps 2-5: 50/50 Split-Screen View */
    .split-view {
      flex: 1;
      display: none;
      height: calc(100vh - 45px);
      overflow: hidden;
    }
    .left-chat-pane {
      width: 44%;
      min-width: 390px;
      background: #fff;
      border-right: 1px solid var(--border);
      display: flex;
      flex-direction: column;
      height: 100%;
    }
    .right-canvas-pane {
      flex: 1;
      background: var(--bg);
      display: flex;
      flex-direction: column;
      height: 100%;
      overflow: hidden;
      padding: 16px 22px;
    }
    .canvas-card-shell {
      background: #fff;
      border: 1px solid var(--border);
      border-radius: 20px;
      flex: 1;
      display: flex;
      flex-direction: column;
      overflow: hidden;
      box-shadow: 0 2px 8px rgba(0,0,0,0.04);
    }
    .canvas-header {
      padding: 16px 24px 10px 24px;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }
    .save-btn {
      background: #a8c7fa;
      color: #041e49;
      border: none;
      padding: 8px 18px;
      border-radius: 99px;
      font-size: 13px;
      font-weight: 500;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      transition: all 0.15s;
    }
    .save-btn:hover { background: #8ab4f8; }
    .save-btn.saved {
      background: var(--green-bg);
      color: var(--green-text);
    }
    .pill-tabs-container {
      padding: 4px 24px 14px 24px;
      border-bottom: 1px solid #f1f3f4;
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 10px;
    }
    .pill-tab-bar {
      background: #f0f4f9;
      padding: 4px;
      border-radius: 99px;
      display: inline-flex;
      gap: 4px;
    }
    .pill-tab {
      border: none;
      background: transparent;
      padding: 6px 18px;
      border-radius: 99px;
      font-family: inherit;
      font-size: 13px;
      font-weight: 500;
      color: var(--muted);
      cursor: pointer;
    }
    .pill-tab.active {
      background: #fff;
      color: var(--text);
      box-shadow: 0 1px 3px rgba(0,0,0,0.1);
    }
    .canvas-scroll-body {
      flex: 1;
      overflow-y: auto;
      padding: 20px 26px 32px 26px;
    }
    /* Top YouTube Video Cards in About Tab */
    .yt-top-row {
      display: grid;
      grid-template-columns: repeat(2, 300px);
      gap: 14px;
      margin-bottom: 22px;
    }
    .yt-card {
      background: #f8fafd;
      border: 1px solid #edf0f2;
      border-radius: 16px;
      padding: 14px;
      cursor: pointer;
      transition: all 0.15s;
    }
    .yt-card:hover {
      border-color: #a8c7fa;
      box-shadow: 0 3px 10px rgba(0,0,0,0.06);
    }
    .yt-card-body {
      display: flex;
      gap: 12px;
      align-items: flex-start;
      justify-content: space-between;
      margin: 10px 0;
    }
    .yt-thumb-wrap {
      position: relative;
      width: 74px;
      height: 74px;
      border-radius: 12px;
      overflow: hidden;
      flex-shrink: 0;
    }
    .yt-thumb-wrap img {
      width: 100%;
      height: 100%;
      object-fit: cover;
    }
    .play-overlay {
      position: absolute;
      inset: 0;
      background: rgba(0,0,0,0.32);
      display: flex;
      align-items: center;
      justify-content: center;
      color: #fff;
    }
    /* Inline Source Citation Chip */
    .source-chip {
      display: inline-flex;
      align-items: center;
      gap: 4px;
      background: #f1f3f4;
      color: #3c4043;
      font-size: 11.5px;
      font-weight: 500;
      padding: 2px 9px;
      border-radius: 99px;
      margin-left: 6px;
      cursor: pointer;
      vertical-align: middle;
      border: 1px solid transparent;
    }
    .source-chip:hover {
      background: #e8f0fe;
      border-color: #a8c7fa;
      color: var(--primary-dark);
    }
    .artifact-section h2 {
      font-size: 20px;
      font-weight: 500;
      margin: 22px 0 8px 0;
    }
    .artifact-section p {
      font-size: 14px;
      line-height: 1.6;
      color: #1f1f1f;
      margin: 0 0 12px 0;
    }
    /* Sources Accordion Drawer (Step 3) */
    .sources-drawer {
      margin-top: 24px;
      border-top: 1px solid #edf0f2;
      padding-top: 16px;
    }
    .sources-toggle-btn {
      background: #f0f4f9;
      border: none;
      padding: 7px 14px;
      border-radius: 99px;
      font-size: 12.5px;
      font-weight: 500;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 6px;
      color: var(--text);
    }
    .sources-list {
      margin-top: 12px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .source-row {
      display: flex;
      align-items: center;
      gap: 10px;
      font-size: 13px;
      color: #1f1f1f;
      text-decoration: none;
      padding: 6px 8px;
      border-radius: 8px;
    }
    .source-row:hover {
      background: #f8fafd;
      text-decoration: underline;
    }
    .pub-badge {
      width: 20px;
      height: 20px;
      border-radius: 4px;
      color: #fff;
      font-size: 9.5px;
      font-weight: 700;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      flex-shrink: 0;
    }
    /* Engagement Tab: 30-Day Chart + 40 Social Posts Grid (Step 4) */
    .chart-box {
      background: #f0f4f9;
      border-radius: 16px;
      padding: 18px 22px;
      margin-bottom: 26px;
    }
    .platform-Filter-row {
      display: flex;
      gap: 8px;
      margin: 12px 0 18px 0;
    }
    .plat-pill {
      border: 1px solid var(--border);
      background: #fff;
      padding: 6px 14px;
      border-radius: 99px;
      font-size: 12.5px;
      font-weight: 500;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      gap: 5px;
    }
    .plat-pill.active {
      background: #d3e3fd;
      border-color: #d3e3fd;
      color: #041e49;
    }
    .social-posts-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(215px, 1fr));
      gap: 14px;
    }
    .post-card {
      background: #f8fafd;
      border: 1px solid #edf0f2;
      border-radius: 16px;
      padding: 14px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      transition: all 0.15s;
    }
    .post-card:hover {
      border-color: #a8c7fa;
      box-shadow: 0 4px 12px rgba(0,0,0,0.06);
    }
    .comment-btn {
      background: transparent;
      border: none;
      color: var(--muted);
      cursor: pointer;
      padding: 4px;
      border-radius: 50%;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }
    .comment-btn:hover {
      background: #e8f0fe;
      color: var(--primary-dark);
    }
    pre.code-box {
      background: #1e1f22;
      color: #e3e3e3;
      padding: 16px;
      border-radius: 12px;
      font-family: 'Roboto Mono', monospace;
      font-size: 12px;
      overflow-x: auto;
      max-height: 520px;
      line-height: 1.45;
    }
    /* Modal for Comment Analysis */
    .modal-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(0,0,0,0.45);
      display: none;
      align-items: center;
      justify-content: center;
      z-index: 100;
    }
    .modal-card {
      background: #fff;
      border-radius: 18px;
      width: 480px;
      max-width: 92vw;
      padding: 22px 24px;
      box-shadow: 0 10px 30px rgba(0,0,0,0.2);
    }
  </style>
</head>
<body>
  <!-- Left Campaign Studio Navigation Rail -->
  <div class="nav-rail">
    <div class="nav-icon" title="Campaign Studio Welcome Hub" onclick="showStep5AssetStudio('welcome')">
      <span class="material-icons-outlined">home</span>
    </div>
    <div class="nav-icon" title="Creative Asset Studio Drafts & Context Library" onclick="showStep5AssetStudio('drafts')">
      <span class="material-icons-outlined">folder_open</span>
    </div>
    <div class="nav-icon active" id="navExplore" title="Explore trends (Demo Scenario 1)" onclick="showStep1Explore()">
      <span class="material-icons-outlined">query_stats</span>
    </div>
    <div class="nav-icon" id="navChat" title="Trends Agent Split-View" onclick="triggerShenronDeepDive()">
      <span class="material-icons-outlined">chat_bubble_outline</span>
    </div>
    <div class="nav-icon" id="navStudio" title="Demo Scenario 2: Creative Asset Studio (Create & Review Assets)" onclick="showStep5AssetStudio()">
      <span class="material-icons-outlined">palette</span>
    </div>
  </div>

  <div class="workspace-root">
    <!-- Top Interactive Demo Walkthrough Bar -->
    <div class="demo-banner">
      <div class="step-pills">
        <span style="font-weight:700;color:var(--primary-dark);margin-right:4px;">Demo Walkthrough:</span>
        <button class="step-pill active" id="stepBtn1" onclick="showStep1Explore()">
          1. Explore Trends Dashboard
        </button>
        <button class="step-pill" id="stepBtn2" onclick="goToScenarioStep(2)">
          2. Deep-Dive "About" Tab
        </button>
        <button class="step-pill" id="stepBtn3" onclick="goToScenarioStep(3)">
          3. Grounded Sources (^6)
        </button>
        <button class="step-pill" id="stepBtn4" onclick="goToScenarioStep(4)">
          4. Engagement & 40 Posts
        </button>
        <button class="step-pill" id="stepBtn5" onclick="showStep5AssetStudio()">
          5. Scenario 2: Creative Asset Studio
        </button>
        <button class="step-pill" id="stepBtnMacro" onclick="switchCanvasMode('macro')">
          Inspect @macro vs. Wire JSON
        </button>
      </div>
      <div style="display:flex;align-items:center;gap:10px;">
        <span id="backendStatusBadge" title="Export GEMINI_API_KEY or GOOGLE_CLOUD_PROJECT before starting interactive_demo.py to enable live Gemini 2.5 & Imagen 3." style="font-size:11.5px;background:#fef7e0;color:#b06000;border:1px solid #fde293;padding:4px 10px;border-radius:99px;font-weight:600;">
          ● Checking backend...
        </span>
        <span id="savedContextBadge" style="font-size:11.5px;background:#f1f3f4;padding:4px 10px;border-radius:99px;font-weight:500;">
          Context Library: 0 Saved
        </span>
        <span style="font-size:11.5px;color:var(--green-text);font-weight:600;">
          ● A2UI emit_a2ui Ready
        </span>
      </div>
    </div>

    <!-- STEP 1 VIEW: Full-Screen "Explore trends" Landing Page -->
    <div class="explore-view" id="exploreView">
      <div class="explore-header">
        <h1>Explore trends</h1>
      </div>

      <div class="filter-bar">
        <select class="filter-select" id="filterRegion" onchange="renderExploreTrendsGrid()">
          <option value="All">Region ▾</option>
          <option value="Global">Global</option>
          <option value="United States">United States</option>
          <option value="North America">North America</option>
          <option value="LATAM">LATAM</option>
          <option value="APAC">APAC</option>
        </select>
        <select class="filter-select" id="filterAudience" onchange="renderExploreTrendsGrid()">
          <option value="All">Audience ▾</option>
          <option value="AFOLs & Anime Collectors (18+)">AFOLs & Anime Collectors (18+)</option>
          <option value="GenZ">GenZ</option>
          <option value="Millennials">Millennials</option>
          <option value="Creators">Creators</option>
          <option value="Developers">Developers</option>
        </select>
        <select class="filter-select" id="filterProduct" onchange="renderExploreTrendsGrid()">
          <option value="All">Product ▾</option>
          <option value="LEGO Icons">LEGO Icons</option>
          <option value="YouTube Shorts">YouTube Shorts</option>
          <option value="Google Search">Google Search</option>
          <option value="Google Cloud">Google Cloud</option>
        </select>
        <select class="filter-select" id="filterCategory" onchange="renderExploreTrendsGrid()">
          <option value="All">Categories ▾</option>
          <option value="Launch">⚡ Launch</option>
          <option value="News-based">⚡ News-based</option>
          <option value="Sound">⚡ Sound</option>
          <option value="Meme / slang">Meme / slang</option>
          <option value="Text hook">⚡ Text hook</option>
        </select>
        <span style="font-size:12px;color:var(--muted);margin-left:8px;">
          Click any trend card below (e.g., <strong>Lego Dragon Ball Shenron Set</strong>) or prompt the Trends Agent at the bottom:
        </span>
      </div>

      <div class="trends-grid-header">
        <span>Trends</span>
        <span>Behavior over last 30 days</span>
      </div>

      <div class="trends-grid" id="exploreTrendsGrid"></div>

      <!-- Bottom Pinned Chat Window (Matches Screenshot 1 + Supports Any Prompt via Gemini) -->
      <div class="floating-chat-bar">
        <div style="margin-bottom:6px;display:flex;align-items:center;gap:5px;flex-wrap:wrap;">
          <span style="font-size:11px;color:var(--muted);">Try any trend:</span>
          <button type="button" class="step-pill" style="font-size:11px;padding:3px 9px;background:#e8f0fe;border-color:#a8c7fa;color:#0b57d0;" onclick="sendAgentTurn('Analyze the Nintendo Switch 2 reveal trend', null)">
            Nintendo Switch 2 Reveal
          </button>
          <button type="button" class="step-pill" style="font-size:11px;padding:3px 9px;" onclick="sendAgentTurn('Tell me about the Stanley Quencher Winter Drop trend', null)">
            Stanley Quencher Drop
          </button>
          <button type="button" class="step-pill" style="font-size:11px;padding:3px 9px;" onclick="sendAgentTurn('Explore AI Smart Glasses creator trends', null)">
            AI Smart Glasses
          </button>
          <button type="button" class="step-pill" style="font-size:11px;padding:3px 9px;" onclick="sendAgentTurn('Tell me more about the trend Labubu Blind Box Keychains', null)">
            Labubu Blind Boxes
          </button>
          <button type="button" class="step-pill" style="font-size:11px;padding:3px 9px;" onclick="triggerShenronDeepDive()">
            Lego Dragon Ball Shenron Set
          </button>
        </div>
        <form onsubmit="handleExplorePromptSubmit(event)" style="display:flex;align-items:center;gap:8px;">
          <span class="material-icons-outlined" style="color:var(--muted);font-size:20px;">add</span>
          <input
            type="text"
            id="explorePromptInput"
            placeholder="Type any trend, product, or campaign prompt to query the Gemini agent (e.g., K-Beauty Glass Skin, Formula 1 Las Vegas GP)..."
            value=""
            style="flex:1;border:none;outline:none;font-family:inherit;font-size:13.5px;"
          />
          <button type="submit" id="exploreSendBtn" style="width:32px;height:32px;border-radius:50%;border:none;background:#1a73e8;color:#fff;cursor:pointer;display:flex;align-items:center;justify-content:center;">
            <span class="material-icons-outlined" style="font-size:17px;">arrow_upward</span>
          </button>
        </form>
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;font-size:10.5px;color:var(--muted);margin-top:6px;padding:0 4px;">
          <div style="display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;color:#0b57d0;font-weight:500;">
              <input type="checkbox" id="liveGeminiToggleExplore" checked onchange="document.getElementById('liveGeminiToggle').checked = this.checked;" />
              Live Gemini Backend
            </label>
            <select id="exploreGeminiModelSelect" onchange="handleModelSelectChange('gemini', this)" title="Select Gemini model (latest 3.x / 2.5 or custom model ID)" style="border:1px solid #d3e3fd;background:#f8fafd;color:#0b57d0;border-radius:99px;padding:2px 8px;font-size:10.5px;font-weight:600;cursor:pointer;"></select>
          </div>
          <span>Trends Agent · A2UI v1.0 Harness</span>
        </div>
      </div>
    </div>

    <!-- STEPS 2-5 VIEW: 50/50 Split-Screen Chat + Trend Explanation Canvas -->
    <div class="split-view" id="splitView">
      <!-- Left Pane: Trends Agent Conversational Thread -->
      <div class="left-chat-pane">
        <div style="padding:14px 18px;border-bottom:1px solid #f1f3f4;display:flex;align-items:center;justify-content:space-between;">
          <button type="button" onclick="showStep1Explore()" style="background:transparent;border:none;cursor:pointer;display:inline-flex;align-items:center;gap:6px;font-family:inherit;font-size:13.5px;color:var(--text);font-weight:500;">
            <span class="material-icons-outlined" style="font-size:18px;">arrow_back</span>
            Explore Trends
          </button>
          <span id="leftModelBadge" style="font-size:11px;background:#e8f0fe;color:#0b57d0;padding:3px 9px;border-radius:99px;font-weight:500;">
            ADK + @macro: TrendExplanationCanvas
          </span>
        </div>

        <div id="chatThreadStream" style="flex:1;overflow-y:auto;padding:20px;display:flex;flex-direction:column;gap:16px;"></div>

        <div style="padding:10px 16px 12px 16px;border-top:1px solid #f1f3f4;">
          <div style="margin-bottom:7px;display:flex;align-items:center;gap:5px;flex-wrap:wrap;">
            <span style="font-size:10.5px;color:var(--muted);">Try any trend:</span>
            <button type="button" class="step-pill" style="font-size:10.5px;padding:2px 8px;" onclick="sendAgentTurn('Analyze the Nintendo Switch 2 reveal trend', null)">
              Nintendo Switch 2
            </button>
            <button type="button" class="step-pill" style="font-size:10.5px;padding:2px 8px;" onclick="sendAgentTurn('Tell me about the Stanley Quencher Winter Drop trend', null)">
              Stanley Quencher
            </button>
            <button type="button" class="step-pill" style="font-size:10.5px;padding:2px 8px;" onclick="sendAgentTurn('Explore AI Smart Glasses creator trends', null)">
              AI Smart Glasses
            </button>
            <button type="button" class="step-pill" style="font-size:10.5px;padding:2px 8px;" onclick="sendAgentTurn('Tell me more about the trend Labubu Blind Box Keychains', null)">
              Labubu
            </button>
            <button type="button" class="step-pill" style="font-size:10.5px;padding:2px 8px;" onclick="triggerShenronDeepDive()">
              Lego Shenron
            </button>
          </div>
          <form onsubmit="handleSplitChatSubmit(event)" style="display:flex;align-items:center;gap:8px;background:#f8fafd;border:1px solid var(--border);border-radius:26px;padding:6px 10px 6px 14px;">
            <span class="material-icons-outlined" style="color:var(--muted);font-size:19px;">add</span>
            <input
              type="text"
              id="splitPromptInput"
              placeholder="Ask Trends Agent about any trend, persona, brief, Compliance review, or MMM..."
              style="flex:1;border:none;background:transparent;outline:none;font-family:inherit;font-size:13px;"
            />
            <button type="submit" id="splitSendBtn" style="width:30px;height:30px;border-radius:50%;border:none;background:#1a73e8;color:#fff;cursor:pointer;display:flex;align-items:center;justify-content:center;">
              <span class="material-icons-outlined" style="font-size:16px;">arrow_upward</span>
            </button>
          </form>
          <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;font-size:10.5px;color:var(--muted);margin-top:6px;padding:0 4px;">
            <div style="display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;color:#0b57d0;font-weight:500;">
                <input type="checkbox" id="liveGeminiToggle" checked onchange="document.getElementById('liveGeminiToggleExplore').checked = this.checked;" />
                Live Gemini Backend
              </label>
              <select id="splitGeminiModelSelect" onchange="handleModelSelectChange('gemini', this)" title="Select Gemini model (latest 3.x / 2.5 or custom model ID)" style="border:1px solid #d3e3fd;background:#f8fafd;color:#0b57d0;border-radius:99px;padding:2px 8px;font-size:10.5px;font-weight:600;cursor:pointer;"></select>
            </div>
            <span id="activeGeminiModelFooter">Model: gemini-3.8-flash</span>
          </div>
        </div>
      </div>

      <!-- Right Pane: Trend Explanation Canvas / Campaign Studio -->
      <div class="right-canvas-pane">
        <div style="text-align:center;font-size:13px;font-weight:500;color:#3c4043;margin-bottom:8px;" id="topCanvasCaption">
          “Lego Dragon Ball Shenron Set” trend explanation
        </div>

        <div class="canvas-card-shell">
          <div class="canvas-header">
            <div style="display:flex;align-items:center;gap:10px;">
              <span class="material-icons-outlined" style="color:#1f1f1f;font-size:20px;">query_stats</span>
              <span id="rightCanvasTitle" style="font-size:16px;font-weight:500;">Lego Dragon Ball Shenron Set</span>
            </div>
            <div style="display:flex;align-items:center;gap:10px;">
              <button type="button" class="save-btn" id="saveTrendBtn" onclick="toggleSaveCurrentTrend()">
                Save
              </button>
              <button type="button" onclick="showStep1Explore()" title="Close Canvas" style="background:transparent;border:none;cursor:pointer;color:var(--muted);display:flex;align-items:center;">
                <span class="material-icons-outlined" style="font-size:20px;">close</span>
              </button>
            </div>
          </div>

          <div class="pill-tabs-container">
            <div class="pill-tab-bar" id="scenarioTabBar">
              <button type="button" class="pill-tab active" id="tabAboutBtn" onclick="switchScenarioTab('about')">
                About
              </button>
              <button type="button" class="pill-tab" id="tabEngagementBtn" onclick="switchScenarioTab('engagement')">
                Engagement
              </button>
            </div>

            <div style="display:flex;gap:4px;background:#f0f4f9;padding:3px;border-radius:99px;">
              <button type="button" class="pill-tab" style="padding:4px 11px;font-size:11.5px;" id="modeBtnMacro" onclick="switchCanvasMode('macro')">
                @macro Input (1 Node)
              </button>
              <button type="button" class="pill-tab" style="padding:4px 11px;font-size:11.5px;" id="modeBtnExpanded" onclick="switchCanvasMode('expanded')">
                Lowered A2UI (<span id="expandedCountLabel">41</span> Nodes)
              </button>
            </div>
          </div>

          <div class="canvas-scroll-body" id="rightCanvasBody"></div>
        </div>
      </div>
    </div>

    <!-- STEP 5 VIEW: Demo Scenario 2 — Creative Asset Studio (Create & Review Assets) -->
    <div id="assetStudioView" style="display:none;flex:1;flex-direction:column;height:calc(100vh - 45px);overflow:hidden;background:#f8fafd;">
      <!-- Info & Scenario 2 Sub-Step Navigation Bar -->
      <div style="background:#d3e3fd;color:#041e49;padding:7px 22px;font-size:12px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #a8c7fa;">
        <div style="display:flex;align-items:center;gap:8px;">
          <span class="material-icons-outlined" style="font-size:16px;">info</span>
          <span><strong>Creative Asset Studio:</strong> Multi-Ratio Generation &amp; 12-Point Compliance Review (<code>google-genai</code> + <code>AssetStudioCanvas</code> A2UI v1.0 Macro)</span>
        </div>
        <div style="display:flex;align-items:center;gap:6px;">
          <span style="font-weight:600;margin-right:4px;">Scenario 2 Flow:</span>
          <button type="button" class="step-pill" id="s2SubBtnWelcome" style="padding:3px 10px;font-size:11.5px;" onclick="setAssetStudioSubStep('welcome')">
            2.1 Welcome Hub
          </button>
          <button type="button" class="step-pill" id="s2SubBtnDrafts" style="padding:3px 10px;font-size:11.5px;" onclick="setAssetStudioSubStep('drafts')">
            2.2 Drafts &amp; Composer
          </button>
          <button type="button" class="step-pill" id="s2SubBtnVariants" style="padding:3px 10px;font-size:11.5px;" onclick="setAssetStudioSubStep('variants')">
            2.3 Output Variants (Preview)
          </button>
          <button type="button" class="step-pill" id="s2SubBtnInspector" style="padding:3px 10px;font-size:11.5px;" onclick="setAssetStudioSubStep('inspector')">
            2.4 Compliance, Versions &amp; Details
          </button>
        </div>
      </div>

      <!-- Dynamic Scenario 2 Workspace Container -->
      <div id="assetStudioBody" style="flex:1;overflow-y:auto;position:relative;"></div>
    </div>
  </div>

  <!-- Upload New Assets Modal (Scenario 2 Step 2-5: 82 Major Languages) -->
  <div class="modal-backdrop" id="uploadAssetsModal" onclick="closeUploadAssetsModal()">
    <div class="modal-card" style="width:680px;max-width:94vw;padding:26px 28px;" onclick="event.stopPropagation()">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;">
        <h2 style="margin:0;font-size:22px;font-weight:400;">Upload new assets</h2>
        <button type="button" onclick="closeUploadAssetsModal()" style="border:none;background:transparent;cursor:pointer;color:var(--muted);">
          <span class="material-icons-outlined">close</span>
        </button>
      </div>
      <p style="margin:0 0 18px 0;font-size:13px;color:var(--muted);">Add files and images to upload to your new asset folder.</p>
      <div style="display:grid;grid-template-columns:250px 1fr;gap:20px;align-items:stretch;">
        <div style="display:flex;flex-direction:column;gap:12px;">
          <label style="border:1.5px solid #1f1f1f;border-radius:10px;padding:12px 14px;display:flex;align-items:center;gap:8px;cursor:pointer;font-size:13px;font-weight:500;">
            <span class="material-icons-outlined" style="font-size:18px;">add</span>
            <span>Upload files</span>
            <input type="file" multiple accept="image/*,.pdf,.doc,.docx" style="display:none;" onchange="handleModalFileSelect(this)" />
          </label>
          <div style="border:1px solid var(--border);border-radius:8px;padding:6px 10px;">
            <div style="font-size:10.5px;color:var(--muted);">Reference label</div>
            <input id="uploadCustomTypeInput" type="text" value="Brand Reference" style="width:100%;border:none;outline:none;font-family:inherit;font-size:13px;background:transparent;padding:2px 0;" />
          </div>
          <div style="border:1px solid var(--border);border-radius:8px;padding:6px 10px;">
            <div style="font-size:10.5px;color:var(--muted);">Brand guidelines</div>
            <select id="modalBrandGuidelineSelect" style="width:100%;border:none;outline:none;font-family:inherit;font-size:13px;background:transparent;padding:2px 0;"></select>
          </div>
          <div style="border:1px solid var(--border);border-radius:8px;padding:6px 10px;">
            <div style="font-size:10.5px;color:var(--muted);">Language (82 major languages)</div>
            <select id="modalLanguageSelect" style="width:100%;border:none;outline:none;font-family:inherit;font-size:13px;background:transparent;padding:2px 0;"></select>
          </div>
        </div>
        <div id="modalDropzonePreview" style="background:#f8fafd;border:1px dashed #dadce0;border-radius:16px;padding:24px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;color:#3c4043;min-height:210px;">
          <span class="material-icons-outlined" style="font-size:28px;color:var(--muted);margin-bottom:8px;">file_copy</span>
          <div style="font-size:13.5px;">Images and files you add will appear here.</div>
          <div id="modalSelectedFilesList" style="margin-top:10px;font-size:12px;color:#137333;"></div>
        </div>
      </div>
      <div style="display:flex;justify-content:flex-end;margin-top:18px;">
        <button type="button" id="modalUploadSubmitBtn" onclick="submitUploadNewAssetsModal()" style="background:#1a73e8;color:#fff;border:none;padding:9px 20px;border-radius:99px;font-size:13px;font-weight:500;cursor:pointer;">
          Upload assets
        </button>
      </div>
    </div>
  </div>

  <!-- Comment Analysis Modal (Step 5) -->
  <div class="modal-backdrop" id="commentModal" onclick="closeCommentModal(event)">
    <div class="modal-card" onclick="event.stopPropagation()">
      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
        <div style="display:flex;align-items:center;gap:8px;font-weight:600;font-size:15px;">
          <span class="material-icons-outlined" style="color:var(--primary)">forum</span>
          Trends Agent · Post Comment Analysis
        </div>
        <button type="button" onclick="closeCommentModal()" style="border:none;background:transparent;cursor:pointer;color:var(--muted);">
          <span class="material-icons-outlined">close</span>
        </button>
      </div>
      <div id="commentModalBody" style="font-size:13.5px;line-height:1.55;color:#1f1f1f;"></div>
    </div>
  </div>

  <script>
    let currentData = null;
    let assetStudioData = null;
    let assetStudioSubStep = 'drafts';
    let s2TemplatesDrawerOpen = false;
    let s2DrawerTab = 'templates';
    let s2SelectedTemplates = new Set(['Image_Horizontal', 'Image_Square', 'Image_Vertical_4x5', 'Image_Vertical_9x16']);
    let s2UploadedRefs = [];
    let s2SelectedFormat = 'Demand Gen (single image)';
    let s2SelectedGuideline = 'Ads';
    let s2SelectedLanguage = 'English (US)';
    let s2PreviewMode = 'preview';
    let s2AspectRatioFilter = 'Horizontal';
    let s2RightVariantTab = 'images';
    let s2SelectedVariantIdx = 2;
    let s2InspectorTab = 'compliance';
    let s2ComplianceFilter = 'All';
    let s2CategoryFilter = 'All';
    let s2UploadVersionDropdownOpen = false;
    let s2AiLabelEnabled = true;
    let s2FeedbackState = {};
    let modelCatalog = null;
    let selectedGeminiModel = 'gemini-3.8-flash';
    let selectedImageModel = 'gemini-3.1-flash-image';
    let selectedVeoModel = 'veo-3.1-fast-generate-001';
    let s2EnableLiveVeo = false;
    let activeInspectScenario = 'scenario1';
    let scenarioTab = 'about';
    let canvasMode = 'scenario';
    let studioTabIdx = 0;
    let sourcesExpanded = true;
    let selectedPlatform = 'all';
    let savedTrends = new Set();

    function escapeHtml(str) {
      return String(str == null ? '' : str)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    }

    function updateBackendStatusBadge(data) {
      const badge = document.getElementById('backendStatusBadge');
      if (!badge || !data) return;
      const isLiveConfigured = Boolean(data.live_gemini_configured);
      const isLiveUsed = Boolean(data.live_gemini_used);
      const mode = data.backend_mode || 'demo_fallback';
      if (mode === 'live_gemini_error') {
        badge.style.background = '#fce8e6';
        badge.style.color = '#c5221f';
        badge.style.borderColor = '#f28b82';
        badge.textContent = '⚠ Live Gemini Error (Fallback)';
        badge.title = data.backend_notice || 'Live Gemini call failed.';
      } else if (isLiveUsed || isLiveConfigured) {
        badge.style.background = '#e6f4ea';
        badge.style.color = '#137333';
        badge.style.borderColor = '#81c995';
        badge.textContent = isLiveUsed ? '● Live Gemini Active' : '● Live Gemini Ready';
        badge.title = data.backend_notice || 'Live google-genai credentials detected.';
      } else {
        badge.style.background = '#fef7e0';
        badge.style.color = '#b06000';
        badge.style.borderColor = '#fde293';
        badge.textContent = '● Local Demo Mode (No API Key)';
        badge.title = data.backend_notice || 'Export GEMINI_API_KEY or GOOGLE_CLOUD_PROJECT for live Gemini calls.';
      }
    }

    function buildModelOptionsHtml(entries, selectedId) {
      const list = Array.isArray(entries) ? entries.slice() : [];
      if (selectedId && !list.some(item => item.id === selectedId)) {
        list.unshift({id: selectedId, label: `${selectedId} (Custom)`});
      }
      const opts = list.map(item =>
        `<option value="${escapeHtml(item.id)}" ${item.id === selectedId ? 'selected' : ''}>${escapeHtml(item.label || item.id)}</option>`
      ).join('');
      return opts + '<option value="__custom__">+ Custom model ID…</option>';
    }

    function syncScenario1ModelSelects() {
      const entries = (modelCatalog && modelCatalog.gemini) || [
        {id: selectedGeminiModel, label: selectedGeminiModel}
      ];
      const optsHtml = buildModelOptionsHtml(entries, selectedGeminiModel);
      ['exploreGeminiModelSelect', 'splitGeminiModelSelect'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.innerHTML = optsHtml;
      });
    }

    function handleModelSelectChange(kind, selectEl) {
      if (!selectEl) return;
      let val = selectEl.value;
      if (val === '__custom__') {
        const placeholder = kind === 'gemini'
          ? 'gemini-4-hydrogen'
          : (kind === 'image' ? 'gemini-3-pro-image' : 'veo-3.1-generate-001');
        const entered = window.prompt(`Enter any Google GenAI ${kind} model ID (e.g. ${placeholder}):`, '');
        if (!entered || !entered.trim()) {
          syncScenario1ModelSelects();
          if (assetStudioData) renderAssetStudioView();
          return;
        }
        val = entered.trim();
        if (modelCatalog && Array.isArray(modelCatalog[kind])) {
          if (!modelCatalog[kind].some(item => item.id === val)) {
            modelCatalog[kind].unshift({id: val, label: `${val} (Custom)`});
          }
        }
      }
      if (kind === 'gemini') {
        selectedGeminiModel = val;
        syncScenario1ModelSelects();
      } else if (kind === 'image') {
        selectedImageModel = val;
      } else if (kind === 'veo') {
        selectedVeoModel = val;
      }
      if (assetStudioData && document.getElementById('assetStudioView').style.display !== 'none') {
        renderAssetStudioView();
      }
    }

    async function initDemo() {
      try {
        const res = await fetch('/api/payload');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        currentData = await res.json();
        if (currentData.asset_studio_bundle) {
          assetStudioData = currentData.asset_studio_bundle;
        }
        if (currentData.model_catalog) {
          modelCatalog = currentData.model_catalog;
          const defs = modelCatalog.defaults || {};
          if (defs.gemini) selectedGeminiModel = defs.gemini;
          if (defs.image) selectedImageModel = defs.image;
          if (defs.veo) selectedVeoModel = defs.veo;
          s2EnableLiveVeo = Boolean(defs.enable_live_veo);
        }
        syncScenario1ModelSelects();
        document.getElementById('expandedCountLabel').textContent = currentData.expanded_count;
        updateBackendStatusBadge(currentData);
        renderExploreTrendsGrid();
      } catch (err) {
        console.error('Failed to load /api/payload:', err);
        const grid = document.getElementById('exploreTrendsGrid');
        if (grid) {
          grid.innerHTML = `<div style="padding:18px;background:#fce8e6;color:#c5221f;border-radius:12px;font-size:13px;">Could not reach local demo backend at <code>/api/payload</code> (${escapeHtml(err.message)}). Confirm <code>interactive_demo.py</code> is running.</div>`;
        }
      }
    }

    function buildSparklineSvg(points) {
      const w = 112;
      const h = 38;
      const max = Math.max(...points, 100);
      const min = 0;
      const coords = points.map((val, idx) => {
        const x = (idx / (points.length - 1)) * (w - 8) + 4;
        const y = h - 4 - ((val - min) / (max - min)) * (h - 10);
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      });
      return `
        <svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">
          <polyline
            fill="none"
            stroke="#1a73e8"
            stroke-width="1.8"
            stroke-linecap="round"
            stroke-linejoin="round"
            points="${coords.join(' ')}"
          />
        </svg>
      `;
    }

    function renderExploreTrendsGrid() {
      if (!currentData) return;
      const reg = document.getElementById('filterRegion').value;
      const aud = document.getElementById('filterAudience').value;
      const prod = document.getElementById('filterProduct').value;
      const cat = document.getElementById('filterCategory').value;

      const list = currentData.explore_trends_catalog.filter(item => {
        if (reg !== 'All' && item.region !== reg && item.region !== 'Global') return false;
        if (aud !== 'All' && item.audience !== aud && item.audience !== 'All Audiences') return false;
        if (prod !== 'All' && item.product !== prod) return false;
        if (cat !== 'All' && !item.categories.includes(cat)) return false;
        return true;
      });

      const grid = document.getElementById('exploreTrendsGrid');
      grid.innerHTML = list.map(item => {
        const isShenron = item.id === 'lego_dragon_ball_shenron';
        const tagsHtml = item.categories.map(c => {
          const hasBolt = ['Launch', 'News-based', 'Sound', 'Text hook'].includes(c);
          return `<span class="cat-tag">${hasBolt ? '<span style="color:#f9ab00">⚡</span>' : ''}${c}</span>`;
        }).join('');
        return `
          <div class="trend-row-card ${isShenron ? 'featured' : ''}" onclick="clickExploreTrendCard('${item.name.replace(/'/g, "\\'")}')">
            <img class="trend-thumb" src="${item.thumbnail}" alt="${item.name}" />
            <div class="trend-info">
              <h3>${item.name}</h3>
              <p>${item.description}</p>
              <div class="tag-row">${tagsHtml}</div>
            </div>
            <div>${buildSparklineSvg(item.sparkline)}</div>
          </div>
        `;
      }).join('');
    }

    function setActiveStepPill(pillId) {
      document.querySelectorAll('.demo-banner .step-pill').forEach(btn => {
        btn.classList.toggle('active', btn.id === pillId);
      });
    }

    function showStep1Explore() {
      document.getElementById('exploreView').style.display = 'block';
      document.getElementById('splitView').style.display = 'none';
      document.getElementById('assetStudioView').style.display = 'none';
      document.getElementById('navExplore').classList.add('active');
      document.getElementById('navChat').classList.remove('active');
      document.getElementById('navStudio').classList.remove('active');
      setActiveStepPill('stepBtn1');
    }

    async function clickExploreTrendCard(trendName) {
      const promptText = `Tell me more about the trend ${trendName}`;
      await sendAgentTurn(promptText, {
        name: 'click_trend',
        surfaceId: 'explore-trends-surface',
        sourceComponentId: 'trend_card_' + trendName.toLowerCase().replace(/[^a-z0-9]+/g, '_'),
        context: {trend_name: trendName, prompt: promptText}
      });
    }

    async function triggerShenronDeepDive() {
      await sendAgentTurn('Tell me more about the trend Lego Dragon Ball Shenron Set', null);
    }

    async function handleExplorePromptSubmit(e) {
      e.preventDefault();
      const input = document.getElementById('explorePromptInput');
      const text = input.value.trim();
      if (!text) return;
      input.value = '';
      await sendAgentTurn(text, null);
    }

    async function handleSplitChatSubmit(e) {
      e.preventDefault();
      const input = document.getElementById('splitPromptInput');
      const text = input.value.trim();
      if (!text) return;
      input.value = '';
      await sendAgentTurn(text, null);
    }

    async function sendAgentTurn(promptText, a2uiAction) {
      const useLive = document.getElementById('liveGeminiToggle')
        ? document.getElementById('liveGeminiToggle').checked
        : true;

      document.getElementById('exploreView').style.display = 'none';
      document.getElementById('assetStudioView').style.display = 'none';
      document.getElementById('splitView').style.display = 'flex';
      document.getElementById('navExplore').classList.remove('active');
      document.getElementById('navStudio').classList.remove('active');
      document.getElementById('navChat').classList.add('active');

      const stream = document.getElementById('chatThreadStream');
      const loadingEl = document.createElement('div');
      loadingEl.style.padding = '12px 14px';
      loadingEl.style.background = '#f0f4f9';
      loadingEl.style.borderRadius = '12px';
      loadingEl.style.fontSize = '12.5px';
      loadingEl.style.color = '#0b57d0';
      loadingEl.style.fontFamily = "'Roboto Mono', monospace";
      loadingEl.innerHTML = useLive
        ? `⏳ Calling backend <code>POST /api/chat</code> for "${escapeHtml(promptText)}" & compiling A2UI @macro...`
        : `⚡ Calling backend <code>POST /api/chat</code> (Local Demo Mode) for "${escapeHtml(promptText)}"...`;
      stream.appendChild(loadingEl);
      stream.scrollTop = stream.scrollHeight;

      let res;
      let parsedData;
      try {
        res = await fetch('/api/chat', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            prompt: promptText,
            profile: currentData ? currentData.profile : null,
            use_live_gemini: useLive,
            gemini_model: selectedGeminiModel,
            a2ui_action: a2uiAction
          })
        });
        parsedData = await res.json();
        if (!res.ok || parsedData.error) {
          throw new Error(parsedData.error || `HTTP ${res.status}`);
        }
      } catch (err) {
        console.error('POST /api/chat failed:', err);
        const errEl = document.createElement('div');
        errEl.style.padding = '12px 14px';
        errEl.style.background = '#fce8e6';
        errEl.style.border = '1px solid #f28b82';
        errEl.style.borderRadius = '12px';
        errEl.style.fontSize = '12.5px';
        errEl.style.color = '#c5221f';
        errEl.innerHTML = `<strong>Backend request failed:</strong> ${escapeHtml(err.message || err)}. Check the terminal running <code>interactive_demo.py</code>.`;
        stream.appendChild(errEl);
        stream.scrollTop = stream.scrollHeight;
        return;
      } finally {
        if (loadingEl.parentNode) loadingEl.parentNode.removeChild(loadingEl);
      }

      currentData = parsedData;
      updateBackendStatusBadge(currentData);
      document.getElementById('expandedCountLabel').textContent = currentData.expanded_count;

      const trendTitle = currentData.profile.trend_name || currentData.profile.campaign_title;
      document.getElementById('topCanvasCaption').textContent = `“${trendTitle}” trend explanation`;
      document.getElementById('rightCanvasTitle').textContent = trendTitle;
      document.getElementById('leftModelBadge').textContent =
        `ADK · @macro: ${currentData.active_macro}`;
      const modelFooter = document.getElementById('activeGeminiModelFooter');
      if (modelFooter) {
        modelFooter.textContent = `Backend: ${currentData.model_used}`;
      }

      appendChatTurn(promptText, currentData, a2uiAction);
      syncSaveButtonState();

      if (currentData.active_macro === 'TrendExplanationCanvas') {
        canvasMode = 'scenario';
        scenarioTab = 'about';
        setActiveStepPill('stepBtn2');
      } else {
        canvasMode = 'studio';
        studioTabIdx = currentData.active_tab_index || 0;
        setActiveStepPill('stepBtn2');
      }
      syncModeButtons();
      renderRightCanvas();
    }

    function appendChatTurn(promptText, data, a2uiAction) {
      const stream = document.getElementById('chatThreadStream');
      const trendTitle = data.profile.trend_name || data.profile.campaign_title;
      const actionBadge = a2uiAction
        ? `<div style="font-size:10.5px;color:#0b57d0;font-family:'Roboto Mono',monospace;margin-bottom:4px;">⚡ Inbound A2UI Action: ${escapeHtml(a2uiAction.name)}</div>`
        : '';
      const isLiveUsed = Boolean(data.live_gemini_used);
      const isErrorFallback = data.backend_mode === 'live_gemini_error';
      const badgeStyle = isLiveUsed
        ? 'color:#137333;background:#e6f4ea;'
        : (isErrorFallback ? 'color:#c5221f;background:#fce8e6;' : 'color:#b06000;background:#fef7e0;');
      const backendNoticeBlock = (!isLiveUsed && data.backend_notice)
        ? `<div style="margin-bottom:8px;padding:7px 10px;border-radius:8px;font-size:11.5px;line-height:1.45;${isErrorFallback ? 'background:#fce8e6;color:#c5221f;border:1px solid #f28b82;' : 'background:#fef7e0;color:#8a4b00;border:1px solid #fde293;'}">
             <strong>${isErrorFallback ? 'Live Gemini Error:' : 'Local Demo Mode:'}</strong> ${escapeHtml(data.backend_notice)}
           </div>`
        : '';
      const thoughtBlock = data.thought_summary
        ? `<details style="margin-bottom:8px;background:#f8fafd;border:1px solid #d3e3fd;border-radius:8px;padding:6px 10px;font-size:11.5px;color:#3c4043;">
             <summary style="cursor:pointer;font-weight:600;color:#0b57d0;">🧠 Agent Execution Trace (${escapeHtml(data.model_used)})</summary>
             <div style="margin-top:6px;white-space:pre-line;line-height:1.45;">${escapeHtml(data.thought_summary)}</div>
           </details>`
        : '';

      const turnHtml = `
        <div style="align-self:flex-end;background:#e8f0fe;color:#041e49;padding:10px 16px;border-radius:18px 18px 4px 18px;max-width:85%;font-size:13.5px;">
          ${actionBadge}${escapeHtml(promptText)}
        </div>
        <div style="display:flex;gap:12px;align-items:flex-start;">
          <div style="width:28px;height:28px;border-radius:50%;background:#d3e3fd;color:#0b57d0;display:flex;align-items:center;justify-content:center;font-weight:700;font-size:13px;flex-shrink:0;">
            S
          </div>
          <div style="flex:1;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;flex-wrap:wrap;">
              <span style="font-size:13px;font-weight:600;">Trends Agent</span>
              <span style="font-size:10.5px;${badgeStyle}padding:2px 7px;border-radius:99px;font-weight:600;">${escapeHtml(data.model_used)}</span>
            </div>
            <div style="font-size:11px;font-family:'Roboto Mono',monospace;background:#f0f4f9;color:#0b57d0;padding:5px 9px;border-radius:8px;margin-bottom:8px;">
              ${escapeHtml(data.subagent)} · emit_a2ui (${escapeHtml(data.a2ui_protocol.emit_a2ui_mime_type)}) → ${data.expanded_count} A2UI v1.0 nodes
            </div>
            ${backendNoticeBlock}
            ${thoughtBlock}
            <div style="font-size:13.5px;line-height:1.55;color:#1f1f1f;margin-bottom:12px;white-space:pre-line;">
              ${escapeHtml(data.reply)}
            </div>
            <div onclick="switchScenarioTab('about')" style="display:inline-flex;align-items:center;gap:10px;background:#f0f4f9;border:1px solid #d3e3fd;padding:10px 16px;border-radius:14px;cursor:pointer;font-size:13px;font-weight:500;">
              <span class="material-icons-outlined" style="font-size:18px;color:#1f1f1f;">query_stats</span>
              ${escapeHtml(trendTitle)}
            </div>
            <div style="display:flex;gap:8px;margin-top:10px;color:var(--muted);">
              <span class="material-icons-outlined" style="font-size:16px;cursor:pointer;" title="Helpful">thumb_up</span>
              <span class="material-icons-outlined" style="font-size:16px;cursor:pointer;" title="Not helpful">thumb_down</span>
            </div>
          </div>
        </div>
      `;
      const wrapper = document.createElement('div');
      wrapper.style.display = 'flex';
      wrapper.style.flexDirection = 'column';
      wrapper.style.gap = '14px';
      wrapper.innerHTML = turnHtml;
      stream.appendChild(wrapper);
      stream.scrollTop = stream.scrollHeight;
    }

    function goToScenarioStep(stepNum) {
      activeInspectScenario = 'scenario1';
      document.getElementById('assetStudioView').style.display = 'none';
      if (document.getElementById('splitView').style.display !== 'flex') {
        triggerShenronDeepDive().then(() => applyStepView(stepNum));
      } else {
        applyStepView(stepNum);
      }
    }

    function applyStepView(stepNum) {
      canvasMode = 'scenario';
      syncModeButtons();
      if (stepNum === 2) {
        scenarioTab = 'about';
        setActiveStepPill('stepBtn2');
        renderRightCanvas();
      } else if (stepNum === 3) {
        scenarioTab = 'about';
        sourcesExpanded = true;
        setActiveStepPill('stepBtn3');
        renderRightCanvas();
        setTimeout(() => {
          const el = document.getElementById('sourcesSectionAnchor');
          if (el) el.scrollIntoView({behavior: 'smooth'});
        }, 60);
      } else if (stepNum === 4) {
        scenarioTab = 'engagement';
        setActiveStepPill('stepBtn4');
        renderRightCanvas();
      }
    }

    function switchScenarioTab(tabName) {
      canvasMode = 'scenario';
      scenarioTab = tabName;
      setActiveStepPill(tabName === 'about' ? 'stepBtn2' : 'stepBtn4');
      syncModeButtons();
      renderRightCanvas();
    }

    function switchCanvasMode(mode) {
      document.getElementById('assetStudioView').style.display = 'none';
      document.getElementById('exploreView').style.display = 'none';
      document.getElementById('splitView').style.display = 'flex';
      if (!currentData) {
        triggerShenronDeepDive().then(() => {
          canvasMode = mode;
          syncModeButtons();
          renderRightCanvas();
        });
        return;
      }
      canvasMode = mode;
      if (mode === 'macro' || mode === 'expanded') setActiveStepPill('stepBtnMacro');
      syncModeButtons();
      renderRightCanvas();
    }

    function syncModeButtons() {
      const tabAbout = document.getElementById('tabAboutBtn');
      const tabEng = document.getElementById('tabEngagementBtn');
      const btnMacro = document.getElementById('modeBtnMacro');
      const btnExp = document.getElementById('modeBtnExpanded');
      if (tabAbout) tabAbout.classList.toggle('active', canvasMode === 'scenario' && scenarioTab === 'about');
      if (tabEng) tabEng.classList.toggle('active', canvasMode === 'scenario' && scenarioTab === 'engagement');
      if (btnMacro) btnMacro.classList.toggle('active', canvasMode === 'macro');
      if (btnExp) btnExp.classList.toggle('active', canvasMode === 'expanded');
    }

    function toggleSaveCurrentTrend() {
      if (!currentData) return;
      const trendTitle = currentData.profile.trend_name || currentData.profile.campaign_title;
      if (savedTrends.has(trendTitle)) {
        savedTrends.delete(trendTitle);
      } else {
        savedTrends.add(trendTitle);
      }
      syncSaveButtonState();
    }

    function syncSaveButtonState() {
      if (!currentData) return;
      const trendTitle = currentData.profile.trend_name || currentData.profile.campaign_title;
      const btn = document.getElementById('saveTrendBtn');
      const isSaved = savedTrends.has(trendTitle);
      btn.className = isSaved ? 'save-btn saved' : 'save-btn';
      btn.innerHTML = isSaved ? '✓ Saved to Context' : 'Save';
      document.getElementById('savedContextBadge').textContent =
        `Context Library: ${savedTrends.size} Saved`;
    }

    function buildEngagementLineChartSvg(points) {
      const w = 680;
      const h = 230;
      const padL = 36;
      const padR = 18;
      const padT = 18;
      const padB = 32;
      const plotW = w - padL - padR;
      const plotH = h - padT - padB;

      const xOf = i => padL + (i / (points.length - 1)) * plotW;
      const yOf = v => padT + plotH - (v / 100) * plotH;

      const procStartIdx = points.findIndex(pt => pt.status === 'Processing');
      const splitIdx = procStartIdx > 0 ? procStartIdx - 1 : points.length - 1;

      const volCoords = points.slice(0, splitIdx + 1).map((pt, i) => `${xOf(i).toFixed(1)},${yOf(pt.volume).toFixed(1)}`);
      const procCoords = points.slice(splitIdx).map((pt, idx) => {
        const i = splitIdx + idx;
        return `${xOf(i).toFixed(1)},${yOf(pt.volume).toFixed(1)}`;
      });

      const gridLines = [0, 20, 40, 60, 80, 100].map(val => {
        const y = yOf(val).toFixed(1);
        return `
          <line x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}" stroke="#e1e5ea" stroke-width="1" />
          <text x="${padL - 8}" y="${Number(y) + 4}" text-anchor="end" font-size="10.5" fill="#5f6368">${val}</text>
        `;
      }).join('');

      const circles = points.map((pt, i) => {
        const cx = xOf(i).toFixed(1);
        const cy = yOf(pt.volume).toFixed(1);
        const isProc = pt.status === 'Processing';
        return `
          <circle
            cx="${cx}"
            cy="${cy}"
            r="3.5"
            fill="${isProc ? '#777777' : '#ffffff'}"
            stroke="${isProc ? '#777777' : '#4285f4'}"
            stroke-width="1.8"
          >
            <title>${pt.date}: ${isProc ? 'Processing' : pt.volume}</title>
          </circle>
        `;
      }).join('');

      const shadeX = xOf(splitIdx).toFixed(1);
      const shadeW = (w - padR - xOf(splitIdx)).toFixed(1);

      return `
        <svg width="100%" viewBox="0 0 ${w} ${h}" style="display:block;">
          ${gridLines}
          <rect x="${shadeX}" y="${padT}" width="${shadeW}" height="${plotH}" fill="#1f1f1f" opacity="0.07" />
          <polyline fill="none" stroke="#4285f4" stroke-width="2.2" points="${volCoords.join(' ')}" />
          <polyline fill="none" stroke="#777777" stroke-width="2" stroke-dasharray="4,4" points="${procCoords.join(' ')}" />
          ${circles}
          <text x="${xOf(15).toFixed(1)}" y="${h - 8}" text-anchor="middle" font-size="11" fill="#5f6368">Nov 2</text>
          <text x="${xOf(22).toFixed(1)}" y="${h - 8}" text-anchor="middle" font-size="11" fill="#5f6368">Nov 9</text>
        </svg>
      `;
    }

    function openCommentModal(rank) {
      if (!currentData) return;
      const posts = currentData.profile.social_posts || [];
      const post = posts.find(p => p.rank === rank) || posts[0];
      if (!post) return;
      document.getElementById('commentModalBody').innerHTML = `
        <div style="background:#f8fafd;border:1px solid #edf0f2;border-radius:12px;padding:12px;margin-bottom:14px;">
          <div style="font-size:12px;color:var(--muted);margin-bottom:4px;">
            <strong>${post.creator}</strong> · ${post.age} · <strong>${post.views}</strong>
          </div>
          <div style="font-size:13px;font-weight:500;">${post.caption}</div>
        </div>
        <div style="margin-bottom:10px;">
          <span style="background:var(--green-bg);color:var(--green-text);padding:3px 10px;border-radius:99px;font-size:12px;font-weight:600;">
            ${post.sentiment}
          </span>
        </div>
        <p style="margin:0 0 14px 0;">${post.comment_summary}</p>
        <div style="display:flex;justify-content:flex-end;gap:8px;">
          <a href="${post.url}" target="_blank" rel="noopener" style="text-decoration:none;background:var(--primary);color:#fff;padding:7px 14px;border-radius:99px;font-size:12.5px;font-weight:500;">
            Watch Video on ${post.platform === 'youtube' ? 'YouTube' : 'TikTok'} ↗
          </a>
        </div>
      `;
      document.getElementById('commentModal').style.display = 'flex';
    }

    function closeCommentModal() {
      document.getElementById('commentModal').style.display = 'none';
    }

    function renderSixTabCampaignStudio(container, p) {
      const tabNames = [
        'Overview',
        'Explore Trends',
        'Personas',
        'Master Brief',
        'Compliance',
        'MMM Optimize'
      ];
      const idx = Math.max(0, Math.min(tabNames.length - 1, Number(studioTabIdx) || 0));
      const tabsBar = tabNames.map((label, i) => `
        <button type="button" class="plat-pill ${i === idx ? 'active' : ''}" onclick="studioTabIdx=${i}; renderRightCanvas();">
          ${label}
        </button>
      `).join('');

      const recs = (p.recommendations || []).map(r => `
        <div style="border:1px solid #dadce0;border-radius:12px;padding:12px;background:#fff;display:flex;justify-content:space-between;align-items:center;gap:12px;">
          <div>
            <div style="font-size:12.5px;font-weight:600;color:#1f1f1f;">${escapeHtml(r.channel)}</div>
            <div style="font-size:12.5px;color:#3c4043;margin-top:2px;">${escapeHtml(r.recommendation)}</div>
          </div>
          <span style="font-size:11.5px;font-weight:600;background:#e6f4ea;color:#137333;padding:4px 10px;border-radius:99px;white-space:nowrap;">
            ${escapeHtml(r.impact)}
          </span>
        </div>
      `).join('');

      let tabBody = '';
      if (idx === 0) {
        tabBody = `
          <div style="background:#f8fafd;border:1px solid #d3e3fd;border-radius:16px;padding:18px;margin-bottom:14px;">
            <h2 style="margin:0 0 6px 0;font-size:19px;">${escapeHtml(p.campaign_title)}</h2>
            <p style="margin:0 0 12px 0;font-size:13.5px;color:#3c4043;">${escapeHtml(p.campaign_subtitle || p.executive_summary)}</p>
            <div style="display:flex;flex-wrap:wrap;gap:8px;font-size:12px;">
              <span style="background:#e8f0fe;color:#1967d2;padding:4px 10px;border-radius:99px;">Region: ${escapeHtml(p.location_filter || 'Global')}</span>
              <span style="background:#e6f4ea;color:#137333;padding:4px 10px;border-radius:99px;">Audience: ${escapeHtml(p.audience_filter || 'Core Segment')}</span>
              <span style="background:#fef7e0;color:#b06000;padding:4px 10px;border-radius:99px;">Product: ${escapeHtml(p.product_filter || p.trend_name)}</span>
            </div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;">
            <div style="border:1px solid #dadce0;border-radius:14px;padding:14px;background:#fff;">
              <div style="font-size:11.5px;color:var(--muted);">Projected ROAS</div>
              <div style="font-size:20px;font-weight:700;color:#0b57d0;margin-top:4px;">${escapeHtml(p.roas || '4.8x')}</div>
            </div>
            <div style="border:1px solid #dadce0;border-radius:14px;padding:14px;background:#fff;">
              <div style="font-size:11.5px;color:var(--muted);">Expected CTR</div>
              <div style="font-size:20px;font-weight:700;color:#137333;margin-top:4px;">${escapeHtml(p.ctr || '3.9%')}</div>
            </div>
            <div style="border:1px solid #dadce0;border-radius:14px;padding:14px;background:#fff;">
              <div style="font-size:11.5px;color:var(--muted);">Brand Lift</div>
              <div style="font-size:20px;font-weight:700;color:#1f1f1f;margin-top:4px;">${escapeHtml(p.brand_lift || '+11.4%')}</div>
            </div>
          </div>
        `;
      } else if (idx === 1) {
        tabBody = `
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-bottom:14px;">
            <div style="border:1px solid #dadce0;border-radius:14px;padding:16px;background:#fff;">
              <div style="font-size:11.5px;font-weight:600;color:#137333;margin-bottom:4px;">${escapeHtml(p.trend_1_growth || '+380% Breakout')}</div>
              <div style="font-size:15px;font-weight:600;margin-bottom:6px;">${escapeHtml(p.trend_1_title || p.trend_name)}</div>
              <div style="font-size:13px;color:#3c4043;line-height:1.5;">${escapeHtml(p.trend_1_summary || p.executive_summary)}</div>
            </div>
            <div style="border:1px solid #dadce0;border-radius:14px;padding:16px;background:#fff;">
              <div style="font-size:11.5px;font-weight:600;color:#0b57d0;margin-bottom:4px;">${escapeHtml(p.trend_2_growth || '+240% Surge')}</div>
              <div style="font-size:15px;font-weight:600;margin-bottom:6px;">${escapeHtml(p.trend_2_title || 'Cross-Platform Creator Velocity')}</div>
              <div style="font-size:13px;color:#3c4043;line-height:1.5;">${escapeHtml(p.trend_2_summary || p.user_participation)}</div>
            </div>
          </div>
          <button type="button" class="step-pill" onclick="switchScenarioTab('about')">
            Open Full Trend Deep-Dive & 40 Posts →
          </button>
        `;
      } else if (idx === 2) {
        tabBody = `
          <div style="border:1px solid #dadce0;border-radius:16px;padding:18px;background:#fff;">
            <div style="font-size:11.5px;color:#0b57d0;font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:6px;">PersonaResearcher · PersonaInsightsCard Macro</div>
            <h2 style="margin:0 0 10px 0;font-size:18px;">${escapeHtml(p.persona_name)}</h2>
            <p style="font-size:13.5px;line-height:1.6;color:#3c4043;margin:0 0 12px 0;"><strong>Core Motivation:</strong> ${escapeHtml(p.persona_motivation)}</p>
            <div style="background:#f0f4f9;border-left:4px solid #0b57d0;padding:12px 14px;border-radius:8px;font-size:13.5px;color:#041e49;">
              <strong>Recommended Creative Hook:</strong> “${escapeHtml(p.persona_hook)}”
            </div>
          </div>
        `;
      } else if (idx === 3) {
        tabBody = `
          <div style="border:1px solid #dadce0;border-radius:16px;padding:18px;background:#fff;">
            <div style="font-size:11.5px;color:#0b57d0;font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:6px;">AssetGenerator · CreativeBriefCard Macro</div>
            <h2 style="margin:0 0 10px 0;font-size:18px;">${escapeHtml(p.brief_title)}</h2>
            <p style="font-size:13.5px;line-height:1.6;color:#3c4043;margin:0 0 12px 0;"><strong>Campaign Objective:</strong> ${escapeHtml(p.brief_objective)}</p>
            <p style="font-size:13.5px;line-height:1.6;color:#3c4043;margin:0 0 14px 0;"><strong>Single-Minded Proposition:</strong> ${escapeHtml(p.persona_hook)}</p>
            <button type="button" onclick="showStep5AssetStudio('drafts')" style="background:var(--primary);color:#fff;border:none;border-radius:99px;padding:8px 16px;font-size:12.5px;font-weight:600;cursor:pointer;">
              Launch Creative Asset Studio →
            </button>
          </div>
        `;
      } else if (idx === 4) {
        tabBody = `
          <div style="border:1px solid #dadce0;border-radius:16px;padding:18px;background:#fff;">
            <div style="font-size:11.5px;color:#137333;font-weight:600;text-transform:uppercase;letter-spacing:0.4px;margin-bottom:6px;">AssetReviewer · AssetApprovalCard Macro</div>
            <h2 style="margin:0 0 10px 0;font-size:18px;">${escapeHtml(p.hero_asset_title)}</h2>
            <div style="display:inline-block;background:#e6f4ea;color:#137333;padding:4px 12px;border-radius:99px;font-size:12px;font-weight:600;margin-bottom:12px;">
              ${escapeHtml(p.hero_asset_compliance)}
            </div>
            <p style="font-size:13.5px;line-height:1.6;color:#3c4043;margin:0 0 14px 0;">${escapeHtml(p.compliance_audit_notes || 'Verified brand tone, claim substantiation, safe zones, and third-party IP guardrails.')}</p>
            <button type="button" onclick="showStep5AssetStudio('inspector')" style="background:var(--primary);color:#fff;border:none;border-radius:99px;padding:8px 16px;font-size:12.5px;font-weight:600;cursor:pointer;">
              Open 12-Point Compliance Inspector →
            </button>
          </div>
        `;
      } else {
        tabBody = `
          <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin-bottom:14px;">
            <div style="border:1px solid #dadce0;border-radius:14px;padding:14px;background:#fff;">
              <div style="font-size:11.5px;color:var(--muted);">Projected ROAS</div>
              <div style="font-size:19px;font-weight:700;color:#0b57d0;margin-top:4px;">${escapeHtml(p.roas || '4.8x')}</div>
            </div>
            <div style="border:1px solid #dadce0;border-radius:14px;padding:14px;background:#fff;">
              <div style="font-size:11.5px;color:var(--muted);">CTR</div>
              <div style="font-size:19px;font-weight:700;color:#137333;margin-top:4px;">${escapeHtml(p.ctr || '3.9%')}</div>
            </div>
            <div style="border:1px solid #dadce0;border-radius:14px;padding:14px;background:#fff;">
              <div style="font-size:11.5px;color:var(--muted);">Brand Lift</div>
              <div style="font-size:19px;font-weight:700;color:#1f1f1f;margin-top:4px;">${escapeHtml(p.brand_lift || '+11.4%')}</div>
            </div>
          </div>
          <div style="display:flex;flex-direction:column;gap:10px;">${recs}</div>
        `;
      }

      container.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:14px;">
          <div style="display:flex;gap:6px;flex-wrap:wrap;">${tabsBar}</div>
          <button type="button" class="step-pill" onclick="switchScenarioTab('about')">
            Back to Trend Explanation
          </button>
        </div>
        ${tabBody}
      `;
    }

    function renderRightCanvas() {
      const container = document.getElementById('rightCanvasBody');
      if (!currentData) return;
      const p = currentData.profile;

      if (canvasMode === 'macro' || canvasMode === 'expanded') {
        const useS2 = activeInspectScenario === 'scenario2' && assetStudioData;
        const targetBundle = useS2 ? assetStudioData : currentData;
        const s1Count = currentData ? currentData.expanded_count : 71;
        const s2Count = assetStudioData ? assetStudioData.expanded_count : 24;
        document.getElementById('expandedCountLabel').textContent = targetBundle.expanded_count;
        const switcherBar = `
          <div style="display:flex;align-items:center;justify-content:space-between;background:#f8fafd;border:1px solid #d3e3fd;border-radius:12px;padding:10px 14px;margin-bottom:14px;">
            <span style="font-size:12.5px;font-weight:600;color:#0b57d0;">Inspect Scenario A2UI @macro vs. Lowered Wire JSON:</span>
            <div style="display:flex;gap:8px;">
              <button type="button" class="step-pill ${!useS2 ? 'active' : ''}" onclick="activeInspectScenario='scenario1'; renderRightCanvas();">
                Scenario 1: TrendExplanationCanvas (${s1Count} Nodes)
              </button>
              <button type="button" class="step-pill ${useS2 ? 'active' : ''}" onclick="activeInspectScenario='scenario2'; renderRightCanvas();">
                Scenario 2: AssetStudioCanvas (${s2Count} Nodes)
              </button>
            </div>
          </div>
        `;
        if (canvasMode === 'macro') {
          container.innerHTML = `
            <div>
              ${switcherBar}
              <h3 style="margin-top:0;">Compact LLM @macro Payload (1 Declarative Node)</h3>
              <p style="font-size:13px;color:var(--muted);">
                Instead of authoring ${targetBundle.expanded_count} raw A2UI primitive components by hand, the ADK agent emits a single <code>${targetBundle.active_macro}</code> macro node via <code>emit_a2ui</code>:
              </p>
              <pre class="code-box">${JSON.stringify(targetBundle.macro_payload, null, 2)}</pre>
            </div>
          `;
        } else {
          container.innerHTML = `
            <div>
              ${switcherBar}
              <h3 style="margin-top:0;">Lowered A2UI v1.0 Wire Payload (${targetBundle.expanded_count} Primitive Components)</h3>
              <p style="font-size:13px;color:var(--muted);">
                <code>MacroExpander.transform_to_transport()</code> expands <code>${targetBundle.active_macro}</code> in &lt;2ms into standard Gemini Enterprise composite catalog primitives (<code>Canvas</code>, <code>MaterialTabs</code>, <code>MaterialCard</code>, <code>VegaChart</code>, <code>MaterialGridList</code>, <code>MaterialTable</code>):
              </p>
              <pre class="code-box">${JSON.stringify(targetBundle.expanded_payload, null, 2)}</pre>
            </div>
          `;
        }
        return;
      }

      if (canvasMode === 'studio') {
        renderSixTabCampaignStudio(container, p);
        return;
      }

      // Demo Scenario 1: Trend Explanation Canvas ('about' vs 'engagement')
      if (scenarioTab === 'about') {
        const topVideos = (p.top_youtube_videos || []).map(v => `
          <div class="yt-card" onclick="window.open('${v.url}', '_blank')">
            <div style="display:flex;align-items:center;justify-content:space-between;font-size:11.5px;color:var(--muted);">
              <span style="display:inline-flex;align-items:center;gap:5px;">
                <span style="color:#ff0000;font-weight:700;">▶</span> ${v.channel}
              </span>
              <span>${v.age}</span>
            </div>
            <div class="yt-card-body">
              <div style="font-size:13px;font-weight:500;line-height:1.4;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden;">
                ${v.title}
              </div>
              <div class="yt-thumb-wrap">
                <img src="${v.thumbnail_url}" alt="${v.title}" />
                <div class="play-overlay">
                  <span class="material-icons-outlined">play_arrow</span>
                </div>
              </div>
            </div>
            <div style="font-size:12px;color:#3c4043;"><strong>${v.views.split(' ')[0]}</strong> views</div>
          </div>
        `).join('');

        const srcList = p.sources || [];
        const chip0 = (srcList[0] && (srcList[0].chip_label || srcList[0].publisher)) || 'Official +1';
        const chip1 = (srcList[2] && (srcList[2].chip_label || srcList[2].publisher)) || 'Youtube +1';
        const chip2 = (srcList[3] && (srcList[3].chip_label || srcList[3].publisher)) || 'Forbes +1';
        const chip3 = (srcList[5] && (srcList[5].chip_label || srcList[5].publisher)) || 'Hypebeast';

        const sourcesRows = srcList.map(s => `
          <a class="source-row" href="${s.url}" target="_blank" rel="noopener">
            <span class="pub-badge" style="background:${s.color || '#1a73e8'}">${s.badge || 'S'}</span>
            <span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${s.title}</span>
          </a>
        `).join('');

        container.innerHTML = `
          <div class="yt-top-row">${topVideos}</div>

          <div class="artifact-section">
            <p>
              ${p.executive_summary}
              <span class="source-chip" onclick="goToScenarioStep(3)">
                <span style="color:#d93025;font-weight:700;">●</span> ${chip0}
              </span>
            </p>

            <h2>Key identifiers</h2>
            <p>
              ${p.key_identifiers}
              <span class="source-chip" onclick="goToScenarioStep(3)">
                <span style="color:#ff0000;font-weight:700;">▶</span> ${chip1}
              </span>
            </p>

            <h2>User participation</h2>
            <p>
              ${p.user_participation}
              <span class="source-chip" onclick="goToScenarioStep(3)">
                <span style="color:#202124;font-weight:700;">F</span> ${chip2}
              </span>
            </p>

            <h2>Audience profile</h2>
            <p>
              ${p.audience_profile}
              <span class="source-chip" onclick="goToScenarioStep(3)">
                <span style="color:#202124;font-weight:700;">HB</span> ${chip3}
              </span>
            </p>

            <h2>Timeline</h2>
            <p>
              ${p.timeline}
              <span class="source-chip" onclick="goToScenarioStep(3)">
                <span style="color:#d93025;font-weight:700;">●</span> ${chip0}
              </span>
            </p>
          </div>

          <div class="sources-drawer" id="sourcesSectionAnchor">
            <button type="button" class="sources-toggle-btn" onclick="sourcesExpanded = !sourcesExpanded; renderRightCanvas();">
              Sources
              <span class="material-icons-outlined" style="font-size:16px;">
                ${sourcesExpanded ? 'expand_less' : 'expand_more'}
              </span>
            </button>
            ${sourcesExpanded ? `<div class="sources-list">${sourcesRows}</div>` : ''}
          </div>
        `;
        return;
      }

      // Engagement Tab (Step 4: 30-Day Trend Diagram + 40 Social Media Posts)
      const allPosts = p.social_posts || [];
      const filteredPosts = selectedPlatform === 'all'
        ? allPosts
        : allPosts.filter(item => item.platform === selectedPlatform);

      const postsHtml = filteredPosts.map(post => {
        const platIcon = post.platform === 'youtube'
          ? '<span style="color:#ff0000;font-weight:700;">▶</span>'
          : '<span style="color:#000000;font-weight:700;">♪</span>';
        return `
          <div class="post-card">
            <div>
              <div style="display:flex;align-items:center;justify-content:space-between;font-size:11px;color:var(--muted);margin-bottom:8px;">
                <span style="display:inline-flex;align-items:center;gap:4px;font-weight:500;">
                  ${platIcon} ${post.creator}
                </span>
                <span>${post.age}</span>
              </div>
              <div onclick="window.open('${post.url}', '_blank')" style="display:flex;gap:10px;align-items:flex-start;justify-content:space-between;cursor:pointer;margin-bottom:10px;">
                <div style="font-size:12.5px;font-weight:500;line-height:1.38;display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden;">
                  ${post.caption}
                </div>
                <div class="yt-thumb-wrap" style="width:66px;height:66px;">
                  <img src="${post.thumbnail_url}" alt="${post.caption}" />
                  <div class="play-overlay">
                    <span class="material-icons-outlined" style="font-size:20px;">play_arrow</span>
                  </div>
                </div>
              </div>
            </div>
            <div style="display:flex;align-items:center;justify-content:space-between;padding-top:4px;">
              <span style="font-size:12px;color:#3c4043;">
                <strong>${post.views.split(' ')[0]}</strong> views
              </span>
              <button type="button" class="comment-btn" title="Comment analysis" onclick="openCommentModal(${post.rank})">
                <span class="material-icons-outlined" style="font-size:16px;">chat_bubble_outline</span>
              </button>
            </div>
          </div>
        `;
      }).join('');

      container.innerHTML = `
        <div class="chart-box">
          <div style="display:flex;align-items:flex-start;justify-content:space-between;margin-bottom:10px;">
            <div>
              <div style="display:flex;align-items:center;gap:6px;font-size:15px;font-weight:500;">
                Trend engagement over time
                <span class="material-icons-outlined" style="font-size:16px;color:var(--muted);cursor:help;" title="Trend engagement displayed on a relative scale from 0 to 100, where 100 indicates peak engagement for the last 30 days.">info</span>
              </div>
              <div style="font-size:11.5px;color:var(--muted);margin-top:2px;">Last 30 days</div>
            </div>
            <div style="display:flex;align-items:center;gap:16px;font-size:12px;color:#3c4043;">
              <span style="display:inline-flex;align-items:center;gap:6px;">
                <span style="width:16px;height:2px;background:#4285f4;display:inline-block;"></span> Volume
              </span>
              <span style="display:inline-flex;align-items:center;gap:6px;">
                <span style="width:16px;height:2px;border-top:2px dashed #777;display:inline-block;"></span> Processing
              </span>
            </div>
          </div>
          ${buildEngagementLineChartSvg(p.volume_points || [])}
        </div>

        <div>
          <h2 style="font-size:19px;font-weight:500;margin:0 0 8px 0;">Social media posts</h2>
          <div class="platform-Filter-row">
            <button type="button" class="plat-pill ${selectedPlatform === 'all' ? 'active' : ''}" onclick="selectedPlatform='all'; renderRightCanvas();">
              All ${selectedPlatform === 'all' ? '✓' : ''} (${allPosts.length})
            </button>
            <button type="button" class="plat-pill ${selectedPlatform === 'youtube' ? 'active' : ''}" onclick="selectedPlatform='youtube'; renderRightCanvas();">
              YouTube ${selectedPlatform === 'youtube' ? '✓' : ''}
            </button>
            <button type="button" class="plat-pill ${selectedPlatform === 'tiktok' ? 'active' : ''}" onclick="selectedPlatform='tiktok'; renderRightCanvas();">
              TikTok ${selectedPlatform === 'tiktok' ? '✓' : ''}
            </button>
          </div>
          <div class="social-posts-grid">${postsHtml}</div>
        </div>
      `;
    }

    async function showStep5AssetStudio(initialSubStep) {
      activeInspectScenario = 'scenario2';
      document.getElementById('exploreView').style.display = 'none';
      document.getElementById('splitView').style.display = 'none';
      document.getElementById('assetStudioView').style.display = 'flex';
      document.getElementById('navExplore').classList.remove('active');
      document.getElementById('navChat').classList.remove('active');
      document.getElementById('navStudio').classList.add('active');
      setActiveStepPill('stepBtn5');

      if (!assetStudioData) {
        const res = await fetch('/api/asset_studio', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({use_live_gemini: false})
        });
        assetStudioData = await res.json();
      }
      if (initialSubStep) {
        assetStudioSubStep = initialSubStep;
      }
      syncAssetStudioSubStepPills();
      renderAssetStudioView();
    }

    function syncAssetStudioSubStepPills() {
      const map = {
        welcome: 's2SubBtnWelcome',
        drafts: 's2SubBtnDrafts',
        variants: 's2SubBtnVariants',
        inspector: 's2SubBtnInspector'
      };
      Object.entries(map).forEach(([k, id]) => {
        const el = document.getElementById(id);
        if (el) el.classList.toggle('active', assetStudioSubStep === k);
      });
    }

    function setAssetStudioSubStep(subStep) {
      assetStudioSubStep = subStep;
      syncAssetStudioSubStepPills();
      renderAssetStudioView();
    }

    function buildStudioVisualSvg(subject, metricText, aspectRatio, hasFlags, showAiLabel, imageUrl, imageModelUsed, variantObj) {
      let w = 640;
      let h = 360;
      if (aspectRatio === 'Square' || aspectRatio === '1:1') {
        w = 480;
        h = 440;
      } else if (aspectRatio === 'Vertical 4x5' || aspectRatio === '4:5') {
        w = 420;
        h = 470;
      } else if (aspectRatio === 'Vertical 9x16' || aspectRatio === '9:16') {
        w = 340;
        h = 490;
      }
      if (variantObj && variantObj.kind === 'video') {
        const videoMp4Url = variantObj.generated_video_mp4_url || '';
        const videoSvgUrl = variantObj.generated_video_svg_url || imageUrl;
        const vModel = variantObj.video_model_used || imageModelUsed || selectedVeoModel;
        const vScript = variantObj.video_script || '';
        const ytEmbed = variantObj.video_embed_url || '';
        const flagsCnt = variantObj.flags_count || 3;
        const sugCnt = variantObj.suggestions_count || 2;
        const veoNote = (assetStudioData && assetStudioData.veo_notice) || '';
        return `
          <div style="display:flex;flex-direction:column;gap:12px;">
            <div style="position:relative;border-radius:16px;overflow:hidden;border:1px solid ${hasFlags ? '#f28b82' : '#dadce0'};background:#0d1527;box-shadow:0 8px 24px rgba(0,0,0,0.08);">
              ${videoMp4Url ? `
                <video controls autoplay loop muted playsinline style="width:100%;max-height:360px;display:block;background:#000;">
                  <source src="${videoMp4Url}" type="video/mp4" />
                </video>
              ` : (videoSvgUrl ? `
                <img src="${videoSvgUrl}" alt="${escapeHtml(subject)} Veo Video Ad" style="width:100%;max-height:360px;object-fit:cover;display:block;" />
              ` : '')}
              <div style="position:absolute;top:12px;left:12px;background:rgba(15,23,42,0.85);color:#fff;padding:5px 12px;border-radius:99px;font-size:11.5px;font-weight:600;display:inline-flex;align-items:center;gap:6px;pointer-events:none;">
                <span class="material-icons-outlined" style="font-size:15px;color:#8ab4f8;">videocam</span>
                🎬 Video Model: ${escapeHtml(vModel)} · SynthID
              </div>
              <div style="position:absolute;top:12px;right:12px;background:${hasFlags ? '#fce8e6' : '#e6f4ea'};color:${hasFlags ? '#c5221f' : '#137333'};border:1px solid ${hasFlags ? '#f28b82' : '#81c995'};padding:4px 12px;border-radius:99px;font-size:11.5px;font-weight:700;pointer-events:none;">
                ${hasFlags ? `⚠️ ${flagsCnt} Critical · ${sugCnt} Suggestion Flags` : '✓ Brand Safe · Aligned'}
              </div>
            </div>
            ${veoNote && !videoMp4Url ? `
              <div style="background:#fef7e0;border:1px solid #fde293;border-radius:10px;padding:8px 12px;font-size:11.5px;color:#8a4b00;">
                <strong>Veo MP4 Notice:</strong> ${escapeHtml(veoNote)} (Showing animated storyboard fallback.)
              </div>
            ` : ''}
            ${vScript ? `
              <div style="background:#f8fafd;border:1px solid #d3e3fd;border-radius:12px;padding:10px 14px;font-size:12px;line-height:1.5;color:#1f1f1f;">
                <div style="font-weight:600;color:#0b57d0;margin-bottom:4px;">🎬 Gemini + Veo 3-Scene Storyboard & Script</div>
                <div>${escapeHtml(vScript)}</div>
              </div>
            ` : ''}
            ${ytEmbed ? `
              <details style="border:1px solid #dadce0;border-radius:12px;padding:8px 12px;background:#fff;">
                <summary style="cursor:pointer;font-size:12px;font-weight:600;color:#0b57d0;">▶ Play Grounded YouTube Reference Video (${subject})</summary>
                <div style="margin-top:8px;border-radius:10px;overflow:hidden;">
                  <iframe width="100%" height="220" src="${ytEmbed}" title="Grounded YouTube Video" frameborder="0" allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe>
                </div>
              </details>
            ` : ''}
          </div>
        `;
      }
      const badgeColor = hasFlags ? '#d93025' : '#0b57d0';
      const flagCallout = hasFlags ? `
        <g transform="translate(${w - 228}, 16)">
          <rect x="0" y="0" width="212" height="30" rx="15" fill="#fce8e6" stroke="#f28b82" stroke-width="1.2"/>
          <circle cx="16" cy="15" r="5" fill="#d93025"/>
          <text x="28" y="19" font-family="Google Sans, sans-serif" font-size="11.2" font-weight="700" fill="#c5221f">3 Critical · 2 Suggestion Flags</text>
        </g>
      ` : `
        <g transform="translate(${w - 175}, 16)">
          <rect x="0" y="0" width="157" height="30" rx="15" fill="#e6f4ea" stroke="#81c995" stroke-width="1.2"/>
          <circle cx="16" cy="15" r="5" fill="#137333"/>
          <text x="28" y="19" font-family="Google Sans, sans-serif" font-size="11.5" font-weight="700" fill="#137333">Brand Safe · Aligned</text>
        </g>
      `;
      const imgModelBadgeLabel = imageModelUsed
        ? `🎨 ${imageModelUsed} · SynthID`
        : '✨ AI Label · SynthID Verified';
      const aiBadge = showAiLabel ? `
        <g transform="translate(18, ${h - 38})">
          <rect x="0" y="0" width="${imageModelUsed ? 310 : 186}" height="26" rx="13" fill="#202124" opacity="0.82"/>
          <text x="14" y="17" font-family="Google Sans, sans-serif" font-size="10.8" font-weight="500" fill="#ffffff">${String(imgModelBadgeLabel).slice(0, 48)}</text>
        </g>
      ` : '';
      const isGroundedLabubuStudio = Boolean(
        imageUrl && imageUrl.startsWith('data:image/jpeg;base64,') && /labubu/i.test(String(subject)) && w === 640
      );
      const bgLayer = imageUrl ? `
        <image href="${imageUrl}" x="0" y="0" width="${w}" height="${h}" preserveAspectRatio="${isGroundedLabubuStudio ? 'none' : 'xMidYMid slice'}" />
      ` : `
        <!-- Studio Plinth & Soft Shadows -->
        <ellipse cx="${w * 0.54}" cy="${h * 0.80}" rx="${w * 0.34}" ry="26" fill="#b8c4d4" opacity="0.55"/>
        <rect x="${w * 0.22}" y="${h * 0.72}" width="${w * 0.64}" height="36" rx="10" fill="#ffffff" stroke="#d2dae4" stroke-width="1.2"/>

        <!-- 3D Google Brand Geometric Sculptures on Plinth -->
        <path d="M ${w * 0.30} ${h * 0.72} A 54 54 0 0 1 ${w * 0.48} ${h * 0.72} Z" fill="url(#studioGreenArch)"/>
        <rect x="${w * 0.46}" y="${h * 0.45}" width="72" height="96" rx="14" fill="url(#studioRedCyl)"/>
        <rect x="${w * 0.58}" y="${h * 0.54}" width="68" height="68" rx="12" transform="rotate(-8 ${w * 0.61} ${h * 0.60})" fill="url(#studioYellowCube)"/>
        <circle cx="${w * 0.42}" cy="${h * 0.56}" r="42" fill="url(#studioBlueSphere)"/>
      `;
      const uiCardOverlay = isGroundedLabubuStudio ? `
        <!-- Dynamic Title Inside Grounded Labubu Studio UI Card  -->
        <text x="88" y="232" font-family="Google Sans, sans-serif" font-size="15.5" font-weight="600" fill="#202124">
          ${String(subject).slice(0, 22)}
        </text>
      ` : `
        <!-- Floating UI Metric Card (Upper-Left Studio Overlay) -->
        <g transform="translate(24, 24)">
          <rect x="0" y="0" width="236" height="106" rx="16" fill="#ffffff" fill-opacity="0.95" stroke="${hasFlags ? '#f28b82' : '#d3e3fd'}" stroke-width="1.5"/>
          <text x="18" y="30" font-family="Google Sans, sans-serif" font-size="13.5" font-weight="700" fill="${badgeColor}">
            ${String(subject).slice(0, 24)}
          </text>
          <text x="18" y="48" font-family="Google Sans, sans-serif" font-size="11" fill="#5f6368">
            Demand Gen · Brand Studio+
          </text>
          <rect x="18" y="60" width="84" height="30" rx="8" fill="#e6f4ea"/>
          <text x="28" y="80" font-family="Google Sans, sans-serif" font-size="15" font-weight="700" fill="#137333">
            ↗ ${metricText || '+14%'}
          </text>
          <!-- Mini Trend Sparkline inside UI Card -->
          <polyline fill="none" stroke="#137333" stroke-width="2.2" stroke-linecap="round" points="116,84 134,78 152,80 172,69 192,64 212,56"/>
          <circle cx="212" cy="56" r="3.5" fill="#137333"/>
        </g>
      `;
      return `
        <svg width="100%" viewBox="0 0 ${w} ${h}" style="max-height:390px;display:block;border-radius:16px;background:linear-gradient(145deg, #f3f5f8 0%, #e4e9f2 55%, #d6dfec 100%);border:1px solid #dadce0;box-shadow:0 8px 24px rgba(0,0,0,0.06);">
          <defs>
            <radialGradient id="studioBlueSphere" cx="35%" cy="30%" r="65%">
              <stop offset="0%" stop-color="#8ab4f8"/>
              <stop offset="55%" stop-color="#4285f4"/>
              <stop offset="100%" stop-color="#174ea6"/>
            </radialGradient>
            <linearGradient id="studioRedCyl" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#f28b82"/>
              <stop offset="55%" stop-color="#ea4335"/>
              <stop offset="100%" stop-color="#a50e0e"/>
            </linearGradient>
            <linearGradient id="studioYellowCube" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#fde293"/>
              <stop offset="60%" stop-color="#fbbc04"/>
              <stop offset="100%" stop-color="#ea8600"/>
            </linearGradient>
            <linearGradient id="studioGreenArch" x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stop-color="#81c995"/>
              <stop offset="60%" stop-color="#34a853"/>
              <stop offset="100%" stop-color="#0d652d"/>
            </linearGradient>
          </defs>

          ${bgLayer}
          ${uiCardOverlay}

          <!-- Google 4-Color G Emblem in Bottom-Right Safe Zone (or Missing Warning if Flagged) -->
          <g transform="translate(${w - 64}, ${h - 54})">
            <rect x="0" y="0" width="44" height="36" rx="10" fill="#ffffff" fill-opacity="0.94" stroke="${hasFlags ? '#f28b82' : '#dadce0'}" stroke-width="1.2"/>
            <circle cx="15" cy="18" r="4" fill="#4285f4"/>
            <circle cx="22" cy="12" r="4" fill="#ea4335"/>
            <circle cx="29" cy="18" r="4" fill="#fbbc04"/>
            <circle cx="22" cy="24" r="4" fill="#34a853"/>
          </g>

          ${flagCallout}
          ${aiBadge}
        </svg>
      `;
    }

    async function runLiveAssetStudio(customPromptOverride) {
      const textarea = document.getElementById('s2PromptTextarea');
      const quickInput = document.getElementById('s2QuickPromptInput');
      const promptText = customPromptOverride
        || (textarea && textarea.value.trim())
        || (quickInput && quickInput.value.trim())
        || (assetStudioData && assetStudioData.prompt)
        || 'Generate a set of assets for a Demand Gen single image ad to promote Labubu 2027 Launch for Ads following the Brand Guidelines and using the selected Templates and References.';

      const useLive = document.getElementById('s2LiveGeminiToggle')
        ? document.getElementById('s2LiveGeminiToggle').checked
        : true;

      const submitBtnIds = ['s2QuickSubmitBtn', 's2DraftSubmitBtn', 's2VariantSubmitBtn'];
      const prevBtnLabels = {};
      submitBtnIds.forEach(id => {
        const btn = document.getElementById(id);
        if (btn) {
          prevBtnLabels[id] = btn.innerHTML;
          btn.disabled = true;
          btn.textContent = '⏳ Calling Backend...';
        }
      });

      const statusBanner = document.getElementById('s2LiveStatusBanner');
      if (statusBanner) {
        statusBanner.style.display = 'flex';
        statusBanner.style.background = '#f0f4f9';
        statusBanner.style.color = '#0b57d0';
        statusBanner.innerHTML = `
          <span class="material-icons-outlined" style="font-size:18px;color:#0b57d0;">autorenew</span>
          <span>Calling backend <code>POST /api/asset_studio</code> for <strong>${escapeHtml(promptText.slice(0, 80))}</strong> (${escapeHtml(s2SelectedFormat)} · ${escapeHtml(s2SelectedGuideline)} · ${escapeHtml(s2SelectedLanguage)})...</span>
        `;
      }

      let parsedData;
      try {
        const res = await fetch('/api/asset_studio', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            prompt: promptText,
            ad_format: s2SelectedFormat,
            brand_guideline: s2SelectedGuideline,
            language: s2SelectedLanguage,
            selected_templates: Array.from(s2SelectedTemplates),
            uploaded_references: s2UploadedRefs,
            use_live_gemini: useLive,
            gemini_model: selectedGeminiModel,
            image_model: selectedImageModel,
            veo_model: selectedVeoModel,
            enable_live_veo: s2EnableLiveVeo
          })
        });
        parsedData = await res.json();
        if (!res.ok || parsedData.error) {
          throw new Error(parsedData.error || `HTTP ${res.status}`);
        }
      } catch (err) {
        console.error('POST /api/asset_studio failed:', err);
        submitBtnIds.forEach(id => {
          const btn = document.getElementById(id);
          if (btn && prevBtnLabels[id] != null) {
            btn.disabled = false;
            btn.innerHTML = prevBtnLabels[id];
          }
        });
        if (statusBanner) {
          statusBanner.style.display = 'flex';
          statusBanner.style.background = '#fce8e6';
          statusBanner.style.color = '#c5221f';
          statusBanner.innerHTML = `<strong>Backend request failed:</strong> ${escapeHtml(err.message || err)}`;
        }
        return;
      }

      assetStudioData = parsedData;
      updateBackendStatusBadge(assetStudioData);
      s2SelectedFormat = assetStudioData.ad_format || s2SelectedFormat;
      s2SelectedGuideline = assetStudioData.brand_guideline || s2SelectedGuideline;
      s2SelectedLanguage = assetStudioData.language || s2SelectedLanguage;
      const isVideoFmt = /video|youtube|shorts/i.test(s2SelectedFormat) || /video|shorts|reel/i.test(promptText);
      if (isVideoFmt) {
        const vidIdx = (assetStudioData.variants || []).findIndex(v => v.kind === 'video');
        s2SelectedVariantIdx = vidIdx >= 0 ? vidIdx : 2;
        s2RightVariantTab = 'video';
      } else {
        s2SelectedVariantIdx = 2;
        s2RightVariantTab = 'images';
      }
      assetStudioSubStep = 'variants';
      syncAssetStudioSubStepPills();
      renderAssetStudioView();
    }

    async function remixAssetWithLiveGemini() {
      const modInput = document.getElementById('s2ModifyAssetInput');
      const modInstruction = (modInput && modInput.value.trim()) || 'Modify this asset to resolve all brand compliance flags';
      const baseSubject = (assetStudioData && assetStudioData.subject) || 'Campaign Creative';
      const fullPrompt = `${baseSubject} — ${modInstruction}`;
      const btn = document.getElementById('s2ModifyWithGeminiBtn');
      const prevLabel = btn ? btn.textContent : '';
      if (btn) {
        btn.disabled = true;
        btn.textContent = '⏳ Calling Backend...';
      }
      let parsedData;
      try {
        const res = await fetch('/api/asset_studio', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            prompt: fullPrompt,
            ad_format: s2SelectedFormat,
            brand_guideline: s2SelectedGuideline,
            language: s2SelectedLanguage,
            selected_templates: Array.from(s2SelectedTemplates),
            uploaded_references: s2UploadedRefs,
            use_live_gemini: true,
            gemini_model: selectedGeminiModel,
            image_model: selectedImageModel,
            veo_model: selectedVeoModel,
            enable_live_veo: s2EnableLiveVeo
          })
        });
        parsedData = await res.json();
        if (!res.ok || parsedData.error) {
          throw new Error(parsedData.error || `HTTP ${res.status}`);
        }
      } catch (err) {
        console.error('Remix POST /api/asset_studio failed:', err);
        if (btn) {
          btn.disabled = false;
          btn.textContent = prevLabel || 'Modify with Gemini ↑';
        }
        return;
      }
      const prevVersions = (assetStudioData && assetStudioData.versions) ? assetStudioData.versions.slice() : [];
      assetStudioData = parsedData;
      updateBackendStatusBadge(assetStudioData);
      const newVerNum = prevVersions.length + 1;
      prevVersions.unshift({
        version_id: `v${newVerNum}.0`,
        label: `v${newVerNum}.0 — Remix (${assetStudioData.model_used})`,
        flags_badge: '0 Flags · Aligned',
        timestamp: 'Just now',
        author: 'Creative Asset Studio (ComplianceReviewAgent)',
        notes: `Asset remix for: "${modInstruction}". Processed via ${assetStudioData.model_used}.`
      });
      assetStudioData.versions = prevVersions;
      if (assetStudioData.variants && assetStudioData.variants[s2SelectedVariantIdx]) {
        assetStudioData.variants[s2SelectedVariantIdx].status = 'Aligned';
        assetStudioData.variants[s2SelectedVariantIdx].flags_count = 0;
      }
      assetStudioSubStep = 'inspector';
      syncAssetStudioSubStepPills();
      renderAssetStudioView();
    }

    function selectDraftPreset(draftId) {
      if (!assetStudioData || !assetStudioData.drafts) return;
      const d = assetStudioData.drafts.find(item => item.id === draftId);
      if (!d) return;
      s2SelectedFormat = d.ad_format;
      s2SelectedGuideline = d.brand_guideline;
      assetStudioData.prompt = d.prompt;
      assetStudioData.subject = d.subject;
      renderAssetStudioView();
    }

    function toggleTemplateSelection(tplId) {
      if (s2SelectedTemplates.has(tplId)) {
        if (s2SelectedTemplates.size > 1) s2SelectedTemplates.delete(tplId);
      } else {
        s2SelectedTemplates.add(tplId);
      }
      renderAssetStudioView();
    }

    function selectAssetVariant(idx, openInspector) {
      s2SelectedVariantIdx = idx;
      if (openInspector) {
        assetStudioSubStep = 'inspector';
        syncAssetStudioSubStepPills();
      }
      renderAssetStudioView();
    }

    function recordAssetFeedback(category, vote) {
      s2FeedbackState[category] = vote;
      renderAssetStudioView();
    }

    function copyAllComplianceChecks() {
      if (!assetStudioData || !assetStudioData.compliance_checks) return;
      const lines = assetStudioData.compliance_checks.map(c =>
        `[${c.status.toUpperCase()}] ${c.category} — ${c.title}: ${c.detail} (Source: ${c.source_title} - ${c.source_url})`
      );
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(lines.join('\\n\\n'));
      }
      const btn = document.getElementById('s2CopyAllBtn');
      if (btn) {
        btn.innerHTML = '<span class="material-icons-outlined" style="font-size:15px;">check</span> Copied 12 Checks!';
        setTimeout(() => {
          const b = document.getElementById('s2CopyAllBtn');
          if (b) b.innerHTML = '<span class="material-icons-outlined" style="font-size:15px;">content_copy</span> Copy all';
        }, 1800);
      }
    }

    function uploadNewAssetVersion(sourceLabel) {
      if (!assetStudioData) return;
      s2UploadVersionDropdownOpen = false;
      const newVer = {
        version_id: `v${(assetStudioData.versions.length + 1)}.0`,
        label: `v${(assetStudioData.versions.length + 1)}.0 — Remediated Upload (${sourceLabel})`,
        flags_badge: '0 Flags · Aligned',
        timestamp: 'Just now',
        author: `Marketer (${sourceLabel})`,
        notes: `Uploaded remediated Horizontal (1.91:1) asset via ${sourceLabel}: replaced red text with Dark Gray (#202124), cleared safe-zone clutter, and restored standard Google 4-color G emblem.`
      };
      assetStudioData.versions.unshift(newVer);
      if (assetStudioData.variants && assetStudioData.variants[s2SelectedVariantIdx]) {
        assetStudioData.variants[s2SelectedVariantIdx].status = 'Aligned';
        assetStudioData.variants[s2SelectedVariantIdx].flags_count = 0;
      }
      s2InspectorTab = 'versions';
      renderAssetStudioView();
    }

    function openUploadAssetsModal() {
      const m = document.getElementById('uploadAssetsModal');
      if (assetStudioData) {
        const bgSel = document.getElementById('modalBrandGuidelineSelect');
        if (bgSel && !bgSel.options.length) {
          bgSel.innerHTML = (assetStudioData.brand_guidelines || [])
            .map(g => `<option value="${escapeHtml(g.name)}" ${g.name === s2SelectedGuideline ? 'selected' : ''}>${escapeHtml(g.name)}</option>`)
            .join('');
        }
        const langSel = document.getElementById('modalLanguageSelect');
        if (langSel && !langSel.options.length) {
          langSel.innerHTML = (assetStudioData.supported_languages || ['English (US)'])
            .map(l => `<option value="${escapeHtml(l)}" ${l === s2SelectedLanguage ? 'selected' : ''}>${escapeHtml(l)}</option>`)
            .join('');
        }
      }
      if (m) m.style.display = 'flex';
    }

    function closeUploadAssetsModal() {
      const m = document.getElementById('uploadAssetsModal');
      if (m) m.style.display = 'none';
    }

    function handleModalFileSelect(ev) {
      const files = ev.target.files;
      const listEl = document.getElementById('modalSelectedFilesList');
      if (!files || !files.length || !listEl) return;
      const names = Array.from(files).map(f => `${f.name} (${Math.max(1, Math.round(f.size / 1024))} KB)`);
      listEl.innerHTML = names.map(n => `<div>✓ Selected: <strong>${n}</strong></div>`).join('');
      listEl.dataset.pendingFiles = JSON.stringify(names);
    }

    function submitUploadNewAssetsModal() {
      const listEl = document.getElementById('modalSelectedFilesList');
      const customType = document.getElementById('uploadCustomTypeInput').value.trim() || 'Brand Reference';
      const pending = listEl && listEl.dataset.pendingFiles
        ? JSON.parse(listEl.dataset.pendingFiles)
        : [`${(assetStudioData && assetStudioData.subject) || 'Labubu_2027'}_Product_Hero_Ref.png (420 KB)`];
      pending.forEach(name => {
        s2UploadedRefs.push({name, type: customType});
      });
      closeUploadAssetsModal();
      s2TemplatesDrawerOpen = true;
      s2DrawerTab = 'references';
      renderAssetStudioView();
    }

    function renderAssetStudioView() {
      const container = document.getElementById('assetStudioBody');
      if (!container || !assetStudioData) return;

      const d = assetStudioData;
      const formats = d.ad_formats || [];
      const guidelines = d.brand_guidelines || [];
      const languages = d.supported_languages || ['English (US)'];
      const currentSpec = formats.find(f => f.name === s2SelectedFormat) || d.format_spec || {};
      const currentBrand = guidelines.find(g => g.name === s2SelectedGuideline) || d.brand_spec || {};
      const variants = d.variants || [];
      const imageVariants = variants.filter(v => v.kind === 'image');
      const videoVariants = variants.filter(v => v.kind === 'video');
      const textVariants = variants.filter(v => v.kind === 'text');
      const selectedVar = variants[s2SelectedVariantIdx] || imageVariants[2] || imageVariants[0] || {};

      // Sub-step 2.1: Welcome Hub (Screenshot 2.1)
      if (assetStudioSubStep === 'welcome') {
        container.innerHTML = `
          <div style="max-width:980px;margin:0 auto;padding:28px 24px;">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:28px;padding-bottom:14px;border-bottom:1px solid var(--border);">
              <div style="display:flex;align-items:center;gap:10px;">
                <span class="material-icons-outlined" style="color:var(--primary);font-size:24px;">auto_awesome_mosaic</span>
                <span style="font-size:18px;font-weight:600;">Creative Asset Studio</span>
                <span style="font-size:11px;background:#e8f0fe;color:#1967d2;padding:2px 8px;border-radius:99px;font-weight:600;">Experimental</span>
              </div>
              <div style="display:flex;align-items:center;gap:10px;">
                <div style="display:flex;align-items:center;gap:6px;background:#fff;border:1px solid #dadce0;border-radius:99px;padding:6px 14px;font-size:12.5px;color:var(--muted);">
                  <span class="material-icons-outlined" style="font-size:16px;">search</span>
                  <span>Search conversations</span>
                </div>
                <button type="button" onclick="setAssetStudioSubStep('drafts')" style="background:var(--primary);color:#fff;border:none;border-radius:99px;padding:8px 16px;font-size:12.5px;font-weight:500;cursor:pointer;display:inline-flex;align-items:center;gap:6px;">
                  <span class="material-icons-outlined" style="font-size:16px;">add</span> Start a new chat
                </button>
              </div>
            </div>

            <div style="text-align:center;margin:32px 0 36px 0;">
              <h1 style="font-size:34px;font-weight:400;margin:0 0 10px 0;color:#1f1f1f;">
                Welcome back, <span style="background:linear-gradient(90deg,#1a73e8,#9334e6);-webkit-background-clip:text;-webkit-text-fill-color:transparent;font-weight:600;">Marketer!</span>
              </h1>
              <p style="font-size:16px;color:var(--muted);margin:0;">
                Generate brand-safe multi-format ad creatives, enforce grounded Product Area guidelines, and audit Brand & Legal compliance in real time.
              </p>
            </div>

            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-bottom:32px;">
              <div onclick="setAssetStudioSubStep('drafts')" style="background:#fff;border:1px solid #dadce0;border-radius:18px;padding:22px;cursor:pointer;transition:all 0.15s;box-shadow:0 2px 8px rgba(0,0,0,0.03);">
                <div style="width:40px;height:40px;border-radius:12px;background:#e8f0fe;color:#1967d2;display:flex;align-items:center;justify-content:center;margin-bottom:14px;">
                  <span class="material-icons-outlined">brush</span>
                </div>
                <div style="font-size:15.5px;font-weight:600;margin-bottom:6px;">1. Generate Campaign Assets</div>
                <div style="font-size:13px;color:var(--muted);line-height:1.5;">
                  Compose structured multi-condition prompts across 15 ad formats, 20 grounded PA Brand Guidelines, and 4 aspect-ratio templates.
                </div>
                <div style="margin-top:12px;font-size:12.5px;color:var(--primary);font-weight:600;">Open Composer & Drafts →</div>
              </div>

              <div onclick="setAssetStudioSubStep('variants')" style="background:#fff;border:1px solid #dadce0;border-radius:18px;padding:22px;cursor:pointer;transition:all 0.15s;box-shadow:0 2px 8px rgba(0,0,0,0.03);">
                <div style="width:40px;height:40px;border-radius:12px;background:#fef7e0;color:#b06000;display:flex;align-items:center;justify-content:center;margin-bottom:14px;">
                  <span class="material-icons-outlined">Collections</span>
                </div>
                <div style="font-size:15.5px;font-weight:600;margin-bottom:6px;">2. Preview & Localize 8 Variants</div>
                <div style="font-size:13px;color:var(--muted);line-height:1.5;">
                  Inspect Horizontal, Square, 4x5, and 9x16 studio renders plus character-validated copy across 82 global languages.
                </div>
                <div style="margin-top:12px;font-size:12.5px;color:var(--primary);font-weight:600;">Open Output Variants →</div>
              </div>

              <div onclick="setAssetStudioSubStep('inspector')" style="background:#fff;border:1px solid #dadce0;border-radius:18px;padding:22px;cursor:pointer;transition:all 0.15s;box-shadow:0 2px 8px rgba(0,0,0,0.03);">
                <div style="width:40px;height:40px;border-radius:12px;background:#fce8e6;color:#c5221f;display:flex;align-items:center;justify-content:center;margin-bottom:14px;">
                  <span class="material-icons-outlined">verified_user</span>
                </div>
                <div style="font-size:15.5px;font-weight:600;margin-bottom:6px;">3. Audit 12 Grounded Compliance Checks</div>
                <div style="font-size:13px;color:var(--muted);line-height:1.5;">
                  Filter Critical vs. Aligned checks, inspect official Google Brand & Ads policy links, upload remediated versions, and view AI provenance.
                </div>
                <div style="margin-top:12px;font-size:12.5px;color:var(--primary);font-weight:600;">Open Compliance Inspector →</div>
              </div>
            </div>

            <div style="background:#fff;border:1.5px solid #a8c7fa;border-radius:20px;padding:16px 20px;box-shadow:0 4px 16px rgba(11,87,208,0.06);">
              <div style="font-size:12px;color:#0b57d0;font-weight:600;margin-bottom:8px;">Quick Start with Creative Asset Studio Agent</div>
              <form onsubmit="event.preventDefault(); runLiveAssetStudio();" style="display:flex;gap:10px;align-items:center;">
                <input id="s2QuickPromptInput" type="text" value="${d.prompt.replace(/"/g, '&quot;')}" style="flex:1;border:1px solid #dadce0;border-radius:99px;padding:10px 16px;font-size:13.5px;outline:none;" />
                <button id="s2QuickSubmitBtn" type="submit" style="background:var(--primary);color:#fff;border:none;border-radius:99px;padding:10px 20px;font-size:13px;font-weight:600;cursor:pointer;white-space:nowrap;">
                  Generate via Gemini ↑
                </button>
              </form>
              <div id="s2LiveStatusBanner" style="display:none;margin-top:10px;background:#f0f4f9;border-radius:10px;padding:8px 12px;font-size:12px;color:#0b57d0;align-items:center;gap:8px;"></div>
            </div>
          </div>
        `;
        return;
      }

      // Sub-step 2.2: Your Drafts & Multi-Condition Prompt Composer + Templates/References Drawer (Screenshots 2.2, 2.3, 2.4)
      if (assetStudioSubStep === 'drafts') {
        const draftsHtml = (d.drafts || []).map(dr => `
          <div onclick="selectDraftPreset('${dr.id}')" style="background:#fff;border:${d.subject === dr.subject ? '2px solid #0b57d0' : '1px solid #dadce0'};border-radius:16px;padding:16px;cursor:pointer;transition:all 0.15s;">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px;">
              <span style="font-size:11px;font-weight:600;background:#e8f0fe;color:#1967d2;padding:2px 8px;border-radius:99px;">${dr.ad_format}</span>
              <span style="font-size:11px;color:var(--muted);">${dr.updated}</span>
            </div>
            <div style="font-size:14.5px;font-weight:600;margin-bottom:4px;color:#1f1f1f;">${dr.title}</div>
            <div style="font-size:12px;color:var(--muted);margin-bottom:10px;">${dr.subtitle} · Guideline: <strong>${dr.brand_guideline}</strong></div>
            <div style="font-size:12px;color:#0b57d0;font-weight:500;">Load into Prompt Composer →</div>
          </div>
        `).join('');

        const formatOptions = formats.map(f =>
          `<option value="${f.name}" ${f.name === s2SelectedFormat ? 'selected' : ''}>${f.name} (${f.ratios})</option>`
        ).join('');

        const guidelineOptions = guidelines.map(g =>
          `<option value="${g.name}" ${g.name === s2SelectedGuideline ? 'selected' : ''}>Brand Guidelines: ${g.name}</option>`
        ).join('');

        const templatesCatalog = [
          {id: 'Image_Horizontal', label: 'Image_Horizontal', ratio: '1.91:1 (1200×628)', desc: 'Landscape Feed & Discover Banner'},
          {id: 'Image_Square', label: 'Image_Square', ratio: '1:1 (1200×1200)', desc: 'Universal Carousel & Square Feed'},
          {id: 'Image_Vertical_4x5', label: 'Image_Vertical_4x5', ratio: '4:5 (960×1200)', desc: 'Mobile Feed Portrait Safe-Zone'},
          {id: 'Image_Vertical_9x16', label: 'Image_Vertical_9x16', ratio: '9:16 (1080×1920)', desc: 'YouTube Shorts & Full-Screen Vertical'}
        ];

        const drawerHtml = s2TemplatesDrawerOpen ? `
          <div style="width:360px;background:#fff;border-left:1px solid var(--border);padding:18px;display:flex;flex-direction:column;gap:14px;flex-shrink:0;">
            <div style="display:flex;align-items:center;justify-content:space-between;">
              <div style="display:flex;gap:6px;background:#f0f4f9;padding:4px;border-radius:99px;">
                <button type="button" onclick="s2DrawerTab='templates'; renderAssetStudioView();" style="border:none;background:${s2DrawerTab === 'templates' ? '#fff' : 'transparent'};padding:6px 14px;border-radius:99px;font-size:12.5px;font-weight:600;cursor:pointer;">
                  Templates (${s2SelectedTemplates.size})
                </button>
                <button type="button" onclick="s2DrawerTab='references'; renderAssetStudioView();" style="border:none;background:${s2DrawerTab === 'references' ? '#fff' : 'transparent'};padding:6px 14px;border-radius:99px;font-size:12.5px;font-weight:600;cursor:pointer;">
                  References (${4 + s2UploadedRefs.length})
                </button>
              </div>
              <button type="button" onclick="s2TemplatesDrawerOpen=false; renderAssetStudioView();" style="border:none;background:transparent;cursor:pointer;color:var(--muted);">
                <span class="material-icons-outlined" style="font-size:18px;">close</span>
              </button>
            </div>

            ${s2DrawerTab === 'templates' ? `
              <div style="font-size:12px;color:var(--muted);">
                Select spatial layout templates to enforce safe zones, UI metric cards, and logo placement:
              </div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
                ${templatesCatalog.map(t => {
                  const checked = s2SelectedTemplates.has(t.id);
                  return `
                    <div onclick="toggleTemplateSelection('${t.id}')" style="border:${checked ? '2px solid #0b57d0' : '1px solid #dadce0'};background:${checked ? '#f8fafd' : '#fff'};border-radius:12px;padding:10px;cursor:pointer;">
                      <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;">
                        <span style="font-size:11.5px;font-weight:600;color:#1f1f1f;">${t.label}</span>
                        <span class="material-icons-outlined" style="font-size:16px;color:${checked ? '#0b57d0' : '#9aa0a6'};">
                          ${checked ? 'check_box' : 'check_box_outline_blank'}
                        </span>
                      </div>
                      <div style="height:56px;background:#eef3fc;border:1px dashed #8ab4f8;border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:10.5px;color:#0b57d0;font-weight:600;margin-bottom:6px;">
                        ${t.ratio}
                      </div>
                      <div style="font-size:10.5px;color:var(--muted);line-height:1.35;">${t.desc}</div>
                    </div>
                  `;
                }).join('')}
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;margin-top:auto;padding-top:10px;border-top:1px solid #edf0f2;">
                <button type="button" onclick="openUploadAssetsModal()" style="border:1px solid #dadce0;background:#fff;border-radius:99px;padding:7px 14px;font-size:12px;font-weight:500;cursor:pointer;">
                  + Upload new
                </button>
                <button type="button" onclick="s2TemplatesDrawerOpen=false; renderAssetStudioView();" style="background:var(--primary);color:#fff;border:none;border-radius:99px;padding:7px 16px;font-size:12px;font-weight:600;cursor:pointer;">
                  Add to prompt (${s2SelectedTemplates.size})
                </button>
              </div>
            ` : `
              <div style="font-size:12px;color:var(--muted);">
                Attach product hero shots, style references, or moodboards for multimodal conditioning:
              </div>
              <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;">
                ${[1, 2, 3, 4].map(n => `
                  <div onclick="openUploadAssetsModal()" style="border:1.5px dashed #a8c7fa;background:#f8fafd;border-radius:12px;padding:14px;text-align:center;cursor:pointer;">
                    <span class="material-icons-outlined" style="font-size:22px;color:#0b57d0;">add_photo_alternate</span>
                    <div style="font-size:12px;font-weight:600;margin-top:4px;">Reference ${n}</div>
                    <div style="font-size:10.5px;color:var(--muted);">Click to attach</div>
                  </div>
                `).join('')}
              </div>
              ${s2UploadedRefs.length ? `
                <div style="background:#e6f4ea;border-radius:10px;padding:10px;font-size:11.5px;color:#137333;">
                  <strong>Uploaded References (${s2UploadedRefs.length}):</strong>
                  ${s2UploadedRefs.map(r => `<div style="margin-top:3px;">• ${r.name} [${r.type}]</div>`).join('')}
                </div>
              ` : ''}
              <div style="display:flex;justify-content:space-between;align-items:center;margin-top:auto;padding-top:10px;border-top:1px solid #edf0f2;">
                <button type="button" onclick="openUploadAssetsModal()" style="border:1px solid #dadce0;background:#fff;border-radius:99px;padding:7px 14px;font-size:12px;font-weight:500;cursor:pointer;">
                  + Upload new
                </button>
                <button type="button" onclick="s2TemplatesDrawerOpen=false; renderAssetStudioView();" style="background:var(--primary);color:#fff;border:none;border-radius:99px;padding:7px 16px;font-size:12px;font-weight:600;cursor:pointer;">
                  Add to prompt
                </button>
              </div>
            `}
          </div>
        ` : '';

        container.innerHTML = `
          <div style="display:flex;min-height:calc(100vh - 104px);">
            <div style="flex:1;padding:24px 32px;max-width:1040px;margin:0 auto;">
              <div style="margin-bottom:22px;">
                <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
                  <h2 style="font-size:18px;font-weight:500;margin:0;">Your drafts</h2>
                  <span style="font-size:12px;color:var(--muted);">Click any draft card to pre-fill the multi-condition prompt composer</span>
                </div>
                <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:14px;">
                  ${draftsHtml}
                </div>
              </div>

              <!-- Multi-Condition Prompt Composer Card -->
              <div style="background:#fff;border:1.5px solid #a8c7fa;border-radius:22px;padding:20px 22px;box-shadow:0 8px 28px rgba(11,87,208,0.07);">
                <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
                  <span style="font-size:12px;font-weight:600;color:#0b57d0;display:inline-flex;align-items:center;gap:6px;">
                    <span class="material-icons-outlined" style="font-size:16px;">auto_fix_high</span>
                    Multi-Condition Prompt Composer (Grounded Format Schema + PA Brand Guidelines + Spatial Templates)
                  </span>
                  <a href="${currentBrand.policy_url || 'https://support.google.com/adspolicy/answer/6020955'}" target="_blank" rel="noopener" style="font-size:11.5px;color:#0b57d0;text-decoration:none;font-weight:500;">
                    Grounded Policy: ${currentBrand.policy_title || 'Google Brand Guidelines'} ↗
                  </a>
                </div>

                <textarea id="s2PromptTextarea" rows="3" onkeydown="if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') { event.preventDefault(); runLiveAssetStudio(); }" style="width:100%;border:1px solid #dadce0;border-radius:14px;padding:12px 14px;font-family:inherit;font-size:14.5px;line-height:1.5;color:#1f1f1f;outline:none;resize:vertical;">${escapeHtml(d.prompt)}</textarea>

                <!-- Highlighted Inline Constraint Chips -->
                <div style="display:flex;flex-wrap:wrap;gap:8px;margin:10px 0 14px 0;font-size:12px;">
                  <span style="background:#e8f0fe;color:#1967d2;padding:4px 10px;border-radius:8px;font-weight:500;">
                    Ad Format: <strong>${s2SelectedFormat}</strong> (Headline ≤${currentSpec.headline_max || 40}c · Desc ≤${currentSpec.description_max || 90}c)
                  </span>
                  <span style="background:#e6f4ea;color:#137333;padding:4px 10px;border-radius:8px;font-weight:500;">
                    Brand Guideline: <strong>${s2SelectedGuideline}</strong> (${currentBrand.palette || 'Google 4-Color'})
                  </span>
                  <span style="background:#fef7e0;color:#b06000;padding:4px 10px;border-radius:8px;font-weight:500;">
                    Spatial Templates: <strong>${Array.from(s2SelectedTemplates).join(', ')}</strong>
                  </span>
                  ${s2UploadedRefs.length ? `
                    <span style="background:#f3e8fd;color:#7627bb;padding:4px 10px;border-radius:8px;font-weight:500;">
                      References Attached: <strong>${s2UploadedRefs.length}</strong>
                    </span>
                  ` : ''}
                </div>

                <!-- Model Selection Strip (Latest Gemini, Imagen / Gemini Image & Veo) -->
                <div style="display:flex;flex-wrap:wrap;align-items:center;gap:8px;margin-top:10px;padding:10px 12px;background:#f8fafd;border:1px solid #d3e3fd;border-radius:12px;font-size:11.5px;">
                  <span style="font-weight:600;color:#0b57d0;">Models:</span>
                  <label style="display:inline-flex;align-items:center;gap:4px;">
                    <span style="color:var(--muted);">Gemini</span>
                    <select id="s2GeminiModelSelect" onchange="handleModelSelectChange('gemini', this)" style="border:1px solid #dadce0;background:#fff;border-radius:99px;padding:4px 10px;font-size:11.5px;font-weight:500;cursor:pointer;">
                      ${buildModelOptionsHtml((modelCatalog && modelCatalog.gemini) || [], selectedGeminiModel)}
                    </select>
                  </label>
                  <label style="display:inline-flex;align-items:center;gap:4px;">
                    <span style="color:var(--muted);">Image</span>
                    <select id="s2ImageModelSelect" onchange="handleModelSelectChange('image', this)" style="border:1px solid #dadce0;background:#fff;border-radius:99px;padding:4px 10px;font-size:11.5px;font-weight:500;cursor:pointer;">
                      ${buildModelOptionsHtml((modelCatalog && modelCatalog.image) || [], selectedImageModel)}
                    </select>
                  </label>
                  <label style="display:inline-flex;align-items:center;gap:4px;">
                    <span style="color:var(--muted);">Veo</span>
                    <select id="s2VeoModelSelect" onchange="handleModelSelectChange('veo', this)" style="border:1px solid #dadce0;background:#fff;border-radius:99px;padding:4px 10px;font-size:11.5px;font-weight:500;cursor:pointer;">
                      ${buildModelOptionsHtml((modelCatalog && modelCatalog.veo) || [], selectedVeoModel)}
                    </select>
                  </label>
                  <label title="Calls client.aio.models.generate_videos() when live credentials are exported (~45-90s). Unchecked uses fast Gemini-directed storyboard." style="display:inline-flex;align-items:center;gap:4px;cursor:pointer;color:#0b57d0;font-weight:500;margin-left:auto;">
                    <input type="checkbox" id="s2LiveVeoToggle" ${s2EnableLiveVeo ? 'checked' : ''} onchange="s2EnableLiveVeo = this.checked;" />
                    Live Veo MP4
                  </label>
                </div>

                <!-- Composer Control Bar -->
                <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;padding-top:12px;border-top:1px solid #edf0f2;">
                  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <button type="button" onclick="openUploadAssetsModal()" title="Upload new assets or references" style="width:34px;height:34px;border-radius:50%;border:1px solid #dadce0;background:#fff;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;">
                      <span class="material-icons-outlined" style="font-size:18px;">add</span>
                    </button>

                    <select onchange="s2SelectedFormat=this.value; renderAssetStudioView();" style="border:1px solid #dadce0;background:#f8fafd;border-radius:99px;padding:7px 14px;font-size:12.5px;font-weight:500;color:#1f1f1f;cursor:pointer;">
                      ${formatOptions}
                    </select>

                    <select onchange="s2SelectedGuideline=this.value; renderAssetStudioView();" style="border:1px solid #dadce0;background:#f8fafd;border-radius:99px;padding:7px 14px;font-size:12.5px;font-weight:500;color:#1f1f1f;cursor:pointer;">
                      ${guidelineOptions}
                    </select>

                    <button type="button" onclick="s2TemplatesDrawerOpen=!s2TemplatesDrawerOpen; renderAssetStudioView();" style="border:1px solid #fbbc04;background:#fef7e0;color:#b06000;border-radius:99px;padding:7px 14px;font-size:12.5px;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;gap:4px;">
                      <span class="material-icons-outlined" style="font-size:16px;">dashboard_customize</span>
                      Templates (${s2SelectedTemplates.size}) ⌄
                    </button>
                  </div>

                  <div style="display:flex;align-items:center;gap:12px;">
                    <label style="display:inline-flex;align-items:center;gap:5px;font-size:12px;color:#0b57d0;font-weight:500;cursor:pointer;">
                      <input type="checkbox" id="s2LiveGeminiToggle" checked />
                      Live Gemini Backend
                    </label>
                    <button id="s2DraftSubmitBtn" type="button" onclick="runLiveAssetStudio()" style="background:var(--primary);color:#fff;border:none;border-radius:99px;padding:9px 20px;font-size:13px;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;gap:6px;">
                      Generate Assets with Gemini
                      <span class="material-icons-outlined" style="font-size:17px;">arrow_upward</span>
                    </button>
                  </div>
                </div>

                <div id="s2LiveStatusBanner" style="display:none;margin-top:12px;background:#f0f4f9;border-radius:10px;padding:10px 14px;font-size:12.5px;color:#0b57d0;align-items:center;gap:8px;"></div>
              </div>
            </div>
            ${drawerHtml}
          </div>
        `;
        return;
      }

      // Sub-step 2.3: Output Variants (Preview) Workspace (Screenshot 2.5)
      if (assetStudioSubStep === 'variants') {
        const langOptions = languages.map(l =>
          `<option value="${l}" ${l === s2SelectedLanguage ? 'selected' : ''}>🌐 ${l}</option>`
        ).join('');

        const ratioList = ['Horizontal', 'Square', 'Vertical 4x5', 'Vertical 9x16'];
        const ratioPills = ratioList.map(r => `
          <button type="button" class="plat-pill ${s2AspectRatioFilter === r ? 'active' : ''}" onclick="s2AspectRatioFilter='${r}'; renderAssetStudioView();">
            ${r}
          </button>
        `).join('');

        const activeHeadline = textVariants.find(t => t.aspect_ratio.includes('Headline')) || textVariants[0] || {text_value: d.subject};
        const activeDesc = textVariants.find(t => t.aspect_ratio.includes('Description')) || textVariants[2] || {text_value: ''};

        const activeListForTab = s2RightVariantTab === 'images'
          ? imageVariants
          : (s2RightVariantTab === 'video' ? videoVariants : textVariants);
        const rightListItems = activeListForTab.map(v => {
          const allIdx = variants.findIndex(item => item.id === v.id);
          const isSelected = allIdx === s2SelectedVariantIdx;
          const isCrit = v.status === 'Critical';
          const isSug = v.status === 'Suggestion';
          const badgeBg = isCrit ? '#fce8e6' : (isSug ? '#fef7e0' : '#e6f4ea');
          const badgeColor = isCrit ? '#c5221f' : (isSug ? '#b06000' : '#137333');
          const badgeLabel = isCrit
            ? `Critical (${v.flags_count || 3} Flags)`
            : (isSug ? `Suggestion (${v.suggestions_count || 2})` : 'Aligned');
          return `
            <div onclick="selectAssetVariant(${allIdx}, false)" style="border:${isSelected ? '2px solid #0b57d0' : '1px solid #dadce0'};background:${isSelected ? '#f8fafd' : '#fff'};border-radius:14px;padding:12px;cursor:pointer;margin-bottom:10px;transition:all 0.12s;">
              <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;">
                <span style="font-size:13px;font-weight:600;color:#1f1f1f;">${v.title}</span>
                <span style="font-size:11px;font-weight:600;padding:2px 9px;border-radius:99px;background:${badgeBg};color:${badgeColor};">
                  ${badgeLabel}
                </span>
              </div>
              <div style="font-size:11.5px;color:var(--muted);margin-bottom:6px;">
                ${v.aspect_ratio} · ${v.dimensions}
              </div>
              <div style="font-size:12px;color:#3c4043;line-height:1.4;margin-bottom:8px;">
                ${v.kind === 'text' ? `“<strong>${v.text_value}</strong>”` : v.caption}
              </div>
              <div style="display:flex;justify-content:space-between;align-items:center;">
                <span style="font-size:11px;color:#0b57d0;font-weight:500;">${isSelected ? '● Active in Preview' : 'Click to preview'}</span>
                <button type="button" onclick="event.stopPropagation(); selectAssetVariant(${allIdx}, true);" style="border:1px solid #a8c7fa;background:#e8f0fe;color:#0b57d0;border-radius:99px;padding:4px 10px;font-size:11px;font-weight:600;cursor:pointer;">
                  Inspect Compliance →
                </button>
              </div>
            </div>
          `;
        }).join('');

        container.innerHTML = `
          <div style="display:grid;grid-template-columns:360px 1fr 340px;height:calc(100vh - 104px);overflow:hidden;">
            <!-- Left Conversational & Feedback Column -->
            <div style="background:#fff;border-right:1px solid var(--border);padding:18px;display:flex;flex-direction:column;justify-content:space-between;overflow-y:auto;">
              <div style="display:flex;flex-direction:column;gap:14px;">
                <div style="align-self:flex-end;background:#e8f0fe;color:#041e49;padding:10px 14px;border-radius:16px 16px 4px 16px;font-size:13px;line-height:1.45;">
                  ${d.prompt}
                </div>

                <div style="background:#f8fafd;border:1px solid #d3e3fd;border-radius:16px;padding:14px;">
                  <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap;margin-bottom:6px;">
                    <span style="font-size:12.5px;font-weight:600;color:#0b57d0;">Creative Asset Studio Agent</span>
                    <span style="font-size:10.5px;${d.live_gemini_used ? 'background:#e6f4ea;color:#137333;' : (d.backend_mode === 'live_gemini_error' ? 'background:#fce8e6;color:#c5221f;' : 'background:#fef7e0;color:#b06000;')}padding:2px 8px;border-radius:99px;font-weight:600;">${escapeHtml(d.model_used)}</span>
                  </div>
                  ${!d.live_gemini_used && d.backend_notice ? `
                    <div style="font-size:11px;line-height:1.4;margin-bottom:8px;padding:6px 8px;border-radius:8px;${d.backend_mode === 'live_gemini_error' ? 'background:#fce8e6;color:#c5221f;border:1px solid #f28b82;' : 'background:#fef7e0;color:#8a4b00;border:1px solid #fde293;'}">
                      ${escapeHtml(d.backend_notice)}
                    </div>
                  ` : ''}
                  <div style="font-size:11px;font-family:'Roboto Mono',monospace;color:#0b57d0;margin-bottom:8px;">
                    ${d.subagent} → ${d.expanded_count} A2UI v1.0 nodes
                  </div>
                  <div style="font-size:12.5px;line-height:1.5;color:#1f1f1f;white-space:pre-line;margin-bottom:10px;">${d.reply}</div>
                  <a href="${d.brand_spec.policy_url}" target="_blank" rel="noopener" style="display:inline-flex;align-items:center;gap:4px;font-size:11.5px;color:#0b57d0;font-weight:600;text-decoration:none;margin-bottom:10px;">
                    <span class="material-icons-outlined" style="font-size:15px;">policy</span>
                    Grounded Source: ${d.brand_spec.policy_title} ↗
                  </a>

                  <!-- Granular Feedback Options (Image / Headline / Description) -->
                  <div style="border-top:1px solid #e1e5ea;padding-top:10px;margin-top:6px;">
                    <div style="font-size:11.5px;font-weight:600;color:#3c4043;margin-bottom:6px;">Feedback options</div>
                    ${['Image', 'Headline', 'Description'].map(cat => {
                      const v = s2FeedbackState[cat];
                      return `
                        <div style="display:flex;align-items:center;justify-content:space-between;font-size:12px;padding:3px 0;">
                          <span>${cat}</span>
                          <div style="display:flex;gap:6px;">
                            <button type="button" onclick="recordAssetFeedback('${cat}','up')" style="border:1px solid ${v==='up'?'#137333':'#dadce0'};background:${v==='up'?'#e6f4ea':'#fff'};border-radius:6px;padding:2px 6px;cursor:pointer;font-size:11px;">👍</button>
                            <button type="button" onclick="recordAssetFeedback('${cat}','down')" style="border:1px solid ${v==='down'?'#c5221f':'#dadce0'};background:${v==='down'?'#fce8e6':'#fff'};border-radius:6px;padding:2px 6px;cursor:pointer;font-size:11px;">👎</button>
                          </div>
                        </div>
                      `;
                    }).join('')}
                  </div>
                </div>
              </div>

              <div style="padding-top:12px;border-top:1px solid var(--border);">
                <form onsubmit="event.preventDefault(); const el=document.getElementById('s2VariantChatInput'); if(el && el.value.trim()) runLiveAssetStudio(el.value.trim());" style="display:flex;gap:6px;">
                  <input id="s2VariantChatInput" type="text" placeholder="Ask Creative Asset Studio to generate another campaign or product..." style="flex:1;border:1px solid #dadce0;border-radius:99px;padding:8px 12px;font-size:12.5px;outline:none;" />
                  <button id="s2VariantSubmitBtn" type="submit" style="background:var(--primary);color:#fff;border:none;border-radius:99px;padding:8px 14px;font-size:12px;font-weight:600;cursor:pointer;">
                    Send ↑
                  </button>
                </form>
              </div>
            </div>

            <!-- Center Studio Visual & Ad Preview Canvas -->
            <div style="padding:20px 24px;overflow-y:auto;display:flex;flex-direction:column;gap:14px;">
              <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;">
                <div style="display:flex;align-items:center;gap:8px;">
                  <div style="display:inline-flex;background:#e8eaed;padding:3px;border-radius:99px;">
                    <button type="button" onclick="s2PreviewMode='preview'; renderAssetStudioView();" style="border:none;background:${s2PreviewMode==='preview'?'#fff':'transparent'};padding:5px 12px;border-radius:99px;font-size:12px;font-weight:600;cursor:pointer;">Preview</button>
                    <button type="button" onclick="s2PreviewMode='all'; renderAssetStudioView();" style="border:none;background:${s2PreviewMode==='all'?'#fff':'transparent'};padding:5px 12px;border-radius:99px;font-size:12px;font-weight:600;cursor:pointer;">All assets (${variants.length})</button>
                  </div>
                  <div style="display:flex;gap:6px;">${ratioPills}</div>
                </div>

                <div style="display:flex;align-items:center;gap:8px;">
                  <select onchange="s2SelectedLanguage=this.value; runLiveAssetStudio();" style="border:1px solid #dadce0;background:#fff;border-radius:99px;padding:6px 12px;font-size:12px;font-weight:500;cursor:pointer;">
                    ${langOptions}
                  </select>
                  <button type="button" onclick="setAssetStudioSubStep('inspector')" style="background:#0b57d0;color:#fff;border:none;border-radius:99px;padding:7px 14px;font-size:12px;font-weight:600;cursor:pointer;">
                    Open Compliance Inspector (12 Checks) →
                  </button>
                </div>
              </div>

              ${s2PreviewMode === 'preview' ? `
                <div style="background:#fff;border:1px solid #dadce0;border-radius:20px;padding:20px;box-shadow:0 4px 16px rgba(0,0,0,0.04);">
                  <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
                    <div>
                      <span style="font-size:15px;font-weight:600;">${selectedVar.title || 'Image 3'}</span>
                      <span style="font-size:12px;color:var(--muted);margin-left:8px;">${s2AspectRatioFilter} · ${d.ad_format} · ${s2SelectedLanguage}</span>
                    </div>
                    <span style="font-size:11.5px;font-weight:600;padding:4px 12px;border-radius:99px;background:${selectedVar.status === 'Critical' ? '#fce8e6' : (selectedVar.status === 'Suggestion' ? '#fef7e0' : '#e6f4ea')};color:${selectedVar.status === 'Critical' ? '#c5221f' : (selectedVar.status === 'Suggestion' ? '#b06000' : '#137333')};">
                      ${selectedVar.status === 'Critical' ? `⚠️ ${selectedVar.flags_count || 3} Critical · ${selectedVar.suggestions_count || 2} Suggestion Flags` : (selectedVar.status === 'Suggestion' ? `💡 ${selectedVar.suggestions_count || 2} Suggestions` : '✓ Brand Safe · Aligned')}
                    </span>
                  </div>

                  ${buildStudioVisualSvg(d.subject, selectedVar.ui_card_metric || '+14%', s2AspectRatioFilter, selectedVar.status === 'Critical', s2AiLabelEnabled, selectedVar.generated_image_url || selectedVar.image_url, selectedVar.image_model_used, selectedVar)}

                  <!-- Demand Gen Ad Unit Copy Bar -->
                  <div style="margin-top:14px;background:#f8fafd;border:1px solid #e1e5ea;border-radius:14px;padding:14px 16px;display:flex;align-items:center;justify-content:space-between;gap:14px;">
                    <div>
                      <div style="font-size:10.5px;color:var(--muted);text-transform:uppercase;letter-spacing:0.5px;margin-bottom:3px;">
                        Sponsored · ${d.brand_guideline} · ${s2SelectedLanguage}
                      </div>
                      <div style="font-size:15px;font-weight:600;color:#1f1f1f;margin-bottom:3px;">${activeHeadline.text_value}</div>
                      <div style="font-size:13px;color:#3c4043;">${activeDesc.text_value}</div>
                    </div>
                    <button type="button" onclick="setAssetStudioSubStep('inspector')" style="background:#0b57d0;color:#fff;border:none;border-radius:99px;padding:9px 18px;font-size:12.5px;font-weight:600;white-space:nowrap;cursor:pointer;">
                      Learn More
                    </button>
                  </div>
                </div>
              ` : `
                <div style="display:grid;grid-template-columns:1fr 1fr;gap:14px;">
                  ${[...imageVariants, ...videoVariants].map((iv) => {
                    const allIdx = variants.findIndex(item => item.id === iv.id);
                    const ivBg = iv.status==='Critical'?'#fce8e6':(iv.status==='Suggestion'?'#fef7e0':'#e6f4ea');
                    const ivColor = iv.status==='Critical'?'#c5221f':(iv.status==='Suggestion'?'#b06000':'#137333');
                    return `
                      <div onclick="selectAssetVariant(${allIdx}, true)" style="background:#fff;border:1px solid #dadce0;border-radius:16px;padding:14px;cursor:pointer;">
                        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                          <strong style="font-size:13px;">${iv.title} (${iv.aspect_ratio})</strong>
                          <span style="font-size:11px;font-weight:600;padding:2px 8px;border-radius:99px;background:${ivBg};color:${ivColor};">${iv.status}</span>
                        </div>
                        ${buildStudioVisualSvg(d.subject, iv.ui_card_metric || '+14%', iv.aspect_ratio, iv.status === 'Critical', s2AiLabelEnabled, iv.generated_image_url || iv.image_url, iv.image_model_used, iv)}
                      </div>
                    `;
                  }).join('')}
                </div>
              `}
            </div>

            <!-- Right Output Asset Variants Drawer -->
            <div style="background:#fff;border-left:1px solid var(--border);padding:18px;overflow-y:auto;">
              <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;flex-wrap:wrap;gap:6px;">
                <span style="font-size:14px;font-weight:600;">Output Variants</span>
                <div style="display:inline-flex;background:#f0f4f9;padding:3px;border-radius:99px;">
                  <button type="button" onclick="s2RightVariantTab='images'; renderAssetStudioView();" style="border:none;background:${s2RightVariantTab==='images'?'#fff':'transparent'};padding:4px 8px;border-radius:99px;font-size:11px;font-weight:600;cursor:pointer;">
                    Images (${imageVariants.length})
                  </button>
                  <button type="button" onclick="s2RightVariantTab='video'; renderAssetStudioView();" style="border:none;background:${s2RightVariantTab==='video'?'#fff':'transparent'};padding:4px 8px;border-radius:99px;font-size:11px;font-weight:600;cursor:pointer;">
                    Video (${videoVariants.length})
                  </button>
                  <button type="button" onclick="s2RightVariantTab='text'; renderAssetStudioView();" style="border:none;background:${s2RightVariantTab==='text'?'#fff':'transparent'};padding:4px 8px;border-radius:99px;font-size:11px;font-weight:600;cursor:pointer;">
                    Text (${textVariants.length})
                  </button>
                </div>
              </div>
              ${rightListItems}
            </div>
          </div>
        `;
        return;
      }

      // Sub-step 2.4: Compliance, Versions & Details Inspector (Screenshots 2.6 - 2.12)
      const allChecks = d.compliance_checks || [];
      const critChecksCount = allChecks.filter(c => c.status === 'Critical').length;
      const sugChecksCount = allChecks.filter(c => c.status === 'Suggestion').length;
      const alignedChecksCount = allChecks.filter(c => c.status === 'Aligned').length;
      const filteredChecks = allChecks.filter(c => {
        if (s2ComplianceFilter !== 'All' && c.status !== s2ComplianceFilter) return false;
        if (s2CategoryFilter !== 'All' && c.category !== s2CategoryFilter) return false;
        return true;
      });

      const checksHtml = filteredChecks.map((c, idx) => {
        const isCrit = c.status === 'Critical';
        const isSug = c.status === 'Suggestion';
        const borderCol = isCrit ? '#f28b82' : (isSug ? '#fde293' : '#dadce0');
        const bgCol = isCrit ? '#fffafa' : (isSug ? '#fffdf5' : '#fff');
        const iconCol = isCrit ? '#d93025' : (isSug ? '#b06000' : '#137333');
        const iconName = isCrit ? 'error' : (isSug ? 'lightbulb' : 'check_circle');
        const pillBg = isCrit ? '#fce8e6' : (isSug ? '#fef7e0' : '#e6f4ea');
        const pillCol = isCrit ? '#c5221f' : (isSug ? '#b06000' : '#137333');
        return `
          <details ${isCrit || isSug || idx < 3 ? 'open' : ''} style="border:1px solid ${borderCol};background:${bgCol};border-radius:12px;padding:10px 12px;margin-bottom:8px;">
            <summary style="cursor:pointer;display:flex;align-items:center;justify-content:space-between;font-size:13px;font-weight:600;list-style:none;">
              <span style="display:inline-flex;align-items:center;gap:6px;">
                <span class="material-icons-outlined" style="font-size:17px;color:${iconCol};">
                  ${iconName}
                </span>
                ${c.title}
                <span style="font-size:10.5px;font-weight:500;color:var(--muted);">· ${c.category}</span>
              </span>
              <span style="font-size:11px;padding:2px 8px;border-radius:99px;background:${pillBg};color:${pillCol};">
                ${c.status}
              </span>
            </summary>
            <div style="margin-top:8px;font-size:12.5px;line-height:1.5;color:#3c4043;">
              ${c.detail}
              <div style="margin-top:6px;">
                <a href="${c.source_url}" target="_blank" rel="noopener" style="font-size:11.5px;color:#0b57d0;font-weight:600;text-decoration:none;display:inline-flex;align-items:center;gap:4px;">
                  <span class="material-icons-outlined" style="font-size:14px;">open_in_new</span>
                  Grounded Rule: ${c.source_title}
                </a>
              </div>
            </div>
          </details>
        `;
      }).join('');

      const versionsHtml = (d.versions || []).map((ver, idx) => {
        const isFlagged = String(ver.flags_badge).includes('Critical') || String(ver.flags_badge).includes('3 Flags');
        return `
          <div style="border:${idx === 0 ? '2px solid #0b57d0' : '1px solid #dadce0'};background:#fff;border-radius:14px;padding:14px;margin-bottom:10px;">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;">
              <span style="font-size:13px;font-weight:600;">${ver.label}</span>
              <span style="font-size:11px;font-weight:600;padding:2px 8px;border-radius:99px;background:${isFlagged ? '#fce8e6' : '#e6f4ea'};color:${isFlagged ? '#c5221f' : '#137333'};">
                ${ver.flags_badge} · ${ver.timestamp}
              </span>
            </div>
            <div style="font-size:11.5px;color:var(--muted);margin-bottom:6px;">Author: ${ver.author}</div>
            <div style="font-size:12.5px;color:#3c4043;line-height:1.45;">${ver.notes}</div>
          </div>
        `;
      }).join('');

      const det = d.details || {};
      const detailsHtml = `
        <div style="background:#f8fafd;border:1px solid #dadce0;border-radius:14px;padding:14px;margin-bottom:14px;">
          <table style="width:100%;border-collapse:collapse;font-size:12.5px;">
            <tbody>
              <tr><td style="padding:6px 0;color:var(--muted);width:38%;">Name</td><td style="padding:6px 0;font-weight:600;">${selectedVar.title || det.name}</td></tr>
              <tr><td style="padding:6px 0;color:var(--muted);">Dimensions</td><td style="padding:6px 0;">${selectedVar.dimensions || det.dimensions} (${selectedVar.aspect_ratio || 'Horizontal'})</td></tr>
              <tr><td style="padding:6px 0;color:var(--muted);">Created</td><td style="padding:6px 0;">${det.created}</td></tr>
              <tr><td style="padding:6px 0;color:var(--muted);">Files</td><td style="padding:6px 0;">${det.files}</td></tr>
              <tr>
                <td style="padding:6px 0;color:var(--muted);">Brand guideline</td>
                <td style="padding:6px 0;">
                  <a href="${det.brand_guideline_url}" target="_blank" rel="noopener" style="color:#0b57d0;font-weight:600;text-decoration:none;">
                    ${det.brand_guideline} (${det.brand_guideline_title}) ↗
                  </a>
                </td>
              </tr>
              <tr><td style="padding:6px 0;color:var(--muted);">Templates</td><td style="padding:6px 0;">${det.templates}</td></tr>
              <tr><td style="padding:6px 0;color:var(--muted);">Language</td><td style="padding:6px 0;font-weight:600;">${det.language || s2SelectedLanguage}</td></tr>
            </tbody>
          </table>
        </div>
        <div style="background:#fff;border:1px solid #dadce0;border-radius:14px;padding:14px;">
          <div style="font-size:13px;font-weight:600;margin-bottom:6px;color:#0b57d0;">AI Creative & Compliance Reasoning</div>
          <div style="font-size:12.5px;line-height:1.55;color:#3c4043;">${det.reasoning}</div>
          <div style="margin-top:12px;padding-top:10px;border-top:1px solid #edf0f2;display:flex;justify-content:flex-end;">
            <button type="button" onclick="activeInspectScenario='scenario2'; switchCanvasMode('macro');" style="border:1px solid #0b57d0;background:#e8f0fe;color:#0b57d0;border-radius:99px;padding:6px 14px;font-size:12px;font-weight:600;cursor:pointer;">
              Inspect @macro AssetStudioCanvas (${d.expanded_count} Nodes) →
            </button>
          </div>
        </div>
      `;

      container.innerHTML = `
        <div style="display:grid;grid-template-columns:1fr 440px;height:calc(100vh - 104px);overflow:hidden;">
          <!-- Left Focused Asset Preview & Live Gemini Remix Bar -->
          <div style="padding:20px 28px;overflow-y:auto;display:flex;flex-direction:column;justify-content:space-between;gap:14px;">
            <div>
              <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:14px;flex-wrap:wrap;gap:8px;">
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                  <button type="button" onclick="setAssetStudioSubStep('variants')" style="border:1px solid #dadce0;background:#fff;border-radius:99px;padding:6px 12px;font-size:12px;font-weight:500;cursor:pointer;">
                    ← Back to Variants
                  </button>
                  ${[...imageVariants, ...videoVariants].map((iv) => {
                    const allIdx = variants.findIndex(item => item.id === iv.id);
                    const ivBadge = iv.status === 'Critical' ? `${iv.flags_count || 3} Critical` : (iv.status === 'Suggestion' ? `${iv.suggestions_count || 2} Suggestion` : 'Aligned');
                    return `
                      <button type="button" onclick="selectAssetVariant(${allIdx}, false)" class="plat-pill ${s2SelectedVariantIdx === allIdx ? 'active' : ''}">
                        ${iv.title} (${ivBadge})
                      </button>
                    `;
                  }).join('')}
                </div>

                <label style="display:inline-flex;align-items:center;gap:6px;font-size:12.5px;font-weight:600;background:#fff;border:1px solid #dadce0;padding:5px 12px;border-radius:99px;cursor:pointer;">
                  <input type="checkbox" ${s2AiLabelEnabled ? 'checked' : ''} onchange="s2AiLabelEnabled=this.checked; renderAssetStudioView();" />
                  AI Label (SynthID)
                </label>
              </div>

              <div style="background:#fff;border:1px solid #dadce0;border-radius:20px;padding:20px;">
                ${buildStudioVisualSvg(d.subject, selectedVar.ui_card_metric || '+14%', selectedVar.aspect_ratio || 'Horizontal', selectedVar.status === 'Critical', s2AiLabelEnabled, selectedVar.generated_image_url || selectedVar.image_url, selectedVar.image_model_used, selectedVar)}
              </div>
            </div>

            <!-- Bottom "Modify this asset" Live Gemini Remix Bar (Screenshot 2.6) -->
            <form onsubmit="event.preventDefault(); remixAssetWithLiveGemini();" style="background:#fff;border:1.5px solid #a8c7fa;border-radius:99px;padding:8px 12px 8px 18px;display:flex;align-items:center;gap:10px;box-shadow:0 4px 14px rgba(11,87,208,0.06);">
              <span class="material-icons-outlined" style="color:#0b57d0;font-size:20px;">auto_fix_high</span>
              <input id="s2ModifyAssetInput" type="text" value="Modify this asset: Replace red text overlay with Dark Gray #202124, clear safe-zone clutter, and restore the Google 4-color G emblem" style="flex:1;border:none;font-size:13px;outline:none;color:#1f1f1f;" />
              <button type="submit" id="s2ModifyWithGeminiBtn" style="background:var(--primary);color:#fff;border:none;border-radius:99px;padding:8px 18px;font-size:12.5px;font-weight:600;cursor:pointer;white-space:nowrap;">
                Modify with Gemini ↑
              </button>
            </form>
          </div>

          <!-- Right 3-Tab Inspector (Compliance | Versions | Details) -->
          <div style="background:#fff;border-left:1px solid var(--border);padding:18px;display:flex;flex-direction:column;overflow-y:auto;">
            <div style="display:flex;gap:6px;background:#f0f4f9;padding:4px;border-radius:99px;margin-bottom:14px;">
              <button type="button" onclick="s2InspectorTab='compliance'; renderAssetStudioView();" style="flex:1;border:none;background:${s2InspectorTab==='compliance'?'#fff':'transparent'};padding:7px 10px;border-radius:99px;font-size:12.5px;font-weight:600;cursor:pointer;">
                Compliance (${allChecks.length})
              </button>
              <button type="button" onclick="s2InspectorTab='versions'; renderAssetStudioView();" style="flex:1;border:none;background:${s2InspectorTab==='versions'?'#fff':'transparent'};padding:7px 10px;border-radius:99px;font-size:12.5px;font-weight:600;cursor:pointer;">
                Versions (${(d.versions || []).length})
              </button>
              <button type="button" onclick="s2InspectorTab='details'; renderAssetStudioView();" style="flex:1;border:none;background:${s2InspectorTab==='details'?'#fff':'transparent'};padding:7px 10px;border-radius:99px;font-size:12.5px;font-weight:600;cursor:pointer;">
                Details
              </button>
            </div>

            ${s2InspectorTab === 'compliance' ? `
              <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;">
                <span style="font-size:12px;font-weight:600;color:${critChecksCount > 0 ? '#c5221f' : '#137333'};">${critChecksCount} Critical · ${sugChecksCount} Suggestion · ${alignedChecksCount} Aligned</span>
                <button type="button" id="s2CopyAllBtn" onclick="copyAllComplianceChecks()" style="border:1px solid #dadce0;background:#fff;border-radius:99px;padding:5px 12px;font-size:11.5px;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;gap:4px;">
                  <span class="material-icons-outlined" style="font-size:15px;">content_copy</span> Copy all
                </button>
              </div>
              <div style="display:flex;gap:8px;margin-bottom:12px;">
                <select onchange="s2ComplianceFilter=this.value; renderAssetStudioView();" style="flex:1;border:1px solid #dadce0;border-radius:99px;padding:6px 10px;font-size:12px;">
                  <option value="All" ${s2ComplianceFilter==='All'?'selected':''}>Compliance: All (${allChecks.length})</option>
                  <option value="Critical" ${s2ComplianceFilter==='Critical'?'selected':''}>Critical (${critChecksCount})</option>
                  <option value="Suggestion" ${s2ComplianceFilter==='Suggestion'?'selected':''}>Suggestion (${sugChecksCount})</option>
                  <option value="Aligned" ${s2ComplianceFilter==='Aligned'?'selected':''}>Aligned (${alignedChecksCount})</option>
                </select>
                <select onchange="s2CategoryFilter=this.value; renderAssetStudioView();" style="flex:1;border:1px solid #dadce0;border-radius:99px;padding:6px 10px;font-size:12px;">
                  <option value="All" ${s2CategoryFilter==='All'?'selected':''}>Category: All</option>
                  <option value="Brand" ${s2CategoryFilter==='Brand'?'selected':''}>Brand</option>
                  <option value="Legal" ${s2CategoryFilter==='Legal'?'selected':''}>Legal</option>
                </select>
              </div>
              <div style="flex:1;overflow-y:auto;">${checksHtml}</div>
            ` : s2InspectorTab === 'versions' ? `
              <div style="flex:1;overflow-y:auto;">${versionsHtml}</div>
              <div style="position:relative;padding-top:12px;border-top:1px solid #edf0f2;">
                ${s2UploadVersionDropdownOpen ? `
                  <div style="position:absolute;bottom:54px;left:0;right:0;background:#fff;border:1px solid #dadce0;border-radius:14px;box-shadow:0 8px 24px rgba(0,0,0,0.12);padding:6px;z-index:10;">
                    <div onclick="uploadNewAssetVersion('Add from Drive')" style="padding:9px 12px;border-radius:8px;cursor:pointer;font-size:12.5px;display:flex;align-items:center;gap:8px;">
                      <span class="material-icons-outlined" style="font-size:18px;color:#0b57d0;">add_to_drive</span>
                      Add from Drive
                    </div>
                    <div onclick="uploadNewAssetVersion('Upload from computer')" style="padding:9px 12px;border-radius:8px;cursor:pointer;font-size:12.5px;display:flex;align-items:center;gap:8px;">
                      <span class="material-icons-outlined" style="font-size:18px;color:#0b57d0;">upload_file</span>
                      Upload from computer
                    </div>
                  </div>
                ` : ''}
                <button type="button" onclick="s2UploadVersionDropdownOpen=!s2UploadVersionDropdownOpen; renderAssetStudioView();" style="width:100%;background:var(--primary);color:#fff;border:none;border-radius:99px;padding:10px 16px;font-size:13px;font-weight:600;cursor:pointer;display:flex;align-items:center;justify-content:center;gap:6px;">
                  <span class="material-icons-outlined" style="font-size:18px;">upload</span>
                  Upload new version
                </button>
              </div>
            ` : detailsHtml}
          </div>
        </div>
      `;
    }

    initDemo();
  </script>
</body>
</html>
"""


_CACHED_INITIAL_PAYLOAD_BYTES: bytes | None = None
_HTML_PAGE_BYTES: bytes = HTML_PAGE.encode("utf-8")


def _build_initial_payload_bytes(
    ground_resources: bool = False, use_live_s2: bool = False
) -> bytes:
  """Builds the initial JSON payload for `/api/payload`."""
  result = asyncio.run(
      process_campaign_prompt(
          "Tell me more about the trend Lego Dragon Ball Shenron Set",
          use_live_gemini=False,
          ground_resources=ground_resources,
      )
  )
  result["asset_studio_bundle"] = asyncio.run(
      process_asset_studio_prompt(use_live_gemini=use_live_s2)
  )
  return json.dumps(result).encode("utf-8")


class InteractiveDemoHandler(http.server.BaseHTTPRequestHandler):
  """HTTP handler serving the Campaign Studio A2UI v1.0 Macro demo."""

  def _send_bytes(
      self, status: int, content_type: str, body: bytes, head_only: bool = False
  ) -> None:
    """Sends HTTP headers and body, suppressing client disconnect errors."""
    try:
      self.send_response(status)
      self.send_header("Content-Type", content_type)
      self.send_header("Content-Length", str(len(body)))
      self.send_header("Cache-Control", "no-store")
      self.send_header("Access-Control-Allow-Origin", "*")
      self.end_headers()
      if not head_only:
        self.wfile.write(body)
    except (BrokenPipeError, ConnectionResetError):
      pass

  def do_HEAD(self) -> None:  # pylint: disable=invalid-name
    """Handles HEAD health-check probes from reverse proxy."""
    if self.path.startswith("/api/payload"):
      body = _CACHED_INITIAL_PAYLOAD_BYTES or _build_initial_payload_bytes(
          ground_resources=False
      )
      self._send_bytes(
          200, "application/json; charset=utf-8", body, head_only=True
      )
      return
    self._send_bytes(
        200, "text/html; charset=utf-8", _HTML_PAGE_BYTES, head_only=True
    )

  def do_OPTIONS(self) -> None:  # pylint: disable=invalid-name
    """Handles CORS preflight requests."""
    try:
      self.send_response(204)
      self.send_header("Access-Control-Allow-Origin", "*")
      self.send_header(
          "Access-Control-Allow-Methods", "GET, POST, HEAD, OPTIONS"
      )
      self.send_header("Access-Control-Allow-Headers", "Content-Type")
      self.end_headers()
    except (BrokenPipeError, ConnectionResetError):
      pass

  def do_GET(self) -> None:  # pylint: disable=invalid-name
    """Serves the initial payload API or the interactive HTML application."""
    global _CACHED_INITIAL_PAYLOAD_BYTES
    if self.path.startswith("/api/payload"):
      if _CACHED_INITIAL_PAYLOAD_BYTES is None:
        _CACHED_INITIAL_PAYLOAD_BYTES = _build_initial_payload_bytes(
            ground_resources=False
        )
      self._send_bytes(
          200, "application/json; charset=utf-8", _CACHED_INITIAL_PAYLOAD_BYTES
      )
      return

    self._send_bytes(200, "text/html; charset=utf-8", _HTML_PAGE_BYTES)

  def do_POST(self) -> None:  # pylint: disable=invalid-name
    """Handles interactive chat turns and inbound A2UI user actions."""
    if self.path.startswith("/api/chat"):
      started_at = time.monotonic()
      try:
        content_len = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_len).decode("utf-8")
        req_json = json.loads(raw_body) if raw_body else {}
        prompt = req_json.get(
            "prompt",
            "Tell me more about the trend Lego Dragon Ball Shenron Set",
        )
        profile = req_json.get("profile")
        use_remote = bool(req_json.get("use_remote_stream_assist", False))
        use_live_gemini = bool(req_json.get("use_live_gemini", True))
        a2ui_action = req_json.get("a2ui_action")
        gemini_model = req_json.get("gemini_model")

        result = asyncio.run(
            process_campaign_prompt(
                prompt=prompt,
                current_profile=profile,
                use_remote_stream_assist=use_remote,
                use_live_gemini=use_live_gemini,
                a2ui_action=a2ui_action,
                ground_resources=True,
                gemini_model=gemini_model,
            )
        )
        elapsed_s = time.monotonic() - started_at
        print(
            f"[POST /api/chat] prompt={prompt[:80]!r}"
            f" live_req={use_live_gemini} mode={result.get('backend_mode')}"
            f" gemini={result.get('selected_models', {}).get('gemini')}"
            f" macro={result.get('active_macro')}"
            f" trend={result.get('profile', {}).get('trend_name', '')!r}"
            f" ({elapsed_s:.2f}s)",
            flush=True,
        )
        body = json.dumps(result).encode("utf-8")
        self._send_bytes(200, "application/json; charset=utf-8", body)
      except Exception as err:  # pylint: disable=broad-exception-caught
        print(f"[POST /api/chat] ERROR: {err}", flush=True)
        body = json.dumps({"error": str(err)}).encode("utf-8")
        self._send_bytes(500, "application/json; charset=utf-8", body)
      return

    if self.path.startswith("/api/asset_studio"):
      started_at = time.monotonic()
      try:
        content_len = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_len).decode("utf-8")
        req_json = json.loads(raw_body) if raw_body else {}
        prompt = req_json.get(
            "prompt",
            (
                "Generate a set of assets for a Demand Gen single image"
                " ad to promote Labubu 2027 Launch for Ads following the"
                " Brand Guidelines and using the selected Templates and"
                " References."
            ),
        )
        use_live_gemini = bool(req_json.get("use_live_gemini", True))
        result = asyncio.run(
            process_asset_studio_prompt(
                prompt=prompt,
                ad_format=req_json.get(
                    "ad_format", "Demand Gen (single image)"
                ),
                brand_guideline=req_json.get("brand_guideline", "Ads"),
                language=req_json.get("language", "English (US)"),
                selected_templates=req_json.get("selected_templates"),
                uploaded_references=req_json.get("uploaded_references"),
                use_live_gemini=use_live_gemini,
                gemini_model=req_json.get("gemini_model"),
                image_model=req_json.get("image_model"),
                veo_model=req_json.get("veo_model"),
                enable_live_veo=bool(req_json.get("enable_live_veo", False)),
            )
        )
        elapsed_s = time.monotonic() - started_at
        sel = result.get("selected_models") or {}
        print(
            f"[POST /api/asset_studio] prompt={prompt[:80]!r}"
            f" live_req={use_live_gemini} mode={result.get('backend_mode')}"
            f" gemini={sel.get('gemini')} image={sel.get('image')}"
            f" veo={sel.get('veo')} live_veo={sel.get('enable_live_veo')}"
            f" subject={result.get('subject', '')!r} ({elapsed_s:.2f}s)",
            flush=True,
        )
        body = json.dumps(result).encode("utf-8")
        self._send_bytes(200, "application/json; charset=utf-8", body)
      except Exception as err:  # pylint: disable=broad-exception-caught
        print(f"[POST /api/asset_studio] ERROR: {err}", flush=True)
        body = json.dumps({"error": str(err)}).encode("utf-8")
        self._send_bytes(500, "application/json; charset=utf-8", body)
      return

    self._send_bytes(404, "text/plain; charset=utf-8", b"Not Found")

  def log_message(self, format_str: str, *args: Any) -> None:
    """Suppresses noisy per-request stderr logging."""
    del format_str, args


class ReusableTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
  """Dual-stack IPv6/IPv4 Threaded TCPServer for reverse proxies & localhost."""

  address_family = socket.AF_INET6
  allow_reuse_address = True
  daemon_threads = True
  request_queue_size = 128

  def server_bind(self) -> None:
    self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
    super().server_bind()


def _prewarm_demo_cache() -> None:
  """Pre-warms grounded trend caches and initial payload in the background."""
  global _CACHED_INITIAL_PAYLOAD_BYTES
  try:
    for topic in (
        "Lego Dragon Ball Shenron Set",
        "Labubu",
        "Google Pixel x FIFA World Cup 26",
    ):
      res = asyncio.run(fetch_real_grounded_trend_resources(topic))
      if res.get("youtube_videos") or res.get("web_articles"):
        _GROUNDED_TREND_CACHE[topic.lower()] = res
    _CACHED_INITIAL_PAYLOAD_BYTES = _build_initial_payload_bytes(
        ground_resources=True, use_live_s2=False
    )
  except Exception as err:  # pylint: disable=broad-exception-caught
    print(f"[Prewarm] Notice: {err}", flush=True)


def main() -> None:
  """Runs the interactive Campaign Studio & Creative Asset Studio demo server."""
  global _CACHED_INITIAL_PAYLOAD_BYTES
  parser = argparse.ArgumentParser(
      description=(
          "Run the interactive Campaign Studio A2UI v1.0 Macro demo server."
      )
  )
  parser.add_argument(
      "--port",
      type=int,
      default=int(os.environ.get("PORT", DEFAULT_PORT)),
      help="TCP port to bind (default: 8895).",
  )
  args = parser.parse_args()

  backend_status = get_genai_backend_status()
  model_defs = get_available_model_catalog()["defaults"]
  _CACHED_INITIAL_PAYLOAD_BYTES = _build_initial_payload_bytes(
      ground_resources=False, use_live_s2=False
  )
  threading.Thread(target=_prewarm_demo_cache, daemon=True).start()
  try:
    with ReusableTCPServer(("::", args.port), InteractiveDemoHandler) as server:
      print(
          "Serving Campaign Studio A2UI v1.0 Macro Interactive Demo on"
          f" http://localhost:{args.port} (dual-stack IPv6/IPv4"
          f" [::]:{args.port})",
          flush=True,
      )
      print(
          f"Backend Mode: {backend_status['label']} —"
          f" {backend_status['detail']}",
          flush=True,
      )
      print(
          f"Default Models: Gemini={model_defs['gemini']} |"
          f" Image={model_defs['image']} | Veo={model_defs['veo']}"
          f" (Live Veo MP4={model_defs['enable_live_veo']})",
          flush=True,
      )
      server.serve_forever()
  except OSError:

    class IPv4TCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
      allow_reuse_address = True
      daemon_threads = True

    with IPv4TCPServer(
        ("0.0.0.0", args.port), InteractiveDemoHandler
    ) as server:
      print(
          "Serving Campaign Studio A2UI v1.0 Macro Interactive Demo on"
          f" http://localhost:{args.port} (IPv4 0.0.0.0:{args.port})",
          flush=True,
      )
      print(
          f"Backend Mode: {backend_status['label']} —"
          f" {backend_status['detail']}",
          flush=True,
      )
      print(
          f"Default Models: Gemini={model_defs['gemini']} |"
          f" Image={model_defs['image']} | Veo={model_defs['veo']}"
          f" (Live Veo MP4={model_defs['enable_live_veo']})",
          flush=True,
      )
      server.serve_forever()


if __name__ == "__main__":
  main()
