# Screen Color Discord Alert — Vercel 버전

사용자가 브라우저에서 화면을 공유하고 하늘색 카드 전체를 선택하면, 선택 영역만 서버로 전송해 숫자 색상을 검사하고 Discord 개인 DM을 보내는 프로젝트입니다.

## 동작

- 사용자가 Discord 사용자 ID를 입력하고 테스트 DM을 받습니다.
- 화면 공유 후 **가방과 숫자가 포함된 하늘색 카드 전체**를 드래그합니다.
- 5초마다 `0/200/400/600/800ms` 간격으로 5장을 캡처합니다.
- 서버는 하늘색 카드를 찾은 뒤, 가방과 아래 보조 숫자를 제외한 중앙 숫자 영역만 검사합니다.
- 5장 중 한 장이라도 노란색이면 즉시 DM을 보냅니다.
- 알림 후 10분 동안은 재알림하지 않습니다.
- 10분이 지나도 노란색이 유지되면 다시 보내지 않습니다.
- 흰색 버스트가 3회 연속 확인된 후 다시 노란색이 되어야 새 알림을 보냅니다.

감시 세션과 쿨다운 상태는 **Upstash Redis**에 저장되므로 Vercel의 여러 Function 인스턴스에서도 유지됩니다. 세션별 Redis 분산 잠금으로 중복 DM도 막습니다.

## 프로젝트 구조

```text
screen-color-discord-alert/
├─ api/index.py             # Vercel Python Runtime 진입점
├─ app/
│  ├─ main.py               # FastAPI API 및 정적 웹페이지
│  ├─ detection.py          # 하늘색 카드 및 흰색/노란색 판정
│  ├─ alert_logic.py        # 쿨다운과 흰색 원복 상태 머신
│  ├─ discord_client.py     # Discord REST API
│  ├─ store.py              # Upstash Redis REST 저장소/분산 잠금
│  └─ config.py
├─ static/                  # 웹페이지
├─ tests/
├─ .env.example
├─ .gitignore
├─ requirements.txt
└─ vercel.json
```

# Vercel 배포 방법

## 1. Upstash Redis 생성

1. Vercel Dashboard에서 새 프로젝트를 만들거나 GitHub 저장소를 먼저 연결합니다.
2. 프로젝트의 **Storage / Marketplace**에서 `Upstash Redis`를 검색합니다.
3. Redis 데이터베이스를 생성하고 해당 Vercel 프로젝트에 연결합니다.
4. 다음 환경변수가 프로젝트에 등록됐는지 확인합니다.

```env
UPSTASH_REDIS_REST_URL=https://...
UPSTASH_REDIS_REST_TOKEN=...
```

환경변수 이름이 다르게 자동 등록됐다면 위 이름으로 직접 추가합니다.

## 2. Discord 환경변수 등록

Vercel 프로젝트의 **Settings → Environment Variables**에 추가합니다.

```env
DISCORD_BOT_TOKEN=발급받은_봇_토큰
DISCORD_DRY_RUN=false
TIMEZONE=Asia/Seoul
```

토큰 이름에 `NEXT_PUBLIC_`을 붙이면 안 됩니다. 토큰은 브라우저로 전달되지 않고 FastAPI 서버에서만 사용됩니다.

필수 환경변수 전체:

```env
DISCORD_BOT_TOKEN=
DISCORD_DRY_RUN=false
UPSTASH_REDIS_REST_URL=
UPSTASH_REDIS_REST_TOKEN=
```

나머지는 `.env.example`의 기본값으로 실행됩니다.

## 3. GitHub에 업로드

프로젝트 폴더에서 실행합니다.

```bash
git init
git add .
git commit -m "Initial Vercel version"
git branch -M main
git remote add origin https://github.com/본인계정/저장소명.git
git push -u origin main
```

`.gitignore`에는 `.env`, `.vercel`, 가상환경, 캐시, 기존 SQLite 파일 등이 포함되어 있습니다.

커밋 전에 토큰이 추적되지 않았는지 확인합니다.

```bash
git status
git ls-files | grep -E "(^|/)\.env$"
```

두 번째 명령은 아무것도 출력되지 않아야 합니다.

## 4. Vercel 프로젝트 생성

1. Vercel에서 **Add New → Project**를 누릅니다.
2. GitHub 저장소를 Import합니다.
3. Root Directory는 저장소 루트로 둡니다.
4. Build Command와 Output Directory는 비워 둡니다.
5. 위 환경변수를 입력하고 Deploy합니다.

`vercel.json`이 모든 요청을 FastAPI 진입점인 `/api/index`로 전달합니다. FastAPI가 `/`, `/static/*`, `/api/*`를 모두 처리합니다.

## 5. 배포 확인

배포 주소에서 다음 URL을 확인합니다.

```text
https://프로젝트명.vercel.app/api/health
```

정상 응답 예시:

```json
{
  "ok": true,
  "capture_interval_seconds": 5,
  "cooldown_seconds": 600,
  "burst_frame_count": 5,
  "burst_frame_gap_ms": 200,
  "required_white_checks": 3,
  "discord_dry_run": false
}
```

그다음 메인 주소에서:

1. Discord ID 입력
2. 테스트 DM 전송
3. 화면 공유 시작
4. 하늘색 카드 전체 선택
5. 감시 적용
6. 노란색 점멸 시 개인 DM 확인

# 로컬 실행

로컬에서도 Upstash Redis 환경변수가 필요합니다.

```powershell
Copy-Item .env.example .env
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

브라우저:

```text
http://localhost:8000
```

Discord 전송 없이 UI와 감지만 시험할 때:

```env
DISCORD_DRY_RUN=true
```

단, 감시 세션 저장에는 Upstash Redis가 계속 필요합니다.

# Discord 개인 DM 조건

봇은 서버 채널이 아니라 사용자 개인 DM으로 메시지를 보냅니다. 가장 안정적인 방식은 봇과 사용자가 하나의 Discord 서버를 공유하도록 한 뒤, 웹페이지에 사용자의 Discord ID를 입력하는 것입니다.

DM 실패 가능 사례:

- Discord ID가 잘못됨
- 사용자와 봇이 공통 서버를 공유하지 않음
- 사용자가 서버 구성원의 개인 메시지를 차단함
- 사용자가 봇을 차단함

# 주요 환경변수

```env
CAPTURE_INTERVAL_SECONDS=5
BURST_FRAME_COUNT=5
BURST_FRAME_GAP_MS=200
BURST_WHITE_REQUIRED_FRAMES=4
REQUIRED_WHITE_CHECKS=3
COOLDOWN_SECONDS=600
SESSION_TTL_SECONDS=604800
REDIS_LOCK_TTL_SECONDS=15
```

실제 제공된 노란색 캡처를 기준으로 한 초기 HSV 범위:

```env
YELLOW_H_MIN=20
YELLOW_S_MIN=110
YELLOW_V_MIN=190
YELLOW_H_MAX=30
YELLOW_S_MAX=255
YELLOW_V_MAX=255
```

# 브라우저 제한

- Vercel의 HTTPS 주소에서는 화면 공유 API를 사용할 수 있습니다.
- 사용자가 반드시 화면 공유 버튼을 직접 눌러야 합니다.
- 탭을 닫거나 화면 공유를 중단하면 감시도 종료됩니다.
- 브라우저가 백그라운드 탭 타이머를 늦출 수 있으므로 감시 페이지를 별도 창으로 열어두는 편이 안정적입니다.
