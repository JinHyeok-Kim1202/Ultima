"use strict";

const elements = {
  serviceBadge: document.querySelector("#serviceBadge"),
  discordUserId: document.querySelector("#discordUserId"),
  verifyDiscordButton: document.querySelector("#verifyDiscordButton"),
  discordState: document.querySelector("#discordState"),
  startShareButton: document.querySelector("#startShareButton"),
  stopShareButton: document.querySelector("#stopShareButton"),
  clearSelectionButton: document.querySelector("#clearSelectionButton"),
  shareState: document.querySelector("#shareState"),
  previewEmpty: document.querySelector("#previewEmpty"),
  previewWrap: document.querySelector("#previewWrap"),
  video: document.querySelector("#screenVideo"),
  canvas: document.querySelector("#selectionCanvas"),
  selectionText: document.querySelector("#selectionText"),
  startMonitorButton: document.querySelector("#startMonitorButton"),
  stopMonitorButton: document.querySelector("#stopMonitorButton"),
  monitorState: document.querySelector("#monitorState"),
  colorState: document.querySelector("#colorState"),
  nextCheck: document.querySelector("#nextCheck"),
  rearmState: document.querySelector("#rearmState"),
  cooldownState: document.querySelector("#cooldownState"),
  yellowRatio: document.querySelector("#yellowRatio"),
  whiteRatio: document.querySelector("#whiteRatio"),
  cardFound: document.querySelector("#cardFound"),
  eventLog: document.querySelector("#eventLog"),
  clearLogButton: document.querySelector("#clearLogButton"),
};

const state = {
  sessionId: null,
  verifiedDiscordId: null,
  stream: null,
  selection: null,
  dragStart: null,
  monitoring: false,
  requestInProgress: false,
  monitorTimer: null,
  countdownTimer: null,
  captureIntervalMs: 5000,
  burstFrameCount: 5,
  burstFrameGapMs: 200,
  nextCheckAt: null,
  cooldownDeadline: null,
  lastCardFound: null,
};

function setBadge(element, text, kind = "neutral") {
  element.textContent = text;
  element.className = `badge badge-${kind}`;
}

function log(message) {
  const item = document.createElement("li");
  const now = new Date().toLocaleTimeString("ko-KR", { hour12: false });
  item.textContent = `[${now}] ${message}`;
  elements.eventLog.prepend(item);

  while (elements.eventLog.children.length > 50) {
    elements.eventLog.lastElementChild?.remove();
  }
}

async function readError(response) {
  try {
    const body = await response.json();
    return body.detail || body.message || JSON.stringify(body);
  } catch {
    return `${response.status} ${response.statusText}`;
  }
}

function updateButtons() {
  const hasShare = Boolean(
    state.stream &&
    state.stream.active &&
    state.stream.getVideoTracks().some((track) => track.readyState === "live")
  );
  const hasSelection = Boolean(
    state.selection &&
    state.selection.width >= 10 &&
    state.selection.height >= 10
  );
  const verified = Boolean(
    typeof state.sessionId === "string" &&
    state.sessionId.trim().length > 0
  );

  elements.startShareButton.disabled = hasShare;
  elements.stopShareButton.disabled = !hasShare;
  elements.clearSelectionButton.disabled = !hasShare || !hasSelection || state.monitoring;

  const monitorDisabled = !hasShare || !hasSelection || !verified || state.monitoring;
  elements.startMonitorButton.disabled = monitorDisabled;

  const reasons = [];
  if (!verified) reasons.push("Discord 테스트 DM 확인 필요");
  if (!hasShare) reasons.push("화면 공유 필요");
  if (!hasSelection) reasons.push("감시 영역 선택 필요");
  if (state.monitoring) reasons.push("이미 감시 중");

  elements.startMonitorButton.title = monitorDisabled
    ? reasons.join(" / ")
    : "감시를 시작합니다.";

  elements.stopMonitorButton.disabled = !state.monitoring;
  elements.verifyDiscordButton.disabled = state.monitoring;
  elements.discordUserId.disabled = state.monitoring;
}

async function loadHealth() {
  try {
    const response = await fetch("/api/health");
    if (!response.ok) {
      throw new Error(await readError(response));
    }

    const data = await response.json();
    state.captureIntervalMs = data.capture_interval_seconds * 1000;
    state.burstFrameCount = data.burst_frame_count ?? 5;
    state.burstFrameGapMs = data.burst_frame_gap_ms ?? 200;
    const dryRunText = data.discord_dry_run ? " · Discord DRY RUN" : "";
    setBadge(elements.serviceBadge, `서버 정상${dryRunText}`, "success");
  } catch (error) {
    setBadge(elements.serviceBadge, "서버 연결 실패", "danger");
    log(`서버 상태 확인 실패: ${error.message}`);
  }
}

async function verifyDiscord() {
  const discordUserId = elements.discordUserId.value.trim();

  if (!/^\d{17,20}$/.test(discordUserId)) {
    setBadge(elements.discordState, "ID 형식 확인", "danger");
    log("Discord 사용자 ID는 17~20자리 숫자여야 합니다.");
    return;
  }

  elements.verifyDiscordButton.disabled = true;
  elements.verifyDiscordButton.textContent = "전송 중...";

  try {
    const response = await fetch("/api/discord/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ discord_user_id: discordUserId }),
    });

    if (!response.ok) {
      throw new Error(await readError(response));
    }

    const data = await response.json();
    const receivedSessionId = String(data.session_id ?? data.sessionId ?? "").trim();
    const receivedDiscordId = String(data.discord_user_id ?? discordUserId).trim();

    if (!receivedSessionId) {
      throw new Error("서버 응답에 session_id가 없습니다.");
    }

    state.sessionId = receivedSessionId;
    state.verifiedDiscordId = receivedDiscordId;

    sessionStorage.setItem("screenAlertSessionId", state.sessionId);
    sessionStorage.setItem("screenAlertDiscordUserId", state.verifiedDiscordId);

    setBadge(elements.discordState, data.dry_run ? "DRY RUN 확인" : "DM 확인 완료", "success");
    log(data.message || "Discord 테스트 DM 전송 및 연결 확인이 완료되었습니다.");
  } catch (error) {
    state.sessionId = null;
    state.verifiedDiscordId = null;
    sessionStorage.removeItem("screenAlertSessionId");
    sessionStorage.removeItem("screenAlertDiscordUserId");
    setBadge(elements.discordState, "연결 실패", "danger");
    log(`Discord 연결 실패: ${error.message}`);
  } finally {
    elements.verifyDiscordButton.textContent = "테스트 DM 보내기";
    updateButtons();
  }
}

function resizeOverlay() {
  if (!elements.video.videoWidth || !elements.video.videoHeight) {
    return;
  }

  elements.canvas.width = elements.video.videoWidth;
  elements.canvas.height = elements.video.videoHeight;
  drawSelection();
}

function drawSelection(previewSelection = state.selection) {
  const canvas = elements.canvas;
  const context = canvas.getContext("2d");
  if (!context || !canvas.width || !canvas.height) {
    return;
  }

  context.clearRect(0, 0, canvas.width, canvas.height);

  if (!previewSelection) {
    return;
  }

  context.fillStyle = "rgba(2, 6, 23, 0.48)";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.clearRect(
    previewSelection.x,
    previewSelection.y,
    previewSelection.width,
    previewSelection.height,
  );

  context.strokeStyle = "#f3c64e";
  context.lineWidth = Math.max(2, canvas.width / 900);
  context.setLineDash([10, 7]);
  context.strokeRect(
    previewSelection.x,
    previewSelection.y,
    previewSelection.width,
    previewSelection.height,
  );
  context.setLineDash([]);

  const label = "가방과 숫자를 포함한 카드 전체";
  context.font = `${Math.max(14, canvas.width / 90)}px sans-serif`;
  const metrics = context.measureText(label);
  const labelHeight = Math.max(24, canvas.height / 30);
  const labelY = Math.max(labelHeight, previewSelection.y);

  context.fillStyle = "rgba(243, 198, 78, 0.95)";
  context.fillRect(
    previewSelection.x,
    labelY - labelHeight,
    metrics.width + 16,
    labelHeight,
  );
  context.fillStyle = "#201700";
  context.fillText(label, previewSelection.x + 8, labelY - 6);
}

function canvasPoint(event) {
  const rect = elements.canvas.getBoundingClientRect();
  return {
    x: Math.max(
      0,
      Math.min(
        elements.canvas.width,
        ((event.clientX - rect.left) / rect.width) * elements.canvas.width,
      ),
    ),
    y: Math.max(
      0,
      Math.min(
        elements.canvas.height,
        ((event.clientY - rect.top) / rect.height) * elements.canvas.height,
      ),
    ),
  };
}

function rectangleFromPoints(start, end) {
  return {
    x: Math.round(Math.min(start.x, end.x)),
    y: Math.round(Math.min(start.y, end.y)),
    width: Math.round(Math.abs(end.x - start.x)),
    height: Math.round(Math.abs(end.y - start.y)),
  };
}

function updateSelectionText() {
  if (!state.selection) {
    elements.selectionText.textContent = "선택되지 않음";
    return;
  }

  const { x, y, width, height } = state.selection;
  elements.selectionText.textContent = `X ${x}, Y ${y}, ${width} × ${height}px`;
}

function clearSelection() {
  if (state.monitoring) {
    return;
  }
  state.selection = null;
  state.dragStart = null;
  updateSelectionText();
  drawSelection();
  updateButtons();
  log("감시 영역 선택을 초기화했습니다.");
}

async function startShare() {
  if (!navigator.mediaDevices?.getDisplayMedia) {
    log("이 브라우저는 화면 공유 API를 지원하지 않거나 HTTPS 환경이 아닙니다.");
    setBadge(elements.shareState, "공유 불가", "danger");
    return;
  }

  try {
    const stream = await navigator.mediaDevices.getDisplayMedia({
      video: {
        frameRate: { ideal: 5, max: 10 },
      },
      audio: false,
    });

    state.stream = stream;
    elements.video.srcObject = stream;
    await elements.video.play();

    elements.previewEmpty.classList.add("hidden");
    elements.previewWrap.classList.remove("hidden");
    resizeOverlay();

    const track = stream.getVideoTracks()[0];
    track.addEventListener("ended", () => {
      if (state.stream) {
        stopShare(false);
        log("브라우저에서 화면 공유가 종료되었습니다.");
      }
    });

    setBadge(elements.shareState, "공유 중", "success");
    log("화면 공유가 시작되었습니다. 하늘색 카드 전체를 드래그하세요.");
  } catch (error) {
    if (error.name !== "NotAllowedError") {
      log(`화면 공유 시작 실패: ${error.message}`);
    } else {
      log("화면 공유 선택이 취소되었습니다.");
    }
  } finally {
    updateButtons();
  }
}

function stopShare(stopTracks = true) {
  stopMonitoring();

  const stream = state.stream;
  state.stream = null;

  if (stopTracks && stream) {
    stream.getTracks().forEach((track) => track.stop());
  }

  elements.video.srcObject = null;
  elements.previewWrap.classList.add("hidden");
  elements.previewEmpty.classList.remove("hidden");
  state.selection = null;
  state.dragStart = null;
  updateSelectionText();
  setBadge(elements.shareState, "공유 안 함", "neutral");
  updateButtons();
}

function blobFromCanvas(canvas) {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) {
          resolve(blob);
        } else {
          reject(new Error("선택 영역을 PNG 이미지로 만들 수 없습니다."));
        }
      },
      "image/png",
    );
  });
}

function formatSeconds(seconds) {
  const safe = Math.max(0, Math.ceil(seconds));
  const minutes = Math.floor(safe / 60);
  const remainder = safe % 60;
  return `${String(minutes).padStart(2, "0")}:${String(remainder).padStart(2, "0")}`;
}

function updateTimers() {
  if (state.monitoring && state.nextCheckAt) {
    const remaining = Math.max(0, (state.nextCheckAt - Date.now()) / 1000);
    elements.nextCheck.textContent = `${remaining.toFixed(1)}초`;
  } else {
    elements.nextCheck.textContent = "-";
  }

  if (state.cooldownDeadline) {
    const remaining = Math.max(0, (state.cooldownDeadline - Date.now()) / 1000);
    elements.cooldownState.textContent = remaining > 0 ? formatSeconds(remaining) : "종료";
  }
}

function applyFrameResult(result) {
  const colorLabels = {
    YELLOW: "노란색 감지",
    WHITE: "흰색 정상",
    UNKNOWN: "판정 불가",
  };
  elements.colorState.textContent = colorLabels[result.color_state] || result.color_state;
  elements.yellowRatio.textContent = `${(result.yellow_ratio * 100).toFixed(2)}%`;
  elements.whiteRatio.textContent = `${(result.white_ratio * 100).toFixed(2)}%`;
  elements.cardFound.textContent = result.card_found ? "성공" : "실패";

  if (result.cooldown_remaining_seconds > 0) {
    state.cooldownDeadline = Date.now() + result.cooldown_remaining_seconds * 1000;
  } else {
    state.cooldownDeadline = null;
  }

  if (result.white_seen_after_alert) {
    elements.rearmState.textContent =
      result.cooldown_remaining_seconds > 0 ? "흰색 확인 · 쿨다운" : "알림 가능";
  } else if (result.white_consecutive_count > 0) {
    elements.rearmState.textContent = `흰색 확인 중 ${result.white_consecutive_count}/${result.required_white_checks}`;
  } else {
    elements.rearmState.textContent = "흰색 원복 대기";
  }

  if (result.card_found !== state.lastCardFound) {
    log(
      result.card_found
        ? "하늘색 카드 영역을 정상적으로 인식했습니다."
        : "하늘색 카드를 찾지 못했습니다. 선택 영역을 카드 전체에 맞춰 다시 지정하세요.",
    );
    state.lastCardFound = result.card_found;
  }

  const reasonMessages = {
    sent: "노란색을 감지하여 Discord DM을 전송했습니다.",
    "initial-white": "흰색 정상 상태를 확인했습니다.",
    "white-reset": "흰색 상태가 3회 연속 확인되어 원복으로 인정했습니다.",
    "white-confirming": `흰색 상태 확인 중입니다 (${result.white_consecutive_count}/${result.required_white_checks}).`,
    cooldown: "노란색이지만 10분 쿨다운 중이라 DM을 보내지 않았습니다.",
    "waiting-for-white": "노란색이 계속 유지되어 흰색 원복 전까지 재알림을 차단합니다.",
    unknown: "숫자 영역에서 노란색이나 흰색을 확실히 판정하지 못했습니다.",
  };

  if (result.notification_sent || result.reason === "white-reset" || result.reason === "white-confirming" || result.reason === "waiting-for-white") {
    log(reasonMessages[result.reason]);
  }

  setBadge(
    elements.monitorState,
    result.color_state === "YELLOW" ? "노란색 감지" : "감시 중",
    result.color_state === "YELLOW" ? "warning" : "success",
  );
}

function sleep(ms) {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

async function captureSelectedAreaBlob() {
  const captureCanvas = document.createElement("canvas");
  captureCanvas.width = state.selection.width;
  captureCanvas.height = state.selection.height;

  const context = captureCanvas.getContext("2d", { alpha: false });
  if (!context) {
    throw new Error("이미지 캡처 Canvas를 만들 수 없습니다.");
  }

  context.imageSmoothingEnabled = false;
  context.drawImage(
    elements.video,
    state.selection.x,
    state.selection.y,
    state.selection.width,
    state.selection.height,
    0,
    0,
    state.selection.width,
    state.selection.height,
  );
  return blobFromCanvas(captureCanvas);
}

async function captureAndInspect() {
  if (!state.monitoring || state.requestInProgress || !state.selection || !state.sessionId) {
    return;
  }
  if (elements.video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA ||
      !elements.video.videoWidth || !elements.video.videoHeight) {
    return;
  }

  state.requestInProgress = true;
  state.nextCheckAt = Date.now() + state.captureIntervalMs;

  try {
    const blobs = [];
    for (let index = 0; index < state.burstFrameCount; index += 1) {
      if (!state.monitoring) return;
      blobs.push(await captureSelectedAreaBlob());
      if (index < state.burstFrameCount - 1) {
        await sleep(state.burstFrameGapMs);
      }
    }

    const formData = new FormData();
    formData.append("session_id", state.sessionId);
    blobs.forEach((blob, index) => {
      formData.append("images", blob, `selected-area-${index + 1}.png`);
    });

    const response = await fetch("/api/monitor/frame", { method: "POST", body: formData });
    if (!response.ok) throw new Error(await readError(response));
    applyFrameResult(await response.json());
  } catch (error) {
    setBadge(elements.monitorState, "검사 오류", "danger");
    log(`화면 검사 실패: ${error.message}`);
  } finally {
    state.requestInProgress = false;
  }
}

function startMonitoring() {
  if (!state.stream || !state.selection || !state.sessionId) {
    return;
  }

  state.monitoring = true;
  state.nextCheckAt = Date.now();
  state.lastCardFound = null;
  setBadge(elements.monitorState, "감시 중", "success");
  log(`감시를 시작했습니다. ${state.captureIntervalMs / 1000}초마다 ${state.burstFrameCount}장을 ${state.burstFrameGapMs}ms 간격으로 검사합니다.`);
  updateButtons();

  void captureAndInspect();
  state.monitorTimer = window.setInterval(() => {
    void captureAndInspect();
  }, state.captureIntervalMs);

  state.countdownTimer = window.setInterval(updateTimers, 100);
}

function stopMonitoring() {
  if (state.monitorTimer !== null) {
    window.clearInterval(state.monitorTimer);
    state.monitorTimer = null;
  }
  if (state.countdownTimer !== null) {
    window.clearInterval(state.countdownTimer);
    state.countdownTimer = null;
  }

  if (state.monitoring) {
    log("감시를 중지했습니다.");
  }

  state.monitoring = false;
  state.requestInProgress = false;
  state.nextCheckAt = null;
  setBadge(elements.monitorState, "대기 중", "neutral");
  updateTimers();
  updateButtons();
}

elements.verifyDiscordButton.addEventListener("click", verifyDiscord);
elements.startShareButton.addEventListener("click", startShare);
elements.stopShareButton.addEventListener("click", () => stopShare(true));
elements.clearSelectionButton.addEventListener("click", clearSelection);
elements.startMonitorButton.addEventListener("click", startMonitoring);
elements.stopMonitorButton.addEventListener("click", stopMonitoring);
elements.clearLogButton.addEventListener("click", () => {
  elements.eventLog.replaceChildren();
});

elements.discordUserId.addEventListener("input", () => {
  elements.discordUserId.value = elements.discordUserId.value.replace(/\D/g, "");

  if (
    state.verifiedDiscordId &&
    elements.discordUserId.value.trim() !== String(state.verifiedDiscordId).trim()
  ) {
    state.sessionId = null;
    state.verifiedDiscordId = null;
    sessionStorage.removeItem("screenAlertSessionId");
    sessionStorage.removeItem("screenAlertDiscordUserId");
    setBadge(elements.discordState, "다시 확인 필요", "warning");
    updateButtons();
  }
});

elements.video.addEventListener("loadedmetadata", resizeOverlay);
window.addEventListener("resize", drawSelection);

elements.canvas.addEventListener("pointerdown", (event) => {
  if (!state.stream || state.monitoring) {
    return;
  }
  elements.canvas.setPointerCapture(event.pointerId);
  state.dragStart = canvasPoint(event);
  state.selection = null;
  updateSelectionText();
});

elements.canvas.addEventListener("pointermove", (event) => {
  if (!state.dragStart || state.monitoring) {
    return;
  }
  drawSelection(rectangleFromPoints(state.dragStart, canvasPoint(event)));
});

elements.canvas.addEventListener("pointerup", (event) => {
  if (!state.dragStart || state.monitoring) {
    return;
  }

  const selection = rectangleFromPoints(state.dragStart, canvasPoint(event));
  state.dragStart = null;

  if (selection.width < 10 || selection.height < 10) {
    state.selection = null;
    log("선택 영역이 너무 작습니다. 하늘색 카드 전체를 다시 선택하세요.");
  } else {
    state.selection = selection;
    log("감시 영역을 선택했습니다. 가방과 숫자가 모두 포함됐는지 확인하세요.");
  }

  updateSelectionText();
  drawSelection();
  updateButtons();
});

elements.canvas.addEventListener("pointercancel", () => {
  state.dragStart = null;
  drawSelection();
});

window.addEventListener("beforeunload", () => {
  state.stream?.getTracks().forEach((track) => track.stop());
});

const savedSessionId = sessionStorage.getItem("screenAlertSessionId");
const savedDiscordUserId = sessionStorage.getItem("screenAlertDiscordUserId");

if (savedSessionId && savedDiscordUserId) {
  state.sessionId = savedSessionId;
  state.verifiedDiscordId = savedDiscordUserId;
  elements.discordUserId.value = savedDiscordUserId;
  setBadge(elements.discordState, "DM 확인 완료", "success");
}

window.screenAlertDebug = state;

updateButtons();
void loadHealth();
