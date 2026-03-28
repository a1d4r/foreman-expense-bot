"""CLI-скрипт для получения OAuth2 refresh_token от Google.

Одноразовая авторизация: скрипт открывает браузер, пользователь входит в Google-аккаунт,
скрипт получает refresh_token и выводит его для вставки в .env.

Предварительные шаги:
    1. Создайте проект в Google Cloud Console (https://console.cloud.google.com/)
    2. Включите Google Sheets API и Google Drive API
    3. Создайте OAuth2 Client ID типа "Desktop app"
    4. Скопируйте Client ID и Client Secret

Использование:
    # Из аргументов командной строки:
    uv run python scripts/google_oauth.py --client-id YOUR_ID --client-secret YOUR_SECRET

    # Или из переменных окружения / .env файла:
    uv run python scripts/google_oauth.py

    # Указать другой порт для локального сервера:
    uv run python scripts/google_oauth.py --port 9090
"""

import argparse
import json
import os
import sys
import webbrowser

from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"  # noqa: S105

SCOPES = ["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"]


def _build_auth_url(client_id: str, redirect_uri: str) -> str:
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def _exchange_code(
    client_id: str, client_secret: str, code: str, redirect_uri: str
) -> dict[str, str]:
    data = urlencode({
        "client_id": client_id,
        "client_secret": client_secret,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": redirect_uri,
    }).encode()
    req = Request(GOOGLE_TOKEN_URL, data=data, method="POST")  # noqa: S310
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urlopen(req) as resp:  # noqa: S310
            result: dict[str, str] = json.loads(resp.read())
            return result
    except HTTPError as e:
        body = e.read().decode(errors="replace")
        print(f"Error from Google token endpoint (HTTP {e.code}):\n{body}", file=sys.stderr)
        sys.exit(1)


def _wait_for_code(port: int, *, timeout: int = 120) -> str:
    """Запускает локальный HTTP-сервер и ждёт redirect с authorization code."""
    authorization_code: str = ""
    got_error: bool = False

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            nonlocal authorization_code, got_error
            query = parse_qs(urlparse(self.path).query)

            if "error" in query:
                self.send_response(400)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                error = query["error"][0]
                self.wfile.write(f"<h1>Ошибка: {error}</h1>".encode())
                got_error = True
                return

            codes = query.get("code", [])
            if not codes:
                # Ignore unrelated requests (favicon, preflight, etc.)
                self.send_response(204)
                self.end_headers()
                return

            authorization_code = codes[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"<h1>OK! Can close this tab.</h1>")

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass  # suppress HTTP logs

    server = HTTPServer(("localhost", port), _Handler)
    server.timeout = timeout
    while not authorization_code and not got_error:
        server.handle_request()
    server.server_close()

    return authorization_code


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Получение OAuth2 refresh_token для Google Sheets/Drive API"
    )
    parser.add_argument(
        "--client-id", default=None, help="Google OAuth2 Client ID (или env GOOGLE_CLIENT_ID)"
    )
    parser.add_argument(
        "--client-secret",
        default=None,
        help="Google OAuth2 Client Secret (или env GOOGLE_CLIENT_SECRET)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="Порт для локального redirect-сервера (default: 8080)",
    )
    return parser.parse_args()


def _load_env_value(env_path: Path, key: str) -> str | None:
    """Извлекает значение переменной из .env файла."""
    if not env_path.is_file():
        return None
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        k, _, v = stripped.partition("=")
        if k.strip() == key:
            return v.strip().strip("'\"")
    return None


def _resolve_credentials(args: argparse.Namespace) -> tuple[str, str]:
    """Получает client_id и client_secret из аргументов, env или .env файла."""
    client_id = args.client_id or os.environ.get("GOOGLE_CLIENT_ID")
    client_secret = args.client_secret or os.environ.get("GOOGLE_CLIENT_SECRET")

    if not client_id or not client_secret:
        env_path = Path(__file__).resolve().parent.parent / ".env"
        if not client_id:
            client_id = _load_env_value(env_path, "GOOGLE_CLIENT_ID")
        if not client_secret:
            client_secret = _load_env_value(env_path, "GOOGLE_CLIENT_SECRET")

    if not client_id or not client_secret:
        print(
            "Error: GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET required.\n"
            "Pass via --client-id/--client-secret, env vars, or .env file.",
            file=sys.stderr,
        )
        sys.exit(1)

    return client_id, client_secret


def main() -> None:
    args = _parse_args()
    client_id, client_secret = _resolve_credentials(args)

    redirect_uri = f"http://localhost:{args.port}"
    auth_url = _build_auth_url(client_id, redirect_uri)

    print("Opening browser for Google authorization...\n")
    print(f"If the browser doesn't open, visit:\n{auth_url}\n")
    webbrowser.open(auth_url)

    print(f"Waiting for redirect on http://localhost:{args.port} ...")
    code = _wait_for_code(args.port)

    if not code:
        print("Error: failed to get authorization code.", file=sys.stderr)
        sys.exit(1)

    print("Exchanging code for tokens...")
    tokens = _exchange_code(client_id, client_secret, code, redirect_uri)

    refresh_token = tokens.get("refresh_token")
    if not refresh_token:
        print(
            "Error: no refresh_token in response.\n"
            "Hint: use prompt=consent and access_type=offline. "
            f"Response keys: {list(tokens.keys())}",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"\nGOOGLE_REFRESH_TOKEN={refresh_token}\n")
    print("Add this line to your .env file.")


if __name__ == "__main__":
    main()
