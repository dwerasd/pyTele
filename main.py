import json
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


HELP_TEXT = '''사용법:
  python3 main.py "제목/내용"
  pyTele.exe "제목/내용"
  python3 main.py -h | --help

권장 메시지 형식:
  [컴퓨터명-에이전트명]

  제목

  내용

이 컴퓨터 실행 예:
  python3 main.py $'[우분투-GPT]\\n\\n제목\\n\\n내용'

여러 인자는 공백으로 연결됩니다. 권장 형식은 호출자가 메시지에 직접 입력합니다.
4096자를 넘는 메시지는 순서대로 나누어 전송합니다.
설정은 실행 파일 또는 main.py와 같은 폴더의 .env에서 읽습니다.'''


class ConfigError(Exception):
    pass


class SendError(Exception):
    pass


def configure_console():
    # CEILING: UTF-8 고정 — 스크립트/frozen 출력 인코딩 통일(에이전트 하네스 기준), 레거시 cp949 콘솔 표시는 미보장
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def get_runtime_dir():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent


def load_env(env_path):
    try:
        content = env_path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise ConfigError(f"환경 파일을 찾을 수 없습니다: {env_path}") from None
    except (OSError, UnicodeError) as exc:
        raise ConfigError(f"환경 파일을 읽을 수 없습니다: {exc}") from None

    values = {}
    for line_number, line in enumerate(content.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            raise ConfigError(
                f"환경 파일 형식이 올바르지 않습니다: {line_number}"
            )
        key, value = stripped.split("=", 1)
        value = value.strip()
        if (
            len(value) >= 2
            and value[0] in {'"', "'"}
            and value[-1] == value[0]
        ):
            value = value[1:-1]
        values[key.strip()] = value
    return values


def require_config(values):
    required = ("TELE_SERV", "TELE_TOKEN", "TELE_CHAT_ID")
    missing = [key for key in required if not values.get(key)]
    if missing:
        raise ConfigError(
            "필수 환경 변수가 없거나 비어 있습니다: " + ", ".join(missing)
        )
    return tuple(values[key] for key in required)


def build_message(args):
    return " ".join(args)


def split_message(message):
    chunks = [message[i : i + 4096] for i in range(0, len(message), 4096)]
    if not chunks:
        chunks = [""]
    return chunks


def send_chunk(url, chat_id, text):
    try:
        payload = json.dumps(
            {"chat_id": chat_id, "text": text}, ensure_ascii=False
        ).encode("utf-8")
        request = Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            response_body = response.read()
    except HTTPError as exc:
        try:
            error_result = json.loads(exc.read().decode("utf-8"))
        except Exception:
            error_result = None
        if isinstance(error_result, dict) and error_result.get("description"):
            raise SendError(
                f"Telegram API 거절 - {error_result['description']}"
            ) from None
        raise SendError(f"HTTP {exc.code} - {exc.reason}") from None
    except URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise SendError("요청 시간이 초과되었습니다.") from None
        raise SendError(f"네트워크 오류 - {exc.reason}") from None
    except TimeoutError:
        raise SendError("요청 시간이 초과되었습니다.") from None
    except Exception as exc:
        raise SendError(f"네트워크 오류 - {exc}") from None

    try:
        result = json.loads(response_body.decode("utf-8"))
    except (UnicodeError, ValueError, RecursionError):
        # ValueError 는 JSONDecodeError·정수 자릿수 초과, RecursionError 는 과중첩 JSON — traceback 노출 차단
        raise SendError("API 응답이 올바른 JSON이 아닙니다.") from None

    if not isinstance(result, dict):
        raise SendError("API 응답이 올바른 JSON이 아닙니다.")
    if result.get("ok") is not True:
        description = result.get("description")
        if description:
            raise SendError(f"Telegram API 거절 - {description}")
        raise SendError("Telegram API 거절 - 알 수 없는 오류")


def main():
    configure_console()

    args = sys.argv[1:]
    if args in (["-h"], ["--help"]):
        print(HELP_TEXT)
        return 0

    if not args:
        print(HELP_TEXT, file=sys.stderr)
        return 2

    message = build_message(args)
    env_path = get_runtime_dir() / ".env"
    token = None
    try:
        values = load_env(env_path)
        token = values.get("TELE_TOKEN")
        base_url, token, chat_id = require_config(values)
    except ConfigError as exc:
        # 외부 유래 문자열의 개행 제거 — stderr 한 줄 계약 유지
        error_message = str(exc).replace("\r", " ").replace("\n", " ")
        if token:
            error_message = error_message.replace(token, "[REDACTED]")
        print(error_message, file=sys.stderr)
        return 2

    url = f"{base_url.rstrip('/')}/bot{token}/sendMessage"
    chunks = split_message(message)
    total = len(chunks)
    for index, chunk in enumerate(chunks, start=1):
        try:
            send_chunk(url, chat_id, chunk)
        except SendError as exc:
            reason = str(exc).replace("\r", " ").replace("\n", " ")
            error_message = f"메시지 전송 실패 ({index}/{total}): {reason}"
            print(error_message.replace(token, "[REDACTED]"), file=sys.stderr)
            return 1

    if total == 1:
        print("메시지를 전송했습니다.")
    else:
        print(f"메시지 {total}건을 전송했습니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
