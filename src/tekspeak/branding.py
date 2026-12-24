"""Single place for the product name, version and links."""

APP_NAME = "TekSpeak"
APP_ID = APP_NAME.lower()
APP_USER_MODEL_ID = "TekTribe.TekSpeak"   # Windows taskbar identity
APP_VERSION = "0.1.1"                    # single source of truth: the exe resource and the build spec read this too
ORG_NAME = APP_NAME
APP_COPYRIGHT = "Copyright (c) 2026 Napištu / TekTribe"
GITHUB_REPO = "Napistu69/TekSpeak"
URL_GITHUB = f"https://github.com/{GITHUB_REPO}"
URL_RELEASES = f"{URL_GITHUB}/releases"
URL_LATEST_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
URL_OVERSEER = "https://overseer.ae"
