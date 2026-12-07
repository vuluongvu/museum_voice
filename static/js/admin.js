/* Điều khiển trang Quản trị: thống kê, CRUD hiện vật, upload ảnh/âm thanh, tạo sẵn 3 miền và cấu hình TTS */

document.addEventListener("DOMContentLoaded", () => {
  let artifactsCache = [];
  let currentAudioArtifactId = null;

  const REGION_LABELS = {
    north: "Miền Bắc (Hà Nội)",
    central: "Miền Trung (Huế)",
    south: "Miền Nam (TP.HCM)",
  };

  // Chuyển Tab
  const tabBtns = document.querySelectorAll(".tab-btn");
  const tabPanels = document.querySelectorAll(".tab-panel");
  tabBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      tabBtns.forEach((b) => b.classList.remove("active"));
      tabPanels.forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(`tab-${target}`)?.classList.add("active");
    });
  });

  // Đăng xuất
  document.getElementById("btnLogout")?.addEventListener("click", async () => {
    await fetch("/api/admin/logout", { method: "POST" });
    window.location.href = "/admin/login";
  });

  async function fetchJson(url, options = {}) {
    const resp = await fetch(url, options);
    if (resp.status === 401) {
      window.location.href = "/admin/login";
      throw new Error("Phiên đăng nhập đã hết hạn.");
    }
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.detail || "Thao tác thất bại.");
    }
    return data;
  }

  async function loadStats() {
    try {
      const stats = await fetchJson("/api/admin/stats");
      document.getElementById("kpiTotalArtifacts").textContent = stats.total_artifacts;
      document.getElementById("kpiPublishedSub").textContent = `${stats.published_artifacts} hiện vật đang công khai`;
      document.getElementById("kpiTotalListens").textContent = stats.total_listens;
      document.getElementById("kpiCachedAudio").textContent = stats.cached_audio_count;
      document.getElementById("kpiCustomAudioSub").textContent = `Trong đó có ${stats.custom_audio_count} bản thu bảo tàng`;
      document.getElementById("kpiTotalViews").textContent = stats.total_views;

      const totalReg = Math.max(1, stats.total_listens);
      const n = stats.region_counts.north || 0;
      const c = stats.region_counts.central || 0;
      const s = stats.region_counts.south || 0;

      document.getElementById("statNorthCount").textContent = `${n} lượt (${Math.round((n / totalReg) * 100)}%)`;
      document.getElementById("statCentralCount").textContent = `${c} lượt (${Math.round((c / totalReg) * 100)}%)`;
      document.getElementById("statSouthCount").textContent = `${s} lượt (${Math.round((s / totalReg) * 100)}%)`;

      document.getElementById("barNorth").style.width = `${stats.total_listens ? (n / totalReg) * 100 : 0}%`;
      document.getElementById("barCentral").style.width = `${stats.total_listens ? (c / totalReg) * 100 : 0}%`;
      document.getElementById("barSouth").style.width = `${stats.total_listens ? (s / totalReg) * 100 : 0}%`;

      const topEl = document.getElementById("topArtifactsList");
      if (!stats.top_artifacts.length) {
        topEl.innerHTML = `<div style="color:var(--ink-light);">Chưa có dữ liệu.</div>`;
      } else {
        topEl.innerHTML = stats.top_artifacts
          .map(
            (a, idx) => `
          <div style="display:flex; align-items:center; justify-content:space-between; gap:10px; padding:8px 12px; border-radius:0; background:var(--surface-soft); border:1px solid var(--border-sand);">
            <div>
              <strong>#${idx + 1} ${a.name}</strong>
              <div style="font-size:0.8rem; color:var(--ink-muted);">${a.code} · ${a.ethnic_group}</div>
            </div>
            <span class="badge badge-indigo">${a.view_count} lượt</span>
          </div>`
          )
          .join("");
      }
    } catch (err) {
      showToast(err.message);
    }
  }

  function renderAudioStatusPills(status) {
    return ["north", "central", "south"]
      .map((reg) => {
        const info = status?.[reg];
        const shortName = reg === "north" ? "Bắc" : reg === "central" ? "Trung" : "Nam";
        if (info?.has_custom) {
          return `<span class="badge badge-success" title="Đã có bản thu bảo tàng">${shortName}: Thu âm</span>`;
        }
        if (info?.cached_providers?.length) {
          return `<span class="badge badge-indigo" title="Đã lưu đệm TTS">${shortName}: Cache</span>`;
        }
        return `<span class="badge badge-gold" title="Tạo tự động khi khách nghe">${shortName}: Tự động</span>`;
      })
      .join(" ");
  }

  function renderArtifactsTable(items) {
    const tbody = document.getElementById("adminArtifactTableBody");
    document.getElementById("adminArtifactCount").textContent = `${items.length} hiện vật`;

    tbody.innerHTML = items
      .map(
        (a) => `
      <tr>
        <td>
          <div style="display:flex; align-items:center; gap:10px;">
            <img src="${a.image_url}" alt="${a.name}" style="width:56px; height:42px; object-fit:cover; border-radius:0; border:1px solid var(--border-sand);" />
            <code>${a.code}</code>
          </div>
        </td>
        <td>
          <strong>${a.name}</strong>
          <div style="font-size:0.82rem; color:var(--ink-muted);">${a.ethnic_group} · ${a.view_count} lượt nghe</div>
        </td>
        <td style="font-size:0.84rem;">${a.gallery_room}</td>
        <td>
          <div style="display:flex; gap:4px; flex-wrap:wrap;">${renderAudioStatusPills(a.audio_status)}</div>
        </td>
        <td>
          ${a.is_published ? '<span class="badge badge-success">Công khai</span>' : '<span class="badge badge-warning">Đang ẩn</span>'}
        </td>
        <td style="text-align:right; white-space:nowrap;">
          <a href="/artifact/${a.slug}" target="_blank" class="btn btn-ghost btn-sm">Xem</a>
          <button type="button" class="btn btn-outline btn-sm btn-manage-audio" data-id="${a.id}">Audio</button>
          <button type="button" class="btn btn-outline btn-sm btn-edit-art" data-id="${a.id}">Sửa</button>
          <button type="button" class="btn btn-danger btn-sm btn-del-art" data-id="${a.id}" data-name="${a.name}">Xóa</button>
        </td>
      </tr>`
      )
      .join("");

    tbody.querySelectorAll(".btn-edit-art").forEach((btn) => {
      btn.addEventListener("click", () => openArtifactModal(Number(btn.dataset.id)));
    });
    tbody.querySelectorAll(".btn-del-art").forEach((btn) => {
      btn.addEventListener("click", () => deleteArtifact(Number(btn.dataset.id), btn.dataset.name));
    });
    tbody.querySelectorAll(".btn-manage-audio").forEach((btn) => {
      btn.addEventListener("click", () => openAudioModal(Number(btn.dataset.id)));
    });
  }

  function renderQrGrid(items, baseUrl) {
    const grid = document.getElementById("qrAdminGrid");
    document.getElementById("qrBaseUrlPreview").textContent = baseUrl || window.location.origin;
    grid.innerHTML = items
      .map(
        (a) => `
      <div class="qr-admin-card">
        <span class="badge badge-son" style="justify-self:center;">${a.code}</span>
        <strong style="font-size:0.95rem;">${a.name}</strong>
        <img src="/api/artifacts/${a.slug}/qr" alt="QR ${a.name}" loading="lazy" />
        <div style="font-size:0.75rem; color:var(--ink-light); word-break:break-all;">${baseUrl}/artifact/${a.slug}</div>
        <div style="display:flex; gap:6px; justify-content:center; flex-wrap:wrap;">
          <a href="/api/artifacts/${a.slug}/qr?framed=1&download=1" class="btn btn-primary btn-sm">Tải thẻ QR</a>
          <a href="/api/artifacts/${a.slug}/qr?download=1" class="btn btn-outline btn-sm">QR gốc</a>
        </div>
      </div>`
      )
      .join("");
  }

  async function loadArtifacts(baseUrlOverride = null) {
    const data = await fetchJson("/api/admin/artifacts");
    artifactsCache = data.items || [];
    applyAdminFilter();
    const baseUrl = baseUrlOverride || document.getElementById("setBaseUrl").value || window.location.origin;
    renderQrGrid(artifactsCache, baseUrl);
  }

  function applyAdminFilter() {
    const q = (document.getElementById("adminSearchInput")?.value || "").trim().toLowerCase();
    const filtered = !q
      ? artifactsCache
      : artifactsCache.filter((a) =>
          `${a.name} ${a.code} ${a.ethnic_group} ${a.gallery_room}`.toLowerCase().includes(q)
        );
    renderArtifactsTable(filtered);
  }

  document.getElementById("adminSearchInput")?.addEventListener("input", applyAdminFilter);

  // Modal Thêm/Sửa hiện vật
  const artModal = document.getElementById("artifactFormModal");
  const artForm = document.getElementById("artifactForm");

  function openArtifactModal(id = null) {
    artForm.reset();
    document.getElementById("artId").value = "";
    document.getElementById("artImageUrl").value = "/static/images/artifacts/default.svg";
    document.getElementById("artPublished").checked = true;

    if (id) {
      const item = artifactsCache.find((x) => x.id === id);
      if (!item) return;
      document.getElementById("artifactModalTitle").textContent = `Chỉnh sửa: ${item.name}`;
      document.getElementById("artId").value = item.id;
      document.getElementById("artCode").value = item.code;
      document.getElementById("artSlug").value = item.slug;
      document.getElementById("artName").value = item.name;
      document.getElementById("artEthnic").value = item.ethnic_group;
      document.getElementById("artLangFamily").value = item.language_family || "";
      document.getElementById("artRoom").value = item.gallery_room;
      document.getElementById("artEra").value = item.era || "";
      document.getElementById("artMaterial").value = item.material || "";
      document.getElementById("artOrigin").value = item.origin || "";
      document.getElementById("artDimensions").value = item.dimensions || "";
      document.getElementById("artImageUrl").value = item.image_url || "";
      document.getElementById("artShortDesc").value = item.short_desc;
      document.getElementById("artNarration").value = item.narration_text;
      document.getElementById("artHighlights").value = (item.highlights || []).join("\n");
      document.getElementById("artPublished").checked = Boolean(item.is_published);
    } else {
      document.getElementById("artifactModalTitle").textContent = "Thêm hiện vật mới";
    }
    artModal.classList.add("open");
  }

  document.getElementById("btnNewArtifact")?.addEventListener("click", () => openArtifactModal(null));
  document.getElementById("btnCloseArtifactModal")?.addEventListener("click", () => artModal.classList.remove("open"));
  document.getElementById("btnCancelArtifactForm")?.addEventListener("click", () => artModal.classList.remove("open"));

  // Upload ảnh trong modal
  document.getElementById("artImageFile")?.addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const formData = new FormData();
    formData.append("file", file);
    try {
      const res = await fetchJson("/api/admin/upload-image", { method: "POST", body: formData });
      document.getElementById("artImageUrl").value = res.image_url;
      showToast("Đã tải ảnh hiện vật lên máy chủ.");
    } catch (err) {
      showToast(err.message);
    }
  });

  artForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const id = document.getElementById("artId").value;
    const highlights = document
      .getElementById("artHighlights")
      .value.split("\n")
      .map((s) => s.trim())
      .filter(Boolean);

    const payload = {
      code: document.getElementById("artCode").value.trim(),
      slug: document.getElementById("artSlug").value.trim() || null,
      name: document.getElementById("artName").value.trim(),
      ethnic_group: document.getElementById("artEthnic").value.trim(),
      language_family: document.getElementById("artLangFamily").value.trim(),
      gallery_room: document.getElementById("artRoom").value.trim(),
      era: document.getElementById("artEra").value.trim(),
      material: document.getElementById("artMaterial").value.trim(),
      origin: document.getElementById("artOrigin").value.trim(),
      dimensions: document.getElementById("artDimensions").value.trim(),
      image_url: document.getElementById("artImageUrl").value.trim(),
      short_desc: document.getElementById("artShortDesc").value.trim(),
      narration_text: document.getElementById("artNarration").value.trim(),
      highlights,
      is_published: document.getElementById("artPublished").checked,
    };

    try {
      if (id) {
        await fetchJson(`/api/admin/artifacts/${id}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        showToast("Đã cập nhật hiện vật.");
      } else {
        await fetchJson("/api/admin/artifacts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        showToast("Đã thêm hiện vật mới.");
      }
      artModal.classList.remove("open");
      await Promise.all([loadArtifacts(), loadStats()]);
    } catch (err) {
      showToast(err.message);
    }
  });

  async function deleteArtifact(id, name) {
    if (!confirm(`Bạn chắc chắn muốn xóa hiện vật "${name}"?`)) return;
    try {
      await fetchJson(`/api/admin/artifacts/${id}`, { method: "DELETE" });
      showToast("Đã xóa hiện vật.");
      await Promise.all([loadArtifacts(), loadStats()]);
    } catch (err) {
      showToast(err.message);
    }
  }

  // Modal quản lý Audio 3 miền
  const audioModal = document.getElementById("audioManageModal");

  function openAudioModal(id) {
    currentAudioArtifactId = id;
    const item = artifactsCache.find((x) => x.id === id);
    if (!item) return;
    document.getElementById("audioModalTitle").textContent = `Audio 3 miền: ${item.name}`;
    const body = document.getElementById("audioRegionsBody");

    body.innerHTML = ["north", "central", "south"]
      .map((reg) => {
        const info = item.audio_status?.[reg] || {};
        const customBadge = info.has_custom
          ? `<span class="badge badge-success">Đang dùng bản thu bảo tàng</span>`
          : info.cached_providers?.length
          ? `<span class="badge badge-indigo">Đã có cache TTS</span>`
          : `<span class="badge badge-gold">Chưa cache (sinh khi nghe)</span>`;

        const audioPreview = info.custom_url || info.cached_providers?.[0]?.audio_url || "";
        return `
        <div style="border:1px solid var(--border-sand); border-radius:0; padding:12px; display:grid; gap:8px;">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
            <strong>${REGION_LABELS[reg]}</strong>
            ${customBadge}
          </div>
          ${audioPreview ? `<audio controls src="${audioPreview}" style="width:100%; height:36px;"></audio>` : ""}
          <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
            <label class="btn btn-outline btn-sm" style="cursor:pointer;">
              Tải lên bản thu âm (.mp3/.wav)
              <input type="file" class="custom-audio-input" data-region="${reg}" accept=".mp3,.wav,.ogg,.m4a" style="display:none;" />
            </label>
            ${
              info.has_custom
                ? `<button type="button" class="btn btn-danger btn-sm btn-remove-custom" data-region="${reg}">Gỡ bản thu thủ công</button>`
                : ""
            }
          </div>
        </div>`;
      })
      .join("");

    body.querySelectorAll(".custom-audio-input").forEach((input) => {
      input.addEventListener("change", async (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        const formData = new FormData();
        formData.append("region", input.dataset.region);
        formData.append("file", file);
        try {
          await fetchJson(`/api/admin/artifacts/${id}/upload-audio`, {
            method: "POST",
            body: formData,
          });
          showToast(`Đã tải bản thu âm ${REGION_LABELS[input.dataset.region]}.`);
          await Promise.all([loadArtifacts(), loadStats()]);
          openAudioModal(id);
        } catch (err) {
          showToast(err.message);
        }
      });
    });

    body.querySelectorAll(".btn-remove-custom").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await fetchJson(`/api/admin/artifacts/${id}/custom-audio/${btn.dataset.region}`, {
            method: "DELETE",
          });
          showToast("Đã gỡ bản thu thủ công, quay lại dùng TTS.");
          await Promise.all([loadArtifacts(), loadStats()]);
          openAudioModal(id);
        } catch (err) {
          showToast(err.message);
        }
      });
    });

    audioModal.classList.add("open");
  }

  document.getElementById("btnCloseAudioModal")?.addEventListener("click", () => {
    audioModal.classList.remove("open");
  });

  document.getElementById("btnModalPregenerate")?.addEventListener("click", async () => {
    if (!currentAudioArtifactId) return;
    const btn = document.getElementById("btnModalPregenerate");
    btn.disabled = true;
    btn.textContent = "Đang tạo 3 file MP3...";
    try {
      await fetchJson(`/api/admin/artifacts/${currentAudioArtifactId}/pregenerate`, {
        method: "POST",
      });
      showToast("Đã tạo sẵn đủ 3 file âm thanh Bắc – Trung – Nam.");
      await Promise.all([loadArtifacts(), loadStats()]);
      openAudioModal(currentAudioArtifactId);
    } catch (err) {
      showToast(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Tạo sẵn audio TTS cả 3 miền";
    }
  });

  // Cài đặt Viettel AI & Hệ thống
  let detectedLanUrl = "";
  const VOICE_SELECT_IDS = {
    north: "setVoiceNorth",
    central: "setVoiceCentral",
    south: "setVoiceSouth",
  };

  function populateVoiceSelect(selectId, options, selectedValue) {
    const el = document.getElementById(selectId);
    if (!el) return;
    const list = Array.isArray(options) ? options : [];
    el.innerHTML = list
      .map((opt) => `<option value="${opt.voice_id}">${opt.voice_label}</option>`)
      .join("");
    if (selectedValue) {
      el.value = selectedValue;
    }
  }

  async function loadSettings() {
    const s = await fetchJson("/api/admin/settings");
    const opts = s.female_voice_options || {};
    populateVoiceSelect("setVoiceNorth", opts.north, s.voice_north);
    populateVoiceSelect("setVoiceCentral", opts.central, s.voice_central);
    populateVoiceSelect("setVoiceSouth", opts.south, s.voice_south);

    document.getElementById("setBaseUrl").value = s.base_url || "";
    detectedLanUrl = s.detected_lan_url || "";
    document.getElementById("lanIpHint").textContent = `Gợi ý IP LAN cùng Wi-Fi: ${detectedLanUrl}`;
    document.getElementById("viettelMask").textContent = s.has_viettel_api_token
      ? `(Đã lưu: ${s.viettel_api_token_masked})`
      : "(Chưa nhập)";
    return s;
  }

  document.getElementById("btnUseLanIp")?.addEventListener("click", () => {
    if (detectedLanUrl) {
      document.getElementById("setBaseUrl").value = detectedLanUrl;
    }
  });

  document.getElementById("settingsForm")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {
      voice_north: document.getElementById("setVoiceNorth").value,
      voice_central: document.getElementById("setVoiceCentral").value,
      voice_south: document.getElementById("setVoiceSouth").value,
      base_url: document.getElementById("setBaseUrl").value.trim(),
      viettel_api_token: document.getElementById("setViettelToken").value.trim() || null,
    };
    try {
      await fetchJson("/api/admin/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      document.getElementById("setViettelToken").value = "";
      showToast("Đã lưu cấu hình Viettel AI & hệ thống.");
      const updated = await loadSettings();
      await loadArtifacts(updated.base_url);
    } catch (err) {
      showToast(err.message);
    }
  });

  document.getElementById("btnClearCache")?.addEventListener("click", async () => {
    if (!confirm("Xóa toàn bộ file MP3 TTS cache tự sinh? (Các bản thu âm thủ công của bảo tàng vẫn được giữ lại)")) return;
    try {
      const res = await fetchJson("/api/admin/cache/clear", { method: "POST" });
      showToast(`Đã dọn sạch ${res.removed_files} tệp cache.`);
      await Promise.all([loadArtifacts(), loadStats()]);
    } catch (err) {
      showToast(err.message);
    }
  });

  // Nghe thử giọng TTS (dùng trực tiếp giọng nữ đang chọn ở dropdown)
  document.querySelectorAll(".btn-test-tts").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const region = btn.dataset.region;
      const selectEl = document.getElementById(VOICE_SELECT_IDS[region]);
      const voice_id = selectEl ? selectEl.value : null;
      const text = document.getElementById("testText").value.trim();
      const statusEl = document.getElementById("testTtsStatus");
      const audioEl = document.getElementById("testTtsAudio");
      statusEl.textContent = `Đang tổng hợp thử giọng ${REGION_LABELS[region]}...`;
      try {
        const res = await fetchJson("/api/admin/tts/test", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ region, voice_id, text }),
        });
        audioEl.src = res.audio_url;
        audioEl.style.display = "block";
        await audioEl.play();
        statusEl.textContent = `${res.voice_label} (${res.provider_label})${res.notice ? " · " + res.notice : ""}`;
      } catch (err) {
        statusEl.textContent = err.message;
      }
    });
  });

  // Khởi nạp dữ liệu ban đầu
  (async () => {
    const settings = await loadSettings();
    await Promise.all([loadStats(), loadArtifacts(settings.base_url)]);
  })();
});
