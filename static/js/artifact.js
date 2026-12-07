/* Điều khiển trang nghe thuyết minh hiện vật: chọn 3 giọng Bắc/Trung/Nam, cache và fallback Web Speech API */

document.addEventListener("DOMContentLoaded", () => {
  const root = document.getElementById("audioPlayerRoot");
  if (!root) return;

  const slug = root.dataset.slug;
  let currentRegion = "north";
  let currentRate = 1;
  let currentLoadedKey = null;
  let currentProvider = "viettel_ai";
  let loggedListenKeys = new Set();

  const audio = document.getElementById("nativeAudio");
  const btnPlayPause = document.getElementById("btnPlayPause");
  const iconPlay = document.getElementById("iconPlay");
  const iconPause = document.getElementById("iconPause");
  const eqBars = document.getElementById("eqBars");
  const progressSlider = document.getElementById("progressSlider");
  const timeCurrent = document.getElementById("timeCurrent");
  const timeTotal = document.getElementById("timeTotal");
  const voiceNameDisplay = document.getElementById("voiceNameDisplay");
  const providerLineDisplay = document.getElementById("providerLineDisplay");
  const audioSourceBadge = document.getElementById("audioSourceBadge");
  const ttsNoticeBox = document.getElementById("ttsNoticeBox");
  const viewCountBadge = document.getElementById("viewCountBadge");
  const narrationTextEl = document.getElementById("narrationTextEl");

  const regionBtns = document.querySelectorAll(".region-btn");
  const speedBtns = document.querySelectorAll("#speedGroup button");

  const REGION_NAMES = {
    north: "Miền Bắc (Hà Nội)",
    central: "Miền Trung (Huế)",
    south: "Miền Nam (TP.HCM)",
  };

  function formatTime(sec) {
    if (!Number.isFinite(sec) || sec < 0) return "0:00";
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${s < 10 ? "0" : ""}${s}`;
  }

  function setPlayingUI(isPlaying) {
    iconPlay.style.display = isPlaying ? "none" : "block";
    iconPause.style.display = isPlaying ? "block" : "none";
    eqBars.classList.toggle("playing", isPlaying);
  }

  function stopWebSpeech() {
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
  }

  function fallbackWebSpeech(text) {
    if (!("speechSynthesis" in window)) {
      showToast("Trình duyệt không hỗ trợ đọc giọng nói dự phòng.");
      return;
    }
    stopWebSpeech();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = "vi-VN";
    utter.rate = currentRate;
    utter.onstart = () => setPlayingUI(true);
    utter.onend = () => setPlayingUI(false);
    utter.onerror = () => setPlayingUI(false);
    voiceNameDisplay.textContent = `Chế độ dự phòng trình duyệt · ${REGION_NAMES[currentRegion]}`;
    providerLineDisplay.textContent = "Đang dùng Web Speech API do không kết nối được máy chủ TTS";
    audioSourceBadge.textContent = "Trình duyệt (Offline)";
    audioSourceBadge.className = "badge badge-warning";
    window.speechSynthesis.speak(utter);
  }

  async function recordListenOnce(key, providerName) {
    if (loggedListenKeys.has(key)) return;
    loggedListenKeys.add(key);
    try {
      const resp = await fetch(`/api/artifacts/${encodeURIComponent(slug)}/listen`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ region: currentRegion, provider: providerName }),
      });
      if (resp.ok) {
        const data = await resp.json();
        if (viewCountBadge && typeof data.view_count === "number") {
          viewCountBadge.textContent = `${data.view_count} lượt nghe`;
        }
      }
    } catch (_) {
      // Không chặn trải nghiệm nghe nếu lỗi thống kê
    }
  }

  async function loadAndPlayAudio(autoPlay = true) {
    stopWebSpeech();
    const key = currentRegion;
    if (currentLoadedKey === key && audio.src) {
      if (autoPlay) {
        audio.playbackRate = currentRate;
        await audio.play();
      }
      return;
    }

    btnPlayPause.disabled = true;
    audioSourceBadge.textContent = "Đang tạo giọng...";
    audioSourceBadge.className = "badge badge-gold";
    voiceNameDisplay.textContent = `Đang chuẩn bị giọng ${REGION_NAMES[currentRegion]}...`;
    providerLineDisplay.textContent = "Vui lòng chờ trong giây lát";
    ttsNoticeBox.style.display = "none";

    try {
      const resp = await fetch(`/api/artifacts/${encodeURIComponent(slug)}/tts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ region: currentRegion }),
      });
      if (!resp.ok) {
        const errData = await resp.json().catch(() => ({}));
        throw new Error(errData.detail || "Không thể tạo âm thanh thuyết minh.");
      }

      const data = await resp.json();
      currentLoadedKey = key;
      currentProvider = data.provider;

      audio.src = data.audio_url;
      audio.playbackRate = currentRate;
      voiceNameDisplay.textContent = data.voice_label || REGION_NAMES[currentRegion];

      const cacheLabel = data.is_custom
        ? "Ghi âm bảo tàng"
        : data.cached
        ? "Sẵn sàng phát"
        : "Đã tạo giọng đọc";
      providerLineDisplay.textContent = `${data.provider_label} · ${cacheLabel}`;

      if (data.is_custom) {
        audioSourceBadge.textContent = "Ghi âm bảo tàng";
        audioSourceBadge.className = "badge badge-success";
      } else {
        audioSourceBadge.textContent = "Sẵn sàng";
        audioSourceBadge.className = "badge badge-success";
      }

      if (data.notice) {
        ttsNoticeBox.textContent = data.notice;
        ttsNoticeBox.style.display = "block";
      }

      if (autoPlay) {
        await audio.play();
        recordListenOnce(key, data.provider);
      }
    } catch (err) {
      ttsNoticeBox.textContent = `${err.message} Đang chuyển sang giọng đọc trình duyệt dự phòng.`;
      ttsNoticeBox.style.display = "block";
      if (autoPlay) {
        fallbackWebSpeech(narrationTextEl.textContent);
      }
    } finally {
      btnPlayPause.disabled = false;
    }
  }

  // Chọn vùng miền
  regionBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextRegion = btn.dataset.region;
      if (!nextRegion) return;
      regionBtns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      currentRegion = nextRegion;
      currentLoadedKey = null;
      loadAndPlayAudio(true);
    });
  });

  // Nút Phát / Tạm dừng
  btnPlayPause.addEventListener("click", async () => {
    if ("speechSynthesis" in window && window.speechSynthesis.speaking) {
      stopWebSpeech();
      setPlayingUI(false);
      return;
    }
    if (!audio.src || currentLoadedKey !== currentRegion) {
      await loadAndPlayAudio(true);
      return;
    }
    if (audio.paused) {
      audio.playbackRate = currentRate;
      await audio.play();
      recordListenOnce(currentRegion, currentProvider);
    } else {
      audio.pause();
    }
  });

  // Sự kiện audio HTML5
  audio.addEventListener("play", () => setPlayingUI(true));
  audio.addEventListener("pause", () => setPlayingUI(false));
  audio.addEventListener("ended", () => setPlayingUI(false));
  audio.addEventListener("loadedmetadata", () => {
    timeTotal.textContent = formatTime(audio.duration);
  });
  audio.addEventListener("timeupdate", () => {
    if (audio.duration) {
      progressSlider.value = (audio.currentTime / audio.duration) * 100;
      timeCurrent.textContent = formatTime(audio.currentTime);
      timeTotal.textContent = formatTime(audio.duration);
    }
  });

  progressSlider.addEventListener("input", () => {
    if (audio.duration) {
      audio.currentTime = (parseFloat(progressSlider.value) / 100) * audio.duration;
    }
  });

  document.getElementById("btnSeekBack")?.addEventListener("click", () => {
    if (audio.src) audio.currentTime = Math.max(0, audio.currentTime - 10);
  });
  document.getElementById("btnSeekForward")?.addEventListener("click", () => {
    if (audio.src && audio.duration) audio.currentTime = Math.min(audio.duration, audio.currentTime + 10);
  });

  speedBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      speedBtns.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      currentRate = parseFloat(btn.dataset.rate || "1");
      audio.playbackRate = currentRate;
    });
  });

  // Tăng / giảm cỡ chữ đọc cho du khách
  let fontSizePx = 16;
  document.getElementById("btnFontSmaller")?.addEventListener("click", () => {
    fontSizePx = Math.max(14, fontSizePx - 2);
    narrationTextEl.style.fontSize = `${fontSizePx}px`;
  });
  document.getElementById("btnFontLarger")?.addEventListener("click", () => {
    fontSizePx = Math.min(24, fontSizePx + 2);
    narrationTextEl.style.fontSize = `${fontSizePx}px`;
  });

  // Modal QR hiện vật
  const qrModal = document.getElementById("artifactQrModal");
  document.getElementById("btnOpenArtifactQr")?.addEventListener("click", () => {
    qrModal.classList.add("open");
  });
  document.getElementById("btnCloseArtifactQr")?.addEventListener("click", () => {
    qrModal.classList.remove("open");
  });
  qrModal?.addEventListener("click", (e) => {
    if (e.target === qrModal) qrModal.classList.remove("open");
  });
});
