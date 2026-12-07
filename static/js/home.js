/* Điều khiển trang chủ: tìm kiếm, lọc phòng trưng bày, xem QR nhanh và quét QR bằng camera */

document.addEventListener("DOMContentLoaded", () => {
  const searchInput = document.getElementById("searchInput");
  const chips = document.querySelectorAll("#galleryChips .chip");
  const cards = document.querySelectorAll("#artifactGrid .artifact-card");
  const resultBadge = document.getElementById("resultCountBadge");

  let activeGallery = "all";

  function filterCards() {
    const keyword = (searchInput?.value || "").trim().toLowerCase();
    let visible = 0;
    cards.forEach((card) => {
      const gallery = card.dataset.gallery || "";
      const hay = card.dataset.search || "";
      const matchGallery = activeGallery === "all" || gallery === activeGallery;
      const matchText = !keyword || hay.includes(keyword);
      const show = matchGallery && matchText;
      card.style.display = show ? "flex" : "none";
      if (show) visible += 1;
    });
    if (resultBadge) {
      resultBadge.textContent = `Đang hiển thị ${visible} hiện vật`;
    }
  }

  searchInput?.addEventListener("input", filterCards);

  chips.forEach((chip) => {
    chip.addEventListener("click", () => {
      chips.forEach((c) => c.classList.remove("active"));
      chip.classList.add("active");
      activeGallery = chip.dataset.gallery || "all";
      filterCards();
    });
  });

  // Modal xem nhanh mã QR của từng hiện vật
  const quickQrModal = document.getElementById("quickQrModal");
  const quickQrTitle = document.getElementById("quickQrTitle");
  const quickQrCodeText = document.getElementById("quickQrCodeText");
  const quickQrImg = document.getElementById("quickQrImg");
  const quickQrDownloadFramed = document.getElementById("quickQrDownloadFramed");
  const quickQrOpenLink = document.getElementById("quickQrOpenLink");

  document.querySelectorAll(".btn-show-qr").forEach((btn) => {
    btn.addEventListener("click", () => {
      const slug = btn.dataset.slug;
      const name = btn.dataset.name;
      const code = btn.dataset.code;
      quickQrTitle.textContent = name;
      quickQrCodeText.textContent = `Mã hiện vật: ${code}`;
      quickQrImg.src = `/api/artifacts/${encodeURIComponent(slug)}/qr?framed=1`;
      quickQrDownloadFramed.href = `/api/artifacts/${encodeURIComponent(slug)}/qr?framed=1&download=1`;
      quickQrOpenLink.href = `/artifact/${encodeURIComponent(slug)}`;
      quickQrModal.classList.add("open");
    });
  });

  document.getElementById("btnCloseQuickQr")?.addEventListener("click", () => {
    quickQrModal.classList.remove("open");
  });
  quickQrModal?.addEventListener("click", (e) => {
    if (e.target === quickQrModal) quickQrModal.classList.remove("open");
  });

  // Modal Quét mã QR trực tiếp bằng camera
  const scannerModal = document.getElementById("scannerModal");
  const scannerStatus = document.getElementById("scannerStatus");
  const manualCodeInput = document.getElementById("manualCodeInput");
  let html5QrScanner = null;

  function navigateFromQrPayload(rawText) {
    const val = (rawText || "").trim();
    if (!val) return;
    try {
      if (val.startsWith("http://") || val.startsWith("https://")) {
        const parsed = new URL(val);
        if (parsed.pathname.startsWith("/artifact/")) {
          window.location.href = parsed.pathname;
          return;
        }
      }
    } catch (_) {
      // Fallback sang xử lý như mã/slug
    }
    const clean = val.replace(/^\/+/, "").replace(/^artifact\//, "");
    window.location.href = `/artifact/${encodeURIComponent(clean)}`;
  }

  async function stopScanner() {
    if (html5QrScanner) {
      try {
        await html5QrScanner.stop();
        html5QrScanner.clear();
      } catch (_) {
        // Bỏ qua lỗi khi camera chưa kịp khởi động
      }
      html5QrScanner = null;
    }
  }

  async function openScanner() {
    scannerModal.classList.add("open");
    if (typeof Html5Qrcode === "undefined") {
      scannerStatus.textContent = "Trình duyệt chưa tải được thư viện camera. Bạn có thể nhập mã hiện vật trực tiếp bên dưới.";
      return;
    }
    scannerStatus.textContent = "Đang khởi động camera...";
    try {
      html5QrScanner = new Html5Qrcode("qrReaderBox");
      await html5QrScanner.start(
        { facingMode: "environment" },
        { fps: 10, qrbox: { width: 230, height: 230 } },
        (decodedText) => {
          stopScanner();
          navigateFromQrPayload(decodedText);
        },
        () => {}
      );
      scannerStatus.textContent = "Hướng camera về phía mã QR của hiện vật.";
    } catch (err) {
      scannerStatus.textContent =
        "Không thể mở camera (trình duyệt trên điện thoại thường yêu cầu HTTPS hoặc cấp quyền camera khi chạy qua LAN). Bạn vẫn có thể nhập mã hiện vật ở ô bên dưới.";
    }
  }

  document.getElementById("btnOpenScannerHeader")?.addEventListener("click", openScanner);
  document.getElementById("btnOpenScannerHero")?.addEventListener("click", openScanner);
  document.getElementById("btnCloseScanner")?.addEventListener("click", () => {
    stopScanner();
    scannerModal.classList.remove("open");
  });
  scannerModal?.addEventListener("click", (e) => {
    if (e.target === scannerModal) {
      stopScanner();
      scannerModal.classList.remove("open");
    }
  });

  document.getElementById("btnGoManualCode")?.addEventListener("click", () => {
    navigateFromQrPayload(manualCodeInput.value);
  });
  manualCodeInput?.addEventListener("keydown", (e) => {
    if (e.key === "Enter") navigateFromQrPayload(manualCodeInput.value);
  });
});
